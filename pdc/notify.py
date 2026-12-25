"""Telegram notifier: exclusively sanitized outbox, no photo or inventory mount."""

import contextlib
import http.client
import json
import logging
import os
import re
import sqlite3
import time
import urllib.request
from pathlib import Path

from . import vault
from .core import allowed_message, flag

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
            raise RuntimeError("Telegram antwortet nicht mit ok")


def loop():
    if not flag("NOTIFY_ENABLED"):
        raise RuntimeError("Telegram nicht konfiguriert; Profil notify nicht starten")
    root = Path(os.getenv("OUTBOX_ROOT", "/outbox"))
    db = root / "telegram.sqlite3"
    while True:
        (root / "heartbeat-notify").touch()
        try:
            credentials = vault.reveal("telegram")
            token, chat = credentials["token"], credentials["chat"]
            if not token or not chat:
                raise ValueError("Telegram nicht konfiguriert")
            if db.exists():
                with contextlib.closing(sqlite3.connect(db, timeout=30)) as c, c:
                    c.execute("PRAGMA trusted_schema=OFF")
                    c.execute(
                        "UPDATE messages SET sent=2 WHERE sent=0 AND created<?",
                        (int(time.time()) - 86400,),
                    )
                    rows = c.execute(
                        "SELECT id,message FROM messages WHERE sent=0 ORDER BY id LIMIT 6"
                    ).fetchall()
                if rows:
                    valid = [r for r in rows if allowed_message(r[1])]
                    if valid:
                        send(
                            token,
                            chat,
                            "Photo Deduplication Center\n" + "\n".join(r[1] for r in valid),
                        )
                    with contextlib.closing(sqlite3.connect(db, timeout=30)) as c, c:
                        c.executemany(
                            "UPDATE messages SET sent=1 WHERE id=?", ((r[0],) for r in rows)
                        )
        except (OSError, ValueError, RuntimeError, sqlite3.Error, http.client.HTTPException) as e:
            LOG.warning("Telegram fehlgeschlagen (%s)", type(e).__name__)
        time.sleep(60)
