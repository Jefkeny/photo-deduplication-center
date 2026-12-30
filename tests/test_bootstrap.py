"""Compose-only first-run and restart tests. UID changes are tested on Linux runners."""

import os
import secrets
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from support import C, V, picture

from pdc import bootstrap as B
from pdc import scanner, settings
from pdc.__main__ import report_writer


class FirstRun(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        base = Path(tmp.name)
        project = base / "volume1/docker/PDC"
        values = {
            "PUID": str(os.getuid()),
            "PGID": str(os.getgid()),
            "MAIN": B.DEMO,
            "MAIN_RO": "true",
            "SECONDARY_1": "",
            "SECONDARY_RO": "false",
            "QUARANTINE": "",
            "TARGET": "",
            "PDC_HOME": str(project / "config"),
            "PDC_KEY_ROOT": str(project / "keys"),
            "PDC_GUI": "1",
            "SCAN_RAM": "4g",
            "PDC_NETWORK": "bridge",
            "WEB_PORT": "8096",
            "WEB_BIND_IP": "127.0.0.1",
            "FORWARDED_ALLOW_IPS": "127.0.0.1",
            "HTTPS_REQUIRED": "false",
        }
        paths = {
            "DATA": project / "data",
            "OUTBOX": project / "outbox",
            "DB": project / "data/pdc2.sqlite3",
            "LAYOUT": project / "config/meta/layout.json",
            "PHOTOS": base / "photos",
            "QUARANTINE": base / "quarantine",
            "TARGET": base / "photos/main/reviewed",
        }
        for ctx in (patch.dict(os.environ, values), patch.multiple(C, **paths)):
            ctx.start()
            self.addCleanup(ctx.stop)
        self.root = project
        for path in [*B.storage().values(), C.TARGET, C.PHOTOS / "s1", C.QUARANTINE]:
            path.mkdir(mode=0o700, parents=True)
        self.code = V.home() / "ui" / B.CODE

    def full(self):
        os.environ.update(
            MAIN="/volume1/test/main",
            TARGET="/volume1/test/main/reviewed",
            SECONDARY_1="/volume1/test/second",
            QUARANTINE="/volume1/test/quarantine",
        )

    def account(self):
        pw = secrets.token_urlsafe(24)
        with C.db() as c:
            settings.initial(
                c,
                {
                    "user": "admin",
                    "new": pw,
                    "again": pw,
                    "confirm": "1",
                    "csrf": "form",
                    "ticket": settings.reserve(c, "form", self.code.read_text().strip()),
                },
            )
        return pw

    def test_empty_extracted_runtime_directories_only(self):
        for name, path in B.storage().items():
            path.chmod(0o755)
            B.secure_empty_bind(name, path, os.getuid(), os.getgid())
            self.assertEqual(path.stat().st_mode & 0o777, 0o700)
        B.initialize()
        self.assertTrue(self.code.is_file())
        directory = V.home() / "ui"
        directory.chmod(0o755)
        with self.assertRaisesRegex(ValueError, "nicht leer"):
            B.secure_empty_bind("config/ui", directory, os.getuid(), os.getgid())
        self.assertEqual(directory.stat().st_mode & 0o777, 0o755)
        self.assertTrue(self.code.is_file())

    def test_source_archive_only_zero_byte_markers_allowed(self):
        for name, path in B.storage().items():
            (path / ".pdc-empty").touch()
            path.chmod(0o755)
            B.secure_empty_bind(name, path, os.getuid(), os.getgid())
        self.assertTrue(B.uninitialized(C.OUTBOX))
        B.initialize()
        B.initialize()
        self.assertTrue(self.code.is_file())
        self.assertFalse(B.uninitialized(C.DATA))
        (C.OUTBOX / ".pdc-empty").write_bytes(b"existing data")
        self.assertFalse(B.uninitialized(C.OUTBOX))
        sample = self.root / "sample"
        sample.mkdir()
        (sample / ".pdc-empty").symlink_to(C.OUTBOX / ".pdc-empty")
        self.assertFalse(B.uninitialized(sample))

    def test_never_adopt_foreign_or_writable_or_linked_bind(self):
        C.DATA.chmod(0o755)
        with self.assertRaises(ValueError):
            B.secure_empty_bind("data", C.DATA, os.getuid() + 1, os.getgid())
        with self.assertRaises(ValueError):
            B.secure_empty_bind("data", C.DATA, os.getuid(), os.getgid() + 1)
        link = self.root / "linked"
        link.symlink_to(C.DATA)
        with self.assertRaises(OSError):
            B.secure_empty_bind("data", link, os.getuid(), os.getgid())
        self.assertEqual(C.DATA.stat().st_mode & 0o777, 0o755)
        C.DATA.chmod(0o777)
        with self.assertRaises(ValueError):
            B.secure_empty_bind("data", C.DATA, os.getuid(), os.getgid())
        self.assertEqual(C.DATA.stat().st_mode & 0o777, 0o777)

    def test_gui_update_keeps_existing_account_and_keys(self):
        with patch.object(B, "__version__", "2.0.0-rc.2"):
            B.initialize()
            self.account()
        files = [V.home() / "ui/settings.json", self.code, *[V.key_file(role) for role in B.KEYS]]
        previous = [p.read_bytes() for p in files]
        cfg = C.layout()
        B.initialize()
        self.assertEqual(previous, [p.read_bytes() for p in files])
        self.assertEqual(C.layout()["instance"], cfg["instance"])
        self.assertEqual(C.layout()["revision"], cfg["revision"])
        self.assertTrue(C.layout()["startup"]["PDC_IMAGE"].endswith(":" + B.__version__))
        with C.db() as c:
            self.assertEqual(C.setting(c, "setup"), "1")

    def change_sources(self, full=True):
        (C.PHOTOS / "main").rename(C.PHOTOS / "old-demo")
        C.TARGET.mkdir(parents=True)
        if full:
            self.full()
        else:
            os.environ["MAIN"] = "/volume1/photo/"

    def test_demo_to_main_and_secondary_isolated_and_repeatable(self):
        B.initialize()
        password = self.account()
        demo = picture(3)
        (C.PHOTOS / "main" / "A.jpg").write_bytes(demo)
        (C.PHOTOS / "main" / "B.jpg").write_bytes(demo)
        self.assertEqual(scanner.scan(), "done")
        old = C.layout()
        old_index = C.database()
        with C.db() as c:
            self.assertEqual(
                c.execute("SELECT COUNT(*) FROM pairs WHERE kind='exact'").fetchone()[0], 1
            )
            C.save_policy(
                c, dict(C.policy(c), retention=30, zoom=2.2, variants=["resolution"], age=0)
            )
        keys = B.key_hashes()
        cred = (V.home() / "telegram/access.enc").read_bytes()
        self.change_sources()
        new = picture(4)
        src = C.PHOTOS / "s1" / "B.jpg"
        main = C.PHOTOS / "main" / "A.jpg"
        for path in (src, main):
            path.write_bytes(new)
        B.initialize()
        current = C.layout()
        self.assertNotEqual(old["instance"], current["instance"])
        self.assertNotEqual(old["epoch"], current["epoch"])
        self.assertNotEqual(old_index, C.database())
        self.assertTrue(V.check_password(password))
        self.assertEqual(cred, (V.home() / "telegram/access.enc").read_bytes())
        self.assertEqual(keys, B.key_hashes())
        for role in ("web", "writer", "scanner"):
            B.verify_runtime(current, role)
        with C.db() as c:
            self.assertEqual(C.setting(c, "setup"), "1")
            self.assertEqual(C.setting(c, "active"), "manual")
            self.assertFalse(C.setting(c, "verified"))
            self.assertEqual(C.setting(c, "scan"), "1")
            self.assertEqual(C.policy(c)["zoom"], 2.2)
            for key in ("secondary", "retention", "variants"):
                self.assertFalse(C.policy(c)[key])
            for table in ("files", "pairs", "runs", "plans", "tasks", "journal"):
                self.assertIsNone(c.execute("SELECT 1 FROM " + table).fetchone())
            report_writer(c, current)
        self.assertEqual(scanner.scan(), "done")
        with C.db() as c:
            self.assertEqual(
                c.execute("SELECT a,b FROM pairs WHERE kind='exact'").fetchone()["a"], "main/A.jpg"
            )
            self.assertIsNone(c.execute("SELECT 1 FROM tasks").fetchone())
        B.initialize()
        self.assertEqual(C.layout(), current)
        with C.db(old_index) as c:
            self.assertEqual(C.setting(c, "instance"), old["instance"])
            self.assertEqual(c.execute("SELECT count(*) FROM files").fetchone()[0], 2)
        for path in (src, main):
            self.assertEqual(path.read_bytes(), new)
        self.assertEqual((C.PHOTOS / "old-demo" / "A.jpg").read_bytes(), demo)
        self.assertEqual(list(C.QUARANTINE.iterdir()), [])
        os.environ["SECONDARY_1"] = "/volume1/other"
        with self.assertRaisesRegex(ValueError, "Bibliothek geändert"):
            B.initialize()
        self.assertEqual(C.layout(), current)

    def test_demo_switch_before_registration_keeps_code(self):
        B.initialize()
        code = self.code.read_bytes()
        self.change_sources(False)
        B.initialize()
        self.assertEqual(C.layout()["roots"]["main"]["path"], "/volume1/photo")
        self.assertEqual(code, self.code.read_bytes())
        with C.db() as c:
            self.assertFalse(C.setting(c, "setup"))
        self.account()
        B.initialize()
        current = C.database()
        current.rename(current.with_suffix(".backup"))
        with self.assertRaisesRegex(ValueError, "Index fehlt"):
            B.initialize()
        self.assertFalse(current.exists())

    def test_demo_switch_power_failure_leaves_old_layout(self):
        B.initialize()
        password = self.account()
        old = C.LAYOUT.read_bytes()
        self.change_sources(False)
        original = V.put

        def fail_layout(path, data):
            if path == C.LAYOUT:
                raise OSError("test failure before commit")
            original(path, data)

        with patch.object(V, "put", side_effect=fail_layout), self.assertRaises(OSError):
            B.initialize()
        self.assertEqual(C.LAYOUT.read_bytes(), old)
        self.assertEqual(C.database(), C.DB)
        with C.db() as c:
            self.assertEqual(C.setting(c, "setup"), "1")
        B.initialize()
        self.assertTrue(V.check_password(password))
        self.assertTrue(C.database().is_file())
        self.assertNotEqual(C.database(), C.DB)

    def test_demo_switch_denies_busy_dangerous_or_wrong_state(self):
        B.initialize()
        self.account()
        old = C.LAYOUT.read_bytes()
        self.change_sources()
        with patch.dict(os.environ, MAIN_RO="false"), self.assertRaisesRegex(ValueError, "MAIN_RO"):
            B.initialize()
        with C.operation_lock(False), self.assertRaises(BlockingIOError):
            B.initialize()
        with C.db() as c:
            C.set_setting(c, "attention", "Stop")
        with self.assertRaisesRegex(ValueError, "Sicherheitsstopp"):
            B.initialize()
        with C.db() as c:
            C.set_setting(c, "attention", "")
            c.execute("INSERT INTO tasks(status) VALUES('queued')")
        with self.assertRaisesRegex(ValueError, "Aufträgen"):
            B.initialize()
        with C.db() as c:
            C.set_setting(c, "instance", "wrong")
        with self.assertRaisesRegex(ValueError, "gehören nicht"):
            B.initialize()
        self.assertEqual(C.LAYOUT.read_bytes(), old)
        self.assertEqual(list(C.DATA.glob("library-*")), [])

    def test_blank_install_preserves_code_and_keys_then_restarts_after_login(self):
        with self.assertLogs("pdc", level="INFO") as log:
            B.initialize()
        code = self.code.read_text().strip()
        cfg = C.layout()
        self.assertNotIn(code, str(log.output) + str(cfg))
        self.assertEqual(len(code), 32)
        self.assertIn("File Station", settings.welcome("csrf"))
        self.assertTrue((self.root / "config/telegram").is_dir())
        self.assertTrue(C.DB.is_file())
        for name in B.KEYS:
            self.assertEqual(V.key_file(name).stat().st_mode & 0o777, 0o400)
        for role in ("web", "scanner", "writer"):
            B.verify_runtime(cfg, role)
        B.initialize()
        self.assertEqual(code, self.code.read_text().strip())
        self.assertEqual(C.layout(), cfg)
        password = self.account()
        self.assertNotIn(code, self.code.read_text())
        B.initialize()
        self.assertTrue(V.check_password(password))
        self.assertEqual(B.key_hashes(), cfg["key_hashes"])
        with C.db() as c:
            self.assertEqual(c.execute("PRAGMA integrity_check").fetchone()[0], "ok")
            self.assertEqual(C.setting(c, "setup"), "1")
            with self.assertRaisesRegex(ValueError, "Bereits eingerichtet"):
                settings.initial(c, {"code": code})

    def test_no_rekey_after_missing_or_replaced_key(self):
        B.initialize()
        key = V.key_file("jobs")
        key.rename(key.with_name("spare"))
        with self.assertRaises(FileNotFoundError):
            B.initialize()
        self.assertFalse(key.exists())
        V.put(key, secrets.token_bytes(32))
        with self.assertRaisesRegex(ValueError, "Schlüsselzuordnung"):
            B.initialize()

    def test_readonly_first_run_even_with_forged_settings(self):
        os.environ["MAIN_RO"] = "false"
        with self.assertRaisesRegex(ValueError, "MAIN_RO"):
            B.initialize()
        self.assertFalse(C.LAYOUT.exists())

    def test_stop_on_unrecognized_state(self):
        self.code.write_text("unrelated")
        with self.assertRaisesRegex(ValueError, "Unvollständige Einrichtung"):
            B.initialize()
        self.assertEqual(self.code.read_text(), "unrelated")
        self.assertFalse(V.key_file("jobs").exists())

    def test_changed_media_or_missing_database_stops_start(self):
        B.initialize()
        self.account()
        C.PHOTOS.joinpath("main").rename(C.PHOTOS / "previous")
        C.PHOTOS.joinpath("main").mkdir()
        with self.assertRaisesRegex(ValueError, "Bibliothek geändert"):
            B.initialize()
        (C.PHOTOS / "main").rename(C.PHOTOS / "other")
        (C.PHOTOS / "previous").rename(C.PHOTOS / "main")
        C.DB.rename(C.DB.with_suffix(".backup"))
        with self.assertRaisesRegex(ValueError, "Index fehlt"):
            B.initialize()
        self.assertFalse(C.DB.exists())

    def test_kernel_bindings_even_for_wrong_case(self):
        rows = {p: ("8:1", self.root / k) for k, p in B.storage().items()}
        rows[C.PHOTOS / "main"] = ("8:1", self.root / "demo/main")
        for p in (C.PHOTOS / "s1", C.TARGET, C.QUARANTINE):
            rows[p] = ("8:1", self.root / "demo/leer")
        # Use the distinct target mountpoint that the actual setup container has.
        with patch.object(C, "TARGET", self.root / "delivery"), patch.object(os, "statvfs") as vfs:
            del rows[C.PHOTOS / "main/reviewed"]
            rows[C.TARGET] = ("8:1", self.root / "demo/leer")
            vfs.return_value.f_flag = os.ST_RDONLY
            B.bindings(rows)
            rows[C.OUTBOX] = ("8:1", self.root.parent / "pdc/outbox")
            with self.assertRaisesRegex(ValueError, "zusammenhängend"):
                B.bindings(rows)
            rows[C.OUTBOX] = ("8:1", self.root / "outbox")
            vfs.return_value.f_flag = 0
            with self.assertRaisesRegex(ValueError, "lesende Medienpfade"):
                B.bindings(rows)

    def test_secondary_paths_and_external_write_protection(self):
        self.full()
        os.environ["TARGET"] = "/volume1/test"
        with self.assertRaises(ValueError):
            B.initialize()
        self.full()
        os.environ["SECONDARY_1"] = "/volume1/Apple Photos"
        with self.assertRaisesRegex(ValueError, "SECONDARY_RO"):
            B.initialize()
        os.environ["SECONDARY_RO"] = "true"
        B.initialize()
        self.assertTrue(C.layout()["roots"]["s1"]["external"])
        p = {}
        settings.rules(C.layout(), p, {"auto_s1": "1"})
        self.assertEqual(p["readonly"], ["s1"])
        self.assertFalse(p["secondary"])

    def test_signed_write_transition_and_return_to_readonly(self):
        self.full()
        B.initialize()
        self.account()
        os.environ["MAIN_RO"] = "false"
        with self.assertRaisesRegex(ValueError, "Zugriffswechsel"):
            B.initialize()
        os.environ["MAIN_RO"] = "true"
        with C.db() as c:
            report_writer(c, C.layout())
            C.set_setting(c, "verified", "1")
            C.set_setting(c, "reconcile", "0")
            settings.change(c, {"mode": "auto", "confirm": "1", "phrase": settings.MODE_PHRASE})
        os.environ["MAIN_RO"] = "false"
        B.initialize()
        with C.db() as c:
            report_writer(c, C.layout())
            self.assertTrue(C.main_writable(c))
            settings.change(c, {"mode": "manual"})
        os.environ["MAIN_RO"] = "true"
        B.initialize()
        with C.db() as c:
            report_writer(c, C.layout())
            self.assertFalse(C.main_writable(c))
