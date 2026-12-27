"""Non-production fixtures. Exercise authenticated settings with real encrypted files."""

import os
import re
import secrets
import stat
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from test_sessions import Client

from pdc import auth
from pdc import core as C
from pdc import options as O
from pdc import settings as S
from pdc import vault as V
from scripts import einrichten as setup


def starter():
    return dict(O.defaults(O.HOST), PUID="1032", PGID="100")


class SettingSchema(unittest.TestCase):
    def test_all_sections_and_fields(self):
        self.assertEqual(len(O.HOST), 26)
        self.assertEqual(len(O.LIVE), 25)
        self.assertEqual(set(O.HOST) | set(O.LIVE), set(O.FIELDS))
        self.assertTrue(all(f.label and len(f.help) > 30 for f in O.FIELDS.values()))
        self.assertEqual(O.host_valid(starter()), starter())

    def test_reject_unsafe_paths_network_and_limits(self):
        for k, v in [
            ("PUID", "0"),
            ("PGID", "0"),
            ("WEB_BIND_IP", "0.0.0.0"),
            ("WEB_PORT", "0"),
            ("WEB_PORT", "65536"),
            ("PDC_NETWORK", "a\nb"),
            ("PDC_CONTAINER_IP", "127.0.0.1"),
            ("FORWARDED_ALLOW_IPS", "*"),
            ("SCAN_RAM", "0g"),
            ("DATA_DIR", "/volume1/photo/folder"),
            ("PHOTO_DIR", "/volume1/x/../y"),
            ("DATA_DIR", "/volume1/folder\nPGID=0"),
            ("DATA_DIR", "/volume1/folder'$"),
            ("PDC_KEYS_DIR", "/volume1/docker/pdc-config"),
        ]:
            with self.subTest(key=k), self.assertRaises(ValueError):
                O.host_valid({**starter(), k: v})

    def test_numeric_boundaries(self):
        for k, field in O.FIELDS.items():
            if isinstance(field.kind, tuple):
                low, high = field.kind
                for n in (low, high):
                    self.assertEqual(O.clean(k, str(n)), str(n))
                for n in (low - 1, high + 1):
                    with self.assertRaises(ValueError):
                        O.clean(k, str(n))

    def test_no_env_execution(self):
        self.assertEqual(
            setup.parse("WEB_PASSWORD='a$also#literal'")["WEB_PASSWORD"], "a$also#literal"
        )
        for text in (
            "WEB_PASSWORD=$ABC",
            "PATH=foo",
            "PUID=1234\nPUID=0",
            'WEB_USER="unvollständig',
        ):
            with self.assertRaises(ValueError):
                setup.parse(text)

    def test_migration_separates_credentials(self):
        old = {
            **starter(),
            "WRITE_ENABLED": "true",
            "WEB_PASSWORD": secrets.token_urlsafe(27),
            "JOB_SECRET": secrets.token_hex(32),
            "TELEGRAM_CHAT_ID": "-1234567",
            "TELEGRAM_BOT_TOKEN": "123456:" + "X" * 26,
            "SCAN_HOUR": "6",
            "HOVER_ZOOM": "1,8",
        }
        host, live = setup.split(old, False)
        data = setup.payload(old, host, live)
        env = O.render_env(host)
        self.assertEqual(host["COMPOSE_PROFILES"], "write")
        self.assertEqual(live["HOVER_ZOOM"], "1.8")
        self.assertEqual(live["SCAN_HOUR"], "6")
        self.assertEqual(setup.parse(env), host)
        for k in ("password", "job", "chat", "token"):
            self.assertTrue(data[k])
            self.assertNotIn(data[k], env)
        self.assertFalse(any(k in env for k in ("SECRET", "TELEGRAM", "PASSWORD")))
        self.assertTrue(set(data["live"]) == set(O.LIVE))

    def test_migration_rejects_mixed_modes(self):
        with self.assertRaises(ValueError):
            setup.split(starter(), True)
        source = {
            **starter(),
            "LIBRARY_MODE": "staging",
            "STAGING_PHOTO_DIR": "/volume1/test/import",
            "PHOTO_DIR": "/volume1/test/import",
            "STAGING_ACK": "ISOLATED_OFFLINE_IMPORT",
            "WRITE_ENABLED": "true",
        }
        h, v = setup.split(source, True)
        self.assertEqual(h["COMPOSE_PROFILES"], "")
        self.assertEqual(v["STAGING_DIRS"], "Import")
        self.assertEqual(v["AUTO_QUARANTINE"], "false")

    def test_auto_scope(self):
        with self.assertRaises(ValueError):
            O.live_valid(
                {**O.defaults(O.LIVE), "AUTO_QUARANTINE": "true", "AUTO_DIRS": "X"}, starter()
            )
        host = {**starter(), "LIBRARY_MODE": "staging", "WRITE_ENABLED": "true"}
        v = {
            **O.defaults(O.LIVE),
            "STAGING_DIRS": "Import",
            "AUTO_DIRS": "Import/Camera",
            "AUTO_QUARANTINE": "true",
        }
        self.assertEqual(O.live_valid(v, host), v)
        for rel in ("Other", "Import/../Y", "Import/*", "/Import", "Import-2"):
            with self.assertRaises(ValueError):
                O.live_valid({**v, "AUTO_DIRS": rel}, host)

    def test_secret_values_never_read_from_env(self):
        with patch.dict(
            os.environ, {"WEB_PASSWORD": "bogus", "JOB_SECRET": "also-bogus"}, clear=True
        ):
            self.assertFalse(C.secret("WEB_PASSWORD"))
            self.assertFalse(C.secret("JOB_SECRET"))


class Dashboard(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.files = self.root / "vault"
        self.keys = self.root / "keys"
        for p in (self.files, self.keys):
            p.mkdir(mode=0o700)
        for key, sub in (
            ("DB", "data/index.db"),
            ("DATA", "data"),
            ("PHOTOS", "photos"),
            ("QUARANTINE", "quarantine"),
        ):
            self.enterContext(patch.object(C, key, self.root / sub))
        C.PHOTOS.mkdir()
        C.QUARANTINE.mkdir()
        env = {O.HOST_MAP.get(k, k): v for k, v in starter().items()}
        env.update(PDC_HOME=str(self.files), PDC_KEY_ROOT=str(self.keys), DATA_ROOT=str(C.DATA))
        self.enterContext(patch.dict(os.environ, env, clear=True))
        self.enterContext(patch.object(auth, "STORE", auth.SessionStore()))
        self.passwd = secrets.token_urlsafe(24)
        self.job = secrets.token_hex(32)
        V.initialize(starter(), O.defaults(O.LIVE), "admin", self.passwd, self.job)
        C.init_db()
        self.c = Client("https")
        self.sign(self.c)

    def sign(self, c):
        self.assertEqual(c.request("/login"), 200)
        self.assertEqual(
            c.request("/login", {"username": "admin", "password": self.passwd, "csrf": c.token()}),
            303,
        )

    def form(self, tab, op="save", **extra):
        self.assertEqual(self.c.request("/settings?tab=" + tab), 200)
        rev = re.search(r'name="rev" value="([^"]+)"', self.c.body)[1]
        f = {"tab": tab, "csrf": self.c.token(), "rev": rev, "op": op}
        if tab in S.PRIVATE:
            f.update(verify=self.passwd, confirm="yes")
        if tab in O.LIVE_GROUPS:
            f.update({k: V.load("options")[k] for k in O.names(tab)})
        if tab == "docker" and op == "save":
            f.update(S.draft())
        return {**f, **extra}

    def test_help_all_inputs_and_no_secrets(self):
        for tab in S.SECTIONS:
            self.form(tab)
            b = self.c.body
            for key in re.findall('id="f-([A-Za-z_]+)"', b):
                self.assertIn('for="f-' + key + '"', b)
                self.assertIn('id="h-' + key + '"', b)
            self.assertNotIn(self.passwd, b)
            self.assertNotIn(self.job, b)
        self.assertEqual(Client().request("/settings"), 303)

    def test_secret_files_permissions_and_integrity(self):
        for root in (self.keys, self.files):
            for p in root.rglob("*"):
                if p.is_file():
                    self.assertEqual(stat.S_IMODE(p.stat().st_mode), 0o600)
                    for secret in (self.passwd, self.job):
                        self.assertNotIn(secret.encode(), p.read_bytes())
        self.assertEqual(C.job_secret(), self.job.encode())
        path = self.files / "jobs" / "access.enc"
        path.write_bytes(path.read_bytes()[:-2])
        with self.assertRaises(RuntimeError):
            C.job_secret()

    def test_insecure_modes_and_links(self):
        p = self.files / "ui" / "settings.json"
        p.chmod(0o644)
        with self.assertRaises(PermissionError):
            V.account()
        (self.root / "link").symlink_to(p)
        with self.assertRaises(OSError):
            V.read(self.root / "link")

    def test_cross_origin_csrf_and_foreign_key(self):
        form = self.form("view")
        for f, code in (
            ({**form, "csrf": "wrong"}, 403),
            ({**form, "WEB_PASSWORD": "invalid"}, 400),
            ({**form, "HOVER_ZOOM": "NaN"}, 400),
        ):
            self.assertEqual(self.c.request("/settings", f), code)
        self.assertEqual(
            self.c.request("/settings", form, HTTP_ORIGIN="https://other.invalid"), 403
        )
        self.assertEqual(V.load("options")["HOVER_ZOOM"], "1.6")

    def test_real_runtime_snapshot_and_stale_tabs(self):
        form = self.form("view", HOVER_ZOOM="2,4", SESSION_IDLE_MINUTES="15")
        with V.snapshot():
            self.assertEqual(self.c.request("/settings", form), 303)
            self.assertEqual(C.hover_zoom(), 1.6)
        with V.snapshot():
            self.assertEqual(C.hover_zoom(), 2.4)
            self.assertEqual(auth.idle_seconds(), 900)
        self.assertEqual(self.c.request("/settings", form), 400)
        self.assertIn("veraltet", self.c.body)
        self.assertEqual(self.c.request("/settings", self.form("schedule", SCAN_HOUR="5")), 303)
        with V.snapshot():
            self.assertEqual(C.integer("SCAN_HOUR", 2, 0, 23), 5)
        self.assertNotIn("SCAN_HOUR", os.environ)

    def test_policies_blocked_while_working(self):
        f = self.form("rules", PROTECTED_DIRS="Bilder;Sicher")
        with C.operation_lock():
            self.assertEqual(self.c.request("/settings", f), 400)
        self.assertEqual(self.c.request("/settings", f), 303)
        with V.snapshot():
            self.assertEqual(C.prefixes("PROTECTED_DIRS"), ["Bilder", "Sicher"])
        with C.db() as c:
            self.assertEqual(C.setting(c, "visual_complete"), "0")

    def test_telegram_encrypted_keep_and_remove(self):
        token = "123456:" + secrets.token_urlsafe(22)
        chat = "-100000123"
        for t, addr, forget in ((token, chat, False), ("", "@newchat", False), ("", "", True)):
            f = self.form("telegram", TELEGRAM_BOT_TOKEN=t, TELEGRAM_CHAT_ID=addr)
            if forget:
                f.update(forget="yes")
            self.assertEqual(self.c.request("/settings", f), 303)
            self.form("telegram")
            self.assertNotIn(token, self.c.body)
            self.assertNotIn(chat, self.c.body)
            self.assertEqual(V.reveal("telegram"), {"token": "" if forget else token, "chat": addr})
            self.assertNotIn(token.encode(), (self.files / "telegram" / "access.enc").read_bytes())

    def test_password_change_ends_sessions(self):
        other = Client("https")
        self.sign(other)
        new = secrets.token_hex(16)
        f = self.form("account", WEB_USER="Neu", WEB_PASSWORD=new, repeat=new)
        self.assertEqual(self.c.request("/settings", {**f, "verify": "wrong"}), 400)
        self.assertNotIn(new, self.c.body)
        self.assertEqual(self.c.request("/settings", f), 303)
        self.assertEqual(other.request("/session"), 403)
        self.assertEqual(self.c.request("/login"), 200)
        self.assertEqual(
            self.c.request("/login", {"username": "Neu", "password": new, "csrf": self.c.token()}),
            303,
        )
        self.assertNotIn(new.encode(), C.DB.read_bytes())

    def test_no_secret_write_over_plain_lan(self):
        self.c = Client("http", "192.168.50.20:8096")
        self.sign(self.c)
        self.assertEqual(self.c.request("/settings?tab=account"), 200)
        self.assertIn("Geschützte Verbindung", self.c.body)
        self.assertNotIn('name="WEB_PASSWORD"', self.c.body)
        f = {
            "tab": "jobs",
            "op": "save",
            "csrf": self.c.token(),
            "rev": S.revision("jobs"),
            "confirm": "yes",
            "verify": self.passwd,
            "rotate": "yes",
            "JOB_SECRET": "",
        }
        self.assertEqual(self.c.request("/settings", f), 403)
        self.assertEqual(V.reveal("jobs")["key"], self.job)

    def test_rotation_and_pending_job(self):
        form = self.form("jobs", JOB_SECRET="", rotate="yes")
        self.assertEqual(self.c.request("/settings", form), 303)
        key = V.reveal("jobs")["key"]
        self.assertNotEqual(self.job, key)
        with C.db() as c:
            C.enqueue(c, "scan", "full")
        self.assertEqual(
            self.c.request("/settings", self.form("jobs", JOB_SECRET="", rotate="yes")), 400
        )
        self.assertEqual(V.reveal("jobs")["key"], key)

    def test_docker_draft_export_and_discard(self):
        f = self.form("docker", WEB_PORT="8799", WRITE_ENABLED="true", COMPOSE_PROFILES="write")
        self.assertEqual(self.c.request("/settings", f), 303)
        self.assertEqual(O.current_host()["WEB_PORT"], "8096")
        self.assertEqual(self.c.request("/settings", self.form("docker", "download")), 200)
        result = self.c.body
        self.assertEqual(set(setup.parse(result)), set(O.HOST))
        self.assertEqual(setup.parse(result)["WEB_PORT"], "8799")
        for x in ("SECRET", "PASSWORD", "TELEGRAM", self.passwd, self.job):
            self.assertNotIn(x, result)
        self.assertEqual(self.c.request("/settings", self.form("docker", "discard")), 303)
        self.assertEqual(S.draft(), O.current_host())
