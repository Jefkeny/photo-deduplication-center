"""Server-rendered screens. Never accept host paths for a file action."""

import json
import time
from html import escape as e
from pathlib import Path

from . import __version__
from . import core as C
from . import plans as P
from . import settings as S
from . import writer as W
from .settings import hidden, inp, select, start

KINDS = {
    "exact": "Bytegleich",
    "bundle": "Abweichende Begleitdateien",
    "similar": "Visuell ähnlich",
    "review": "Motiv prüfen",
}
ACTIONS = {
    "move": "In Quarantäne verschieben",
    "restore": "Wiederherstellen",
    "export": "In Main übertragen",
    "auto": "Automatische Quarantäne",
    "purge": "Frist abgelaufen",
}
NAV = {
    "/": "Übersicht",
    "/pairs": "Vergleiche",
    "/import": "Übernahme",
    "/quarantine": "Quarantäne",
    "/events": "Protokoll",
    "/settings": "Einstellungen",
}
CSS = Path(__file__).with_name("dashboard.css").read_text()


def frame(page, body, csrf=None, zoom=1.8, *, refresh_setup=False):
    nav = ""
    if csrf:
        nav = (
            "<nav>"
            + "".join(
                f'<a href="{u}"'
                + (' aria-current="page"' if u == page else "")
                + ">"
                + title
                + "</a>"
                for u, title in NAV.items()
            )
            + start(csrf, "logout")
            + "<button>Abmelden</button></form></nav>"
        )
    title = NAV.get(page, "Photo Deduplication Center")
    width = "" if csrf else "narrow"
    refresh = '<meta http-equiv="refresh" content="2;url=/setup/status">' if refresh_setup else ""
    return f"""<!doctype html><html lang="de"><head><meta charset="utf-8">{refresh}<meta name="viewport" content="width=device-width, initial-scale=1"><title>{title} · PDC</title><style>{CSS}:root{{--zoom:{float(zoom)}}}</style></head>
<body><header><div><div><strong>PDC</strong><small>Photo Deduplication Center</small></div>{nav}</div></header>
<main class="{width}">{body}<footer>PDC {__version__} · Lokale Analyse · Abnahmeversion</footer></main></body></html>"""


def date(t):
    return time.strftime("%d.%m.%Y %H:%M", time.localtime(t))


def amount(n):
    return (
        f"{n / 1e9:.3f} GB"
        if n >= 10**9
        else f"{n / 1e6:.2f} MB"
        if n >= 10**6
        else f"{n / 1e3:.1f} kB"
    ).replace(".", ",")


def form(csrf, op, label, alt=False, **values):
    return (
        start(csrf, op)
        + "".join(hidden(k, v) for k, v in values.items())
        + ('<button class="alt">' if alt else "<button>")
        + e(label)
        + "</button></form>"
    )


def listing(rows, empty="Keine Einträge."):
    x = "".join("<li>" + s + "</li>" for s in rows)
    return '<ul class="items">' + x + "</ul>" if x else "<p>" + e(empty) + "</p>"


def page_no(q):
    n = q.get("p", "0")
    return min(int(n), 1000000) if n.isdecimal() and len(n) < 8 else 0


def pages(n, more, url):
    return (
        '<div class="row">'
        + (f'<a class="button alt" href="{url}p={n - 1}">Zurück</a>' if n else "")
        + (f'<a class="button alt" href="{url}p={n + 1}">Weiter</a>' if more else "")
        + "</div>"
    )


def notices(c):
    alerts = ""
    if C.mode_pending():
        alerts += '<div class="warn">Wechsel angefordert. Dateiaktionen sind bis zum Wechsel des Writers und dem nächsten Abgleich gesperrt.</div>'
    if C.setting(c, "missing"):
        alerts += (
            '<div class="danger">Bibliothek nicht vollständig erreichbar · '
            + e(C.setting(c, "missing"))
            + ". PDC prüft erreichbare Quellen weiter. Die gespeicherten Einträge bleiben erhalten. Alle Dateiaktionen sind bis zum vollständigen Abgleich gesperrt.</div>"
        )
    if C.setting(c, "attention"):
        alerts += (
            '<div class="danger">'
            + e(C.setting(c, "attention"))
            + ' <a href="/events">Protokoll und Sicherheitsstopp</a></div>'
        )
    if C.setting(c, "paused") == "1":
        alerts += '<div class="warn">Pause angefordert. Eine laufende Dateioperation wird zuerst abgesichert.</div>'
    if C.setting(c, "visual_limit") == "1":
        alerts += '<div class="warn">Grenze offener Bildvergleiche erreicht. Erst Vergleiche prüfen und anschließend erneut scannen.</div>'
    return alerts


def first_scan(c):
    if (
        C.setting(c, "last_scan")
        or C.setting(c, "paused") == "1"
        or any(C.setting(c, k) for k in ("missing", "attention"))
    ):
        return None
    if C.setting(c, "scan") == "1":
        return "Der erste Fotovergleich ist vorgemerkt. Der Scanner prüft etwa alle zehn Sekunden, ob er starten kann."
    if c.execute("SELECT 1 FROM runs WHERE status='running' LIMIT 1").fetchone():
        n = C.setting(c, "progress", "0")
        return "Der erste Fotovergleich läuft." + (
            f" Bereits geprüfte Gruppen · {n}" if n != "0" else ""
        )
    return None


FIRST_SCAN_SCRIPT = """
const message = document.getElementById('first-scan');
let remaining = 120;
async function checkScan() {
  if (document.hidden) { setTimeout(checkScan, 3000); return; }
  try {
    const response = await fetch('/scan/status', {cache:'no-store',redirect:'error'});
    if (!response.ok) throw Error();
    const data = await response.json();
    if (data.message === null) { location.replace('/'); return; }
    message.textContent = data.message;
    if (--remaining) { setTimeout(checkScan, 3000); return; }
  } catch {
    message.textContent = 'Der aktuelle Scanstatus ist nicht verfügbar.';
  }
  message.textContent += ' Bitte aktualisiere die Übersicht für den nächsten Stand.';
  document.getElementById('scan-progress').hidden = true;
}
setTimeout(checkScan, 3000);
"""


def dashboard(c, csrf, q):
    cfg = C.layout()
    mode = (
        "Automatisch · Main für den Writer freigegeben"
        if C.main_writable(c)
        else "Manuell · Main read only, nicht verändern"
    )
    a = "<h1>Übersicht</h1><p>" + mode + "</p>"
    total = c.execute("SELECT COUNT(*) FROM files WHERE present=1").fetchone()[0]
    kinds = dict(c.execute("SELECT p.kind,count(*)" + C.valid_pairs_sql() + " GROUP BY p.kind"))
    count = c.execute("SELECT count(*) FROM journal WHERE status='quarantined'").fetchone()[0]
    a += (
        '<div class="stats">'
        + "".join(
            f'<a class="tile" href="{url}">{label}<b>{n:,}</b></a>'.replace(",", ".")
            for url, label, n in [
                ("#sources", "Aufnahmen", total),
                ("/pairs?kind=exact", "Exakte Paare", kinds.get("exact", 0)),
                ("/pairs", "Offene Vergleiche", sum(kinds.values())),
                ("/quarantine", "Quarantäne", count),
            ]
        )
        + "</div>"
    )
    last = c.execute("SELECT * FROM runs ORDER BY rowid DESC LIMIT 1").fetchone()
    ok = C.setting(c, "verified") and not C.setting(c, "attention")
    first = first_scan(c)
    state = (
        "Erster Fotovergleich"
        if first
        else ("Abgleich abgeschlossen" if ok else "Abgleich oder Freigabe offen")
    )
    a += '<section><div class="row split"><h2>' + state + '</h2><a href="/">Aktualisieren</a></div>'
    if first:
        a += '<p id="first-scan" role="status">' + e(first) + "</p>"
        a += '<progress id="scan-progress" aria-label="Erster Fotovergleich"></progress>'
        a += (
            "<p>Du kannst PDC bereits verwenden. Diese Übersicht aktualisiert sich automatisch.</p>"
        )
        if cfg["roots"]["main"]["path"] == "./demo/main":
            a += "<p>PDC liest nur die Demo. Deine Fotobibliothek bleibt unberührt.</p>"
        elif cfg.get("index") == "library":
            a += "<p>Deine eigenen Ordner sind eingebunden. Der Demo-Index bleibt getrennt. Prüfe die Pfade unter Einstellungen, bevor du Dateiaktionen freigibst.</p>"
    elif last:
        text = last["summary"] or (C.setting(c, "progress", "0") + " Gruppen geprüft")
        a += "<p>" + date(last["started"]) + " · " + e(last["status"]) + "<br>" + e(text) + "</p>"
    else:
        a += "<p>Warte auf den ersten Scan.</p>"
    if not first and C.setting(c, "scan") == "1":
        a += "<p>Neuer Scan vorgemerkt.</p>"
    a += '<div class="row">' + form(csrf, "scan", "Jetzt prüfen")
    a += (
        form(csrf, "resume", "Fortsetzen", True)
        if C.setting(c, "paused") == "1"
        else form(csrf, "pause", "Pausieren", True)
    )
    a += "</div></section>"
    for r in c.execute(
        "SELECT id,status,total,n FROM plans WHERE status IN ('limit','simulation','queued') ORDER BY created DESC LIMIT 5"
    ):
        label = {
            "queued": "Auftrag freigegeben",
            "limit": "GB-Grenze überschritten",
            "simulation": "Simulation",
        }[r["status"]]
        url = f'<a href="/plan?key={r["id"]}">Auswahl prüfen</a>' if r["status"] != "queued" else ""
        a += f'<div class="warn">{label} · {r["n"]} Gruppen · {amount(r["total"])} {url}</div>'
    a += '<section id="sources"><h2>Bibliotheken</h2>'
    policy = C.policy(c)
    for k, data in cfg["roots"].items():
        n = c.execute("SELECT count(*) FROM files WHERE lib=? AND present=1", (k,)).fetchone()[0]
        access = (
            "Extern geschützt"
            if k in policy["readonly"]
            else mode
            if k == "main"
            else ("Automatik gegen Main" if k in policy["secondary"] else "Einzelfreigabe")
        )
        a += f"<p><b>{k} · {n} Aufnahmen</b><br>{e(data['path'])}<small>{access}</small></p>"
    return a + '<a href="/events">Protokoll und übersprungene Dateien</a></section>'


def media(path, url, full=False, allow=True):
    ext = Path(path).suffix.lower()
    if not allow:
        return '<div class="picture">Keine aktuelle Vorschau</div>'
    if ext in C.MOVIES:
        return (
            '<div class="picture"><video controls preload="metadata" playsinline src="'
            + url
            + '"></video></div>'
        )
    if ext in C.RAW_EXT:
        return '<div class="picture">RAW · nur Dateivergleich</div>'
    return (
        '<div class="picture"><img alt="Bildvorschau" loading="lazy" src="'
        + url
        + ("&amp;large=1" if full else "")
        + '"></div>'
    )


def rank(r):
    return (
        not r["error"],
        (r["width"] or 0) * (r["height"] or 0),
        -(r["quality"] if r["quality"] is not None else 101),
        r["sharp"] or 0,
        r["exif"] or 0,
        r["lib"] == "main",
    )


def pair(c, key, csrf, full=False):
    p, a, b = P.compare(c, key)
    link = "/compare?key=" + p["id"]
    reason = "Qualitätsvorschlag"
    if p["kind"] == "exact":
        reason = (
            "Main hat Vorrang"
            if a["lib"] != b["lib"] and "main" in (a["lib"], b["lib"])
            else "Bytegleich · Auswahl prüfen"
        )
    favorite = "a" if rank(a) >= rank(b) else "b"
    x = '<section><div class="row split"><span class="tag">' + KINDS[p["kind"]] + "</span>"
    if not full:
        x += f'<a href="{link}">Groß vergleichen</a>'
    x += '</div><div class="compare ' + ("large" if full else "pairlist") + '">'
    opts = C.policy(c)
    for side, r, opposite in [("a", a, b), ("b", b, a)]:
        prefer = side == favorite
        style = "keep" if prefer else "check"
        idx = c.execute("SELECT rowid FROM files WHERE path=?", (r["path"],)).fetchone()[0]
        pic = media(r["path"], f"/media?i={idx}&amp;sha={r['sha']}", full, not r["error"])
        if r["role"] != "video":
            pic = f'<a href="{link}">{pic}</a>'
        title = reason if prefer else "Zum Aussortieren prüfen"
        if p["kind"] in ("bundle", "review"):
            style = ""
            title = "Einzeln prüfen"
        x += f'<figure class="{style}">{pic}<figcaption><strong>{side.upper()} · {title}</strong><p>{e(r["path"])}</p>'
        files = json.loads(r["parts"])
        x += (
            "<small>"
            + amount(r["bytes"])
            + " · "
            + str(len(files))
            + " Datei(en) · "
            + date(r["mtime"] / 1e9)
            + "</small>"
        )
        if r["width"]:
            x += f"<small>{r['width']} × {r['height']} px · Schärfe {r['sharp']} · BRISQUE {r['quality'] if r['quality'] is not None else '–'}</small>"
        if len(files) > 1:
            x += "<small>Zusammengehörig · " + e(" + ".join(i["name"] for i in files)) + "</small>"
        if not C.editable(c, r, opts):
            x += "<small>" + e(r["restricted"] or "Geschützt oder nur lesbar") + "</small>"
        if (
            full
            and p["kind"] != "review"
            and C.editable(c, opposite, opts)
            and not r["restricted"]
            and C.layout()["quarantine"]
        ):
            x += form(
                csrf,
                "manual",
                side.upper() + " behalten · andere Gruppe prüfen",
                key=key,
                keep=side,
            )
            if p["kind"] == "exact":
                n = c.execute(
                    "SELECT count(*) FROM files WHERE bundle=? AND present=1", (r["bundle"],)
                ).fetchone()[0]
                if n > 2:
                    x += form(
                        csrf,
                        "group",
                        f"{side.upper()} als Original für {n} Aufnahmen prüfen",
                        True,
                        key=key,
                        keep=side,
                    )
        x += "</figcaption></figure>"
    x += "</div>"
    if full:
        x += "<p>Der Vorschlag gewichtet Auflösung, dann niedrigere BRISQUE-Werte und höhere Schärfe. Das ist kein Nachweis des Originals. Rot markiert einen Prüfkandidaten.</p>"
        if p["kind"] == "review":
            x += "<p>Reine Motivähnlichkeit. Keine Quarantäne aus diesem Vergleich.</p>"
        if p["kind"] == "bundle":
            x += '<p class="warn">Unterschiedliche Bestandteile. Prüfe jede Begleitdatei vor einer Freigabe.</p>'
    x += '<div class="row">' + form(csrf, "retain", "Beide behalten und schützen", True, key=key)
    return x + "</div></section>"


def pairs(c, csrf, q):
    kind = q.get("kind", "")
    n = page_no(q)
    if kind not in KINDS:
        kind = ""
    rows = c.execute(
        "SELECT p.id"
        + C.valid_pairs_sql()
        + (" AND p.kind=?" if kind else "")
        + " ORDER BY p.kind,p.distance,p.id LIMIT 9 OFFSET ?",
        ([kind] if kind else []) + [n * 8],
    ).fetchall()
    x = (
        '<h1>Vergleiche</h1><div class="row"><a href="/pairs">Alle</a>'
        + "".join(f'<a class="button alt" href="/pairs?kind={k}">{v}</a>' for k, v in KINDS.items())
        + "</div>"
    )
    if not rows:
        return x + "<section>Hier gibt es keine weiteren offenen Vergleiche.</section>"
    return (
        x
        + "".join(pair(c, r[0], csrf) for r in rows[:8])
        + pages(n, len(rows) > 8, "/pairs?kind=" + kind + "&amp;")
    )


def transfer(c, csrf, q):
    cfg = C.layout()
    x = "<h1>Geprüfte Dateien übernehmen</h1>"
    if not cfg["delivery"] or len(cfg["roots"]) == 1:
        return (
            x
            + "<section>Für die Übernahme Secondary, Quarantäne und Ziel auf dem Host einrichten.</section>"
        )
    choices = {
        "": "Alle Secondary-Ordner",
        **{k: k + " · " + r["path"] for k, r in cfg["roots"].items() if k != "main"},
    }
    x += (
        "<section><h2>Ziel in Main</h2><p>"
        + e(cfg["delivery"]["path"])
        + "</p><p>Erst alle offenen Vergleiche mit Secondary bearbeiten. PDC verschiebt nur freigegebene, lesbare Gruppen. „Beide behalten“ schützt vor Quarantäne und erlaubt die gewollte Übernahme.</p>"
    )
    return (
        x
        + start(csrf, "export")
        + select("source", "Quelle", choices, choices[""])
        + '<label>Unterordner · optional<textarea rows="4" name="folders"></textarea><small>Je Zeile ein relativer Ordner, etwa Urlaub/Italien. Leer übernimmt alle. Bei allen Quellen gilt die Auswahl für jede Quelle.</small></label><button>Auswahl prüfen</button></form></section>'
    )


def quarantine(c, csrf, q):
    n = page_no(q)
    rows = c.execute(
        "SELECT * FROM journal WHERE status='quarantined' ORDER BY created DESC,id LIMIT 26 OFFSET ?",
        (n * 25,),
    ).fetchall()
    return (
        "<h1>Quarantäne</h1><section><p>Die Wiederherstellung schützt die zurückgelegte Gruppe vor einer erneuten Quarantäne.</p>"
        + listing(
            f'<time>{date(r["created"])}</time><a href="/restore?mid={r["id"]}">{e(r["original"])}</a>'
            for r in rows[:25]
        )
        + "</section>"
        + pages(n, len(rows) > 25, "/quarantine?")
    )


def restore(c, csrf, mid):
    j = W.journal_row(c, mid)
    parts = json.loads(j["parts"])
    x = (
        "<h1>Wiederherstellen</h1><section><p>"
        + e(j["original"])
        + '</p><div class="compare large">'
    )
    for which, label in [("q", "In Quarantäne"), ("current", "Am bisherigen Ort")]:
        current = which == "current"
        show = True
        if current:
            try:
                with C.open_photo(C.PHOTOS, j["original"]):
                    pass
            except (OSError, ValueError):
                show = False
        pic = (
            media(j["original"], f"/media?mid={mid}&amp;which={which}", True)
            if show
            else "<p>Keine erreichbare Datei unter diesem Namen.</p>"
        )
        x += "<figure>" + pic + "<figcaption>" + label + "</figcaption></figure>"
    x += "</div><p>Gruppe · " + e(" + ".join(p["name"] for p in parts)) + "</p>"
    x += (
        start(csrf, "restore")
        + hidden("mid", mid)
        + select(
            "choice",
            "Bei vorhandenem Namen",
            {
                "suffix": "Fortlaufend nummerieren",
                "original": "Nur bei unverändert freiem Namen",
                "folder": "Anderen Unterordner wählen",
            },
            "Fortlaufend nummerieren",
            "Vorhandene Dateien bleiben erhalten.",
        )
    )
    return (
        x
        + inp(
            "folder",
            "Anderer Unterordner",
            "Relativ zur ursprünglichen Bibliothek, etwa Wiederhergestellt/2026.",
        )
        + '<div class="row"><button>Wiederherstellung prüfen</button><a href="/quarantine">Abbrechen</a></div></form></section>'
    )


def plan(c, csrf, q):
    key = q.get("key")
    r, units = P.read(c, key)
    n = page_no(q)
    x = "<h1>" + ACTIONS[r["kind"]] + "</h1><section>"
    if r["status"] not in ("preview", "limit", "simulation"):
        return x + "Auftrag ist bereits verarbeitet oder veraltet.</section>"
    x += (
        f"<p>{r['n']} Gruppen · {amount(r['total'])} · inklusive aller erkannten Begleitdateien</p>"
    )
    if r["total"] > C.policy(c)["gb"] * 10**9:
        x += '<div class="danger">Die konfigurierte GB-Grenze ist überschritten. Diese Bestätigung genehmigt die gesamte angezeigte Menge.</div>'
    if r["kind"] == "export":
        x += "<p>Ziel · " + e(C.layout()["delivery"]["path"]) + "</p>"

    def describe(u):
        if r["kind"] == "restore":
            j = W.journal_row(c, u["src"])
            return (
                e(j["original"])
                + " · "
                + e(u["folder"] if u["choice"] == "folder" else "ursprünglicher Ordner")
                + " · "
                + amount(u["size"])
            )
        row = C.linked(c, u["src"])
        names = (
            e(" + ".join(i["name"] for i in json.loads(row["parts"])))
            if row
            else "Eintrag geändert"
        )
        return (
            "<b>"
            + e(u["src"])
            + "</b> "
            + amount(u["size"])
            + "<small>"
            + names
            + ("</small><small>Bleibt · " + e(u["keep"]) if "keep" in u else "")
            + "</small>"
        )

    x += listing(describe(u) for u in units[n * 50 : n * 50 + 50]) + pages(
        n, len(units) > (n + 1) * 50, "/plan?key=" + key + "&amp;"
    )
    return (
        x
        + '<div class="warn">Die Bestätigung gilt für alle Seiten. PDC verschiebt die komplette Auswahl.</div><div class="row">'
        + form(csrf, "approve", ACTIONS[r["kind"]] + " bestätigen", key=key)
        + '<a href="/">Abbrechen</a></div></section>'
    )


def events(c, csrf, q):
    n = page_no(q)
    x = "<h1>Protokoll und Ausnahmen</h1>"
    if C.setting(c, "attention"):
        x += "<section><h2>Sicherheitsstopp</h2><p>Prüfe zuerst die Dateien auf dem Host, die Sicherung und das Journal. Unfertige Schritte werden als geprüft vermerkt. PDC entfernt keine Restdateien beim Bestätigen.</p>"
        x += (
            start(csrf, "ack")
            + S.password()
            + inp("phrase", "Nach manueller Kontrolle", "Zum Freigeben GEPRÜFT eingeben.")
            + "<button>Stopp quittieren und neu prüfen</button></form></section>"
        )
    x += (
        "<section><h2>Letzte Ereignisse</h2>"
        + listing(
            "<time>" + date(r["created"]) + "</time>" + e(r["message"])
            for r in c.execute("SELECT * FROM events ORDER BY id DESC LIMIT 40")
        )
        + "</section>"
    )
    x += (
        "<section><h2>Dateijournal</h2>"
        + listing(
            "<time>"
            + date(r["created"])
            + "</time>"
            + e(r["status"] + " · " + r["original"] + " → " + r["dest"])
            + "<small>"
            + e(r["id"])
            + "</small>"
            for r in c.execute(
                "SELECT * FROM journal ORDER BY status IN ('preparing','copied','published','retiring','purging') DESC,rowid DESC LIMIT 40"
            )
        )
        + "</section>"
    )
    rows = c.execute(
        "SELECT path,reason FROM exclusions ORDER BY path LIMIT 51 OFFSET ?", (50 * n,)
    ).fetchall()
    return (
        x
        + "<section><h2>Übersprungen oder geschützt</h2>"
        + listing(e(r["path"]) + "<small>" + e(r["reason"]) + "</small>" for r in rows[:50])
        + "</section>"
        + pages(n, len(rows) > 50, "/events?")
    )
