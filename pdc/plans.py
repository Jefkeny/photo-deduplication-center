"""Group-aware plans. The exact approved selection, policy and scan are signed."""

import hmac
import json
import secrets
from pathlib import Path

from . import core as C


def stable(row, p):
    return C.now() - row["stable"] >= p["age"] * 60


def stamp(r):
    return C.fingerprint([r["path"], r["parts"], r["bundle"]])


def entry(row, ref=None):
    item = {"src": row["path"], "finger": stamp(row), "size": row["bytes"]}
    if ref:
        item.update(keep=ref["path"], proof=stamp(ref))
    return item


def scope(c):
    return C.fingerprint(
        [
            C.layout()["revision"],
            C.setting(c, "verified"),
            C.policy(c),
            C.setting(c, "active"),
            C.setting(c, "epoch"),
        ]
    )


def create(c, kind, units, status="preview"):
    if not units:
        raise ValueError("Keine zulässigen Gruppen in der Auswahl.")
    if not C.setting(c, "verified"):
        raise ValueError("Erst die Bibliotheken vollständig abgleichen.")
    if len({u["src"] for u in units}) != len(units):
        raise ValueError("Gruppe mehrfach im Auftrag.")
    key = secrets.token_hex(16)
    n = len(units)
    total = sum(u["size"] for u in units)
    data = C.canonical(units)
    bound = scope(c)
    now = C.now()
    seal = C.sign([key, now, kind, total, n, data, bound])
    c.execute(
        "INSERT INTO plans VALUES(?,?,?,?,?,?,?,?,?)",
        (key, now, kind, status, total, n, data, seal, bound),
    )
    if status == "queued":
        queue(c, key)
    return key


def read(c, key):
    r = c.execute("SELECT * FROM plans WHERE id=?", (key,)).fetchone()
    if not r or r["scope"] != scope(c) or not 0 <= C.now() - r["created"] < 86400:
        raise ValueError("Auftrag veraltet. Vorschau erneut aufrufen.")
    if not hmac.compare_digest(
        r["seal"],
        C.sign([r[k] for k in ("id", "created", "kind", "total", "n", "manifest", "scope")]),
    ):
        raise ValueError("Auftragsprüfung fehlgeschlagen.")
    return r, json.loads(r["manifest"])


def queue(c, key):
    c.execute("INSERT INTO tasks(plan,status,created) VALUES(?,'queued',?)", (key, C.now()))


def approve(c, key):
    C.guard(c)
    r, _ = read(c, key)
    if r["status"] not in ("preview", "limit", "simulation"):
        raise ValueError("Bereits abgeschlossen.")
    if r["status"] == "preview" and C.now() - r["created"] > 600:
        raise ValueError("Vorschau abgelaufen.")
    if c.execute("SELECT 1 FROM tasks WHERE status IN ('queued','running')").fetchone():
        raise ValueError("Anderer Auftrag läuft noch.")
    c.execute("UPDATE plans SET status='queued' WHERE id=?", (key,))
    C.set_setting(c, "approved/" + key, C.sign(["approve", key, r["seal"]]))
    queue(c, key)


def compare(c, key):
    pair = c.execute("SELECT p.*" + C.valid_pairs_sql() + " AND p.id=?", (key,)).fetchone()
    if not pair:
        raise ValueError("Vergleich nicht mehr aktuell.")
    return pair, C.linked(c, pair["a"]), C.linked(c, pair["b"])


def retain(c, key):
    _, a, b = compare(c, key)
    for row in (a, b):
        C.flag_protection(c, row, "Beide behalten")
    c.execute("UPDATE pairs SET decision='ignored' WHERE id=?", (key,))
    C.set_setting(c, "groups_dirty", 1)


def manual(c, key, keep, whole=False):
    C.guard(c)
    pair, a, b = compare(c, key)
    if keep not in ("a", "b") or pair["kind"] == "review":
        raise ValueError("Keine Freigabe für rein semantische Treffer.")
    survivor, drop = (a, b) if keep == "a" else (b, a)
    if (
        not C.layout()["quarantine"]
        or not C.editable(c, drop)
        or survivor["error"]
        or survivor["restricted"]
    ):
        raise ValueError("Schutz, Quarantäne oder Lesbarkeit prüfen.")
    if not stable(survivor, C.policy(c)) or not stable(drop, C.policy(c)):
        raise ValueError("Wartezeit seit der letzten Dateiänderung noch nicht abgelaufen.")
    if whole:
        if pair["kind"] != "exact":
            raise ValueError("Nur vollständige bytegleiche Gruppen.")
        drops = c.execute(
            "SELECT * FROM files WHERE bundle=? AND present=1 AND path<>? ORDER BY path",
            (survivor["bundle"], survivor["path"]),
        ).fetchall()
        p = C.policy(c)
        if any(not C.editable(c, r, p) or not stable(r, p) for r in drops):
            raise ValueError(
                "Eine der Kopien ist geschützt oder noch zu neu. Bitte einzeln prüfen."
            )
        return create(c, "move", [entry(r, survivor) for r in drops])
    return create(c, "move", [entry(drop, survivor)])


def variants(drop, keep, settings):
    """Only single stills. Strict pixel criteria exclude semantic or crop-only matches."""
    enabled = set(settings["variants"])
    if not enabled or drop["role"] != "image" or keep["role"] != "image":
        return False
    if len(json.loads(drop["parts"])) != 1 or len(json.loads(keep["parts"])) != 1:
        return False
    if not all(r["width"] and r["height"] for r in (drop, keep)):
        return False
    if (
        drop["width"] > keep["width"]
        or drop["height"] > keep["height"]
        or drop["exif"] > keep["exif"]
    ):
        return False
    if (
        drop["quality"] is not None
        and keep["quality"] is not None
        and drop["quality"] + 0.01 < keep["quality"]
    ):
        return False
    if (drop["sharp"] or 0) > (keep["sharp"] or 0) * 1.01:
        return False
    different = Path(drop["path"]).suffix.lower() != Path(keep["path"]).suffix.lower()
    smaller = (drop["width"], drop["height"]) != (keep["width"], keep["height"])
    if different and "format" not in enabled or smaller and "resolution" not in enabled:
        return False
    if abs(drop["width"] / drop["height"] - keep["width"] / keep["height"]) > 0.005:
        return False
    import numpy as np
    from PIL import Image, ImageOps

    images = []
    for row in (drop, keep):
        if row["width"] * row["height"] > 20000000:
            return False
        with C.open_photo(C.PHOTOS, row["path"]) as f, Image.open(f) as im:
            if (
                "A" in im.getbands()
                or im.mode not in ("RGB", "L")
                or getattr(im, "n_frames", 1) != 1
            ):
                return False
            im = ImageOps.exif_transpose(im).convert("RGB")
            if smaller:
                im = im.resize((drop["width"], drop["height"]), Image.Resampling.LANCZOS)
            images.append(np.asarray(im))
    a, b = images
    if a.shape != b.shape:
        return False
    if np.array_equal(a, b):
        return different or smaller or "metadata" in enabled
    if not smaller and "compression" not in enabled:
        return False
    error = 0
    for y in range(0, len(a), 64):
        block = np.abs(a[y : y + 64].astype(np.int16) - b[y : y + 64])
        if block.max() > 36 or block.mean() > 3:
            return False
        error += int(block.sum())
    return error / a.size <= 1.5


def auto(c):
    p = C.policy(c)
    if not C.layout()["quarantine"] or not p["secondary"]:
        return
    C.guard(c)
    selected = {}
    sql = (
        "SELECT p.a,p.b,p.kind"
        + C.valid_pairs_sql()
        + " AND p.kind IN ('exact','similar') AND ((a.lib='main')<>(b.lib='main')) ORDER BY p.kind,p.id"
    )
    for pair in c.execute(sql):
        if pair["kind"] == "similar" and not p["variants"]:
            continue
        keep, drop = C.linked(c, pair["a"]), C.linked(c, pair["b"])
        if keep["lib"] != "main":
            keep, drop = drop, keep
        if (
            drop["path"] in selected
            or drop["lib"] not in p["secondary"]
            or not C.editable(c, drop, p)
        ):
            continue
        if keep["error"] or keep["restricted"] or not all(stable(r, p) for r in (keep, drop)):
            continue
        if drop["bundle"] != keep["bundle"] and not variants(drop, keep, p):
            continue
        selected[drop["path"]] = entry(drop, keep)
    units = list(selected.values())
    if not units:
        return
    size = sum(u["size"] for u in units)
    status = "simulation" if p["simulate"] else "limit" if size > p["gb"] * 10**9 else "queued"
    create(c, "auto", units, status)
    if status != "queued":
        C.event(c, "Simulation oder GB-Grenze · Bestätigung erforderlich.", "error")


def export(c, source, prefix=""):
    cfg = C.guard(c)
    if not cfg["delivery"]:
        raise ValueError("TARGET fehlt.")
    if "main" in C.policy(c)["readonly"]:
        raise ValueError("Main ist extern geschützt.")
    if source and (source == "main" or source not in cfg["roots"]):
        raise ValueError("Nur Secondary wählen.")
    prefixes = {f.strip() for f in prefix.splitlines() if f.strip()}
    for part in prefixes:
        C.validate_rel(part)
    if c.execute(
        "SELECT 1" + C.valid_pairs_sql() + " AND (a.lib<>'main' OR b.lib<>'main') LIMIT 1"
    ).fetchone():
        raise ValueError("Zuerst offene Vergleiche mit Secondary prüfen.")
    p = C.policy(c)
    units = []
    for r in c.execute("SELECT * FROM files WHERE present=1 AND lib<>'main' ORDER BY path"):
        if source and r["lib"] != source:
            continue
        if prefixes and not any(r["path"].split("/", 1)[1].startswith(m + "/") for m in prefixes):
            continue
        if r["restricted"] or r["error"] or r["lib"] in p["readonly"]:
            continue
        if not stable(r, p):
            raise ValueError("Mindestens eine Gruppe ist noch zu neu.")
        units.append(entry(r))
    return create(c, "export", units)


def restore(c, mid, choice, folder=""):
    C.guard(c)
    rec = c.execute("SELECT * FROM journal WHERE id=? AND status='quarantined'", (mid,)).fetchone()
    if not rec or choice not in ("original", "suffix", "folder"):
        raise ValueError("Wiederherstellung prüfen.")
    lib = rec["original"].split("/")[0]
    if lib in C.policy(c)["readonly"] or lib == "main" and not C.main_writable(c):
        raise ValueError("Main-Wiederherstellung erfordert den aktivierten Automatikmodus.")
    if choice == "folder":
        C.validate_rel(folder)
        if any(C.ignored(s) or s.casefold() in C.EXTERNAL for s in folder.split("/")):
            raise ValueError("Geschützter Zielordner.")
    return create(
        c,
        "restore",
        [
            {
                "src": mid,
                "size": sum(p["sig"][0] for p in json.loads(rec["parts"])),
                "choice": choice,
                "folder": folder,
            }
        ],
    )


def age_out(c):
    d = C.policy(c)["retention"]
    if not d or not C.setting(c, "verified"):
        return
    due = c.execute(
        "SELECT id,parts FROM journal WHERE status='quarantined' AND created<=? ORDER BY created LIMIT 25",
        (C.now() - d * 86400,),
    ).fetchall()
    if due:
        create(
            c,
            "purge",
            [
                {"src": r["id"], "size": sum(p["sig"][0] for p in json.loads(r["parts"]))}
                for r in due
            ],
            "queued",
        )
