"""Incremental scanner, bounded candidate batches and persistent visual cursor."""

import collections
import logging
import os
import sqlite3
import time
import uuid
from datetime import datetime
from pathlib import Path

from . import core as C
from . import quality as Q
from . import visual
from .startup import emit

LOG = logging.getLogger("pdc.scan")


def walk(errors):
    def err(e):
        errors.append("Ordner nicht lesbar")
        LOG.warning("Ordner nicht lesbar (%s)", type(e).__name__)

    for root, dirs, files in os.walk(C.PHOTOS, followlinks=False, onerror=err):
        dirs[:] = sorted(
            d
            for d in dirs
            if not d.startswith(".")
            and d.lower() not in C.SKIP
            and not (Path(root) / d).is_symlink()
        )
        for name in sorted(files):
            p = Path(root) / name
            if (
                name.startswith(".")
                or p.suffix.lower() not in C.IMAGE_EXT | C.RAW_EXT
                or p.is_symlink()
            ):
                continue
            yield p, p.relative_to(C.PHOTOS).as_posix()


def upsert(c, rel, sig, sha, values, version, error, run, color=None, embedding=None):
    c.execute(
        """INSERT INTO files(path,size,mtime,ctime,inode,sha,phash,width,height,sharp,quality,exif,analysis,error,seen,present,color,embedding,retry_at)
      VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,1,?,?,?) ON CONFLICT(path) DO UPDATE SET
      size=excluded.size,mtime=excluded.mtime,ctime=excluded.ctime,inode=excluded.inode,sha=excluded.sha,
      phash=excluded.phash,width=excluded.width,height=excluded.height,sharp=excluded.sharp,quality=excluded.quality,
      exif=excluded.exif,analysis=excluded.analysis,error=excluded.error,seen=excluded.seen,present=1,
      color=excluded.color,embedding=excluded.embedding,retry_at=excluded.retry_at""",
        (
            rel,
            *sig,
            sha,
            *values,
            version,
            error,
            run,
            color,
            embedding,
            C.now() + C.integer("RETRY_HOURS", 24, 1, 168) * 3600 if error else 0,
        ),
    )
    visual.changed(c, rel)
    c.execute("DELETE FROM bands WHERE path=?", (rel,))
    c.executemany(
        "INSERT INTO bands VALUES (?,?,?)", ((rel, k, v) for k, v in Q.bands(values[0], embedding))
    )


def add_pair(c, kind, a, b, d=None, color=None, ml=None):
    pid = C.pair_id(kind, a, b)
    c.execute(
        """INSERT INTO pairs(id,kind,a,b,sha_a,sha_b,distance,created,color_distance,ml_similarity) VALUES (?,?,?,?,?,?,?,?,?,?)
      ON CONFLICT(id) DO UPDATE SET active=1,distance=excluded.distance,color_distance=excluded.color_distance,ml_similarity=excluded.ml_similarity""",
        (pid, kind, a["path"], b["path"], a["sha"], b["sha"], d, C.now(), color, ml),
    )
    return pid


def exact_pairs(c, allow_auto):
    policy = repr([C.prefixes(k) for k in ("PREFERRED_DIRS", "PROTECTED_DIRS", "AUTO_DIRS")])
    if (
        not (allow_auto and C.flag("AUTO_QUARANTINE") and C.staging_enabled())
        and C.setting(c, "exact_dirty") == "0"
        and C.setting(c, "exact_policy") == policy
    ):
        return c.execute("SELECT count(*) FROM pairs WHERE kind='exact' AND active=1").fetchone()[
            0
        ], 0
    c.execute("UPDATE pairs SET active=0 WHERE kind='exact' AND active=1")
    C.set_setting(c, "exact_policy", policy)
    C.set_setting(c, "exact_dirty", 0)
    c.execute("DELETE FROM groups WHERE kind='exact'")
    rows = c.execute(
        "SELECT f.path,f.sha,f.size,f.error FROM files f JOIN (SELECT sha FROM files WHERE present=1 GROUP BY sha HAVING count(*)>1) d ON f.sha=d.sha WHERE f.present=1 ORDER BY f.sha,f.path"
    )
    import itertools

    total = queued = 0
    sidecars = {}
    limit = C.integer("AUTO_MAX_PER_SCAN", 100, 0, 10000)
    for sha, members in itertools.groupby(rows, key=lambda r: r["sha"]):
        members = sorted(members, key=C.priority)
        keep = members[0]
        c.executemany(
            "INSERT INTO groups VALUES (?,?,?)", (("exact", sha, r["path"]) for r in members)
        )
        for drop in members[1:]:
            pid = add_pair(c, "exact", keep, drop)
            total += 1
            if (
                allow_auto
                and queued < limit
                and drop["size"]
                and not drop["error"]
                and not keep["error"]
                and C.auto_allowed(drop["path"], keep["path"])
            ):
                if C.retained(c, drop["path"], sha):
                    continue
                if (
                    c.execute("SELECT decision FROM pairs WHERE id=?", (pid,)).fetchone()[0]
                    != "open"
                ):
                    continue
                if c.execute(
                    "SELECT 1 FROM moves WHERE original=? AND sha=? AND status IN ('restored','quarantined','copied_only','attention')",
                    (drop["path"], sha),
                ).fetchone():
                    continue
                try:
                    blocked = False
                    for entry in (drop, keep):
                        path = C.safe_path(C.PHOTOS, entry["path"])
                        if path.parent not in sidecars:
                            sidecars[path.parent] = C.sidecar_index(path.parent)
                        if C.sidecar(path, sidecars[path.parent]):
                            blocked = True
                            break
                    if blocked:
                        continue
                except (OSError, ValueError):
                    continue
                queued += C.enqueue(c, "move", pid, "b", True)
    return total, queued


def visual_groups(c):
    # Connected components are review clusters, not equivalence classes.
    parent = {}

    def root(x):
        parent.setdefault(x, x)
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for a, b in c.execute(
        "SELECT p.a,p.b FROM pairs p JOIN files a ON a.path=p.a AND a.sha=p.sha_a AND a.present=1 JOIN files b ON b.path=p.b AND b.sha=p.sha_b AND b.present=1 WHERE p.active=1 AND p.kind='similar' AND p.decision='open'"
    ):
        x, y = root(a), root(b)
        if x != y:
            parent[max(x, y)] = min(x, y)
    c.execute("DELETE FROM groups WHERE kind='similar'")
    c.executemany("INSERT INTO groups VALUES (?,?,?)", (("similar", root(x), x) for x in parent))

    C.set_setting(c, "groups_dirty", 0)


def visual_pairs(c, continuous=False, run=None):
    return visual.match(c, add_pair, visual_groups, continuous, run)


def invalidate_visual(c):
    visual.invalidate(c)


def process_file(c, p, rel, run, mode, scorer, counts):
    with C.open_photo(C.PHOTOS, rel) as f:
        sig = C.signature(os.fstat(f.fileno()))
        old = c.execute(
            "SELECT size,mtime,ctime,inode,sha,analysis,error,retry_at,present FROM files WHERE path=?",
            (rel,),
        ).fetchone()
        unchanged = old is not None and C.row_sig(old) == sig
        need = (
            mode == "full"
            and p.suffix.lower() in C.IMAGE_EXT
            and (
                not unchanged
                or old["analysis"] != Q.VERSION
                or (old["error"] and old["retry_at"] <= C.now())
            )
        )
        if unchanged and not need:
            if not old["present"]:
                visual.changed(c, rel)
                c.execute("UPDATE files SET present=1,seen=? WHERE path=?", (run, rel))
                c.commit()
            counts["cache"] += 1
            if old["error"]:
                counts["decode_errors"] += 1
            return False
        sha = old["sha"] if unchanged else C.digest_stream(f)[0]
        values = (None,) * 6
        version = error = color = embedding = None
        if need:
            common = c.execute(
                """SELECT phash,width,height,sharp,quality,exif,color,embedding FROM files
              WHERE present=1 AND sha=? AND analysis=? AND error IS NULL AND phash IS NOT NULL AND color IS NOT NULL LIMIT 1""",
                (sha, Q.VERSION),
            ).fetchone()
            version = Q.VERSION
            if common:
                values = tuple(common[:6])
                color, embedding = common[6:]
                counts["reused"] += 1
            else:
                try:
                    values, color, embedding = Q.features(f, scorer)
                    counts["analysed"] += 1
                except (MemoryError, Q.ModelError):
                    raise
                except Q.DECODE_ERRORS as e:
                    error = type(e).__name__ + ": Analyse nicht möglich"
                    counts["decode_errors"] += 1
        if C.signature(os.fstat(f.fileno())) != sig:
            raise ValueError("Datei geändert")
        with C.open_photo(C.PHOTOS, rel) as check:
            if C.signature(os.fstat(check.fileno())) != sig:
                raise ValueError("Datei ersetzt")
        upsert(c, rel, sig, sha, values, version, error, run, color, embedding)
        c.commit()
        return True


def record_paths(c, batch):
    if batch:
        c.executemany("INSERT OR IGNORE INTO observed(path) VALUES(?)", batch)
        c.commit()
        batch.clear()


def scan(mode, scorer_factory=Q.model):
    if mode not in ("exact", "full"):
        raise ValueError("Scanmodus")
    if not C.PHOTOS.is_dir():
        raise ValueError("Fotoordner fehlt")
    run = uuid.uuid4().hex
    errors = []
    counts = collections.Counter()
    scorer = None
    with C.operation_lock():
        C.vault.refresh()
        Q.cv2.setNumThreads(C.integer("CV_THREADS", 1, 1, 4))
        delay = C.integer("SCAN_DELAY_MS", 0, 0, 1000) / 1000
        start = C.now()
        with C.db() as c:
            C.bind_library(c)
            c.execute(
                "UPDATE runs SET status='interrupted',finished=? WHERE status='running'", (start,)
            )
            c.execute(
                "UPDATE jobs SET status='cancelled',finished=?,message='Neuer Scan. Erneut prüfen.' WHERE action IN ('move','restore','export') AND status='queued'",
                (start,),
            )
            c.execute(
                "INSERT INTO runs(id,mode,started,status) VALUES (?,?,?,?)",
                (run, mode, start, "running"),
            )
        try:
            LOG.info(
                "SCAN · Verarbeitungssperre erhalten. %s gestartet.",
                "Vollscan" if mode == "full" else "Scan auf exakte Duplikate",
            )
            if mode == "full":
                LOG.info("MODELLE · Initialisiere BRISQUE und MobileNetV2 für den Vollscan.")
                try:
                    scorer = scorer_factory()
                except Exception as exc:
                    LOG.error(
                        "MODELLE · Initialisierung fehlgeschlagen (%s). Modelldateien im Image prüfen.",
                        type(exc).__name__,
                    )
                    raise
                if scorer is not None:
                    LOG.info("MODELLE · Bildanalyse geladen.")
            with C.db() as c:
                c.execute("CREATE TEMP TABLE observed(path TEXT PRIMARY KEY) WITHOUT ROWID")
                batch = []
                last = time.monotonic()
                for p, rel in walk(errors):
                    if counts["seen"] % 100 == 0 or time.monotonic() - last > 3:
                        C.heartbeat("scanner")
                        if C.setting(c, "paused") == "1":
                            c.execute(
                                "UPDATE runs SET status='paused',finished=?,summary=? WHERE id=?",
                                (C.now(), f"{counts['seen']} Dateien · Cache gespeichert", run),
                            )
                            return "paused"
                        if time.monotonic() - last > 3:
                            c.execute(
                                "UPDATE runs SET summary=? WHERE id=?",
                                (f"{counts['seen']} geprüft · {counts['cache']} Cache", run),
                            )
                            c.commit()
                            last = time.monotonic()
                    counts["seen"] += 1
                    try:
                        rel.encode("utf-8")
                        expensive = process_file(c, p, rel, run, mode, scorer, counts)
                        batch.append((rel,))
                        if len(batch) >= 512:
                            record_paths(c, batch)
                        if expensive and delay:
                            time.sleep(delay)
                    except (OSError, ValueError) as e:
                        errors.append(type(e).__name__)
                        if not isinstance(e, UnicodeError):
                            visual.changed(c, rel)
                            c.execute("UPDATE files SET present=0,seen=? WHERE path=?", (run, rel))
                            c.commit()
                record_paths(c, batch)
                if not counts["seen"]:
                    emptied = (
                        C.staging_enabled()
                        and not c.execute("SELECT 1 FROM files WHERE present=1 LIMIT 1").fetchone()
                        and c.execute(
                            "SELECT 1 FROM transfers WHERE state='done' LIMIT 1"
                        ).fetchone()
                        and not c.execute(
                            "SELECT 1 FROM transfers WHERE state IN ('attention','moving') LIMIT 1"
                        ).fetchone()
                    )
                    if not emptied:
                        errors.append("Leerer Mount")
                if not errors:
                    missing = c.execute(
                        "SELECT path FROM files WHERE present=1 AND path NOT IN (SELECT path FROM observed)"
                    ).fetchall()
                    for (path,) in missing:
                        visual.changed(c, path)
                        c.execute("UPDATE files SET present=0,seen=? WHERE path=?", (run, path))
                exact, queued = exact_pairs(c, not errors)
                c.commit()
                summary = f"{counts['seen']} Dateien · {counts['cache']} Cache · {counts['analysed']} analysiert · {exact} exakte Paare · {queued} Auto-Aufträge"
                pending = False
                if mode == "full" and not errors:
                    similar, checked, pending = visual_pairs(c, True, run)
                    if C.setting(c, "visual_retry") == "1":
                        errors.append("Datei im Vergleich verändert")
                    summary += f" · {similar} neue visuelle Paare · {checked} Vergleiche · Fortsetzung nötig: {pending}"
                summary += f" · {len(errors)} Lesefehler · {counts['decode_errors']} Analysefehler"
                status = (
                    "warning"
                    if errors
                    else "paused"
                    if C.setting(c, "paused") == "1"
                    else "partial"
                    if pending
                    else "done"
                )
                c.execute(
                    "UPDATE runs SET finished=?,status=?,summary=? WHERE id=?",
                    (C.now(), status, summary, run),
                )
                C.event(c, "Scan: " + summary)
                LOG.info("%s · %d identische Analysen wiederverwendet", summary, counts["reused"])
                if mode == "full" and status == "done":
                    C.maintenance(c)
                return status
        except BaseException as e:
            with C.db() as c:
                c.execute(
                    "UPDATE runs SET status='failed',finished=?,summary=? WHERE id=?",
                    (C.now(), type(e).__name__, run),
                )
                C.event(c, "Scan fehlgeschlagen (lokales Log)")
            raise


def prepare(step):
    C.init_db(step=step)
    step(
        "ZEITPLAN",
        "Stunde und Wochentag des Scans prüfen",
        "SCAN_HOUR und FULL_SCAN_WEEKDAY prüfen.",
    )
    hour = C.integer("SCAN_HOUR", 2, 0, 23)
    weekday = C.integer("FULL_SCAN_WEEKDAY", 6, 0, 6)
    step(
        "AUFTRÄGE",
        "Unterbrochene Scanaufträge erneut einreihen",
        "Datenbankzugriff und aktive Scanner-Instanzen prüfen.",
    )
    with C.db() as c:
        recovered = c.execute(
            "UPDATE jobs SET status='queued',message='Nach Neustart erneut gestartet' WHERE action='scan' AND status='running'"
        ).rowcount
    step(
        "HEARTBEAT",
        "Erstes Lebenszeichen im Datenverzeichnis schreiben",
        "Schreibrechte und freien Speicher in DATA_DIR prüfen.",
    )
    C.heartbeat("scanner")
    return hour, weekday, recovered


def loop(hour, weekday):
    previous_state = None
    while True:
        C.vault.refresh()
        if C.vault.active():
            hour = C.integer("SCAN_HOUR", 2, 0, 23)
            weekday = C.integer("FULL_SCAN_WEEKDAY", 6, 0, 6)
        job = None
        try:
            C.publish_events()
        except (OSError, sqlite3.Error, ValueError) as e:
            LOG.warning("Outbox nicht verfügbar (%s)", type(e).__name__)
        with C.db() as c:
            c.execute("BEGIN IMMEDIATE")
            n = datetime.now()
            day = n.date().isoformat()
            paused = C.setting(c, "paused") == "1"
            c.execute(
                "UPDATE jobs SET status='cancelled',finished=?,message='Freigabe abgelaufen' WHERE action='export' AND status='queued' AND created<?",
                (C.now(), C.now() - C.integer("JOB_TTL_HOURS", 24, 1, 168) * 3600),
            )
            exporting = c.execute(
                "SELECT 1 FROM jobs WHERE action='export' AND status IN ('queued','running') LIMIT 1"
            ).fetchone()
            if (
                not paused
                and not exporting
                and n.hour >= hour
                and C.setting(c, "last_scheduled_day") != day
            ):
                mode = (
                    "full"
                    if n.weekday() == weekday or C.setting(c, "visual_complete") != "1"
                    else "exact"
                )
                if not c.execute(
                    "SELECT 1 FROM jobs WHERE action='scan' AND status='queued'"
                ).fetchone():
                    C.enqueue(c, "scan", mode)
                C.set_setting(c, "last_scheduled_day", day)
            if not paused and not exporting:
                job = c.execute(
                    "SELECT * FROM jobs WHERE action='scan' AND status='queued' ORDER BY id LIMIT 1"
                ).fetchone()
                if job:
                    c.execute("UPDATE jobs SET status='running' WHERE id=?", (job["id"],))
        if job:
            previous_state = None
            emit("scanner", "AUFTRAG", "Scanauftrag übernommen. Warte auf die Verarbeitungssperre.")
            try:
                result = scan(job["target"])
                status = "queued" if result == "paused" else "done"
                msg = result
            except Exception as e:  # noqa: BLE001 - record failure at worker boundary and keep scheduling
                LOG.error("Scan fehlgeschlagen (%s)", type(e).__name__)
                status = "failed"
                msg = type(e).__name__
            with C.db() as c:
                c.execute(
                    "UPDATE jobs SET status=?,message=?,finished=? WHERE id=?",
                    (status, msg, C.now(), job["id"]),
                )
        else:
            if previous_state != paused:
                emit(
                    "scanner",
                    "PAUSE" if paused else "WARTEN",
                    "Scanbetrieb pausiert."
                    if paused
                    else "Kein Auftrag fällig. Warte auf Zeitplan oder manuellen Scan.",
                )
                previous_state = paused
            time.sleep(10)
        C.heartbeat("scanner")
