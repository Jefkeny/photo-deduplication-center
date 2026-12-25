"""Quarantine keeps the original and the backup. Managed Photos: copy only.
Isolated staging: atomically rename original into hidden holding folder, keep inode/ACL.
Leaves external photo databases untouched. No automatic purge.
"""

import ctypes
import errno
import logging
import os
import shutil
import sqlite3
import stat
import time
import uuid
from pathlib import Path

from . import core as C
from . import reviewed as R
from .startup import silent

LOG = logging.getLogger("pdc.writer")
HOLD = ".pdc-holding"


def fsync_dir(p):
    fd = os.open(p, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def rename_noreplace(srcfd, src, dstfd, dst):
    """Linux atomic rename; fail closed if unsupported. Never overwrite."""
    libc = ctypes.CDLL(None, use_errno=True)
    fn = getattr(libc, "renameat2", None)
    if fn is None:
        raise OSError(errno.ENOSYS, "renameat2 fehlt")
    fn.argtypes = [ctypes.c_int, ctypes.c_char_p, ctypes.c_int, ctypes.c_char_p, ctypes.c_uint]
    fn.restype = ctypes.c_int
    if fn(srcfd, os.fsencode(src), dstfd, os.fsencode(dst), 1) != 0:
        err = ctypes.get_errno()
        raise OSError(err, os.strerror(err))
    os.fsync(srcfd)
    os.fsync(dstfd)


def hold_fd(name=HOLD):
    if name not in (HOLD, ".pdc-transfer"):
        raise ValueError("Unzulässige Zwischenablage.")
    root = os.open(C.PHOTOS, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        try:
            os.mkdir(name, 0o700, dir_fd=root)
            os.fsync(root)
        except FileExistsError:
            pass
        d = os.open(name, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=root)
        s = os.fstat(d)
        if s.st_uid != os.getuid() or s.st_mode & 0o077 or s.st_dev != os.fstat(root).st_dev:
            os.close(d)
            raise ValueError("Holding-Ordner nicht privat")
        return d
    finally:
        os.close(root)


def verify_at(fd, name, sha, expected=None):
    f = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=fd)
    with os.fdopen(f, "rb") as stream:
        s = os.fstat(stream.fileno())
        if not stat.S_ISREG(s.st_mode) or s.st_nlink != 1:
            raise ValueError("Kein exklusives reguläres Bild")
        h, sig = C.digest_stream(stream)
        if h != sha or (expected is not None and sig != expected):
            raise ValueError("Datei geändert")
        return sig


def verified_copy(src, dest, sha, expected=None):
    """Write exclusive destination via descriptor; partial copies retained as evidence."""
    import hashlib

    dest = Path(dest)
    i = src  # The caller owns a file descriptor pinned by open_photo.
    before = os.fstat(i.fileno())
    sig = C.signature(before)
    if expected is not None and sig != expected:
        raise ValueError("Quelle verändert")
    i.seek(0)
    h = hashlib.sha256()
    d = os.open(dest.parent, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        fd = os.open(
            dest.name, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600, dir_fd=d
        )
        with os.fdopen(fd, "wb") as o:
            while chunk := i.read(1024 * 1024):
                h.update(chunk)
                o.write(chunk)
            o.flush()
            os.fsync(o.fileno())
        if h.hexdigest() != sha or C.signature(os.fstat(i.fileno())) != sig:
            raise ValueError("Kopie/Quelle verändert")
        verify_at(d, dest.name, sha)
        os.fsync(d)
    finally:
        os.close(d)
    return sig


def update_move(mid, status, note=""):
    with C.db() as c:
        c.execute(
            "UPDATE moves SET status=?,updated=?,note=? WHERE id=?",
            (status, C.now(), note[:500], mid),
        )


def move(job):
    if not C.flag("WRITE_ENABLED"):
        raise ValueError("Schreibdienst deaktiviert")
    staging = C.staging_enabled()
    if job["automatic"] and not staging:
        raise ValueError("Automatik nur isolierter Importbereich")
    with C.db() as c:
        C.bind_library(c)
        C.verify_job(c, job)
        latest = c.execute(
            "SELECT status FROM runs ORDER BY started DESC,rowid DESC LIMIT 1"
        ).fetchone()
        if latest is None or latest[0] not in ("done", "partial"):
            raise ValueError("Vollständigen Inventarscan erforderlich")
        p = c.execute(
            "SELECT p.*" + C.valid_pairs_sql() + " AND p.id=?", (job["target"],)
        ).fetchone()
        if p is None or job["choice"] not in ("a", "b"):
            raise ValueError("Paar nicht mehr offen oder Auswahl ungültig")
        side = job["choice"]
        other = "b" if side == "a" else "a"
        drop = p[side]
        keep = p[other]
        r = c.execute("SELECT * FROM files WHERE path=?", (drop,)).fetchone()
        k = c.execute("SELECT * FROM files WHERE path=?", (keep,)).fetchone()
        if c.execute(
            "SELECT 1 FROM moves WHERE original=? AND sha=? AND status IN ('quarantined','copied_only','attention','copying','copied','holding')",
            (drop, r["sha"]),
        ).fetchone():
            raise ValueError("Dateivorgang bereits vorhanden")
        if job["automatic"] and C.retained(c, drop, r["sha"]):
            raise ValueError("Nutzerentscheidung geschützt")
        if (
            job["automatic"]
            and c.execute(
                "SELECT 1 FROM moves WHERE original=? AND sha=? AND status='restored'",
                (drop, r["sha"]),
            ).fetchone()
        ):
            raise ValueError("Wiederhergestellte Datei geschützt")
    if not C.eligible(p["kind"], drop, keep):
        raise ValueError("Geschützter Pfad, Auswahl oder Dateityp")
    if job["automatic"] and (
        side != "b"
        or p["kind"] != "exact"
        or not C.auto_allowed(drop, keep)
        or C.priority(k) >= C.priority(r)
        or not C.integer("AUTO_MAX_PER_SCAN", 100, 0, 10000)
    ):
        raise ValueError("Automatik nicht zugelassen")
    if p["kind"] == "exact" and r["sha"] != k["sha"]:
        raise ValueError("Inkonsistentes Paar")
    if p["id"] != C.pair_id(p["kind"], r if side == "a" else k, k if side == "a" else r):
        raise ValueError("Paar nicht mehr gültig")
    if staging and (
        C.sidecar(C.safe_path(C.PHOTOS, drop)) or C.sidecar(C.safe_path(C.PHOTOS, keep))
    ):
        raise ValueError("Mögliche Begleitdatei; nur Bericht")
    with C.open_photo(C.PHOTOS, drop) as src, C.open_photo(C.PHOTOS, keep) as survivor:
        sh, sig = C.digest_stream(src)
        kh, ksig = C.digest_stream(survivor)
        if (sh, sig) != (r["sha"], C.row_sig(r)) or (kh, ksig) != (k["sha"], C.row_sig(k)):
            raise ValueError("Seit Scan verändert")
        if p["kind"] == "exact" and sh != kh:
            raise ValueError("SHA nicht identisch")
        if os.fstat(src.fileno()).st_nlink != 1:
            raise ValueError("Hardlink; nur Bericht")
        if staging:
            from .quality import validate_staging

            if os.fstat(survivor.fileno()).st_nlink != 1:
                raise ValueError("Referenz mit Hardlink")
            wait = C.integer("STAGING_MIN_AGE", 300, 0, 86400)
            if any(time.time() - os.fstat(f.fileno()).st_mtime < wait for f in (src, survivor)):
                raise ValueError("Wartezeit für Import noch nicht abgelaufen")
            validate_staging(src, Path(drop).suffix)
            validate_staging(survivor, Path(keep).suffix)
        reserve = C.integer("MIN_FREE_MB", 512, 16, 1048576) * 1024**2
        if (
            shutil.disk_usage(C.QUARANTINE).free < reserve + r["size"]
            or shutil.disk_usage(C.DATA).free < reserve
        ):
            raise ValueError("Zu wenig freier Speicher für eine weitere Sicherung")
        mid = uuid.uuid4().hex
        folder = C.QUARANTINE / mid
        folder.mkdir(mode=0o700)
        fsync_dir(C.QUARANTINE)
        stored = f"{mid}/{Path(drop).name}"
        dest = C.QUARANTINE / stored
        with C.db() as c:
            c.execute(
                "INSERT INTO moves(id,pair_id,original,stored,keeper,sha,size,status,created,updated,holding,mode) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                (
                    mid,
                    p["id"],
                    drop,
                    stored,
                    keep,
                    sh,
                    r["size"],
                    "copying",
                    C.now(),
                    C.now(),
                    mid if staging else None,
                    "staging" if staging else "managed",
                ),
            )
        try:
            verified_copy(src, dest, sh, sig)
            update_move(mid, "copied")
            if staging:
                with C.parent_fd(C.PHOTOS, drop) as (parent, name):
                    hfd = hold_fd()
                    try:
                        if C.digest_stream(survivor) != (kh, ksig):
                            raise ValueError("Keeper verändert")
                        with C.open_photo(C.PHOTOS, keep) as live:
                            if C.digest_stream(live) != (kh, ksig):
                                raise ValueError("Keeper ersetzt")
                        if C.sidecar(C.safe_path(C.PHOTOS, drop)) or C.sidecar(
                            C.safe_path(C.PHOTOS, keep)
                        ):
                            raise ValueError("Begleitdatei neu")
                        C.validate_runtime("writer")
                        with C.db() as c:
                            C.bind_library(c)
                            C.verify_job(c, job)
                            if C.setting(c, "paused") == "1":
                                raise ValueError("Pausiert")
                        verify_at(parent, name, sh, sig)
                        update_move(mid, "holding")
                        rename_noreplace(parent, name, hfd, mid)
                        # Rename changes ctime; verify inode, size, mtime and digest, not old ctime.
                        try:
                            moved = verify_at(hfd, mid, sh)
                            with C.open_photo(C.PHOTOS, keep) as kept:
                                if C.digest_stream(kept) != (kh, ksig):
                                    raise ValueError("Referenz geändert")
                            if (moved[0], moved[1], moved[3]) != (sig[0], sig[1], sig[3]):
                                raise ValueError("Dateisystem-Rennen erkannt")
                        except (OSError, ValueError):
                            # Best effort rollback, never overwrite a newly arrived source.
                            try:
                                rename_noreplace(hfd, mid, parent, name)
                            except OSError:
                                pass
                            raise
                    finally:
                        os.close(hfd)
            with C.db() as c:
                c.execute(
                    "UPDATE moves SET status=?,updated=? WHERE id=?",
                    ("quarantined" if staging else "copied_only", C.now(), mid),
                )
                if staging:
                    mark_absent(c, drop)
                if p["kind"] == "similar":
                    C.set_setting(c, "groups_dirty", 1)
                c.execute(
                    "UPDATE pairs SET decision=? WHERE id=?",
                    ("moved" if staging else "copied", p["id"]),
                )
                C.event(
                    c,
                    "Ein Foto in isolierter Quarantäne."
                    if staging
                    else "Eine Sicherungskopie erstellt; Original unverändert.",
                )
        except BaseException as e:
            update_move(mid, "attention", type(e).__name__ + ": Dateivorgang prüfen")
            raise
    return (
        "Atomar in Holding verschoben + Sicherungskopie"
        if staging
        else "Sicherungskopie erstellt, Original unverändert"
    )


def restore(job):
    if not C.flag("WRITE_ENABLED") or not C.staging_enabled():
        raise ValueError(
            "PDC kann nur im getrennten Import wiederherstellen. Nutze für die Fotobibliothek deine Sicherung."
        )
    if job["automatic"] or job["choice"]:
        raise ValueError("Nur manuelle Rücksicherung zulässig")
    with C.db() as c:
        C.bind_library(c)
        C.verify_job(c, job)
        m = c.execute(
            "SELECT * FROM moves WHERE id=? AND status='quarantined' AND mode='staging'",
            (job["target"],),
        ).fetchone()
        if not m:
            raise ValueError("Nicht automatisch wiederherstellbar")
        C.check_move_record(m)
    with C.open_photo(C.QUARANTINE, m["stored"]) as f:
        if C.digest_stream(f)[0] != m["sha"]:
            raise ValueError("Sicherung prüfen")
    hfd = hold_fd()
    try:
        with C.parent_fd(C.PHOTOS, m["original"]) as (d, n):
            sig = verify_at(hfd, m["holding"], m["sha"])
            try:
                os.stat(n, dir_fd=d, follow_symlinks=False)
            except FileNotFoundError:
                pass
            else:
                raise FileExistsError("Ziel belegt. Keine Datei überschrieben.")
            update_move(m["id"], "restoring")
            rename_noreplace(hfd, m["holding"], d, n)
            try:
                restored = verify_at(d, n, m["sha"])
                if (restored[0], restored[1], restored[3]) != (sig[0], sig[1], sig[3]):
                    raise ValueError("Rücksicherungs-Rennen erkannt")
            except (OSError, ValueError):
                try:
                    rename_noreplace(d, n, hfd, m["holding"])
                except OSError:
                    pass
                raise
        with C.db() as c:
            mark_restored(c, m, restored)
            c.execute("UPDATE moves SET status='restored',updated=? WHERE id=?", (C.now(), m["id"]))
            C.event(c, "Foto im isolierten Importbereich wiederhergestellt.")
    except BaseException as e:
        update_move(m["id"], "attention", type(e).__name__ + ": Rücksicherung prüfen")
        raise
    finally:
        os.close(hfd)
    return "Original-Inode wiederhergestellt; externe Sicherung bleibt erhalten"


def mark_absent(c, path):
    from .visual import changed

    changed(c, path)
    c.execute("UPDATE files SET present=0 WHERE path=?", (path,))


def mark_restored(c, m, sig):
    from .visual import changed

    changed(c, m["original"])
    c.execute(
        "UPDATE files SET present=1,size=?,mtime=?,ctime=?,inode=? WHERE path=? AND sha=?",
        (*sig, m["original"], m["sha"]),
    )
    c.execute(
        "UPDATE pairs SET decision='restored' WHERE (a=? AND sha_a=?) OR (b=? AND sha_b=?)",
        (m["original"], m["sha"], m["original"], m["sha"]),
    )


def recover():
    """Reconcile by observed state; never automatically remove or overwrite anything."""
    C.validate_runtime("writer")
    with C.db() as c:
        C.bind_library(c)
        rows = c.execute(
            "SELECT * FROM moves WHERE status IN ('copying','copied','holding','restoring','restore_copied','attention')"
        ).fetchall()
    for m in rows:
        C.heartbeat("writer")
        status = "attention"
        note = "Unterbrochen: manuell prüfen; keine Datei entfernt"
        try:
            C.check_move_record(m)
            with C.open_photo(C.QUARANTINE, m["stored"]) as f:
                backup = C.digest_stream(f)[0] == m["sha"]
            try:
                with C.open_photo(C.PHOTOS, m["original"]) as f:
                    digest, sig = C.digest_stream(f)
                    original = digest == m["sha"]
                occupied = True
            except FileNotFoundError:
                original = occupied = False
            held = False
            if m["mode"] == "staging" and C.staging_enabled():
                hfd = hold_fd()
                try:
                    try:
                        verify_at(hfd, m["holding"], m["sha"])
                        held = True
                    except FileNotFoundError:
                        pass
                finally:
                    os.close(hfd)
            if backup and held and not occupied:
                status = "quarantined"
                note = "Holding + Kopie verifiziert"
            elif backup and original and not held and m["status"] == "restoring":
                status = "restored"
                note = "Original + Kopie verifiziert"
            elif backup and original and m["mode"] == "managed":
                status = "copied_only"
                note = "Original + Kopie verifiziert"
        except (OSError, ValueError):
            pass
        with C.db() as c:
            c.execute(
                "UPDATE moves SET status=?,updated=?,note=? WHERE id=?",
                (status, C.now(), note, m["id"]),
            )
            if status == "quarantined":
                mark_absent(c, m["original"])
            if status == "restored":
                mark_restored(c, m, sig)
            if status in ("copied_only", "quarantined"):
                c.execute(
                    "UPDATE pairs SET decision=? WHERE id=?",
                    ("moved" if status == "quarantined" else "copied", m["pair_id"]),
                )
                C.set_setting(c, "groups_dirty", 1)
    with C.db() as c:
        c.execute(
            "UPDATE jobs SET status='failed',finished=?,message='Unterbrochen; Journal prüfen' WHERE action IN ('move','restore','export') AND status='running'",
            (C.now(),),
        )


def process_one():
    with C.operation_lock(block=False):
        C.vault.refresh()
        with C.db() as c:
            c.execute("BEGIN IMMEDIATE")
            if C.setting(c, "paused") == "1":
                return False
            j = c.execute(
                "SELECT * FROM jobs WHERE action IN ('move','restore','export') AND status='queued' ORDER BY automatic,id LIMIT 1"
            ).fetchone()
            if j is None:
                return False
            c.execute("UPDATE jobs SET status='running' WHERE id=?", (j["id"],))
        try:
            C.validate_runtime("writer")
            LOG.info("Auftrag #%d · %s", j["id"], j["action"])
            if j["action"] == "export":
                from .transfer import perform

                message = perform(j)
            else:
                message = (move if j["action"] == "move" else restore)(j)
            LOG.info("Auftrag #%d abgeschlossen", j["id"])
            status = "done"
        except Exception as e:  # noqa: BLE001 - mark a failed job before dequeuing the next
            LOG.warning("Auftrag %s abgelehnt (%s)", j["id"], type(e).__name__)
            message = (
                str(e)[:300]
                if type(e) in (ValueError, RuntimeError)
                else type(e).__name__ + " · Journal und Rechte prüfen"
            )
            status = "failed"
        with C.db() as c:
            c.execute(
                "UPDATE jobs SET status=?,message=?,finished=? WHERE id=?",
                (status, message, C.now(), j["id"]),
            )
        return True


def prepare(step=silent):
    C.init_db(step=step)
    if R.enabled():
        step(
            "ÜBERGABE",
            "Zielverzeichnis und Schreibrechte prüfen",
            "Zielordner, Mount und Rechte des Staging-Writers prüfen.",
        )
        with C.db() as c:
            R.check_destination(c, initial=True)
    step(
        "JOURNAL",
        "Vorgänge prüfen und auf freie Verarbeitungssperre warten",
        "Bei aktivem Scan abwarten. Journal, Ordner und Rechte prüfen.",
    )
    while True:
        C.heartbeat("writer")
        try:
            with C.operation_lock(block=False):
                recover()
                if R.enabled():
                    from .transfer import reconcile

                    with C.db() as c:
                        reconcile(c)
            break
        except BlockingIOError:
            time.sleep(3)
    C.heartbeat("writer")


def loop():
    while True:
        C.heartbeat("writer")
        try:
            C.publish_events()
        except (OSError, sqlite3.Error, ValueError) as e:
            LOG.warning("Outbox nicht verfügbar (%s)", type(e).__name__)
        try:
            worked = process_one()
        except BlockingIOError:
            worked = False
        time.sleep(0.2 if worked else 5)
