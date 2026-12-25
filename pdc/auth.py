"""Form authentication for one Gunicorn worker with multiple threads.

All state is bounded and worker-local. A worker restart revokes every session.
Only random opaque identifiers go into cookies. No user or session data in SQLite.
"""

import hmac
import math
import os
import re
import secrets
import threading
import time
from collections import OrderedDict
from dataclasses import dataclass
from urllib.parse import parse_qs

from . import core as C
from . import vault

LOGIN_TTL = 600
ABSOLUTE_TTL = 8 * 3600
MAX_SESSIONS = 64
MAX_CHALLENGES = 256
TOKEN = re.compile(r"[A-Za-z0-9_-]{43}")
_CREDENTIAL_KEY = secrets.token_bytes(32)


def credentials():
    if vault.active():
        rec = vault.account()
        return rec["user"], rec["salt"] + rec["scrypt"]
    user = os.getenv("WEB_USER", "admin")
    password = C.secret("WEB_PASSWORD")
    if (
        ":" in user
        or not user
        or not user.isprintable()
        or not password.isprintable()
        or len(password.strip()) < 16
        or password.startswith("CHANGE_ME")
    ):
        raise RuntimeError("WEB_PASSWORD muss mindestens 16 Zeichen haben. Platzhalter ersetzen.")
    return user, password


def idle_seconds():
    return 60 * C.integer("SESSION_IDLE_MINUTES", 30, 1, 480)


def _identity(user, password):
    # A rotated secret file invalidates existing sessions without retaining its contents.
    return hmac.digest(_CREDENTIAL_KEY, user.encode() + b"\0" + password.encode(), "sha256")


def _scope(env):
    return env.get("wsgi.url_scheme", "http"), env.get("HTTP_HOST", "").lower()


def same_origin(env):
    # Some clients do not include Origin. Every POST also needs a synchronizer token.
    if env.get("HTTP_SEC_FETCH_SITE") not in (None, "same-origin", "none"):
        return False
    scheme, host = _scope(env)
    origin = env.get("HTTP_ORIGIN")
    return origin is None or (bool(host) and origin.lower() == f"{scheme}://{host}")


def _name(env, login=False):
    secure = _scope(env)[0] == "https"
    prefix = "__Host-" if secure else ""
    kind = "login" if login else "session"
    return f"{prefix}pdc_{kind}_{C.integer('WEB_PORT', 8096, 1, 65535)}"


def _read_cookie(env, login=False):
    name = _name(env, login)
    values = []
    for field in env.get("HTTP_COOKIE", "").split(";"):
        key, _, value = field.strip().partition("=")
        if key == name:
            values.append(value)
    return values[0] if len(values) == 1 and TOKEN.fullmatch(values[0]) else ""


def _cookie(env, token, *, login=False):
    flags = "; Path=/; HttpOnly; SameSite=Strict"
    if _scope(env)[0] == "https":
        flags += "; Secure"
    if not token:
        flags += "; Max-Age=0"
    elif login:
        flags += f"; Max-Age={LOGIN_TTL}"
    return "Set-Cookie", f"{_name(env, login)}={token}{flags}"


class BadForm(ValueError):
    """Malformed request with no user input in the error message."""


def parse_form(env, fields, limit=16384, *, multiple=None):
    try:
        n = int(env.get("CONTENT_LENGTH") or "0")
        if not 0 < n <= limit or (
            env.get("CONTENT_TYPE", "").split(";", 1)[0].strip().lower()
            != "application/x-www-form-urlencoded"
        ):
            raise BadForm()
        raw = env["wsgi.input"].read(n)
        if len(raw) != n:
            raise BadForm()
        parsed = parse_qs(
            raw.decode("utf-8"),
            keep_blank_values=True,
            max_num_fields=len(fields) + (255 if multiple else 0),
            strict_parsing=True,
            errors="strict",
        )
        if set(parsed) - fields or any(
            len(values) != 1 for k, values in parsed.items() if k != multiple
        ):
            raise BadForm()
        return {key: values if key == multiple else values[0] for key, values in parsed.items()}
    except (ValueError, OverflowError, TypeError) as exc:
        raise BadForm("Ungültiges Formular. Seite neu laden.") from exc


@dataclass
class Session:
    scope: tuple
    identity: bytes
    csrf: str
    started: float
    last: float

    def remaining(self, now):
        return min(self.last + idle_seconds(), self.started + ABSOLUTE_TTL) - now

    def valid_csrf(self, submitted):
        return hmac.compare_digest(self.csrf.encode(), submitted.encode())


class SessionStore:
    """Pre-login challenges and authenticated sessions have separate pools."""

    def __init__(self):
        self.lock = threading.Lock()
        self.pending = OrderedDict()
        self.active = OrderedDict()
        self.failures = OrderedDict()

    def challenge(self, env):
        with self.lock:
            now = time.monotonic()
            key = _read_cookie(env, login=True)
            record = self.pending.get(key)
            if record and record[0] == _scope(env) and record[1] > now:
                return record[2], []
            key = secrets.token_urlsafe(32)
            csrf = secrets.token_urlsafe(32)
            self.pending[key] = (_scope(env), now + LOGIN_TTL, csrf)
            if len(self.pending) > MAX_CHALLENGES:
                self.pending.popitem(last=False)
            return csrf, [_cookie(env, key, login=True)]

    def login(self, env, form):
        source = env.get("REMOTE_ADDR", "local")
        user, password = credentials()
        with self.lock:
            now = time.monotonic()
            key = _read_cookie(env, login=True)
            record = self.pending.get(key)
            if (
                not record
                or record[0] != _scope(env)
                or record[1] <= now
                or not hmac.compare_digest(record[2].encode(), form.get("csrf", "").encode())
            ):
                return "stale", []
            attempts = [t for t in self.failures.get(source, ()) if now - t < 60]
            if len(attempts) >= 8:
                wait = max(1, math.ceil(attempts[0] + 60 - now))
                return "limited", [("Retry-After", str(wait))]
            correct_user = hmac.compare_digest(form.get("username", "").encode(), user.encode())
            correct_password = (
                vault.check_password(
                    form.get("password", ""), {"salt": password[:32], "scrypt": password[32:]}
                )
                if vault.active()
                else hmac.compare_digest(form.get("password", "").encode(), password.encode())
            )
            if not (correct_user and correct_password):
                self.failures[source] = attempts + [now]
                self.failures.move_to_end(source)
                if len(self.failures) > 1024:
                    self.failures.popitem(last=False)
                return "wrong", []
            self.failures.pop(source, None)
            del self.pending[key]
            self.active.pop(_read_cookie(env), None)
            for stale in [k for k, s in self.active.items() if s.remaining(now) <= 0]:
                del self.active[stale]
            if len(self.active) >= MAX_SESSIONS:
                self.active.popitem(last=False)
            sid = secrets.token_urlsafe(32)
            self.active[sid] = Session(
                _scope(env), _identity(user, password), secrets.token_urlsafe(32), now, now
            )
            return "success", [_cookie(env, "", login=True), _cookie(env, sid)]

    def reauthenticate(self, env, candidate):
        source = env.get("REMOTE_ADDR", "local")
        with self.lock:
            now = time.monotonic()
            attempts = [t for t in self.failures.get(source, ()) if now - t < 60]
            if len(attempts) >= 8:
                return False
            if not vault.check_password(candidate):
                self.failures[source] = attempts + [now]
                self.failures.move_to_end(source)
                if len(self.failures) > 1024:
                    self.failures.popitem(last=False)
                return False
            self.failures.pop(source, None)
            return True

    def lookup(self, env):
        sid = _read_cookie(env)
        if not sid:
            return None
        identity = _identity(*credentials())
        with self.lock:
            now = time.monotonic()
            session = self.active.get(sid)
            if not session or session.scope != _scope(env):
                return None
            if session.remaining(now) <= 0 or not hmac.compare_digest(session.identity, identity):
                del self.active[sid]
                return None
            return session

    def touch(self, env, session):
        sid = _read_cookie(env)
        with self.lock:
            now = time.monotonic()
            if self.active.get(sid) is not session or session.remaining(now) <= 0:
                return False
            session.last = now
            self.active.move_to_end(sid)
            return True

    def logout(self, env):
        with self.lock:
            self.active.pop(_read_cookie(env), None)
        return _cookie(env, "")

    @staticmethod
    def has_cookie(env):
        return bool(_read_cookie(env))


STORE = SessionStore()
