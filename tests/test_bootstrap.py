"""Compose-only first-run and restart tests. UID changes are tested on Linux runners."""

import os
import secrets
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from support import C, V

from pdc import bootstrap as B
from pdc import settings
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
                    "code": self.code.read_text().strip(),
                },
            )
        return pw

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
