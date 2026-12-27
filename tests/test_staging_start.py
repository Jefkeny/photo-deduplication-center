"""Staging regressions. Use no NAS directories or customer credentials."""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from pdc import options as O
from scripts import einrichten as setup
from scripts import staging


def profile():
    return dict(O.defaults(O.HOST), PUID="1001", PGID="100", LIBRARY_ID="simulation",
                PHOTO_DIR="/volume1/test/inbox", STAGING_PHOTO_DIR="/volume1/test/inbox",
                LIBRARY_MODE="staging", WRITE_ENABLED="true",
                STAGING_ACK="ISOLATED_OFFLINE_IMPORT")


class StagingStart(unittest.TestCase):
    def test_validate_profile_before_normalizing(self):
        for bad in (dict(STAGING_ACK=""), dict(COMPOSE_PROFILES="write"),
                    dict(STAGING_PHOTO_DIR="/volume1/test/other")):
            with self.subTest(bad=bad), self.assertRaisesRegex(ValueError, next(iter(bad))):
                setup.split(dict(profile(), **bad), True)
        host, live = setup.split(profile(), True)
        self.assertEqual(live["STAGING_DIRS"], "Import")
        self.assertEqual(live["AUTO_QUARANTINE"], "false")
        self.assertEqual(setup.parse(O.render_env(host)), host)
        host, _ = setup.split(dict(profile(), NOTIFY_ENABLED="true", COMPOSE_PROFILES="notify"), True)
        self.assertEqual(host["COMPOSE_PROFILES"], "notify")

    def test_staging_errors_are_specific_and_redacted(self):
        with tempfile.TemporaryDirectory() as work:
            root = Path(work)
            (root / "options").mkdir(mode=0o700)
            path = root / "options/settings.json"
            path.touch(mode=0o600)
            path.write_text(json.dumps(O.defaults(O.LIVE)))
            env = dict(PATH=os.environ["PATH"], DATA_ROOT=work, PDC_HOME=work,
                       PHOTO_HOST="/volume1/private-canary", STAGING_HOST="/volume1/private-canary",
                       LIBRARY_MODE="staging", LIBRARY_ID="private-canary", WRITE_ENABLED="true")
            for role in ("init-web", "scanner", "writer"):
                for ack, profiles, hints in (
                    ("", "write", ["STAGING_ACK", "COMPOSE_PROFILES"]),
                    ("ISOLATED_OFFLINE_IMPORT", "", ["STAGING_DIRS", "PDC_CONFIG_DIR"]),
                ):
                    with self.subTest(service=role, ack=ack):
                        p = subprocess.run(
                            [sys.executable, "-m", "pdc", role], timeout=15, capture_output=True,
                            text=True, env=dict(env, STAGING_ACK=ack, PDC_PROFILES=profiles),
                        )
                        self.assertEqual(p.returncode, 1)
                        for hint in hints:
                            self.assertIn(hint, p.stderr)
                        self.assertNotIn("private-canary", p.stdout + p.stderr)
                        self.assertFalse((root / "inventory.sqlite3").exists())

    def test_pid_limit_on_supported_unknown_and_unsupported_hosts(self):
        for answer, expected in (("true", "96"), ("", "96"), ("false", "0")):
            host = profile()
            with patch.object(setup.subprocess, "run", return_value=subprocess.CompletedProcess(
                [], 0, stdout=answer
            )):
                setup.adjust_pid_limit(host)
            self.assertEqual(host["PDC_PIDS_LIMIT"], expected)
            self.assertIn("PDC_PIDS_LIMIT='" + expected + "'", O.render_env(host))

    def test_preview_requires_confirmation_for_real_start(self):
        with tempfile.TemporaryDirectory() as work:
            source = Path(work).resolve() / "preset"
            values = dict(profile(), STAGING_ACK="", PDC_NETWORK="pdc-staging")
            source.write_text("".join(f"{k}={v}\n" for k, v in values.items()))
            original = source.read_bytes()
            h, live = staging.settings(source, True)
            self.assertEqual(h["STAGING_ACK"], staging.ACK)
            self.assertEqual(live["AUTO_QUARANTINE"], "false")
            with self.assertRaisesRegex(ValueError, "STAGING_ACK"):
                staging.settings(source, False)
            self.assertEqual(original, source.read_bytes())

    def test_setup_preserves_files_and_rejects_reuse(self):
        with tempfile.TemporaryDirectory() as work:
            root = Path(work).resolve()
            photo = root / "inbox"
            photo.mkdir()
            existing = photo / "existing.jpg"
            existing.write_bytes(b"synthetic")
            h = dict(profile(), PHOTO_DIR=str(photo), PUID=str(os.getuid()), PGID=str(os.getgid()))
            h.update({k: str(root / "state" / k) for k in staging.STATE})
            staging.check(h, True)
            self.assertFalse((root / "state").exists())
            staging.prepare(h)
            self.assertEqual(existing.read_bytes(), b"synthetic")
            self.assertTrue((photo / "Import").is_dir())
            marker = photo / "pdc-isolated-import"
            self.assertEqual(marker.read_text().strip(), h["LIBRARY_ID"])
            with self.assertRaisesRegex(ValueError, "Importmarker"):
                staging.check(dict(h, LIBRARY_ID="different"), True)
            (Path(h["DATA_DIR"]) / "state").write_text("existing")
            with self.assertRaisesRegex(ValueError, "belegter"):
                staging.check(h, True)
            staging.check(h, False)

    def test_import_may_not_be_a_link(self):
        with tempfile.TemporaryDirectory() as work:
            root = Path(work).resolve()
            (root / "inbox").mkdir()
            (root / "inbox/Import").symlink_to(root)
            h = dict(profile(), PHOTO_DIR=str(root / "inbox"))
            h.update({k: str(root / k) for k in staging.STATE})
            with self.assertRaisesRegex(ValueError, "Import"):
                staging.check(h, True)
