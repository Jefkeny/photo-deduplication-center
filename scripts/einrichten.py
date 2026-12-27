#!/usr/bin/env python3
"""Photo Deduplication Center für Docker einrichten."""

import argparse
import getpass
import json
import os
import pwd
import re
import stat
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from pdc import options as O

IMAGE = "photo-dedup-center:1.0.1"
LEGACY = {
    "WEB_USER",
    "WEB_PASSWORD",
    "JOB_SECRET",
    "TELEGRAM_CHAT_ID",
    "TELEGRAM_BOT_TOKEN",
    "WEB_PASSWORD_PATH",
    "JOB_SECRET_PATH",
    "TELEGRAM_TOKEN_PATH",
    "SCAN_CPUS",
}
OFFLINE = [
    "docker",
    "run",
    "--rm",
    "-i",
    "--network",
    "none",
    "--read-only",
    "--cap-drop",
    "ALL",
    "--security-opt",
    "no-new-privileges",
    "--log-driver",
    "none",
    "--env",
    "PDC_HOME=/pdc-private",
    "--env",
    "PDC_KEY_ROOT=/pdc-keys",
]


def parse(text):
    d = {}
    for i, line in enumerate(text.splitlines(), 1):
        s = line.strip()
        if not s or s.startswith("#"):
            continue
        k, sep, v = s.partition("=")
        k = k.strip()
        v = v.strip()
        if not sep or k in d or k not in LEGACY | set(O.FIELDS):
            raise ValueError(
                f"Unbekannter oder doppelter Eintrag in Zeile {i}. Bitte die Startdatei prüfen."
            )
        if v.startswith(("'", '"')):
            q = v[0]
            m = re.fullmatch(
                re.escape(q) + "([^" + re.escape(q) + "]*)" + re.escape(q) + r"(?:\s+#.*)?", v
            )
            if not m or (q == '"' and any(x in m[1] for x in ("\\", "$"))):
                raise ValueError(
                    f"Zeile {i} ist nicht eindeutig. Den echten Wert einzeilig in einfache Anführungszeichen setzen."
                )
            v = m[1]
        else:
            v = re.split(r"\s+#", v, maxsplit=1)[0].strip()
            if "$" in v or "\x00" in v:
                raise ValueError(
                    f"Bitte in Zeile {i} den wirksamen Wert in einfache Anführungszeichen setzen."
                )
        d[k] = v
    return d


def secure_input(path):
    if not path.is_absolute() or path != path.resolve(strict=True):
        raise ValueError("Keine Dateiverknüpfungen verwenden.")
    fd = os.open(str(path), os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as f:
        s = os.fstat(f.fileno())
        if not stat.S_ISREG(s.st_mode) or s.st_nlink != 1 or s.st_size > 65536:
            raise ValueError("Unzulässige Eingabedatei.")
        return f.read().decode("utf-8-sig"), s


def split(old, stage):
    host = O.defaults(O.HOST)
    live = O.defaults(O.LIVE)
    if stage:
        live.update(
            STAGING_DIRS="Import",
            AUTO_DIRS="Import",
            AUTO_MAX_PER_SCAN="1",
            PROTECTED_DIRS="Import/Originale;Import/RAW;Originale;RAW",
            PREFERRED_DIRS="Import/Originale;Originale",
        )
    for k in old:
        if k not in O.FIELDS:
            continue
        f = O.FIELDS[k]
        v = old[k]
        if f.kind == O.BOOL:
            v = {"yes": "true", "1": "true", "no": "false", "0": "false"}.get(v.lower(), v.lower())
        if v or not f.default:
            (host if k in O.HOST else live)[k] = v
    if stage != (host["LIBRARY_MODE"] == "staging"):
        raise ValueError(
            "Betriebsart prüfen. Für Staging eine eigene .env.staging und --staging verwenden. "
            "Keine Managed-Konfiguration umstellen."
        )
    if stage:
        issues = O.staging_issues(host)
        if issues:
            raise ValueError(" ".join(issues))
        for k, last in (("PDC_CONFIG_DIR", "config"), ("PDC_KEYS_DIR", "keys")):
            if k not in old:
                host[k] = "/volume1/docker/pdc-staging-" + last
    profiles = {v.strip() for v in host["COMPOSE_PROFILES"].split(",") if v.strip()}
    if not profiles <= {"write", "notify"}:
        raise ValueError("Unbekannte Zusatzdienste in der Startdatei.")
    host["COMPOSE_PROFILES"] = ",".join(
        k
        for k, yes in (
            ("write", not stage and host["WRITE_ENABLED"] == "true"),
            ("notify", host["NOTIFY_ENABLED"] == "true"),
        )
        if yes
    )
    host = O.host_valid(host)
    return host, O.live_valid(live, host)


def previous(old, key, location):
    f = old.get(location, "")
    if not f:
        return old.get(key, "")
    p = Path(f)
    if not p.is_absolute() or not re.match(r"^/volume[1-9]\d*/", f):
        raise ValueError("Vollständigen Pfad der Geheimnisdatei prüfen.")
    value = secure_input(p)[0].strip()
    if old.get(key) and old[key] != value and not old[key].startswith("CHANGE_ME"):
        raise ValueError(
            "Abweichende Angaben für " + key + ". Vor dem Import die richtige Quelle klären."
        )
    return value


def choose_password():
    if not sys.stdin.isatty():
        raise ValueError("Bitte in einer interaktiven Sitzung ein neues Passwort festlegen.")
    new = getpass.getpass("Neues PDC-Passwort, mindestens 16 Zeichen (unsichtbar) ")
    if new != getpass.getpass("Zur Kontrolle wiederholen "):
        raise ValueError("Die Passwörter stimmen nicht überein.")
    return new


def payload(old, host, live):
    password = previous(old, "WEB_PASSWORD", "WEB_PASSWORD_PATH")
    if not password or password.startswith("CHANGE_ME"):
        password = choose_password()
    job = previous(old, "JOB_SECRET", "JOB_SECRET_PATH")
    telegram = previous(old, "TELEGRAM_BOT_TOKEN", "TELEGRAM_TOKEN_PATH")
    chat = old.get("TELEGRAM_CHAT_ID", "")
    name = old.get("WEB_USER") or "admin"
    if not name.isprintable() or ":" in name or name != name.strip() or len(name.encode()) > 160:
        raise ValueError("Benutzername prüfen.")
    if (
        not 16 <= len(password.strip()) <= 512
        or password != password.strip()
        or not password.isprintable()
        or password.startswith("CHANGE_ME")
    ):
        raise ValueError("Passwort mit 16 bis 512 Zeichen ohne Rand-Leerzeichen verwenden.")
    if job and (
        not 32 <= len(job) <= 512
        or not job.isprintable()
        or job.strip() != job
        or job.startswith("CHANGE_ME")
    ):
        raise ValueError(
            "Bisherigen Auftragsschlüssel prüfen. Bei leeren Feldern wird ein neuer erzeugt."
        )
    if (telegram or chat or host["NOTIFY_ENABLED"] == "true") and (
        not re.fullmatch(r"[0-9]{5,15}:[A-Za-z0-9_-]{20,100}", telegram)
        or not re.fullmatch(r"-?[0-9]{1,20}|@[a-zA-Z0-9_]{5,40}", chat)
    ):
        raise ValueError(
            "Für Telegram Bot-Token und Empfänger zusammen angeben oder beide leer lassen und den Versand deaktivieren."
        )
    return {
        "host": host,
        "live": live,
        "user": name,
        "password": password,
        "job": job,
        "token": telegram,
        "chat": chat,
    }


def replace_file(dest, contents, before):
    fd, tmp = tempfile.mkstemp(dir=str(dest.parent), prefix=".start-")
    try:
        with os.fdopen(fd, "wb") as f:
            os.fchmod(fd, 0o600)
            if before:
                os.fchown(fd, before.st_uid, before.st_gid)
            f.write(contents.encode())
            f.flush()
            os.fsync(fd)
        if before:
            now = dest.lstat()
            if (now.st_dev, now.st_ino, now.st_ctime_ns) != (
                before.st_dev,
                before.st_ino,
                before.st_ctime_ns,
            ):
                raise ValueError("Startdatei wurde zwischenzeitlich geändert. Abbruch.")
        elif os.path.lexists(dest):
            raise ValueError("Zieldatei ist bereits belegt.")
        os.replace(tmp, dest)
        d = os.open(dest.parent, os.O_DIRECTORY | os.O_RDONLY)
        try:
            os.fsync(d)
        finally:
            os.close(d)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def fresh(stage):
    d = parse((ROOT / (".env.staging.example" if stage else ".env.example")).read_text())
    user = pwd.getpwnam(input("Name des Dienstkontos für PDC ").strip())
    d.update(PUID=str(user.pw_uid), PGID=str(user.pw_gid))
    d["WEB_BIND_IP"] = (
        input("Lokale Serveradresse oder Eingabe für 127.0.0.1 ").strip() or "127.0.0.1"
    )
    if not stage:
        d["PHOTO_DIR"] = (
            input("Fotoordner oder Eingabe für /volume1/photo ").strip() or d["PHOTO_DIR"]
        )
    elif input("Der Import ist getrennt und offline. Zum Bestätigen JA eintragen ") != "JA":
        raise ValueError("Staging wurde nicht freigegeben.")
    else:
        d["STAGING_ACK"] = "ISOLATED_OFFLINE_IMPORT"
    return d


def adjust_pid_limit(host):
    """Only turn off the limit when the daemon explicitly reports no support."""
    result = subprocess.run(
        ["docker", "info", "--format", "{{.PidsLimit}}"],
        capture_output=True, text=True, timeout=30,
    )
    if result.returncode == 0 and result.stdout.strip().lower() == "false":
        host["PDC_PIDS_LIMIT"] = "0"
        print("Docker unterstützt kein PID-Limit. PDC_PIDS_LIMIT=0 für diesen Host.")


def mounts(h, reset=False):
    uid, gid = int(h["PUID"]), int(h["PGID"])
    args = OFFLINE + ["--user", f"{uid}:{gid}"]
    if h.get("PDC_PIDS_LIMIT", "96") != "0":
        args += ["--pids-limit", "32"]
    for k, target in (("PDC_CONFIG_DIR", "/pdc-private"), ("PDC_KEYS_DIR", "/pdc-keys")):
        src = Path(h[k])
        if reset and k == "PDC_KEYS_DIR":
            continue
        if reset:
            src = src / "ui"
            target += "/ui"
        if ":" in str(src) or src.resolve() != src or not src.parent.is_dir():
            raise ValueError("Die privaten Pfade müssen real und ihre Elternordner vorhanden sein.")
        if not reset:
            if not src.exists():
                src.mkdir(mode=0o700)
                os.chown(src, uid, gid, follow_symlinks=False)
            if any(src.iterdir()):
                raise ValueError(
                    "Die privaten Ordner müssen vor der ersten Einrichtung leer sein. Bereits vorhandene Zugänge bleiben unverändert."
                )
        st = src.lstat()
        if st.st_uid != uid or not stat.S_ISDIR(st.st_mode) or st.st_mode & 0o077:
            raise ValueError(
                "Die privaten Ordner müssen dem Dienstkonto gehören und Rechte 700 haben."
            )
        args += ["-v", str(src) + ":" + target + ":rw"]
    return args + [IMAGE, "python", "-m", "pdc.provision"]


def main():
    parser = argparse.ArgumentParser(
        description="PDC 1.0.1 für Docker einrichten."
    )
    parser.add_argument("--staging", action="store_true", help="Getrennten Import verwenden.")
    parser.add_argument(
        "--passwort", action="store_true", help="Webpasswort im gestoppten Projekt neu setzen."
    )
    parser.add_argument("--pruefen", action="store_true", help="Vorhandene Startdatei nur prüfen.")
    parser.add_argument(
        "--ohne-build",
        action="store_true",
        help="Das geprüfte, bereits gebaute 1.0.1-Image nutzen.",
    )
    a = parser.parse_args()
    if os.getuid() != 0 and not a.pruefen:
        raise ValueError("Diese Einrichtung mit sudo starten.")
    os.umask(0o077)
    dest = ROOT / (".env.staging" if a.staging else ".env")
    before = None
    if os.path.lexists(dest):
        text, before = secure_input(dest)
        old = parse(text)
    elif a.passwort or a.pruefen:
        raise ValueError("Startdatei fehlt.")
    else:
        old = fresh(a.staging)
    host, live = split(old, a.staging)
    if a.pruefen:
        print("Startwerte syntaktisch geprüft. Ordner, Dateien und Dienste wurden nicht geändert.")
        return
    adjust_pid_limit(host)
    if a.passwort:
        if "PDC_CONFIG_DIR" not in old:
            raise ValueError("Erst die Einrichtung abschließen.")
        data = {"reset": choose_password()}
    else:
        for k in ("PHOTO_DIR", "DATA_DIR", "QUARANTINE_DIR", "OUTBOX_DIR"):
            folder = Path(host[k])
            if folder.resolve() != folder or not folder.is_dir():
                raise ValueError(
                    "Ordner zuerst anlegen und Rechte prüfen. Feld " + k
                )
        data = payload(old, host, live)
    if not a.ohne_build:
        subprocess.run(["docker", "build", "-t", IMAGE, "."], cwd=ROOT, check=True)
    subprocess.run(mounts(host, a.passwort), input=json.dumps(data).encode(), check=True)
    if not a.passwort:
        replace_file(dest, O.render_env(host), before)
        print(
            "Startdatei ohne Zugangsdaten gespeichert. Starte jetzt das Projekt gemäß README.md."
        )
    else:
        print("Neues Passwort eingerichtet. Webdienst neu starten.")


if __name__ == "__main__":
    try:
        main()
    except UnicodeError:
        sys.exit("Datei muss UTF-8 verwenden.")
    except ValueError as exc:
        sys.exit(str(exc))
    except (OSError, KeyError, subprocess.SubprocessError, EOFError):
        sys.exit(
            "Einrichtung gestoppt. Benutzer, Docker, Berechtigungen und freien Speicher prüfen. Keine Zugangsdaten weitergeben."
        )
