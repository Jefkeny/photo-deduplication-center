"""Only the offline writer modifies media. Copy all, verify all, then retire sources."""

import contextlib
import hmac
import json
import os
import secrets
import shutil
import time
from pathlib import Path

from . import core as C
from . import groups as G
from . import plans as P
from . import visual
from .atomic import rename_noreplace, verify_at

FLAGS = os.O_DIRECTORY | os.O_NOFOLLOW | os.O_RDONLY


def ready(c):
    cfg = C.layout()
    for key, path in (("quarantine", C.QUARANTINE), ("delivery", C.TARGET)):
        if cfg[key] and C.root_id(path) != cfg[key]["id"]:
            raise ValueError("Identität von Quarantäne oder Übergabeziel prüfen.")
    actual = os.getenv("MAIN_RO", "true") == "false"
    if actual and not C.main_writable(c):
        raise ValueError("Kein bestätigter Moduswechsel.")
    return cfg


def journal_row(c, mid):
    j = c.execute("SELECT * FROM journal WHERE id=? AND status='quarantined'", (mid,)).fetchone()
    if not j:
        raise ValueError("Quarantäne-Eintrag fehlt.")
    if not hmac.compare_digest(
        j["seal"],
        C.sign(
            [
                j[k]
                for k in (
                    "id",
                    "kind",
                    "created",
                    "original",
                    "source",
                    "dest",
                    "parts",
                    "previous",
                )
            ]
        ),
    ):
        raise ValueError("Quarantäne-Eintrag prüfen.")
    return j


@contextlib.contextmanager
def directory(root, rel, create=False):
    fd = os.open(root, FLAGS)
    try:
        dev = os.fstat(fd).st_dev
        for n in C.validate_rel(rel) if rel else ():
            if C.ignored(n) or n.casefold() in C.EXTERNAL:
                raise ValueError("Geschützter Zielpfad.")
            if create:
                try:
                    os.mkdir(n, 0o750, dir_fd=fd)
                    os.fsync(fd)
                except FileExistsError:
                    pass
            new = os.open(n, FLAGS, dir_fd=fd)
            os.close(fd)
            fd = new
            if os.fstat(fd).st_dev != dev:
                raise ValueError("Verschachtelte Einbindung gesperrt.")
        yield fd
    finally:
        os.close(fd)


def split(rel):
    C.validate_rel(rel)
    lib, tail = rel.split("/", 1)
    if lib not in C.layout()["roots"]:
        raise ValueError("Bibliothek fehlt.")
    return lib, tail.rpartition("/")[0]


def names_for(fd, names, choice, mtime):
    # Prevent implicit pairing with a different sidecar already at the destination.
    existing = {G.stem(n) for n in os.listdir(fd)}
    suffix = time.strftime("_%Y%m%d_%H%M%S", time.gmtime(mtime / 1e9))
    for i in range(100000):
        tail = "" if i == 0 else (suffix if choice == "time" else "") + f"_{i:03d}"
        result = []
        for n in names:
            s = G.stem(n)
            if not s or "/" in n or C.ignored(n):
                raise ValueError("Unzulässiger Dateiname.")
            prefix = Path(n).stem
            if n.casefold().endswith(".supplemental-metadata.json"):
                prefix = Path(n[: -len(".supplemental-metadata.json")]).stem
            elif Path(n).suffix.lower() in C.SIDE and Path(prefix).suffix.lower() in G.MEDIA:
                prefix = Path(prefix).stem
            result.append(prefix + tail + n[len(prefix) :])
        if not existing.intersection(G.stem(x) for x in result):
            return result
        if choice not in ("suffix", "time"):
            return None
    raise ValueError("Kein freier Gruppenname.")


def verify_set(fd, parts, names, sig=True):
    for member, name in zip(parts, names, strict=True):
        verify_at(fd, name, member["sha"], tuple(member["sig"]) if sig else None)


def copy_checked(src, dst, name, temp, member):
    with os.fdopen(
        os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=src), "rb"
    ) as fi:
        st = os.fstat(fi.fileno())
        if list(C.signature(st)) != member["sig"] or st.st_nlink != 1:
            raise ValueError("Quelle verändert.")
        out = os.open(temp, os.O_WRONLY | os.O_EXCL | os.O_CREAT | os.O_NOFOLLOW, 0o600, dir_fd=dst)
        with os.fdopen(out, "wb") as fo:
            shutil.copyfileobj(fi, fo, 1024 * 1024)
            fo.flush()
            os.utime(fo.fileno(), ns=(st.st_atime_ns, st.st_mtime_ns))
            os.fsync(fo.fileno())
        verify_at(dst, temp, member["sha"])
        os.fsync(dst)


def witness(c, unit, auto, p):
    r = C.linked(c, unit["src"])
    if not r or P.stamp(r) != unit["finger"] or not P.stable(r, p):
        raise ValueError("Quelle geändert oder Schutzfrist aktiv.")
    if r["error"] or r["restricted"] or r["lib"] in p["readonly"]:
        raise ValueError("Gesperrte Quelldatei.")
    if r["lib"] == "main" and (not C.main_writable(c) or os.getenv("MAIN_RO", "true") != "false"):
        raise ValueError("Main hat Schreibschutz.")
    if "keep" in unit:
        k = C.linked(c, unit["keep"])
        if (
            not k
            or P.stamp(k) != unit["proof"]
            or k["error"]
            or k["restricted"]
            or k["path"] == r["path"]
            or not P.stable(k, p)
        ):
            raise ValueError("Referenz nicht mehr geeignet.")
        if C.protected(c, r):
            raise ValueError("Datei ist geschützt.")
        if auto:
            if k["lib"] != "main" or r["lib"] not in p["secondary"]:
                raise ValueError("Automatik nicht freigegeben.")
            if r["bundle"] != k["bundle"] and not P.variants(r, k, p):
                raise ValueError("Gruppe nicht vollständig identisch.")
        lib, folder = split(k["path"])
        parts = json.loads(k["parts"])
        names = [m["name"] for m in parts]
        G.current(C.PHOTOS / lib / folder, names)
        with directory(C.PHOTOS / lib, folder) as fd:
            verify_set(fd, parts, names)
    return r


def record(c, kind, original, folder, dest, members, previous=""):
    mid = secrets.token_hex(16)
    fields = [mid, kind, C.now(), original, folder, dest, C.canonical(members), previous]
    c.execute(
        "INSERT INTO journal VALUES(?,?,?,'preparing',?,?,?,?,?,?)", (*fields, C.sign(fields))
    )
    c.commit()
    return mid


def stage(c, mid, state):
    c.execute("UPDATE journal SET status=? WHERE id=?", (state, mid))
    c.commit()


def check_destination(root, folder, fd):
    if C.root_id(root / folder) != [os.fstat(fd).st_dev, os.fstat(fd).st_ino]:
        raise ValueError("Ordner seit der Freigabe verändert.")


def execute_one(c, kind, unit, p):
    C.guard(c)
    cfg = ready(c)
    previous = ""
    if kind in ("restore", "purge"):
        old = journal_row(c, unit["src"])
        previous = old["id"]
        original = old["original"]
        lib, sub = split(original)
        if not cfg["quarantine"]:
            raise ValueError("Keine Quarantäne.")
        a = C.QUARANTINE
        srcdir = old["dest"]
        parts = json.loads(old["parts"])
        source = [x["dst"] for x in parts]
        names = [x["name"] for x in parts]
        if kind == "purge":
            if not p["retention"] or C.now() - old["created"] < p["retention"] * 86400:
                raise ValueError("Aufbewahrung aktiv.")
            if C.setting(c, "purge_consent") != C.sign(["purge", p["retention"], cfg["revision"]]):
                raise ValueError("Keine Löschfreigabe.")
            G.current(a / srcdir, source)
            with directory(a, srcdir) as src:
                verify_set(src, parts, source, False)
                stage(c, previous, "purging")
                for i, n in enumerate(source):
                    C.guard(c)
                    verify_at(src, n, parts[i]["sha"])
                    os.unlink(n, dir_fd=src)
                os.fsync(src)
            stage(c, previous, "purged")
            return True
        if (
            lib in p["readonly"]
            or lib == "main"
            and (not C.main_writable(c) or os.getenv("MAIN_RO", "true") != "false")
        ):
            raise ValueError("Bibliothek ist schreibgeschützt.")
        b = C.PHOTOS / lib
        dstdir = unit["folder"] if unit["choice"] == "folder" else sub
        choice = unit["choice"]
    else:
        row = witness(c, unit, kind == "auto", p)
        original = row["path"]
        lib, sub = split(original)
        a = C.PHOTOS / lib
        srcdir = sub
        parts = json.loads(row["parts"])
        source = names = [m["name"] for m in parts]
        if kind == "export":
            if lib == "main" or "main" in p["readonly"] or not cfg["delivery"]:
                raise ValueError("Kein zulässiges Übergabeziel.")
            b = C.TARGET
            choice = p["collision"]
            dstdir = "/".join(filter(None, [lib if choice == "origin" else "", sub]))
        elif kind in ("move", "auto") and cfg["quarantine"]:
            b = C.QUARANTINE
            choice = "suffix"
            dstdir = "/".join(filter(None, [lib, sub]))
        else:
            raise ValueError("Quarantäne oder Auftrag ungültig.")
    if shutil.disk_usage(b).free < unit["size"] + 512 * 1024**2:
        raise ValueError("Zu wenig Speicher.")
    G.current(a / srcdir, source)
    with directory(a, srcdir) as src, directory(b, dstdir, True) as dst:
        if os.path.samestat(os.fstat(src), os.fstat(dst)):
            raise ValueError("Ziel entspricht Quelle.")
        target = names_for(dst, names, choice, parts[0]["sig"][1])
        if not target:
            C.event(c, "Namenskonflikt · Gruppe übersprungen · " + original)
            return False
        for m, n, t in zip(parts, source, target, strict=True):
            if kind == "restore":
                m["sig"] = list(verify_at(src, n, m["sha"]))
            m["dst"] = t
        verify_set(src, parts, source)
        mid = record(c, kind, original, srcdir, dstdir, parts, previous)
        temps = [".pdc-" + mid + "-" + str(i) for i in range(len(parts))]
        for part, n, tmp in zip(parts, source, temps, strict=True):
            copy_checked(src, dst, n, tmp, part)
        stage(c, mid, "copied")
        C.guard(c)
        ready(c)
        check_destination(b, dstdir, dst)
        for t, tmp in zip(target, temps, strict=True):
            rename_noreplace(dst, tmp, dst, t)
        verify_set(dst, parts, target, False)
        G.current(b / dstdir, target)
        check_destination(a, srcdir, src)
        check_destination(b, dstdir, dst)
        G.current(a / srcdir, source)
        verify_set(src, parts, source)
        if kind not in ("restore", "export"):
            witness(c, unit, kind == "auto", p)
        stage(c, mid, "published")
        C.guard(c)
        ready(c)
        # All copies exist, are fsynced and verified before retiring a single source.
        held = []
        try:
            for n, tmp in zip(source, temps, strict=True):
                rename_noreplace(src, n, src, tmp)
                held.append((n, tmp))
            verify_set(src, parts, temps, False)
            check_destination(b, dstdir, dst)
            verify_set(dst, parts, target, False)
            G.current(b / dstdir, target)
            C.guard(c)
        except BaseException:
            for n, tmp in reversed(held):
                try:
                    rename_noreplace(src, tmp, src, n)
                except OSError:
                    pass
            raise
        stage(c, mid, "retiring")
        for tmp, m in zip(temps, parts, strict=True):
            verify_at(src, tmp, m["sha"])
            os.unlink(tmp, dir_fd=src)
        os.fsync(src)
        if kind == "restore":
            c.execute("UPDATE journal SET status='restored' WHERE id=?", (previous,))
            dest = "/".join(filter(None, [lib, dstdir, target[0]]))
            digest = C.bundle_id((t, m["sha"]) for t, m in zip(target, parts))
            identity = C.fingerprint(
                [
                    lib,
                    sorted(
                        (os.stat(t, dir_fd=dst, follow_symlinks=False).st_ino, m["sha"])
                        for t, m in zip(target, parts)
                    ),
                ]
            )
            c.execute(
                "INSERT OR REPLACE INTO protected VALUES (?,?,?,?)",
                (dest, digest, identity, "Wiederhergestellt"),
            )
            state = "restored"
        else:
            c.execute("UPDATE files SET present=0 WHERE path=?", (original,))
            visual.changed(c, original)
            if not c.execute(
                "SELECT 1 FROM files WHERE lib=? AND present=1 LIMIT 1", (lib,)
            ).fetchone():
                C.set_setting(c, "emptied/" + lib, 1)
            state = "transferred" if kind == "export" else "quarantined"
            if kind == "export" and C.protected(c, row):
                path = "/".join(
                    filter(
                        None,
                        [
                            "main",
                            Path(cfg["delivery"]["path"])
                            .relative_to(cfg["roots"]["main"]["path"])
                            .as_posix(),
                            dstdir,
                            target[0],
                        ],
                    )
                )
                c.execute(
                    "INSERT OR REPLACE INTO protected VALUES(?,?,?,?)",
                    (path, row["bundle"], "", "Übernommen"),
                )
        stage(c, mid, state)
        return True


def execute(c, key):
    C.guard(c)
    ready(c)
    r, units = P.read(c, key)
    if r["status"] != "queued":
        raise ValueError("Auftrag nicht freigegeben.")
    p = C.policy(c)
    if sum(u["size"] for u in units) != r["total"]:
        raise ValueError("Mengenabweichung.")
    if r["kind"] in ("move", "restore", "export") or (
        r["kind"] == "auto" and (p["simulate"] or r["total"] > p["gb"] * 10**9)
    ):
        ok = C.setting(c, "approved/" + key)
        if ok != C.sign(["approve", key, r["seal"]]):
            raise ValueError("Persönliche Freigabe fehlt oder ist veraltet.")
    if r["kind"] != "purge":
        base = C.TARGET if r["kind"] == "export" else C.QUARANTINE
        if r["kind"] == "restore":
            base = C.PHOTOS / journal_row(c, units[0]["src"])["original"].split("/")[0]
        if shutil.disk_usage(base).free < r["total"] + 512 * 1024**2:
            raise ValueError("Zu wenig Speicher für den gesamten Auftrag.")
    count = 0
    for u in units:
        C.heartbeat("writer")
        count += int(execute_one(c, r["kind"], u, p))
    topic = {"auto": "move", "move": "move", "export": "export"}.get(r["kind"])
    C.event(
        c,
        f"Auftrag {r['kind']} · {count} Gruppen ausgeführt, {len(units) - count} übersprungen.",
        topic,
        count,
    )
    c.execute("UPDATE plans SET status='done' WHERE id=?", (key,))
    C.set_setting(c, "scan", 1)
    C.set_setting(c, "verified", "")
    return count


def recover(c):
    interrupted = c.execute(
        "SELECT 1 FROM journal WHERE status IN ('preparing','copied','published','retiring','purging') LIMIT 1"
    ).fetchone()
    if interrupted or c.execute("SELECT 1 FROM tasks WHERE status='running'").fetchone():
        C.set_setting(c, "attention", "Unterbrechung. Originale, Kopien und Journal prüfen.")
        c.execute("UPDATE tasks SET status='interrupted' WHERE status='running'")
        C.set_setting(c, "verified", "")
        C.event(c, "Unterbrechung erkannt. Keine automatische Löschung.", "error")


def run_next():
    with C.operation_lock(False), C.db() as c:
        r = c.execute(
            "SELECT id,plan FROM tasks WHERE status='queued' ORDER BY id LIMIT 1"
        ).fetchone()
        if not r:
            return
        c.execute("UPDATE tasks SET status='running' WHERE id=?", (r["id"],))
        c.commit()
        try:
            execute(c, r["plan"])
            c.execute("UPDATE tasks SET status='done' WHERE id=?", (r["id"],))
        except Exception as exc:  # noqa: BLE001 - role boundary, do not leak paths or access data
            c.rollback()
            msg = str(exc) if isinstance(exc, ValueError) else type(exc).__name__
            c.execute("UPDATE tasks SET status='stopped',reason=? WHERE id=?", (msg, r["id"]))
            c.execute("UPDATE plans SET status='stopped' WHERE id=?", (r["plan"],))
            C.set_setting(c, "verified", "")
            C.set_setting(c, "scan", 1)
            if not C.setting(c, "missing"):
                C.set_setting(c, "attention", "Technischer Stopp. Journal und Pfade prüfen.")
            C.event(c, "Schreibstopp · " + msg, "error")
