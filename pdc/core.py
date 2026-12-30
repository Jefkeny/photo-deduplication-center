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
from pathlib import Path

from . import vault

LOG = logging.getLogger("pdc")
PHOTOS = Path(os.getenv("PHOTO_ROOT", "/libraries"))
QUARANTINE = Path(os.getenv("QUARANTINE_ROOT", "/quarantine"))
DATA = Path(os.getenv("DATA_ROOT", "/data"))
DB = DATA / "pdc2.sqlite3"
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

SKIP = {"@eadir", "@database", "@tmp", "@sharebin", "#recycle", "#snapshot", ".snapshot"}


def now():
    return int(time.time())


def flag(name, default="false"):
    value = os.getenv(name, default).strip().lower()
    if value not in ("true", "1", "yes", "false", "0", "no"):
        raise ValueError(f"{name} muss true oder false sein.")
    return value in ("true", "1", "yes")


def integer(name, default, low, high):
    try:
        n = int(os.getenv(name, str(default)))
    except ValueError:
        raise ValueError(f"{name} erfordert eine ganze Zahl von {low} bis {high}.") from None
    if not low <= n <= high:
        raise ValueError(f"{name} muss zwischen {low} und {high} liegen.")
    return n


def below(rel, dirs):
    return any(rel == x or rel.startswith(x + "/") for x in dirs)


def validate_rel(rel):
    if not isinstance(rel, str) or not rel or "\x00" in rel or rel.startswith("/"):
        raise ValueError("Ungültiger relativer Pfad")
    parts = rel.split("/")
    if any(p in ("", ".", "..") or p.startswith(".") or p.lower() in SKIP for p in parts):
        raise ValueError("Geschützter oder ungültiger Pfad")
    return parts


def signature(s):
    return (s.st_size, s.st_mtime_ns, s.st_ctime_ns, s.st_ino)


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


def database(cfg=None):
    """Only a successful demo transition selects a new index. Never accept a path from JSON."""
    if not vault.gui():
        return DB
    cfg = layout() if cfg is None else cfg
    if "index" not in cfg:
        return DB
    revision = cfg["revision"]
    if cfg["index"] != "library" or not re.fullmatch("[a-f0-9]{32}", revision):
        raise ValueError("Unbekannte Indexzuordnung. Sicherung prüfen.")
    return DATA / f"library-{revision}.sqlite3"


def connect(path=None):
    c = sqlite3.connect(database() if path is None else path, timeout=60)
    c.row_factory = sqlite3.Row
    c.execute("PRAGMA busy_timeout=60000")
    c.execute("PRAGMA trusted_schema=OFF")
    if journal_mode(sqlite3.sqlite_version_info) == "PERSIST":
        c.execute("PRAGMA journal_mode=PERSIST")
    c.execute("PRAGMA synchronous=FULL")
    c.execute("PRAGMA cache_size=-16384")
    return c


@contextlib.contextmanager
def db(path=None):
    c = connect(path)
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


def valid_pairs_sql():
    return """ FROM pairs p JOIN files a ON a.path=p.a AND a.sha=p.sha_a AND a.present=1
      JOIN files b ON b.path=p.b AND b.sha=p.sha_b AND b.present=1
      WHERE p.active=1 AND p.decision='open' """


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


LAYOUT = Path(
    os.getenv("PDC_LAYOUT", "/config/meta/layout.json" if vault.gui() else "/config/layout.json")
)
TARGET = Path(os.getenv("PDC_TARGET", "/delivery"))
OUTBOX = Path(os.getenv("OUTBOX_ROOT", "/outbox"))
MOVIES = {".mov", ".m4v", ".mp4", ".webm", ".avi", ".mkv", ".mpg", ".mpeg", ".mts", ".3gp"}
SIDE = {".xmp", ".aae", ".json", ".pp3", ".dop", ".thm", ".xml", ".wav", ".lrv", ".srt"}
RAW_EXT |= {
    ".raw",
    ".rwl",
    ".3fr",
    ".iiq",
    ".mos",
    ".kdc",
    ".x3f",
    ".erf",
    ".dcr",
    ".mrw",
    ".crw",
    ".sr2",
}
PACKAGES = (
    ".photoslibrary",
    ".photolibrary",
    ".aplibrary",
    ".lrlibrary",
    ".lrdata",
    ".lrcat",
    ".lrcat-data",
    ".cocatalog",
    ".migratedphotolibrary",
)
EXTERNAL = {
    "amazon photos",
    "amazonphotos",
    "amazon drive",
    "icloud photos",
    "icloud-fotos",
    "icloud fotos",
    "icloudphotos",
    "lightroom",
    "adobe lightroom",
    "adobe photoshop lightroom",
    "lightroom catalogs",
    "apple photos",
}


def bundle_id(parts):
    aliases = {".jpeg": ".jpg", ".tiff": ".tif", ".heif": ".heic"}

    def key(name, digest):
        suffix = Path(name).suffix.casefold()
        return aliases.get(suffix, suffix), digest

    return fingerprint(sorted(key(n, h) for n, h in parts))


SKIP |= {
    "#recycle.bin",
    "@synologydrive",
    "@appstore",
    "@appdata",
    "@eaDir".lower(),
    "@snapshot",
    "$recycle.bin",
    "system volume information",
}
DEFAULT = {
    "period": "daily",
    "hour": 2,
    "weekday": 6,
    "age": 60,
    "gb": 100,
    "retention": 0,
    "zoom": 1.8,
    "secondary": [],
    "readonly": [],
    "collision": "suffix",
    "variants": [],
    "simulate": False,
    "notify": [],
    "delay": 15,
    "radius": 6,
}


def ignored(name):
    x = name.casefold()
    return x.startswith(".") or x in SKIP or x.endswith(PACKAGES)


def layout():
    data = json.loads(LAYOUT.read_bytes())
    if not data["roots"] or "main" not in data["roots"]:
        raise ValueError("Main fehlt.")
    return data


def canonical(x):
    return json.dumps(x, sort_keys=True, ensure_ascii=True, separators=(",", ":"))


def fingerprint(x):
    return hashlib.sha256(canonical(x).encode()).hexdigest()


def sign(value, key="jobs"):
    return hmac.digest(vault.read(vault.key_file(key)), canonical(value).encode(), "sha256").hex()


def init_db(cfg=None):
    cfg = cfg or layout()
    DATA.mkdir(mode=0o700, parents=True, exist_ok=True)
    with (DATA / "schema.lock").open("a") as lock, db(database(cfg)) as c:
        fcntl.flock(lock, fcntl.LOCK_EX)
        if c.execute("PRAGMA user_version").fetchone()[0] not in (0, 200):
            raise RuntimeError("Datenbankversion passt nicht. Eigene Neuinstallation erforderlich.")
        if c.execute("PRAGMA journal_mode=" + journal_mode(sqlite3.sqlite_version_info)).fetchone()[
            0
        ].upper() != journal_mode(sqlite3.sqlite_version_info):
            raise RuntimeError("SQLite-Modus fehlt")
        c.executescript(SCHEMA)
        if c.execute("PRAGMA quick_check").fetchone()[0] != "ok":
            raise RuntimeError("SQLite-Integrität prüfen.")
        if setting(c, "instance", cfg["instance"]) != cfg["instance"]:
            raise RuntimeError("Falsche Installation oder Datenbank.")
        set_setting(c, "instance", cfg["instance"])
        if setting(c, "deployment") != cfg["revision"]:
            set_setting(c, "deployment", cfg["revision"])
            set_setting(c, "verified", "")
            set_setting(c, "reconcile", 1)
            set_setting(c, "scan", 1)
            set_setting(c, "active", "manual")
        c.commit()


SCHEMA = """
CREATE TABLE IF NOT EXISTS files (
 path TEXT PRIMARY KEY, size INTEGER NOT NULL,mtime INTEGER NOT NULL,ctime INTEGER NOT NULL,inode INTEGER NOT NULL,
 sha TEXT NOT NULL,phash TEXT,width INTEGER,height INTEGER,sharp REAL,quality REAL,exif INTEGER,
 analysis TEXT,error TEXT,seen TEXT NOT NULL,present INTEGER DEFAULT 1,color BLOB,embedding BLOB,retry_at INTEGER,
 lib TEXT,bundle TEXT,parts TEXT,bytes INTEGER,restricted TEXT,stable INTEGER,role TEXT);
CREATE INDEX IF NOT EXISTS file_sha ON files(present,sha);
CREATE INDEX IF NOT EXISTS file_lib ON files(lib,present,seen);
CREATE INDEX IF NOT EXISTS file_bundle ON files(bundle,present);
CREATE INDEX IF NOT EXISTS file_reps ON files(present,sha,path) WHERE phash IS NOT NULL AND color IS NOT NULL;
CREATE TABLE IF NOT EXISTS pairs(id TEXT PRIMARY KEY,kind TEXT,a TEXT,b TEXT,sha_a TEXT,sha_b TEXT,distance INTEGER,active INTEGER DEFAULT 1,decision TEXT DEFAULT 'open',created INTEGER,color_distance REAL,ml_similarity REAL);
CREATE INDEX IF NOT EXISTS pair_list ON pairs(active,decision,kind,distance,id);
CREATE INDEX IF NOT EXISTS pair_a ON pairs(a,active);
CREATE INDEX IF NOT EXISTS pair_b ON pairs(b,active);
CREATE TABLE IF NOT EXISTS bands(path TEXT,band INTEGER,value INTEGER,PRIMARY KEY(path,band));
CREATE INDEX IF NOT EXISTS bands_lookup ON bands(band,value,path);
CREATE TABLE IF NOT EXISTS groups(kind TEXT,group_id TEXT,path TEXT,PRIMARY KEY(kind,group_id,path));
CREATE INDEX IF NOT EXISTS group_path ON groups(path);
CREATE TABLE IF NOT EXISTS visual_queue(seq INTEGER PRIMARY KEY AUTOINCREMENT,path TEXT UNIQUE NOT NULL,cursor INTEGER DEFAULT 0,done INTEGER DEFAULT 0);
CREATE INDEX IF NOT EXISTS queue_pending ON visual_queue(done,seq);
CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY,value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS events(id INTEGER PRIMARY KEY,created INTEGER,message TEXT);
CREATE TABLE IF NOT EXISTS runs(id TEXT PRIMARY KEY,started INTEGER,finished INTEGER,status TEXT,summary TEXT);
CREATE TABLE IF NOT EXISTS exclusions(path TEXT PRIMARY KEY,reason TEXT,lib TEXT,seen TEXT);
CREATE TABLE IF NOT EXISTS protected(path TEXT PRIMARY KEY,bundle TEXT,identity TEXT,reason TEXT);
CREATE INDEX IF NOT EXISTS prot_id ON protected(identity);
CREATE TABLE IF NOT EXISTS plans(id TEXT PRIMARY KEY,created INTEGER,kind TEXT,status TEXT,total INTEGER,n INTEGER,manifest TEXT,seal TEXT,scope TEXT);
CREATE TABLE IF NOT EXISTS tasks(id INTEGER PRIMARY KEY,plan TEXT,status TEXT,reason TEXT,created INTEGER);
CREATE INDEX IF NOT EXISTS task_status ON tasks(status,id);
CREATE INDEX IF NOT EXISTS plan_status ON plans(status,created);
CREATE TABLE IF NOT EXISTS journal(id TEXT PRIMARY KEY,kind TEXT,created INTEGER,status TEXT,original TEXT,source TEXT,dest TEXT,parts TEXT,previous TEXT,seal TEXT);
CREATE INDEX IF NOT EXISTS journal_list ON journal(status,created);
PRAGMA user_version=200;
"""


def policy(c):
    settings = setting(c, "policy")
    if not settings:
        return dict(DEFAULT)
    s = json.loads(settings)
    if not hmac.compare_digest(sign(s["values"]), s["mac"]):
        raise ValueError("Einstellungen verändert.")
    return DEFAULT | s["values"]


def save_policy(c, p):
    set_setting(c, "policy", canonical({"values": p, "mac": sign(p)}))
    set_setting(c, "scan", 1)
    set_setting(c, "verified", "")
    c.execute(
        "UPDATE plans SET status='veraltet' WHERE status IN ('preview','limit','queued','simulation')"
    )
    c.execute("UPDATE tasks SET status='veraltet' WHERE status='queued'")


def event(c, message, topic=None, number=1):
    c.execute("INSERT INTO events(created,message) VALUES(?,?)", (now(), message))
    c.execute("DELETE FROM events WHERE id < (SELECT max(id)-3000 FROM events)")
    LOG.info(
        "%s",
        message.split("· Gruppe übersprungen ·")[0]
        if "· Gruppe übersprungen ·" in message
        else message,
    )
    if topic and topic in policy(c)["notify"]:
        try:
            path = OUTBOX / (secrets.token_hex(16) + ".json")
            vault.put(path, canonical([topic, int(number), now()]).encode())
        except OSError:
            LOG.error("Meldung konnte nicht abgelegt werden.")


def root_id(path):
    s = path.lstat()
    if not stat.S_ISDIR(s.st_mode):
        raise ValueError("Ordner nicht verfügbar.")
    return [s.st_dev, s.st_ino]


def offline(cfg=None):
    cfg = cfg or layout()
    missing = []
    for name, info in cfg["roots"].items():
        p = PHOTOS / name
        try:
            if root_id(p) != info["id"] or not os.access(p, os.R_OK | os.X_OK):
                raise ValueError
            with os.scandir(p) as directory:
                next(directory, None)
        except (OSError, ValueError):
            missing.append(name)
    return missing


def gate(c, bad):
    old = setting(c, "missing", "")
    value = ", ".join(sorted(set(bad)))
    if old != value:
        set_setting(c, "missing", value)
        set_setting(c, "verified", "")
        set_setting(c, "reconcile", 1)
        set_setting(c, "scan", 1)
        c.execute(
            "UPDATE plans SET status='veraltet' WHERE status IN ('queued','preview','limit','simulation')"
        )
        c.execute("UPDATE tasks SET status='veraltet' WHERE status='queued'")
        event(
            c,
            ("Ausfall · " + value + ". Alle Dateiaktionen gesperrt.")
            if value
            else "Bibliotheken wieder da. Vollständiger Abgleich steht aus.",
            "error" if value else None,
        )
    if bad:
        set_setting(c, "verified", "")
        set_setting(c, "reconcile", 1)


def monitor(c):
    # A healthy top-level stat cannot clear nested access errors. Only a scan may do that.
    bad = offline()
    before = setting(c, "unmounted")
    after = ", ".join(sorted(bad))
    if after != before:
        set_setting(c, "unmounted", after)
        set_setting(c, "scan", 1)
    if bad:
        lost = set(filter(None, setting(c, "missing").split(", "))) | set(bad)
        if not setting(c, "missing") or not set(bad) <= set(setting(c, "missing").split(", ")):
            gate(c, lost)


def mode_pending():
    return (vault.home() / "switch" / "request.json").exists()


def guard(c, verified=True):
    cfg = layout()
    missing = offline(cfg)
    if missing:
        gate(c, missing)
        c.commit()
        raise ValueError("Bibliothek ausgefallen. Vollständiger Abgleich erforderlich.")
    if (
        setting(c, "missing")
        or setting(c, "reconcile", "1") != "0"
        or mode_pending()
        or setting(c, "paused") == "1"
        or setting(c, "deployment") != cfg["revision"]
        or (verified and not setting(c, "verified"))
        or setting(c, "attention")
    ):
        raise ValueError("Schreibsperre. Status und letzten Abgleich prüfen.")
    return cfg


def main_writable(c):
    return (
        setting(c, "active") == "auto"
        and setting(c, "authorized") == layout()["revision"]
        and not mode_pending()
    )


def protected(c, row):
    return bool(
        c.execute(
            "SELECT 1 FROM protected WHERE path=? AND bundle=?", (row["path"], row["bundle"])
        ).fetchone()
    )


def editable(c, row, opts=None):
    if not row or not row["present"] or row["restricted"] or row["error"] or protected(c, row):
        return False
    if row["lib"] in (opts or policy(c))["readonly"]:
        return False
    return row["lib"] != "main" or main_writable(c)


def linked(c, path):
    return c.execute("SELECT * FROM files WHERE path=? AND present=1", (path,)).fetchone()


def flag_protection(c, row, reason):
    c.execute(
        "INSERT OR REPLACE INTO protected VALUES (?,?,?,?)",
        (row["path"], row["bundle"], identity(row), reason),
    )


def identity(row):
    return fingerprint(
        [row["lib"], sorted((p["sig"][3], p["sha"]) for p in json.loads(row["parts"]))]
    )
