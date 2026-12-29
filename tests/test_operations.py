from support import C, Fixture, P, S, W, picture


class Operations(Fixture):
    def test_exact_and_restore(self):
        self.duo()
        self.scan()
        self.assertEqual(self.pending(), 1)
        W.run_next()
        with C.db() as c:
            self.assertFalse(
                C.setting(c, "attention"), list(map(tuple, c.execute("select * from tasks")))
            )
            mid = c.execute("SELECT id FROM journal WHERE status='quarantined'").fetchone()[0]
        self.assertFalse((self.s / "new.jpg").exists())
        self.assertEqual((self.main / "a.jpg").read_bytes(), self.img)
        self.assertEqual((C.QUARANTINE / "s1/new.jpg").read_bytes(), self.img)
        self.scan()
        with C.db() as c:
            P.approve(c, P.restore(c, mid, "original"))
        W.run_next()
        self.assertEqual((self.s / "new.jpg").read_bytes(), self.img)
        self.scan()
        self.assertEqual(self.pending(), 0)
        (self.s / "new.jpg").rename(self.s / "renamed.jpg")
        (self.s / "third.jpg").write_bytes(self.img)
        self.scan()
        with C.db() as c:
            self.assertTrue(C.protected(c, C.linked(c, "s1/renamed.jpg")))
            self.assertEqual(self.pending(), 1)
            self.assertFalse(C.protected(c, C.linked(c, "s1/third.jpg")))

    def test_outage_and_return(self):
        self.duo()
        self.scan()
        original = C.PHOTOS / "s2"
        original.rename(C.PHOTOS.parent / "offline")
        W.run_next()
        self.assertTrue((self.s / "new.jpg").exists())
        (self.s / "added.png").write_bytes(picture(7, "PNG"))
        self.assertEqual(S.scan(), "offline")
        with C.db() as c:
            self.assertTrue(C.linked(c, "s1/added.png"))
            self.assertFalse(C.setting(c, "verified"))
            self.assertTrue(C.setting(c, "missing"))
        (C.PHOTOS.parent / "offline").rename(original)
        with C.db() as c:
            C.gate(c, C.offline())
            with self.assertRaises(ValueError):
                C.guard(c)
        self.scan()
        self.assertEqual(self.pending(), 1)

    def test_live_pair_differs(self):
        self.duo()
        (self.main / "a.mov").write_bytes(b"one")
        (self.s / "new.mov").write_bytes(b"two")
        self.scan()
        self.assertFalse(self.pending())
        with C.db() as c:
            self.assertEqual(
                c.execute("select kind from pairs where active=1").fetchone()[0], "bundle"
            )

    def test_group_moves_together(self):
        self.duo()
        for p in (self.main / "a.xmp", self.s / "new.xmp"):
            p.write_bytes(b"xml")
        self.scan()
        W.run_next()
        self.assertTrue((C.QUARANTINE / "s1/new.xmp").exists())
        self.assertFalse((self.s / "new.xmp").exists())

    def test_same_root_not_automatic(self):
        for r in (self.main, self.s):
            (r / "a.jpg").write_bytes(picture(2 if r == self.s else 6))
            (r / "b.jpg").write_bytes((r / "a.jpg").read_bytes())
        self.scan()
        self.assertFalse(self.pending())

    def test_auto_disabled(self):
        self.options(secondary=[])
        self.duo()
        self.scan()
        self.assertFalse(self.pending())

    def test_skip_and_compare(self):
        self.duo()
        (self.s / "broken.heic").write_bytes(b"broken")
        (self.s / "v.mov").write_bytes(b"\x00\x00\x00\x00ftyp" + b"x" * 50)
        self.scan()
        self.assertEqual(self.pending(), 1)
        with C.db() as c:
            self.assertEqual(c.execute("SELECT count(*) FROM exclusions").fetchone()[0], 1)
