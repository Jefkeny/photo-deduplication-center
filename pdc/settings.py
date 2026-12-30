"""Host mounts are operator-controlled. Only logical settings are editable live."""

import hashlib
import hmac
import json
import secrets
from html import escape as e

from . import auth
from . import core as C
from . import groups as G
from . import vault as V

VARIANTS = {
    "metadata": "Gleiche Bildpixel mit geänderten Metadaten",
    "resolution": "Kleinere Auflösung",
    "compression": "Stärker komprimierte Kopien",
    "format": "Anderes Bildformat",
}
TOPICS = {
    "exact": "Neue exakte Duplikate",
    "move": "Quarantäne abgeschlossen",
    "error": "Fehler und Sicherheitsstopps",
    "export": "Übergabe in Main abgeschlossen",
}
COLLISIONS = {
    "suffix": "Fortlaufend nummerieren",
    "time": "Dateidatum in UTC ergänzen",
    "origin": "Unterordner je Herkunft",
    "skip": "Gruppe überspringen und melden",
}
PERIODS = {
    "hourly": "Stündlich",
    "daily": "Täglich",
    "weekly": "Wöchentlich",
    "watch": "Bei Änderungen · Prüfung alle zwei Minuten",
}
DAYS = dict(
    enumerate(("Montag", "Dienstag", "Mittwoch", "Donnerstag", "Freitag", "Samstag", "Sonntag"))
)
MODE_PHRASE = "AUF EIGENE GEFAHR"
PURGE_PHRASE = "ENDGÜLTIG LÖSCHEN"


def hidden(k, v):
    return f'<input type="hidden" name="{e(k)}" value="{e(str(v))}">'


def start(csrf, action):
    return '<form method="post" action="/action">' + hidden("csrf", csrf) + hidden("op", action)


def inp(k, label, hint="", value="", kind="text", extra=""):
    return f'<label>{e(label)}<input type="{kind}" name="{k}" value="{e(str(value))}" {extra}><small>{e(hint)}</small></label>'


def select(k, label, choices, current, hint=""):
    opts = "".join(
        f'<option value="{e(str(key))}"'
        + (" selected" if val == current else "")
        + f">{e(val)}</option>"
        for key, val in choices.items()
    )
    return f'<label>{e(label)}<select name="{k}">{opts}</select><small>{e(hint)}</small></label>'


def pick(k, label, chosen, *, required=False):
    return (
        '<label class="check"><input type="checkbox" value="1" name="'
        + k
        + '"'
        + (" checked" if chosen else "")
        + (" required" if required else "")
        + "> "
        + e(label)
        + "</label>"
    )


def roots(cfg):
    values = [("Main · Pflichtfeld", cfg["roots"]["main"]["path"])]
    values.extend(("Secondary " + n[1:], r["path"]) for n, r in cfg["roots"].items() if n != "main")
    return values + [
        ("Quarantäne", (cfg["quarantine"] or {}).get("path", "Nicht eingerichtet")),
        ("Importziel in Main", (cfg["delivery"] or {}).get("path", "Nicht eingerichtet")),
    ]


def root_table(cfg):
    return "<dl>" + "".join(f"<dt>{e(a)}</dt><dd>{e(b)}</dd>" for a, b in roots(cfg)) + "</dl>"


def password():
    return inp(
        "password",
        "Aktuelles Passwort",
        "Zur Bestätigung der Änderung.",
        kind="password",
        extra='autocomplete="current-password" required',
    )


def telegram():
    return inp(
        "chat",
        "Telegram-Chat-ID · optional",
        "Numerische Kennung des Empfängers. Zusammen mit dem Token ausfüllen.",
    ) + inp(
        "token",
        "Bot-Token · optional",
        "Wird verschlüsselt gespeichert. PDC sendet nur Art und Anzahl eines Ereignisses.",
        kind="password",
        extra='autocomplete="off"',
    )


def welcome(csrf):
    return (
        "<h1>Willkommen bei PDC</h1><section><h2>Einrichtung öffnen</h2>"
        + start(csrf, "unlock")
        + inp(
            "code",
            "Einrichtungscode",
            (
                "Öffne in der File Station deinen Projektordner und dann config → ui → Einrichtungscode.txt. Kopiere nur den Code."
                if V.gui()
                else "Der Code steht in der einmaligen Ausgabe von host.py setup."
            ),
            kind="password",
            extra='required autocomplete="off"',
        )
        + "<button>Einrichtung öffnen</button></form></section>"
    )


def setup(csrf, ticket, previous=None):
    cfg = C.layout()
    text = "<h1>Willkommen bei PDC</h1><p>Richte dein lokales Konto ein. Main startet im Modus Manuell.</p>"
    text += start(csrf, "setup") + "<section><h2>1 · Konto</h2>"
    text += hidden("ticket", ticket)
    text += inp(
        "user",
        "Benutzername",
        "Für die Anmeldung an dieser PDC-Installation.",
        previous.get("user", "") if previous else "admin",
        extra="required",
    )
    for name, title in (("new", "Passwort"), ("again", "Passwort wiederholen")):
        text += inp(
            name,
            title,
            "Mindestens 16 Zeichen.",
            kind="password",
            extra='required minlength="16" autocomplete="new-password"',
        )
    text += (
        "</section><section><h2>2 · Bibliotheken prüfen</h2><strong>Main · read only, nicht verändern</strong>"
        + root_table(cfg)
    )
    text += "<p>Die Ordner werden auf dem Docker-Host bereitgestellt. Nur bestätigte Importe dürfen neue Dateien im Ziel ablegen. Die Kennungen entstehen automatisch.</p>"
    for lib, r in cfg["roots"].items():
        if lib != "main":
            text += pick(
                "auto_" + lib,
                lib + " · Exakte Kopien von Main automatisch in Quarantäne verschieben",
                bool(previous.get("auto_" + lib))
                if previous
                else not (
                    cfg.get("index") == "library" or r.get("external") or G.catalog_path(r["path"])
                ),
            )
            text += pick(
                "lock_" + lib,
                lib + " · Extern verwaltet, nur lesen",
                bool(previous.get("lock_" + lib))
                if previous
                else bool(r.get("external") or G.catalog_path(r["path"])),
            )
    text += pick(
        "confirm",
        "Ich habe die Pfade geprüft und eine unabhängige Sicherung.",
        bool(previous and previous.get("confirm")),
        required=True,
    )
    text += (
        "</section><section><h2>3 · Telegram</h2>"
        + telegram()
        + "<p>Nach dem Speichern kannst du dich sofort anmelden. Der erste Fotovergleich läuft im Hintergrund.</p>"
        + "<button>Einrichtung abschließen</button></section></form>"
    )
    return text


def page(c, csrf):
    cfg = C.layout()
    p = C.policy(c)
    status = C.setting(c, "active", "manual")
    live = status == "auto"
    a = (
        "<h1>Einstellungen</h1><section><h2>Ordner &amp; Zugriff</h2><strong>"
        + (
            "Main · Schreibzugriff des Writers aktiv"
            if live
            else "Main · read only, nicht verändern"
        )
        + "</strong>"
        + root_table(cfg)
    )
    a += "<p>Nur der Writer darf nach einer Freigabe in das Importziel schreiben. Web und Scanner bleiben schreibgeschützt.</p>"
    if V.gui():
        a += "<p>Die Ordner sind an dieses Projekt gebunden. Aus der Demo kannst du einmal zu eigenen Ordnern wechseln. Dafür das Projekt stoppen, sichern und mit den neuen Pfaden und MAIN_RO=true neu erstellen. Bereits verbundene eigene Bibliotheken bleiben geschützt.</p>"
    else:
        a += "<p>Für neue Einbindungen die Pfade auf dem Host in der .env anpassen und reconfigure ausführen.</p>"
    host_labels = {
        "PUID": "Nummer des Dienstbenutzers",
        "PGID": "Nummer seiner Gruppe",
        "WEB_BIND_IP": "Serveradresse für den Browser",
        "WEB_PORT": "Port für den Browser",
        "PDC_NETWORK": "Docker-Netz des Webdienstes",
        "FORWARDED_ALLOW_IPS": "Vertrauenswürdige Proxy-Adressen",
        "HTTPS_REQUIRED": "HTTPS erzwingen",
        "SCAN_RAM": "Maximaler Arbeitsspeicher für den Scan",
        "PID_LIMIT": "Prozessgrenze, 0 bedeutet keine Vorgabe",
        "PDC_IMAGE": "Installiertes Anwendungsimage",
    }
    a += (
        "<details><summary>Startwerte auf dem Host ansehen</summary><dl>"
        + "".join(
            "<dt>"
            + e(k)
            + "</dt><dd>"
            + e(v)
            + "<small>"
            + e(host_labels.get(k, k))
            + "</small></dd>"
            for k, v in cfg.get("startup", {}).items()
        )
        + "</dl></details>"
    )
    if V.gui():
        a += "</section>"
    else:
        a += "<details><summary>Ordneränderung vorbereiten</summary>" + start(csrf, "paths")
        for n, r in cfg["roots"].items():
            key = "MAIN" if n == "main" else "SECONDARY_" + n[1:]
            a += inp(
                key,
                key,
                "Pflichtfeld. Bestehende Bibliotheken nur nach überprüftem Umzug ändern.",
                r["path"],
                extra="required",
            )
        nxt = max([int(k[1:]) for k in cfg["roots"] if k != "main"] + [0]) + 1
        a += inp(
            "SECONDARY_" + str(nxt),
            "Weiterer Secondary-Ordner",
            "Optional. Für zusätzliche Quellen in der .env fortlaufend nummerieren.",
        )
        for field, label, ref in [
            ("QUARANTINE", "Quarantäne", "quarantine"),
            ("TARGET", "Ziel in Main", "delivery"),
        ]:
            a += inp(
                field, label, "Separater, absoluter Hostpfad.", (cfg[ref] or {}).get("path", "")
            )
        a += "<button>Pfadliste zur Prüfung herunterladen</button></form></details></section>"
    a += "<section><h2>Betriebsart von Main</h2>"
    if V.gui():
        a += "<p>Für einen Wechsel zuerst hier bestätigen. Danach innerhalb von 30 Minuten das Projekt stoppen, MAIN_RO in der .env auf false für Automatisch oder true für Manuell setzen und das Projekt im Container Manager neu erstellen. Ein einfacher Neustart übernimmt keine neuen Einbindungen.</p>"
        if C.mode_pending():
            a += '<p class="warn">Wechsel ausstehend. Dateiaktionen sind gesperrt. Zum Abbrechen eines abgelaufenen Wechsels auf Automatisch zuerst Manuell bestätigen und mit MAIN_RO=true neu erstellen.</p>'
    elif C.mode_pending():
        a += '<p class="warn">Moduswechsel ausstehend. Dateiaktionen sind blockiert. Aufgabenplaner abwarten oder den Host-Auftrag manuell anwenden.</p>'
    if not live:
        a += '<div class="danger"><h2>ACHTUNG, AUF EIGENE GEFAHR</h2><p>PDC durchsucht Main automatisch. Nach deiner Auswahl des Originals verschiebt PDC die übrigen freigegebenen Kopien in die Quarantäne. Automatisch freigegebene Secondary-Kopien können ohne Einzelbestätigung verschoben werden. Fehler können Datenverlust oder defekte Alben und Verknüpfungen verursachen.</p></div>'
    a += start(csrf, "mode") + select(
        "mode",
        "Gewünschter Modus",
        {"manual": "Manuell", "auto": "Automatisch"},
        "Automatisch" if live else "Manuell",
        (
            "Nur mit separater Quarantäne und bestätigter Änderung in der .env."
            if V.gui()
            else "Eine Änderung erstellt nur den Writer auf dem Host neu. Die Rückkehr zu Manuell sperrt Main sofort in PDC."
        ),
    )
    a += (
        password()
        + pick(
            "confirm", "Für Automatisch bestätige ich das Risiko und die geprüfte Sicherung.", False
        )
        + inp(
            "phrase", "Sicherheitsbestätigung", "Für Automatisch genau AUF EIGENE GEFAHR eingeben."
        )
        + "<button>Moduswechsel anfordern</button></form></section>"
    )
    a += (
        start(csrf, "save")
        + "<section><h2>Secondary und externer Schutz</h2><p>Ohne Automatik entscheidet der Benutzer. Extern verwaltete Ordner bleiben bei der Suche enthalten.</p>"
    )
    for lib, r in cfg["roots"].items():
        a += "<h3>" + e(lib) + " · " + e(r["path"]) + "</h3>"
        if lib != "main":
            a += pick("auto_" + lib, "Automatisch gegen Main bereinigen", lib in p["secondary"])
        a += pick("lock_" + lib, "Extern verwaltet · nur lesen", lib in p["readonly"])
    a += '</section><section><h2>Prüfplan</h2><div class="cols">'
    a += select(
        "period",
        "Häufigkeit",
        PERIODS,
        PERIODS[p["period"]],
        "Bei Änderungen wird zusätzlich stündlich abgeglichen.",
    )
    a += select(
        "weekday", "Wochentag", DAYS, DAYS[p["weekday"]], "Gilt für den wöchentlichen Scan."
    )
    for key, label, hint in [
        (
            "hour",
            "Startstunde",
            "0 bis 23, Ortszeit Berlin. Für tägliche oder wöchentliche Prüfungen.",
        ),
        (
            "age",
            "Wartezeit in Minuten",
            "1 bis 1.440. So lange müssen alle Teile einer Aufnahme unverändert sein.",
        ),
        (
            "gb",
            "GB-Grenze je Scan",
            "1 bis 100.000 GB. Bei Überschreitung ist vor der ersten Bewegung eine Freigabe erforderlich.",
        ),
        ("delay", "Pause je Bild in ms", "0 bis 1.000. Höhere Werte entlasten das System."),
        ("radius", "Ähnlichkeit", "1 bis 7. Höhere Werte liefern mehr Vorschläge."),
        ("zoom", "Vergrößerung", "Faktor 1 bis 3 beim Zeigen mit der Maus."),
    ]:
        a += inp(key, label, hint, p[key], "number", 'step="any" required')
    a += select(
        "collision",
        "Gleicher Name beim Import",
        COLLISIONS,
        COLLISIONS[p["collision"]],
        "Gilt für die ganze Gruppe. Bestehende Dateien werden nie überschrieben.",
    )
    a += (
        "</div>"
        + pick(
            "simulate",
            "Simulation · auch automatische Treffer vor dem Verschieben bestätigen",
            p["simulate"],
        )
        + "</section>"
    )
    a += "<section><h2>Erweiterte Automatik</h2><p>Standardmäßig nur bytegleiche Gruppen. Die folgenden Optionen erweitern die Auswahl für einzelne Secondary-Bilder. Auch sehr ähnliche Motive können verschiedene Fotos sein. Bei mehreren Abweichungen müssen alle betroffenen Optionen aktiviert sein.</p>"
    for key, label in VARIANTS.items():
        a += pick("v_" + key, label, key in p["variants"]) + pick(
            "risk_" + key,
            "Risiko für diese Option bei Neuaktivierung ausdrücklich akzeptieren",
            False,
        )
    a += "</section><section><h2>Quarantäne</h2>" + inp(
        "retention",
        "Aufbewahrung in Tagen",
        "0 bewahrt Dateien unbegrenzt auf. 1 bis 3.650 löscht ganze Gruppen endgültig nach Ablauf. Auch ältere Einträge sind betroffen.",
        p["retention"],
        "number",
    )
    a += pick(
        "purge", "Endgültiges Löschen nach Ablauf ausdrücklich aktivieren", p["retention"] > 0
    ) + inp(
        "purgeword",
        "Löschbestätigung",
        "Bei Aktivierung oder Änderung der Frist ENDGÜLTIG LÖSCHEN eingeben.",
    )
    a += (
        "</section><section><h2>Telegram</h2>"
        + telegram()
        + pick("forget", "Bisherigen Telegram-Zugang entfernen", False)
    )
    for k, label in TOPICS.items():
        a += pick("t_" + k, label, k in p["notify"])
    a += (
        "</section><section><h2>Änderungen bestätigen</h2>"
        + password()
        + "<button>Einstellungen speichern</button></section></form>"
    )
    a += (
        "<section><h2>Zugang ändern</h2>"
        + start(csrf, "password")
        + password()
        + inp("new", "Neues Passwort", "Mindestens 16 Zeichen.", kind="password")
        + inp("again", "Neues Passwort wiederholen", kind="password")
        + "<button>Passwort ändern</button></form></section>"
    )
    return a


def need(test, text):
    if not test:
        raise ValueError(text)


def reservation(c):
    value = C.setting(c, "setup_form")
    if value:
        expires, owner, proof = json.loads(value)
        if 0 < expires - C.now() <= auth.LOGIN_TTL:
            return owner, proof, expires
    return None


def reserve(c, csrf, code):
    """Only store a short-lived proof. Never return the setup code to the browser."""
    cfg = C.layout()
    need(
        not reservation(c)
        and not C.setting(c, "setup")
        and not (V.home() / "ui/settings.json").exists(),
        "Einrichtung bereits geöffnet oder abgeschlossen.",
    )
    need(
        hmac.compare_digest(cfg["bootstrap"], hashlib.sha256(code.encode()).hexdigest()),
        "Einrichtungscode prüfen.",
    )
    return issue_ticket(c, csrf, C.now() + auth.LOGIN_TTL)


def issue_ticket(c, csrf, expires):
    ticket = secrets.token_urlsafe(32)
    proof = C.fingerprint([C.layout()["bootstrap"], csrf, ticket])
    C.set_setting(c, "setup_form", C.canonical([expires, C.fingerprint(csrf), proof]))
    return ticket


def valid_ticket(lease, csrf, ticket):
    return bool(
        lease
        and ticket
        and hmac.compare_digest(lease[1], C.fingerprint([C.layout()["bootstrap"], csrf, ticket]))
    )


def initial(c, f):
    cfg = C.layout()
    need(
        not (V.home() / "ui/settings.json").exists() and not C.setting(c, "setup"),
        "Bereits eingerichtet.",
    )
    need(
        valid_ticket(reservation(c), f.get("csrf", ""), f.get("ticket", "")),
        "Die Freigabe für dieses Formular ist abgelaufen.",
    )
    need(f.get("confirm") == "1", "Bitte bestätige die Pfade und die Sicherung.")
    need(f.get("new") == f.get("again"), "Die Passwörter stimmen nicht überein.")
    rec = V.login_record(f.get("user", ""), f.get("new", ""))
    telegram = V.telegram_record(f.get("token", ""), f.get("chat", ""))
    p = dict(C.DEFAULT, notify=list(TOPICS) if telegram["token"] else [])
    rules(cfg, p, f)
    V.protect("telegram", telegram)
    C.save_policy(c, p)
    V.save("ui", rec)
    C.set_setting(c, "setup_form", "")
    C.set_setting(c, "setup", 1)
    C.event(c, "Einrichtung bestätigt · Main manuell")
    if V.gui():
        # Commit before invalidating the one-time file. A successful account blocks setup.
        c.commit()
        try:
            V.put(
                V.home() / "ui/Einrichtungscode.txt",
                b"Einrichtung abgeschlossen. Code ungueltig.\n",
            )
        except OSError:
            C.LOG.warning("Einrichtung abgeschlossen. Verbrauchte Codedatei nicht aktualisiert.")


def rules(cfg, p, f):
    p["readonly"] = [
        k
        for k, r in cfg["roots"].items()
        if f.get("lock_" + k) or r.get("external") or G.catalog_path(r["path"])
    ]
    p["secondary"] = [
        k for k in cfg["roots"] if k != "main" and k not in p["readonly"] and f.get("auto_" + k)
    ]


def update(c, f):
    p = C.policy(c)
    cfg = C.layout()
    rules(cfg, p, f)
    need(not C.mode_pending(), "Den Moduswechsel zuerst abschließen.")
    need(
        C.setting(c, "active") != "auto" or "main" not in p["readonly"],
        "Für externen Schutz zuerst auf Manuell wechseln.",
    )
    for k, lo, hi in [
        ("age", 1, 1440),
        ("gb", 1, 100000),
        ("hour", 0, 23),
        ("weekday", 0, 6),
        ("delay", 0, 1000),
        ("radius", 1, 7),
        ("zoom", 1, 3),
    ]:
        try:
            v = float(f[k]) if k == "zoom" else int(f[k])
        except (ValueError, KeyError):
            raise ValueError("Zahlenfelder vollständig ausfüllen.") from None
        need(lo <= v <= hi, "Wert außerhalb des Bereichs · " + k)
        p[k] = v
    for k, opts in [("period", PERIODS), ("collision", COLLISIONS)]:
        need(f.get(k) in opts, "Auswahl prüfen.")
        p[k] = f[k]
    p["simulate"] = bool(f.get("simulate"))
    new = [k for k in VARIANTS if f.get("v_" + k)]
    for k in set(new) - set(p["variants"]):
        need(f.get("risk_" + k), "Risiko der neuen Option bestätigen.")
    p["variants"] = new
    try:
        ret = int(f.get("retention", 0))
    except ValueError:
        raise ValueError("Frist prüfen.") from None
    need(
        0 <= ret <= 3650 and bool(ret) == bool(f.get("purge")),
        "Löschschalter und Frist gemeinsam setzen. Zum Abschalten 0 eintragen.",
    )
    if ret and (
        ret != p["retention"]
        or C.setting(c, "purge_consent") != C.sign(["purge", ret, cfg["revision"]])
    ):
        need(f.get("purgeword") == PURGE_PHRASE, "Löschung getrennt bestätigen.")
        C.set_setting(c, "purge_consent", C.sign(["purge", ret, cfg["revision"]]))
    if not ret:
        C.set_setting(c, "purge_consent", "")
    p["retention"] = ret
    token, chat = f.get("token", ""), f.get("chat", "")
    tg = (
        V.telegram_record(token, chat) if token or chat or f.get("forget") else V.reveal("telegram")
    )
    if f.get("forget"):
        tg = V.telegram_record("", "")
    p["notify"] = [k for k in TOPICS if tg["token"] and f.get("t_" + k)]
    V.protect("telegram", tg)
    C.save_policy(c, p)
    C.event(c, "Einstellungen geändert · erneuter Abgleich")


def change(c, f):
    cfg = C.layout()
    mode = f.get("mode")
    need(mode in ("manual", "auto"), "Ungültige Betriebsart.")
    if mode == "auto":
        if V.gui() and C.mode_pending() and not C.setting(c, "verified"):
            need(
                False,
                "Wechsel zuerst mit Manuell abbrechen und das Projekt mit MAIN_RO=true neu erstellen.",
            )
        need(
            C.setting(c, "verified") and C.setting(c, "reconcile") == "0",
            "Erst vollständigen Abgleich abwarten.",
        )
        need(
            f.get("phrase") == MODE_PHRASE and f.get("confirm"),
            "Sicherung und Risikohinweis bestätigen.",
        )
        need(
            cfg["quarantine"]
            and not C.offline()
            and not C.setting(c, "missing")
            and not C.setting(c, "attention"),
            "Quarantäne, Bibliotheken und Sicherheitsstopp prüfen.",
        )
        need("main" not in C.policy(c)["readonly"], "Main ist extern verwaltet.")
    epoch = C.setting(c, "epoch")
    need(epoch, "Der Writer hat noch keine Bereitschaft gemeldet.")
    token = secrets.token_hex(16)
    body = {
        "revision": cfg["revision"],
        "mode": mode,
        "epoch": epoch,
        "token": token,
        "created": C.now(),
    }
    C.set_setting(c, "verified", "")
    C.set_setting(c, "reconcile", 1)
    C.set_setting(c, "scan", 1)
    C.set_setting(c, "authorized", "")
    C.set_setting(c, "mode_signature", C.sign([mode, cfg["revision"], token]))
    c.execute("UPDATE tasks SET status='veraltet' WHERE status='queued'")
    C.event(c, "Neues Writer-Profil angefordert · " + mode)
    c.commit()
    V.put(
        V.home() / "switch/request.json",
        C.canonical({"body": body, "mac": C.sign(body, "switch")}).encode(),
    )
