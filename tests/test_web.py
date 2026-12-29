import json
import re
import secrets
import threading
from concurrent.futures import ThreadPoolExecutor
from http.cookies import SimpleCookie
from io import BytesIO
from unittest.mock import patch
from urllib.parse import urlencode

from support import C, Fixture, H

from pdc import auth, web
from pdc import settings as S
from pdc import vault as V
from pdc.__main__ import report_writer


class Web(Fixture):
    def setUp(self):
        super().setUp()
        self.cookies = {}
        self.secret = secrets.token_urlsafe(24)
        self.stack.enter_context(patch.object(auth, "STORE", auth.SessionStore()))

    def request(self, url, fields=None, other=False):
        path, _, query = url.partition("?")
        data = urlencode(fields or {}).encode()
        env = {
            "wsgi.url_scheme": "http",
            "HTTP_HOST": "localhost",
            "HTTP_ORIGIN": "http://other" if other else "http://localhost",
            "PATH_INFO": path,
            "QUERY_STRING": query,
            "wsgi.input": BytesIO(data),
            "CONTENT_LENGTH": str(len(data)),
            "CONTENT_TYPE": "application/x-www-form-urlencoded",
            "HTTP_COOKIE": "; ".join(k + "=" + v for k, v in self.cookies.items()),
            "REQUEST_METHOD": "POST" if fields is not None else "GET",
        }

        def response(status, headers):
            self.status = int(status[:3])
            self.headers = dict(headers)
            for k, v in headers:
                if k == "Set-Cookie":
                    jar = SimpleCookie(v)
                    for key, x in jar.items():
                        self.cookies[key] = x.value

        body = b"".join(web.application(env, response))
        if self.headers["Content-Type"].startswith("image"):
            return body
        text = body.decode()
        match = re.search(r'name="csrf" value="([^"]+)"', text)
        if match:
            self.csrf = match[1]
        return text

    def post(self, op, **kw):
        return self.request("/action", dict(op=op, csrf=self.csrf, **kw))

    def unlock(self):
        self.assertIn("Willkommen", self.request("/"))
        page = self.post("unlock", code=self.code)
        self.assertIn("Bibliotheken prüfen", page)
        self.assertNotIn(self.code, page)
        return re.search(r'name="ticket" value="([^"]+)"', page)[1]

    def account(self):
        ticket = self.unlock()
        self.post(
            "setup",
            ticket=ticket,
            user="admin",
            new=self.secret,
            again=self.secret,
            confirm="1",
            auto_s1="1",
        )
        self.assertEqual(self.status, 303)
        self.assertIn("Anmelden", self.request("/login"))
        self.request("/login", {"username": "admin", "password": self.secret, "csrf": self.csrf})
        self.assertEqual(self.status, 303)
        self.assertIn("read only, nicht verändern", self.request("/"))

    def other_window(self):
        other = Web()
        other.cookies = self.cookies.copy()
        other.csrf = self.csrf
        return other

    def finish(self, ticket, **kwargs):
        params = {
            "ticket": ticket,
            "user": "admin",
            "new": self.secret,
            "again": self.secret,
            "confirm": "1",
        }
        return self.post("setup", **(params | kwargs))

    def test_concurrent_finish_and_status_until_commit(self):
        ticket = self.unlock()
        second = self.other_window()
        second.secret = self.secret
        entered = threading.Event()
        release = threading.Event()
        original = V.save

        def slow_save(*args):
            original(*args)
            entered.set()
            if not release.wait(10):
                raise AssertionError("test gate timeout")

        observer = self.other_window()
        with patch.object(V, "save", side_effect=slow_save) as save, ThreadPoolExecutor(2) as pool:
            with C.operation_lock(False):
                first = pool.submit(self.finish, ticket)
                try:
                    self.assertTrue(entered.wait(5))
                    replay = pool.submit(second.finish, ticket, user="second")
                    for url in ("/", "/login", "/setup/status"):
                        page = observer.request(url)
                        self.assertIn("Einrichtung wird gespeichert", page)
                        self.assertIn("<progress", page)
                        self.assertNotIn("Aktion angehalten", page)
                        self.assertNotIn('name="ticket"', page)
                        self.assertNotIn('id="username"', page)
                finally:
                    release.set()
                first.result(timeout=5)
                replay.result(timeout=5)
            self.assertEqual(save.call_count, 1)
        for browser in (self, second):
            self.assertEqual(browser.headers["Location"], "/login?state=ready")
        self.assertEqual(V.account()["user"], "admin")
        self.assertIn("Einrichtung abgeschlossen", observer.request("/login?state=ready"))
        for op in ("setup", "unlock", "cancel_setup"):
            observer.post(op, ticket=ticket, code=self.code)
            self.assertEqual(observer.headers["Location"], "/login?state=ready")
        with C.db() as c:
            self.assertEqual(C.setting(c, "setup"), "1")
            self.assertFalse(C.setting(c, "setup_form"))
            self.assertEqual(
                c.execute(
                    "SELECT COUNT(*) FROM events WHERE message LIKE 'Einrichtung bestätigt%'"
                ).fetchone()[0],
                1,
            )

    def test_one_form_across_tabs_browsers_and_stale_tickets(self):
        self.request("/")
        other = self.other_window()
        other.cookies = {}
        other.request("/")
        ticket = self.unlock()
        for text in (
            self.request("/"),
            self.post("unlock", code=self.code),
            other.post("unlock", code=self.code),
            other.post("cancel_setup"),
            other.post("setup", ticket=ticket),
            self.finish("invalid"),
        ):
            self.assertIn("Einrichtung bereits geöffnet", text)
            self.assertNotIn(ticket, text)
            self.assertNotIn('name="new"', text)
        self.post("cancel_setup")
        self.assertEqual(self.headers["Location"], "/")
        new = self.unlock()
        self.assertNotEqual(ticket, new)
        self.assertIn("bereits geöffnet", self.finish(ticket))
        self.assertFalse((V.home() / "ui/settings.json").exists())
        with patch.object(C, "now", return_value=C.now() + auth.LOGIN_TTL + 1):
            self.assertIn("Kein aktives Formular", self.finish(new))
            self.unlock()

    def test_status_polls_do_not_evict_first_browser(self):
        ticket = self.unlock()
        observer = self.other_window()
        observer.cookies = {}
        count = len(auth.STORE.pending)
        for _ in range(3):
            self.assertNotIn("cancel_setup", observer.request("/setup/status"))
        self.assertEqual(len(auth.STORE.pending), count)
        self.finish(ticket)
        self.assertEqual(self.status, 303)

    def test_invalid_input_retry_only_own_form_without_secrets(self):
        ticket = self.unlock()
        body = self.finish(ticket, again="not-equal")
        self.assertIn("Passwörter stimmen nicht", body)
        self.assertNotIn(self.secret, body)
        self.assertNotIn(self.code, body)
        self.assertNotIn(ticket, body)
        retry = re.search(r'name="ticket" value="([^"]+)"', body)[1]
        self.assertIn("bereits geöffnet", self.finish(ticket))
        self.finish(retry)
        self.assertEqual(self.headers["Location"], "/login?state=ready")

    def test_first_scan_private_and_idle_timeout(self):
        self.account()
        session = next(iter(auth.STORE.active.values()))
        last = session.last
        self.assertIn("vorgemerkt", json.loads(self.request("/scan/status"))["message"])
        self.assertEqual(last, session.last)
        with C.db() as c:
            C.set_setting(c, "scan", 0)
            C.set_setting(c, "progress", 12)
            c.execute("INSERT INTO runs VALUES('abc',?,NULL,'running','')", (C.now(),))
        self.assertIn("12", json.loads(self.request("/scan/status"))["message"])
        with C.db() as c:
            C.set_setting(c, "paused", 1)
        self.assertIsNone(json.loads(self.request("/scan/status"))["message"])
        self.post("logout")
        self.request("/scan/status")
        self.assertEqual(self.status, 303)

    def test_interrupted_setup_never_reopens_account(self):
        ticket = self.unlock()
        with patch.object(C, "event", side_effect=OSError()), self.assertLogs("pdc", level="ERROR"):
            self.assertIn("Status prüfen", self.finish(ticket))
            for url in ("/setup/status", "/login"):
                self.assertIn("Einrichtung unvollständig", self.request(url))
                self.assertEqual(self.status, 503)
            self.assertIn("Einrichtung unvollständig", self.post("unlock", code=self.code))
        self.assertEqual(V.account()["user"], "admin")

    def test_setup_login_csrf(self):
        self.request("/")
        self.post("unlock", code="invalid")
        self.assertEqual(self.status, 400)
        self.assertFalse((V.home() / "ui/settings.json").exists())
        self.account()
        for path in web.PAGES:
            if path not in ("/compare", "/restore", "/plan"):
                self.request(path)
                self.assertEqual(self.status, 200, path)
        self.request("/action", {"op": "pause", "csrf": self.csrf}, other=True)
        self.assertEqual(self.status, 403)
        self.request("/action", {"op": "pause", "csrf": "bad"})
        self.assertEqual(self.status, 403)
        self.post("pause")
        with C.db() as c:
            self.assertEqual(C.setting(c, "paused"), "1")
        self.post("resume")
        self.post("logout")
        self.request("/settings")
        self.assertEqual(self.status, 303)
        self.assertNotIn(self.secret, (V.home() / "ui/settings.json").read_text())
        self.assertNotIn(self.secret, H.ENV.read_text())

    def test_protected_preview_and_user_approval(self):
        self.account()
        self.options(age=0, secondary=[])
        self.duo()
        self.scan()
        x = self.request("/pairs")
        self.assertIn('class="keep"', x)
        self.assertIn('class="check"', x)
        key = re.search(r"/compare\?key=(\w+)", x)[1]
        url = re.search(r'src="(/media\?.*?)"', x)[1].replace("&amp;", "&")
        self.assertTrue(self.request(url).startswith(b"\xff\xd8"))
        self.assertIn("Bildvergleich", self.request("/compare?key=" + key))
        self.post("manual", key=key, keep="b")
        self.assertEqual(self.status, 400)
        self.post("manual", key=key, keep="a")
        self.assertEqual(self.status, 303)
        target = self.headers["Location"]
        self.assertIn("s1/new.jpg", self.request(target))
        self.assertEqual(self.pending(), 0)
        self.post("approve", key=target.split("=")[-1])
        self.assertEqual(self.pending(), 1)
        self.post("logout")
        self.request(url)
        self.assertEqual(self.status, 303)

    def test_mode_host_handshake(self):
        self.account()
        self.scan()
        params = {"mode": "auto", "password": self.secret, "confirm": "1"}
        self.post("mode", **params)
        self.assertEqual(self.status, 400)
        self.assertFalse(H.REQUEST.exists())
        self.post("mode", **params, phrase=S.MODE_PHRASE)
        self.assertEqual(self.status, 303)
        self.assertTrue(H.REQUEST.exists())
        d = H.parse(H.ENV.read_text())
        with patch.object(H, "dc") as dc:
            H.apply(d)
            self.assertEqual(
                dc.call_args.args,
                ("up", "-d", "--no-deps", "--force-recreate", "--no-build", "writer"),
            )
        with patch.dict("os.environ", {"MAIN_RO": d["MAIN_RO"], "EPOCH": d["EPOCH"]}), C.db() as c:
            report_writer(c, C.layout())
            self.assertTrue(C.main_writable(c))
            with self.assertRaises(ValueError):
                C.guard(c)
        self.post("mode", mode="manual", password=self.secret)
        self.assertEqual(self.status, 303)
        with C.db() as c:
            self.assertFalse(C.main_writable(c))
        with patch.object(H, "dc"):
            H.apply(d)
        self.assertEqual(d["MAIN_RO"], "true")

    def test_host_rejects_unsolicited_write(self):
        d = H.parse(H.ENV.read_text())
        self.assertEqual(H.compose_from_layout(H.verify(d)), H.PROJECT.read_bytes())
        d["MAIN_RO"] = "false"
        with self.assertRaises(ValueError):
            H.verify(d)
        d["MAIN_RO"] = "true"
        d["SECONDARY_1"] = d["MAIN"]
        with self.assertRaises(ValueError):
            H.validated(d)

    def test_telegram_ciphertext_and_outbox(self):
        token = "123456:" + secrets.token_urlsafe(29)
        chat = "12345679"
        ticket = self.unlock()
        self.post(
            "setup",
            ticket=ticket,
            user="admin",
            new=self.secret,
            again=self.secret,
            confirm="1",
            token=token,
            chat=chat,
        )
        self.assertEqual(self.status, 303)
        self.assertEqual(V.reveal("telegram")["token"], token)
        self.assertNotIn(token.encode(), (V.home() / "telegram/access.enc").read_bytes())
        self.assertNotIn(token, H.ENV.read_text())
        with C.db() as c:
            C.event(c, "private-name.jpg", "error")
        message = next(C.OUTBOX.glob("*.json")).read_text()
        self.assertNotIn("private-name", message)
        self.assertIn("error", message)
