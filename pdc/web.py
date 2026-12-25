"""Small authenticated WSGI UI. No photo write privileges, no external assets."""

import functools
import html
import io
import math
import os
import secrets
import threading
import time
from contextvars import ContextVar
from urllib.parse import parse_qs, urlencode

from PIL import Image

from . import __version__, auth, login, session_ui, settings, settings_ui, vault, views
from . import core as C
from . import quality as Q  # registers HEIF decoder and image limits
from . import reviewed as R

DECODE_LOCK = threading.BoundedSemaphore(1)
CSS = """*{box-sizing:border-box}body{font:15px system-ui,sans-serif;background:#f3f5f7;color:#23303d;margin:0}header{background:#20364b;color:white;padding:22px max(20px,calc((100vw - 1200px)/2));white-space:nowrap}header h1{font-size:23px;margin:0 0 6px}header span{color:#c3d2e0}main{max-width:1200px;margin:auto;padding:20px}nav{display:flex;flex-wrap:wrap;gap:12px;margin:0 0 18px}a{color:#18678b;text-decoration:none}nav a,.button,button{background:white;border:1px solid #c5d0da;border-radius:6px;padding:8px 13px;color:#23455a;cursor:pointer;font:inherit;display:inline-block}button.danger{background:#fff1df;color:#87440d;border-color:#e4bb88}form{display:inline-block;margin:3px}.panel,.pair,.metric{background:white;border:1px solid #dce3e9;border-radius:9px;padding:16px;margin-bottom:16px}.metrics{display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:12px}.metric b{display:block;font-size:26px;margin-top:6px}.muted{color:#647687}.warn{background:#fff6e5;border:1px solid #e6c691;padding:12px;border-radius:7px;margin-bottom:15px}.compare{display:grid;grid-template-columns:1fr 1fr;gap:14px}.photo{min-width:0;background:#f6f8fa;padding:12px;border-radius:7px;overflow-wrap:anywhere}.photo img{width:100%;height:250px;object-fit:contain;background:#e5e9ec;border-radius:5px}.photo p{margin:7px 0}.path{font:13px monospace;overflow-wrap:anywhere}table{width:100%;border-collapse:collapse;overflow-wrap:anywhere}th,td{text-align:left;padding:9px;border-bottom:1px solid #dce3e9;vertical-align:top}th{font-size:12px;color:#647687}h2{font-size:20px;margin-top:0}h3{font-size:16px;margin:0 0 10px}.scroll{overflow-x:auto}.tag{display:inline-block;border:1px solid #cbd6de;border-radius:4px;padding:3px 7px;font-size:12px}.pager{display:flex;justify-content:space-between;margin:16px 0}@media(max-width:650px){.compare{grid-template-columns:1fr}.photo img{height:210px}header{white-space:normal}}"""


def esc(s):
    return html.escape(str(s), quote=True)


def dt(t):
    return time.strftime("%d.%m.%Y %H:%M", time.localtime(t)) if t else "–"


def num(v):
    return "–" if v is None else f"{v:,}".replace(",", ".")


def mb(n):
    return f"{n / 1024 / 1024:.2f} MiB"


# Tokens are request-local, including when Gunicorn serves two tabs in parallel.
_REQUEST = ContextVar("pdc_request")


def csrf():
    return _REQUEST.get()[0].csrf


def form(action, target, label, choice="", danger=False, confirmed=False):
    if action in ("move", "restore") and not C.flag("WRITE_ENABLED"):
        return '<span class="tag">Schreibmodus aus</span>'
    endpoint = "/confirm" if action in ("move", "restore") and not confirmed else "/action"
    confirmation = (
        f'<input type="hidden" name="confirm" value="{esc(confirmed)}">' if confirmed else ""
    )
    return f'<form method="post" action="{endpoint}">{confirmation}<input type="hidden" name="csrf" value="{csrf()}"><input type="hidden" name="action" value="{esc(action)}"><input type="hidden" name="target" value="{esc(target)}"><input type="hidden" name="choice" value="{esc(choice)}"><button {'class="danger"' if danger else ""}>{esc(label)}</button></form>'


def layout(title, content):
    active = 'aria-current="page"'
    nav = " ".join(
        f'<a href="{u}"{(" " + active) if label == title else ""}>{label}</a>'
        for u, label in [
            ("/", "Übersicht"),
            ("/pairs?kind=exact", "Exakte Duplikate"),
            ("/pairs?kind=similar", "Ähnliche Fotos"),
            ("/groups", "Gruppen"),
            ("/pairs?kind=review", "Weitere ML-Kandidaten"),
            ("/quarantine", "Quarantäne"),
            ("/errors", "Analysefehler"),
            ("/jobs", "Aufträge"),
            ("/logs", "Protokolle"),
            ("/settings", "Einstellungen"),
            *([("/reviewed", "Geprüfte Fotos")] if C.staging_enabled() else []),
        ]
    )
    session, nonce = _REQUEST.get()
    seconds = max(1, math.ceil(session.remaining(time.monotonic())))
    return f"""<!doctype html><html lang="de"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(title)} · PDC</title><style>{CSS}{session_ui.CSS}{views.CSS}{settings_ui.CSS if title == "Einstellungen" else ""}</style></head>
<body><header><div><h1>Photo Deduplication Center</h1>
<span>PDC {__version__} · Synology · Lokale Fotoanalyse</span></div>
{session_ui.logout_form(csrf(), seconds)}</header><main><nav>{nav}</nav>{content}</main>
<script nonce="{nonce}">{session_ui.SCRIPT}{views.SCRIPT}{settings_ui.SCRIPT if title == "Einstellungen" else ""}</script></body></html>"""


def dashboard(c):
    files = c.execute(
        "SELECT count(*),coalesce(sum(size),0),count(phash),count(quality) FROM files WHERE present=1"
    ).fetchone()

    def count(kind):
        return c.execute(
            "SELECT count(*)" + C.valid_pairs_sql() + " AND p.kind=?", (kind,)
        ).fetchone()[0]

    q = c.execute(
        "SELECT count(*),coalesce(sum(size),0) FROM moves WHERE status='quarantined'"
    ).fetchone()
    queued = c.execute("SELECT count(*) FROM jobs WHERE status IN ('queued','running')").fetchone()[
        0
    ]
    latest = c.execute("SELECT * FROM runs ORDER BY started DESC,rowid DESC LIMIT 1").fetchone()
    text = (
        '<h2>Übersicht</h2><div class="metrics">'
        + "".join(
            f'<div class="metric">{esc(k)}<b>{esc(v)}</b></div>'
            for k, v in [
                ("Inventar", num(files[0])),
                ("Bildfingerabdrücke", num(files[2])),
                ("ML-Qualität bewertet", num(files[3])),
                ("Exakte Paare offen", num(count("exact"))),
                ("Ähnliche Paare offen", num(count("similar"))),
                ("Quarantäne", num(q[0])),
                ("Quarantänevolumen", mb(q[1])),
                ("Aktive Aufträge", num(queued)),
            ]
        )
        + "</div>"
    )
    text += (
        '<div class="warn">Modus: '
        + esc(os.getenv("LIBRARY_MODE", "managed"))
        + " · Schreibdienst: "
        + (
            "zuletzt erreichbar"
            if C.flag("WRITE_ENABLED") and C.writer_ready()
            else "nicht bereit"
            if C.flag("WRITE_ENABLED")
            else "aus"
        )
        + ". Keine automatische endgültige Löschung. Schreibfreigabe und Auto-Ordner findest du unter Einstellungen. Quarantäne auf demselben Volume spart noch keinen Speicherplatz. Synology-Photos-Alben und Freigaben können durch Verschieben betroffen sein.</div>"
    )
    text += (
        '<div class="panel"><h3>Scan starten</h3>'
        + form("scan", "exact", "Exakter Scan")
        + form("scan", "full", "Vollscan / Fortsetzung (ML)")
        + form("pause", "", "Pause")
        + form("resume", "", "Fortsetzen")
        + '<p class="muted">Aufträge werden nacheinander verarbeitet. Vollscan kann viele Stunden dauern. Seite zum Aktualisieren neu laden.</p>'
    )
    text += (
        "<p>Visuelle Suche: "
        + (
            "abgeschlossen (ML-Kandidaten heuristisch)"
            if C.setting(c, "visual_complete") == "1"
            else "unvollständig / Fortsetzung nötig"
        )
        + " · Pause: "
        + esc(C.setting(c, "paused", "0"))
        + "</p>"
    )
    if C.staging_enabled():
        text += '<p><a class="button" href="/reviewed">Geprüfte Fotos an Synology Photos übergeben →</a></p>'
    if C.flag("WRITE_ENABLED") and not C.writer_ready():
        text += '<div class="warn">Writer nicht erreichbar. Profil write und JOB_SECRET prüfen. <a href="/logs?service=writer">Writer-Protokoll</a></div>'
    if C.setting(c, "visual_retry") == "1":
        text += '<div class="warn">Bild im Vergleich nicht mehr lesbar oder geändert. Bitte nach Ende des Uploads erneut scannen.</div>'
    if C.setting(c, "visual_limit") == "1":
        text += '<div class="warn">Grenze offener Prüfkandidaten erreicht. Paare prüfen und danach einen Vollscan starten.</div>'
    if c.execute("SELECT 1 FROM moves WHERE status='attention' LIMIT 1").fetchone():
        text += '<div class="warn">Unklarer Dateivorgang. Journal und Sicherungen prüfen.</div>'
    if latest and latest["status"] == "running":
        text += '<p><a class="button" href="/">Fortschritt aktualisieren</a></p>'
    if latest:
        text += f"<p><b>Letzter Scan:</b> {esc(latest['mode'])} / {esc(latest['status'])} · {dt(latest['started'])}</p><p>{esc(latest['summary'])}</p>"
    return text + "</div>"


def pager(path, page, total, params=None, size=12):
    params = params or {}

    def link(n):
        return path + "?" + urlencode({**params, "page": n})

    return (
        '<div class="pager">'
        + (
            f'<a class="button" href="{esc(link(page - 1))}">← Zurück</a>'
            if page > 1
            else "<span></span>"
        )
        + f"<span>Seite {page} · {num(total)} Einträge</span>"
        + (
            f'<a class="button" href="{esc(link(page + 1))}">Weiter →</a>'
            if page * size < total
            else "<span></span>"
        )
        + "</div>"
    )


def photo(r, pid, side, can_select, role="", large=False):
    w, h = r["width"], r["height"]
    quality = r["quality"]
    sharp = r["sharp"]
    name = side.upper()
    mark = {
        "keep": "Behalten · Vorschlag",
        "other": "Alternative · prüfen",
        "": "Manuell vergleichen",
    }[role]
    src = f"/preview?pair={esc(pid)}&amp;side={side}"
    href = f"/compare?pair={esc(pid)}"
    if large:
        src += "&amp;large=1"
        href = src
    label = "Einzelansicht" if large else "Beide vergleichen"
    return (
        f'<div class="photo {role}"><div class="shot"><h3>Foto {name}<span class="mark">{mark}</span></h3>'
        f'<a class="frame" data-zoom="{C.hover_zoom()}" href="{href}" aria-label="{label} · Foto {name}"><img loading="{"eager" if large else "lazy"}" src="{src}" alt="Foto {name} · Vorschau nicht verfügbar"><span class="zoom-label">{label}</span></a></div><div class="facts"><b class="fact-label">Foto {name}</b>'
        f'<p class="path">{esc(r["path"])}</p><p>{mb(r["size"])} · {num(w)} × {num(h)} px</p>'
        f'<div class="details">BRISQUE (niedriger oft besser) <b>{esc(quality if quality is not None else "–")}</b> · Schärfe (höher oft besser) <b>{esc(sharp if sharp is not None else "–")}</b><br>EXIF {"vorhanden" if r["exif"] else "–"} · {esc(r["error"] or "")}</div>'
        + (
            form(
                "move",
                pid,
                f"{name} " + ("in Quarantäne" if C.staging_enabled() else "als Sicherung kopieren"),
                side,
                True,
            )
            if can_select
            else '<span class="tag">Nur Ansicht</span>'
        )
        + "</div></div>"
    )


def pair_view(c, r, large=False):
    kind = r["kind"]
    a, b = [
        c.execute("SELECT * FROM files WHERE path=?", (r[side],)).fetchone() for side in ("a", "b")
    ]
    reduced = ""
    if a["width"] and b["width"]:
        ap = a["width"] * a["height"]
        bp = b["width"] * b["height"]
        if min(ap, bp) < max(ap, bp) * 0.8:
            reduced = " · geringere Pixelzahl " + ("A" if ap < bp else "B")
    tag = (
        "SHA-256 identisch"
        if kind == "exact"
        else f"Hamming {r['distance']}/64 · Farbe {r['color_distance']} · ML-Kosinus {r['ml_similarity']}{reduced}"
    )
    preferred = recommend(a, b)
    favorite = "a" if preferred.startswith("A:") else "b" if preferred.startswith("B:") else ""
    if kind == "exact":
        favorite = "a" if C.priority(a) < C.priority(b) else "b"
        preferred += (
            f" Referenz {favorite.upper()} nach Ordner- und Pfadregel, gleiche Bildqualität."
        )
    protected = C.prefixes("PROTECTED_DIRS")
    if favorite and C.below((b if favorite == "a" else a)["path"], protected):
        favorite = ""
        preferred += " Geschützten Pfad beachten."
    text = f'<section class="pair {"large" if large else ""}"><span class="tag">{esc(tag)}</span><p><b>Qualitätsvorschlag:</b> {esc(preferred)}</p><div class="compare">'
    for side, row, ref in (("a", a, b), ("b", b, a)):
        role = ("keep" if favorite == side else "other") if favorite else ""
        text += photo(row, r["id"], side, C.eligible(kind, row["path"], ref["path"]), role, large)
    hint = (
        "Grün empfiehlt das Behalten. Rot markiert die Alternative. Keine automatische Löschfreigabe."
        if favorite
        else "Keine eindeutige Auswahl."
    )
    return (
        text
        + '</div><div class="pair-footer">'
        + form("ignore", r["id"], "Beide behalten / ignorieren")
        + f'<span class="muted">{hint}</span></div></section>'
    )


def comparison(c, q):
    pair = c.execute(
        "SELECT p.*" + C.valid_pairs_sql() + " AND p.id=?", (q.get("pair", [""])[0],)
    ).fetchone()
    if not pair:
        raise ValueError("Paar nicht mehr offen. Liste aktualisieren.")
    return (
        f'<div class="meta"><h2>Bildvergleich</h2><a class="button" href="/pairs?kind={esc(pair["kind"])}">← Zur Paarliste</a></div>'
        + pair_view(c, pair, True)
    )


def pairs(c, q, page):
    kind = q.get("kind", ["exact"])[0]
    if kind not in ("exact", "similar", "review"):
        raise ValueError("Ungültiger Filter")
    sql = C.valid_pairs_sql() + " AND p.kind=?"
    args = [kind]
    group = q.get("group", [""])[0]
    search = q.get("search", [""])[0][:200]
    if group:
        sql += " AND EXISTS (SELECT 1 FROM groups g WHERE g.kind=p.kind AND g.group_id=? AND g.path=p.a)"
        args.append(group)
    if search:
        sql += " AND (instr(lower(p.a),lower(?))>0 OR instr(lower(p.b),lower(?))>0)"
        args.extend([search, search])
    total = c.execute("SELECT count(*)" + sql, args).fetchone()[0]
    rows = c.execute(
        "SELECT p.*" + sql + " ORDER BY p.distance,p.id LIMIT 12 OFFSET ?", (*args, (page - 1) * 12)
    ).fetchall()
    text = f'<h2>{"Exakte Duplikate" if kind == "exact" else "Visuelle Prüfkandidaten"}</h2><p class="muted">A und B sind unterschiedliche Dateien. Prüfe beide Dateien vor der Auswahl. Ähnlichkeit und Qualität sind keine sichere Aussage über ein Original.</p>'
    text += (
        '<form method="get" action="/pairs"><input type="hidden" name="kind" value="'
        + esc(kind)
        + '"><input name="search" placeholder="Dateiname / Pfad" value="'
        + esc(search)
        + '"><button>Suchen</button></form>'
    )
    text += pager("/pairs", page, total, {"kind": kind, "group": group, "search": search})
    for r in rows:
        text += pair_view(c, r)
    if not rows:
        text += '<div class="panel">Keine offenen Paare auf dieser Seite.</div>'
    return text + pager("/pairs", page, total, {"kind": kind, "group": group, "search": search})


def quarantine(c, page):
    total = c.execute("SELECT count(*) FROM moves").fetchone()[0]
    rows = c.execute(
        "SELECT * FROM moves ORDER BY created DESC,id LIMIT 30 OFFSET ?", ((page - 1) * 30,)
    ).fetchall()
    text = '<h2>Quarantäne und Wiederherstellung</h2><div class="warn">Keine Löschung durch PDC. Externe Kopien bleiben auch nach Wiederherstellung erhalten. Nur isolierte Importe können automatisch zurückverschoben werden. Wiederherstellung überschreibt niemals vorhandene Dateien. Status attention: Dateivorgang manuell prüfen.</div><div class="scroll"><table><tr><th>Originalpfad / Quarantänepfad</th><th>Status / Datum</th><th>Größe</th><th>Aktion</th></tr>'
    for r in rows:
        action = (
            form("restore", r["id"], "Wiederherstellen")
            if r["status"] == "quarantined" and r["mode"] == "staging" and C.staging_enabled()
            else "–"
        )
        text += f'<tr><td class="path">{esc(r["original"])}<br><span class="muted">{esc(r["stored"])}</span><br>Referenz: {esc(r["keeper"])}<br>{esc(r["note"])}</td><td>{esc(r["status"])}<br>{dt(r["created"])}</td><td>{mb(r["size"])}<br><a href="/qpreview?id={esc(r["id"])}">Sicherung ansehen</a></td><td>{action}</td></tr>'
    return text + "</table></div>" + pager("/quarantine", page, total, size=30)


def errors(c, page):
    total = c.execute(
        "SELECT count(*) FROM files WHERE present=1 AND error IS NOT NULL"
    ).fetchone()[0]
    rows = c.execute(
        "SELECT path,error FROM files WHERE present=1 AND error IS NOT NULL ORDER BY path LIMIT 50 OFFSET ?",
        ((page - 1) * 50,),
    ).fetchall()
    return (
        '<h2>Analysefehler</h2><p>RAW-Dateien erhalten nur einen SHA-256-Hash; nicht dekodierbare oder zu große Bilder können hier erscheinen.</p><div class="scroll"><table><tr><th>Datei</th><th>Fehler</th></tr>'
        + "".join(
            f'<tr><td class="path">{esc(r["path"])}</td><td>{esc(r["error"])}</td></tr>'
            for r in rows
        )
        + "</table></div>"
        + pager("/errors", page, total, size=50)
    )


def jobs(c, page):
    total = c.execute("SELECT count(*) FROM jobs").fetchone()[0]
    rows = c.execute(
        "SELECT * FROM jobs ORDER BY id DESC LIMIT 40 OFFSET ?", ((page - 1) * 40,)
    ).fetchall()
    runs = c.execute("SELECT * FROM runs ORDER BY started DESC,rowid DESC LIMIT 10").fetchall()
    text = (
        '<h2>Scanprotokoll</h2><div class="scroll"><table><tr><th>Start</th><th>Modus / Status</th><th>Ergebnis</th></tr>'
        + "".join(
            f"<tr><td>{dt(r['started'])}</td><td>{esc(r['mode'])} / {esc(r['status'])}</td><td>{esc(r['summary'])}</td></tr>"
            for r in runs
        )
        + '</table></div><h2>Aufträge</h2><div class="scroll"><table><tr><th>ID / Datum</th><th>Aktion</th><th>Status</th><th>Ergebnis</th></tr>'
    )
    for r in rows:
        ref = (
            f'<a href="/reviewed?job={r["id"]}">#{r["id"]}</a>'
            if r["action"] == "export"
            else f"#{r['id']}"
        )
        text += f"<tr><td>{ref}<br>{dt(r['created'])}</td><td>{esc(r['action'])} {'(automatisch)' if r['automatic'] else ''}</td><td>{esc(r['status'])}</td><td>{esc(r['message'])}</td></tr>"
    return text + "</table></div>" + pager("/jobs", page, total, size=40)


def preview(c, q):
    pid = q.get("pair", [""])[0]
    side = q.get("side", [""])[0]
    if side not in ("a", "b"):
        raise ValueError("Ungültige Seite")
    r = c.execute("SELECT * FROM pairs WHERE id=? AND active=1", (pid,)).fetchone()
    if r is None:
        raise FileNotFoundError()
    f = c.execute(
        "SELECT * FROM files WHERE path=? AND sha=? AND present=1", (r[side], r["sha_" + side])
    ).fetchone()
    if f is None:
        raise FileNotFoundError()
    limit = 1280 if q.get("large", ["0"])[0] == "1" else 640
    with C.open_photo(C.PHOTOS, f["path"]) as stream:
        sig = C.signature(os.fstat(stream.fileno()))
        if sig != C.row_sig(f):
            raise FileNotFoundError()
        return cached_preview(f["path"], sig, limit)


@functools.lru_cache(maxsize=32)
def cached_preview(path, sig, limit):
    with C.open_photo(C.PHOTOS, path) as stream:
        if C.signature(os.fstat(stream.fileno())) != sig:
            raise FileNotFoundError()
        with DECODE_LOCK:
            rgb, _, _, _ = Q.decode(stream, limit)
        buf = io.BytesIO()
        Image.fromarray(rgb).save(buf, format="JPEG", quality=84)
        if C.signature(os.fstat(stream.fileno())) != sig:
            raise FileNotFoundError()
        return buf.getvalue()


def recommend(a, b):
    # Transparent heuristic, never used for automatic moves.
    if a["sha"] == b["sha"]:
        return "Gleicher Inhalt – Ordner und Albumkontext entscheiden."
    if not all(r["width"] and r["height"] for r in (a, b)):
        return "Keine belastbare Empfehlung (fehlende Bilddaten)."
    ap = a["width"] * a["height"]
    bp = b["width"] * b["height"]
    if ap > 1.3 * bp and a["exif"] and not b["exif"]:
        return "A: mehr Pixel und EXIF; mögliche Hochskalierung prüfen."
    if bp > 1.3 * ap and b["exif"] and not a["exif"]:
        return "B: mehr Pixel und EXIF; mögliche Hochskalierung prüfen."

    def score(r):
        import math

        return (
            math.log2(r["width"] * r["height"]) * 2
            + (2 if r["exif"] else 0)
            + (100 - r["quality"]) / 20
            if r["quality"] is not None
            else None
        )

    x, y = score(a), score(b)
    if x is None or y is None or abs(x - y) < 1:
        return "Unklar – manuell vergleichen."
    return (
        "A" if x > y else "B"
    ) + ": heuristischer Vorschlag aus Pixelzahl, EXIF und BRISQUE; kein Originalnachweis."


def groups(c, q, page):
    kind = q.get("kind", ["exact"])[0]
    if kind not in ("exact", "similar"):
        raise ValueError("Gruppenfilter")
    if (kind == "similar" and C.setting(c, "groups_dirty") == "1") or (
        kind == "exact" and C.setting(c, "exact_dirty") == "1"
    ):
        return '<h2>Gruppen werden aktualisiert</h2><p>Bitte einen Vollscan abschließen. Die aktuellen Paare sind einzeln einsehbar.</p><a href="/groups?kind=exact">Exakte Gruppen</a> · <a href="/groups?kind=similar">Visuelle Prüfcluster</a>'
    n = c.execute("SELECT count(DISTINCT group_id) FROM groups WHERE kind=?", (kind,)).fetchone()[0]
    ids = c.execute(
        "SELECT group_id,count(*) AS n FROM groups WHERE kind=? GROUP BY group_id ORDER BY group_id LIMIT 12 OFFSET ?",
        (kind, (page - 1) * 12),
    ).fetchall()
    text = '<h2>Duplikatgruppen</h2><p><a href="/groups?kind=exact">Exakte Gruppen</a> · <a href="/groups?kind=similar">Visuelle Prüfcluster</a></p><p>Visuelle Gruppen sind verbundene Kandidaten, nicht zwingend paarweise identisch. Keine Gruppenlöschung.</p>'
    for r in ids:
        members = c.execute(
            "SELECT g.path FROM groups g JOIN files f ON f.path=g.path AND f.present=1 WHERE g.kind=? AND g.group_id=? ORDER BY g.path LIMIT 50",
            (kind, r["group_id"]),
        ).fetchall()
        text += (
            f'<section class="panel"><b>{r["n"]} Mitglieder (letzter Scan)</b> · <a href="{esc("/pairs?" + urlencode({"kind": kind, "group": r["group_id"]}))}">Vergleich öffnen</a><ul>'
            + "".join(f"<li>{esc(m[0])}</li>" for m in members)
            + "</ul>"
            + ("Weitere Mitglieder über die Paaransicht." if r["n"] > 50 else "")
            + "</section>"
        )
    return text + pager("/groups", page, n, {"kind": kind})


def authorize_selection(c, action, target, choice):
    C.bind_library(c)
    if C.setting(c, "paused") == "1":
        raise ValueError("Dienst pausiert")
    if action == "move":
        scan = c.execute(
            "SELECT status FROM runs ORDER BY started DESC,rowid DESC LIMIT 1"
        ).fetchone()
        if not scan or scan[0] not in ("done", "partial"):
            raise ValueError("Bitte zuerst einen vollständigen Inventarlauf abschließen")
        row = c.execute("SELECT p.*" + C.valid_pairs_sql() + " AND p.id=?", (target,)).fetchone()
        if (
            not row
            or choice not in ("a", "b")
            or not C.eligible(row["kind"], row[choice], row["b" if choice == "a" else "a"])
        ):
            raise ValueError("Auswahl nicht freigegeben")
    else:
        row = c.execute(
            "SELECT * FROM moves WHERE id=? AND mode='staging' AND status='quarantined'", (target,)
        ).fetchone()
        if not row or choice:
            raise ValueError("Wiederherstellung nicht verfügbar")
        C.check_move_record(row)
    return row


def application(env, start):
    try:
        with vault.snapshot():
            return serve_request(env, start)
    except Exception as exc:  # noqa: BLE001 - prevent credential data in diagnostics
        C.LOG.error("Konfiguration nicht verfügbar (%s)", type(exc).__name__)
        start(
            "503 Service Unavailable",
            [("Cache-Control", "no-store"), ("Content-Type", "text/plain; charset=utf-8")],
        )
        return [
            "Die privaten Einstellungen sind nicht lesbar. Bitte Ordner, Eigentümer und Berechtigungen prüfen.".encode()
        ]


def serve_request(env, start):
    nonce = secrets.token_urlsafe(24)
    context = None
    headers = [
        ("Cache-Control", "no-store"),
        ("X-Content-Type-Options", "nosniff"),
        ("X-Frame-Options", "DENY"),
        ("Referrer-Policy", "same-origin"),
        ("Permissions-Policy", "camera=(), microphone=(), geolocation=()"),
        (
            "Content-Security-Policy",
            (
                "default-src 'none'; img-src 'self'; style-src 'unsafe-inline'; "
                f"script-src 'nonce-{nonce}'; connect-src 'self'; "
                "form-action 'self'; frame-ancestors 'none'; base-uri 'none'"
            ),
        ),
    ]

    def respond(status, body, ctype="text/html; charset=utf-8", extra=()):
        if isinstance(body, str):
            body = body.encode("utf-8")
        start(
            status,
            headers + [("Content-Type", ctype), ("Content-Length", str(len(body)))] + list(extra),
        )
        return [body]

    path = env.get("PATH_INFO", "/")
    method = env.get("REQUEST_METHOD", "GET")
    secure = env.get("wsgi.url_scheme") == "https"

    def signin(message="", status="200 OK", extra=()):
        token, cookie = auth.STORE.challenge(env)
        return respond(status, login.page(token, nonce, secure, message), extra=[*extra, *cookie])

    def redirect(location, cookies=()):
        return respond("303 See Other", b"", extra=[("Location", location), *cookies])

    def denied():
        return respond("403 Forbidden", "Zugriff verweigert.", "text/plain; charset=utf-8")

    try:
        if path == "/health" and method == "GET":
            with C.db() as c:
                c.execute("SELECT 1 FROM settings LIMIT 1").fetchone()
            return respond("200 OK", "ok", "text/plain")
        if C.flag("HTTPS_REQUIRED") and not secure:
            return respond("403 Forbidden", "HTTPS erforderlich", "text/plain")
        if method not in ("GET", "POST"):
            return respond("405 Method Not Allowed", "Nur GET/POST", "text/plain")
        if method == "POST" and not auth.same_origin(env):
            return denied()

        session = auth.STORE.lookup(env)
        if path == "/login":
            if session:
                return redirect("/")
            if method == "GET":
                status = env.get("QUERY_STRING", "")
                if status == "status=changed":
                    return signin("changed")
                if status == "status=logout":
                    return signin("logout")
                return signin(
                    "expired" if status == "status=expired" or auth.STORE.has_cookie(env) else ""
                )
            try:
                fields = auth.parse_form(env, {"username", "password", "csrf"}, limit=65536)
            except auth.BadForm:
                return signin("bad", "400 Bad Request")
            result, extra = auth.STORE.login(env, fields)
            if result == "success":
                return redirect("/", extra)
            status = "429 Too Many Requests" if result == "limited" else "403 Forbidden"
            return signin(result, status, extra)

        if not session:
            if path in ("/preview", "/qpreview", "/session"):
                return denied()
            if method == "POST":
                return signin("expired", "403 Forbidden")
            if path == "/":
                return signin("expired" if auth.STORE.has_cookie(env) else "")
            return redirect("/login")

        if method == "POST":
            if path not in (
                "/settings",
                "/logout",
                "/session",
                "/action",
                "/confirm",
                "/reviewed/preview",
                "/reviewed/commit",
            ):
                return respond("405 Method Not Allowed", "Nur GET", "text/plain")
            fields = (
                {"csrf"}
                if path in ("/logout", "/session")
                else {"action", "target", "choice", "csrf", "confirm"}
            )
            if path == "/settings":
                f = auth.parse_form(env, settings.ALL, limit=131072)
            elif path in ("/reviewed/preview", "/reviewed/commit"):
                f = auth.parse_form(
                    env, {"csrf", "mode", "folder", "confirm"}, limit=262144, multiple="folder"
                )
            else:
                f = auth.parse_form(env, fields)
            if not session.valid_csrf(f.get("csrf", "")):
                return respond(
                    "403 Forbidden",
                    "Ungültiger CSRF-Token. Bitte Seite neu laden.",
                    "text/plain; charset=utf-8",
                )
            if path == "/logout":
                return redirect("/login?status=logout", [auth.STORE.logout(env)])
        elif path == "/logout":
            return respond("405 Method Not Allowed", "Nur POST", "text/plain")

        # Health checks, preview images and status polling never renew the idle timer.
        interactive = method == "POST" or path in (
            "/",
            "/pairs",
            "/quarantine",
            "/groups",
            "/jobs",
            "/errors",
            "/compare",
            "/logs",
            "/reviewed",
            "/settings",
        )
        if interactive and not auth.STORE.touch(env, session):
            return denied()
        if path == "/session":
            seconds = max(0, math.ceil(session.remaining(time.monotonic())))
            return respond("200 OK", str(seconds), "text/plain")

        context = _REQUEST.set((session, nonce))
        q = parse_qs(env.get("QUERY_STRING", ""), max_num_fields=12)
        if path == "/settings":
            tab = q.get("tab", ["view"])[0] if method == "GET" else f.get("tab", "")
            if tab not in settings.SECTIONS:
                return denied()
            if method == "GET":
                return respond(
                    "200 OK",
                    layout(
                        "Einstellungen",
                        settings_ui.render(env, tab, csrf(), q.get("status", [""])[0]),
                    ),
                )
            if not vault.active():
                return denied()
            try:
                result = settings.change(env, session, f)
            except PermissionError:
                return denied()
            except ValueError as exc:
                return respond(
                    "400 Bad Request",
                    layout("Einstellungen", settings_ui.render(env, tab, csrf(), error=str(exc))),
                )
            if isinstance(result, bytes):
                name = "pdc-staging.env" if b"LIBRARY_MODE='staging'" in result else "pdc.env"
                return respond(
                    "200 OK",
                    result,
                    "text/plain; charset=utf-8",
                    [("Content-Disposition", f'attachment; filename="{name}"')],
                )
            if result == "signin":
                return redirect("/login?status=changed", [auth.STORE.logout(env)])
            return redirect("/settings?" + urlencode({"tab": tab, "status": result}))
        if method == "POST" and path in ("/reviewed/preview", "/reviewed/commit"):
            if not R.enabled():
                return denied()
            selected = R.selection(f.get("mode", ""), f.get("folder", []))
            with C.db() as c:
                c.execute("BEGIN IMMEDIATE")
                if path == "/reviewed/preview":
                    token, plan, examples = R.approval(c, selected, csrf())
                    return respond(
                        "200 OK",
                        layout(
                            "Übergabe prüfen", views.reviewed_preview(token, plan, examples, csrf())
                        ),
                    )
                R.approval(c, selected, csrf(), f.get("confirm", ""))
            return redirect("/reviewed")
        if method == "POST" and path in ("/action", "/confirm"):

            def value(k):
                return f.get(k, "")

            action, target, choice = value("action"), value("target"), value("choice")
            if action in ("move", "restore") and (
                not C.flag("WRITE_ENABLED") or not C.writer_ready()
            ):
                raise ValueError("Schreibdienst deaktiviert oder nicht erreichbar")
            if action in ("move", "restore") and path == "/confirm":
                with C.db() as c:
                    c.execute("BEGIN IMMEDIATE")
                    r = authorize_selection(c, action, target, choice)
                    selected = r[choice] if action == "move" else r["original"]
                    token = C.confirmation(c, action, target, choice)
                picture = (
                    f'<img style="max-width:100%;max-height:420px" src="/preview?pair={esc(target)}&amp;side={esc(choice)}"><p>Referenz: {esc(r["b" if choice == "a" else "a"])}</p>'
                    if action == "move"
                    else f'<img style="max-width:100%;max-height:420px" src="/qpreview?id={esc(target)}">'
                )
                return respond(
                    "200 OK",
                    layout(
                        "Bestätigung",
                        "<h2>Aktion bestätigen</h2>"
                        + picture
                        + f'<p class="warn">{esc(selected)} · '
                        + (
                            "Wiederherstellung am Originalpfad. Die Sicherung bleibt erhalten."
                            if action == "restore"
                            else "Isolierter Import. Ausgewähltes Bild wird verschoben und gesichert."
                            if C.staging_enabled()
                            else "Nur Sicherungskopie. Das Original bleibt unverändert."
                        )
                        + "</p>"
                        + form(action, target, "Verbindlich bestätigen", choice, True, token)
                        + '<a href="/">Abbrechen</a>',
                    ),
                )
            if path != "/action":
                raise ValueError("Ungültiger Bestätigungspfad")
            with C.db() as c:
                c.execute("BEGIN IMMEDIATE")
                if (
                    action not in ("pause", "resume")
                    and c.execute(
                        "SELECT 1 FROM jobs WHERE action='export' AND status IN ('queued','running') LIMIT 1"
                    ).fetchone()
                ):
                    raise ValueError("Bitte zuerst die Übergabe abschließen.")
                if action in ("move", "restore"):
                    authorize_selection(c, action, target, choice)
                    C.confirmation(c, action, target, choice, value("confirm"))
                if action in ("pause", "resume"):
                    C.set_setting(c, "paused", "1" if action == "pause" else "0")
                elif action == "scan" and target in ("exact", "full"):
                    C.enqueue(c, "scan", target)
                elif action in ("move", "ignore"):
                    r = c.execute(
                        "SELECT p.*" + C.valid_pairs_sql() + " AND p.id=?", (target,)
                    ).fetchone()
                    if not r:
                        raise ValueError("Paar nicht mehr offen")
                    if action == "move" and choice in ("a", "b"):
                        if not C.enqueue(c, "move", target, choice):
                            raise ValueError("Auftrag bereits vorhanden")
                    elif action == "ignore":
                        # Writer re-checks decision; if running, do not claim cancellation.
                        if c.execute(
                            "SELECT 1 FROM jobs WHERE action='move' AND target=? AND status='running'",
                            (target,),
                        ).fetchone():
                            raise ValueError("Auftrag läuft bereits")
                        if r["kind"] == "similar":
                            C.set_setting(c, "groups_dirty", 1)
                        c.execute("UPDATE pairs SET decision='ignored' WHERE id=?", (target,))
                        c.execute(
                            "UPDATE jobs SET status='cancelled',finished=?,message='Ignoriert' WHERE action='move' AND target=? AND status='queued'",
                            (C.now(), target),
                        )
                    else:
                        raise ValueError("Ungültige Aktion")
                elif action == "restore":
                    if not C.enqueue(c, "restore", target):
                        raise ValueError("Auftrag bereits vorhanden")
                else:
                    raise ValueError("Ungültige Aktion")
            return respond(
                "303 See Other",
                b"",
                extra=[
                    (
                        "Location",
                        "/quarantine"
                        if action == "restore"
                        else "/jobs"
                        if action in ("move", "scan")
                        else "/",
                    )
                ],
            )
        if method != "GET":
            return respond("405 Method Not Allowed", "Nur GET/POST", "text/plain")
        page = max(1, min(100000, int(q.get("page", ["1"])[0])))
        with C.db() as c:
            if path == "/qpreview":
                try:
                    m = c.execute(
                        "SELECT * FROM moves WHERE id=?", (q.get("id", [""])[0],)
                    ).fetchone()
                    if not m:
                        raise FileNotFoundError()
                    C.check_move_record(m)
                    with C.open_photo(C.QUARANTINE, m["stored"]) as f:
                        if C.digest_stream(f)[0] != m["sha"]:
                            raise ValueError("Kopie beschädigt")
                        with DECODE_LOCK:
                            rgb, _, _, _ = Q.decode(f, 640)
                        buf = io.BytesIO()
                        Image.fromarray(rgb).save(buf, format="JPEG", quality=84)
                    return respond("200 OK", buf.getvalue(), "image/jpeg")
                except Q.DECODE_ERRORS:
                    return respond(
                        "404 Not Found", "Sicherungsvorschau nicht verfügbar", "text/plain"
                    )
            if path == "/preview":
                try:
                    return respond("200 OK", preview(c, q), "image/jpeg")
                except Q.DECODE_ERRORS:
                    return respond(
                        "404 Not Found", "Vorschau nicht verfügbar", "text/plain; charset=utf-8"
                    )
            if path == "/":
                content = dashboard(c)
            elif path == "/pairs":
                content = pairs(c, q, page)
            elif path == "/compare":
                content = comparison(c, q)
            elif path == "/logs":
                content = views.logs(q)
            elif path == "/reviewed" and C.staging_enabled():
                content = views.reviewed_page(c, q, csrf(), page)
            elif path == "/groups":
                content = groups(c, q, page)
            elif path == "/quarantine":
                content = quarantine(c, page)
            elif path == "/jobs":
                content = jobs(c, page)
            elif path == "/errors":
                content = errors(c, page)
            else:
                return respond("404 Not Found", "Nicht gefunden", "text/plain")
        titles = {
            "/": "Übersicht",
            "/logs": "Protokolle",
            "/jobs": "Aufträge",
            "/quarantine": "Quarantäne",
            "/errors": "Analysefehler",
            "/groups": "Gruppen",
            "/reviewed": "Geprüfte Fotos",
            "/compare": "Bildvergleich",
            "/pairs": {
                "exact": "Exakte Duplikate",
                "similar": "Ähnliche Fotos",
                "review": "Weitere ML-Kandidaten",
            }.get(q.get("kind", ["exact"])[0]),
        }
        return respond("200 OK", layout(titles[path], content))
    except (UnicodeError, OverflowError):
        return respond("400 Bad Request", "Ungültige Eingabe", "text/plain; charset=utf-8")
    except ValueError as e:
        if context is None:
            return respond("400 Bad Request", "Ungültige Eingabe", "text/plain; charset=utf-8")
        return respond(
            "400 Bad Request",
            layout("Fehler", f'<div class="warn">{esc(e)}</div><a href="/">Zurück</a>'),
        )
    except Exception as e:  # noqa: BLE001 - WSGI boundary must not leak tracebacks or filenames
        C.LOG.error("Webanfrage fehlgeschlagen (%s)", type(e).__name__)
        return respond(
            "500 Internal Server Error",
            "Lokaler Anwendungsfehler. Container-Log prüfen.",
            "text/plain; charset=utf-8",
        )
    finally:
        if context is not None:
            _REQUEST.reset(context)
