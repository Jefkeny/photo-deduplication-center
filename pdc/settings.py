"""Privileged dashboard actions, revision checks and bounded form handling."""

import hmac
import re
import secrets
from contextlib import contextmanager

from . import auth
from . import core as C
from . import options as O
from . import vault as V
from .startup import emit

SECTIONS = {
    "view": ("Darstellung", "Beim nächsten Seitenaufruf aktiv"),
    "schedule": ("Zeitplan", "Beim nächsten Prüfen des Zeitplans aktiv"),
    "analysis": ("Bildanalyse", "Ab dem nächsten Scan aktiv"),
    "rules": ("Ordnerschutz und Automatik", "Gilt für neue Aufträge"),
    "account": ("Anmeldung", "Ändert dein persönliches PDC-Konto"),
    "jobs": ("Auftragsschlüssel", "Schützt die Freigabe von Dateiaktionen"),
    "telegram": ("Telegram", "Optionaler Versand von Statusmeldungen"),
    "docker": ("Docker und NAS", "Startwerte für den Container Manager"),
}
PRIVATE = {"account", "jobs", "telegram", "rules"}
EXTRA = {
    "account": {"WEB_USER", "WEB_PASSWORD", "repeat"},
    "jobs": {"JOB_SECRET", "rotate"},
    "telegram": {"TELEGRAM_BOT_TOKEN", "TELEGRAM_CHAT_ID", "forget"},
}
BASE = {"csrf", "tab", "rev", "op"}
ALL = BASE | set(O.FIELDS) | {"verify", "confirm"} | set.union(*EXTRA.values())


def protected_channel(env):
    # A tunnel must terminate on this host. Host checks guide the browser, not authentication.
    return env.get("wsgi.url_scheme") == "https" or bool(
        re.fullmatch(
            r"(?:127\.0\.0\.1|localhost|\[::1\])(?::[0-9]{1,5})?", env.get("HTTP_HOST", "").lower()
        )
    )


def draft():
    current = O.current_host()
    try:
        saved = json_draft()
    except FileNotFoundError:
        return current
    return saved


def json_draft():
    import json

    d = json.loads(V.read(V.home() / "ui" / "docker.json"))
    d.setdefault("PDC_PIDS_LIMIT", O.current_host()["PDC_PIDS_LIMIT"])
    return O.host_valid(d)


def revision(tab):
    if tab not in SECTIONS:
        raise ValueError("Bereich nicht vorhanden.")
    if tab == "docker":
        buf = V.dump([draft(), O.current_host()])
    elif tab in O.LIVE_GROUPS:
        buf = V.dump(V.load("options"))
    else:
        p = V.home() / ("ui/settings.json" if tab == "account" else tab + "/access.enc")
        buf = V.read(p)
    # Bind stale-tab detection to this worker. No password-derived verifier in HTML.
    return hmac.digest(_key, tab.encode() + b"\0" + buf, "sha256").hex()


_key = secrets.token_bytes(32)


@contextmanager
def no_work():
    try:
        with C.operation_lock(block=False), C.db() as c:
            c.execute("BEGIN IMMEDIATE")
            if c.execute(
                "SELECT 1 FROM jobs WHERE status IN ('queued','running') LIMIT 1"
            ).fetchone():
                raise ValueError("Es gibt noch offene Aufträge. Warte, bis sie abgeschlossen sind.")
            yield c
    except BlockingIOError:
        raise ValueError(
            "Der Scanner oder Writer arbeitet gerade. Bitte später erneut versuchen."
        ) from None


def save_options(tab, form):
    host = O.current_host()
    keys = O.names(tab)
    v = V.load("options")
    next_values = O.live_valid({**v, **{k: form[k] for k in keys}}, host)
    delta = {k for k in keys if next_values[k] != v[k]}
    if not delta:
        return "same"
    special = delta & {
        "PROTECTED_DIRS",
        "PREFERRED_DIRS",
        "AUTO_DIRS",
        "STAGING_DIRS",
        "SIMILAR_DISTANCE",
        "MAX_IMAGE_PIXELS",
        "MAX_DECODE_MB",
    }
    if tab == "rules" or special:
        with no_work() as c:
            if special:
                C.set_setting(c, "exact_dirty", 1)
                C.set_setting(c, "visual_complete", 0)
                c.commit()
            V.save("options", next_values)
    else:
        V.save("options", next_values)
    return "scan" if special else "saved"


def validate_docker(v):
    now = O.current_host()
    same = all(now[k] == v[k] for k in ("LIBRARY_MODE", "LIBRARY_ID"))
    if not same and any(
        now[k] == v[k]
        for k in (
            "DATA_DIR",
            "PDC_CONFIG_DIR",
            "PDC_KEYS_DIR",
            "OUTBOX_DIR",
            "QUARANTINE_DIR",
            "PHOTO_DIR",
        )
    ):
        raise ValueError(
            "Für eine andere Bibliothek oder Betriebsart ein eigenes Projekt mit getrennten Ordnern einrichten. Die laufende Bibliothek bleibt unverändert."
        )
    if (v["PHOTO_DIR"] != now["PHOTO_DIR"] or v["QUARANTINE_DIR"] != now["QUARANTINE_DIR"]) and v[
        "DATA_DIR"
    ] == now["DATA_DIR"]:
        raise ValueError(
            "Ein anderer Foto- oder Quarantäneordner benötigt eine getrennte Datenbank."
        )
    if same:
        O.live_valid(V.load("options"), v)
        if v["NOTIFY_ENABLED"] == "true" and not V.reveal("telegram")["token"]:
            raise ValueError("Speichere zuerst unter Telegram den Bot-Token und den Empfänger.")


def change(env, session, f):
    tab = f.get("tab", "")
    op = f.get("op", "")
    if tab not in SECTIONS or op not in (
        ("save", "download", "discard") if tab == "docker" else ("save",)
    ):
        raise ValueError("Unbekannte Aktion.")
    required = set(BASE)
    allowed = set(BASE)
    if op == "save":
        keys = set(
            O.HOST if tab == "docker" else O.names(tab) if tab in O.LIVE_GROUPS else EXTRA[tab]
        )
        allowed |= keys
        required |= keys - {"forget", "rotate"}
        if tab in PRIVATE:
            allowed |= {"verify", "confirm"}
            if not protected_channel(env):
                raise PermissionError()
            if f.get("confirm") != "yes":
                raise ValueError("Bestätige die Änderung mit dem Häkchen.")
    if set(f) - allowed or required - set(f):
        raise ValueError("Formular unvollständig. Bitte neu laden.")
    with V.SERIAL:
        if auth.STORE.lookup(env) is not session:
            raise PermissionError()
        if not hmac.compare_digest(f["rev"].encode(), revision(tab).encode()):
            raise ValueError(
                "Diese Ansicht ist veraltet. Lade die Seite neu und prüfe die aktuellen Werte."
            )
        if tab in PRIVATE and not auth.STORE.reauthenticate(env, f.get("verify", "")):
            raise ValueError(
                "Aktuelles Passwort prüfen. Nach mehreren Fehlversuchen eine Minute warten."
            )
        outcome = "saved"
        if tab in O.LIVE_GROUPS:
            outcome = save_options(tab, f)
        elif tab == "account":
            rec = V.account()
            name = f["WEB_USER"].strip()
            if not name or not name.isprintable() or ":" in name or len(name.encode()) > 160:
                raise ValueError("Bitte einen gültigen Benutzernamen ohne Doppelpunkt eingeben.")
            if f["WEB_PASSWORD"] != f["repeat"]:
                raise ValueError("Die beiden neuen Passwörter stimmen nicht überein.")
            if not f["WEB_PASSWORD"]:
                if name == rec["user"]:
                    return "same"
                rec["user"] = name
            else:
                rec = V.login_record(name, f["WEB_PASSWORD"])
            V.save("ui", rec)
            with auth.STORE.lock:
                auth.STORE.active.clear()
                auth.STORE.pending.clear()
            outcome = "signin"
        elif tab == "jobs":
            if bool(f["JOB_SECRET"]) == bool(f.get("rotate") == "yes"):
                raise ValueError(
                    "Wähle die automatische Erzeugung oder trage genau einen eigenen Schlüssel ein."
                )
            with no_work():
                V.protect("jobs", V.job_record(f["JOB_SECRET"] or secrets.token_hex(32)))
        elif tab == "telegram":
            rec = V.reveal("telegram")
            if f.get("forget") == "yes":
                if C.flag("NOTIFY_ENABLED") or f["TELEGRAM_BOT_TOKEN"] or f["TELEGRAM_CHAT_ID"]:
                    raise ValueError(
                        "Zuerst den Versand in Docker abschalten und die beiden Eingabefelder leer lassen."
                    )
                rec = V.telegram_record("", "")
            else:
                if not f["TELEGRAM_BOT_TOKEN"] and not f["TELEGRAM_CHAT_ID"]:
                    return "same"
                rec = V.telegram_record(
                    f["TELEGRAM_BOT_TOKEN"].strip() or rec["token"],
                    f["TELEGRAM_CHAT_ID"].strip() or rec["chat"],
                )
            V.protect("telegram", rec)
        elif tab == "docker":
            if op == "download":
                v = draft()
                validate_docker(v)
                return O.render_env(v).encode()
            v = O.current_host() if op == "discard" else O.host_valid(f)
            validate_docker(v)
            V.put(V.home() / "ui" / "docker.json", V.dump(v))
            outcome = "draft" if v != O.current_host() else "current"
        if outcome != "same":
            emit("web", "EINSTELLUNGEN", SECTIONS[tab][0] + " gespeichert.")
        return outcome
