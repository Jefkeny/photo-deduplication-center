"""Server-rendered forms. Fields with credentials are always write-only."""

import html

from . import options as O
from . import settings as S
from . import vault as V


def e(v):
    return html.escape(str(v), quote=True)


CSS = """
.setup{display:grid;grid-template-columns:235px minmax(0,1fr);gap:22px;align-items:start;overflow-wrap:anywhere}
.setup aside{position:sticky;top:15px;display:grid;gap:4px;padding:12px;background:#fff;border:1px solid #d5e0e6;border-radius:12px}
.setup aside a{padding:10px 12px;color:#294a63;border-radius:7px;font-size:14px;font-weight:550}
.setup aside a:hover{background:#f1f6fa}.setup aside a[aria-current]{background:#e2f2ef;color:#075d51}
.setup aside small{padding:12px 12px 3px;color:#577188;text-transform:uppercase;font-weight:700;font-size:11px;letter-spacing:.08em}
.setup h2{margin-bottom:4px}.setup h3{margin:19px 0 6px}
.setup form{display:block;margin:0}.setup .panel{padding:clamp(15px,3vw,26px)}
.setup .inputrow{display:grid;grid-template-columns:minmax(0,1fr) minmax(200px,43%);column-gap:24px;padding:18px 0;border-top:1px solid #dae5eb;align-items:center}
.setup .inputrow label{font-weight:650;font-size:15px;display:block}
.setup .inputrow small,.setup .help{display:block;color:#486177;font-size:14px;line-height:1.55;margin-top:5px}
.setup .inputrow code{color:#5d7180;font-size:11px;line-height:1.7;letter-spacing:.02em}
.setup .inputrow input,.setup .inputrow select{color:#14354b;font-size:16px;width:100%;min-width:0;background:#f9fbfc;padding:10px}
.setup .accept{display:flex;align-items:flex-start;gap:9px;font-size:14px;padding:12px 0}
.setup input[type=checkbox]{width:19px;height:19px;flex-shrink:0;accent-color:#11635b;margin:1px 0}
.setup .actions{display:flex;gap:12px;flex-wrap:wrap;align-items:center;margin-top:16px}
.setup .note{padding:12px 14px;border:1px solid #cce5dd;border-radius:9px;background:#ecf8f3;color:#0a574c;margin:12px 0;font-size:14px}
.setup .intro{margin:6px 0 19px;color:#4b6173}.setup details{padding:10px 0;font-size:14px}.setup summary{cursor:pointer;font-weight:620}
.setup .dirty{border-left:3px solid #d4892d;padding-left:10px;background:#fffbf6}
.setup .dirty small.live{color:#904510}.setup .subnav{display:flex;flex-wrap:wrap;gap:10px;margin-bottom:12px}
.setup .subnav a{text-decoration:underline;font-size:14px}.setup .fieldsection{scroll-margin:20px}
.setup li+li{margin-top:5px}.setup .panel .tag{font-weight:600;background:#eff4fa;color:#345571}
.setup fieldset{margin:0;padding:0;border:0;min-width:0}.setup .pairbuttons{display:flex;flex-wrap:wrap;gap:10px;align-items:center;margin:10px 0}
.setup .actions button,.setup .pairbuttons button{font-weight:600}
@media(max-width:850px){.setup{grid-template-columns:minmax(0,1fr);gap:12px}.setup aside{position:static;grid-template-columns:1fr 1fr;padding:6px}.setup aside a{padding:8px}.setup aside small{display:none}}
@media(max-width:590px){.setup .inputrow{grid-template-columns:minmax(0,1fr);gap:7px}.setup h2{font-size:21px}
body:has(.setup) main{padding:12px}body:has(.setup) nav a:not([href="/"]):not([href="/settings"]){display:none}
body:has(.setup) header span{display:none}body:has(.setup) header h1{font-size:18px;white-space:normal}
.setup .actions button{width:100%}}
"""
CSS += """
.setup .jump{grid-column:1/-1}.jump label{display:block;color:#38556b;font-weight:600;font-size:13px;margin:2px 6px 6px}
.jump input{width:100%;font-size:15px}.jump ul{list-style:none;padding:0;max-height:225px;overflow:auto;margin:5px 0}
.jump li{font-size:13px}.jump a{display:block;font-weight:500!important;padding:6px!important}
.jump a span{display:block;color:#597589;font:11px monospace}
.setup .inputrow:has(:target){background:#ebf7fa;border-radius:4px;padding-inline:8px}
.setup .inputrow :target{scroll-margin:32vh}
.setup button:disabled{opacity:.55;cursor:not-allowed}
@media(min-width:1200px){body:has(.setup) nav a{padding:8px 7px;font-size:12px}}
"""
SCRIPT = """
(()=> {
 const search=document.getElementById("find-setting");
 if(!search)return;
 search.parentElement.hidden=false;
 const list=document.getElementById("suggestions"),empty=document.getElementById("no-match");
 const drawer=[...list.querySelectorAll("li")];
 search.addEventListener("input",()=>{
   const q=search.value.trim().toLocaleLowerCase("de");
   list.hidden=!q;
   let found=0;
   for(const li of drawer){
     li.hidden=!q||!li.textContent.toLocaleLowerCase("de").includes(q);
     if(!li.hidden)found++;
   }
   empty.hidden=!q||found>0;
 });
 const edit=document.querySelector(".setup form:has(.primary)");
 if(edit){
   edit.addEventListener("input",()=>{
      const note=document.querySelector(".changes");
      if(note)note.hidden=false;
      for(const btn of document.querySelectorAll(".pairbuttons button"))btn.disabled=true;
   });
 }
})();
"""
ALIASES = {
    "account": (
        "WEB_PASSWORD_PATH",
        "Der Passwortprüfwert liegt im privaten Unterordner ui. Die frühere Passwortdatei wird nach der Übernahme nicht mehr benötigt.",
    ),
    "jobs": (
        "JOB_SECRET_PATH",
        "Die verschlüsselte Datei liegt in jobs. PDC verwendet den getrennten Schlüsselordner.",
    ),
    "telegram": (
        "TELEGRAM_TOKEN_PATH",
        "Die verschlüsselten Daten liegen in telegram. Ein alter Dateipfad ist nur bei der Übernahme nötig.",
    ),
}


def finder():
    choices = [
        (k, field.label, field.group if k in O.LIVE else "docker") for k, field in O.FIELDS.items()
    ]
    for tab, names in {
        "account": {"WEB_USER": "Benutzername", "WEB_PASSWORD": "Passwort"},
        "jobs": {"JOB_SECRET": "Auftragsschlüssel"},
        "telegram": {"TELEGRAM_CHAT_ID": "Telegram-Empfänger", "TELEGRAM_BOT_TOKEN": "Bot-Token"},
    }.items():
        choices.extend([(k, label, tab) for k, label in names.items()])
        choices.append((ALIASES[tab][0], "Bisheriger Dateipfad", tab))
    entries = "".join(
        f'<li><a href="/settings?tab={tab}#{"old" if k in ("WEB_PASSWORD_PATH", "TELEGRAM_TOKEN_PATH", "JOB_SECRET_PATH") else "f"}-{k}">{e(label)} <span>{k}</span></a></li>'
        for k, label, tab in choices
    )
    return (
        '<div class="jump" hidden><label for="find-setting">Einstellung suchen</label><input id="find-setting" type="search" placeholder="z. B. Zoom, Port" autocomplete="off" aria-controls="suggestions"><ul id="suggestions" hidden>'
        + entries
        + '</ul><small hidden id="no-match">Kein Treffer</small></div>'
    )


TIPS = {
    "view": "Hier passt du das Vergrößern von Bildern und die automatische Abmeldung an.",
    "schedule": "PDC prüft einmal täglich. Ist die Startzeit heute schon vorbei, kann der erste Scan gleich beginnen.",
    "analysis": "Für deine ersten Durchläufe kannst du die voreingestellten Werte behalten. Verändere immer nur einen Wert und beobachte die NAS.",
    "rules": "Ordnernamen gelten ab dem Foto- oder Importordner. Trenne mehrere Namen mit einem Semikolon. Ein Ordner schließt seine Unterordner ein.",
    "account": "Verwende ein eigenes langes Passwort für PDC. Nach einer Änderung meldet PDC alle Geräte ab.",
    "jobs": "Mit diesem Schlüssel erkennen Scanner und Writer gültige Freigaben. PDC hat ihn bei der Einrichtung angelegt. Ändere ihn nur bei Bedarf und erst nach Abschluss aller Aufträge.",
    "telegram": "Du brauchst einen eigenen Telegram-Bot. PDC kann kurze Statusmeldungen senden. Deine Fotos und ihre Pfade bleiben auf der NAS.",
    "docker": "Hier bereitest du den nächsten Start vor. PDC zeigt Änderungen vorab an. Der laufende Container behält seine Werte, bis du die Startdatei übernommen und das Projekt neu erstellt hast.",
}
MESSAGES = {
    "saved": "Änderungen gespeichert.",
    "scan": "Gespeichert. Bitte vor der nächsten Übergabe einen Vollscan abschließen.",
    "same": "Die bisherigen Werte bleiben erhalten.",
    "draft": "Entwurf gespeichert. Du kannst jetzt die Startdatei herunterladen.",
    "current": "Die Startwerte entsprechen dem laufenden Projekt.",
}
TITLES = {
    "library": "Ordner und Bibliothek",
    "services": "Dienste und Rechte",
    "network": "Netzwerk",
    "security": "HTTPS und Speicherorte",
}


def hidden(name, val):
    return f'<input type="hidden" name="{name}" value="{e(val)}">'


def start(tab, csrf, op="save"):
    return (
        '<form method="post" action="/settings" autocomplete="off">'
        + hidden("tab", tab)
        + hidden("op", op)
        + hidden("csrf", csrf)
        + hidden("rev", S.revision(tab))
    )


def row(key, label, help, control, foot="", cls=""):
    return f'<div class="inputrow {cls}"><div><label for="f-{key}">{e(label)}</label><small id="h-{key}">{e(help)}</small><code>{key if key.isupper() else ""}</code></div><div>{control}{foot}</div></div>'


def field(k, v, current=None):
    f = O.FIELDS[k]
    attr = f'id="f-{k}" name="{k}" aria-describedby="h-{k}"'
    foot = ""
    if isinstance(f.kind, dict):
        control = (
            f"<select {attr}>"
            + "".join(
                f'<option value="{e(value)}"{" selected" if value == v else ""}>{e(label)}</option>'
                for value, label in f.kind.items()
            )
            + "</select>"
        )
    else:
        extra = 'type="text" maxlength="1024"'
        if isinstance(f.kind, tuple):
            low, high = f.kind
            extra = f'type="number" inputmode="numeric" min="{low}" max="{high}" step="1" required'
            foot = f"<small>{low} bis {high}</small>"
        if f.kind == "zoom":
            extra += ' inputmode="decimal" required'
        control = f'<input {attr} {extra} value="{e(v)}">'
    dirty = current is not None and current != v
    if dirty:
        previous = f.kind.get(current, current) if isinstance(f.kind, dict) else current
        foot += f'<small class="live">Aktiv · {e(previous or "leer")}</small>'
    return row(k, f.label, f.help, control, foot, "dirty" if dirty else "")


def password(k, label, help, autocomplete="new-password"):
    return row(
        k,
        label,
        help,
        f'<input name="{k}" id="f-{k}" type="password" maxlength="512" aria-describedby="h-{k}" autocomplete="{autocomplete}" spellcheck="false" {"required" if k == "verify" else ""}>',
    )


def tick(k, label, required=False):
    return f'<label class="accept"><input type="checkbox" name="{k}" value="yes" {"required" if required else ""}> <span>{e(label)}</span></label>'


def private_form(tab):
    if tab == "account":
        name = V.account()["user"]
        return (
            row(
                "WEB_USER",
                "Benutzername",
                "Mit diesem Namen meldest du dich künftig bei PDC an.",
                f'<input id="f-WEB_USER" name="WEB_USER" value="{e(name)}" required autocomplete="username" aria-describedby="h-WEB_USER">',
            )
            + password(
                "WEB_PASSWORD",
                "Neues Passwort",
                "Mindestens 16 Zeichen. Leer lassen, wenn du nur den Namen änderst.",
            )
            + password(
                "repeat",
                "Neues Passwort wiederholen",
                "Tippe das neue Passwort zur Sicherheit ein zweites Mal ein.",
            )
        )
    if tab == "jobs":
        return (
            '<div class="note">Auftragsschlüssel eingerichtet. Der bisherige Wert bleibt verborgen.</div>'
            + tick(
                "rotate", "Einen neuen Zufallsschlüssel erzeugen. Das Feld darunter bleibt leer."
            )
            + password(
                "JOB_SECRET",
                "Eigener neuer Schlüssel",
                "Nur für einen eigenen Schlüssel aus einem Passwortmanager. Mindestens 32 Zeichen. Ein Wechsel macht alte Freigaben ungültig.",
                "off",
            )
        )
    ready = bool(V.reveal("telegram")["token"])
    sending = O.current_host()["NOTIFY_ENABLED"] == "true"
    return (
        '<div class="note">'
        + ("Zugang gespeichert" if ready else "Noch kein Zugang gespeichert")
        + " · "
        + ("Versand eingeschaltet" if sending else "Versand ausgeschaltet")
        + "</div>"
        + password(
            "TELEGRAM_BOT_TOKEN",
            "Bot-Token",
            "Dein geheimer Zugangscode von BotFather in Telegram. Bei einem vorhandenen Zugang behält ein leeres Feld den bisherigen Wert.",
            "off",
        )
        + password(
            "TELEGRAM_CHAT_ID",
            "Empfänger",
            "Die Zahlenkennung des Chats oder ein Kanalname mit @. Leer lassen, um den bisherigen Empfänger zu behalten.",
            "off",
        )
        + tick(
            "forget", "Gespeicherten Telegram-Zugang entfernen. Dazu zuerst den Versand abschalten."
        )
        + '<p class="help">Nach dem Speichern unter „Docker und NAS“ den Versand und das passende Zusatzprofil aktivieren. Mit dem Start kann PDC wartende Meldungen an den eingetragenen Empfänger schicken.</p>'
    )


def deployment(csrf):
    now = O.current_host()
    proposed = S.draft()
    n = sum(v != now[k] for k, v in proposed.items())
    staging = proposed["LIBRARY_MODE"] == "staging"
    filename = ".env.staging" if staging else ".env"
    t = f'<div class="{"warn" if n else "note"}"><b>{n} abweichende Startwerte</b>. Bei einer Änderung steht der aktive Wert unter dem orange markierten Feld.</div>'
    t += (
        '<div class="pairbuttons">'
        + start("docker", csrf, "download")
        + f"<button>Startdatei {filename} herunterladen</button></form>"
    )
    if n:
        t += start("docker", csrf, "discard") + "<button>Entwurf verwerfen</button></form>"
    t += (
        "</div><details"
        + (" open" if n else "")
        + "><summary>Wie übernehme ich die Startdatei?</summary><ol>"
    )
    t += "<li>Neue Ordner, Rechte und Netzwerk zuerst im DSM vorbereiten. Prüfe den Entwurf und die aktiven Werte.</li>"
    download = "pdc-staging.env" if staging else "pdc.env"
    t += f"<li>Die Datei <b>{download}</b> herunterladen. Alte Startdatei sichern. Die neue Datei im Projektordner als <b>{filename}</b> speichern. Der Download enthält keine Zugangsdaten.</li>"
    if proposed["PDC_TLS_CERT_PATH"]:
        t += "<li>Bei direktem HTTPS die Zusatzdatei compose.https.yml einbeziehen.</li>"
    if staging:
        t += "<li>Bei Staging den getrennten Start nach docs/STAGING.md verwenden. Den Writer separat prüfen und starten.</li>"
    else:
        t += "<li>Alle Dienste des Projekts mit der geänderten Konfiguration neu erstellen. Ein einfacher Neustart übernimmt keine neuen Docker-Werte.</li>"
    t += f"<li>PDC auf Port {e(proposed['WEB_PORT'])} öffnen und unter Docker und NAS nachsehen, ob alle Werte übernommen wurden.</li></ol></details>"
    t += '<p class="help">Ein Wechsel der Betriebsart braucht ein neues Projekt und eine eigene Einrichtung. Ordner und Schlüssel werden beim Ändern eines Pfads nicht verschoben.</p>'
    t += (
        '<div class="subnav">'
        + "".join(f'<a href="#{g}">{label}</a>' for g, label in TITLES.items())
        + "</div>"
        + start("docker", csrf)
    )
    t += '<div hidden class="warn changes" role="status">Bitte zuerst den Entwurf unten speichern. Danach kannst du die neue Startdatei herunterladen.</div>'
    for group in O.HOST_GROUPS:
        t += f'<h3 class="fieldsection" id="{group}">{TITLES[group]}</h3>' + "".join(
            field(k, proposed[k], now[k]) for k in O.names(group)
        )
    return t


def render(env, tab, csrf, notice="", error=""):
    if tab not in S.SECTIONS:
        raise ValueError("Bereich nicht vorhanden.")
    if not V.active():
        return '<div class="warn">Die privaten Einstellungsordner fehlen. Bitte die Einrichtung nach docs/README.md abschließen.</div>'
    with V.SERIAL:
        out = '<div class="setup"><aside aria-label="Einstellungsbereiche">'
        out += finder()
        for key, (title, _) in S.SECTIONS.items():
            if key in ("view", "account", "docker"):
                out += (
                    "<small>"
                    + {
                        "view": "Im Alltag",
                        "account": "Zugang und Versand",
                        "docker": "Installation",
                    }[key]
                    + "</small>"
                )
            out += (
                f'<a href="/settings?tab={key}"'
                + (' aria-current="page"' if key == tab else "")
                + ">"
                + title
                + "</a>"
            )
        title, badge = S.SECTIONS[tab]
        out += f'</aside><section class="panel"><div class="kicker">Einstellungen</div><h2>{title}</h2><span class="tag">{badge}</span>'
        if error:
            out += f'<div class="warn" role="alert">{e(error)} Die gespeicherten Werte sind unten zu sehen.</div>'
        if notice in MESSAGES:
            out += f'<div class="note" role="status">{MESSAGES[notice]}</div>'
        out += f'<p class="intro">{TIPS[tab]}</p>'
        if tab in ALIASES:
            alias, hint = ALIASES[tab]
            out += f'<details id="old-{alias}"><summary>Wo liegen meine Zugangsdaten?</summary><p>{e(hint)}</p><p>Unter Docker und NAS siehst du die Speicherorte. Der alte Eintrag <code>{alias}</code> entfällt.</p></details>'
        if tab in S.PRIVATE and not S.protected_channel(env):
            out += '<div class="warn"><b>Geschützte Verbindung erforderlich</b><p>Öffne PDC über HTTPS oder einen lokalen SSH-Tunnel. Die Schritte findest du in docs/README.md unter „Sicher verbinden“. Zugangsdaten und Ordnerschutz lassen sich dann ändern.</p></div>'
            if tab == "rules":
                out += (
                    "<fieldset disabled>"
                    + "".join(field(k, V.load("options")[k]) for k in O.names(tab))
                    + "</fieldset>"
                )
            return out + "</section></div>"
        if tab == "docker":
            out += deployment(csrf)
        else:
            out += start(tab, csrf)
            if tab in O.LIVE_GROUPS:
                current = V.load("options")
                out += "".join(field(k, current[k]) for k in O.names(tab))
            else:
                out += private_form(tab)
        if tab in S.PRIVATE:
            out += "<h3>Änderung bestätigen</h3>" + password(
                "verify",
                "Aktuelles PDC-Passwort",
                "Schützt deine Einstellungen, wenn ein anderer Mensch deinen geöffneten Browser benutzt.",
                "current-password",
            )
            out += tick(
                "confirm",
                "Ich habe die Angaben geprüft und möchte diese Änderung übernehmen.",
                True,
            )
        submit = "Startwerte als Entwurf speichern" if tab == "docker" else "Änderungen speichern"
        out += f'<div class="actions"><button class="primary">{submit}</button><a class="button" href="/settings?tab={tab}">Eingaben zurücksetzen</a></div></form></section></div>'
        return out
