"""Form authentication via the public WSGI endpoint. No network or real accounts."""

import base64
import io
import os
import re
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch
from urllib.parse import urlencode

from pdc import auth, web
from pdc import core as C


class Client:
    def __init__(self, scheme="http", host="pdc.test:8096"):
        self.cookies = {}
        self.scheme = scheme
        self.host = host

    def request(self, path="/", data=None, **options):
        request, _, query = path.partition("?")
        body = urlencode(data).encode() if data is not None else b""
        env = {
            "PATH_INFO": request,
            "QUERY_STRING": query,
            "REQUEST_METHOD": "POST" if data is not None else "GET",
            "HTTP_HOST": self.host,
            "wsgi.url_scheme": self.scheme,
            "HTTP_COOKIE": "; ".join(k + "=" + v for k, v in self.cookies.items()),
            "REMOTE_ADDR": "192.0.2.34",
            "CONTENT_TYPE": "application/x-www-form-urlencoded",
            "CONTENT_LENGTH": str(len(body)),
            "wsgi.input": io.BytesIO(body),
        }
        if data is not None:
            env["HTTP_ORIGIN"] = f"{self.scheme}://{self.host}"
        env.update(options)

        def start(status, items):
            self.status = int(status[:3])
            self.headers = dict(items)
            self.set_cookies = []
            for key, value in items:
                if key == "Set-Cookie":
                    self.set_cookies.append(value)
                    name, _, token = value.partition(";")[0].partition("=")
                    if token:
                        self.cookies[name] = token
                    else:
                        self.cookies.pop(name, None)

        self.body = b"".join(web.application(env, start)).decode()
        return self.status

    def token(self):
        return re.search(r'name="csrf" value="([^"]+)"', self.body)[1]


class SessionTests(unittest.TestCase):
    def setUp(self):
        folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.folder = folder
        self.enterContext(patch.object(auth, "STORE", auth.SessionStore()))
        self.enterContext(patch.object(C, "DATA", folder))
        self.enterContext(patch.object(C, "DB", folder / "db.sqlite3"))
        self.enterContext(patch.object(C, "PHOTOS", folder / "test-photos"))
        self.enterContext(patch.object(C, "QUARANTINE", folder / "test-quarantine"))
        C.PHOTOS.mkdir()
        self.user = "Testkonto ü"
        self.password = "Nur für Tests! #ä%+ &ABC"
        (folder / "password").write_text(self.password)
        self.enterContext(
            patch.dict(
                os.environ,
                {
                    "WEB_USER": self.user,
                    "WEB_PASSWORD_FILE": str(folder / "password"),
                    "WEB_PORT": "8096",
                    "SESSION_IDLE_MINUTES": "30",
                },
                clear=True,
            )
        )
        C.init_db()
        self.client = Client()

    def fields(self, client):
        self.assertEqual(client.request("/login"), 200)
        return {"username": self.user, "password": self.password, "csrf": client.token()}

    def login(self, client):
        data = self.fields(client)
        self.assertEqual(client.request("/login", data), 303)
        self.assertEqual(client.headers["Location"], "/")
        self.assertEqual(client.request(), 200)
        self.assertIn("Abmelden", client.body)
        self.assertIn("Exakter Scan", client.body)
        self.assertNotEqual(data["csrf"], client.token())
        return client.token()

    def test_public_page_is_not_browser_basic_auth(self):
        c = self.client
        basic = "Basic " + base64.b64encode((self.user + ":" + self.password).encode()).decode()
        self.assertEqual(c.request(HTTP_AUTHORIZATION=basic), 200)
        self.assertNotIn("WWW-Authenticate", c.headers)
        self.assertNotIn(self.password, c.body)
        self.assertNotIn(self.user, c.body)
        self.assertNotIn("Exakter Scan", c.body)
        self.assertIn('action="/login"', c.body)
        self.assertIn('autocomplete="current-password"', c.body)
        self.assertIn('method="post"', c.body)
        self.assertIn("unverschlüsselt", c.body)
        self.assertEqual(c.headers["Cache-Control"], "no-store")
        self.assertEqual(c.headers["X-Frame-Options"], "DENY")
        self.assertIn("frame-ancestors 'none'", c.headers["Content-Security-Policy"])
        self.assertEqual(c.request("/health"), 200)
        self.assertEqual(c.body, "ok")

    def test_private_routes_need_session(self):
        c = self.client
        for path in ("/pairs", "/quarantine", "/groups", "/jobs", "/errors"):
            self.assertEqual(c.request(path), 303)
            self.assertEqual(c.headers["Location"], "/login")
        for path in ("/preview", "/qpreview", "/session"):
            self.assertEqual(c.request(path), 403)
        for path in ("/action", "/confirm", "/logout"):
            self.assertEqual(c.request(path, {"action": "pause"}), 403)
        with C.db() as db:
            self.assertNotEqual(C.setting(db, "paused"), "1")
        self.assertEqual(c.request("/login", REQUEST_METHOD="PUT"), 405)

    def test_wrong_credentials_and_unchanged_response(self):
        c = self.client
        fields = self.fields(c)
        for key in ("username", "password"):
            self.assertEqual(c.request("/login", {**fields, key: "unbekannt"}), 403)
            self.assertIn("Benutzername oder Passwort ist falsch", c.body)
            self.assertNotIn("WWW-Authenticate", c.headers)
            self.assertNotIn(self.password, c.body)
            self.assertNotIn(self.user, c.body)
            self.assertFalse(auth.STORE.active)
        self.login(c)
        self.assertFalse(auth.STORE.failures)

    def test_login_csrf_expiry_and_cookie_rotation(self):
        c = self.client
        with patch.object(auth.time, "monotonic", return_value=10) as clock:
            fields = self.fields(c)
            self.assertEqual(Client().request("/login", fields), 403)
            self.assertEqual(c.request("/login", {**fields, "csrf": "wrong"}), 403)
            self.assertEqual(c.request("/login", fields, HTTP_ORIGIN="https://else.invalid"), 403)
            clock.return_value = 610
            self.assertEqual(c.request("/login", fields), 403)
            self.assertIn("Cookies zulassen", c.body)
            fields = self.fields(c)
            prior = c.cookies.copy()
            self.assertEqual(c.request("/login", fields), 303)
            self.assertEqual(len(c.cookies), 1)
            self.assertFalse(set(prior.values()) & set(c.cookies.values()))
            second = Client()
            second.cookies = prior
            self.assertEqual(second.request("/login", fields), 403)

    def test_duplicate_fields_and_invalid_login_form(self):
        c = self.client
        fields = self.fields(c)
        self.assertEqual(c.request("/login", list(fields.items()) + [("password", "extra")]), 400)
        for opts in (
            {"CONTENT_LENGTH": "90000"},
            {"CONTENT_LENGTH": "falsch"},
            {"CONTENT_TYPE": "application/json"},
            {"CONTENT_LENGTH": "-1"},
        ):
            self.assertEqual(c.request("/login", fields, **opts), 400)
        self.assertFalse(auth.STORE.active)

    def test_logout_revokes_the_server_session(self):
        c = self.client
        csrf = self.login(c)
        cookie = c.cookies.copy()
        self.assertEqual(c.request("/logout"), 405)
        self.assertEqual(c.request("/logout", {"csrf": "invalid"}), 403)
        self.assertEqual(c.request("/session"), 200)
        self.assertEqual(c.request("/logout", {"csrf": csrf}), 303)
        self.assertEqual(c.headers["Location"], "/login?status=logout")
        self.assertIn("Max-Age=0", c.set_cookies[-1])
        self.assertFalse(c.cookies)
        c.cookies = cookie
        self.assertEqual(c.request("/session"), 403)
        self.assertEqual(c.request("/action", {"csrf": csrf, "action": "pause"}), 403)
        self.assertFalse(auth.STORE.active)

    def test_lifetime_and_status_requests(self):
        c = self.client
        with patch.object(auth.time, "monotonic", return_value=1) as clock:
            self.login(c)
            self.assertEqual(c.request("/session"), 200)
            self.assertEqual(c.body, "1800")
            clock.return_value = 1800
            self.assertEqual(c.request("/session"), 200)
            self.assertEqual(c.body, "1")
            c.request("/health")
            clock.return_value = 1801
            self.assertEqual(c.request("/session"), 403)
            c.request("/")
            self.assertIn("abgelaufen", c.body)

    def test_activity_renewal_and_absolute_expiry(self):
        c = self.client
        with patch.object(auth.time, "monotonic", return_value=0) as clock:
            csrf = self.login(c)
            for now in range(1200, 28800, 1200):
                clock.return_value = now
                self.assertEqual(c.request("/session", {"csrf": csrf}), 200)
            clock.return_value = 28800
            self.assertEqual(c.request("/session", {"csrf": csrf}), 403)

    def test_no_session_cross_talk(self):
        a, b = self.client, Client()
        a_token, b_token = self.login(a), self.login(b)
        self.assertNotEqual(a_token, b_token)
        self.assertEqual(b.request("/action", {"csrf": a_token, "action": "pause"}), 403)
        self.assertEqual(b.request("/logout", {"csrf": a_token}), 403)
        self.assertEqual(
            a.request("/session", {"csrf": a_token}, HTTP_SEC_FETCH_SITE="cross-site"), 403
        )
        self.assertEqual(a.request("/logout", {"csrf": a_token}, HTTP_ORIGIN="null"), 403)
        self.assertEqual(a.request("/logout", {"csrf": a_token}), 303)
        self.assertEqual(b.request("/session"), 200)

    def test_secure_cookie_and_protocol_required(self):
        os.environ["HTTPS_REQUIRED"] = "true"
        self.assertEqual(self.client.request(), 403)
        self.assertFalse(self.client.cookies)
        self.assertEqual(self.client.request("/health"), 200)
        c = Client("https")
        data = self.fields(c)
        before = c.set_cookies[0]
        self.assertEqual(c.request("/login", data), 303)
        for cookie in [before, *c.set_cookies]:
            self.assertTrue(cookie.startswith("__Host-pdc_"))
            for part in ("; HttpOnly", "; Secure", "; SameSite=Strict", "; Path=/"):
                self.assertIn(part, cookie)
            self.assertNotIn("Domain=", cookie)
            self.assertNotIn(self.password, cookie)

    def test_secret_file_rotation_and_worker_restart(self):
        c = self.client
        path = self.folder / "pass"
        path.write_text(self.password + "\n")
        os.environ["WEB_PASSWORD_FILE"] = str(path)
        self.login(c)
        self.password += "neu"
        path.write_text(self.password + "\n")
        self.assertEqual(c.request("/session"), 403)
        self.login(c)
        with patch.object(auth, "STORE", auth.SessionStore()):
            self.assertEqual(c.request("/session"), 403)

    def test_session_host_and_cookie_options(self):
        c = self.client
        token = self.login(c)
        key, value = next(iter(c.cookies.items()))
        self.assertFalse(key.startswith("__Host-"))
        self.assertNotIn(value, c.body)
        self.assertNotEqual(value, token)
        self.assertEqual(c.request("/session", HTTP_HOST="different.test"), 403)
        self.assertEqual(c.request("/session", HTTP_COOKIE=f"{key}={value}; {key}={value}"), 403)
        self.assertEqual(c.request("/session"), 200)

    def test_bounded_store_and_parallel_tabs(self):
        clients = [Client() for _ in range(3)]
        with patch.object(auth, "MAX_SESSIONS", 2), patch.object(auth, "MAX_CHALLENGES", 2):
            for c in clients:
                self.fields(c)
            self.assertEqual(len(auth.STORE.pending), 2)
            tokens = [self.login(c) for c in clients]
            self.assertEqual(len(auth.STORE.active), 2)
            self.assertEqual(clients[0].request("/session"), 403)

        def dashboard(i):
            client = Client()
            client.cookies = clients[i].cookies.copy()
            self.assertEqual(client.request(), 200)
            return client.token()

        with ThreadPoolExecutor(max_workers=2) as pool:
            self.assertEqual(list(pool.map(dashboard, [1, 2] * 5)), tokens[1:] * 5)

    def test_login_limit_and_recovery(self):
        c = self.client
        with patch.object(auth.time, "monotonic", return_value=5) as clock:
            for _ in range(10):
                self.fields(c)
            self.assertFalse(auth.STORE.failures)
            fields = self.fields(c)
            for _ in range(8):
                self.assertEqual(c.request("/login", {**fields, "password": "wrong"}), 403)
            self.assertEqual(c.request("/login", fields), 429)
            self.assertEqual(c.headers["Retry-After"], "60")
            clock.return_value = 65
            self.assertEqual(c.request("/login", fields), 303)

    def test_idle_configuration_bounds(self):
        for minutes in ("0", "481", "one"):
            with (
                patch.dict(os.environ, SESSION_IDLE_MINUTES=minutes),
                self.assertRaises(ValueError),
            ):
                C.validate_runtime("init-web")
        with patch.dict(os.environ, SESSION_IDLE_MINUTES="1"):
            self.assertEqual(auth.idle_seconds(), 60)
