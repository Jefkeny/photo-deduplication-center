"""Telegram notifier: exclusively sanitized outbox, no photo or inventory mount."""

import fcntl
import json
import logging
import os
import re
import time
import urllib.request
from pathlib import Path

from . import vault

LOG = logging.getLogger("pdc.telegram")


class DenyRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        raise RuntimeError("Telegram-Weiterleitung gesperrt")


def send(token, chat, text):
    if not re.fullmatch(r"[0-9]{5,15}:[A-Za-z0-9_-]{20,100}", token) or not re.fullmatch(
        r"-?[0-9]{1,20}|@[a-zA-Z0-9_]{5,40}", chat
    ):
        raise ValueError("Telegram-Konfiguration ungültig")
    req = urllib.request.Request(
        f"https://api.telegram.org/bot{token}/sendMessage",
        data=json.dumps({"chat_id": chat, "text": text}).encode(),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.build_opener(urllib.request.ProxyHandler({}), DenyRedirect()).open(
        req, timeout=20
    ) as r:
        payload = json.loads(r.read(65536))
        if not isinstance(payload, dict) or payload.get("ok") is not True:
            raise RuntimeError("Telegram nicht bestätigt")


TEXT = {
    "exact": "Neue exakte Duplikate",
    "move": "In Quarantäne verschoben",
    "error": "Sicherheitsstopp oder Fehler",
    "export": "Übertragen",
}


def scanner_online(folder):
    """Scanner holds the exclusive directory lock for the lifetime of its process."""
    fd = os.open(folder, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        try:
            fcntl.flock(fd, fcntl.LOCK_SH | fcntl.LOCK_NB)
        except BlockingIOError:
            return True
        return False
    finally:
        os.close(fd)


def allowed(folder):
    return not vault.gui() or scanner_online(folder)


def loop():
    folder = Path(os.getenv("OUTBOX_ROOT", "/outbox"))
    waiting = False
    while True:
        try:
            if not allowed(folder):
                if not waiting:
                    LOG.warning("Versand pausiert · Scanner nicht aktiv. Setup und Scanner prüfen.")
                    waiting = True
                time.sleep(5)
                continue
            if waiting:
                LOG.info("Scanner wieder aktiv · prüfe Meldungen")
                waiting = False
            (folder / "heartbeat").touch()
            cred = vault.reveal("telegram")
            if cred["token"] and cred["chat"]:
                for file in sorted(folder.glob("*.json"))[:8]:
                    key, n, when = json.loads(vault.read(file))
                    if (
                        key not in TEXT
                        or type(n) != int
                        or not 0 <= n <= 1000000000
                        or type(when) != int
                    ):
                        continue
                    if not allowed(folder):
                        break
                    if 0 <= time.time() - when < 86400:
                        send(cred["token"], cred["chat"], "PDC · " + TEXT[key] + " · " + str(n))
                    file.unlink()
        except Exception as exc:  # noqa: BLE001 - role boundary, do not leak paths or access data
            if not isinstance(exc, FileNotFoundError):
                LOG.warning("Telegram · %s", type(exc).__name__)
        time.sleep(45)
