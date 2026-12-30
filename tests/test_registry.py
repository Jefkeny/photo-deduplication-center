"""The NAS only pulls a published image. No build context or model download is needed."""

import io
import subprocess
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from support import H

RELEASE = "ghcr.io/jefkeny/photo-deduplication-center:2.0.0-rc.4"
TEMPLATE = """PUID=1026
PGID=100
WEB_BIND_IP=127.0.0.1
WEB_PORT=8096
MAIN=/tmp/fixtures
"""


class Registry(unittest.TestCase):
    def test_exact_image_and_no_source_tree(self):
        for tag in ("", "PDC_IMAGE=" + H.LEGACY_IMAGE, "PDC_IMAGE=" + RELEASE):
            cfg = H.parse(TEMPLATE + tag)
            compose = H.compose(cfg).decode()
            self.assertEqual(H.IMAGE, RELEASE)
            self.assertIn("image: " + RELEASE, compose)
            self.assertIn("pull_policy: missing", compose)
            self.assertNotIn("build:", compose)
            self.assertNotIn("pdc-local", compose)
            self.assertNotIn("PDC_IMAGE", H.encode(cfg).decode())
        with self.assertRaises(ValueError):
            H.parse(TEMPLATE + "PDC_IMAGE=example.invalid/incompatible:latest")

    def test_pull_not_build(self):
        with patch.object(H, "docker") as command, redirect_stdout(io.StringIO()):
            H.pull_image()
            command.assert_called_once_with("pull", RELEASE)

    def test_failed_pull_leaves_project_untouched(self):
        cfg = H.parse(TEMPLATE)
        with (
            patch.object(H, "LAYOUT", Path("/does-not-exist/pdc-test/layout.json")),
            patch.object(H, "ROOT", Path("/does-not-exist/pdc-test")),
            patch.object(H, "validated", return_value={}),
            patch.object(H, "port_check"),
            patch.object(H, "private_dirs") as folders,
            patch.object(H, "put") as writes,
            patch.object(
                H, "docker", side_effect=subprocess.CalledProcessError(1, "docker")
            ) as command,
            redirect_stdout(io.StringIO()),
            self.assertRaisesRegex(ValueError, "GHCR-Download"),
        ):
            H.install(cfg)
        command.assert_called_once_with("pull", RELEASE)
        folders.assert_not_called()
        writes.assert_not_called()

    def test_only_exact_previous_template_is_allowed(self):
        cfg = {
            "roots": {"main": {"path": "/tmp/fixtures"}, "s1": {"path": "/tmp/secondary"}},
            "pid_limit": "0",
            "delivery": {"path": "/tmp/fixtures/reviewed"},
            "quarantine": {"path": "/tmp/quarantine"},
            "startup": {"PDC_IMAGE": H.LEGACY_IMAGE},
        }
        new = H.compose_from_layout(cfg)
        old = new.replace(
            ("  image: " + RELEASE + "\n  pull_policy: missing").encode(),
            b'  image: "${PDC_IMAGE:?PDC_IMAGE fehlt}"',
        )
        self.assertNotEqual(old, new)
        self.assertTrue(H.verified_compose(cfg, old))
        self.assertTrue(H.verified_compose(cfg, new))
        self.assertFalse(H.verified_compose(cfg, old + b"\nextra: unreviewed\n"))
        cfg["startup"]["PDC_IMAGE"] = RELEASE
        self.assertFalse(H.verified_compose(cfg, old))
        for tag in (H.PREVIOUS, H.RC2, H.EARLIER):
            cfg["startup"]["PDC_IMAGE"] = tag
            previous = new.replace(RELEASE.encode(), tag.encode())
            self.assertTrue(H.verified_compose(cfg, previous))
            self.assertFalse(H.verified_compose(cfg, previous + b"\nextra: unreviewed\n"))
