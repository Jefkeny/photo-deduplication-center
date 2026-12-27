"""Local photo inventory, shared configuration and safety helpers."""

import contextlib
import fcntl
import hashlib
import hmac
import json
import logging
import os
import re
import secrets
import sqlite3
import stat
import time
from pathlib import Path, PurePosixPath

from . import vault
from .startup import SettingError, silent

LOG = logging.getLogger("pdc")
PHOTOS = Path(os.getenv("PHOTO_ROOT", "/photos"))
QUARANTINE = Path(os.getenv("QUARANTINE_ROOT", "/quarantine"))
DATA = Path(os.getenv("DATA_ROOT", "/data"))
DB = DATA / "inventory.sqlite3"
IMAGE_EXT = {
    ".jpg",
    ".jpeg",
    ".png",
    ".webp",
    ".heic",
    ".heif",
    ".avif",
    ".tif",
    ".tiff",
    ".bmp",
    ".gif",
}
RAW_EXT = {".dng", ".cr2", ".cr3", ".nef", ".nrw", ".arw", ".raf", ".orf", ".rw2", ".pef", ".srw"}
MOVE_EXT = {
    ".jpg",
    ".jpeg",
    ".png",
    ".webp",
    ".heic",
    ".heif",
    ".avif",
    ".tif",
    ".tiff",
    ".bmp",
    ".gif",
}
AUTO_EXT = {".jpg", ".jpeg", ".png"}
SKIP = {"@eadir", "@database", "@tmp", "@sharebin", "#recycle", "#snapshot", ".snapshot"}


def now():
    return int(time.time())


def flag(name, default="false"):
    value = vault.value(name, default).strip().lower()
    if value not in ("true", "1", "yes", "false", "0", "no"):
        raise SettingError(f"{name} muss true oder false sein.")
    return value in ("true", "1", "yes")


def integer(name, default, low, high):
    try:
        n = int(vault.value(name, str(default)))
    except ValueError:
        raise SettingError(f"{name} erfordert eine ganze Zahl von {low} bis {high}.") from None
    if not low <= n <= high:
        raise SettingError(f"{name} muss zwischen {low} und {high} liegen.")
    return n


def hover_zoom():
    try:
        zoom = float(vault.value("HOVER_ZOOM", "1.6").strip().replace(",", "."))
        if 1 <= zoom <= 3:
            return round(zoom, 2)
    except ValueError:
        pass
    raise SettingError("HOVER_ZOOM muss zwischen 1 und 3 liegen. 1 schaltet den Zoom aus.")


def prefixes(name):
    result = []
    for value in vault.value(name, "").split(";"):
        value = value.strip().rstrip("/")
        if not value:
            continue
        if any(ch in value for ch in "*?[]"):
            raise ValueError(f"{name} enthält Platzhalter")
        # No wildcard or entire root permission by accident.
        validate_rel(value)
        result.append(value)
    return result


def below(rel, dirs):
    return any(rel == x or rel.startswith(x + "/") for x in dirs)


def validate_rel(rel):
    if not isinstance(rel, str) or not rel or "\x00" in rel or rel.startswith("/"):
        raise ValueError("Ungültiger relativer Pfad")
    parts = rel.split("/")
    if any(p in ("", ".", "..") or p.startswith(".") or p.lower() in SKIP for p in parts):
        raise ValueError("Geschützter oder ungültiger Pfad")
    return parts


def safe_path(root, rel, missing=False):
    parts = validate_rel(rel)
    root = root.resolve(strict=True)
    p = root
    for i, part in enumerate(parts):
        p = p / part
        try:
            s = p.lstat()
        except FileNotFoundError:
            if missing and i == len(parts) - 1:
                return p
            raise
        if stat.S_ISLNK(s.st_mode):
            raise ValueError("Symlink nicht erlaubt")
        if i < len(parts) - 1 and not stat.S_ISDIR(s.st_mode):
            raise ValueError("Kein Verzeichnis")
    return p


def signature(s):
    return (s.st_size, s.st_mtime_ns, s.st_ctime_ns, s.st_ino)


def file_stat(p):
    s = p.lstat()
    if not stat.S_ISREG(s.st_mode):
        raise ValueError("Keine reguläre Datei")
    return s


def sha_file(p):
    before = file_stat(p)
    fd = os.open(p, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as f:
        if signature(os.fstat(f.fileno())) != signature(before):
            raise ValueError("Datei geändert")
        h = hashlib.file_digest(f, "sha256").hexdigest()
        if signature(os.fstat(f.fileno())) != signature(before):
            raise ValueError("Datei geändert")
    if signature(file_stat(p)) != signature(before):
        raise ValueError("Datei geändert")
    return h, signature(before)


def row_sig(r):
    return tuple(r[k] for k in ("size", "mtime", "ctime", "inode"))


def journal_mode(version):
    # Avoid concurrent WAL reset on SQLite branches without a known fix.
    return (
        "WAL"
        if (
            version >= (3, 51, 3)
            or (
                (version[:2] == (3, 50) and version[2] >= 7)
                or (version[:2] == (3, 44) and version[2] >= 6)
            )
        )
        else "PERSIST"
    )


def init_db(*, step=silent):
    step(
        "DB-SPERRE",
        "Auf exklusive Schemasperre warten",
        "DATA_DIR, Rechte und parallele Starts prüfen.",
    )
    DATA.mkdir(parents=True, exist_ok=True)
    with (DATA / "schema.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        step(
            "DB-SCHEMA",
            f"SQLite öffnen und Schema {SCHEMA_VERSION} prüfen",
            "Version, freien Speicher und Schreibrechte der Indexdatenbank prüfen.",
        )
        with contextlib.closing(sqlite3.connect(DB, timeout=60)) as c:
            _initialize(c, step=step)


def _initialize(c, *, step=silent):
    if c.execute("PRAGMA user_version").fetchone()[0] > SCHEMA_VERSION:
        raise RuntimeError("Datenbank neuer als Anwendung")
    c.execute("PRAGMA trusted_schema=OFF")
    desired = journal_mode(sqlite3.sqlite_version_info)
    if c.execute("PRAGMA journal_mode=" + desired).fetchone()[0].upper() != desired:
        raise RuntimeError("SQLite-Journalmodus nicht verfügbar")
    c.executescript("""
    CREATE TABLE IF NOT EXISTS files (
      path TEXT PRIMARY KEY, size INTEGER NOT NULL, mtime INTEGER NOT NULL,
      ctime INTEGER NOT NULL, inode INTEGER NOT NULL, sha TEXT NOT NULL,
      phash TEXT, width INTEGER, height INTEGER, sharp REAL, quality REAL, exif INTEGER,
      analysis TEXT, error TEXT, seen TEXT NOT NULL, present INTEGER DEFAULT 1);
    CREATE INDEX IF NOT EXISTS file_sha ON files(present,sha);
    CREATE TABLE IF NOT EXISTS pairs (
      id TEXT PRIMARY KEY, kind TEXT NOT NULL, a TEXT NOT NULL, b TEXT NOT NULL,
      sha_a TEXT NOT NULL, sha_b TEXT NOT NULL, distance INTEGER, active INTEGER DEFAULT 1,
      decision TEXT DEFAULT 'open', created INTEGER NOT NULL);
    CREATE INDEX IF NOT EXISTS pair_list ON pairs(active,decision,kind);
    CREATE TABLE IF NOT EXISTS jobs (
      id INTEGER PRIMARY KEY, action TEXT NOT NULL, target TEXT NOT NULL, choice TEXT NOT NULL DEFAULT '',
      automatic INTEGER DEFAULT 0, status TEXT DEFAULT 'queued', message TEXT DEFAULT '', created INTEGER, finished INTEGER);
    CREATE UNIQUE INDEX IF NOT EXISTS job_unique ON jobs(action,target) WHERE status IN ('queued','running');
    CREATE TABLE IF NOT EXISTS moves (
      id TEXT PRIMARY KEY, pair_id TEXT NOT NULL, original TEXT NOT NULL, stored TEXT NOT NULL UNIQUE,
      keeper TEXT NOT NULL, sha TEXT NOT NULL, size INTEGER NOT NULL, status TEXT NOT NULL,
      created INTEGER NOT NULL, updated INTEGER NOT NULL, note TEXT DEFAULT '');
    CREATE INDEX IF NOT EXISTS move_status ON moves(status,created);
    CREATE TABLE IF NOT EXISTS runs (
      id TEXT PRIMARY KEY, mode TEXT, started INTEGER, finished INTEGER, status TEXT, summary TEXT DEFAULT '');
    CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS events (id INTEGER PRIMARY KEY AUTOINCREMENT, created INTEGER, message TEXT, sent INTEGER DEFAULT 0);
    """)
    c.execute("BEGIN IMMEDIATE")
    try:
        migrate(c)
        if PHOTOS.is_dir():
            step(
                "BIBLIOTHEK",
                "Identität und Betriebsart der Bibliothek abgleichen",
                "LIBRARY_ID, LIBRARY_MODE, Foto- und Quarantäne-Mount mit dem bisherigen Index abgleichen.",
            )
            bind_library(c)
        step(
            "DB-TEST",
            "SQLite-Integrität mit quick_check prüfen und Transaktion abschließen",
            "Index und Datenträger prüfen. Vor einer Wiederherstellung den Datenstand sichern.",
        )
        if c.execute("PRAGMA quick_check").fetchone()[0] != "ok":
            raise RuntimeError("SQLite Integritätsfehler")
        c.commit()
    except BaseException:
        c.rollback()
        raise


def connect():
    c = sqlite3.connect(DB, timeout=60)
    c.row_factory = sqlite3.Row
    c.execute("PRAGMA busy_timeout=60000")
    c.execute("PRAGMA trusted_schema=OFF")
    if journal_mode(sqlite3.sqlite_version_info) == "PERSIST":
        c.execute("PRAGMA journal_mode=PERSIST")
    c.execute("PRAGMA synchronous=FULL")
    c.execute("PRAGMA cache_size=-16384")
    return c


@contextlib.contextmanager
def db():
    c = connect()
    try:
        yield c
        c.commit()
    except BaseException:
        c.rollback()
        raise
    finally:
        c.close()


@contextlib.contextmanager
def operation_lock(block=True):
    with (DATA / "operation.lock").open("a") as f:
        fcntl.flock(f, fcntl.LOCK_EX | (0 if block else fcntl.LOCK_NB))
        try:
            yield
        finally:
            fcntl.flock(f, fcntl.LOCK_UN)


def event(c, message):
    c.execute(
        "INSERT INTO events(created,message,sent) VALUES (?,?,?)",
        (now(), message, 0 if flag("NOTIFY_ENABLED") else 2),
    )
    c.execute(
        "DELETE FROM events WHERE id IN (SELECT id FROM events ORDER BY id DESC LIMIT -1 OFFSET 10000)"
    )


def enqueue(c, action, target, choice="", automatic=False):
    if action not in ("scan", "move", "restore"):
        raise ValueError("Unbekannter Auftrag")
    cur = c.execute(
        "INSERT OR IGNORE INTO jobs(action,target,choice,automatic,created) VALUES (?,?,?,?,?)",
        (action, target, choice, int(automatic), now()),
    )
    if cur.rowcount != 1:
        return False
    if action != "scan":
        job = c.execute("SELECT * FROM jobs WHERE id=?", (cur.lastrowid,)).fetchone()
        c.execute("UPDATE jobs SET authorization=? WHERE id=?", (job_signature(c, job), job["id"]))
    return True


def job_secret():
    key = secret("JOB_SECRET")
    if len(key) < 32 or key.startswith("CHANGE_ME"):
        raise SettingError(
            "Eigenes JOB_SECRET mit mindestens 32 Zeichen erforderlich. Platzhalter ersetzen."
        )
    return key.encode()


def intent(c, action, target, choice):
    if action == "move":
        data = c.execute(
            """SELECT p.kind,p.a,p.b,p.sha_a,p.sha_b,p.decision,
          a.size,a.mtime,a.ctime,a.inode,b.size,b.mtime,b.ctime,b.inode"""
            + valid_pairs_sql()
            + " AND p.id=?",
            (target,),
        ).fetchone()
    elif action == "restore":
        data = c.execute(
            "SELECT id,original,stored,holding,sha,keeper,mode,status,size,updated FROM moves WHERE id=?",
            (target,),
        ).fetchone()
    else:
        raise ValueError("Schreibauftrag unbekannt")
    if not data:
        raise ValueError("Auswahl nicht mehr verfügbar")
    scan = c.execute("SELECT id FROM runs ORDER BY started DESC,rowid DESC LIMIT 1").fetchone()
    policy = [
        vault.value(k, "")
        for k in (
            "LIBRARY_MODE",
            "LIBRARY_ID",
            "STAGING_ACK",
            "STAGING_DIRS",
            "AUTO_DIRS",
            "AUTO_SAME_FOLDER_ONLY",
            "AUTO_MAX_PER_SCAN",
            "PROTECTED_DIRS",
            "PREFERRED_DIRS",
            "AUTO_QUARANTINE",
            "WRITE_ENABLED",
            "PHOTO_HOST",
            "QUARANTINE_HOST",
        )
    ]
    return [
        action,
        target,
        choice,
        setting(c, "library_identity"),
        scan[0] if scan else "",
        policy,
        list(data),
    ]


def sign(data):
    return hmac.digest(
        job_secret(), json.dumps(data, ensure_ascii=True, separators=(",", ":")).encode(), "sha256"
    ).hex()


def job_signature(c, job):
    return sign(
        [
            "job-v1",
            job["id"],
            job["created"],
            job["automatic"],
            intent(c, job["action"], job["target"], job["choice"]),
        ]
    )


def verify_job(c, job):
    if not 0 <= now() - job["created"] <= integer("JOB_TTL_HOURS", 24, 1, 168) * 3600:
        raise ValueError("Auftrag abgelaufen")
    if not hmac.compare_digest(job_signature(c, job), job["authorization"] or ""):
        raise ValueError("Auftrag verändert oder veraltet")


def confirmation(c, action, target, choice, token=None):
    signature = sign(["confirm-v1", intent(c, action, target, choice)])
    timestamp = now()
    if token is None:
        token = secrets.token_urlsafe(32)
        c.execute("DELETE FROM confirmations WHERE expires<?", (timestamp,))
        c.execute(
            "DELETE FROM confirmations WHERE token IN (SELECT token FROM confirmations ORDER BY rowid DESC LIMIT -1 OFFSET 255)"
        )
        c.execute(
            "INSERT INTO confirmations VALUES(?,?,?)",
            (hashlib.sha256(token.encode()).hexdigest(), signature, timestamp + 300),
        )
        return token
    digest = hashlib.sha256(token.encode()).hexdigest()
    if (
        c.execute(
            "DELETE FROM confirmations WHERE token=? AND signature=? AND expires BETWEEN ? AND ?",
            (digest, signature, timestamp, timestamp + 300),
        ).rowcount
        != 1
    ):
        raise ValueError("Bestätigung ungültig oder abgelaufen. Bitte erneut prüfen.")


def setting(c, key, default=""):
    r = c.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
    return r[0] if r else default


def set_setting(c, key, value):
    c.execute(
        "INSERT INTO settings VALUES (?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
        (key, str(value)),
    )


def pair_id(kind, a, b):
    return hashlib.sha256(
        json.dumps([kind, a["path"], a["sha"], b["path"], b["sha"]], ensure_ascii=True).encode()
    ).hexdigest()


def auto_allowed(drop, keep):
    return (
        Path(keep).suffix.lower() in AUTO_EXT
        and staging_enabled()
        and flag("WRITE_ENABLED")
        and flag("AUTO_QUARANTINE")
        and below(drop, prefixes("AUTO_DIRS"))
        and below(drop, prefixes("STAGING_DIRS"))
        and not below(drop, prefixes("PROTECTED_DIRS"))
        and Path(drop).suffix.lower() in AUTO_EXT
        and (
            not flag("AUTO_SAME_FOLDER_ONLY", "true")
            or PurePosixPath(drop).parent == PurePosixPath(keep).parent
        )
    )


def retained(c, path, sha):
    # Keeping both files remains meaningful when a new representative is chosen.
    return any(
        c.execute(
            "SELECT 1 FROM pairs WHERE "
            + side
            + "=? AND sha_"
            + side
            + "=? AND decision IN ('ignored','restored') LIMIT 1",
            (path, sha),
        ).fetchone()
        for side in ("a", "b")
    )


def priority(r):
    # Prefer protected and original folders, then deterministic lexical path.
    p = r["path"]
    return (
        not below(p, prefixes("PROTECTED_DIRS")),
        not below(p, prefixes("PREFERRED_DIRS")),
        below(p, prefixes("AUTO_DIRS")),
        p.casefold(),
        p,
    )


def valid_pairs_sql():
    return """ FROM pairs p JOIN files a ON a.path=p.a AND a.sha=p.sha_a AND a.present=1
      JOIN files b ON b.path=p.b AND b.sha=p.sha_b AND b.present=1
      WHERE p.active=1 AND p.decision='open' """


def sidecar_index(directory):
    # Any RAW/video/metadata companion in the folder blocks staging moves, even when differently named.
    import collections

    names = []
    stems = collections.Counter()
    special = False
    related = RAW_EXT | {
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
        ".heic",
        ".heif",
    }
    for q in directory.iterdir():
        if not q.is_symlink() and q.is_dir():
            continue
        names.append(q.name.casefold())
        stems[q.stem.casefold()] += 1
        if q.suffix.lower() in related or q.is_symlink():
            special = True
    return special, stems, set(names)


def sidecar(p, index=None):
    special, stems, names = index if index is not None else sidecar_index(p.parent)
    if special or stems[p.stem.casefold()] > 1:
        return True
    # Multi-extension sidecars, e.g. a.jpg.xmp (known suffixes handled above).
    return any(n != p.name.casefold() and n.startswith(p.name.casefold() + ".") for n in names)


SCHEMA_VERSION = 4


def migrate(c):
    version = c.execute("PRAGMA user_version").fetchone()[0]
    if version > SCHEMA_VERSION:
        raise RuntimeError("Datenbank neuer als Anwendung; Rollback nur mit Backup")
    cols = {r[1] for r in c.execute("PRAGMA table_info(files)")}
    for name, typ in [("color", "BLOB"), ("embedding", "BLOB"), ("retry_at", "INTEGER DEFAULT 0")]:
        if name not in cols:
            c.execute(f"ALTER TABLE files ADD COLUMN {name} {typ}")
    cols = {r[1] for r in c.execute("PRAGMA table_info(pairs)")}
    for name, typ in [("color_distance", "REAL"), ("ml_similarity", "REAL")]:
        if name not in cols:
            c.execute(f"ALTER TABLE pairs ADD COLUMN {name} {typ}")
    cols = {r[1] for r in c.execute("PRAGMA table_info(moves)")}
    for name, typ in [("holding", "TEXT"), ("mode", "TEXT DEFAULT 'legacy'")]:
        if name not in cols:
            c.execute(f"ALTER TABLE moves ADD COLUMN {name} {typ}")
    c.execute(
        "CREATE TABLE IF NOT EXISTS bands (path TEXT, band INTEGER, value INTEGER, PRIMARY KEY(path,band))"
    )
    c.execute("CREATE INDEX IF NOT EXISTS bands_lookup ON bands(band,value,path)")
    c.execute(
        "CREATE TABLE IF NOT EXISTS groups (kind TEXT, group_id TEXT, path TEXT, PRIMARY KEY(kind,group_id,path))"
    )
    c.execute("CREATE INDEX IF NOT EXISTS group_path ON groups(path)")
    c.execute("CREATE INDEX IF NOT EXISTS pair_a ON pairs(a,active)")
    c.execute("CREATE INDEX IF NOT EXISTS pair_b ON pairs(b,active)")
    c.execute("CREATE INDEX IF NOT EXISTS file_seen ON files(seen)")
    c.execute("CREATE INDEX IF NOT EXISTS moves_original ON moves(original)")
    c.execute("CREATE INDEX IF NOT EXISTS moves_keeper ON moves(keeper)")
    c.execute("CREATE INDEX IF NOT EXISTS moves_pair ON moves(pair_id)")
    if "authorization" not in {r[1] for r in c.execute("PRAGMA table_info(jobs)")}:
        c.execute("ALTER TABLE jobs ADD COLUMN authorization TEXT")
    c.execute(
        "CREATE TABLE IF NOT EXISTS confirmations (token TEXT PRIMARY KEY,signature TEXT NOT NULL,expires INTEGER NOT NULL)"
    )
    c.execute(
        "CREATE TABLE IF NOT EXISTS visual_queue (seq INTEGER PRIMARY KEY AUTOINCREMENT,path TEXT UNIQUE NOT NULL,cursor INTEGER DEFAULT 0,done INTEGER DEFAULT 0)"
    )
    c.execute("CREATE INDEX IF NOT EXISTS queue_pending ON visual_queue(done,seq)")
    c.execute("CREATE INDEX IF NOT EXISTS pair_page ON pairs(active,decision,kind,distance,id)")
    c.execute("CREATE INDEX IF NOT EXISTS job_target ON jobs(target,status)")
    c.execute("CREATE INDEX IF NOT EXISTS jobs_waiting ON jobs(action,status,id)")
    c.execute("CREATE INDEX IF NOT EXISTS unread_events ON events(sent,id)")
    c.execute(
        "CREATE INDEX IF NOT EXISTS file_reps ON files(present,sha,path) WHERE phash IS NOT NULL AND color IS NOT NULL"
    )
    c.execute("""CREATE TABLE IF NOT EXISTS transfers (
        job_id INTEGER NOT NULL, path TEXT NOT NULL, sha TEXT NOT NULL, slot TEXT NOT NULL,
        state TEXT NOT NULL, updated INTEGER NOT NULL, PRIMARY KEY(job_id,path))""")
    c.execute("CREATE INDEX IF NOT EXISTS transfer_state ON transfers(state,job_id)")
    if version < 4:
        c.execute(
            "UPDATE jobs SET status='cancelled',finished=?,message='Neue Bestätigung erforderlich' WHERE action IN ('move','restore','export') AND status IN ('queued','running')",
            (now(),),
        )
        c.execute("DELETE FROM confirmations")
    if version < 3:
        c.execute(
            "UPDATE jobs SET status='cancelled',finished=?,message='Neue Bestätigung erforderlich' WHERE action IN ('move','restore') AND status IN ('queued','running')",
            (now(),),
        )
        c.execute("UPDATE events SET sent=2 WHERE sent=0")
        set_setting(c, "visual_complete", 0)
        set_setting(c, "exact_dirty", 1)
        set_setting(c, "visual_dirty", 1)
        set_setting(c, "visual_config", "")
    if version < 2:
        c.execute("UPDATE pairs SET active=0 WHERE kind<>'exact'")
        c.execute(
            "UPDATE jobs SET status='cancelled',message='Erneute Freigabe erforderlich' WHERE action IN ('move','restore') AND status IN ('queued','running')"
        )
        c.execute("DELETE FROM settings WHERE key='last_scheduled_day'")
    c.execute(f"PRAGMA user_version={SCHEMA_VERSION}")


def bind_library(c):
    # Mount device/inode changes after a remount may require explicit administrator rebind.
    s = PHOTOS.stat()
    identity = json.dumps([os.getenv("LIBRARY_ID", "default"), s.st_dev, s.st_ino])
    old = setting(c, "library_identity")
    if old and old != identity:
        raise RuntimeError(
            "Bibliotheksidentität geändert; eigene Datenbank verwenden oder kontrolliert neu binden"
        )
    if not old:
        set_setting(c, "library_identity", identity)

    mode = os.getenv("LIBRARY_MODE", "managed")
    bound = setting(c, "library_mode")
    if bound and bound != mode:
        raise RuntimeError("Andere Betriebsart. Separate Datenbank erforderlich.")
    if not bound:
        if c.execute(
            "SELECT 1 FROM moves WHERE mode IN ('staging','managed') AND mode<>? LIMIT 1", (mode,)
        ).fetchone():
            raise RuntimeError("Abweichender Modus im Journal")
        set_setting(c, "library_mode", mode)
    if QUARANTINE.is_dir():
        q = QUARANTINE.stat()
        key = json.dumps([q.st_dev, q.st_ino])
        if setting(c, "quarantine_identity", key) != key:
            raise RuntimeError("Anderer Quarantäneordner")
        if not setting(c, "quarantine_identity"):
            set_setting(c, "quarantine_identity", key)


def validate_hosts(role):
    paths = []
    for key in ("PHOTO_HOST", "DATA_HOST", "QUARANTINE_HOST", "OUTBOX_HOST"):
        name = os.environ[key]
        path = PurePosixPath(name)
        if (
            not name.startswith("/")
            or name.startswith("//")
            or not path.name
            or ".." in path.parts
            or str(path) != name
        ):
            raise RuntimeError("Absolute, normalisierte Verzeichnisse erforderlich")
        if any(path == other or path in other.parents or other in path.parents for other in paths):
            raise RuntimeError("Verzeichnisse überlappen")
        paths.append(path)
    if staging_enabled() and (
        str(paths[0]) != os.getenv("STAGING_HOST")
        or any(part.casefold() in ("photo", "photos", "home", "homes") for part in paths[0].parts)
    ):
        raise RuntimeError("Isolierter Staging-Pfad stimmt nicht oder ist geschützt")
    wants_write = role == "writer" and staging_enabled()
    readonly = bool(os.statvfs(PHOTOS).f_flag & os.ST_RDONLY)
    if readonly == wants_write:
        if wants_write:
            raise SettingError(
                "Der Staging-Writer braucht compose.staging.yml. Mit scripts/start-staging.sh starten."
            )
        raise RuntimeError("Fotomount entspricht nicht der Betriebsart")


def validate_runtime(role=None, *, step=silent):
    step("RECHTE", "Benutzer- und Gruppenkennung prüfen", "PUID und PGID müssen ungleich 0 sein.")
    if os.getuid() == 0 or os.getgid() == 0:
        raise RuntimeError("Root UID/GID nicht zulässig")
    if role == "notify":
        return
    if role and flag("CHECK_MOUNTS"):
        step(
            "MOUNTS",
            "Hostpfade und Schreibschutz der Fotoquelle prüfen",
            "Getrennte absolute Verzeichnisse und schreibgeschützten Fotomount prüfen.",
        )
        validate_hosts(role)
        step(
            "FOTOS",
            "Lesezugriff auf die Fotoquelle prüfen",
            "PHOTO_DIR und Lese- und Durchsuchungsrechte des Dienstbenutzers prüfen.",
        )
        if not PHOTOS.is_dir() or not os.access(PHOTOS, os.R_OK | os.X_OK):
            raise RuntimeError("Fotoverzeichnis nicht lesbar")
        if role in ("writer", "init-web"):
            step(
                "QUARANTÄNE",
                "Quarantäneverzeichnis prüfen",
                "QUARANTINE_DIR, Einbindung und Berechtigungen prüfen.",
            )
            if not QUARANTINE.is_dir():
                raise RuntimeError("Quarantäne fehlt")
        step(
            "DATEN",
            "Schreibzugriff auf das Datenverzeichnis prüfen",
            "DATA_DIR und Schreibrechte des Dienstbenutzers prüfen.",
        )
        if not DATA.is_dir() or not os.access(DATA, os.W_OK | os.X_OK):
            raise RuntimeError("Persistentes Datenverzeichnis fehlt oder ist nicht beschreibbar")
    step(
        "KONFIG",
        "Dienstkonfiguration und Grenzwerte prüfen",
        "Einstellungen, LIBRARY_ID und gegebenenfalls Proxy-Freigaben prüfen.",
    )
    if role == "init-web":
        if "*" in os.getenv("FORWARDED_ALLOW_IPS", ""):
            raise RuntimeError("Explizite Proxy-IP erforderlich")
        flag("HTTPS_REQUIRED")
        integer("SESSION_IDLE_MINUTES", 30, 1, 480)
        hover_zoom()
    if role == "scanner":
        for name, value, low, high in [
            ("VISUAL_BATCHES", 0, 0, 10000),
            ("MAX_CANDIDATES", 500, 100, 100000),
            ("MAX_VISUAL_PAIRS", 150000, 100, 1000000),
            ("MAX_OPEN_VISUAL", 250000, 100, 2000000),
            ("SIMILAR_DISTANCE", 6, 1, 7),
            ("AUTO_MAX_PER_SCAN", 100, 0, 10000),
            ("VECTOR_RAM_MB", 256, 8, 2048),
            ("SCAN_DELAY_MS", 20, 0, 1000),
            ("RETRY_HOURS", 24, 1, 168),
        ]:
            integer(name, value, low, high)
    if mode_value := os.getenv("LIBRARY_ID"):
        if (
            mode_value != mode_value.strip()
            or len(mode_value.encode()) > 160
            or not mode_value.isprintable()
        ):
            raise ValueError("Ungültige Bibliotheks-ID")
    elif role and flag("CHECK_MOUNTS"):
        raise RuntimeError("LIBRARY_ID fehlt")
    for name, value, low, high in [
        ("MAX_DECODE_MB", 128, 1, 512),
        ("MAX_IMAGE_PIXELS", 40000000, 10000, 80000000),
        ("JOB_TTL_HOURS", 24, 1, 168),
        ("STAGING_MIN_AGE", 300, 0, 86400),
        ("MIN_FREE_MB", 512, 16, 1048576),
    ]:
        integer(name, value, low, high)
    flag("NOTIFY_ENABLED")
    step(
        "SCHUTZ",
        "Betriebsart, Schreibfreigaben und geschützte Ordner prüfen",
        "LIBRARY_MODE, Schreibfreigaben, JOB_SECRET und Ordnerregeln prüfen.",
    )
    if flag("REVIEWED_ENABLED") and not (staging_enabled() and flag("WRITE_ENABLED")):
        raise SettingError("Übergabe nur für Staging mit Writer. compose.reviewed.yml prüfen.")
    if flag("WRITE_ENABLED"):
        try:
            job_secret()
        except (RuntimeError, OSError, KeyError):
            if not vault.active():
                raise
            raise SettingError(
                "Auftragsschlüssel nicht lesbar. PDC_CONFIG_DIR und PDC_KEYS_DIR müssen zu "
                "LIBRARY_MODE und LIBRARY_ID gehören. Managed und Staging getrennt einrichten."
            ) from None
    if role == "writer" and not flag("WRITE_ENABLED"):
        raise RuntimeError("Schreibfreigabe fehlt")
    for key in ("PROTECTED_DIRS", "PREFERRED_DIRS", "AUTO_DIRS", "STAGING_DIRS"):
        prefixes(key)
    flag("AUTO_SAME_FOLDER_ONLY", "true")
    if (
        role
        and flag("AUTO_QUARANTINE")
        and not (staging_enabled() and flag("WRITE_ENABLED") and prefixes("AUTO_DIRS"))
    ):
        raise RuntimeError("Automatik ausschließlich im freigegebenen isolierten Import")
    mode = os.getenv("LIBRARY_MODE", "managed")
    if mode not in ("managed", "staging"):
        raise RuntimeError("Ungültiger LIBRARY_MODE")
    if mode == "staging":
        if os.getenv("STAGING_ACK") != "ISOLATED_OFFLINE_IMPORT":
            raise RuntimeError("Staging nur mit expliziter Offline-Freigabe")
        step(
            "IMPORTMARKER",
            "Freigabe des isolierten Imports prüfen",
            "Die Datei pdc-isolated-import in PHOTO_DIR muss lesbar sein und nur die LIBRARY_ID enthalten.",
        )
        with open_photo(PHOTOS, "pdc-isolated-import") as f:
            if (
                not os.getenv("LIBRARY_ID")
                or f.read(257).decode().strip() != os.getenv("LIBRARY_ID")
                or os.fstat(f.fileno()).st_size > 256
            ):
                raise RuntimeError("Staging-Marker fehlt oder stimmt nicht")
        if not prefixes("STAGING_DIRS"):
            raise SettingError("STAGING_DIRS fehlt. Mindestens einen Import-Unterordner freigeben.")
        if not all(below(folder, prefixes("STAGING_DIRS")) for folder in prefixes("AUTO_DIRS")):
            raise SettingError("AUTO_DIRS außerhalb des Importbereichs.")


def staging_enabled():
    return (
        os.getenv("LIBRARY_MODE", "managed") == "staging"
        and os.getenv("STAGING_ACK") == "ISOLATED_OFFLINE_IMPORT"
    )


@contextlib.contextmanager
def parent_fd(root, rel):
    """No symlink traversal in any relative path component; pin parent directory."""
    parts = validate_rel(rel)
    fd = os.open(root, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        for part in parts[:-1]:
            child = os.open(part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=fd)
            os.close(fd)
            fd = child
        yield fd, parts[-1]
    finally:
        os.close(fd)


@contextlib.contextmanager
def open_photo(root, rel):
    with parent_fd(root, rel) as (d, n):
        fd = os.open(n, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=d)
        with os.fdopen(fd, "rb") as f:
            if not stat.S_ISREG(os.fstat(f.fileno()).st_mode):
                raise ValueError("Keine reguläre Datei")
            yield f


def digest_stream(f):
    before = os.fstat(f.fileno())
    f.seek(0)
    h = hashlib.file_digest(f, "sha256").hexdigest()
    if signature(os.fstat(f.fileno())) != signature(before):
        raise ValueError("Datei geändert")
    f.seek(0)
    return h, signature(before)


def heartbeat(role):
    (DATA / f"heartbeat-{role}").touch()


def backup_to(path):
    dest = Path(path)
    if dest.exists():
        raise FileExistsError("Backupziel existiert")
    fd = os.open(dest, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    os.close(fd)
    with contextlib.closing(connect()) as src, contextlib.closing(sqlite3.connect(dest)) as out:
        src.backup(out)
        if out.execute("PRAGMA quick_check").fetchone()[0] != "ok":
            raise RuntimeError("Backup inkonsistent")


def allowed_message(msg):
    if not isinstance(msg, str) or len(msg) > 512 or not msg.isprintable():
        return False
    allowed = bool(
        re.fullmatch(
            r"Scan: [0-9]{1,14} Dateien · [0-9]{1,14} Cache · [0-9]{1,14} analysiert · [0-9]{1,14} exakte Paare · [0-9]{1,14} Auto-Aufträge(?: · [0-9]{1,14} neue visuelle Paare · [0-9]{1,14} Vergleiche · Fortsetzung nötig: (?:True|False))? · [0-9]{1,14} Lesefehler · [0-9]{1,14} Analysefehler",
            msg,
        )
    )
    allowed = allowed or msg in (
        "Scan fehlgeschlagen (lokales Log)",
        "Ein Foto in isolierter Quarantäne.",
        "Eine Sicherungskopie erstellt; Original unverändert.",
        "Foto im isolierten Importbereich wiederhergestellt.",
    )
    return allowed


def publish_events():
    """Export only sanitized generated counters; notifier has no inventory access."""
    out = os.getenv("OUTBOX_ROOT")
    if not out or not flag("NOTIFY_ENABLED"):
        return
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    with db() as c:
        rows = c.execute(
            "SELECT id,created,message FROM events WHERE sent=0 ORDER BY id LIMIT 200"
        ).fetchall()
        if not rows:
            return
        with contextlib.closing(sqlite3.connect(out / "telegram.sqlite3", timeout=30)) as t, t:
            t.execute(
                "CREATE TABLE IF NOT EXISTS messages (id INTEGER PRIMARY KEY, created INTEGER, message TEXT, sent INTEGER DEFAULT 0)"
            )
            # Only events constructed by scanner/writer. Reject any unexpected message.
            for r in rows:
                msg = r["message"]
                # Explicit summary format checked using full regex, no user paths or image bytes.
                allowed = allowed_message(msg)
                if allowed:
                    t.execute(
                        "INSERT OR IGNORE INTO messages(id,created,message) VALUES (?,?,?)",
                        (r["id"], r["created"], msg),
                    )
            t.execute(
                "DELETE FROM messages WHERE id IN (SELECT id FROM messages ORDER BY id DESC LIMIT -1 OFFSET 10000)"
            )
        c.executemany("UPDATE events SET sent=1 WHERE id=?", ((r["id"],) for r in rows))


def secret(name):
    if vault.active():
        if name == "JOB_SECRET":
            return vault.reveal("jobs")["key"]
        raise RuntimeError("Separaten Zugangsspeicher verwenden.")
    # File-only compatibility for isolated, non-Compose tools.
    path = os.getenv(name + "_FILE")
    if path:
        with open(path, encoding="utf-8") as f:
            value = f.read(4097)
        if len(value) > 4096:
            raise ValueError("Geheimnis zu lang")
        return value.strip()
    return ""


def maintenance(c, days=180):
    """Prune old unreferenced transient DB records only; retain all moves and decisions."""
    cutoff = now() - days * 86400
    c.execute(
        "DELETE FROM pairs WHERE active=0 AND decision='open' AND created<? AND NOT EXISTS (SELECT 1 FROM moves m WHERE m.pair_id=pairs.id) AND NOT EXISTS (SELECT 1 FROM jobs j WHERE j.target=pairs.id AND j.status IN ('queued','running'))",
        (cutoff,),
    )
    c.execute(
        "DELETE FROM files WHERE present=0 AND NOT EXISTS (SELECT 1 FROM pairs p WHERE p.a=files.path OR p.b=files.path) AND NOT EXISTS (SELECT 1 FROM moves m WHERE m.original=files.path OR m.keeper=files.path) AND EXISTS (SELECT 1 FROM runs r WHERE r.id=files.seen AND r.started<?)",
        (cutoff,),
    )
    c.execute("DELETE FROM bands WHERE NOT EXISTS (SELECT 1 FROM files f WHERE f.path=bands.path)")
    c.execute(
        "DELETE FROM jobs WHERE action='scan' AND status IN ('done','failed','cancelled') AND finished<?",
        (cutoff,),
    )
    c.execute(
        "DELETE FROM runs WHERE finished<? AND status<>'running' AND NOT EXISTS (SELECT 1 FROM files f WHERE f.seen=runs.id)",
        (cutoff,),
    )


def eligible(kind, drop, keep):
    for path in (drop, keep):
        validate_rel(path)
    if (
        kind not in ("similar", "exact")
        or drop == keep
        or below(drop, prefixes("PROTECTED_DIRS"))
        or Path(drop).suffix.lower() not in MOVE_EXT
    ):
        return False
    if staging_enabled():
        return below(drop, prefixes("STAGING_DIRS")) and all(
            Path(x).suffix.lower() in AUTO_EXT for x in (drop, keep)
        )
    return os.getenv("LIBRARY_MODE", "managed") == "managed"


def check_move_record(m):
    validate_rel(m["original"])
    validate_rel(m["stored"])
    validate_rel(m["keeper"])
    if (
        not re.fullmatch("[a-f0-9]{32}", m["id"])
        or not re.fullmatch("[a-f0-9]{64}", m["sha"])
        or m["stored"] != m["id"] + "/" + Path(m["original"]).name
        or m["mode"] != os.getenv("LIBRARY_MODE", "managed")
        or (m["mode"] == "staging" and (not staging_enabled() or m["holding"] != m["id"]))
        or not eligible("exact", m["original"], m["keeper"])
    ):
        raise ValueError("Journal oder Freigabe prüfen")


def writer_ready():
    try:
        return 0 <= time.time() - (DATA / "heartbeat-writer").stat().st_mtime < 180
    except OSError:
        return False
