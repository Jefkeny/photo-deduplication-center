"""Separate local role processes against a temporary synthetic library. No Docker required."""

import contextlib
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from support import C, picture, setup

from pdc import settings


def process_test():
    with tempfile.TemporaryDirectory() as d, contextlib.ExitStack() as cleanup:
        code = setup(Path(d))
        original = C.PHOTOS / "main/only.jpg"
        source = C.PHOTOS / "s1/duplicate.jpg"
        original.write_bytes(picture(8))
        source.write_bytes(original.read_bytes())
        with C.db() as c:
            settings.initial(
                c,
                {
                    "user": "test",
                    "new": code,
                    "again": code,
                    "csrf": "form",
                    "ticket": settings.reserve(c, "form", code),
                    "confirm": "1",
                    "auto_s1": True,
                },
            )
            C.save_policy(c, dict(C.policy(c), age=0, delay=0))
        env = dict(
            os.environ,
            PHOTO_ROOT=str(C.PHOTOS),
            PDC_LAYOUT=str(C.LAYOUT),
            DATA_ROOT=str(C.DATA),
            PDC_TARGET=str(C.TARGET),
            OUTBOX_ROOT=str(C.OUTBOX),
            QUARANTINE_ROOT=str(C.QUARANTINE),
        )

        def terminate(p):
            if p.poll() is None:
                p.terminate()
            p.wait(timeout=10)

        def launch(r):
            p = subprocess.Popen(
                [
                    sys.executable,
                    "-B",
                    "-c",
                    "from pdc import core as C; from pdc.__main__ import loop; C.init_db(); loop('"
                    + r
                    + "')",
                ],
                env=env,
            )
            cleanup.callback(terminate, p)
            return p

        writer = launch("writer")
        scanner = launch("scanner")
        deadline = time.monotonic() + 50
        while time.monotonic() < deadline:
            assert scanner.poll() is None and writer.poll() is None
            with C.db() as c:
                count = c.execute(
                    "SELECT COUNT(*) FROM journal WHERE status='quarantined'"
                ).fetchone()[0]
                if count == 1 and C.setting(c, "verified") and not C.setting(c, "attention"):
                    break
            time.sleep(0.25)
        else:
            with C.db() as c:
                raise RuntimeError(list(map(tuple, c.execute("SELECT * FROM events"))))
        assert not source.exists()
        assert (C.QUARANTINE / "s1/duplicate.jpg").read_bytes() == original.read_bytes()
        terminate(writer)
        w = launch("writer")
        time.sleep(1)
        assert w.poll() is None
        with C.db() as c:
            assert not C.setting(c, "attention")
            assert c.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        print("PASS scanner + writer processes, rescan, restart, SQLite integrity")


if __name__ == "__main__":
    process_test()
