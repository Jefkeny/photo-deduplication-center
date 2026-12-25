#!/usr/bin/env python3
"""Illustrative positive and negative controls for the real model pipeline."""

import os
import random
import shutil
import sys
import tempfile
from pathlib import Path

from PIL import Image, ImageDraw, ImageEnhance

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from pdc import core as C
from pdc import scanner


def scene(seed):
    rng = random.Random(seed)
    im = Image.new("RGB", (960, 640), "#c3dcee")
    d = ImageDraw.Draw(im)
    d.rectangle((0, 416, 959, 639), fill="#6f923c")
    d.ellipse((715, 33, 835, 153), fill="#ffe575")
    for _ in range(90):
        x, y = rng.randrange(900), rng.randrange(550)
        w, h = rng.randrange(8, 160), rng.randrange(8, 120)
        fill = tuple(rng.randrange(30, 240) for _ in range(3))
        d.rectangle((x, y, x + w, y + h), outline="#233344", fill=fill, width=3)
    return im


with tempfile.TemporaryDirectory() as folder:
    os.environ.update(
        LIBRARY_ID="variants",
        LIBRARY_MODE="managed",
        WRITE_ENABLED="false",
        AUTO_QUARANTINE="false",
        NOTIFY_ENABLED="false",
        SCAN_DELAY_MS="0",
        SIMILAR_DISTANCE="6",
    )
    C.DATA = Path(folder) / "data"
    C.DB = C.DATA / "inventory.sqlite3"
    C.PHOTOS = Path(folder) / "photos"
    C.PHOTOS.mkdir()
    C.QUARANTINE = Path(folder) / "q"
    base = C.PHOTOS / "0.jpg"
    scene(42).save(base, quality=96)
    shutil.copyfile(base, C.PHOTOS / "A.jpg")
    with Image.open(base) as orig:
        orig.save(C.PHOTOS / "B.jpg", quality=48)
        orig.resize((480, 320), Image.Resampling.LANCZOS).save(C.PHOTOS / "C.jpg", quality=92)
        orig.resize((360, 240), Image.Resampling.LANCZOS).save(C.PHOTOS / "D.jpg", quality=55)
        orig.save(C.PHOTOS / "E.png")
        ImageEnhance.Brightness(orig).enhance(1.08).save(C.PHOTOS / "F.jpg", quality=90)
        orig.crop((85, 60, 875, 580)).save(C.PHOTOS / "G.png")
    scene(84).save(C.PHOTOS / "H.jpg", quality=96)
    raw = base.read_bytes()
    (C.PHOTOS / "I.jpg").write_bytes(raw[:2] + b"\xff\xfe\x00\x06demo" + raw[2:])
    C.init_db()
    if scanner.scan("full") != "done":
        raise RuntimeError("Scan fehlgeschlagen")
    with C.db() as c:
        for (name,) in c.execute("SELECT path FROM files WHERE path<>'0.jpg' ORDER BY path"):
            result = c.execute(
                "SELECT kind,distance,round(ml_similarity,3) FROM pairs WHERE a='0.jpg' AND b=? AND active=1",
                (name,),
            ).fetchone()
            print(name, tuple(result) if result else "kein direkter Treffer")
        print(c.execute("SELECT summary FROM runs").fetchone()[0])
