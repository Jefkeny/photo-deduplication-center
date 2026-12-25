"""One-way, journaled delivery into the writer's dedicated bind mount.

Preflight the whole selection before touching any image. For each file publish
a verified, flushed copy without replacement. Retire only the verified original
via a private holding name. On interruption never guess which copy to remove.
"""

import contextlib
import hashlib
import logging
import os
import secrets
import time

from . import core as C
from . import reviewed as R
from . import writer as W

LOG = logging.getLogger("pdc.export")
PRIVATE = ".pdc-transfer"
DIRFLAGS = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
COMPANIONS = {
    ".mov",
    ".mp4",
    ".m4v",
    ".avi",
    ".xmp",
    ".aae",
    ".json",
    ".xml",
    ".pp3",
    ".dop",
    ".thm",
}


@contextlib.contextmanager
def destination(path, create=False):
    parts = C.validate_rel(path)
    fd = os.open(R.ROOT, DIRFLAGS)
    try:
        device = os.fstat(fd).st_dev
        for part in parts[:-1]:
            if create:
                try:
                    os.mkdir(part, 0o750, dir_fd=fd)
                    os.fsync(fd)
                except FileExistsError:
                    pass
            child = os.open(part, DIRFLAGS, dir_fd=fd)
            os.close(fd)
            fd = child
            if os.fstat(fd).st_dev != device:
                raise ValueError("Untergeordnetes Ziel gehört zu einem anderen Dateisystem.")
        yield fd, parts[-1]
    finally:
        os.close(fd)


def exists(d, name):
    try:
        os.stat(name, dir_fd=d, follow_symlinks=False)
        return True
    except FileNotFoundError:
        return False


def space(size):
    reserve = C.integer("MIN_FREE_MB", 512, 16, 1048576) * 1024**2
    for path, need in ((R.ROOT, size), (C.DATA, 0)):
        fs = os.statvfs(path)
        if fs.f_bavail * fs.f_frsize < need + reserve:
            raise ValueError("Zu wenig freier Speicher für Übergabe und Reserve.")


def check_source(f, row):
    info = os.fstat(f.fileno())
    if C.signature(info) != C.row_sig(row) or info.st_nlink != 1:
        raise ValueError("Bild geändert oder mehrfach verknüpft. Vollscan wiederholen.")
    if time.time() - max(info.st_ctime, info.st_mtime) < C.integer(
        "STAGING_MIN_AGE", 300, 0, 86400
    ):
        raise ValueError("Bild noch zu neu. Wartezeit für den Import beachten.")


def check_inventory(c):
    # Snapshot completeness includes new photos throughout the staged library,
    # even outside the folders selected for delivery.
    from .scanner import walk

    errors = []
    count = 0
    for _, rel in walk(errors):
        if count % 512 == 0:
            C.heartbeat("writer")
        count += 1
        row = c.execute(
            "SELECT size,mtime,ctime,inode FROM files WHERE path=? AND present=1", (rel,)
        ).fetchone()
        with C.open_photo(C.PHOTOS, rel) as f:
            if not row or C.signature(os.fstat(f.fileno())) != C.row_sig(row):
                raise ValueError("Neue oder geänderte Bilder. Vollscan wiederholen.")
    if errors or count != c.execute("SELECT count(*) FROM files WHERE present=1").fetchone()[0]:
        raise ValueError("Bestand unvollständig. Vollscan wiederholen.")


def companions(parent):
    return {
        os.path.splitext(p.name)[0].casefold()
        for p in (C.PHOTOS / parent).iterdir()
        if p.suffix.lower() in COMPANIONS
    }


def planned(c):
    after = ""
    while True:
        batch = c.execute(
            "SELECT * FROM export_plan WHERE path>? ORDER BY path LIMIT 128", (after,)
        ).fetchall()
        if not batch:
            break
        yield from batch
        after = batch[-1]["path"]


def preflight(c, plan):
    # On a single volume released space can be reused after each delivery.
    # Snapshots/quotas can still consume it, so re-check each file.
    need = plan["size"]
    if R.ROOT.stat().st_dev == C.PHOTOS.stat().st_dev:
        need = c.execute("SELECT max(size) FROM export_plan").fetchone()[0]
    space(need)
    check_inventory(c)
    last = None
    for index, row in enumerate(planned(c)):
        if index % 128 == 0:
            C.heartbeat("writer")
            if C.setting(c, "paused") == "1":
                raise ValueError("Übergabe während Vorprüfung gestoppt.")
        path = row["path"]
        parent, _, name = path.rpartition("/")
        if last != parent:
            last = parent
            blocked = companions(parent)
        if name.casefold() in blocked or os.path.splitext(name)[0].casefold() in blocked:
            raise ValueError(f"Begleitdatei zu {path}. Zusammengehörige Dateien vorab prüfen.")
        with C.open_photo(C.PHOTOS, path) as src:
            check_source(src, row)
        try:
            with destination(path) as (d, n):
                if exists(d, n):
                    raise ValueError(f"Ziel bereits belegt · {path}. Keine Datei überschrieben.")
        except FileNotFoundError:
            pass


def copy_to(src, d, temp, row):
    fd = os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600, dir_fd=d)
    digest = hashlib.sha256()
    with os.fdopen(fd, "wb") as out:
        while chunk := src.read(1024 * 1024):
            digest.update(chunk)
            out.write(chunk)
        out.flush()
        if digest.hexdigest() != row["sha"]:
            raise ValueError("Übertragene Daten stimmen nicht mit der Freigabe überein.")
        os.utime(out.fileno(), ns=(row["mtime"], row["mtime"]))
        os.fsync(out.fileno())
    os.fsync(d)
    check_source(src, row)
    return W.verify_at(d, temp, row["sha"])


def move_file(c, row, slot, holding):
    rel = row["path"]
    temp = f".pdc-{slot}.part"
    sha = row["sha"]
    space(row["size"])
    with (
        C.parent_fd(C.PHOTOS, rel) as (s, name),
        C.open_photo(C.PHOTOS, rel) as src,
        destination(rel, True) as (d, dest),
    ):
        check_source(src, row)
        if exists(d, dest):
            raise FileExistsError("Ziel belegt")
        if exists(holding, slot):
            raise FileExistsError("Vorgang bereits vorhanden")
        written = copy_to(src, d, temp, row)
        # Re-open both paths through pinned directory descriptors immediately
        # before the no-replace operations. A partial file never has a photo suffix.
        # A pause takes effect after a file. Never strand a part just because
        # the user paused during the copy.
        if C.signature(os.stat(name, dir_fd=s, follow_symlinks=False)) != C.row_sig(row):
            raise ValueError("Quelldatei seit der Prüfung verändert.")
        C.validate_runtime("writer")
        R.check_destination(c)
        W.rename_noreplace(d, temp, d, dest)
        published = C.signature(os.stat(dest, dir_fd=d, follow_symlinks=False))
        if published[3] != written[3] or published[:2] != written[:2]:
            raise ValueError("Zieldatei ausgetauscht.")
        with destination(rel) as (live, current):
            if not os.path.samestat(os.fstat(d), os.fstat(live)):
                raise ValueError("Zielpfad verändert.")
            check_source(src, row)
            with C.parent_fd(C.PHOTOS, rel) as (source_live, _):
                if not os.path.samestat(os.fstat(s), os.fstat(source_live)):
                    raise ValueError("Quellordner ausgetauscht.")
            if C.signature(os.stat(name, dir_fd=s, follow_symlinks=False)) != C.row_sig(row):
                raise ValueError("Quelle ausgetauscht.")
            W.rename_noreplace(s, name, holding, slot)
            try:
                held = W.verify_at(holding, slot, sha)
                if (held[0], held[1], held[3]) != (row["size"], row["mtime"], row["inode"]):
                    raise ValueError("Quelle verändert.")
                with destination(rel) as (final, leaf):
                    if not os.path.samestat(os.fstat(live), os.fstat(final)) or current != leaf:
                        raise ValueError("Zielordner ausgetauscht.")
                    W.verify_at(final, leaf, sha, published)
                    if C.signature(os.stat(slot, dir_fd=holding, follow_symlinks=False)) != held:
                        raise ValueError("Zwischenablage verändert.")
                    if C.signature(os.stat(leaf, dir_fd=final, follow_symlinks=False)) != published:
                        raise ValueError("Ziel während der Übertragung verändert.")
                    # Only this private random name can be retired. Never unlink
                    # an original path, a target, a backup or quarantine data.
                    os.unlink(slot, dir_fd=holding)
                    os.fsync(holding)
            except BaseException:
                with contextlib.suppress(OSError):
                    W.rename_noreplace(holding, slot, s, name)
                raise


def journal(c, job, path, state):
    c.execute(
        "UPDATE transfers SET state=?,updated=? WHERE job_id=? AND path=?",
        (state, C.now(), job, path),
    )
    c.commit()


def perform(job):
    from .visual import changed

    count = 0
    with C.db() as c:
        plan = R.verify(c, job)
        LOG.info("Übergabe #%s · prüfe %d Bilder", job["id"], plan["count"])
        preflight(c, plan)
        holding = W.hold_fd(PRIVATE)
        try:
            for row in planned(c):
                if C.setting(c, "paused") == "1":
                    raise ValueError(
                        f"Gestoppt nach {count} Bildern. Vollscan und neue Freigabe erforderlich."
                    )
                C.heartbeat("writer")
                slot = secrets.token_hex(16)
                path = row["path"]
                c.execute(
                    "INSERT INTO transfers VALUES(?,?,?,?,?,?)",
                    (job["id"], path, row["sha"], slot, "moving", C.now()),
                )
                c.commit()
                try:
                    move_file(c, row, slot, holding)
                except BaseException:
                    journal(c, job["id"], path, "attention")
                    raise
                count += 1
                changed(c, path)
                c.execute("UPDATE files SET present=0 WHERE path=? AND sha=?", (path, row["sha"]))
                if count % 10 == 0 or count == plan["count"]:
                    c.execute(
                        "UPDATE jobs SET message=? WHERE id=?",
                        (f"{count} von {plan['count']} Bildern übergeben", job["id"]),
                    )
                journal(c, job["id"], path, "done")
        finally:
            os.close(holding)
    LOG.info("Übergabe #%s · %d Bilder übergeben", job["id"], count)
    return f"{count} {'Bild' if count == 1 else 'Bilder'} nach {R.HOST} verschoben."


def reconcile(c):
    # Never remove, publish or roll back an interrupted delivery automatically.
    from .visual import changed

    R.check_destination(c)
    for row in c.execute(
        "SELECT * FROM transfers WHERE state IN ('attention','moving')"
    ).fetchall():
        C.heartbeat("writer")
        rel = row["path"]
        slot = row["slot"]
        if len(slot) != 32 or any(v not in "0123456789abcdef" for v in slot):
            raise ValueError("Ungültige Übergabe-ID.")
        state = "attention"
        try:
            with contextlib.ExitStack() as stack:
                h = W.hold_fd(PRIVATE)
                stack.callback(os.close, h)
                if exists(h, slot):
                    raise ValueError("Zwischenablage prüfen.")
                published = False
                try:
                    with destination(rel) as (d, leaf):
                        if exists(d, f".pdc-{slot}.part"):
                            raise ValueError("Teilübertragung prüfen.")
                        if exists(d, leaf):
                            W.verify_at(d, leaf, row["sha"])
                            published = True
                except FileNotFoundError:
                    pass
                with C.parent_fd(C.PHOTOS, rel) as (s, name):
                    if exists(s, name):
                        W.verify_at(s, name, row["sha"])
                        if not published:
                            state = "stopped"
                    elif published:
                        state = "done"
                        changed(c, rel)
                        c.execute(
                            "UPDATE files SET present=0 WHERE path=? AND sha=?", (rel, row["sha"])
                        )
        except (ValueError, OSError):
            pass
        journal(c, row["job_id"], rel, state)
