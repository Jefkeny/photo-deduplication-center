#!/usr/bin/env python3
"""Separate, opt-in Staging installation. Standard library only, Python 3.8+."""
import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts import einrichten as E

ENV = ROOT / ".env.staging"
PRESET = ROOT / ".env.staging.local"
STATE = ("DATA_DIR", "OUTBOX_DIR", "QUARANTINE_DIR", "PDC_CONFIG_DIR", "PDC_KEYS_DIR")
COMPOSE = ["docker", "compose", "--env-file", ".env.staging", "-p", "pdc-staging",
           "-f", "docker-compose.yml", "-f", "compose.staging.yml"]
ACK = "ISOLATED_OFFLINE_IMPORT"


def settings(path, new):
    raw = E.parse(E.secure_input(path)[0])
    if set(raw) != set(E.O.HOST) or any(not raw.get(k) for k in STATE + (
        "PUID", "PGID", "LIBRARY_ID", "PDC_NETWORK", "PHOTO_DIR", "STAGING_PHOTO_DIR"
    )):
        raise ValueError("Vollständige Staging-Vorlage ohne Zugangsdaten verwenden.")
    if not new and raw.get("STAGING_ACK") != ACK:
        raise ValueError("STAGING_ACK fehlt. Import vor dem Start erneut prüfen.")
    if new and not raw.get("STAGING_ACK"):
        # Proposed settings only. No output file before interactive confirmation.
        raw["STAGING_ACK"] = ACK
    host, live = E.split(raw, True)
    if (host["PDC_NETWORK"] != "pdc-staging" or host["WRITE_ENABLED"] != "true"
            or host["NOTIFY_ENABLED"] != "false" or host["HTTPS_REQUIRED"] != "false"
            or host["PDC_TLS_CERT_PATH"] or host["LIBRARY_ID"] == "shared-photos"):
        raise ValueError("Für diesen Assistenten eine eigene Staging-ID, Netz pdc-staging, "
                         "Writer und die lokale Vorlage ohne Telegram und TLS verwenden.")
    return host, live


def check(h, new):
    photo = Path(h["PHOTO_DIR"])
    paths = [photo] + [Path(h[k]) for k in STATE]
    for p in paths:
        if p == ROOT or ROOT in p.parents or p in ROOT.parents or p.resolve() != p:
            raise ValueError("Getrennte, echte Ordner außerhalb des Projekts verwenden.")
        if p.exists() and not p.is_dir():
            raise ValueError("Kein Ordner: " + str(p))
    if not photo.is_dir():
        raise ValueError("Der isolierte Importordner PHOTO_DIR fehlt.")
    for p in paths[1:]:
        if new and p.exists() and any(p.iterdir()):
            raise ValueError("Bereits belegter Staging-Speicher. Einrichtung gestoppt: " + str(p))
        if new and not p.parent.is_dir() and not p.parent.parent.is_dir():
            raise ValueError("Übergeordnetes Verzeichnis zuerst anlegen: " + str(p.parent))
        if not new and not p.is_dir():
            raise ValueError("Staging-Speicher fehlt: " + str(p))
        if p.exists() and (p.stat().st_uid != int(h["PUID"]) or p.stat().st_mode & 0o077):
            raise ValueError("Eigentümer oder private Rechte des Staging-Speichers prüfen: " + str(p))
    sub = photo / "Import"
    if sub.resolve() != sub or (os.path.lexists(sub) and not sub.is_dir()):
        raise ValueError("Import muss ein echter Unterordner sein.")
    marker = photo / "pdc-isolated-import"
    if os.path.lexists(marker):
        if E.secure_input(marker)[0].strip() != h["LIBRARY_ID"] or marker.stat().st_size > 256:
            raise ValueError("Fremder Importmarker. Vorhandene Bibliothek nicht umstellen.")
    elif not new:
        raise ValueError("pdc-isolated-import fehlt.")
    if not new and not sub.is_dir():
        raise ValueError("Unterordner Import fehlt.")


def prepare(h):
    uid, gid = int(h["PUID"]), int(h["PGID"])
    for k in STATE:
        p = Path(h[k])
        if not p.parent.exists():
            p.parent.mkdir(mode=0o700)
            os.chown(p.parent, uid, gid, follow_symlinks=False)
        if not p.exists():
            p.mkdir(mode=0o700)
            os.chown(p, uid, gid, follow_symlinks=False)
    photo = Path(h["PHOTO_DIR"])
    fd = os.open(str(photo), os.O_DIRECTORY | os.O_NOFOLLOW | os.O_RDONLY)
    try:
        if not (photo / "Import").exists():
            os.mkdir("Import", mode=0o700, dir_fd=fd)
            os.chown("Import", uid, gid, dir_fd=fd, follow_symlinks=False)
        if not os.path.lexists(photo / "pdc-isolated-import"):
            flags = os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_WRONLY
            marker = os.open("pdc-isolated-import", flags, 0o600, dir_fd=fd)
            with os.fdopen(marker, "wb") as f:
                os.fchown(f.fileno(), uid, gid)
                f.write((h["LIBRARY_ID"] + "\n").encode())
                f.flush()
                os.fsync(f.fileno())
    finally:
        os.close(fd)
    check(h, False)


def run(args, **kw):
    return subprocess.run(args, cwd=ROOT, check=True, **kw)


def main():
    parser = argparse.ArgumentParser(description="Ohne Schalter nur lokale Dateien prüfen.")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--einrichten", action="store_true", help="Neues Staging einrichten und Web + Scanner starten.")
    group.add_argument("--start", action="store_true", help="Web und Scanner nach der Einrichtung starten.")
    group.add_argument("--writer", action="store_true", help="Geprüften Writer separat starten.")
    a = parser.parse_args()
    os.umask(0o077)
    new = not os.path.lexists(ENV)
    if os.path.lexists(ROOT / ".env"):
        raise ValueError("Eigener Projektordner erforderlich. Vorhandene .env bleibt unverändert.")
    if a.einrichten and not new:
        raise ValueError("Bereits eingerichtet. Für Web und Scanner --start verwenden.")
    if new and (a.start or a.writer):
        raise ValueError("Zuerst --einrichten ausführen.")
    path = PRESET if new else ENV
    if not path.is_file():
        raise ValueError("Vorlage .env.staging.local fehlt. Siehe docs/STAGING.md.")
    h, live = settings(path, new)
    for k in ("PHOTO_DIR", *STATE, "LIBRARY_ID", "PUID", "PGID", "WEB_BIND_IP", "WEB_PORT"):
        print(k + "=" + h[k])
    check(h, new)
    if not (a.einrichten or a.start or a.writer):
        print("Lokale Prüfung beendet. Keine Änderung. Docker und Dienstrechte sind noch ungeprüft.")
        return
    if os.getuid() != 0:
        raise ValueError("Für die Einrichtung und den Start sudo verwenden.")
    for name in list(os.environ):
        if name in E.O.FIELDS or name.startswith("COMPOSE_"):
            del os.environ[name]
    if new:
        ids = run(["docker", "ps", "-aq", "--filter", "label=com.docker.compose.project=pdc-staging"],
                  stdout=subprocess.PIPE).stdout.strip()
        if ids:
            raise ValueError("Projekt pdc-staging ist belegt. Bestehende Container bleiben erhalten.")
        if not sys.stdin.isatty() or input(
            "Nur Testkopien, Sicherung vorhanden, alle Uploads und anderen Zugriffe gestoppt? "
            "Mit ISOLIERT bestätigen: "
        ) != "ISOLIERT":
            raise ValueError("Keine Freigabe. Einrichtung abgebrochen.")
        E.adjust_pid_limit(h)
        data = E.payload({}, h, live)
        run(["docker", "build", "-t", E.IMAGE, "."])
        networks = run(["docker", "network", "ls", "--format", "{{.Name}}"],
                       stdout=subprocess.PIPE, text=True).stdout.splitlines()
        if "pdc-staging" not in networks:
            run(["docker", "network", "create", "--driver", "bridge", "pdc-staging"])
    run(["sh", "scripts/verify-deployment.sh", "--network-only", "pdc-staging"])
    if new:
        check(h, True)
        prepare(h)
        run(E.mounts(h), input=json.dumps(data).encode())
        E.replace_file(ENV, E.O.render_env(h), None)
        print("Staging ist eingerichtet. Bei einem Startfehler mit --start fortsetzen.")
    run(COMPOSE + ["config", "--quiet"])
    if a.writer:
        run(["sh", "scripts/start-staging.sh", h["LIBRARY_ID"]])
    else:
        run(COMPOSE + ["up", "-d", "--no-build", "scanner", "web"])
        print("Web und Scanner angefordert. Wenn beide gesund sind, --writer ausführen.")
    run(COMPOSE + ["--profile", "write", "ps"])


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, EOFError, subprocess.SubprocessError) as exc:
        sys.exit("STOPP. " + str(exc))
