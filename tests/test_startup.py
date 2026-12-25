"""PDC 2.2 startup checks. All data, logs and process state are temporary."""

import contextlib
import fcntl
import io
import os
import sqlite3
import subprocess
import sys
import tempfile
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from pdc import __version__
from pdc import core as C
from pdc.startup import Startup

ROOT = Path(__file__).resolve().parents[1]
CANARY = "private-test-value-do-not-log"


class StartupChecks(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.photos = self.root / (CANARY + "-photos")
        self.data = self.root / "data"
        self.quarantine = self.root / "quarantine"
        for path in (self.photos, self.data, self.quarantine):
            path.mkdir()
        self.db = self.data / "inventory.sqlite3"
        (self.root / "pass").write_text(CANARY + "-password")
        (self.root / "invalid").write_text("CHANGE_ME_" + CANARY)
        (self.root / "job").write_text(CANARY + "-secret")
        self.env = {
            "PATH": os.environ["PATH"],
            "HOME": str(self.root),
            "PHOTO_ROOT": str(self.photos),
            "DATA_ROOT": str(self.data),
            "QUARANTINE_ROOT": str(self.quarantine),
            "LIBRARY_ID": CANARY,
            "WEB_USER": CANARY,
            "WEB_PASSWORD_FILE": str(self.root / "pass"),
            "JOB_SECRET_FILE": str(self.root / "job"),
            "CHECK_MOUNTS": "false",
            "PYTHONDONTWRITEBYTECODE": "1",
            "OPENBLAS_NUM_THREADS": "1",
            "OMP_NUM_THREADS": "1",
            "TZ": "Europe/Berlin",
        }

    def run_cli(self, role, *args, fail=None, **settings):
        result = subprocess.run(
            [sys.executable, "-m", "pdc", role, *args],
            env={**self.env, **settings},
            cwd=ROOT,
            timeout=40,
            capture_output=True,
            text=True,
            check=False,
        )
        log = result.stdout + result.stderr
        self.assertNotIn(CANARY, log)
        self.assertNotIn(str(self.root), log)
        self.assertNotIn("Traceback", log)
        if fail:
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("[FEHLER] " + fail, result.stderr)
            self.assertNotIn("[OK] " + fail, log)
            self.assertNotIn("[BEREIT]", log)
            self.assertEqual(log.count("[FEHLER]"), 1)
        else:
            self.assertEqual(result.returncode, 0, log)
            self.assertNotIn("[FEHLER]", log)
        return log

    def child(self, role):
        log = self.root / (role + ".log")
        with log.open("wb") as stream:
            proc = subprocess.Popen(
                [sys.executable, "-m", "pdc", role],
                cwd=ROOT,
                env=self.env,
                stdout=stream,
                stderr=subprocess.STDOUT,
            )

        def stop():
            if proc.poll() is None:
                proc.terminate()
                proc.wait(timeout=10)

        self.addCleanup(stop)
        return proc, log

    def wait_log(self, proc, path, text):
        deadline = time.monotonic() + 40
        while time.monotonic() < deadline:
            value = path.read_text()
            if text in value:
                self.assertNotIn(CANARY, value)
                return value
            self.assertIsNone(proc.poll(), value)
            time.sleep(0.03)
        self.fail(f"Timeout waiting for {text}")

    def test_web_preflight_steps_and_redaction(self):
        log = self.run_cli("init-web")
        self.assertIn(f"[PDC {__version__}] [web] [START]", log)
        self.assertNotIn("[BEREIT]", log)
        self.assertIn("[WARNUNG]", log)
        self.assertNotIn("[OK] MOUNTS", log)
        phases = (
            "NETZ",
            "RECHTE",
            "KONFIG",
            "SCHUTZ",
            "DB-SPERRE",
            "DB-SCHEMA",
            "BIBLIOTHEK",
            "DB-TEST",
            "WEB-MODULE",
            "ANMELDUNG",
        )
        previous = -1
        for phase in phases:
            start = log.index("[BEGINN] " + phase + " ·")
            end = log.index("[OK] " + phase + " ·")
            self.assertLess(previous, start)
            self.assertLess(start, end)
            previous = end
        self.assertRegex(log, r"\[OK\] DB-TEST · \d+ ms")

    def test_binding_errors_fail_before_database(self):
        for key, value in (
            ("WEB_PORT", CANARY),
            ("WEB_PORT", "65536"),
            ("WEB_BIND_IP", "0.0.0.0"),
            ("WEB_BIND_IP", CANARY),
            ("PDC_CONTAINER_IP", "127.0.0.1"),
            ("PDC_CONTAINER_IP", CANARY),
        ):
            with self.subTest(key=key):
                log = self.run_cli("init-web", fail="NETZ", **{key: value})
                self.assertIn(key, log)
                self.assertFalse(self.db.exists())

    def test_secret_file_and_placeholder(self):
        for kwargs in (
            {"WEB_PASSWORD_FILE": str(self.root / CANARY)},
            {"WEB_PASSWORD_FILE": str(self.root / "invalid")},
        ):
            log = self.run_cli("init-web", fail="ANMELDUNG", **kwargs)
            self.assertIn("WEB_PASSWORD", log)

    def test_broken_settings_do_not_echo_raw_values(self):
        for key, phase in (
            ("SCAN_HOUR", "ZEITPLAN"),
            ("CV_THREADS", "SCAN-MODULE"),
            ("SCAN_DELAY_MS", "KONFIG"),
            ("AUTO_QUARANTINE", "SCHUTZ"),
        ):
            with self.subTest(key=key):
                log = self.run_cli("scanner", fail=phase, **{key: CANARY + "\n[INJECTED]"})
                self.assertIn(key, log)
                self.assertNotIn("[INJECTED]", log)
        self.assertFalse((self.data / "heartbeat-scanner").exists())

    def test_database_newer_than_application(self):
        with contextlib.closing(sqlite3.connect(self.db)) as db:
            db.execute("PRAGMA user_version=999")
        for role in ("init-web", "scanner"):
            log = self.run_cli(role, fail="DB-SCHEMA")
            self.assertNotIn("[BEGINN] DB-TEST", log)

    def test_library_mismatch(self):
        self.run_cli("init-web")
        self.run_cli("scanner", LIBRARY_ID="changed", fail="BIBLIOTHEK")

    def test_log_flushed_before_blocking_schema_lock(self):
        with (self.data / "schema.lock").open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            proc, path = self.child("init-web")
            log = self.wait_log(proc, path, "[BEGINN] DB-SPERRE")
            self.assertNotIn("[OK] DB-SPERRE", log)
            self.assertIsNone(proc.poll())
        self.assertEqual(proc.wait(timeout=40), 0)
        self.assertIn("[OK] DB-SPERRE", path.read_text())

    def test_recovery_pause_heartbeat_and_quiet_healthcheck(self):
        self.run_cli("init")
        with contextlib.closing(sqlite3.connect(self.db)) as db, db:
            C.set_setting(db, "paused", 1)
            db.execute("INSERT INTO jobs(action,target,status) VALUES('scan','exact','running')")
        proc, path = self.child("scanner")
        log = self.wait_log(proc, path, "[PAUSE]")
        self.assertIn("Erneut eingereihte Scans · 1", log)
        self.assertEqual(log.count("[BEREIT]"), 1)
        self.assertLess(log.index("[OK] HEARTBEAT"), log.index("[BEREIT]"))
        self.assertLess(log.index("[BEREIT]"), log.index("[PAUSE]"))
        self.assertNotIn("[AUFTRAG]", log)
        self.assertEqual(self.run_cli("health", "scanner"), "")
        with contextlib.closing(sqlite3.connect(self.db)) as db:
            self.assertEqual(db.execute("SELECT status FROM jobs").fetchall(), [("queued",)])

    def test_heartbeat_failure_has_no_ready_message(self):
        # Broken link to a missing parent directory simulates an inaccessible heartbeat.
        (self.data / "heartbeat-scanner").symlink_to(self.root / CANARY / "missing")
        log = self.run_cli("scanner", fail="HEARTBEAT")
        self.assertIn("errno=", log)

    def test_mount_protection_is_reported(self):
        hosts = {
            "PHOTO_HOST": "/a",
            "DATA_HOST": "/b",
            "QUARANTINE_HOST": "/c",
            "OUTBOX_HOST": "/d",
            "CHECK_MOUNTS": "true",
        }
        with (
            patch.dict(os.environ, {**self.env, **hosts}, clear=True),
            patch.object(C, "PHOTOS", self.photos),
            patch.object(C, "DATA", self.data),
            patch.object(C, "QUARANTINE", self.quarantine),
            patch.object(os, "statvfs", return_value=SimpleNamespace(f_flag=os.ST_RDONLY)),
            contextlib.redirect_stdout(io.StringIO()) as output,
            Startup("web") as boot,
        ):
            C.validate_runtime("init-web", step=boot.step)
        self.assertIn("[OK] MOUNTS", output.getvalue())
        self.assertIn("[OK] FOTOS", output.getvalue())
        self.assertIn("[OK] QUARANTÄNE", output.getvalue())
        self.assertIn("[OK] DATEN", output.getvalue())
        self.assertNotIn(CANARY, output.getvalue())
        self.run_cli("init-web", **hosts, fail="MOUNTS")
        for field, stage in (("PHOTOS", "FOTOS"), ("QUARANTINE", "QUARANTÄNE"), ("DATA", "DATEN")):
            with (
                self.subTest(field=field),
                patch.dict(os.environ, {**self.env, **hosts}, clear=True),
                patch.object(C, "PHOTOS", self.photos),
                patch.object(C, "DATA", self.data),
                patch.object(C, "QUARANTINE", self.quarantine),
                patch.object(C, field, self.root / CANARY),
                patch.object(os, "statvfs", return_value=SimpleNamespace(f_flag=os.ST_RDONLY)),
                contextlib.redirect_stderr(io.StringIO()) as err,
                contextlib.redirect_stdout(io.StringIO()) as out,
                self.assertRaises(SystemExit),
                Startup("web") as boot,
            ):
                C.validate_runtime("init-web", step=boot.step)
            self.assertIn("[FEHLER] " + stage, err.getvalue())
            self.assertNotIn("[OK] " + stage, out.getvalue())
            self.assertNotIn(CANARY, err.getvalue())

    def test_health_ready_only_once_after_success(self):
        with contextlib.redirect_stdout(io.StringIO()):
            from pdc import wsgi
        env = {"REQUEST_METHOD": "GET", "PATH_INFO": "/health"}

        def probe(_):
            status = []
            result = wsgi.application(env, lambda s, h: status.append(s))
            return status, b"".join(result)

        with (
            patch.object(wsgi, "_ready", False),
            patch.object(wsgi, "emit") as logged,
            patch.object(C, "db") as db,
        ):
            db.side_effect = sqlite3.OperationalError(CANARY)
            with self.assertLogs("pdc", level="ERROR") as errors:
                self.assertEqual(probe(0)[0], ["500 Internal Server Error"])
            logged.assert_not_called()
            self.assertNotIn(CANARY, str(errors.output))
            db.side_effect = None
            with ThreadPoolExecutor(max_workers=4) as pool:
                self.assertEqual(list(pool.map(probe, range(16))), [(["200 OK"], b"ok")] * 16)
            logged.assert_called_once()
            self.assertEqual(logged.call_args.args[0:2], ("web", "BEREIT"))
