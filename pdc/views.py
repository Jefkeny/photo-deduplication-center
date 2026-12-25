"""Authenticated auxiliary views. All untrusted paths and log lines are text."""

import html
from urllib.parse import urlencode

from . import core as C
from . import reviewed as R
from . import service_log


def esc(value):
    return html.escape(str(value), quote=True)


CSS = """
:root{--ink:#16334b;--blue:#126182;--border:#d4dfe8;--accent:#0f7462}
body{background:#f1f5f8;line-height:1.46;color:var(--ink)}
nav{gap:7px}nav a{font-size:13px;font-weight:550;padding:8px 9px;border-color:var(--border)}
nav a[aria-current="page"]{color:white;background:#235a77;border-color:#235a77}
nav a:hover,.button:hover,button:hover{background:#e8f4fa;border-color:#54829a}
input,select{font:inherit;border:1px solid #b6c8d5;border-radius:6px;padding:8px;max-width:100%}
:focus-visible{outline:3px solid #2376b5;outline-offset:3px}
.panel,.pair,.metric{border-color:var(--border);border-radius:12px}
h2{font-size:23px;margin-bottom:8px}.pair{padding:18px}
.pair>p{margin:8px 0 15px}.pair .tag{font-weight:550;color:#405b72}
.photo{--mark:#9cb0bf;--wash:#edf2f6;--label:#3e586c;background:#f6f8fa;position:relative}
.photo.keep{--mark:#16804d;--wash:#e0f5e9;--label:#09643c}
.photo.other{--mark:#cd3449;--wash:#ffeaed;--label:#ac2235}
.photo h3{display:flex;justify-content:space-between;align-items:center;gap:4px;flex-wrap:wrap}
.mark{font-size:13px;font-weight:650;color:var(--label);background:var(--wash);padding:4px 9px;border-radius:14px}
.frame{display:block;position:relative;cursor:zoom-in;border-radius:8px}
.frame img{display:block;pointer-events:none;border:3px solid var(--mark);border-radius:8px;
background:#e4ebf1;transition:transform .16s ease,box-shadow .16s ease}
.frame .zoom-label{position:absolute;bottom:9px;right:9px;background:#10293bdc;padding:4px 9px;border-radius:6px;color:white;font-size:12px;pointer-events:none}
.photo .path{color:#294c65;min-height:18px}
.details{font-size:13px;color:#405970;margin-bottom:12px}
.pair-footer{padding-top:12px;display:flex;gap:10px;justify-content:space-between;align-items:center;flex-wrap:wrap}
.pair-footer .muted{font-size:13px}
.large .photo img{height:clamp(280px,53vh,740px)}
main:has(.large){max-width:1680px}
main:has(.large) nav,.fact-label{display:none}
body:has(.large) header{padding:10px 20px}
body:has(.large) header h1{font-size:19px;margin:0}
body:has(.large) header span{display:none}
@media (hover:hover) and (pointer:fine){
.photo:has(.frame:hover){z-index:5}
.frame:hover img{transform:translate(var(--dx,0px),var(--dy,0px)) scale(var(--zoom,1));box-shadow:0 12px 40px #17304940}
.frame:hover .zoom-label{display:none}
}
@media(prefers-reduced-motion:reduce){.frame img{transition:none}}
.kicker{font-size:12px;letter-spacing:.08em;text-transform:uppercase;font-weight:700;color:#386b88}
.primary{padding:11px 17px;background:#126182;color:white;border:1px solid #126182;font-weight:600}
.primary:hover{background:#0d4965}
.destination{padding:12px;border-radius:8px;background:#e6f4f1;color:#075d51;overflow-wrap:anywhere}
.destination code{font-size:14px}.transfer-form{display:block;margin:16px 0 0}
.folder-list{background:#f9fbfc;border:1px solid var(--border);border-radius:8px;max-height:340px;overflow:auto;margin:12px 0}
.folder{display:flex;gap:12px;align-items:center;padding:11px;border-bottom:1px solid #e0e7eb;cursor:pointer;overflow-wrap:anywhere}
.folder:last-child{border-bottom:0}.folder:has(input:checked){background:#e0f0fb}
.folder span{margin-left:auto;font-variant-numeric:tabular-nums;font-weight:600}
.folder input{flex-shrink:0;width:18px;height:18px;accent-color:#126182}
.output{padding:15px;background:#132b3f;color:#e3f0fa;border-radius:9px;max-height:60vh;overflow:auto;white-space:pre-wrap;overflow-wrap:anywhere;font:13px/1.6 ui-monospace,monospace}
.log-tabs{display:flex;gap:6px;flex-wrap:wrap}.log-tabs .active{color:white;background:#235a77}
.samples{overflow-wrap:anywhere;font-size:14px;padding-left:22px}
.meta{display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:10px;margin-bottom:12px}
.meta h2{margin-bottom:0}
@media(max-width:720px),(max-width:960px) and (max-height:520px),(pointer:coarse) and (max-width:960px){
body:has(.large) header h1{font-size:0}
body:has(.large) header h1::after{content:"PDC";font-size:19px}
body:has(.large) header{padding:6px 12px}
body:has(.large) #signout button{font-size:13px;padding:6px 8px}
main:has(.large) .meta h2{font-size:18px}
main:has(.large) .meta{margin-bottom:7px}
main:has(.large) .button{font-size:13px;padding:6px}
.large .photo{display:contents}
.large .shot{order:1}
.large .facts{order:2;border-top:2px solid var(--mark);padding-top:7px}
.large .fact-label{display:inline;color:var(--label)}
.large .compare{gap:9px}
.large .photo h3{margin-bottom:4px}
.large .photo .path{margin:4px 0}
.large{display:flex;flex-direction:column;align-items:stretch}
.large>.tag{align-self:flex-start}
.large>.compare{order:-1}
.large>.tag,.large>p{margin-top:10px;font-size:13px}
.compare{grid-template-columns:1fr}.photo img{height:clamp(175px,29vh,275px)}
.large .photo img{height:clamp(170px,33svh,365px)}
main{padding:12px}.pair,.panel{padding:11px}.photo{padding:9px}
nav a{font-size:13px;padding:7px 9px}header{padding:15px;white-space:normal}
.pager{flex-wrap:wrap;gap:6px;align-items:center;font-size:13px}
.photo h3{font-size:15px}.mark{font-size:12px}
.panel form,form{max-width:100%}td,th{padding:6px 5px}
}
"""
SCRIPT = """
(()=>{
 const media=matchMedia('(hover:hover) and (pointer:fine)');
 for(const link of document.querySelectorAll('.frame')){
    link.addEventListener('pointerenter',e=>{
      if(!media.matches||e.pointerType==='touch')return;
      const r=link.getBoundingClientRect(),w=document.documentElement.clientWidth,h=innerHeight;
      const z=Math.max(1,Math.min(Number(link.dataset.zoom),(w-24)/r.width,(h-24)/r.height));
      const shift=(mid,length,total)=>Math.min(total-12-length/2,Math.max(12+length/2,mid))-mid;
      link.style.setProperty('--dx',(z===1?0:shift(r.x+r.width/2,r.width*z,w))+'px');
      link.style.setProperty('--dy',(z===1?0:shift(r.y+r.height/2,r.height*z,h))+'px');
      link.style.setProperty('--zoom',z);
    });
 }
 const viewer=document.querySelector('.output');
 if(viewer)viewer.scrollTop=viewer.scrollHeight;
})();
"""


def logs(q):
    service = q.get("service", ["web"])[0]
    body = service_log.tail(service)
    tabs = "".join(
        f'<a href="/logs?service={name}" class="button {"active" if name == service else ""}">{label}</a>'
        for name, label in service_log.SERVICES.items()
    )
    return f"""<div class="panel"><div class="meta"><h2>Dienstprotokolle</h2>
    <a class="button" href="/logs?service={service}">Aktualisieren</a></div>
    <p>Letzte 200 Zeilen von PDC. Die Dateien bleiben im Datenordner auch nach dem Containerwechsel erhalten.</p>
    <div class="log-tabs">{tabs}</div><pre class="output">{esc(body or "Noch keine Einträge. Dienst und Schreibrechte des Datenordners prüfen.")}</pre>
    <a href="/jobs">Scanprotokoll und Aufträge öffnen →</a></div>"""


def reviewed_page(c, q, csrf, page):
    if not C.staging_enabled():
        raise ValueError("Nur in Staging verfügbar.")
    out = f"""<section class="panel"><div class="meta"><h2>Geprüfte Fotos</h2>
    <a class="button" href="/reviewed">Aktualisieren</a></div>
    <div class="destination">Ziel in der Fotobibliothek · <code>{R.HOST}</code></div>
    <p>Übertragen werden die verbleibenden Bilder in den freigegebenen Importordnern mit ihren Unterordnern.
    Quarantäne und geschützte Ordner bleiben unberührt.</p>"""
    issues = R.blockers(c)
    empty = (
        R.enabled()
        and not c.execute("SELECT 1 FROM files WHERE present=1 LIMIT 1").fetchone()
        and c.execute("SELECT 1 FROM transfers WHERE state='done' LIMIT 1").fetchone()
        and not c.execute(
            "SELECT 1 FROM transfers WHERE state IN ('moving','attention') LIMIT 1"
        ).fetchone()
    )
    if empty:
        out += "<p>Im letzten Bestand sind keine Bilder mehr übrig. Nach einem neuen Import einen Vollscan starten.</p>"
    elif issues:
        out += (
            '<div class="warn"><b>Noch nicht bereit</b><ul>'
            + "".join(f"<li>{esc(issue)}</li>" for issue in issues)
            + '</ul><a href="/">Zur Übersicht und zum Vollscan →</a></div>'
        )
    else:
        counts, total, excluded = R.folders(c)
        out += f"<p><b>{'1 freigegebenes Bild' if total == 1 else f'{total:,} freigegebene Bilder'}</b> · {excluded} außerhalb der Freigabe oder geschützt</p>".replace(
            ",", "."
        )
        if total:
            search = q.get("search", [""])[0][:256]
            matches = sorted(
                (f for f in counts if search.casefold() in f.casefold()), key=str.casefold
            )
            token = f'<input type="hidden" name="csrf" value="{csrf}">'
            out += f"""<form method="post" class="transfer-form" action="/reviewed/preview">{token}<input type="hidden" name="mode" value="all">
            <button class="primary">{"1 Bild prüfen" if total == 1 else f"Alle {total} Bilder prüfen"}</button></form>
            <h3 style="margin-top:24px">Oder Ordner auswählen</h3>
            <form method="get" action="/reviewed"><input type="search" aria-label="Ordner filtern" name="search" value="{esc(search)}" placeholder="Ordner filtern"> <button>Filtern</button></form>
            <p class="muted">Jeder Ordner enthält seine Unterordner. Überschneidungen zählen einmal. Die Auswahl gilt für diese Seite.</p>"""
            if matches:
                out += f'<form method="post" class="transfer-form" action="/reviewed/preview">{token}<input type="hidden" name="mode" value="folders"><div class="folder-list">'
                for name in matches[(page - 1) * 250 : page * 250]:
                    out += f'<label class="folder"><input type="checkbox" name="folder" value="{esc(name)}">{esc(name)}<span>{counts[name]}</span></label>'
                out += '</div><button class="primary">Ordnerauswahl prüfen</button></form>'
            else:
                out += "<p>Keine passenden Ordner.</p>"
            for n, label in ((page - 1, "← Zurück"), (page + 1, "Weiter →")):
                if n > 0 and (n - 1) * 250 < len(matches):
                    out += f'<a class="button" href="/reviewed?{esc(urlencode({"search": search, "page": n}))}">{label}</a> '
        out += '<p class="muted">Erst nach der Vorschau und deiner Bestätigung werden Dateien verschoben.</p>'
    out += '</section><section class="panel"><h3>Übergabejournal</h3>'
    jobs = c.execute(
        "SELECT id,status,message FROM jobs WHERE action='export' ORDER BY id DESC LIMIT 10"
    ).fetchall()
    status = {
        "queued": "Vorgemerkt",
        "running": "Läuft",
        "done": "Abgeschlossen",
        "failed": "Fehlgeschlagen",
        "cancelled": "Abgebrochen",
        "moving": "In Arbeit",
        "attention": "Manuell prüfen",
        "stopped": "Gestoppt",
    }
    for item in jobs:
        done = c.execute(
            "SELECT count(*) FROM transfers WHERE job_id=? AND state='done'", (item["id"],)
        ).fetchone()[0]
        out += f"""<p><b><a href="/reviewed?job={item["id"]}">#{item["id"]} · {esc(status.get(item["status"], item["status"]))}</a></b> · {done} übertragen<br>{esc(item["message"])}</p>"""
    for r in c.execute(
        "SELECT * FROM transfers WHERE state IN ('attention','moving') ORDER BY updated DESC LIMIT 20"
    ):
        out += f'<div class="warn path">#{r["job_id"]} · {esc(r["state"])} · {esc(r["path"])}<br>Vorgang {esc(r["slot"])}</div>'
    if q.get("job"):
        jid = int(q["job"][0])
        offset = max(0, min(100000, int(q.get("offset", ["0"])[0])))
        rows = c.execute(
            "SELECT state,path FROM transfers WHERE job_id=? ORDER BY path LIMIT 51 OFFSET ?",
            (jid, offset * 50),
        ).fetchall()
        out += f'<h3>Dateien in Auftrag #{jid}</h3><ul class="samples">'
        for r in rows[:50]:
            out += f"<li>{esc(status.get(r['state'], r['state']))} · {esc(r['path'])}</li>"
        out += "</ul>"
        if offset:
            out += (
                f'<a class="button" href="/reviewed?job={jid}&amp;offset={offset - 1}">Zurück</a> '
            )
        if len(rows) > 50:
            out += (
                f'<a class="button" href="/reviewed?job={jid}&amp;offset={offset + 1}">Weiter</a>'
            )
    if not jobs:
        out += '<p class="muted">Noch keine Übergaben.</p>'
    return out + '<a href="/jobs">Alle Aufträge →</a></section>'


def reviewed_preview(token, plan, examples, csrf):
    folders = plan["folders"]
    scope = (
        "".join(f"<li>{esc(path)}</li>" for path in folders)
        or "<li>Alle freigegebenen Importordner</li>"
    )
    fields = "".join(f'<input type="hidden" name="folder" value="{esc(path)}">' for path in folders)
    sample = "".join(f"<li>{esc(path)}</li>" for path in examples)
    mode = "folders" if folders else "all"
    return f"""<section class="panel"><p class="kicker">Letzter Schritt · Staging</p>
    <h2>{plan["count"]} {"Bild" if plan["count"] == 1 else "Bilder"} verschieben?</h2>
    <p>{plan["size"] / 1048576:.2f} MiB · {plan["raw"]} RAW-Dateien mit reinem Dateivergleich</p>
    <ul class="samples">{scope}</ul><div class="destination">Ziel · <code>{R.HOST}</code></div>
    <p>Relative Pfade am Ziel, bis zu acht Beispiele</p><ul class="samples">{sample}</ul>
    <div class="warn">Die Fotos verlassen den Importordner. Eine Rücknahme über die Quarantäne ist für diese Übergabe nicht möglich.
    Vorhandene Ziele werden nicht überschrieben. Bei einem Abbruch können bereits übertragene Bilder am Ziel liegen.
    Während der Übergabe beide Ordner unverändert lassen. Freigabe fünf Minuten gültig.</div>
    <form method="post" action="/reviewed/commit">
    <input type="hidden" name="csrf" value="{csrf}"><input type="hidden" name="confirm" value="{token}">
    <input type="hidden" name="mode" value="{mode}">{fields}
    <button class="primary" type="submit">Jetzt {plan["count"]} {"Bild" if plan["count"] == 1 else "Bilder"} verschieben</button></form>
    <a href="/reviewed" class="button">Abbrechen</a></section>"""
