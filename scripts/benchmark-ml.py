#!/usr/bin/env python3
"""Real CPU models on 900 generated scenes and 100 exact copies. No user paths."""

import os
import resource
import shutil
import sys
import tempfile
import time
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from pdc import core as C
from pdc import scanner

os.environ.update(
    LIBRARY_ID="bench",
    LIBRARY_MODE="managed",
    WRITE_ENABLED="false",
    AUTO_QUARANTINE="false",
    NOTIFY_ENABLED="false",
    SCAN_DELAY_MS="0",
    SIMILAR_DISTANCE="6",
)


def run():
    t = time.perf_counter()
    if scanner.scan("full") != "done":
        raise RuntimeError("Unvollständiger Lauf")
    elapsed = time.perf_counter() - t
    with C.db() as c:
        summary = c.execute("SELECT summary FROM runs ORDER BY rowid DESC LIMIT 1").fetchone()[0]
        if (
            c.execute(
                "SELECT count(*) FROM files WHERE present=1 AND length(embedding)=2000 AND quality IS NOT NULL"
            ).fetchone()[0]
            != 1000
        ):
            raise ValueError("Merkmale fehlen")
        if (
            c.execute("SELECT count(*) FROM pairs WHERE active=1 AND kind='exact'").fetchone()[0]
            != 100
        ):
            raise ValueError("Paare fehlen")
        if c.execute("PRAGMA quick_check").fetchone()[0] != "ok":
            raise ValueError("DB beschädigt")
    print(
        f"{summary} · {elapsed:.3f} s · peak RSS {resource.getrusage(resource.RUSAGE_SELF).ru_maxrss} KiB",
        flush=True,
    )


with tempfile.TemporaryDirectory() as d:
    C.PHOTOS = Path(d) / "images"
    C.PHOTOS.mkdir()
    C.DATA = Path(d) / "data"
    C.DB = C.DATA / "inventory.sqlite3"
    C.QUARANTINE = Path(d) / "q"
    C.init_db()
    rng = np.random.default_rng(42)
    for i in range(900):
        path = C.PHOTOS / f"{i:05d}.jpg"
        im = Image.fromarray(rng.integers(0, 256, (16, 24, 3), dtype=np.uint8)).resize(
            (288, 192), Image.Resampling.BICUBIC
        )
        draw = ImageDraw.Draw(im)
        for k in range(i % 17):
            x, y = rng.integers(0, 160, 2).tolist()
            draw.ellipse(
                (x, y, x + 20 + k * 3, y + 22 + k),
                outline=tuple(rng.integers(0, 256, 3).tolist()),
                width=3,
            )
        im.save(path, quality=90)
        if i % 9 == 0:
            shutil.copyfile(path, C.PHOTOS / f"copy-{i:05d}.jpg")
    run()
    run()
