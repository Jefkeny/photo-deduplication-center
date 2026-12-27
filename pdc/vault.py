"""Local credentials. The process sees only its own bind mounts. No values in Compose."""

import hashlib
import hmac
import json
import os
import secrets
import stat
import tempfile
import threading
from contextlib import contextmanager
from contextvars import ContextVar
from pathlib import Path

from . import options as O
from .startup import SettingError

_SNAPSHOT = ContextVar("pdc_options", default=None)
SERIAL = threading.RLock()


def active():
    return bool(os.getenv("PDC_HOME"))


def home():
    return Path(os.environ["PDC_HOME"])


def keys():
    return Path(os.environ.get("PDC_KEY_ROOT", "/run/secrets"))


def private_dir(p):
    s = p.lstat()
    if not stat.S_ISDIR(s.st_mode) or s.st_mode & 0o077 or s.st_uid != os.getuid():
        raise PermissionError("Privater Ordner muss dem Dienstkonto gehören und Modus 700 haben.")


def read(p):
    fd = os.open(p, os.O_NOFOLLOW | os.O_NONBLOCK | os.O_RDONLY)
    with os.fdopen(fd, "rb") as f:
        s = os.fstat(fd)
        if (
            not stat.S_ISREG(s.st_mode)
            or s.st_nlink != 1
            or s.st_uid != os.getuid()
            or s.st_mode & 0o077
            or s.st_size > 131072
        ):
            raise PermissionError("Eigentümer oder Dateirechte des privaten Speichers prüfen.")
        return f.read(131073)


def put(path, data):
    private_dir(path.parent)
    fd, tmp = tempfile.mkstemp(prefix=".save-", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as f:
            os.fchmod(fd, 0o600)
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
        dirfd = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        try:
            os.fsync(dirfd)
        finally:
            os.close(dirfd)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def dump(obj):
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, indent=2).encode()


def save(group, obj):
    put(home() / group / "settings.json", dump(obj))


def load(group):
    private_dir(home() / group)
    return json.loads(read(home() / group / "settings.json"))


def refresh():
    if active():
        try:
            snap = load("options")
        except (json.JSONDecodeError, UnicodeError):
            raise SettingError("options/settings.json ist kein gültiges UTF-8-JSON. Sicherung prüfen.") from None
        if not isinstance(snap, dict) or set(snap) != set(O.LIVE):
            raise SettingError("options/settings.json ist unvollständig. Passende Sicherung prüfen.")
        host = O.current_host()
        if host["LIBRARY_MODE"] == "staging" and not snap["STAGING_DIRS"]:
            raise SettingError(
                "STAGING_DIRS ist leer. Keine Managed-Einstellungen übernehmen. "
                "Staging separat mit eigener LIBRARY_ID, DATA_DIR, PDC_CONFIG_DIR und PDC_KEYS_DIR einrichten."
            )
        try:
            validated = O.live_valid(snap, host)
        except ValueError:
            raise SettingError(
                "Gespeicherte Einstellungen passen nicht zur Betriebsart oder sind ungültig. "
                "STAGING_DIRS, AUTO_DIRS, AUTO_QUARANTINE und WRITE_ENABLED prüfen."
            ) from None
        _SNAPSHOT.set(validated)
    else:
        _SNAPSHOT.set(None)


@contextmanager
def snapshot():
    token = _SNAPSHOT.set(None)
    try:
        refresh()
        yield
    finally:
        _SNAPSHOT.reset(token)


def value(name, default=""):
    snap = _SNAPSHOT.get()
    if snap is not None and name in snap:
        return snap[name]
    return os.getenv(name, default)


def _scrypt(password, salt):
    return hashlib.scrypt(
        password.encode(), salt=salt, n=2**17, r=8, p=1, maxmem=192 * 1024**2, dklen=32
    ).hex()


def login_record(user, password):
    if (
        not user
        or len(user.encode()) > 160
        or ":" in user
        or not user.isprintable()
        or user != user.strip()
    ):
        raise ValueError("Benutzername ohne Doppelpunkt und ohne Leerzeichen am Rand eingeben.")
    if (
        not 16 <= len(password.strip()) <= 512
        or password != password.strip()
        or not password.isprintable()
        or password.startswith("CHANGE_ME")
    ):
        raise ValueError(
            "Ein eigenes Passwort mit 16 bis 512 Zeichen und ohne Leerzeichen am Rand wählen."
        )
    salt = secrets.token_bytes(16)
    return {"user": user, "salt": salt.hex(), "scrypt": _scrypt(password, salt)}


def account():
    obj = load("ui")
    if (
        set(obj) != {"user", "salt", "scrypt"}
        or len(bytes.fromhex(obj["salt"])) != 16
        or len(bytes.fromhex(obj["scrypt"])) != 32
    ):
        raise RuntimeError("Zugangsdatei überprüfen.")
    return obj


def check_password(candidate, record=None):
    if not candidate or len(candidate) > 512:
        return False
    r = record or account()
    return hmac.compare_digest(_scrypt(candidate, bytes.fromhex(r["salt"])), r["scrypt"])


def _aad(role):
    return dump(["pdc-v1", role, os.environ["LIBRARY_ID"], os.environ["LIBRARY_MODE"]])


def _cipher(role):
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM

    return AESGCM(read(keys() / ("pdc_" + role)))


def protect(role, obj):
    nonce = secrets.token_bytes(12)
    put(home() / role / "access.enc", nonce + _cipher(role).encrypt(nonce, dump(obj), _aad(role)))


def reveal(role):
    private_dir(home() / role)
    from cryptography.exceptions import InvalidTag

    buf = read(home() / role / "access.enc")
    try:
        return json.loads(_cipher(role).decrypt(buf[:12], buf[12:], _aad(role)))
    except (InvalidTag, ValueError, KeyError, OSError):
        raise RuntimeError(
            "Schlüssel, Bibliothekskennung und verschlüsselte Datei prüfen."
        ) from None


def job_record(key):
    if (
        not 32 <= len(key) <= 512
        or not key.isprintable()
        or key != key.strip()
        or key.startswith("CHANGE_ME")
    ):
        raise ValueError(
            "Der Auftragsschlüssel benötigt 32 bis 512 Zeichen. Alternativ automatisch erzeugen."
        )
    return {"key": key}


def telegram_record(token, chat):
    import re

    if not token and not chat:
        return {"token": "", "chat": ""}
    if not re.fullmatch(r"[0-9]{5,15}:[A-Za-z0-9_-]{20,100}", token) or not re.fullmatch(
        r"-?[0-9]{1,20}|@[a-zA-Z0-9_]{5,40}", chat
    ):
        raise ValueError("Bot-Token und Empfänger prüfen. Beide zusammen angeben.")
    return {"token": token, "chat": chat}


def initialize(host, live, user, password, job="", token="", chat=""):
    """Run exactly once in the disconnected provisioning container."""
    os.umask(0o077)
    for p in (keys(), home()):
        private_dir(p)
        if any(p.iterdir()):
            raise ValueError("Die privaten Ordner müssen bei der Ersteinrichtung leer sein.")
    host = O.host_valid(host)
    live = O.live_valid(live, host)
    os.environ.update(LIBRARY_ID=host["LIBRARY_ID"], LIBRARY_MODE=host["LIBRARY_MODE"])
    account_data = login_record(user, password)
    job_data = job_record(job or secrets.token_hex(32))
    telegram = telegram_record(token, chat)
    if host["NOTIFY_ENABLED"] == "true" and not token:
        raise ValueError("Telegram zuerst im Dashboard einrichten und danach aktivieren.")
    if keys().samefile(home()):
        raise ValueError("Getrennte Ordner für Schlüssel und Einstellungen wählen.")
    for name in ("ui", "options", "jobs", "telegram"):
        (home() / name).mkdir(mode=0o700)
    for name in ("jobs", "telegram"):
        put(keys() / ("pdc_" + name), secrets.token_bytes(32))
    save("ui", account_data)
    save("options", live)
    protect("jobs", job_data)
    protect("telegram", telegram)
    if (
        account() != account_data
        or not check_password(password)
        or reveal("jobs") != job_data
        or reveal("telegram") != telegram
        or load("options") != live
    ):
        raise RuntimeError("Zugriff auf den neuen Speicher ist fehlgeschlagen.")
