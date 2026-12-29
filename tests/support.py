"""Private temporary fixtures only. No path, token or photo from the host is used."""

import contextlib
import io
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from PIL import Image, ImageDraw

from pdc import core as C
from pdc import plans as P
from pdc import scanner as S
from pdc import vault as V
from pdc import writer as W
from scripts import host as H

__all__ = ["C", "Fixture", "H", "P", "S", "V", "W", "picture", "setup"]


def picture(n=1, fmt="JPEG"):
    im = Image.new("RGB", (300, 210), ("#ce8e60" if n % 2 else "#003c5f"))
    draw = ImageDraw.Draw(im)
    for i in range(25):
        draw.ellipse(
            (i * 8, n * i % 140, 40 + i * 8, 50 + n * i % 140), fill=(i * 8, 100, n * 10 % 255)
        )
    b = io.BytesIO()
    im.save(b, format=fmt)
    return b.getvalue()


def setup(base):
    root = base / "project"
    root.mkdir()
    H.ROOT = root
    H.ENV = root / ".env"
    H.PROJECT = root / "docker-compose.yaml"
    H.LAYOUT = root / "config/layout.json"
    H.REQUEST = root / "config/switch/request.json"
    C.PHOTOS = base / "libraries"
    C.QUARANTINE = base / "quarantine"
    C.TARGET = C.PHOTOS / "main" / "reviewed"
    C.LAYOUT = H.LAYOUT
    C.OUTBOX = root / "outbox"
    C.DATA = root / "data"
    C.DB = C.DATA / "pdc2.sqlite3"
    os.environ.update(
        PDC_HOME=str(root / "config"), PDC_KEY_ROOT=str(root / "keys"), MAIN_RO="true"
    )
    for f in (C.TARGET, C.PHOTOS / "s1", C.PHOTOS / "s2", C.QUARANTINE):
        f.mkdir(parents=True)
    env = {
        "MAIN": str(C.PHOTOS / "main"),
        "SECONDARY_1": str(C.PHOTOS / "s1"),
        "SECONDARY_2": str(C.PHOTOS / "s2"),
        "TARGET": str(C.TARGET),
        "QUARANTINE": str(C.QUARANTINE),
        "PUID": str(os.getuid()),
        "PGID": str(os.getgid()),
        "WEB_BIND_IP": "127.0.0.1",
        "WEB_PORT": "8096",
        "SCAN_RAM": "4g",
    }
    log = io.StringIO()
    with contextlib.redirect_stdout(log):
        H.install(env, offline=True)
    os.environ["EPOCH"] = env["EPOCH"]
    C.init_db()
    with C.db() as c:
        C.set_setting(c, "epoch", env["EPOCH"])
    return log.getvalue().splitlines()[0].split()[-1]


class Fixture(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.stack = contextlib.ExitStack()
        self.addCleanup(self.stack.close)
        self.stack.enter_context(patch.dict(os.environ, {}))
        for module, fields in [
            (C, "PHOTOS QUARANTINE TARGET LAYOUT OUTBOX DATA DB"),
            (H, "ROOT ENV PROJECT LAYOUT REQUEST"),
        ]:
            for key in fields.split():
                self.stack.enter_context(patch.object(module, key, getattr(module, key)))
        self.code = setup(Path(self.temp.name))
        self.img = picture()
        self.main = C.PHOTOS / "main"
        self.s = C.PHOTOS / "s1"
        self.options(age=0, secondary=["s1", "s2"], delay=0)

    def options(self, **kw):
        with C.db() as c:
            p = dict(C.policy(c), **kw)
            C.save_policy(c, p)

    def duo(self):
        (self.s / "new.jpg").write_bytes(self.img)
        (self.main / "a.jpg").write_bytes(self.img)

    def scan(self):
        self.assertEqual(S.scan(), "done")

    def pending(self):
        with C.db() as c:
            return c.execute("SELECT count(*) FROM tasks WHERE status='queued'").fetchone()[0]
