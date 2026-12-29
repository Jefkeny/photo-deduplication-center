"""A common incremental index. Names are relative to one stable source ID."""

import collections
import itertools
import json
import os
import secrets
import time
from pathlib import Path

from . import core as C
from . import groups, visual
from . import indexing as I
from . import quality as Q


def exclude(c, lib, path, reason, run):
    c.execute("INSERT OR REPLACE INTO exclusions VALUES(?,?,?,?)", (path, reason, lib, run))


def collect_one(c, lib, folder, names, reason, run, model, counts, refresh):
    rel = (folder / names[0]).relative_to(C.PHOTOS).as_posix()
    suffix = Path(rel).suffix.lower()
    if suffix not in groups.MEDIA:
        exclude(c, lib, rel, reason, run)
        return
    old = c.execute("SELECT * FROM files WHERE path=?", (rel,)).fetchone()
    previous = {v["name"]: v for v in json.loads(old["parts"])} if old and old["parts"] else {}
    members = []
    for n in names:
        p = (folder / n).relative_to(C.PHOTOS).as_posix()
        with C.open_photo(C.PHOTOS, p) as f:
            s = os.fstat(f.fileno())
            sig = list(C.signature(s))
            if s.st_nlink != 1:
                reason = "Mehrfach verknüpfte Datei"
            if s.st_size == 0:
                reason = "Leere Datei"
            if not refresh and previous.get(n, {}).get("sig") == sig:
                sha = previous[n]["sha"]
                counts["cached"] += 1
            else:
                sha, seen = C.digest_stream(f)
                if list(seen) != sig:
                    raise ValueError("Gruppe während des Scans geändert")
                counts["hashed"] += 1
            members.append({"name": n, "sig": sig, "sha": sha})
    if counts["catalog"] or any(
        part.casefold() in C.EXTERNAL for part in folder.relative_to(C.PHOTOS).parts
    ):
        reason = "Extern verwaltete Bibliothek"
    first = members[0]
    sha = first["sha"]
    sig = first["sig"]
    digest = C.bundle_id((m["name"], m["sha"]) for m in members)
    role = "video" if suffix in C.MOVIES else "raw" if suffix in C.RAW_EXT else "image"
    detail = C.canonical(members)
    if (
        old
        and old["present"]
        and old["parts"] == detail
        and old["analysis"] == Q.VERSION
        and old["error"]
        and old["retry_at"] > C.now()
    ):
        c.execute("UPDATE files SET seen=? WHERE path=?", (run, rel))
        exclude(c, lib, rel, old["error"], run)
        return
    if (
        old
        and old["present"]
        and old["parts"] == detail
        and old["restricted"] == reason
        and old["analysis"] == Q.VERSION
        and not old["error"]
    ):
        c.execute("UPDATE files SET seen=? WHERE path=?", (run, rel))
        if reason:
            exclude(c, lib, rel, reason, run)
        return
    vals = (None,) * 6
    color = embedding = error = None
    if role == "image" and first["sig"][0]:
        same = c.execute(
            "SELECT phash,width,height,sharp,quality,exif,color,embedding FROM files WHERE present=1 AND sha=? AND analysis=? AND error IS NULL AND phash IS NOT NULL LIMIT 1",
            (sha, Q.VERSION),
        ).fetchone()
        if same:
            vals, color, embedding = tuple(same[:6]), same[6], same[7]
        else:
            try:
                with C.open_photo(C.PHOTOS, rel) as f:
                    vals, color, embedding = Q.features(f, model)
                    if list(C.signature(os.fstat(f.fileno()))) != sig:
                        raise OSError("Geänderte Aufnahme")
                counts["analysed"] += 1
            except Q.DECODE_ERRORS:
                error = "Bild nicht vollständig lesbar oder Größenlimit überschritten"
                reason = error
    elif role == "video":
        with C.open_photo(C.PHOTOS, rel) as f:
            header = f.read(32)
        if suffix in (".mov", ".m4v", ".mp4", ".3gp") and header[4:8] not in (
            b"ftyp",
            b"mdat",
            b"moov",
            b"wide",
            b"free",
        ):
            reason = "Unklare Videostruktur"
    if role == "raw" and suffix == ".raw":
        reason = "RAW ohne eindeutiges Kameraformat, nur Hashvergleich"
    if reason:
        exclude(c, lib, rel, reason, run)
    I.upsert(c, rel, sig, sha, vals, Q.VERSION, error, run, color, embedding)
    size = sum(m["sig"][0] for m in members)
    stable = max(max(m["sig"][1:3]) for m in members) // 10**9
    c.execute(
        "UPDATE files SET lib=?,bundle=?,parts=?,bytes=?,restricted=?,stable=?,role=? WHERE path=?",
        (lib, digest, detail, size, reason, stable, role, rel),
    )
    if old and old["bundle"] != digest:
        c.execute("UPDATE pairs SET decision='open' WHERE a=? OR b=?", (rel, rel))
        c.execute("DELETE FROM protected WHERE path=? AND bundle<>?", (rel, digest))
    if first["sig"][0] and counts["analysed"] != counts["last"]:
        counts["last"] = counts["analysed"]
        if counts["delay"]:
            time.sleep(counts["delay"] / 1000)


def index_library(c, lib, run, model, counts, refresh):
    base = C.PHOTOS / lib
    counts["catalog"] = groups.catalog_path(C.layout()["roots"][lib]["path"])
    prev = c.execute("SELECT count(*) FROM files WHERE lib=? AND present=1", (lib,)).fetchone()[0]
    complete = True

    def onerror(exc):
        nonlocal complete
        complete = False

    for root, dirs, files in os.walk(base, onerror=onerror, followlinks=False):
        root = Path(root)
        dirs[:] = sorted(
            n
            for n in dirs
            if not C.ignored(n)
            and not (root / n).is_symlink()
            and (root / n).stat().st_dev == base.stat().st_dev
        )
        for names, reason in groups.collect(root, files):
            counts["seen"] += 1
            if counts["seen"] % 128 == 0 or time.monotonic() - counts["time"] > 4:
                C.heartbeat("scanner")
                C.set_setting(c, "progress", counts["seen"])
                c.commit()
                counts["time"] = time.monotonic()
                if C.setting(c, "paused") == "1":
                    raise InterruptedError
            path = (root / names[0]).relative_to(C.PHOTOS).as_posix()
            try:
                if not path.isprintable() or not all(n.isprintable() for n in names):
                    raise ValueError()
                if any((root / n).is_symlink() for n in names):
                    exclude(c, lib, path, "Verknüpfung in der Gruppe", run)
                    continue
                collect_one(c, lib, root, names, reason, run, model, counts, refresh)
            except (FileNotFoundError, PermissionError, ValueError, UnicodeError) as exc:
                report = path.encode("utf-8", "replace").decode()
                exclude(c, lib, report, "Übersprungen · " + type(exc).__name__, run)
                if isinstance(exc, PermissionError):
                    complete = False
                c.execute(
                    "UPDATE files SET restricted='Eintrag nicht prüfbar',seen=? WHERE path=?",
                    (run, report),
                )
    if C.root_id(base) != C.layout()["roots"][lib]["id"]:
        return False
    observed = c.execute(
        "SELECT count(*) FROM files WHERE lib=? AND seen=? AND present=1", (lib, run)
    ).fetchone()[0]
    if not observed and prev and not C.setting(c, "emptied/" + lib):
        complete = False
    if observed:
        C.set_setting(c, "emptied/" + lib, "")
    if not complete:
        return False
    for (path,) in c.execute(
        "SELECT path FROM files WHERE present=1 AND lib=? AND seen<>?", (lib, run)
    ).fetchall():
        visual.changed(c, path)
        c.execute("UPDATE files SET present=0 WHERE path=?", (path,))
    c.execute("DELETE FROM exclusions WHERE lib=? AND seen<>?", (lib, run))
    return True


def protections(c):
    # Path + contents are the default. Only unambiguous original inodes may carry protection to a new name.
    c.execute(
        "CREATE TEMP TABLE IF NOT EXISTS pinned(identity TEXT,path TEXT,PRIMARY KEY(identity,path))"
    )
    c.execute("DELETE FROM pinned")
    for r in c.execute(
        "SELECT f.* FROM files f WHERE f.present=1 AND f.bundle IN (SELECT bundle FROM protected)"
    ):
        c.execute("INSERT INTO pinned VALUES(?,?)", (C.identity(r), r["path"]))
    for p in c.execute("SELECT * FROM protected").fetchall():
        r = C.linked(c, p["path"])
        if r and r["bundle"] == p["bundle"]:
            if C.identity(r) != p["identity"]:
                C.flag_protection(c, r, p["reason"])
            continue
        target = c.execute("SELECT path FROM pinned WHERE identity=?", (p["identity"],)).fetchall()
        if len(target) == 1:
            c.execute("DELETE FROM protected WHERE path=?", (p["path"],))
            C.flag_protection(c, C.linked(c, target[0][0]), p["reason"])


def regroup(c):
    c.execute("UPDATE pairs SET active=0 WHERE kind IN ('exact','bundle')")
    c.execute("DELETE FROM groups WHERE kind='exact'")
    found = 0
    rows = c.execute("""SELECT f.* FROM files f JOIN
      (SELECT sha FROM files WHERE present=1 AND size>0 GROUP BY sha HAVING count(*)>1) d ON f.sha=d.sha
      WHERE f.present=1 ORDER BY f.sha, f.bundle, f.lib<>'main', f.restricted<>'',f.path""")
    for _, bysha in itertools.groupby(rows, key=lambda x: x["sha"]):
        prior = None
        for bundle, same in itertools.groupby(bysha, key=lambda x: x["bundle"]):
            first = next(same)
            if prior is not None:
                I.add_pair(c, "bundle", prior, first)
            else:
                prior = first
            for count, other in enumerate(same):
                if not count:
                    c.execute("INSERT INTO groups VALUES('exact',?,?)", (bundle, first["path"]))
                c.execute("INSERT INTO groups VALUES('exact',?,?)", (bundle, other["path"]))
                key = C.pair_id("exact", first, other)
                if not c.execute("SELECT 1 FROM pairs WHERE id=?", (key,)).fetchone():
                    found += 1
                I.add_pair(c, "exact", first, other)
    C.set_setting(c, "exact_dirty", 0)
    C.heartbeat("scanner")
    if found:
        C.event(c, "Neue exakte Paare · " + str(found), "exact", found)


def scan(force=False):
    with C.operation_lock(), C.db() as c:
        cfg = C.layout()
        if C.setting(c, "paused") == "1":
            return "paused"
        policy = C.policy(c)
        bad = C.offline(cfg)
        if bad:
            C.gate(c, bad)
        run = secrets.token_hex(16)
        C.set_setting(c, "verified", "")
        C.set_setting(c, "scan", 0)
        C.set_setting(c, "progress", 0)
        c.execute("UPDATE runs SET status='interrupted' WHERE status='running'")
        c.execute(
            "UPDATE plans SET status='veraltet' WHERE status IN ('preview','queued','limit','simulation')"
        )
        c.execute("UPDATE tasks SET status='veraltet' WHERE status='queued'")
        c.execute("INSERT INTO runs VALUES(?,?,NULL,'running','')", (run, C.now()))
        c.commit()
        counts = collections.Counter()
        counts["delay"] = policy["delay"]
        counts["time"] = time.monotonic()
        model = Q.model()
        refresh = force or C.setting(c, "reconcile") == "1"
        for lib in cfg["roots"]:
            if lib in bad:
                continue
            try:
                if not index_library(c, lib, run, model, counts, refresh):
                    bad.append(lib)
            except InterruptedError:
                c.execute("UPDATE runs SET status='paused',finished=? WHERE id=?", (C.now(), run))
                C.set_setting(c, "scan", 1)
                return "paused"
            except OSError:
                bad.append(lib)
            c.commit()
        bad = sorted(set(bad + C.offline()))
        if bad:
            C.gate(c, bad)
        protections(c)
        regroup(c)
        if not bad:
            os.environ["SIMILAR_DISTANCE"] = str(policy["radius"])
            visual.match(c, I.add_pair, I.visual_groups, True, run)
        bad = sorted(set(bad + C.offline()))
        C.gate(c, bad)
        state = "offline" if bad else "done"
        if not bad and (
            C.setting(c, "visual_complete") != "1"
            or C.setting(c, "visual_retry") == "1"
            or C.setting(c, "paused") == "1"
        ):
            state = "partial"
        summary = f"{counts['seen']} Gruppen · {counts['hashed']} Hashes · {counts['cached']} aus Cache · {counts['analysed']} Bildanalysen"
        c.execute(
            "UPDATE runs SET finished=?,status=?,summary=? WHERE id=?",
            (C.now(), state, summary, run),
        )
        C.set_setting(c, "last_scan", C.now())
        if state == "partial":
            C.event(
                c,
                "Bildabgleich unvollständig. Keine Dateiaktionen bis zum nächsten erfolgreichen Scan.",
                "error",
            )
        if state == "done" and not C.mode_pending() and not C.setting(c, "attention"):
            C.set_setting(c, "verified", run)
            C.set_setting(c, "reconcile", 0)
            C.set_setting(c, "scan", 0)
            c.commit()
            from .plans import auto

            auto(c)
        if state == "offline":
            C.set_setting(c, "unmounted", ", ".join(sorted(C.offline())))
            C.set_setting(c, "scan", 0)
        if (
            state == "partial"
            and C.setting(c, "visual_limit") != "1"
            and C.setting(c, "visual_retry") != "1"
        ):
            C.set_setting(c, "scan", 1)
        C.event(c, summary + " · " + state)
        C.heartbeat("scanner")
        return state
