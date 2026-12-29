import io
import json
from unittest.mock import patch

from PIL import Image
from support import C, Fixture, H, P, S, W, picture

from pdc import views


class Safety(Fixture):
    def test_limit_before_first_file(self):
        self.duo()
        self.options(gb=1)
        original = P.entry

        def larger(*args):
            return dict(original(*args), size=10**9 + 1)

        with patch.object(P, "entry", larger):
            self.scan()
        self.assertFalse(self.pending())
        with C.db() as c:
            r = c.execute("SELECT status,total FROM plans").fetchone()
            self.assertEqual(tuple(r), ("limit", 10**9 + 1))
        self.assertTrue((self.s / "new.jpg").exists())

    def test_preview_cannot_bypass_consent(self):
        self.duo()
        self.options(secondary=[])
        self.scan()
        with C.db() as c:
            key = c.execute("SELECT id FROM pairs WHERE active=1").fetchone()[0]
            job = P.manual(c, key, "a")
            c.execute("UPDATE plans SET status='queued' WHERE id=?", (job,))
            P.queue(c, job)
        W.run_next()
        with C.db() as c:
            self.assertTrue(C.setting(c, "attention"))
        self.assertTrue((self.s / "new.jpg").exists())

    def test_tampered_plan(self):
        self.duo()
        self.scan()
        with C.db() as c:
            c.execute("UPDATE plans SET manifest='[]'")
        W.run_next()
        with C.db() as c:
            self.assertTrue(C.setting(c, "attention"))
        self.assertTrue((self.s / "new.jpg").exists())

    def test_automatic_simulation(self):
        self.duo()
        self.options(simulate=True)
        self.scan()
        self.assertFalse(self.pending())
        with C.db() as c:
            key = c.execute("SELECT id FROM plans WHERE status='simulation'").fetchone()[0]
            P.approve(c, key)
        W.run_next()
        self.assertTrue((C.QUARANTINE / "s1/new.jpg").exists())

    def test_changed_reference_before_writer(self):
        self.duo()
        self.scan()
        (self.main / "a.jpg").write_bytes(picture(8))
        W.run_next()
        self.assertTrue((self.s / "new.jpg").exists())
        self.assertFalse((C.QUARANTINE / "s1/new.jpg").exists())

    def test_break_between_copy_and_retire(self):
        self.duo()
        self.scan()
        with patch.object(W, "rename_noreplace", side_effect=OSError("Test")):
            W.run_next()
        self.assertTrue((self.s / "new.jpg").exists())
        with C.db() as c:
            W.recover(c)
            with self.assertRaises(ValueError):
                C.guard(c)
            self.assertEqual(c.execute("SELECT status FROM journal").fetchone()[0], "copied")

    def test_restore_collision_does_not_replace(self):
        self.duo()
        for p in (self.main / "a.xmp", self.s / "new.xmp"):
            p.write_bytes(b"xml")
        self.scan()
        W.run_next()
        other = picture(8)
        (self.s / "new.jpg").write_bytes(other)
        self.scan()
        with C.db() as c:
            mid = c.execute("SELECT id FROM journal WHERE status='quarantined'").fetchone()[0]
            self.assertIn("Am bisherigen Ort", views.restore(c, "test", mid))
            P.approve(c, P.restore(c, mid, "suffix"))
        W.run_next()
        self.assertEqual((self.s / "new.jpg").read_bytes(), other)
        self.assertEqual((self.s / "new_001.jpg").read_bytes(), self.img)
        self.assertEqual((self.s / "new_001.xmp").read_bytes(), b"xml")
        self.scan()
        self.assertFalse(self.pending())

    def test_select_multiple_folders(self):
        for i, k in enumerate(["F1", "F2", "F3"]):
            (self.s / k).mkdir()
            (self.s / k / "raw.dng").write_bytes(b"raw" + bytes([i]))
        (C.TARGET / "F1").mkdir()
        (C.TARGET / "F1/raw.dng").write_bytes(b"other")
        self.scan()
        with C.db() as c:
            P.approve(c, P.export(c, "s1", "F1\nF2"))
        W.run_next()
        self.assertEqual((C.TARGET / "F1/raw.dng").read_bytes(), b"other")
        self.assertTrue((C.TARGET / "F1/raw_001.dng").exists())
        self.assertTrue((C.TARGET / "F2/raw.dng").exists())
        self.assertTrue((self.s / "F3/raw.dng").exists())

    def test_readonly_and_stable(self):
        self.duo()
        self.options(age=60)
        self.scan()
        self.assertFalse(self.pending())
        self.options(age=0, readonly=["s1"])
        self.scan()
        self.assertFalse(self.pending())
        with C.db() as c:
            k = c.execute("SELECT id FROM pairs").fetchone()[0]
            for keep in "ab":
                with self.assertRaises(ValueError):
                    P.manual(c, k, keep)

    def test_empty_root_and_partial_recovery(self):
        self.duo()
        self.options(secondary=[])
        self.scan()
        with C.db() as c:
            P.retain(c, c.execute("SELECT id FROM pairs").fetchone()[0])
        (self.s / "new.jpg").rename(self.s.parent / "separate.jpg")
        self.assertEqual(S.scan(), "offline")
        with C.db() as c:
            self.assertTrue(C.protected(c, C.linked(c, "s1/new.jpg")))
            self.assertTrue(C.setting(c, "missing"))
        (self.s.parent / "separate.jpg").rename(self.s / "new.jpg")
        self.scan()
        with C.db() as c:
            self.assertTrue(C.protected(c, C.linked(c, "s1/new.jpg")))
            C.guard(c)

    def test_video_raw_heic_and_cache(self):
        image = Image.open(io.BytesIO(self.img))
        image.save(self.s / "bild.heic", "HEIF", quality=60)
        (self.s / "bild.mov").write_bytes(b"\0\0\0\x14ftypqt  " + b"\0" * 100)
        (self.s / "raw.nef").write_bytes(b"\x01raw")
        (self.s / "movie.mov").write_bytes(b"\0\0\0\x14ftypqt  " + b"\0" * 32)
        self.scan()
        with C.db() as c:
            r = C.linked(c, "s1/bild.heic")
            self.assertEqual(r["role"], "image")
            self.assertEqual(len(json.loads(r["parts"])), 2)
            self.assertEqual(r["width"], 300)
            self.assertIsNotNone(r["quality"])
            self.assertEqual(len(r["embedding"]), 2000)
            self.assertEqual(C.linked(c, "s1/movie.mov")["role"], "video")
            self.assertEqual(C.linked(c, "s1/raw.nef")["role"], "raw")
        self.scan()
        with C.db() as c:
            self.assertIn(
                "0 Hashes · 4 aus Cache · 0 Bildanalysen",
                c.execute("SELECT summary FROM runs ORDER BY rowid DESC").fetchone()[0],
            )

    def test_symlinks_and_system_folders(self):
        self.duo()
        self.options(secondary=[])
        (self.s / "linked.jpg").symlink_to(self.main / "a.jpg")
        for k in (
            "@eaDir",
            "#recycle",
            "Mac.photoslibrary",
            "Lightroom.lrdata",
            ".cache",
            "Amazon Photos",
        ):
            sub = self.s / k
            sub.mkdir()
            (sub / "x.jpg").write_bytes(self.img)
        self.scan()
        with C.db() as c:
            self.assertEqual(
                c.execute("SELECT count(*) FROM files WHERE lib='s1' AND present=1").fetchone()[0],
                2,
            )
            self.assertTrue(C.linked(c, "s1/Amazon Photos/x.jpg")["restricted"])
            self.assertIsNone(C.linked(c, "s1/linked.jpg"))
        for x in ("../../A", "/root", "a/../x", "@eadir/file"):
            with self.assertRaises(ValueError):
                C.validate_rel(x)

    def test_sha_clone_with_new_exif_is_not_binary(self):
        self.duo()
        img = Image.open(io.BytesIO(self.img))
        img.save(self.s / "new.jpg", format="JPEG", quality="keep", exif=b"Exif\x00\x00")
        self.scan()
        self.assertFalse(self.pending())
        with C.db() as c:
            self.assertEqual(
                c.execute("SELECT count(*) FROM pairs WHERE active=1 AND kind='exact'").fetchone()[
                    0
                ],
                0,
            )
            self.assertTrue(
                c.execute(
                    "SELECT count(*) FROM pairs WHERE active=1 AND kind='similar'"
                ).fetchone()[0]
            )

    def test_main_group_requires_elected_original(self):
        for n in ("a", "b", "c"):
            (self.main / (n + ".jpg")).write_bytes(self.img)
        self.scan()
        self.assertFalse(self.pending())
        with C.db() as c:
            k = c.execute("SELECT id FROM pairs").fetchone()[0]
            with self.assertRaises(ValueError):
                P.manual(c, k, "a", whole=True)
            C.set_setting(c, "active", "auto")
            C.set_setting(c, "authorized", C.layout()["revision"])
        with patch.dict("os.environ", {"MAIN_RO": "false"}):
            self.scan()
            self.assertFalse(self.pending())
            with C.db() as c:
                P.approve(c, P.manual(c, k, "a", whole=True))
            W.run_next()
        self.assertTrue((self.main / "a.jpg").is_file())
        self.assertEqual(len(list((C.QUARANTINE / "main").glob("*.jpg"))), 2)

    def test_explicit_retention_consent_required(self):
        self.duo()
        self.scan()
        W.run_next()
        self.options(retention=1)
        self.scan()
        with C.db() as c:
            rec = c.execute("SELECT id FROM journal").fetchone()
            with (
                patch.object(C, "now", return_value=C.now() + 86401),
                self.assertRaises(ValueError),
            ):
                W.execute_one(c, "purge", {"src": rec[0]}, C.policy(c))
        self.assertTrue((C.QUARANTINE / "s1/new.jpg").exists())

    def test_jpeg_alias_and_optional_unknown_companion(self):
        self.duo()
        (self.s / "new.jpg").rename(self.s / "new.jpeg")
        (self.s / "new.edit").write_bytes(b"unknown")
        self.scan()
        self.assertFalse(self.pending())
        (self.s / "new.edit").rename(self.s / "unrelated.edit")
        self.scan()
        self.assertEqual(self.pending(), 1)
        with C.db() as c:
            self.assertEqual(
                c.execute("SELECT kind FROM pairs WHERE active=1").fetchone()[0], "exact"
            )

    def test_incomplete_directory_stays_blocked_until_scan(self):
        self.duo()
        self.scan()
        with C.db() as c:
            C.gate(c, ["s2"])
            C.monitor(c)
            self.assertEqual(C.setting(c, "missing"), "s2")
            self.assertFalse(C.setting(c, "verified"))
        self.assertEqual(self.pending(), 0)
        self.scan()
        self.assertEqual(self.pending(), 1)

    def test_new_companion_after_approval(self):
        self.duo()
        self.scan()
        (self.s / "new.xmp").write_bytes(b"unknown")
        W.run_next()
        self.assertTrue((self.s / "new.jpg").is_file())
        self.assertTrue((self.s / "new.xmp").is_file())
        with C.db() as c:
            self.assertTrue(C.setting(c, "attention"))

    def test_named_external_roots(self):
        from pdc import groups as G

        for name in sorted(C.EXTERNAL):
            path = str(self.s / name)
            self.assertTrue(G.catalog_path(path))
            self.assertTrue(H.external(path))
        (self.s / "Amazon Photos").mkdir()
        d = H.parse(H.ENV.read_text())
        d["SECONDARY_1"] = str(self.s / "Amazon Photos")
        cfg = H.validated(d)
        self.assertTrue(cfg["roots"]["s1"]["external"])
        text = H.compose(d).decode()
        self.assertNotIn("target: /libraries/s1, read_only: false", text)

    def test_only_main_without_quarantine(self):
        d = H.parse(H.ENV.read_text())
        for key in ("SECONDARY_1", "SECONDARY_2", "QUARANTINE", "TARGET"):
            d[key] = ""
        cfg = H.validated(d)
        self.assertEqual(list(cfg["roots"]), ["main"])
        self.assertNotIn("/delivery", H.compose(d).decode())
        self.assertNotIn("/quarantine", H.compose(d).decode())
        self.assertNotIn("OUTBOX_DIR", H.compose(d).decode())

    def test_links_cannot_be_used_as_target(self):
        outside = self.main / "outside"
        outside.mkdir()
        (C.TARGET / "vacation").symlink_to(outside, target_is_directory=True)
        (self.s / "vacation").mkdir()
        (self.s / "vacation/one.jpg").write_bytes(self.img)
        self.scan()
        with C.db() as c:
            P.approve(c, P.export(c, "s1"))
        W.run_next()
        self.assertFalse((outside / "one.jpg").exists())
        self.assertTrue((self.s / "vacation/one.jpg").is_file())
