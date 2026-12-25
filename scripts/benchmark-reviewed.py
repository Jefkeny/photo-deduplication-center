"""Plan synthetic SQLite selections. No photo content is read or written."""

import os
import resource
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from pdc import core as C
from pdc import reviewed as R

with tempfile.TemporaryDirectory() as work:
    root = Path(work)
    C.PHOTOS = root / "photos"
    C.QUARANTINE = root / "quarantine"
    C.DATA = root / "data"
    C.DB = C.DATA / "inventory.sqlite3"
    os.environ.update(
        STAGING_DIRS="Import",
        PROTECTED_DIRS="Protected",
        LIBRARY_ID="simulation",
        SQLITE_TMPDIR=str(root),
    )
    C.init_db()
    with C.db() as c:
        c.execute("INSERT INTO runs(id,mode,status,started) VALUES('test','full','done',0)")
        c.executemany(
            "INSERT INTO files(path,size,mtime,ctime,inode,sha,seen) VALUES(?,4096,1,2,?,?,'test')",
            (
                (f"Import/Ordner-{i // 100:04}/Foto-{i:06}.jpg", i, f"{i:064x}")
                for i in range(100000)
            ),
        )
        c.commit()
        start = time.monotonic()
        folders, n, excluded = R.folders(c)
        assert folders["Import"] == n == 100000 and not excluded
        t1 = time.monotonic()
        plan, _ = R.manifest(c, [])
        t2 = time.monotonic()
        frozen, _ = R.manifest(c, [], freeze=True)
        end = time.monotonic()
        assert plan == frozen and c.execute("SELECT count(*) FROM export_plan").fetchone()[0] == n
        print(f"{n} synthetische Indexeinträge · {len(folders)} Ordner inkl. Import")
        print(
            f"Ordnerliste {t1 - start:.2f} s · Vorschau {t2 - t1:.2f} s · Übergabeplan {end - t2:.2f} s"
        )
        print(
            f"Max. RSS des Testprozesses inkl. Aufbau {resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024:.1f} MiB"
        )
        print("Nur Metadaten unter Linux. Keine NAS-, Dateitransfer- oder Scanmessung.")
