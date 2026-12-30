"""First start via Compose. Only private directory binds are ever initialized.
No host filesystem, host API, Docker socket or network access is needed.
"""

import fcntl
import hashlib
import hmac
import ipaddress
import json
import os
import re
import secrets
import stat
from pathlib import Path

from . import __version__, diagnostics
from . import core as C
from . import vault as V

KEYS = ("jobs", "switch", "telegram")
DEMO = "./demo/main"
CODE = "Einrichtungscode.txt"
START_FIELDS = (
    "PUID",
    "PGID",
    "WEB_BIND_IP",
    "WEB_PORT",
    "PDC_NETWORK",
    "FORWARDED_ALLOW_IPS",
    "HTTPS_REQUIRED",
    "SCAN_RAM",
)


class SetupError(ValueError):
    """Operator-facing diagnostic with no secrets or filesystem values."""


def need(ok, message):
    if not ok:
        raise SetupError(message)


def storage():
    return {
        "data": C.DATA,
        "outbox": C.OUTBOX,
        **{"config/" + k: V.home() / k for k in ("meta", "ui", "switch", "telegram")},
        **{"keys/" + k: V.keys() / k for k in KEYS},
    }


def mounts():
    def decode(text):
        return re.sub(r"\\([0-7]{3})", lambda m: chr(int(m[1], 8)), text)

    rows = {}
    for line in Path("/proc/self/mountinfo").read_text().splitlines():
        fields = line.split()
        rows[Path(decode(fields[4]))] = (fields[2], Path(decode(fields[3])))
    return rows


def separate(a, b):
    return a != b and a not in b.parents and b not in a.parents


def bindings(rows):
    """Check kernel mount roots before changing even an empty directory."""
    media = {
        "MAIN": C.PHOTOS / "main",
        "SECONDARY_1": C.PHOTOS / "s1",
        "QUARANTINE": C.QUARANTINE,
        "TARGET": C.TARGET,
    }
    folders = storage()
    for path in [*folders.values(), *media.values()]:
        need(
            path in rows and all(path not in p.parents for p in rows),
            "Einbindung fehlt oder enthält weitere Mounts. Compose-Datei und Ordner prüfen.",
        )
    device, data = rows[C.DATA]
    project = data.parent
    need(data.name == "data" and project != Path("/"), "Eigener Projektordner erforderlich.")
    for name, path in folders.items():
        need(
            rows[path] == (device, project / name),
            "PDC-Ordner sind nicht zusammenhängend. Keine Verknüpfungen verwenden.",
        )
    active = {}
    for name, path in media.items():
        dev, root = rows[path]
        need(os.statvfs(path).f_flag & os.ST_RDONLY, "Setup braucht nur lesende Medienpfade.")
        val = os.environ.get(name, "")
        val = val.rstrip("/") or val
        if not val or val == DEMO:
            suffix = "demo/main" if val == DEMO else "demo/leer"
            need(
                (dev, root) == (device, project / suffix) and (name == "MAIN") == bool(val),
                "Demo-Pfad oder Platzhalter stimmt nicht mit der Projektdatei überein.",
            )
            continue
        need(
            dev != device or separate(project, root),
            name + " muss außerhalb des Projektordners liegen.",
        )
        for other, (olddev, oldroot) in active.items():
            if name == "TARGET" and other == "MAIN":
                need(
                    dev == olddev and oldroot in root.parents,
                    "TARGET muss ein echter Unterordner von MAIN sein.",
                )
            else:
                need(
                    dev != olddev or separate(root, oldroot),
                    "Die tatsächlichen Medienpfade überschneiden sich.",
                )
        active[name] = dev, root


def archive_marker(fd, name):
    """The source ZIP needs one zero-byte marker for each private Docker bind."""
    if name != ".pdc-empty":
        return False
    info = os.stat(name, dir_fd=fd, follow_symlinks=False)
    return stat.S_ISREG(info.st_mode) and info.st_nlink == 1 and info.st_size == 0


def uninitialized(path, *, allow_log=False):
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        for name in os.listdir(fd):
            if archive_marker(fd, name):
                continue
            if (
                allow_log
                and name in ("setup.log", "setup.log.1")
                and diagnostics.private_log(os.stat(name, dir_fd=fd, follow_symlinks=False))
            ):
                continue
            return False
        return True
    finally:
        os.close(fd)


def secure_empty_bind(name, path, uid, gid):
    """File Station may extract an empty directory as 0755. Only restrict our own bind."""
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        info = os.fstat(fd)
        need(
            (info.st_uid, info.st_gid) == (uid, gid)
            and stat.S_IMODE(info.st_mode) in (0o750, 0o755)
            and all(archive_marker(fd, name) for name in os.listdir(fd)),
            name + " ist nicht leer oder hat abweichende Rechte. Besitzer und Modus 700 prüfen.",
        )
        os.fchmod(fd, 0o700)
        need(
            stat.S_IMODE(os.fstat(fd).st_mode) == 0o700, "Privaten Zugriff auf " + name + " prüfen."
        )
    finally:
        os.close(fd)
    C.LOG.info("Leeren PDC-Ordner geschützt · %s", name)


def drop_privileges(uid, gid):
    """No recursion. Adopt only empty, newly created Docker bind roots."""
    need(os.getuid() == 0 and uid > 0 and gid > 0, "Dienstkonto und Setup prüfen.")
    new = []
    extracted = []
    for name, path in storage().items():
        info = path.lstat()
        need(stat.S_ISDIR(info.st_mode), "Kein Verzeichnis für " + name)
        if info.st_uid == 0:
            need(
                uninitialized(path),
                "Vorhandene Daten in " + name + " schützen. Sicherung prüfen.",
            )
            new.append(path)
        else:
            need(
                (info.st_uid, info.st_gid) == (uid, gid)
                and stat.S_IMODE(info.st_mode) in (0o700, 0o750, 0o755),
                "Besitzer, Gruppe oder private Zugriffsrechte für " + name + " prüfen.",
            )
            if info.st_mode & 0o077:
                extracted.append((name, path))
    for path in new:
        os.chmod(path, 0o700)
        os.chown(path, uid, gid, follow_symlinks=False)
    become_user(uid, gid)
    for name, path in extracted:
        secure_empty_bind(name, path, uid, gid)


def become_user(uid, gid):
    os.setgroups([])
    os.setgid(gid)
    os.setuid(uid)
    need(
        os.getuid() == uid and os.getgid() == gid and not os.getgroups(),
        "Wechsel zum Dienstkonto fehlgeschlagen.",
    )


def safe_error_directory(rows, uid, gid):
    """Even a failed preflight may report to an existing, isolated private data bind."""
    if C.DATA not in rows:
        return False
    dev, root = rows[C.DATA]
    if root.name != "data" or root.parent == Path("/") or any(C.DATA in m.parents for m in rows):
        return False
    if rows.get(V.home() / "meta") != (dev, root.parent / "config/meta"):
        return False
    for p in (C.PHOTOS / "main", C.PHOTOS / "s1", C.QUARANTINE, C.TARGET):
        if p not in rows or (rows[p][0] == dev and not separate(root, rows[p][1])):
            return False
    info = C.DATA.lstat()
    return (
        stat.S_ISDIR(info.st_mode)
        and stat.S_IMODE(info.st_mode) == 0o700
        and (info.st_uid, info.st_gid) == (uid, gid)
    )


def startup():
    d = {k: os.environ[k] for k in START_FIELDS}
    for key in ("WEB_BIND_IP", "FORWARDED_ALLOW_IPS"):
        for ip in d[key].split(",") if key == "FORWARDED_ALLOW_IPS" else [d[key]]:
            addr = ipaddress.IPv4Address(ip)
            need(
                str(addr) == "127.0.0.1"
                or any(
                    addr in ipaddress.ip_network(n)
                    for n in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")
                ),
                key + " benötigt eine lokale IPv4-Adresse.",
            )
    need(
        re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.-]{0,62}", d["PDC_NETWORK"])
        and d["PDC_NETWORK"] not in ("none", "host"),
        "Lokales Bridge-Netz wählen.",
    )
    need(1 <= int(d["WEB_PORT"]) <= 65535, "WEB_PORT prüfen.")
    need(d["HTTPS_REQUIRED"] in ("true", "false"), "HTTPS_REQUIRED prüfen.")
    need(os.environ.get("MAIN_RO") in ("true", "false"), "MAIN_RO prüfen.")
    need(os.environ.get("SECONDARY_RO") in ("true", "false"), "SECONDARY_RO prüfen.")
    return dict(
        d, PID_LIMIT="0", PDC_IMAGE="ghcr.io/jefkeny/photo-deduplication-center:" + __version__
    )


def paths():
    def source(name):
        raw = os.environ.get(name, "")
        return raw.rstrip("/") or raw

    main = source("MAIN")
    secondary = source("SECONDARY_1")
    target = source("TARGET")
    quarantine = source("QUARANTINE")
    need(main, "MAIN fehlt.")
    need(
        not secondary or (target and quarantine),
        "Für SECONDARY_1 auch QUARANTINE und TARGET setzen.",
    )
    need(not target or secondary, "TARGET nur mit SECONDARY_1 setzen.")
    need(
        main != DEMO or not (secondary or target or quarantine),
        "Für eigene Importordner auch einen eigenen absoluten MAIN-Pfad wählen.",
    )
    found = {}
    seen = []
    for name, val, path in (
        ("main", main, C.PHOTOS / "main"),
        ("s1", secondary, C.PHOTOS / "s1"),
        ("quarantine", quarantine, C.QUARANTINE),
        ("delivery", target, C.TARGET),
    ):
        if not val:
            continue
        src = Path(val)
        if val != DEMO:
            need(
                src.is_absolute()
                and src.name
                and str(src) == val
                and val.isprintable()
                and not val.startswith("//")
                and not any(s.startswith((".", "@", "#")) or C.ignored(s) for s in src.parts[1:]),
                "Nur absolute, normale Fotoordner verwenden.",
            )
        for other in seen:
            if name == "delivery" and other == Path(main):
                need(other in src.parents, "TARGET muss unter MAIN liegen.")
                candidate = C.PHOTOS / "main"
                for part in src.relative_to(other).parts:
                    candidate = candidate / part
                    need(not candidate.is_symlink(), "Verknüpfung im Zielpfad.")
                need(
                    C.root_id(candidate) == C.root_id(path), "TARGET stimmt nicht mit MAIN überein."
                )
            else:
                need(separate(src, other), "Medienordner überschneiden sich.")
        external = any(s.casefold() in C.EXTERNAL for s in src.parts)
        if name == "s1":
            need(
                not external or C.flag("SECONDARY_RO"),
                "Extern verwaltete Quelle nur mit SECONDARY_RO=true einbinden.",
            )
            external = external or C.flag("SECONDARY_RO")
        if name in ("quarantine", "delivery"):
            need(not external, "Extern verwaltetes Ziel gesperrt.")
        key = {
            "main": "MAIN",
            "s1": "SECONDARY_1",
            "quarantine": "QUARANTINE",
            "delivery": "TARGET",
        }[name]
        try:
            ident = C.root_id(path)
            need(all(ident != r["id"] for r in found.values()), "Ordner doppelt eingebunden.")
            need(os.access(path, os.R_OK | os.X_OK), "Leserechte für " + key + " prüfen.")
            with os.scandir(path) as items:
                next(items, None)
        except OSError as exc:
            raise SetupError(
                key + " nicht lesbar. Ordner, PUID, PGID und DSM-Rechte prüfen."
            ) from exc
        found[name] = {"path": val, "id": ident, "external": external}
        seen.append(src)
    return {
        "quarantine": found.pop("quarantine", None),
        "delivery": found.pop("delivery", None),
        "roots": found,
    }


def key_hashes():
    result = {}
    for name in KEYS:
        value = V.read(V.key_file(name))
        need(len(value) == 32, "Ungültiger Schlüssel. Sicherung prüfen.")
        result[name] = hashlib.sha256(value).hexdigest()
    return result


def provision(sources, values):
    """The layout is the commit marker. Never re-key a partial installation."""
    need(C.flag("MAIN_RO"), "Ersteinrichtung nur mit MAIN_RO=true.")
    for name, path in storage().items():
        need(
            uninitialized(path, allow_log=name == "data"),
            "Unvollständige Einrichtung in "
            + name
            + ". Keine Daten ersetzt. Bestand und Sicherung prüfen.",
        )
    for key in KEYS:
        path = V.key_file(key)
        V.put(path, secrets.token_bytes(32))
        path.chmod(0o400)
    code = secrets.token_urlsafe(24)
    V.put(V.home() / "ui" / CODE, (code + "\n").encode())
    cfg = dict(
        sources,
        instance=secrets.token_hex(16),
        revision=secrets.token_hex(16),
        epoch=secrets.token_hex(16),
        main_ro=True,
        deployment="compose",
        bootstrap=hashlib.sha256(code.encode()).hexdigest(),
        key_hashes=key_hashes(),
        startup=values,
        pid_limit="0",
    )
    V.put(C.LAYOUT, V.dump(cfg))
    C.LOG.info("Einrichtung vorbereitet · Code in File Station unter config/ui/%s", CODE)


def approve_mode(cfg):
    """An admin must redeploy the matching mount after signing in the UI."""
    desired = C.flag("MAIN_RO")
    path = V.home() / "switch/request.json"
    if not path.exists():
        need(desired == cfg["main_ro"], "Zugriffswechsel zuerst in PDC bestätigen.")
        return
    req = json.loads(V.read(path))
    body = req["body"]
    need(
        hmac.compare_digest(req["mac"], C.sign(body, "switch"))
        and body["revision"] == cfg["revision"]
        and re.fullmatch("[0-9a-f]{32}", body["token"])
        and body["mode"] in ("manual", "auto"),
        "Freigabeauftrag ungültig.",
    )
    if desired and cfg["main_ro"] and body["mode"] == "auto":
        # Permit a read-only restart so the operator can cancel an expired request in the UI.
        C.LOG.warning("Main bleibt schreibgeschützt. Offenen Wechsel in PDC prüfen.")
        return
    need(
        desired == (body["mode"] == "manual"),
        "Freigabe passt nicht zu MAIN_RO. In PDC prüfen und Projekt neu erstellen.",
    )
    if not desired:
        need(
            cfg["quarantine"] and not cfg["roots"]["main"]["external"],
            "Keine Freigabe für diese Quelle.",
        )
    if cfg["epoch"] != body["token"]:
        need(
            body["epoch"] == cfg["epoch"] and (desired or 0 <= C.now() - body["created"] < 1800),
            "Freigabe abgelaufen. Mit MAIN_RO=true starten und in PDC Manuell wählen.",
        )
        cfg.update(epoch=body["token"], main_ro=desired)
        V.put(C.LAYOUT, V.dump(cfg))
    need(cfg["main_ro"] == desired, "Freigabezustand prüfen.")
    need(json.loads(V.read(path)) == req, "Neuer Auftrag liegt vor.")
    os.replace(path, path.with_name("last.json"))


def old_state(cfg):
    """Verify account, keys and index before considering a changed bind mount."""
    need(
        cfg.get("deployment") == "compose" and cfg["key_hashes"] == key_hashes(),
        "Schlüsselzuordnung prüfen. Keine Dateien ersetzt.",
    )
    account = (V.home() / "ui/settings.json").exists()
    index = C.database(cfg)
    if account:
        V.account()
        V.reveal("telegram")
    else:
        code = V.read(V.home() / "ui" / CODE).strip()
        need(
            hmac.compare_digest(hashlib.sha256(code).hexdigest(), cfg["bootstrap"]),
            "Einrichtungscode fehlt oder passt nicht.",
        )
    need(not account or index.is_file(), "Bestehender Index fehlt. Sicherung prüfen.")
    if os.path.lexists(index):
        info = index.lstat()
        need(
            stat.S_ISREG(info.st_mode) and info.st_nlink == 1 and info.st_uid == os.getuid(),
            "Dateityp oder Besitzer des Index prüfen.",
        )
        with C.db(index) as c:
            need(
                C.setting(c, "instance") == cfg["instance"]
                and C.setting(c, "deployment") == cfg["revision"]
                and (C.setting(c, "setup") == "1") == account,
                "Konto und Index gehören nicht zusammen.",
            )
    else:
        need("index" not in cfg, "Bestehender Index fehlt. Sicherung prüfen.")
    return account


def switch_demo(cfg, sources, values, account):
    """Publish a complete new index by switching one atomic layout. Keep the demo untouched."""
    need(
        cfg["roots"]["main"]["path"] == DEMO
        and set(cfg["roots"]) == {"main"}
        and not cfg["quarantine"]
        and not cfg["delivery"]
        and "index" not in cfg
        and sources["roots"]["main"]["path"] != DEMO,
        "Bibliothek geändert. Nur der Wechsel von der Demo zu eigenen Ordnern ist möglich. "
        "Bisherige Pfade und Ordner wieder einbinden oder ein separates Projekt verwenden.",
    )
    need(cfg["main_ro"] and C.flag("MAIN_RO"), "Demo-Wechsel nur mit MAIN_RO=true.")
    need(
        C.database(cfg).is_file() and not C.mode_pending(),
        "Demo-Index oder offene Freigabe prüfen. Wechsel angehalten.",
    )
    with C.db(C.database(cfg)) as c:
        need(
            c.execute("PRAGMA quick_check").fetchone()[0] == "ok"
            and not C.setting(c, "attention")
            and not c.execute("SELECT 1 FROM journal LIMIT 1").fetchone()
            and not c.execute(
                "SELECT 1 FROM tasks WHERE status IN ('queued','running') LIMIT 1"
            ).fetchone()
            and not c.execute(
                "SELECT 1 FROM plans WHERE status IN ('queued','running') LIMIT 1"
            ).fetchone(),
            "Demo mit offenen Aufträgen, Dateivorgängen oder Sicherheitsstopp. Zuerst die Demo prüfen.",
        )
        policy = C.policy(c)
    new = dict(
        cfg,
        **sources,
        startup=values,
        instance=secrets.token_hex(16),
        revision=secrets.token_hex(16),
        epoch=secrets.token_hex(16),
        index="library",
    )
    # Keep preferences, but never activate automation or deletion from a test configuration.
    policy.update(
        secondary=[],
        variants=[],
        retention=0,
        readonly=[
            name
            for name, info in new["roots"].items()
            if info["external"] or name in policy["readonly"]
        ],
    )
    target = C.database(new)
    C.LOG.info("DEMO · Neuer Index für eigene Ordner. Main bleibt schreibgeschützt.")
    fd = os.open(target, os.O_CREAT | os.O_EXCL | os.O_WRONLY | os.O_NOFOLLOW, 0o600)
    os.close(fd)
    C.init_db(new)
    with C.db(target) as c:
        if account:
            C.set_setting(c, "setup", 1)
        C.save_policy(c, policy)
        C.event(c, "Wechsel von Demo zu eigenen Ordnern · neuer Index · Automatik aus")
        c.commit()
        need(c.execute("PRAGMA quick_check").fetchone()[0] == "ok", "Neuen Index prüfen.")
    fd = os.open(C.DATA, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)
    need(
        paths() == sources and json.loads(V.read(C.LAYOUT)) == cfg,
        "Einbindungen oder Konfiguration während des Wechsels geändert.",
    )
    # No in-place rewrite of the old index. Even an interrupted setup can be retried.
    V.put(C.LAYOUT, V.dump(new))
    C.LOG.info(
        "DEMO · Wechsel abgeschlossen. Konto und Schlüssel bleiben erhalten. Erster Scan vorgemerkt."
    )


def initialize():
    for path in storage().values():
        V.private_dir(path)
    sources, values = paths(), startup()
    if not os.path.lexists(C.LAYOUT):
        provision(sources, values)
    else:
        cfg = json.loads(V.read(C.LAYOUT))
        if not all(cfg[k] == v for k, v in sources.items()):
            # A stale UI and a scanner must not touch the previous library during publication.
            fd = os.open(V.home() / "ui", os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                with C.operation_lock(False):
                    switch_demo(cfg, sources, values, old_state(cfg))
            finally:
                os.close(fd)
        else:
            old_state(cfg)
            approve_mode(cfg)
            if cfg["startup"] != values:
                cfg["startup"] = values
                V.put(C.LAYOUT, V.dump(cfg))
            C.LOG.info("Vorhandene Einrichtung geprüft · Schlüssel und Daten bleiben erhalten")
    C.init_db()
    C.LOG.info("BEREIT · Vorbereitung erfolgreich. Der Dienst setup beendet sich regulär.")


def verify_runtime(cfg, role):
    need(
        cfg.get("deployment") == "compose", "Projektdateien und Einrichtung passen nicht zusammen."
    )
    need(
        str(os.getuid()) == cfg["startup"]["PUID"] and str(os.getgid()) == cfg["startup"]["PGID"],
        "Dienstkonto geändert.",
    )
    if role == "writer":
        need(cfg["main_ro"] == C.flag("MAIN_RO"), "Freigabe für Main fehlt.")
    need(not C.offline(cfg), "Fotopfade und Leserechte prüfen.")
    for key, path in (("quarantine", C.QUARANTINE), ("delivery", C.TARGET)):
        if cfg[key] and (role == "writer" or (role == "web" and key == "quarantine")):
            need(C.root_id(path) == cfg[key]["id"], "Zielordner geändert.")
    for key in KEYS if role == "web" else ("jobs",):
        need(
            hashlib.sha256(V.read(V.key_file(key))).hexdigest() == cfg["key_hashes"][key],
            "Schlüsselzuordnung prüfen.",
        )
    if not C.database(cfg).is_file():
        raise ValueError("Index fehlt. Projekt über den Einrichtungsdienst prüfen.")


def run():
    need(V.gui(), "Die Compose-Vorlage für den Container Manager verwenden.")
    uid = C.integer("PUID", 0, 1, 2147483647)
    gid = C.integer("PGID", 0, 1, 2147483647)
    rows = mounts()
    try:
        bindings(rows)
        C.LOG.info("Einbindungen geprüft · richte private PDC-Ordner ein")
        drop_privileges(uid, gid)
    except (OSError, ValueError):
        if os.getuid() == 0 and safe_error_directory(rows, uid, gid):
            become_user(uid, gid)
        raise
    C.LOG.info("Dienstkonto aktiv · prüfe Fotopfade und Konfiguration")
    fd = os.open(C.LAYOUT.parent, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        initialize()
    finally:
        os.close(fd)
