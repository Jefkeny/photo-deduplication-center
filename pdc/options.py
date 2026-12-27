"""Shared schema for the settings screen, setup and Compose export. No credential values."""

import ipaddress
import os
import re
from dataclasses import dataclass
from pathlib import PurePosixPath


@dataclass(frozen=True)
class Field:
    group: str
    label: str
    help: str
    default: str
    kind: object = "text"


FIELDS = {}


def add(group, key, label, help, default="", kind="text"):
    FIELDS[key] = Field(group, label, help, str(default), kind)


BOOL = {"false": "Aus", "true": "Ein"}
DAYS = {
    str(i): day
    for i, day in enumerate(
        ("Montag", "Dienstag", "Mittwoch", "Donnerstag", "Freitag", "Samstag", "Sonntag")
    )
}
add(
    "view",
    "HOVER_ZOOM",
    "Mauszoom für Bilder",
    "Fahre am PC über ein Foto. 1 zeigt die normale Größe, 1,6 macht es 60 % größer. Auf dem Handy ein Foto antippen.",
    "1.6",
    "zoom",
)
add(
    "view",
    "SESSION_IDLE_MINUTES",
    "Abmelden nach einer Pause",
    "So viele Minuten darf PDC ohne Eingabe offen bleiben. An gemeinsam genutzten PCs lieber kurz einstellen.",
    30,
    (1, 480),
)
add(
    "schedule",
    "SCAN_HOUR",
    "Täglicher Start",
    "Ab dieser Uhrzeit sucht PDC einmal am Tag nach neuen und identischen Fotos. Die Zeitzone ist Berlin.",
    2,
    {str(i): f"{i:02d}:00 Uhr" for i in range(24)},
)
add(
    "schedule",
    "FULL_SCAN_WEEKDAY",
    "Tag für den großen Vergleich",
    "An diesem Tag sucht PDC zusätzlich nach ähnlichen Motiven. Der erste und noch unvollständige Durchläufe können früher starten.",
    6,
    DAYS,
)
add(
    "schedule",
    "SCAN_DELAY_MS",
    "Pause zwischen Bildern in Millisekunden",
    "Höhere Zahlen entlasten das System. 100 bedeutet eine Zehntelsekunde Pause. 0 bedeutet keine zusätzliche Pause.",
    20,
    (0, 1000),
)
add(
    "schedule",
    "RETRY_HOURS",
    "Erneuter Versuch nach Fehlern",
    "So viele Stunden wartet PDC nach einem Lesefehler, bevor es das Foto bei einem späteren Scan erneut versucht.",
    24,
    (1, 168),
)
add(
    "analysis",
    "SIMILAR_DISTANCE",
    "Toleranz für ähnliche Fotos",
    "Eine höhere Zahl lässt mehr mögliche Treffer zu. Dann musst du mehr Paare prüfen. 6 ist der Startwert. Nach einer Änderung einen Vollscan ausführen.",
    6,
    (1, 7),
)
add(
    "analysis",
    "CV_THREADS",
    "Rechenaufgaben für die Bildanalyse",
    "1 schont das System. Mehr Aufgaben können die Bildanalyse beschleunigen, belasten aber andere Programme.",
    1,
    (1, 4),
)
add(
    "analysis",
    "MAX_IMAGE_PIXELS",
    "Größtes Bild in Bildpunkten",
    "Breite mal Höhe. 40 Millionen entsprechen 40 Megapixeln. Sehr große Bilder brauchen viel Speicher.",
    40000000,
    (10000, 80000000),
)
add(
    "analysis",
    "MAX_DECODE_MB",
    "Maximale Bilddatei in MiB",
    "PDC begrenzt die Dateigröße beim Öffnen. Große Bilder können im Arbeitsspeicher viel mehr Platz brauchen.",
    128,
    (1, 512),
)
add(
    "analysis",
    "VECTOR_RAM_MB",
    "Arbeitsspeicher für Bildmerkmale in MiB",
    "Passt die Liste der Bildmerkmale nicht hinein, nutzt PDC eine temporäre Datei. Andere Programmteile benötigen zusätzlich Speicher.",
    256,
    (8, 2048),
)
add(
    "analysis",
    "MAX_CANDIDATES",
    "Vergleichskandidaten pro Suchschritt",
    "So viele mögliche Treffer fragt PDC auf einmal ab. Kleinere Schritte sparen Speicher. Intern sind höchstens 1.024 pro Seite möglich.",
    500,
    (100, 100000),
)
add(
    "analysis",
    "MAX_VISUAL_PAIRS",
    "Vergleiche je Arbeitsabschnitt",
    "Nach so vielen Bildvergleichen speichert PDC einen Zwischenstand. Kleine Werte verkürzen die Abschnitte.",
    150000,
    (100, 1000000),
)
add(
    "analysis",
    "VISUAL_BATCHES",
    "Arbeitsabschnitte je Vollscan",
    "0 lässt PDC alle Abschnitte abarbeiten. Bei 1 endet ein Lauf nach einem Abschnitt. Starte später die Fortsetzung.",
    0,
    (0, 10000),
)
add(
    "analysis",
    "MAX_OPEN_VISUAL",
    "Offene Bildpaare begrenzen",
    "Wenn zu viele Paare auf deine Entscheidung warten, pausiert die Suche nach weiteren ähnlichen Bildern. Erst sortieren, dann fortsetzen.",
    250000,
    (100, 2000000),
)
add(
    "rules",
    "PROTECTED_DIRS",
    "Geschützte Ordner",
    "Diese Ordner samt Unterordnern dürfen weder in die Quarantäne noch ins Übergabeziel verschoben werden. Beispiel Originale;RAW.",
    "Originale;RAW",
    "dirs",
)
add(
    "rules",
    "PREFERRED_DIRS",
    "Bevorzugte Ordner",
    "Bei identischen Fotos behält PDC bevorzugt Bilder aus diesen Ordnern. Für einen festen Schutz oben eintragen.",
    "Originale",
    "dirs",
)
add(
    "rules",
    "MIN_FREE_MB",
    "Freier Speicher als Reserve in MiB",
    "Diese Reserve soll nach einem Schreibvorgang übrig bleiben. 1.024 MiB entsprechen 1 GiB.",
    512,
    (16, 1048576),
)
add(
    "rules",
    "JOB_TTL_HOURS",
    "Gültigkeit von Aufträgen in Stunden",
    "Wartet ein Schreibauftrag länger, verfällt er. Dann prüfst und bestätigst du ihn neu.",
    24,
    (1, 168),
)
add(
    "rules",
    "STAGING_DIRS",
    "Freigegebene Importordner",
    "Nur in diesen Unterordnern des getrennten Imports darf PDC Fotos verschieben. Gib z. B. Import ein. In Managed leer lassen.",
    "",
    "dirs",
)
add(
    "rules",
    "STAGING_MIN_AGE",
    "Mindestalter im Import in Sekunden",
    "Eine gerade geänderte Datei muss vor dem Verschieben warten. 300 entspricht fünf Minuten. Uploads vorher beenden.",
    300,
    (0, 86400),
)
add(
    "rules",
    "AUTO_QUARANTINE",
    "Identische Kopien automatisch aussortieren",
    "Nur im getrennten Import mit Writer. Verschiebt geeignete exakte Kopien ohne einzelne Rückfrage in die Quarantäne. Die Übergabe an Photos bleibt manuell.",
    "false",
    BOOL,
)
add(
    "rules",
    "AUTO_DIRS",
    "Ordner für die Automatik",
    "Nur hier darf die Automatik arbeiten. Der Ordner muss zum freigegebenen Import gehören. Beispiel Import/Handy.",
    "",
    "dirs",
)
add(
    "rules",
    "AUTO_SAME_FOLDER_ONLY",
    "Nur innerhalb desselben Ordners",
    "Ein beschränkt die Automatik auf Kopien im selben Ordner wie das behaltene Foto. Beim ersten Test eingeschaltet lassen.",
    "true",
    BOOL,
)
add(
    "rules",
    "AUTO_MAX_PER_SCAN",
    "Automatische Aufträge je Scan",
    "Begrenzt die Zahl automatisch aussortierter Kopien. Für einen Test 1 einstellen. 0 verhindert automatische Aufträge.",
    100,
    (0, 10000),
)

add(
    "library",
    "LIBRARY_MODE",
    "Betriebsart",
    "Managed liest deine bestehende Fotobibliothek. Staging bearbeitet einen getrennten Import. Jede Betriebsart braucht ein eigenes Projekt mit eigener Datenbank.",
    "managed",
    {"managed": "Managed · bestehende Fotos", "staging": "Staging · getrennter Import"},
)
add(
    "library",
    "LIBRARY_ID",
    "Name der Bibliothek",
    "Diese Kennung verbindet die Fotos mit ihrem Index. Verwende für jede Bibliothek eine eigene Kennung und einen eigenen Datenordner.",
    "shared-photos",
)
add(
    "library",
    "PHOTO_DIR",
    "Fotoordner auf dem Server",
    "Hier sucht PDC nach Bildern. Ein möglicher Fotoordner ist /volume1/photo. Im Staging nur den getrennten Importordner angeben.",
    "/volume1/photo",
    "path",
)
add(
    "library",
    "QUARANTINE_DIR",
    "Quarantäne",
    "Dort sichert PDC aussortierte Fotos. Wähle einen eigenen Ordner außerhalb deiner Fotobibliothek.",
    "/volume1/photo-quarantine",
    "path",
)
add(
    "library",
    "DATA_DIR",
    "Datenbank und Protokolle",
    "Dort merkt sich PDC Vergleiche und Entscheidungen. Ein leerer Ordner beginnt mit einem neuen Index. Vor einem Wechsel sichern.",
    "/volume1/docker/photo-dedup-center/data",
    "path",
)
add(
    "library",
    "OUTBOX_DIR",
    "Postausgang",
    "Eigener Ordner für vorbereitete Statusmeldungen. Auch bei ausgeschaltetem Telegram anlegen.",
    "/volume1/docker/photo-dedup-center/outbox",
    "path",
)
add(
    "library",
    "STAGING_PHOTO_DIR",
    "Schreibbarer Importordner",
    "Nur bei Staging. Trage denselben isolierten Ordner wie unter Fotoordner ein. Der Writer darf darin Dateien bewegen.",
    "",
    "path",
)
add(
    "library",
    "STAGING_ACK",
    "Getrennten Import bestätigen",
    "Nur bestätigen, wenn keine App, kein Upload und kein anderer Nutzer während der Prüfung an diesem Import arbeitet.",
    "",
    {"": "Keine Bestätigung", "ISOLATED_OFFLINE_IMPORT": "Ja, der Import ist isoliert"},
)
add(
    "services",
    "WRITE_ENABLED",
    "Schreibdienst erlauben",
    "Managed sichert eine Kopie. Nur Staging darf Dateien im Import verschieben. In Managed zusätzlich das Profil Writer wählen.",
    "false",
    BOOL,
)
add(
    "services",
    "NOTIFY_ENABLED",
    "Telegram-Versand erlauben",
    "Wenn eingeschaltet, werden zusammengefasste Meldungen an Telegram gesendet. Keine Fotos. Zuerst Token und Empfänger unter Zugang speichern.",
    "false",
    BOOL,
)
add(
    "services",
    "COMPOSE_PROFILES",
    "Zusatzdienste beim Start",
    "Wähle die Dienste passend zu den beiden Schaltern. Der Staging-Writer startet aus Sicherheitsgründen über das geprüfte Startskript.",
    "",
    {"": "Keine", "write": "Writer", "notify": "Telegram", "write,notify": "Writer und Telegram"},
)
add(
    "services",
    "SCAN_RAM",
    "Speichergrenze für den Scanner",
    "Docker begrenzt den Arbeitsspeicher des Scanners. 4g bedeutet 4 GiB. Lass genügend Speicher für das System und andere Dienste übrig.",
    "4g",
)
add(
    "services",
    "PDC_PIDS_LIMIT",
    "Prozesslimit",
    "96 begrenzt die Zahl der Prozesse und Threads je Container. Nur auf Systemen ohne PID-Unterstützung 0 wählen.",
    "96",
    {"96": "96 pro Container", "0": "Kein Limit bei fehlender Unterstützung"},
)
add(
    "services",
    "PUID",
    "Benutzer-ID des Dienstkontos",
    "Die Nummer des Dienstkontos, das auf die Ordner zugreifen darf. Der Befehl id BENUTZER liefert die Zahl hinter uid. Kein Administratorkonto verwenden.",
    "",
    (1, 2147483647),
)
add(
    "services",
    "PGID",
    "Gruppen-ID des Dienstkontos",
    "Die Gruppe des Dienstkontos. Verwende die Zahl hinter gid aus derselben Abfrage. 0 ist gesperrt.",
    "",
    (1, 2147483647),
)
add(
    "network",
    "WEB_BIND_IP",
    "Adresse des Servers",
    "Trage die feste lokale IPv4-Adresse deines Servers ein. 127.0.0.1 erlaubt den Zugriff direkt am Server oder über einen Tunnel.",
    "127.0.0.1",
)
add(
    "network",
    "WEB_PORT",
    "Port im Browser",
    "Die Zahl nach dem Doppelpunkt in der Adresse. Nimm einen freien Port, etwa 8096 für Managed und 8097 für Staging.",
    8096,
    (1, 65535),
)
add(
    "network",
    "PDC_NETWORK",
    "Docker-Netzwerk",
    "Name eines vorhandenen Docker-Netzes vom Typ Bridge. Verwende ein eigenes Netz für jede Instanz.",
    "pdc",
)
add(
    "network",
    "PDC_CONTAINER_IP",
    "Feste Adresse im Docker-Netz",
    "Meist leer lassen. Docker vergibt dann eine Adresse. Bei fester Vergabe eine freie Adresse aus dem Docker-Netz wählen, keine Adresse des Servers.",
)
add(
    "security",
    "HTTPS_REQUIRED",
    "Verschlüsselte Anmeldung verlangen",
    "Nur einschalten, wenn HTTPS schon vorbereitet ist. Sonst bleibt der Zugriff über HTTP gesperrt.",
    "false",
    BOOL,
)
add(
    "security",
    "FORWARDED_ALLOW_IPS",
    "Vertrauenswürdige Vermittler",
    "Nur bei einem vorgeschalteten Server ändern. Seine interne IP hier eintragen. Mehrere IPs mit Komma trennen. Sonst 127.0.0.1 belassen.",
    "127.0.0.1",
)
add(
    "security",
    "PDC_TLS_CERT_PATH",
    "Pfad zur Zertifikatsdatei",
    "Nur bei direktem HTTPS. Pfad zur vorhandenen PEM-Datei für den Browser. Die Datei bleibt auf dem Server.",
    "",
    "path",
)
add(
    "security",
    "PDC_TLS_KEY_PATH",
    "Pfad zum privaten Zertifikatsschlüssel",
    "Nur den Dateipfad angeben. Der geheime Inhalt bleibt in der geschützten Schlüsseldatei außerhalb des Projekts.",
    "",
    "path",
)
add(
    "security",
    "PDC_TLS_NAME",
    "Name im Zertifikat",
    "Beispiel fotos.example.org. Bei leerem Feld prüft PDC das Zertifikat gegen die Serveradresse. Der Name muss zum Zertifikat passen.",
)
add(
    "security",
    "PDC_CONFIG_DIR",
    "Privater Einstellungsordner",
    "Enthält Einstellungen, den Passwortprüfwert und verschlüsselte Zugangsdaten. Vor einem Wechsel den ganzen Ordner geschützt übertragen.",
    "/volume1/docker/pdc-config",
    "path",
)
add(
    "security",
    "PDC_KEYS_DIR",
    "Getrennter Schlüsselordner",
    "Hier liegen die Schlüssel, mit denen PDC gespeicherte Auftrags- und Telegram-Daten lesen kann. Separat sichern. Nie als Fotoordner freigeben.",
    "/volume1/docker/pdc-keys",
    "path",
)

LIVE_GROUPS = ("view", "schedule", "analysis", "rules")
HOST_GROUPS = ("library", "services", "network", "security")


def names(*groups):
    return [k for k, f in FIELDS.items() if f.group in groups]


LIVE = names(*LIVE_GROUPS)
HOST = names(*HOST_GROUPS)
HOST_MAP = {
    "PHOTO_DIR": "PHOTO_HOST",
    "QUARANTINE_DIR": "QUARANTINE_HOST",
    "OUTBOX_DIR": "OUTBOX_HOST",
    "DATA_DIR": "DATA_HOST",
    "STAGING_PHOTO_DIR": "STAGING_HOST",
    "COMPOSE_PROFILES": "PDC_PROFILES",
    "PDC_CONFIG_DIR": "CONFIG_HOST",
    "PDC_KEYS_DIR": "KEYS_HOST",
}


def current_host():
    return {k: os.getenv(HOST_MAP.get(k, k), FIELDS[k].default) for k in HOST}


def defaults(keys):
    return {k: FIELDS[k].default for k in keys}


def clean(key, value):
    f = FIELDS[key]

    def fail(msg):
        raise ValueError(f"{f.label} – {msg}")

    if not isinstance(value, str) or len(value.encode()) > 1024 or not value.isprintable():
        fail("Bitte einen kurzen einzeiligen Wert eintragen.")
    s = value.strip()
    if isinstance(f.kind, dict):
        if s not in f.kind:
            fail("Bitte einen Eintrag aus der Liste wählen.")
    elif isinstance(f.kind, tuple):
        low, high = f.kind
        if not re.fullmatch(r"[0-9]{1,10}", s) or not low <= int(s) <= high:
            fail(f"Bitte eine ganze Zahl zwischen {low} und {high} eintragen.")
        s = str(int(s))
    elif f.kind == "zoom":
        s = s.replace(",", ".")
        if not re.fullmatch(r"[1-3](?:\.\d{1,2})?", s) or not 1 <= float(s) <= 3:
            fail("Bitte eine Zahl von 1 bis 3 eingeben.")
    elif f.kind == "dirs":
        parts = [p.strip() for p in s.split(";") if p.strip()]
        for p in parts:
            if any(
                not x or x.startswith((".", "@", "#")) or x.strip() != x for x in p.split("/")
            ) or any(x in p for x in r"\*?[]"):
                fail("Unterordner ohne führenden Schrägstrich, Platzhalter oder Punkte angeben.")
        s = ";".join(dict.fromkeys(parts))
    elif (
        f.kind == "path"
        and s
        and (
            not re.fullmatch(r"/volume[1-9][0-9]*/[^:]+", s)
            or any(t in ("", ".", "..") or t != t.strip() for t in s.split("/")[1:])
        )
    ):
        fail("Vollständigen Ordnerpfad ab /volume1/ ohne abschließenden Schrägstrich eingeben.")
    if key in HOST and any(ch in s for ch in "'\"`$\\#"):
        fail("Anführungszeichen, Dollarzeichen, Raute und Rückstrich sind im Startprofil gesperrt.")
    return s


def local_ip(value, loop=False):
    ip = ipaddress.IPv4Address(value)
    return (loop and value == "127.0.0.1") or any(
        ip in ipaddress.ip_network(n) for n in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")
    )


def staging_issues(v):
    """Fixed diagnostics shared by setup and all three services, safe to log."""
    if v["LIBRARY_MODE"] != "staging":
        return []
    issues = []
    if v["STAGING_ACK"] != "ISOLATED_OFFLINE_IMPORT":
        issues.append("STAGING_ACK fehlt oder ist falsch. Nur einen isolierten Offline-Import bestätigen.")
    if not v["PHOTO_DIR"] or v["STAGING_PHOTO_DIR"] != v["PHOTO_DIR"]:
        issues.append("PHOTO_DIR und STAGING_PHOTO_DIR müssen denselben Importordner bezeichnen.")
    notify = v["NOTIFY_ENABLED"] == "true"
    if v["COMPOSE_PROFILES"] != ("notify" if notify else ""):
        issues.append(
            ("COMPOSE_PROFILES=notify setzen." if notify else "COMPOSE_PROFILES leer lassen.")
            + " Den Writer separat über scripts/start-staging.sh starten."
        )
    return issues


def host_valid(values):
    v = {k: clean(k, values[k]) for k in HOST}
    staging = v["LIBRARY_MODE"] == "staging"
    if not v["LIBRARY_ID"] or len(v["LIBRARY_ID"].encode()) > 160:
        raise ValueError("Gib der Bibliothek einen eindeutigen Namen mit bis zu 160 Bytes.")
    paths = []
    for key in (
        "PHOTO_DIR",
        "DATA_DIR",
        "OUTBOX_DIR",
        "QUARANTINE_DIR",
        "PDC_CONFIG_DIR",
        "PDC_KEYS_DIR",
        "PDC_TLS_CERT_PATH",
        "PDC_TLS_KEY_PATH",
    ):
        if not v[key]:
            if key.startswith("PDC_TLS_"):
                continue
            raise ValueError(FIELDS[key].label + " fehlt.")
        p = PurePosixPath(v[key])
        if any(p == q or p in q.parents or q in p.parents for q in paths):
            raise ValueError(
                "Die Ordner und Zertifikatsdateien müssen getrennt sein. Prüfe "
                + FIELDS[key].label
                + "."
            )
        is_photos = any(x.casefold() in ("photos", "photo", "home", "homes") for x in p.parts)
        if is_photos and (key != "PHOTO_DIR" or staging):
            raise ValueError(
                FIELDS[key].label
                + " muss außerhalb von Photos und privaten Benutzerordnern liegen."
            )
        paths.append(p)
    issues = staging_issues(v)
    if issues:
        raise ValueError(" ".join(issues))
    if not staging and (v["STAGING_ACK"] or v["STAGING_PHOTO_DIR"]):
        raise ValueError("Im Managed-Betrieb die beiden Staging-Felder leer lassen.")
    write = v["WRITE_ENABLED"] == "true"
    notify = v["NOTIFY_ENABLED"] == "true"
    profiles = ",".join(
        k for k, yes in (("write", write and not staging), ("notify", notify)) if yes
    )
    if profiles != v["COMPOSE_PROFILES"]:
        raise ValueError(
            "Wähle bei Zusatzdienste bitte „"
            + FIELDS["COMPOSE_PROFILES"].kind[profiles]
            + "“. Der Staging-Writer wird separat gestartet."
        )
    if not re.fullmatch("[a-zA-Z0-9][a-zA-Z0-9_.-]{0,62}", v["PDC_NETWORK"]):
        raise ValueError(
            "Der Netzwerkname darf Buchstaben, Ziffern, Punkt, Bindestrich und Unterstrich enthalten."
        )
    if not re.fullmatch("[1-9][0-9]{0,4}[mg]", v["SCAN_RAM"]):
        raise ValueError("Speichergrenze z. B. als 4g oder 1024m eingeben.")
    size = int(v["SCAN_RAM"][:-1]) * (1024 if v["SCAN_RAM"][-1] == "g" else 1)
    if not 512 <= size <= 131072:
        raise ValueError("Die Speichergrenze muss zwischen 512m und 128g liegen.")
    try:
        if not local_ip(v["WEB_BIND_IP"], True):
            raise ValueError()
        if v["PDC_CONTAINER_IP"] and (
            not local_ip(v["PDC_CONTAINER_IP"]) or v["PDC_CONTAINER_IP"] == v["WEB_BIND_IP"]
        ):
            raise ValueError()
        for ip in v["FORWARDED_ALLOW_IPS"].split(","):
            if not local_ip(ip, True):
                raise ValueError()
    except ValueError:
        raise ValueError(
            "Nur private IPv4-Adressen eintragen. Die feste Container-IP muss sich von der Serveradresse unterscheiden."
        ) from None
    if bool(v["PDC_TLS_KEY_PATH"]) != bool(v["PDC_TLS_CERT_PATH"]):
        raise ValueError("Für direktes HTTPS Schlüssel und Zertifikat zusammen angeben.")
    if v["PDC_TLS_NAME"] and not re.fullmatch("[a-zA-Z0-9.\\-]{1,253}", v["PDC_TLS_NAME"]):
        raise ValueError("Prüfe den Namen im Zertifikat.")
    return v


def live_valid(values, host):
    v = {k: clean(k, values[k]) for k in LIVE}
    staging = host["LIBRARY_MODE"] == "staging"
    if staging:
        if not v["STAGING_DIRS"]:
            raise ValueError("Gib mindestens einen Unterordner für den Import frei.")
        for path in filter(None, v["AUTO_DIRS"].split(";")):
            if not any(path == d or path.startswith(d + "/") for d in v["STAGING_DIRS"].split(";")):
                raise ValueError("Die Automatik ist nur in freigegebenen Importordnern erlaubt.")
    if v["AUTO_QUARANTINE"] == "true" and (
        not staging
        or host["WRITE_ENABLED"] != "true"
        or not v["AUTO_DIRS"]
        or not int(v["AUTO_MAX_PER_SCAN"])
    ):
        raise ValueError(
            "Automatik erfordert Staging mit aktivem Writer, freigegebenen Ordnern und mindestens einem Auftrag."
        )
    return v


def render_env(values):
    v = host_valid(values)
    return (
        "# PDC 1.0.1 | Docker-Startwerte | Zugangsdaten bleiben im geschützten Speicher.\n"
        + "".join(f"{k}='{v[k]}'\n" for k in HOST)
    )
