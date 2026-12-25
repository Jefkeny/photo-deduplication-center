"""Approval of one explicit, immutable selection in an isolated staging library.

The web service has no destination mount. The offline writer independently
reconstructs the approved manifest under the same lock as scans and moves.
"""

import hashlib
import hmac
import json
import os
import secrets
from pathlib import Path, PurePosixPath

from . import core as C

HOST = "/volume1/photo/pdc_reviewed"
ROOT = Path("/reviewed")


def enabled():
    return C.staging_enabled() and C.flag("WRITE_ENABLED") and C.flag("REVIEWED_ENABLED")


def check_destination(c, *, initial=False):
    if not enabled():
        raise ValueError("Übergabe nur im freigegebenen Staging mit Writer.")
    # Only the writer uses this path. Its bind source is fixed in the override.
    if C.flag("CHECK_MOUNTS"):
        dest = PurePosixPath(HOST)
        for key in ("PHOTO_HOST", "QUARANTINE_HOST", "DATA_HOST", "OUTBOX_HOST"):
            path = PurePosixPath(os.environ[key])
            if path == dest or dest in path.parents or path in dest.parents:
                raise ValueError("Übergabeziel und Betriebsverzeichnisse müssen getrennt sein.")
        if initial and not any(
            row.split()[4] == b"/reviewed"
            for row in Path("/proc/self/mountinfo").read_bytes().splitlines()
        ):
            raise ValueError("Eigener Zielmount /reviewed fehlt.")
    if (
        ROOT.is_symlink()
        or not ROOT.is_dir()
        or not os.access(ROOT, os.R_OK | os.W_OK | os.X_OK)
        or os.statvfs(ROOT).f_flag & os.ST_RDONLY
    ):
        raise ValueError("Zielordner fehlt oder ist nicht beschreibbar.")
    for path in (C.PHOTOS, C.DATA, C.QUARANTINE):
        if ROOT.samefile(path) or ROOT in path.parents or path in ROOT.parents:
            raise ValueError("Übergabeziel nicht getrennt.")
    s = ROOT.stat()
    key = json.dumps([s.st_dev, s.st_ino])
    stored = C.setting(c, "reviewed_identity")
    if initial and not stored:
        C.set_setting(c, "reviewed_identity", key)
    elif key != stored:
        raise ValueError("Zielordner geändert. Einbindung prüfen.")


def blockers(c, running=None):
    if not enabled():
        return ["Übergabe deaktiviert. Staging mit Writer und compose.reviewed.yml starten."]
    reasons = []
    if not C.writer_ready() or not C.setting(c, "reviewed_identity"):
        reasons.append("Writer mit dem Übergabeziel starten und auf Bereitschaft warten.")
    if C.setting(c, "paused") == "1":
        reasons.append("Zuerst den Betrieb fortsetzen.")
    if c.execute(
        "SELECT 1 FROM jobs WHERE status IN ('queued','running') AND id<>? LIMIT 1",
        (running or -1,),
    ).fetchone():
        reasons.append("Laufende oder wartende Aufträge zuerst abschließen.")
    if c.execute(
        "SELECT 1 FROM moves WHERE status NOT IN ('quarantined','copied_only','restored') LIMIT 1"
    ).fetchone():
        reasons.append("Ungeklärte Quarantänevorgänge prüfen.")
    if c.execute(
        "SELECT 1 FROM transfers WHERE state NOT IN ('done','stopped') LIMIT 1"
    ).fetchone():
        reasons.append("Unterbrochene Übergabe im Journal prüfen. Nach Klärung Writer neu starten.")
    last = c.execute(
        "SELECT mode,status FROM runs ORDER BY started DESC,rowid DESC LIMIT 1"
    ).fetchone()
    if (
        not last
        or tuple(last) != ("full", "done")
        or C.setting(c, "visual_complete") != "1"
        or any(
            C.setting(c, k) == "1"
            for k in ("visual_dirty", "exact_dirty", "visual_limit", "visual_retry")
        )
        or c.execute("SELECT 1 FROM visual_queue WHERE done=0 LIMIT 1").fetchone()
    ):
        reasons.append(
            "Vollscan starten und abschließen. Nach Dateiänderungen den Vollscan wiederholen."
        )
    if c.execute("SELECT 1 FROM files WHERE present=1 AND error IS NOT NULL LIMIT 1").fetchone():
        reasons.append("Analysefehler beheben und einen Vollscan abschließen.")
    labels = {
        "exact": "Exakte Duplikate",
        "similar": "Ähnliche Fotos",
        "review": "Weitere ML-Kandidaten",
    }
    for kind, n in c.execute("SELECT p.kind,count(*)" + C.valid_pairs_sql() + " GROUP BY p.kind"):
        reasons.append(
            f"{labels.get(kind, 'Vergleiche')} · {n} offene Paare. Sortieren oder beide behalten."
        )
    return reasons


def check(c, running=None):
    issues = blockers(c, running)
    if issues:
        raise ValueError(" ".join(issues))
    C.bind_library(c)


def roots():
    allowed = C.prefixes("STAGING_DIRS")
    if not allowed:
        raise ValueError("Keine Importordner freigegeben.")
    return allowed, C.prefixes("PROTECTED_DIRS")


def eligible(rel, allowed, protected):
    return (
        C.below(rel.rpartition("/")[0], allowed)
        and not C.below(rel, protected)
        and os.path.splitext(rel)[1].lower() in C.IMAGE_EXT | C.RAW_EXT
    )


def folders(c):
    allowed, protected = roots()
    counts = {}
    total = excluded = 0
    for (rel,) in c.execute("SELECT path FROM files WHERE present=1"):
        if not eligible(rel, allowed, protected):
            excluded += 1
            continue
        total += 1
        parent = rel.rpartition("/")[0]
        while parent and C.below(parent, allowed):
            counts[parent] = counts.get(parent, 0) + 1
            parent = parent.rpartition("/")[0]
    return counts, total, excluded


def selection(mode, chosen):
    if mode == "all" and not chosen:
        return []
    if mode != "folders" or not 1 <= len(chosen) <= 256:
        raise ValueError("Entweder alle Fotos oder 1 bis 256 Ordner auswählen.")
    allowed, protected = roots()
    result = []
    for name in sorted(set(chosen)):
        C.validate_rel(name)
        if not name.isprintable() or not C.below(name, allowed) or C.below(name, protected):
            raise ValueError("Ordner nicht freigegeben.")
        if not C.below(name, result):
            result.append(name)
    return result


def pack(x):
    return json.dumps(x, ensure_ascii=True, separators=(",", ":"))


def manifest(c, selected, *, freeze=False):
    # No image or ML blob in the manifest. Stream the rows in stable path order.
    allowed, protected = roots()
    scan = c.execute("SELECT id FROM runs ORDER BY started DESC,rowid DESC LIMIT 1").fetchone()[0]
    policy = [
        C.vault.value(k, "")
        for k in (
            "LIBRARY_MODE",
            "LIBRARY_ID",
            "STAGING_DIRS",
            "STAGING_ACK",
            "PHOTO_HOST",
            "STAGING_HOST",
            "PROTECTED_DIRS",
            "STAGING_MIN_AGE",
            "WRITE_ENABLED",
            "REVIEWED_ENABLED",
        )
    ]
    digest = hashlib.sha256(
        pack(
            [
                HOST,
                policy,
                selected,
                scan,
                C.setting(c, "library_identity"),
                C.setting(c, "reviewed_identity"),
            ]
        ).encode()
    )
    if freeze:
        c.execute(
            "CREATE TEMP TABLE export_plan (path TEXT PRIMARY KEY, sha TEXT,size INTEGER,mtime INTEGER,ctime INTEGER,inode INTEGER) WITHOUT ROWID"
        )
    count = size = raw = 0
    remaining = set(selected)
    samples = []
    batch = []
    chosen = set(selected)
    for row in c.execute(
        "SELECT path,sha,size,mtime,ctime,inode FROM files WHERE present=1 ORDER BY path"
    ):
        rel = row["path"]
        if not eligible(rel, allowed, protected):
            continue
        if chosen:
            parent = rel.rpartition("/")[0]
            while parent and parent not in chosen:
                parent = parent.rpartition("/")[0]
            if not parent:
                continue
            remaining.discard(parent)
        C.validate_rel(rel)
        if not rel.isprintable() or not row["size"]:
            raise ValueError("Leere Datei oder ungültiger Bildpfad. Bestand prüfen.")
        count += 1
        size += row["size"]
        raw += int(os.path.splitext(rel)[1].lower() in C.RAW_EXT)
        if len(samples) < 8:
            samples.append(rel)
        digest.update(pack(list(row)).encode() + b"\n")
        if freeze:
            batch.append(tuple(row))
            if len(batch) >= 512:
                c.executemany("INSERT INTO export_plan VALUES(?,?,?,?,?,?)", batch)
                batch.clear()
    if batch:
        c.executemany("INSERT INTO export_plan VALUES(?,?,?,?,?,?)", batch)
    if not count or remaining:
        raise ValueError("Auswahl leer oder Ordner nicht mehr verfügbar.")
    return {
        "folders": selected,
        "count": count,
        "size": size,
        "raw": raw,
        "digest": digest.hexdigest(),
    }, samples


def approval(c, selected, session, token=None):
    check(c)
    plan, examples = manifest(c, selected)
    signature = C.sign(["reviewed-v1", plan, session])
    now = C.now()
    if token is None:
        token = secrets.token_urlsafe(32)
        c.execute("DELETE FROM confirmations WHERE expires<?", (now,))
        c.execute(
            "DELETE FROM confirmations WHERE token IN (SELECT token FROM confirmations ORDER BY rowid DESC LIMIT -1 OFFSET 255)"
        )
        c.execute(
            "INSERT INTO confirmations VALUES(?,?,?)",
            (hashlib.sha256(token.encode()).hexdigest(), signature, now + 300),
        )
        return token, plan, examples
    if (
        not token
        or c.execute(
            "DELETE FROM confirmations WHERE token=? AND signature=? AND expires BETWEEN ? AND ?",
            (hashlib.sha256(token.encode()).hexdigest(), signature, now, now + 300),
        ).rowcount
        != 1
    ):
        raise ValueError("Freigabe abgelaufen oder Auswahl geändert. Vorschau erneut prüfen.")
    cur = c.execute(
        "INSERT INTO jobs(action,target,choice,automatic,created,message) VALUES('export',?,?,0,?,?)",
        (secrets.token_hex(16), pack(plan), now, f"{plan['count']} Fotos freigegeben"),
    )
    job = c.execute("SELECT * FROM jobs WHERE id=?", (cur.lastrowid,)).fetchone()
    c.execute("UPDATE jobs SET authorization=? WHERE id=?", (authorization(job), job["id"]))
    return job["id"]


def authorization(job):
    return C.sign(
        ["export-job-v1", job["id"], job["target"], job["choice"], job["created"], job["automatic"]]
    )


def verify(c, job):
    if (
        job["automatic"]
        or job["action"] != "export"
        or job["status"] != "queued"
        or not 0 <= C.now() - job["created"] <= C.integer("JOB_TTL_HOURS", 24, 1, 168) * 3600
        or not hmac.compare_digest(authorization(job), job["authorization"] or "")
    ):
        raise ValueError("Übergabeauftrag ungültig oder abgelaufen.")
    check(c, job["id"])
    check_destination(c)
    saved = json.loads(job["choice"])
    selected = selection("folders" if saved["folders"] else "all", saved["folders"])
    current, _ = manifest(c, selected, freeze=True)
    if current != saved:
        raise ValueError("Bestand oder Einstellungen seit der Bestätigung verändert.")
    c.commit()
    return current
