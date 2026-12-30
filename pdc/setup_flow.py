"""Single-use first-run forms, independent of the media operation lock."""

import contextlib
import fcntl
import hmac
import os
import sqlite3
from html import escape

from . import auth
from . import core as C
from . import settings as S
from . import vault as V
from . import views as UI

ACTIONS = ("unlock", "setup", "cancel_setup")
PROGRESS = """
<section id="saving" role="status" tabindex="-1">
<h1>Einrichtung wird gespeichert</h1>
<p>PDC speichert dein Konto und deine Einstellungen. Die Anmeldung öffnet sich anschließend automatisch.</p>
<progress aria-label="Einrichtung wird gespeichert"></progress>
<p>Der Fotovergleich startet danach im Hintergrund. Du kannst dich schon vorher anmelden.</p>
<a href="/setup/status">Status prüfen</a></section>"""

# Normal form POST also works without JavaScript. No secrets go into URLs or storage.
SCRIPT = """
const form = document.querySelector('#steps form');
const steps = document.getElementById('steps');
const saving = document.getElementById('saving');
history.replaceState(null, '', '/setup/status');
form.addEventListener('submit', event => {
  if (steps.hidden) { event.preventDefault(); return; }
  form.querySelector('button').disabled = true;
  steps.hidden = true;
  saving.hidden = false;
  saving.focus();
  scrollTo(0, 0);
});
addEventListener('pagehide', () => { steps.hidden = true; });
addEventListener('pageshow', event => {
  if (event.persisted) location.replace('/setup/status');
});
"""


@contextlib.contextmanager
def guard(write):
    # The directory is a stable inode across atomic settings.json replacements.
    fd = os.open(V.home() / "ui", os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        try:
            # Never drop a valid submission because a short status read is active.
            fcntl.flock(fd, fcntl.LOCK_EX if write else fcntl.LOCK_SH | fcntl.LOCK_NB)
        except BlockingIOError:
            yield False
        else:
            yield True
    finally:
        os.close(fd)


def editor(csrf, ticket, nonce, previous=None, message=""):
    notice = ""
    if message:
        notice = (
            '<section class="warn" role="alert"><h2>Bitte prüfe deine Angaben</h2><p>'
            + escape(message)
            + "</p>Gib das Passwort und gegebenenfalls die Telegram-Daten erneut ein.</section>"
        )
    return UI.frame(
        "",
        '<div id="steps">'
        + notice
        + S.setup(csrf, ticket, previous)
        + "</div>"
        + PROGRESS.replace('<section id="saving"', '<section id="saving" hidden')
        + f'<script nonce="{nonce}">{SCRIPT}</script>',
    )


def opened(owner, csrf):
    release = ""
    if owner:
        release = (
            "<p>Hast du das erste Fenster geschlossen? Du kannst das ungespeicherte Formular "
            "hier freigeben. Deine bisherigen Eingaben verfallen dabei.</p>"
            + S.start(csrf, "cancel_setup")
            + '<button class="alt">Ungespeichertes Formular freigeben</button></form>'
        )
    return UI.frame(
        "",
        "<section><h1>Einrichtung bereits geöffnet</h1><p>Schließe die Einrichtung im ersten "
        "Fenster ab. Die Anmeldung öffnet sich hier danach automatisch.</p>"
        "<p>Ein ungenutztes Formular wird nach zehn Minuten freigegeben.</p>"
        + release
        + '<a href="/setup/status">Status prüfen</a></section>',
        refresh_setup=True,
    )


def notice(title, message, link, label):
    return UI.frame(
        "", f'<section><h1>{title}</h1><p>{message}</p><a href="{link}">{label}</a></section>'
    )


def handle(env, path, f, nonce, respond, redirect):
    """Gate all first-run entry points, leaving authenticated pages on their fast path."""
    op = f.get("op") if path == "/action" else None
    status = path == "/setup/status"
    account = V.home() / "ui/settings.json"
    if (
        account.exists()
        and not status
        and op not in ACTIONS
        and path != "/login"
        and (path != "/" or auth.STORE.has_cookie(env))
    ):
        return None
    try:
        with guard(op in ACTIONS) as acquired:
            if not acquired:
                return respond(UI.frame("", PROGRESS, refresh_setup=True))
            if not C.database().is_file():
                raise RuntimeError("Index fehlt")
            with C.db() as c:
                ready = C.setting(c, "setup") == "1"
                if ready != account.exists():
                    C.LOG.error("Einrichtung unvollständig · Konto und Index prüfen")
                    return respond(
                        notice(
                            "Einrichtung unvollständig",
                            "Konto und Index passen nicht zusammen. PDC schützt die gespeicherten "
                            "Daten. Prüfe das Webprotokoll und die Sicherung, bevor du fortfährst.",
                            "/setup/status",
                            "Erneut prüfen",
                        ),
                        "503 Service Unavailable",
                    )
                if ready:
                    if status or op in ACTIONS:
                        return redirect("/login?state=ready")
                    return None
                return pending(c, env, op, f, nonce, status, respond, redirect)
    except (OSError, sqlite3.Error, RuntimeError) as exc:
        C.LOG.error("Einrichtung · Speicher und Index prüfen · %s", type(exc).__name__)
        return respond(
            notice(
                "Einrichtung konnte nicht geprüft werden",
                "Prüfe den Speicherplatz, die Ordnerrechte und das Protokoll von web. "
                "Sende das Formular nicht erneut, bis du den Status geprüft hast.",
                "/setup/status",
                "Status prüfen",
            ),
            "503 Service Unavailable",
        )


def pending(c, env, op, f, nonce, status, respond, redirect):
    lease = S.reservation(c)
    # Anonymous status polling must never evict a live form from the bounded store.
    csrf, headers = auth.STORE.challenge(env, create=not lease and not status)
    valid = (
        bool(csrf)
        and not headers
        and hmac.compare_digest(csrf.encode(), f.get("csrf", "").encode())
    )
    if lease:
        owner = bool(csrf) and hmac.compare_digest(lease[0], C.fingerprint(csrf))
        if owner and valid and op == "cancel_setup":
            C.set_setting(c, "setup_form", "")
            c.commit()
            return redirect("/")
        ticket = f.get("ticket", "")
        if not (owner and valid and op == "setup" and S.valid_ticket(lease, csrf, ticket)):
            return respond(opened(owner, csrf))
        try:
            S.initial(c, f)
        except ValueError as exc:
            c.rollback()
            if (V.home() / "ui/settings.json").exists() or not S.reservation(c):
                return redirect("/setup/status")
            ticket = S.issue_ticket(c, csrf, lease[2])
            c.commit()
            return respond(editor(csrf, ticket, nonce, f, str(exc)[:240]), "400 Bad Request")
        c.commit()
        return redirect("/login?state=ready")
    if status or op in ("setup", "cancel_setup"):
        return respond(
            notice(
                "Kein aktives Formular",
                "Die Einrichtung ist noch nicht abgeschlossen. Öffne sie erneut mit deinem Einrichtungscode.",
                "/",
                "Zur Codeeingabe",
            )
        )
    warning = (
        ""
        if env.get("wsgi.url_scheme") == "https"
        else (
            '<p class="warn">HTTP ist unverschlüsselt. Verwende für Zugangsdaten einen geschützten Zugang.</p>'
        )
    )
    if env["REQUEST_METHOD"] == "POST":
        if op != "unlock" or not valid:
            return respond(
                notice("Seite abgelaufen", "Öffne die Codeeingabe erneut.", "/", "Zur Codeeingabe"),
                "403 Forbidden",
            )
        token, fresh = auth.STORE.challenge(env, renew=True)
        try:
            ticket = S.reserve(c, token, f.get("code", ""))
        except ValueError:
            warning += '<p class="warn" role="alert">Bitte prüfe deinen Einrichtungscode.</p>'
            return respond(UI.frame("", warning + S.welcome(csrf)), "400 Bad Request")
        content = editor(token, ticket, nonce)
        c.commit()
        return respond(content, extra=fresh)
    return respond(UI.frame("", warning + S.welcome(csrf)), extra=headers)
