"""Independent v2 regression cases. All files are generated in TemporaryDirectory."""

import contextlib
import os
import shutil
import sqlite3
from unittest.mock import patch

import numpy as np
from PIL import Image, ImageDraw
from test_pdc import PDC as Base

from pdc import core as C
from pdc import quality as Q
from pdc import scanner, web, writer


class V2(Base):
    # Inherit fixtures/helpers but hide v1 tests in this class (see load_tests below).
    def test_v2_managed_copy_only(self):
        scanner.scan("exact")
        r = self.pair()
        before = self.b.stat().st_ino
        with patch.dict(os.environ, {"LIBRARY_MODE": "managed", "AUTO_QUARANTINE": "true"}):
            scanner.scan("exact")
            with C.db() as c:
                self.assertEqual(
                    c.execute("SELECT count(*) FROM jobs WHERE automatic=1").fetchone()[0], 0
                )
            with self.assertRaises(RuntimeError):
                C.validate_runtime("writer")
            with patch.dict(os.environ, {"AUTO_QUARANTINE": "false"}):
                self.assertEqual(self.job("move", r["id"], "b")["status"], "done")
        self.assertEqual(before, self.b.stat().st_ino)
        with C.db() as c:
            m = c.execute("SELECT * FROM moves").fetchone()
        self.assertEqual(m["status"], "copied_only")
        self.assertEqual(C.sha_file(self.q / m["stored"])[0], C.sha_file(self.b)[0])

    def test_v2_staging_inode_and_backup_preserved(self):
        scanner.scan("exact")
        r = self.pair()
        inode = self.b.stat().st_ino
        self.b.chmod(0o640)
        scanner.scan("exact")
        r = self.pair()
        self.assertEqual(self.job("move", r["id"], "b")["status"], "done")
        with C.db() as c:
            m = c.execute("SELECT * FROM moves").fetchone()
        hold = self.photos / writer.HOLD / m["holding"]
        self.assertEqual(inode, hold.stat().st_ino)
        self.assertEqual(self.job("restore", m["id"])["status"], "done")
        self.assertEqual(self.b.stat().st_ino, inode)
        self.assertEqual(self.b.stat().st_mode & 0o777, 0o640)
        self.assertTrue((self.q / m["stored"]).exists())

    def test_v2_race_does_not_destroy_replacement(self):
        scanner.scan("exact")
        r = self.pair()
        old_rename = writer.rename_noreplace
        triggered = False

        def swap(sfd, s, dfd, d):
            nonlocal triggered
            if s == "b.jpg" and not triggered:
                triggered = True
                self.b.rename(self.p / "original-safe.jpg")
                self.b.write_bytes(b"new upload")
            return old_rename(sfd, s, dfd, d)

        with patch.object(writer, "rename_noreplace", side_effect=swap):
            j = self.job("move", r["id"], "b")
        self.assertEqual(j["status"], "failed")
        self.assertEqual(self.b.read_bytes(), b"new upload")
        self.assertEqual(C.sha_file(self.p / "original-safe.jpg")[0], C.sha_file(self.a)[0])

    def test_v2_color_collision_rejected(self):
        Image.new("RGB", (128, 128), "red").save(self.p / "red.png")
        Image.new("RGB", (128, 128), "blue").save(self.p / "blue.png")
        scanner.scan("full", lambda: None)
        with C.db() as c:
            a = c.execute("SELECT * FROM files WHERE path='Import/red.png'").fetchone()
            b = c.execute("SELECT * FROM files WHERE path='Import/blue.png'").fetchone()
            self.assertEqual(a["phash"], b["phash"])
            self.assertIsNone(Q.compare(a, b))

    def test_v2_group_three_exact(self):
        shutil.copy2(self.a, self.p / "c.jpg")
        scanner.scan("exact")
        with C.db() as c:
            self.assertEqual(
                c.execute("SELECT count(*) FROM groups WHERE kind='exact'").fetchone()[0], 3
            )
        self.assertIn(b"3 Mitglieder", self.wsgi("/groups")["body"])

    def test_v2_confirm_required(self):
        scanner.scan("exact")
        r = self.pair()
        data = {"action": "move", "target": r["id"], "choice": "b", "csrf": self.csrf()}
        self.assertTrue(self.wsgi("/action", "POST", data)["status"].startswith("400"))
        import re

        page = self.wsgi("/confirm", "POST", data)["body"]
        self.assertIn(b"Verbindlich best", page)
        with C.db() as c:
            self.assertEqual(
                c.execute("SELECT count(*) FROM jobs WHERE action='move'").fetchone()[0], 0
            )
        data["confirm"] = "yes"
        self.assertTrue(self.wsgi("/action", "POST", data)["status"].startswith("400"))
        data["confirm"] = re.search(rb'name="confirm" value="([^"]+)"', page)[1].decode()
        self.assertTrue(self.wsgi("/action", "POST", data)["status"].startswith("303"))

    def test_v2_retry_failed_decode(self):
        bad = self.p / "bad.jpg"
        bad.write_bytes(b"broken")
        scanner.scan("full", lambda: None)
        with C.db() as c:
            self.assertIsNotNone(
                c.execute("SELECT error FROM files WHERE path='Import/bad.jpg'").fetchone()[0]
            )
            c.execute("UPDATE files SET retry_at=0 WHERE path='Import/bad.jpg'")
        with patch.object(Q, "features", wraps=Q.features) as f:
            scanner.scan("full", lambda: None)
            self.assertEqual(f.call_count, 1)

    def test_v2_resume_dense_candidates(self):
        # 16 files with distinct hashes but same pHash and color: 120 comparisons.
        with C.db() as c:
            for i in range(16):
                scanner.upsert(
                    c,
                    f"Import/synthetic-{i:02}.jpg",
                    (1, i, i, i),
                    f"{i:064x}",
                    ("0" * 16, 100, 100, 1.0, 1.0, 0),
                    Q.VERSION,
                    None,
                    "test",
                    bytes([128]) * 192,
                    None,
                )
            with patch.dict(os.environ, {"MAX_VISUAL_PAIRS": "100", "MAX_CANDIDATES": "100"}):
                _, checked, pending = scanner.visual_pairs(c)
                self.assertTrue(pending)
                self.assertEqual(checked, 100)
                _, checked, pending = scanner.visual_pairs(c)
                self.assertFalse(pending)
                self.assertEqual(checked, 20)
            self.assertEqual(
                c.execute("SELECT count(*) FROM pairs WHERE kind='similar'").fetchone()[0], 120
            )

    def test_v2_db_migration_and_backup(self):
        scanner.scan("exact")
        r = self.pair()
        with C.db() as c:
            c.execute("PRAGMA user_version=1")
            C.enqueue(c, "move", r["id"], "b")
        C.init_db()
        with C.db() as c:
            self.assertEqual(c.execute("PRAGMA user_version").fetchone()[0], C.SCHEMA_VERSION)
            self.assertEqual(
                c.execute("SELECT status FROM jobs WHERE action='move'").fetchone()[0], "cancelled"
            )
        backup = self.data / "backup.sqlite3"
        C.backup_to(backup)
        with contextlib.closing(sqlite3.connect(backup)) as c:
            self.assertEqual(c.execute("PRAGMA quick_check").fetchone()[0], "ok")
            self.assertEqual(c.execute("SELECT count(*) FROM files").fetchone()[0], 2)

    def test_v2_identity_mismatch(self):
        with patch.dict(os.environ, {"LIBRARY_ID": "other"}), self.assertRaises(RuntimeError):
            C.init_db()

    def test_v2_pause_resume(self):
        with C.db() as c:
            C.set_setting(c, "paused", "1")
        self.assertEqual(scanner.scan("exact"), "paused")
        self.assertTrue(
            self.wsgi("/action", "POST", {"action": "resume", "csrf": self.csrf()})[
                "status"
            ].startswith("303")
        )
        self.assertEqual(scanner.scan("exact"), "done")

    def test_v2_outbox_only_allowed(self):
        out = self.data / "outbox"
        out.mkdir()
        with C.db() as c:
            C.event(c, "Ein Foto in isolierter Quarantäne.")
            C.event(c, "PRIVATE /secret/photo.jpg")
        with patch.dict(os.environ, {"OUTBOX_ROOT": str(out)}):
            C.publish_events()
        with contextlib.closing(sqlite3.connect(out / "telegram.sqlite3")) as c:
            self.assertEqual(
                c.execute("SELECT message FROM messages").fetchall(),
                [("Ein Foto in isolierter Quarantäne.",)],
            )

    def test_v2_recover_held(self):
        scanner.scan("exact")
        r = self.pair()
        self.assertEqual(self.job("move", r["id"], "b")["status"], "done")
        with C.db() as c:
            m = c.execute("SELECT * FROM moves").fetchone()
            c.execute("UPDATE moves SET status='holding' WHERE id=?", (m["id"],))
        writer.recover()
        with C.db() as c:
            self.assertEqual(c.execute("SELECT status FROM moves").fetchone()[0], "quarantined")

    def test_v2_symlink_parent_denied(self):
        (self.photos / "alias").symlink_to(self.p, target_is_directory=True)
        with self.assertRaises(OSError), C.open_photo(self.photos, "alias/a.jpg"):
            pass

    def test_v2_geometry(self):
        rng = np.random.default_rng(42)
        im = Image.fromarray(rng.integers(0, 255, (480, 640, 3), dtype=np.uint8))
        draw = ImageDraw.Draw(im)
        for i in range(20):
            draw.rectangle((i * 25, i * 17, i * 25 + 50, i * 17 + 50), outline="white", width=4)
        x = self.p / "geom.png"
        y = self.p / "crop.png"
        z = self.p / "other.png"
        im.save(x)
        im.crop((80, 60, 560, 420)).save(y)
        Image.fromarray(rng.integers(0, 255, (360, 480, 3), dtype=np.uint8)).save(z)
        self.assertTrue(Q.geometry_match(x, y))
        self.assertFalse(Q.geometry_match(x, z))

    def test_v2_health_and_preview(self):
        scanner.scan("exact")
        r = self.pair()
        self.assertTrue(self.wsgi("/health", auth=False)["status"].startswith("200"))
        self.assertEqual(self.job("move", r["id"], "b")["status"], "done")
        with C.db() as c:
            m = c.execute("SELECT * FROM moves").fetchone()
        self.assertEqual(
            self.wsgi("/qpreview?id=" + m["id"])["headers"]["Content-Type"], "image/jpeg"
        )

    def test_v2_real_v1_schema_columns(self):
        old = self.data / "v1.sqlite3"
        with contextlib.closing(sqlite3.connect(old)) as c, c:
            c.execute(
                "CREATE TABLE files (path TEXT PRIMARY KEY,size INTEGER NOT NULL,mtime INTEGER NOT NULL,ctime INTEGER NOT NULL,inode INTEGER NOT NULL,sha TEXT NOT NULL,phash TEXT,width INTEGER,height INTEGER,sharp REAL,quality REAL,exif INTEGER,analysis TEXT,error TEXT,seen TEXT NOT NULL,present INTEGER DEFAULT 1)"
            )
            c.execute(
                "INSERT INTO files(path,size,mtime,ctime,inode,sha,seen) VALUES ('Import/a.jpg',1,2,3,4,'old-sha','old-run')"
            )
        with patch.object(C, "DB", old):
            C.init_db()
            with C.db() as c:
                self.assertEqual(c.execute("PRAGMA user_version").fetchone()[0], C.SCHEMA_VERSION)
                self.assertEqual(c.execute("SELECT sha FROM files").fetchone()[0], "old-sha")
                self.assertTrue(
                    {"embedding", "color", "retry_at"}
                    <= {r[1] for r in c.execute("PRAGMA table_info(files)")}
                )

    def test_v2_runtime_root_and_marker(self):
        with patch.object(os, "getuid", return_value=0), self.assertRaises(RuntimeError):
            C.validate_runtime()
        with (
            patch.object(os, "getuid", return_value=1234),
            patch.object(os, "getgid", return_value=1234),
            patch.dict(os.environ, {"LIBRARY_ID": "test-stage"}),
        ):
            with self.assertRaises(FileNotFoundError):
                C.validate_runtime()
            (self.photos / "pdc-isolated-import").write_text("test-stage")
            C.validate_runtime()

    def test_v2_ml_cosine_guard(self):
        v = np.zeros(1000, dtype="<f2")
        v[0] = 1
        w = np.zeros(1000, dtype="<f2")
        w[1] = 1
        base = {
            "phash": "0000000000000000",
            "width": 128,
            "height": 128,
            "color": bytes([120]) * 192,
            "embedding": v.tobytes(),
        }
        self.assertAlmostEqual(Q.cosine(v.tobytes(), v.tobytes()), 1.0)
        self.assertIsNone(Q.compare(base, {**base, "embedding": w.tobytes()}))
        self.assertEqual(Q.compare(base, base)[0], "similar")

    def test_v2_different_stem_companion_block(self):
        (self.p / "unrelated-name.mov").write_bytes(b"companion")
        scanner.scan("exact")
        r = self.pair()
        self.assertEqual(self.job("move", r["id"], "b")["status"], "failed")
        self.assertTrue(self.b.exists())

    def test_v2_auth_throttle(self):
        with patch.object(web.auth, "STORE", web.auth.SessionStore()):
            for _ in range(8):
                self.assertTrue(self._login("wrong")["status"].startswith("403"))
            self.assertTrue(self._login()["status"].startswith("429"))

    def test_v2_history_prunes_only_transient_records(self):
        scanner.scan("exact")
        r = self.pair()
        with C.db() as c:
            c.execute("UPDATE pairs SET active=0,created=0 WHERE id=?", (r["id"],))
            c.execute(
                "INSERT INTO pairs(id,kind,a,b,sha_a,sha_b,active,decision,created) VALUES ('audit','exact','a','b','x','x',0,'ignored',0)"
            )
            C.maintenance(c)
            self.assertIsNone(c.execute("SELECT id FROM pairs WHERE id=?", (r["id"],)).fetchone())
            self.assertIsNotNone(c.execute("SELECT id FROM pairs WHERE id='audit'").fetchone())
        self.assertTrue(self.a.exists() and self.b.exists())

    def test_v2_event_bound(self):
        with C.db() as c:
            c.executemany(
                "INSERT INTO events(created,message) VALUES (0,?)",
                (("Test",) for _ in range(10002)),
            )
            C.event(c, "Ein Foto in isolierter Quarantäne.")
            self.assertEqual(c.execute("SELECT count(*) FROM events").fetchone()[0], 10000)

    def test_v2_multiframe_safe(self):
        x = self.p / "animated.gif"
        self.im.save(
            x,
            save_all=True,
            append_images=[Image.new("RGB", self.im.size, "red")],
            duration=100,
            loop=0,
        )
        scanner.scan("full", lambda: None)
        with C.db() as c:
            r = c.execute("SELECT * FROM files WHERE path='Import/animated.gif'").fetchone()
        self.assertTrue(r["sha"])
        self.assertIsNone(r["phash"])
        self.assertIsNotNone(r["error"])


def load_tests(loader, tests, pattern):
    import unittest

    return unittest.TestSuite(V2(name) for name in dir(V2) if name.startswith("test_v2_"))
