"""Synthetic fixtures only. Run from project root, using PYTHONPATH=. python tests/benchmark.py jpeg 1000."""

import random
import resource
import sys
import tempfile
import time
from pathlib import Path

from PIL import Image, ImageDraw
from support import C, S, setup


def run(n, images):
    rng = random.Random(920)
    with tempfile.TemporaryDirectory() as d:
        setup(Path(d))
        with C.db() as c:
            C.save_policy(c, dict(C.DEFAULT, delay=0))
        for i in range(n):
            folder = C.PHOTOS / "main" / str(i // 500)
            if i % 500 == 0:
                folder.mkdir()
            if images:
                im = Image.new("RGB", (320, 240), rng.randrange(1 << 24))
                draw = ImageDraw.Draw(im)
                for _ in range(32):
                    x, y = rng.randrange(310), rng.randrange(230)
                    draw.ellipse(
                        [x, y, x + rng.randrange(8, 160), y + rng.randrange(8, 130)],
                        fill=rng.randrange(1 << 24),
                    )
                im.save(folder / (str(i) + ".jpg"), quality=85)
            else:
                (folder / (str(i) + ".nef")).write_bytes(i.to_bytes(8, "big") + bytes(120))
        for label in ("initial", "cache"):
            wall, cpu = time.monotonic(), time.process_time()
            state = S.scan()
            duration, work = time.monotonic() - wall, time.process_time() - cpu
            with C.db() as c:
                info = c.execute("SELECT summary FROM runs ORDER BY rowid DESC LIMIT 1").fetchone()[
                    0
                ]
                assert c.execute("PRAGMA quick_check").fetchone()[0] == "ok"
                assert c.execute("SELECT count(*) FROM files WHERE present=1").fetchone()[0] == n
                print(
                    label,
                    state,
                    info,
                    round(duration, 2),
                    "s",
                    round(work, 2),
                    "CPU-s",
                    round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024, 1),
                    "MiB peak",
                    round(C.DB.stat().st_size / 1024**2, 1),
                    "MiB DB",
                    flush=True,
                )


if __name__ == "__main__":
    if (
        len(sys.argv) != 3
        or sys.argv[1] not in ("jpeg", "hash")
        or not 1 <= int(sys.argv[2]) <= 100000
    ):
        raise SystemExit("PYTHONPATH=. python tests/benchmark.py jpeg 1000 | hash 100000")
    run(int(sys.argv[2]), sys.argv[1] == "jpeg")
