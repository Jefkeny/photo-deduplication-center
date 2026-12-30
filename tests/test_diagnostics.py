"""Synthetic files only. No Telegram traffic and no real NAS paths."""

import contextlib
import io
import logging
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from support import C, V

from pdc import __main__ as service
from pdc import bootstrap, diagnostics, notify


class Diagnostics(unittest.TestCase):
    def setUp(self):
        stack = contextlib.ExitStack()
        self.addCleanup(stack.close)
        self.root = Path(stack.enter_context(tempfile.TemporaryDirectory()))
        stack.enter_context(patch.multiple(C, DATA=self.root / "data", OUTBOX=self.root / "outbox"))
        stack.enter_context(patch.dict(os.environ, PDC_GUI="1", PDC_HOME=str(self.root / "config")))
        stack.enter_context(patch.multiple(C.LOG, handlers=[], propagate=False, level=logging.INFO))
        self.output = stack.enter_context(contextlib.redirect_stdout(io.StringIO()))
        for folder in (C.DATA, C.OUTBOX):
            folder.mkdir(mode=0o700)

    def test_role_files_and_console(self):
        for role in diagnostics.ROLES:
            diagnostics.configure(role)
            logger = notify.LOG if role == "notify" else C.LOG
            logger.info("START · %s", role)
            p = (C.OUTBOX if role == "notify" else C.DATA) / (role + ".log")
            self.assertIn("START · " + role, p.read_text())
            self.assertIn("START · " + role, self.output.getvalue())
            self.assertEqual(p.stat().st_mode & 0o777, 0o600)
        self.assertEqual([p.name for p in C.OUTBOX.iterdir()], ["notify.log"])

    def test_setup_buffers_before_dropping_root_and_rotates(self):
        diagnostics.configure("setup")
        path = C.DATA / "setup.log"
        with patch.object(os, "getuid", return_value=0):
            C.LOG.info("vor der Prüfung")
            self.assertFalse(path.exists())
        C.LOG.info("nach der Prüfung")
        self.assertIn("vor der Prüfung", path.read_text())
        with patch.object(diagnostics, "LIMIT", 250):
            for i in range(12):
                C.LOG.info("Protokollzeile %s", i)
            self.assertIn("Protokollzeile 11", path.read_text())
            self.assertLessEqual(path.stat().st_size, 250)
        self.assertEqual(sorted(p.name for p in C.DATA.iterdir()), ["setup.log", "setup.log.1"])

    def test_log_cannot_modify_links_and_does_not_disable_stdout(self):
        target = self.root / "private"
        target.write_text("unchanged")
        target.chmod(0o600)
        (C.DATA / "web.log").symlink_to(target)
        os.link(target, C.DATA / "writer.log")
        for role in ("web", "writer"):
            diagnostics.configure(role)
            with contextlib.redirect_stderr(io.StringIO()):
                C.LOG.error("Testfehler")
            self.assertIn("Testfehler", self.output.getvalue())
        self.assertEqual(target.read_text(), "unchanged")
        self.assertFalse((C.DATA / "writer.log.1").exists())

    def test_no_reporting_into_photo_bind(self):
        rows = {
            C.DATA: ("1", Path("/project/data")),
            V.home() / "meta": ("1", Path("/project/config/meta")),
        }
        for path in (C.PHOTOS / "main", C.PHOTOS / "s1", C.QUARANTINE, C.TARGET):
            rows[path] = ("2", Path("/some/library"))
        self.assertTrue(bootstrap.safe_error_directory(rows, os.getuid(), os.getgid()))
        rows[C.PHOTOS / "main"] = ("1", Path("/project"))
        self.assertFalse(bootstrap.safe_error_directory(rows, os.getuid(), os.getgid()))

    def test_notifier_waits_when_scanner_is_absent(self):
        self.assertFalse(notify.allowed(C.OUTBOX))
        with (
            patch.object(notify, "send") as send,
            patch.object(V, "reveal") as decrypt,
            patch.object(notify.time, "sleep", side_effect=SystemExit),
            self.assertRaises(SystemExit),
        ):
            notify.loop()
        send.assert_not_called()
        decrypt.assert_not_called()

        def active(role):
            self.assertEqual(role, "scanner")
            self.assertTrue(notify.allowed(C.OUTBOX))

        with patch.object(service, "loop", side_effect=active):
            service.scanner_loop()
        self.assertFalse(notify.allowed(C.OUTBOX))
        with patch.dict(os.environ, PDC_GUI="0"):
            self.assertTrue(notify.allowed(C.OUTBOX))
