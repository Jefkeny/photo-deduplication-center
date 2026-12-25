"""Regression tests for the photo library. Use only a temporary library and test credentials."""

import contextlib
import os
import re
import shutil
import sqlite3
import unittest
from unittest.mock import patch

import numpy as np
from PIL import Image
from test_pdc import PDC as Base

from pdc import core as C
from pdc import notify, scanner, writer
from pdc import quality as Q


class V21(Base):
    def approval(self):
        scanner.scan("exact")
        form = {"csrf": self.csrf(), "action": "move", "target": self.pair()["id"], "choice": "b"}
        html = self.wsgi("/confirm", "POST", form)["body"]
        form["confirm"] = re.search(rb'name="confirm" value="([^"]+)"', html)[1].decode()
        return form

    def v21_confirm_binding(self):
        form = self.approval()
        self.assertIn("400", self.wsgi("/action", "POST", {**form, "choice": "a"})["status"])
        self.assertIn("303", self.wsgi("/action", "POST", form)["status"])
        self.assertTrue(writer.process_one())
        self.assertTrue(self.a.exists())
        self.assertFalse(self.b.exists())
        self.assertIn("400", self.wsgi("/action", "POST", form)["status"])

    def v21_one_use_after_cancel(self):
        form = self.approval()
        self.assertIn("303", self.wsgi("/action", "POST", form)["status"])
        with C.db() as c:
            c.execute("UPDATE jobs SET status='cancelled'")
        self.assertIn("400", self.wsgi("/action", "POST", form)["status"])

    def v21_expiry(self):
        form = self.approval()
        with patch.object(C, "now", return_value=C.now() + 301):
            self.assertIn("400", self.wsgi("/action", "POST", form)["status"])

    def v21_new_scan_cancels(self):
        form = self.approval()
        scanner.scan("exact")
        self.assertIn("400", self.wsgi("/action", "POST", form)["status"])
        with C.db() as c:
            C.enqueue(c, "move", form["target"], "b")
        scanner.scan("exact")
        self.assertFalse(writer.process_one())
        self.assertTrue(self.b.exists())

    def v21_writer_tamper(self):
        form = self.approval()
        with C.db() as c:
            C.enqueue(c, "move", form["target"], "b")
            c.execute("UPDATE jobs SET choice='a'")
        self.assertTrue(writer.process_one())
        self.assertTrue(self.a.exists() and self.b.exists())
        with C.db() as c:
            self.assertEqual(c.execute("SELECT status FROM jobs").fetchone()[0], "failed")

    def v21_unapproved_write(self):
        scanner.scan("exact")
        pid = self.pair()["id"]
        with C.db() as c:
            c.execute(
                "INSERT INTO jobs(action,target,choice,created) VALUES('move',?,'b',?)",
                (pid, C.now()),
            )
        writer.process_one()
        self.assertTrue(self.a.exists() and self.b.exists() and not list(self.q.iterdir()))

    def v21_paused_writes(self):
        form = self.approval()
        with C.db() as c:
            C.enqueue(c, "move", form["target"], "b")
            C.set_setting(c, "paused", 1)
        self.assertFalse(writer.process_one())
        self.assertTrue(self.b.exists())

    def v21_policy_change(self):
        form = self.approval()
        with C.db() as c:
            C.enqueue(c, "move", form["target"], "b")
        with patch.dict(os.environ, {"STAGING_DIRS": "New"}):
            writer.process_one()
        self.assertTrue(self.b.exists())

    def v21_job_expiry(self):
        form = self.approval()
        with C.db() as c:
            C.enqueue(c, "move", form["target"], "b")
        with patch.object(C, "now", return_value=C.now() + 90000):
            writer.process_one()
        self.assertTrue(self.b.exists())

    def v21_marker_rechecked(self):
        form = self.approval()
        (self.photos / "pdc-isolated-import").write_text("different")
        self.assertEqual(self.job("move", form["target"], "b")["status"], "failed")
        self.assertTrue(self.b.exists())

    def v21_mode_change_rejected(self):
        with patch.dict(os.environ, {"LIBRARY_MODE": "managed"}), self.assertRaises(RuntimeError):
            C.init_db()

    def v21_missing_writer(self):
        form = self.approval()
        with patch.object(C, "writer_ready", return_value=False):
            self.assertIn("400", self.wsgi("/action", "POST", form)["status"])

    def v21_restore_unsafe_journal(self):
        form = self.approval()
        self.assertEqual(self.job("move", form["target"], "b")["status"], "done")
        with C.db() as c:
            r = c.execute("SELECT * FROM moves").fetchone()
            c.execute("UPDATE moves SET holding='../Import/a.jpg'")
        self.assertEqual(self.job("restore", r["id"])["status"], "failed")
        self.assertTrue(self.a.exists() and (self.photos / writer.HOLD / r["id"]).exists())
        self.assertFalse(self.b.exists())

    def v21_restore_backup_check(self):
        form = self.approval()
        self.job("move", form["target"], "b")
        with C.db() as c:
            r = c.execute("SELECT * FROM moves").fetchone()
        (self.q / r["stored"]).write_bytes(b"unreadable test copy")
        self.assertEqual(self.job("restore", r["id"])["status"], "failed")
        self.assertTrue((self.photos / writer.HOLD / r["id"]).exists())

    def v21_ignored_keeper_change(self):
        scanner.scan("exact")
        pid = self.pair()["id"]
        self.assertIn(
            "303",
            self.wsgi("/action", "POST", {"action": "ignore", "target": pid, "csrf": self.csrf()})[
                "status"
            ],
        )
        shutil.copyfile(self.a, self.p / "0.jpg")
        with patch.dict(os.environ, {"AUTO_QUARANTINE": "true"}):
            scanner.scan("exact")
        with C.db() as c:
            self.assertEqual(
                c.execute("SELECT COUNT(*) FROM jobs WHERE automatic=1").fetchone()[0], 0
            )

    def v21_truncated_and_empty(self):
        for blob in (b"", b"partial upload"):
            self.a.write_bytes(blob)
            self.b.write_bytes(blob)
            scanner.scan("exact")
            self.assertEqual(self.job("move", self.pair()["id"], "b")["status"], "failed")
            self.assertTrue(self.a.exists() and self.b.exists())

    def v21_upload_minimum_age(self):
        scanner.scan("exact")
        with patch.dict(os.environ, {"STAGING_MIN_AGE": "300"}):
            self.assertEqual(self.job("move", self.pair()["id"], "b")["status"], "failed")
        self.assertTrue(self.b.exists())

    def v21_hardlink_protected(self):
        os.link(self.b, self.data / "extra.jpg")
        scanner.scan("exact")
        self.assertEqual(self.job("move", self.pair()["id"], "b")["status"], "failed")
        self.assertTrue(self.b.exists())

    def v21_readonly_and_overlap(self):
        env = {
            "CHECK_MOUNTS": "true",
            "PHOTO_HOST": "/volume1/offline",
            "STAGING_HOST": "/volume1/offline",
            "DATA_HOST": "/volume1/data",
            "OUTBOX_HOST": "/volume1/out",
            "QUARANTINE_HOST": "/volume1/q",
        }
        with patch.dict(os.environ, env):
            C.validate_runtime("writer")
            with self.assertRaises(RuntimeError):
                C.validate_runtime("scanner")
            with (
                patch.dict(os.environ, {"OUTBOX_HOST": "/volume1/offline/out"}),
                self.assertRaises(RuntimeError),
            ):
                C.validate_runtime("writer")
            with (
                patch.dict(os.environ, {"STAGING_HOST": "/volume1/photo"}),
                self.assertRaises(RuntimeError),
            ):
                C.validate_runtime("writer")

    def v21_invalid_setting(self):
        for env in (
            {"JOB_SECRET_FILE": ""},
            {"FORWARDED_ALLOW_IPS": "*"},
            {"WRITE_ENABLED": "tru"},
            {"MAX_DECODE_MB": "0"},
        ):
            with patch.dict(os.environ, env), self.assertRaises((RuntimeError, ValueError)):
                C.validate_runtime("init-web")

    def v21_strict_decode(self):
        # A non-image container mislabeled with a photo suffix must not invoke a generic decoder.
        wrong = self.p / "wrong.jpg"
        self.im.save(wrong, format="PPM")
        with self.assertRaises(OSError):
            Q.decode(wrong)
        tiff = self.p / "multi.tiff"
        self.im.save(tiff, save_all=True, append_images=[self.im])
        with self.assertRaises(ValueError):
            Q.decode(tiff)

    def v21_codecs(self):
        for fmt in ("PNG", "WEBP", "HEIF", "AVIF", "TIFF", "BMP", "GIF", "JPEG"):
            with self.subTest(format=fmt):
                x = self.p / f"fixture.{fmt.lower()}"
                self.im.save(x, format=fmt)
                _, w, h, _ = Q.decode(x)
                self.assertEqual((w, h), self.im.size)

    def v21_duplicate_features_cached(self):
        with patch.object(Q, "features", wraps=Q.features) as feature:
            scanner.scan("full", lambda: None)
            self.assertEqual(feature.call_count, 1)
        with (
            patch.dict(os.environ, {"SCAN_DELAY_MS": "20"}),
            patch.object(scanner.time, "sleep") as sleep,
            patch.object(C, "digest_stream", side_effect=AssertionError("Rehash")),
        ):
            scanner.scan("full", lambda: None)
            sleep.assert_not_called()
        with C.db() as c:
            self.assertEqual(c.execute("SELECT count(DISTINCT seen) FROM files").fetchone()[0], 1)

    def v21_model_failure_aborts(self):
        with (
            patch.object(Q, "features", side_effect=Q.ModelError("offline")),
            self.assertRaises(Q.ModelError),
        ):
            scanner.scan("full", lambda: None)
        with C.db() as c:
            self.assertEqual(c.execute("SELECT status FROM runs").fetchone()[0], "failed")

    def synth(self, c, i, phash=0, vec=None):
        scanner.upsert(
            c,
            f"test/{i:05}.jpg",
            (1, i, i, i),
            f"{i:064x}",
            (f"{phash:016x}", 80, 80, 2.0, 5.0, 0),
            Q.VERSION,
            None,
            "unit",
            bytes([44]) * 192,
            vec,
        )

    def v21_visual_incremental(self):
        with C.db() as c:
            for i in range(10):
                self.synth(c, i)
            self.assertEqual(scanner.visual_pairs(c), (45, 45, False))
            self.assertEqual(scanner.visual_pairs(c), (0, 0, False))
            self.synth(c, 10)
            self.assertEqual(scanner.visual_pairs(c), (10, 10, False))
            self.assertEqual(
                c.execute("SELECT count(*) FROM pairs WHERE active=1").fetchone()[0], 55
            )

    def v21_high_density_resume_on_change(self):
        with C.db() as c, patch.dict(os.environ, {"MAX_VISUAL_PAIRS": "100"}):
            for i in range(18):
                self.synth(c, i)
            self.assertEqual(scanner.visual_pairs(c), (100, 100, True))
            self.synth(c, 19)
            self.assertEqual(scanner.visual_pairs(c), (71, 71, False))

    def v21_visual_open_limit(self):
        with C.db() as c:
            for i in range(16):
                self.synth(c, i)
            with patch.dict(os.environ, {"MAX_OPEN_VISUAL": "100"}):
                self.assertEqual(scanner.visual_pairs(c), (100, 100, True))
                self.assertEqual(scanner.visual_pairs(c), (0, 0, True))
            self.assertEqual(scanner.visual_pairs(c), (20, 20, False))

    def v21_threshold_changed(self):
        with C.db() as c:
            self.synth(c, 1)
            self.synth(c, 2, 63)
            self.assertEqual(scanner.visual_pairs(c), (1, 1, False))
            with patch.dict(os.environ, {"SIMILAR_DISTANCE": "4"}):
                self.assertEqual(scanner.visual_pairs(c), (0, 1, False))
                self.assertFalse(c.execute("SELECT 1 FROM pairs WHERE active=1").fetchone())

    def v21_ml_only_requires_geometry(self):
        v = np.zeros(1000, dtype="<f2")
        v[0] = 1
        with C.db() as c:
            for i, q in enumerate([self.a, self.b]):
                _sha, sig = C.sha_file(q)
                scanner.upsert(
                    c,
                    "Import/" + q.name,
                    sig,
                    f"{i:064x}",
                    ("0" * 16 if not i else "f" * 16, 80, 80, 2.0, 5.0, 0),
                    Q.VERSION,
                    None,
                    "unit",
                    bytes([44]) * 192,
                    v.tobytes(),
                )
            with patch.object(Q, "match_geometry", return_value=False) as proof:
                self.assertEqual(scanner.visual_pairs(c), (0, 1, False))
                proof.assert_called_once()

    def v21_preselection_matches_reference(self):
        rng = np.random.default_rng(42)
        hashes = [int(x) for x in rng.integers(0, 2**61, 20)]
        hashes.extend(x ^ 7 for x in hashes[:10])
        with C.db() as c:
            for i, h in enumerate(hashes):
                self.synth(c, i, h)
            scanner.visual_pairs(c)
            expected = {
                (i, j)
                for i in range(len(hashes))
                for j in range(i + 1, len(hashes))
                if (hashes[i] ^ hashes[j]).bit_count() <= 6
            }
            actual = {
                (int(a[5:10]), int(b[5:10]))
                for a, b in c.execute("SELECT a,b FROM pairs WHERE active=1")
            }
            self.assertEqual(actual, expected)
            self.assertGreaterEqual(len(actual), 10)

    def v21_rep_changed_after_rename(self):
        with Image.open(self.a) as im:
            im.save(self.p / "variant.png")
        scanner.scan("full", lambda: None)
        self.a.rename(self.p / "z.jpg")
        scanner.scan("full", lambda: None)
        pair = self.pair("similar")
        self.assertEqual({pair["a"], pair["b"]}, {"Import/b.jpg", "Import/variant.png"})

    def v21_no_export_without_opt_in(self):
        out = self.data / "out"
        with patch.dict(os.environ, {"OUTBOX_ROOT": str(out), "NOTIFY_ENABLED": "false"}):
            with C.db() as c:
                C.event(c, "Ein Foto in isolierter Quarantäne.")
            C.publish_events()
        self.assertFalse(out.exists())
        with C.db() as c:
            self.assertEqual(c.execute("SELECT sent FROM events").fetchone()[0], 2)

    def v21_notifier_boundaries(self):
        self.assertFalse(C.allowed_message("Privat /image.jpg"))
        self.assertFalse(C.allowed_message("Ein Foto in isolierter Quarantäne.\n"))
        self.assertTrue(C.allowed_message("Ein Foto in isolierter Quarantäne."))
        with self.assertRaises(RuntimeError):
            notify.DenyRedirect().redirect_request()
        with self.assertRaises(ValueError):
            notify.send("invalid", "0", "")

    def v21_sqlite_fallback(self):
        for version in [(3, 40, 1), (3, 51, 2)]:
            self.assertEqual(C.journal_mode(version), "PERSIST")
        self.assertEqual(C.journal_mode((3, 51, 3)), "WAL")
        with patch.object(sqlite3, "sqlite_version_info", (3, 40, 1)):
            C.init_db()
            scanner.scan("exact")
            with C.db() as c:
                self.assertEqual(c.execute("PRAGMA journal_mode").fetchone()[0], "persist")
                self.assertEqual(c.execute("PRAGMA quick_check").fetchone()[0], "ok")

    def v21_newer_db_blocked(self):
        with C.db() as c:
            c.execute("PRAGMA user_version=999")
        with self.assertRaises(RuntimeError):
            C.init_db()
        with contextlib.closing(sqlite3.connect(C.DB)) as c:
            self.assertEqual(c.execute("PRAGMA user_version").fetchone()[0], 999)

    def v21_visual_time_budget(self):
        with (
            C.db() as c,
            patch.dict(os.environ, {"MAX_VISUAL_PAIRS": "100", "VISUAL_BATCHES": "1"}),
        ):
            for i in range(18):
                self.synth(c, i)
            self.assertEqual(scanner.visual_pairs(c, True), (100, 100, True))
            self.assertEqual(scanner.visual_pairs(c, True), (53, 53, False))

    def v21_vector_spill(self):
        from contextlib import ExitStack

        from pdc import visual

        vec = np.zeros(1000, dtype="<f2")
        vec[0] = 1
        with C.db() as c, patch.dict(os.environ, {"VECTOR_RAM_MB": "8"}), ExitStack() as stack:
            self.synth(c, 1, 1, vec.tobytes())
            table = visual.vectors(c, 4300, stack)
            self.assertIsInstance(table, np.memmap)
            table[13] = vec
            self.assertEqual(table[13, 0], 1)

    def v21_compare_retry(self):
        from pdc import visual

        with C.db() as c:
            self.synth(c, 1)
            self.synth(c, 2)
            with patch.object(visual, "evaluate", side_effect=FileNotFoundError):
                self.assertEqual(scanner.visual_pairs(c), (0, 0, True))
                self.assertEqual(C.setting(c, "visual_retry"), "1")
            self.assertEqual(scanner.visual_pairs(c), (1, 1, False))

    def v21_low_space(self):
        scanner.scan("exact")
        with patch.object(shutil, "disk_usage") as space:
            space.return_value.free = 10
            self.assertEqual(self.job("move", self.pair()["id"], "b")["status"], "failed")
        self.assertTrue(self.b.exists())
        self.assertEqual(list(self.q.iterdir()), [])

    def v21_duplicate_fields(self):
        form = self.approval()
        self.assertIn(
            "400", self.wsgi("/action", "POST", list(form.items()) + [("choice", "a")])["status"]
        )

    def v21_valid_confirmation_roundtrip(self):
        form = self.approval()
        self.assertIn("303", self.wsgi("/action", "POST", form)["status"])
        self.assertTrue(writer.process_one())
        with C.db() as c:
            mid = c.execute("SELECT id FROM moves WHERE status='quarantined'").fetchone()[0]
        form = {"csrf": self.csrf(), "action": "restore", "target": mid, "choice": ""}
        html = self.wsgi("/confirm", "POST", form)["body"]
        form["confirm"] = re.search(rb'name="confirm" value="([^"]+)"', html)[1].decode()
        self.assertIn("303", self.wsgi("/action", "POST", form)["status"])
        self.assertTrue(writer.process_one())
        self.assertEqual(self.a.read_bytes(), self.b.read_bytes())
        with C.db() as c:
            self.assertEqual(
                c.execute("SELECT count(*) FROM files WHERE present=1").fetchone()[0], 2
            )


def load_tests(loader, tests, pattern):
    return unittest.TestSuite(V21(name) for name in dir(V21) if name.startswith("v21_"))
