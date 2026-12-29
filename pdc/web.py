"""Local PDC WSGI application. Authenticated previews only, no client-provided filesystem paths."""

import contextlib
import hashlib
import hmac
import io
import json
import os
import re
import secrets
import threading
from html import escape as e
from pathlib import Path
from urllib.parse import parse_qs

from PIL import Image

from . import auth, login
from . import core as C
from . import plans as P
from . import quality as Q
from . import settings as S
from . import vault as V
from . import views as UI
from . import writer as W

DECODE = threading.Semaphore(1)
PAGES = {
    "/": UI.dashboard,
    "/events": UI.events,
    "/pairs": UI.pairs,
    "/import": UI.transfer,
    "/quarantine": UI.quarantine,
    "/settings": lambda c, t, q: S.page(c, t),
    "/plan": UI.plan,
    "/compare": lambda c, t, q: (
        '<a href="/pairs">Zurück zu den Vergleichen</a><h1>Bildvergleich</h1>'
        + UI.pair(c, q.get("key", ""), t, True)
    ),
    "/restore": lambda c, t, q: UI.restore(c, t, q.get("mid", "")),
}


def fields():
    names = {
        "csrf",
        "op",
        "user",
        "username",
        "password",
        "code",
        "new",
        "again",
        "confirm",
        "chat",
        "token",
        "key",
        "mid",
        "choice",
        "folder",
        "source",
        "folders",
        "keep",
        "phrase",
        "mode",
        "period",
        "hour",
        "weekday",
        "age",
        "gb",
        "delay",
        "radius",
        "zoom",
        "collision",
        "simulate",
        "retention",
        "purge",
        "purgeword",
        "forget",
        "MAIN",
        "TARGET",
        "QUARANTINE",
    }
    for k in S.VARIANTS:
        names.update(["v_" + k, "risk_" + k])
    for k in S.TOPICS:
        names.add("t_" + k)
    last = 0
    for lib in C.layout()["roots"]:
        names.update(("lock_" + lib, "auto_" + lib))
        if lib != "main":
            last = max(last, int(lib[1:]))
            names.add("SECONDARY_" + lib[1:])
    names.add("SECONDARY_" + str(last + 1))
    return names


def preview(c, q, env, respond):
    with contextlib.ExitStack() as stack:
        if "mid" in q:
            j = W.journal_row(c, q["mid"])
            base, path = C.PHOTOS, j["original"]
            if q.get("which") == "q":
                base = C.QUARANTINE
                path = j["dest"] + "/" + json.loads(j["parts"])[0]["dst"]
            elif q.get("which") != "current":
                raise ValueError("Auswahl prüfen.")
            sig = None
        else:
            row = c.execute(
                "SELECT * FROM files WHERE rowid=? AND sha=? AND present=1 AND error IS NULL",
                (q.get("i"), q.get("sha")),
            ).fetchone()
            if not row:
                raise ValueError("Bild nicht mehr vorhanden.")
            base, path, sig = C.PHOTOS, row["path"], C.row_sig(row)
        f = stack.enter_context(C.open_photo(base, path))
        before = os.fstat(f.fileno())
        if before.st_nlink != 1 or (sig and C.signature(before) != sig):
            raise ValueError("Datei geändert.")
        ext = Path(path).suffix.lower()
        if ext in C.MOVIES:
            types = {
                ".mov": "video/quicktime",
                ".mkv": "video/x-matroska",
                ".webm": "video/webm",
                ".avi": "video/x-msvideo",
                ".mpg": "video/mpeg",
                ".mpeg": "video/mpeg",
                ".3gp": "video/3gpp",
                ".mts": "video/mp2t",
            }
            length = before.st_size
            header = env.get("HTTP_RANGE", "")
            start, end = 0, length - 1
            if header:
                match = re.fullmatch(r"bytes=([0-9]{0,18})-([0-9]{0,18})", header)
                if not match or not any(match.groups()):
                    return respond(b"", "416 Range Not Satisfiable")
                a, b = match.groups()
                start = int(a) if a else max(0, length - int(b))
                if a and b:
                    end = min(end, int(b))
            if start > end:
                return respond(
                    b"", "416 Range Not Satisfiable", [("Content-Range", "bytes */" + str(length))]
                )
            end = min(end, start + 4 * 1024**2 - 1) if header else end
            extra = [("Accept-Ranges", "bytes")]
            if header:
                extra.append(("Content-Range", f"bytes {start}-{end}/{length}"))
            f.seek(start)
            if header or length <= 4 * 1024**2:
                return respond(
                    f.read(end - start + 1),
                    "206 Partial Content" if header else "200 OK",
                    extra,
                    types.get(ext, "video/mp4"),
                )
            stream = os.fdopen(os.dup(f.fileno()), "rb")
            try:
                return respond(
                    b"", extra=extra, mime=types.get(ext, "video/mp4"), stream=stream, size=length
                )
            except BaseException:
                stream.close()
                raise
        if ext not in C.IMAGE_EXT:
            raise ValueError("Vorschau nicht verfügbar.")
        with DECODE:
            rgb, *_ = Q.decode(f, 1600 if q.get("large") == "1" else 840)
            buf = io.BytesIO()
            Image.fromarray(rgb).save(buf, "JPEG", quality=89)
        return respond(buf.getvalue(), mime="image/jpeg")


def action(c, env, f, csrf, redirect, respond):
    op = f.get("op")
    key = f.get("key", "")
    target = "/"
    if op == "logout":
        return redirect("/login?state=logout", [auth.STORE.logout(env)])
    if op == "paths":
        lines = []
        for k, v in sorted(f.items()):
            if k in ("MAIN", "TARGET", "QUARANTINE") or k.startswith("SECONDARY_"):
                if v and (
                    not v.isprintable() or not v.startswith("/") or any(i in v for i in "'$\\#\"")
                ):
                    raise ValueError("Absoluten Pfad ohne Sonderzeichen einsetzen.")
                lines.append(k + "='" + v + "'")
        return respond(
            (
                "# Nur ein Vorschlag. Auf dem Host vor Übernahme prüfen.\n"
                + "\n".join(lines)
                + "\n"
            ).encode(),
            extra=[("Content-Disposition", "attachment; filename=env-vorschlag.txt")],
            mime="text/plain; charset=utf-8",
        )
    if op in ("mode", "password", "save", "ack"):
        S.need(
            auth.STORE.reauthenticate(env, f.get("password", "")),
            "Aktuelles Passwort prüfen oder eine Minute warten.",
        )
    lock = (
        contextlib.nullcontext
        if op in ("scan", "pause", "resume")
        else lambda: C.operation_lock(False)
    )
    with lock():
        if op == "scan":
            C.set_setting(c, "scan", 1)
        elif op == "pause":
            C.set_setting(c, "paused", 1)
            C.event(c, "Pause angefordert")
        elif op == "resume":
            C.set_setting(c, "paused", 0)
            C.set_setting(c, "scan", 1)
        elif op == "ack":
            S.need(
                C.setting(c, "attention") and f.get("phrase") == "GEPRÜFT",
                "Sicherheitsstopp und Kontrollwort prüfen.",
            )
            c.execute(
                "UPDATE journal SET status='manuell_geprüft' WHERE status IN ('preparing','copied','published','retiring','purging')"
            )
            C.set_setting(c, "attention", "")
            C.set_setting(c, "verified", "")
            C.set_setting(c, "reconcile", 1)
            C.set_setting(c, "scan", 1)
            C.event(c, "Sicherheitsstopp nach manueller Prüfung quittiert")
        elif op == "mode":
            S.change(c, f)
            target = "/settings"
        elif op == "save":
            S.update(c, f)
            target = "/settings"
        elif op == "password":
            S.need(f.get("new") == f.get("again"), "Passwörter stimmen nicht überein.")
            V.save("ui", V.login_record(V.account()["user"], f.get("new", "")))
            return redirect("/login?state=changed", [auth.STORE.logout(env)])
        elif op in ("manual", "group", "export", "restore"):
            if op == "export":
                plan = P.export(c, f.get("source", ""), f.get("folders", ""))
            elif op == "restore":
                plan = P.restore(c, f.get("mid"), f.get("choice"), f.get("folder", ""))
            else:
                plan = P.manual(c, key, f.get("keep"), whole=op == "group")
            target = "/plan?key=" + plan
        elif op == "retain":
            P.retain(c, key)
            target = "/pairs"
        elif op == "approve":
            P.approve(c, key)
        else:
            raise ValueError("Aktion nicht verfügbar.")
        c.commit()
    return redirect(target)


def stream_file(f, n):
    with f:
        while n:
            block = f.read(min(128 * 1024, n))
            if not block:
                break
            yield block
            n -= len(block)


def application(env, send):
    path = env.get("PATH_INFO", "/")
    method = env["REQUEST_METHOD"]
    nonce = secrets.token_urlsafe(24)

    def respond(
        data, status="200 OK", extra=(), mime="text/html; charset=utf-8", stream=None, size=0
    ):
        if isinstance(data, str):
            data = data.encode()
        headers = [
            ("Content-Type", mime),
            ("Content-Length", str(size if stream else len(data))),
            ("Cache-Control", "private, no-store"),
            ("X-Content-Type-Options", "nosniff"),
            ("X-Frame-Options", "DENY"),
            ("Referrer-Policy", "same-origin"),
            ("Cross-Origin-Resource-Policy", "same-origin"),
            (
                "Content-Security-Policy",
                f"default-src 'none'; script-src 'nonce-{nonce}'; style-src 'unsafe-inline'; img-src 'self'; media-src 'self'; form-action 'self'; frame-ancestors 'none'; base-uri 'none'",
            ),
        ]
        send(status, headers + list(extra))
        if stream is not None:
            if method == "HEAD":
                stream.close()
            else:
                return stream_file(stream, size)
        return [data] if method != "HEAD" else []

    def redirect(to, extra=()):
        return respond(b"", "303 See Other", [("Location", to), *extra])

    def error(text, status="400 Bad Request"):
        return respond(
            UI.frame(
                "",
                "<section><h1>Aktion angehalten</h1><p>"
                + e(text)
                + '</p><a href="/">Zur Übersicht</a></section>',
            ),
            status,
        )

    try:
        if method not in ("GET", "HEAD", "POST"):
            return respond(b"", "405 Method Not Allowed")
        if path == "/health":
            return respond(b"OK", mime="text/plain")
        secure = env.get("wsgi.url_scheme") == "https"
        if C.flag("HTTPS_REQUIRED") and not secure:
            return error("Für diesen Zugang ist HTTPS erforderlich.", "403 Forbidden")
        if method == "POST" and (not auth.same_origin(env) or path not in ("/action", "/login")):
            return error("Anfrage abgelehnt.", "403 Forbidden")
        q = {k: v[0] for k, v in parse_qs(env.get("QUERY_STRING", ""), max_num_fields=12).items()}
        f = auth.parse_form(env, fields(), 65536) if method == "POST" else {}
        if not (V.home() / "ui/settings.json").exists():
            token, headers = auth.STORE.challenge(env)
            if method == "POST":
                if (
                    path != "/action"
                    or f.get("op") not in ("setup", "unlock")
                    or headers
                    or not hmac.compare_digest(token.encode(), f.get("csrf", "").encode())
                ):
                    return error("Einrichtung erneut öffnen.", "403 Forbidden")
                if f["op"] == "unlock":
                    supplied = hashlib.sha256(f.get("code", "").encode()).hexdigest()
                    S.need(
                        hmac.compare_digest(supplied, C.layout()["bootstrap"]),
                        "Einrichtungscode prüfen.",
                    )
                    return respond(UI.frame("", S.setup(token, f["code"])))
                with C.operation_lock(False), C.db() as c:
                    S.initial(c, f)
                return redirect("/login")
            warning = (
                ""
                if secure
                else '<p class="warn">HTTP ist unverschlüsselt. Verwende für Zugangsdaten einen geschützten Zugang.</p>'
            )
            return respond(UI.frame("", warning + S.welcome(token)), extra=headers)
        if path == "/login":
            state = q.get("state", "")
            headers = []
            if method == "POST":
                state, headers = auth.STORE.login(env, f)
                if state == "success":
                    return redirect("/", headers)
            token, more = auth.STORE.challenge(env)
            return respond(
                login.page(token, nonce, secure, state),
                "429 Too Many Requests" if state == "limited" else "200 OK",
                headers + more,
            )
        session = auth.STORE.lookup(env)
        if not session:
            return redirect("/login?state=expired" if auth.STORE.has_cookie(env) else "/login")
        if method == "POST" and not session.valid_csrf(f.get("csrf", "")):
            return error("Formular erneut öffnen.", "403 Forbidden")
        if not auth.STORE.touch(env, session):
            return redirect("/login?state=expired")
        with C.db() as c:
            if method == "POST":
                return action(c, env, f, session.csrf, redirect, respond)
            if path == "/media":
                return preview(c, q, env, respond)
            if path not in PAGES:
                return respond(b"", "404 Not Found")
            c.execute("BEGIN")
            page = UI.notices(c) + PAGES[path](c, session.csrf, q)
            return respond(UI.frame(path, page, session.csrf, C.policy(c)["zoom"]))
    except BlockingIOError:
        return error(
            "Ein Scan oder Schreibauftrag läuft. Warte bis zum Abschluss oder pausiere den Scan.",
            "409 Conflict",
        )
    except (ValueError, auth.BadForm) as exc:
        return error(str(exc)[:240] if path != "/media" else "Vorschau nicht verfügbar.")
    except Exception as exc:  # noqa: BLE001 - role boundary, do not leak paths or access data
        C.LOG.error("Anfrage fehlgeschlagen · %s", type(exc).__name__)
        return error("Daten nicht verfügbar. Prüfe das Serverprotokoll.", "503 Service Unavailable")
