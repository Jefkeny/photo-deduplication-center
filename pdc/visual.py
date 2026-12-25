"""Incremental, resumable matching of one representative per file hash."""

import os
import shutil
import tempfile
import time
from bisect import bisect_right
from collections import OrderedDict, defaultdict
from contextlib import ExitStack

import numpy as np

from . import core as C
from . import quality as Q


def invalidate(c):
    c.execute("UPDATE pairs SET active=0 WHERE kind IN ('similar','review') AND active=1")
    c.execute("DELETE FROM groups WHERE kind='similar'")
    c.execute("DELETE FROM visual_queue")
    C.set_setting(c, "visual_complete", 0)
    C.set_setting(c, "visual_dirty", 1)


def changed(c, path):
    c.execute("DELETE FROM visual_queue WHERE path=?", (path,))
    c.execute("UPDATE pairs INDEXED BY pair_a SET active=0 WHERE a=? AND active=1", (path,))
    c.execute("UPDATE pairs INDEXED BY pair_b SET active=0 WHERE b=? AND active=1", (path,))
    c.execute("DELETE FROM groups WHERE path=?", (path,))
    for key in ("exact_dirty", "visual_dirty", "groups_dirty"):
        c.execute(
            "INSERT INTO settings VALUES (?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value WHERE value<>excluded.value",
            (key, "1"),
        )
    c.execute("UPDATE settings SET value='0' WHERE key='visual_complete' AND value='1'")


def sync(c, radius):
    # Sequence numbers are never reused. A replacement gets a new number and
    # only has to check older entries. Previously completed pairs remain valid.
    version = f"3/{Q.VERSION}/{radius}"
    if C.setting(c, "visual_config") != version:
        invalidate(c)
        C.set_setting(c, "visual_config", version)
    if C.setting(c, "visual_dirty") == "1":
        c.execute("CREATE TEMP TABLE IF NOT EXISTS reps (path TEXT PRIMARY KEY) WITHOUT ROWID")
        c.execute("DELETE FROM reps")
        c.execute(
            "INSERT INTO reps SELECT min(path) FROM files WHERE present=1 AND phash IS NOT NULL AND color IS NOT NULL GROUP BY sha"
        )
        retired = c.execute(
            "SELECT path FROM visual_queue WHERE path NOT IN (SELECT path FROM reps)"
        ).fetchall()
        for (path,) in retired:
            c.execute(
                "UPDATE pairs SET active=0 WHERE kind IN ('similar','review') AND (a=? OR b=?) AND active=1",
                (path, path),
            )
            c.execute("DELETE FROM visual_queue WHERE path=?", (path,))
        c.execute(
            "INSERT INTO visual_queue(path) SELECT path FROM reps WHERE path NOT IN (SELECT path FROM visual_queue) ORDER BY path"
        )
        C.set_setting(c, "visual_dirty", 0)
        C.set_setting(c, "groups_dirty", 1)
        c.commit()


def vectors(c, size, stack):
    if not c.execute(
        "SELECT 1 FROM files WHERE present=1 AND embedding IS NOT NULL LIMIT 1"
    ).fetchone():
        return None
    shape = (size, 1000)
    budget = C.integer("VECTOR_RAM_MB", 256, 8, 2048) * 1024**2
    if size * 2000 <= budget:
        return np.zeros(shape, dtype="<f2")
    if shutil.disk_usage(C.DATA).free < size * 2000 + 128 * 1024**2:
        raise RuntimeError("Zu wenig freier Speicher für temporären ML-Index")
    tmp = stack.enter_context(tempfile.TemporaryFile(dir=C.DATA))  # noqa: SIM115 - ExitStack closes the descriptor
    os.posix_fallocate(tmp.fileno(), 0, size * 2000)
    return np.memmap(tmp, dtype="<f2", mode="r+", shape=shape)


def candidates(postings, keys, start, limit):
    found = set()
    for key in keys:
        for bit in MASKS:
            bucket = postings.get(key ^ bit)
            if bucket:
                first = bisect_right(bucket, start) if start >= 0 else 0
                found.update(bucket[first : first + limit])
    # A dense bucket may have many pages. No unseen value from that bucket
    # can precede this page's last selection.
    return sorted(found)[:limit]


MASKS = (0,) + tuple(1 << j for j in range(16))


def possible(candidates, i, hashes, embeddings, has_vector, radius):
    if not has_vector[i]:
        return [j for j in candidates if (hashes[i] ^ hashes[j]).bit_count() <= radius]
    near = [j for j in candidates if (hashes[i] ^ hashes[j]).bit_count() <= radius]
    far = [j for j in candidates if has_vector[j] and (hashes[i] ^ hashes[j]).bit_count() > radius]
    if far:
        # Keep the original cosine test as final decision. The small margin
        # only prevents float32 rounding from excluding borderline results.
        u = embeddings[i].astype(np.float32)
        v = embeddings[far].astype(np.float32)
        scores = v @ u
        bound = 0.939 * np.linalg.norm(u) * np.linalg.norm(v, axis=1)
        near.extend(far[j] for j in np.flatnonzero(scores >= bound))
    return near


def geometry(row, stream, cache):
    # One scan only. Each descriptor is still pinned and its signature verified.
    key = (row["sha"], C.row_sig(row))
    if key not in cache:
        if len(cache) >= 512:
            cache.popitem(last=False)
        cache[key] = Q.orb_features(stream)
    else:
        cache.move_to_end(key)
    return cache[key]


def evaluate(c, left, right, radius, cache):
    a, b = sorted((left, right), key=lambda r: r["path"])
    result = Q.compare(a, b, radius)
    if not result:
        return None
    kind, d, color, ml = result
    if kind == "review":
        with C.open_photo(C.PHOTOS, a["path"]) as fa, C.open_photo(C.PHOTOS, b["path"]) as fb:

            def check():
                if any(
                    C.signature(os.fstat(f.fileno())) != C.row_sig(r) for f, r in ((fa, a), (fb, b))
                ):
                    raise ValueError("Bild im Vergleich verändert. Erneut scannen.")

            check()
            match = Q.match_geometry(geometry(a, fa, cache), geometry(b, fb, cache))
            check()
            if not match:
                return None
    return (kind, a, b, d, color, ml)


def match(c, add_pair, groups, continuous=False, run=None):
    radius = C.integer("SIMILAR_DISTANCE", 6, 1, 7)
    page = min(1024, C.integer("MAX_CANDIDATES", 500, 100, 100000))
    budget = C.integer("MAX_VISUAL_PAIRS", 150000, 100, 1000000)
    cap = C.integer("MAX_OPEN_VISUAL", 250000, 100, 2000000)
    sync(c, radius)
    C.set_setting(c, "visual_retry", 0)
    batch_limit = C.integer("VISUAL_BATCHES", 0, 0, 10000)
    pending = c.execute("SELECT 1 FROM visual_queue WHERE done=0 LIMIT 1").fetchone()
    if not pending:
        C.set_setting(c, "visual_limit", 0)
        if C.setting(c, "groups_dirty") == "1":
            groups(c)
        C.set_setting(c, "visual_complete", 1)
        return 0, 0, False
    free = (
        cap
        - c.execute(
            "SELECT count(*) FROM pairs WHERE kind IN ('similar','review') AND active=1 AND decision='open'"
        ).fetchone()[0]
    )
    if free <= 0:
        C.set_setting(c, "visual_limit", 1)
        return 0, 0, True
    C.set_setting(c, "visual_limit", 0)
    c.commit()
    with ExitStack() as stack:
        n = c.execute("SELECT count(*) FROM visual_queue").fetchone()[0]
        embeddings = vectors(c, n, stack)
        hashes = []
        has_vector = []
        seqs = []
        paths = []
        queue = []
        for i, (seq, path, cursor, done, phash, vector) in enumerate(
            c.execute(
                """SELECT q.seq,q.path,q.cursor,q.done,f.phash,f.embedding
                FROM visual_queue q JOIN files f ON f.path=q.path ORDER BY q.seq"""
            )
        ):
            seqs.append(seq)
            paths.append(path)
            queue.append((cursor, done))
            hashes.append(int(phash, 16))
            has_vector.append(vector is not None)
            if vector is not None:
                embeddings[i] = np.frombuffer(vector, "<f2")
            if i % 10000 == 0:
                C.heartbeat("scanner")
        # Read stored bands, keeping only small integer keys and indices.
        keys = [[] for _ in seqs]
        positions = dict(zip(paths, range(n)))
        for path, band, value in c.execute("SELECT path,band,value FROM bands"):
            i = positions.get(path)
            if i is not None:
                keys[i].append((band << 16) | value)
        del positions
        cache = OrderedDict()
        postings = defaultdict(list)
        checked = total = batch = batches = 0
        updates = []
        pending_pairs = []

        def checkpoint():
            nonlocal total, free
            for item in pending_pairs:
                pid = add_pair(c, *item)
                if (
                    c.execute("SELECT decision FROM pairs WHERE id=?", (pid,)).fetchone()[0]
                    == "open"
                ):
                    free -= 1
                total += 1
            if pending_pairs:
                C.set_setting(c, "groups_dirty", 1)
            c.executemany("UPDATE visual_queue SET cursor=?,done=? WHERE seq=?", updates)
            updates.clear()
            pending_pairs.clear()
            if run:
                c.execute(
                    "UPDATE runs SET summary=? WHERE id=?",
                    (f"Bildvergleich · {checked} Kandidaten · {total} Treffer", run),
                )
            c.commit()
            C.heartbeat("scanner")

        last = time.monotonic()

        def row(index):
            return c.execute("SELECT * FROM files WHERE path=?", (paths[index],)).fetchone()

        for i, (cursor, done) in enumerate(queue):
            if len(keys[i]) != (8 if has_vector[i] else 4):
                raise RuntimeError("Fingerabdruck-Index unvollständig")
            if not done:
                after = bisect_right(seqs, cursor) - 1
                current = None
                while True:
                    count = min(page, budget - batch, max(1, free - len(pending_pairs)))
                    ids = candidates(postings, keys[i], after, count)
                    if ids:
                        for j in possible(ids, i, hashes, embeddings, has_vector, radius):
                            if current is None:
                                current = row(i)
                            try:
                                hit = evaluate(c, row(j), current, radius, cache)
                            except Q.DECODE_ERRORS:
                                # Do not advance past a file being replaced during ORB.
                                C.LOG.warning(
                                    "Bildvergleich unterbrochen. Quelldateien erneut prüfen."
                                )
                                C.set_setting(c, "visual_retry", 1)
                                checkpoint()
                                return total, checked, True
                            if hit:
                                pending_pairs.append(hit)
                        checked += len(ids)
                        batch += len(ids)
                        after = ids[-1]
                        cursor = seqs[after]
                    done = len(ids) < count
                    updates.append((cursor, int(done), seqs[i]))
                    if (
                        len(updates) >= 512
                        or len(pending_pairs) >= min(free, 256)
                        or batch >= budget
                        or time.monotonic() - last >= 2
                        or i == 0
                    ):
                        checkpoint()
                        if free <= 0:
                            C.set_setting(c, "visual_limit", 1)
                        if batch >= budget:
                            batches += 1
                        if (
                            free <= 0
                            or C.setting(c, "paused") == "1"
                            or (batch >= budget and not continuous)
                            or (batch_limit and batches >= batch_limit)
                        ):
                            if C.setting(c, "groups_dirty") == "1":
                                groups(c)
                            return total, checked, True
                        if batch >= budget:
                            batch = 0
                            time.sleep(0.25)
                        last = time.monotonic()
                    if done:
                        break
            for key in keys[i]:
                postings[key].append(i)
        checkpoint()
        if C.setting(c, "groups_dirty") == "1":
            groups(c)
        C.set_setting(c, "visual_complete", 1)
        return total, checked, False
