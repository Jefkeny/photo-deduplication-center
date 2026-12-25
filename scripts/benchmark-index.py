#!/usr/bin/env python3
"""Synthetic SQLite/index benchmark; no real images, no ML inference, no NAS claim."""

import argparse
import random
import resource
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from pdc import core as C
from pdc import quality as Q
from pdc import scanner

p = argparse.ArgumentParser()
p.add_argument("n", type=int, nargs="?", default=1000)
p.add_argument("--continuous", action="store_true")
args = p.parse_args()
if not 1 <= args.n <= 500000:
    raise SystemExit("1–500000")
with tempfile.TemporaryDirectory() as d:
    C.DATA = Path(d) / "data"
    C.DATA.mkdir()
    C.DB = C.DATA / "inventory.sqlite3"
    C.PHOTOS = Path(d) / "photos"
    C.PHOTOS.mkdir()
    C.QUARANTINE = Path(d) / "quarantine"
    C.init_db()
    r = random.Random(42)
    t = time.perf_counter()
    with C.db() as c:
        for i in range(args.n):
            h = f"{r.getrandbits(64):016x}"
            color = bytes(r.randrange(256) for _ in range(192))
            scanner.upsert(
                c,
                f"test/{i:08d}.jpg",
                (1, i, i, i),
                f"{i:064x}",
                (h, 100, 100, 1.0, 1.0, 0),
                Q.VERSION,
                None,
                "synthetic",
                color,
                None,
            )
    indexing = time.perf_counter() - t
    t = time.perf_counter()
    pairs = checks = passes = 0
    while True:
        with C.db() as c:
            a, b, pending = scanner.visual_pairs(c, continuous=args.continuous)
        pairs += a
        checks += b
        passes += 1
        if not pending:
            break
    print(
        f"N={args.n} index_s={indexing:.3f} compare_s={time.perf_counter() - t:.3f} comparisons={checks} pairs={pairs} passes={passes} peak_RSS_KiB={resource.getrusage(resource.RUSAGE_SELF).ru_maxrss} db_bytes={C.DB.stat().st_size}"
    )
