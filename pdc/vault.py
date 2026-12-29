"""Local credentials. The process sees only its own bind mounts. No values in Compose."""

import hashlib
import hmac
import json
import os
import secrets
import stat
import tempfile
import threading
from contextvars import ContextVar
from pathlib import Path

_SNAPSHOT = ContextVar("pdc_options", default=None)
SERIAL = threading.RLock()


def active():
    return True


def home():
    return Path(os.environ.get("PDC_HOME", "/config"))


def keys():
    return Path(os.environ.get("PDC_KEY_ROOT", "/run/secrets"))


def gui():
    return os.environ.get("PDC_GUI") == "1"


def key_file(role):
    return (keys() / role if gui() else keys()) / ("pdc_" + role)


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
    return dump(["pdc-v2", role])


def _cipher(role):
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM

    return AESGCM(read(key_file(role)))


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


def telegram_record(token, chat):
    import re

    if not token and not chat:
        return {"token": "", "chat": ""}
    if not re.fullmatch(r"[0-9]{5,15}:[A-Za-z0-9_-]{20,100}", token) or not re.fullmatch(
        r"-?[0-9]{1,20}|@[a-zA-Z0-9_]{5,40}", chat
    ):
        raise ValueError("Bot-Token und Empfänger prüfen. Beide zusammen angeben.")
    return {"token": token, "chat": chat}
