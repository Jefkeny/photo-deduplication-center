import io
import os
import re
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.parse import urlencode

import numpy as np
from PIL import Image, ImageFilter

from pdc import core as C
from pdc import quality, scanner, web, writer


class PDC(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        root = Path(self.tmp.name)
        self.photos = root / "photos"
        self.data = root / "data"
        self.q = root / "quarantine"
        for p in (self.photos, self.data, self.q):
            p.mkdir()
        for name, val in [
            ("PHOTOS", self.photos),
            ("DATA", self.data),
            ("DB", self.data / "inventory.sqlite3"),
            ("QUARANTINE", self.q),
        ]:
            patcher = patch.object(C, name, val)
            patcher.start()
            self.addCleanup(patcher.stop)
        (root / "job").write_text("x" * 48)
        (root / "password").write_text("abc1234567890123456789")
        env = patch.dict(
            os.environ,
            {
                "STAGING_MIN_AGE": "0",
                "NOTIFY_ENABLED": "true",
                "LIBRARY_ID": "unit",
                "JOB_SECRET_FILE": str(root / "job"),
                "LIBRARY_MODE": "managed"
                if self._testMethodName == "test_v2_managed_copy_only"
                else "staging",
                "STAGING_ACK": "ISOLATED_OFFLINE_IMPORT",
                "STAGING_DIRS": "Import",
                "WRITE_ENABLED": "true",
                "AUTO_QUARANTINE": "false",
                "AUTO_DIRS": "Import",
                "AUTO_SAME_FOLDER_ONLY": "true",
                "PROTECTED_DIRS": "Protected",
                "PREFERRED_DIRS": "Originals",
                "WEB_USER": "admin",
                "WEB_PASSWORD_FILE": str(root / "password"),
                "SIMILAR_DISTANCE": "6",
                "MAX_CANDIDATES": "5000",
                "MAX_VISUAL_PAIRS": "150000",
            },
            clear=False,
        )
        env.start()
        self.addCleanup(env.stop)
        if self._testMethodName != "test_v2_runtime_root_and_marker":
            (self.photos / "pdc-isolated-import").write_text("unit")
        C.init_db()
        C.heartbeat("writer")
        self.p = self.photos / "Import"
        self.p.mkdir()
        # A structured, reproducible scene with fine detail.
        rng = np.random.default_rng(42)
        arr = rng.integers(0, 255, (192, 256, 3), dtype=np.uint8)
        self.im = Image.fromarray(arr)
        self.a = self.p / "a.jpg"
        self.b = self.p / "b.jpg"
        self.im.save(self.a, quality=95)
        shutil.copy2(self.a, self.b)

    def pair(self, kind="exact"):
        with C.db() as c:
            return c.execute(
                "SELECT p.*" + C.valid_pairs_sql() + " AND p.kind=?", (kind,)
            ).fetchone()

    def job(self, action, target, choice="", auto=False):
        with C.db() as c:
            C.enqueue(c, action, target, choice, auto)
        writer.process_one()
        with C.db() as c:
            return c.execute("SELECT * FROM jobs ORDER BY id DESC LIMIT 1").fetchone()

    def _login(self, password="abc1234567890123456789"):
        landing = self.wsgi("/login", auth=False)
        token = re.search(rb'name="csrf" value="([^"]+)"', landing["body"])[1].decode()
        cookie = landing["headers"]["Set-Cookie"].split(";", 1)[0]
        return self.wsgi(
            "/login",
            "POST",
            {"username": "admin", "password": password, "csrf": token},
            auth=False,
            cookie=cookie,
        )

    def csrf(self):
        return re.search(rb'name="csrf" value="([^"]+)"', self.wsgi()["body"])[1].decode()

    def wsgi(self, path="/", method="GET", data=None, auth=True, cookie=""):
        route, _, query = path.partition("?")
        buf = urlencode(data or {}).encode()
        env = {
            "PATH_INFO": route,
            "QUERY_STRING": query,
            "REQUEST_METHOD": method,
            "CONTENT_LENGTH": str(len(buf)),
            "CONTENT_TYPE": "application/x-www-form-urlencoded",
            "wsgi.input": io.BytesIO(buf),
            "wsgi.url_scheme": "http",
            "HTTP_HOST": "pdc.test:8096",
        }
        if auth:
            if not hasattr(self, "_session_cookie"):
                login = self._login()
                self.assertEqual(login["status"], "303 See Other")
                self._session_cookie = login["headers"]["Set-Cookie"].split(";", 1)[0]
            cookie = self._session_cookie
        env["HTTP_COOKIE"] = cookie
        result = {}

        def start(s, h):
            result.update(status=s, headers=dict(h))

        result["body"] = b"".join(web.application(env, start))
        return result

    def test_exact_cache_and_manual_restore(self):
        scanner.scan("exact")
        r = self.pair()
        self.assertIsNotNone(r)
        with patch.object(C, "digest_stream", side_effect=AssertionError("Cache miss")):
            scanner.scan("exact")
        sh = C.sha_file(self.b)[0]
        j = self.job("move", r["id"], "b")
        self.assertEqual(j["status"], "done", j["message"])
        self.assertTrue(self.a.exists())
        self.assertFalse(self.b.exists())
        with C.db() as c:
            m = c.execute("SELECT * FROM moves").fetchone()
        self.assertEqual(C.sha_file(self.q / m["stored"])[0], sh)
        j = self.job("restore", m["id"])
        self.assertEqual(j["status"], "done", j["message"])
        self.assertEqual(C.sha_file(self.b)[0], sh)
        with patch.dict(os.environ, {"AUTO_QUARANTINE": "true"}):
            scanner.scan("exact")
        with C.db() as c:
            self.assertEqual(
                c.execute(
                    "SELECT count(*) FROM jobs WHERE automatic=1 AND status='queued'"
                ).fetchone()[0],
                0,
            )

    def test_auto_allowlist(self):
        with patch.dict(os.environ, {"AUTO_QUARANTINE": "true"}):
            scanner.scan("exact")
            self.assertTrue(writer.process_one())
        self.assertTrue(self.a.exists())
        self.assertFalse(self.b.exists())

    def test_auto_cross_folder_denied(self):
        (self.photos / "Other").mkdir()
        self.b.rename(self.photos / "Other" / "b.jpg")
        with patch.dict(os.environ, {"AUTO_QUARANTINE": "true", "AUTO_DIRS": "Other"}):
            scanner.scan("exact")
        with C.db() as c:
            self.assertEqual(
                c.execute(
                    "SELECT count(*) FROM jobs WHERE automatic=1 AND status='queued'"
                ).fetchone()[0],
                0,
            )

    def test_changed_source_refused(self):
        scanner.scan("exact")
        r = self.pair()
        self.b.write_bytes(b"changed")
        j = self.job("move", r["id"], "b")
        self.assertEqual(j["status"], "failed")
        self.assertEqual(self.b.read_bytes(), b"changed")

    def test_changed_keeper_refused(self):
        scanner.scan("exact")
        r = self.pair()
        self.a.write_bytes(b"changed keeper")
        self.assertEqual(self.job("move", r["id"], "b")["status"], "failed")
        self.assertTrue(self.b.exists())

    def test_sidecar_and_protection(self):
        (self.p / "b.xmp").write_text("sidecar")
        scanner.scan("exact")
        r = self.pair()
        self.assertEqual(self.job("move", r["id"], "b")["status"], "failed")
        self.assertTrue(self.b.exists())
        (self.p / "b.xmp").rename(self.data / "test.xmp")
        with patch.dict(os.environ, {"PROTECTED_DIRS": "Import"}):
            self.assertEqual(self.job("move", r["id"], "b")["status"], "failed")

    def test_restore_collision(self):
        scanner.scan("exact")
        r = self.pair()
        self.assertEqual(self.job("move", r["id"], "b")["status"], "done")
        with C.db() as c:
            m = c.execute("SELECT * FROM moves").fetchone()
        self.b.write_bytes(b"new")
        self.assertEqual(self.job("restore", m["id"])["status"], "failed")
        self.assertEqual(self.b.read_bytes(), b"new")
        self.assertTrue((self.q / m["stored"]).exists())

    def test_copy_failure_keeps_original(self):
        scanner.scan("exact")
        r = self.pair()
        with patch.object(writer, "verified_copy", side_effect=OSError("disk full")):
            j = self.job("move", r["id"], "b")
        self.assertEqual(j["status"], "failed")
        self.assertTrue(self.b.exists())

    def test_dry_run(self):
        with patch.dict(os.environ, {"WRITE_ENABLED": "false", "AUTO_QUARANTINE": "true"}):
            scanner.scan("exact")
            r = self.pair()
            self.assertEqual(self.job("move", r["id"], "b")["status"], "failed")
        self.assertTrue(self.b.exists())

    def test_visual_and_manual(self):
        # Identical pixels, different PNG vs JPEG encoding; ML stub only in unit test.
        with Image.open(self.a) as img:
            img.save(self.p / "variant.png")

        class Scorer:
            def compute(self, x):
                return (42.5, 0, 0, 0)

        scanner.scan("full", lambda: Scorer())
        r = self.pair("similar")
        self.assertIsNotNone(r)
        with C.db() as c:
            self.assertEqual(
                c.execute("SELECT count(*) FROM files WHERE quality=42.5").fetchone()[0], 3
            )
        self.assertEqual(self.job("move", r["id"], "b")["status"], "done")

    def test_sharpness_and_resize_hash(self):
        blurred = self.p / "blur.png"
        self.im.filter(ImageFilter.GaussianBlur(3)).save(blurred)
        a = quality.analyse(self.a, None)
        b = quality.analyse(blurred, None)
        self.assertGreater(a[3], b[3])

    def test_ignored_persist(self):
        scanner.scan("exact")
        r = self.pair()
        res = self.wsgi(
            "/action", "POST", {"action": "ignore", "target": r["id"], "csrf": self.csrf()}
        )
        self.assertTrue(res["status"].startswith("303"))
        scanner.scan("exact")
        self.assertIsNone(self.pair())

    def test_web_auth_csrf_preview(self):
        scanner.scan("exact")
        r = self.pair()
        landing = self.wsgi(auth=False)
        self.assertEqual(landing["status"], "200 OK")
        self.assertIn(b'action="/login"', landing["body"])
        self.assertNotIn(b"Exakter Scan", landing["body"])
        self.assertNotIn("WWW-Authenticate", landing["headers"])
        self.assertTrue(
            self.wsgi(
                "/action",
                "POST",
                {"action": "move", "target": r["id"], "choice": "b", "csrf": "wrong"},
            )["status"].startswith("403")
        )
        self.assertIn(b"Photo Deduplication Center", self.wsgi()["body"])
        self.assertIn(b"a.jpg", self.wsgi("/pairs?kind=exact")["body"])
        self.assertEqual(
            self.wsgi("/preview?pair=" + r["id"] + "&side=a")["headers"]["Content-Type"],
            "image/jpeg",
        )
        self.assertTrue(
            self.wsgi("/preview?pair=../../etc/passwd&side=a")["status"].startswith("404")
        )

    def test_exclude_synology_system_dirs_and_links(self):
        (self.p / "@eaDir").mkdir()
        shutil.copy2(self.a, self.p / "@eaDir" / "hidden.jpg")
        (self.p / "link.jpg").symlink_to(self.a)
        scanner.scan("exact")
        with C.db() as c:
            self.assertEqual(
                c.execute("SELECT count(*) FROM files WHERE present=1").fetchone()[0], 2
            )
        with self.assertRaises(ValueError):
            C.safe_path(self.photos, "Import/link.jpg")
        with self.assertRaises(ValueError):
            C.safe_path(self.photos, "../etc/passwd")

    def test_interrupted_journal(self):
        scanner.scan("exact")
        r = self.pair()
        with patch.object(
            writer, "rename_noreplace", side_effect=OSError("simulated crash before rename")
        ):
            self.assertEqual(self.job("move", r["id"], "b")["status"], "failed")
        with C.db() as c:
            m = c.execute("SELECT * FROM moves").fetchone()
        self.assertEqual(m["status"], "attention")
        self.assertTrue((self.q / m["stored"]).exists())
        self.assertTrue(self.b.exists())

    def test_no_auto_on_incomplete_scan(self):
        original = scanner.walk

        def broken(errors):
            yield from original(errors)
            errors.append("simulated inaccessible folder")

        with (
            patch.object(scanner, "walk", broken),
            patch.dict(os.environ, {"AUTO_QUARANTINE": "true"}),
        ):
            scanner.scan("exact")
        with C.db() as c:
            self.assertEqual(
                c.execute(
                    "SELECT count(*) FROM jobs WHERE automatic=1 AND status='queued'"
                ).fetchone()[0],
                0,
            )


if __name__ == "__main__":
    unittest.main()
