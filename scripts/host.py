#!/usr/bin/env python3
"""PDC host administrator. Python 3.8+. No Docker API accessible to PDC."""

import argparse
import fcntl
import hashlib
import hmac
import ipaddress
import json
import os
import re
import secrets
import socket
import stat
import subprocess
import sys
import tempfile
import time
from pathlib import Path

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[1]
ENV = ROOT / ".env"
PROJECT = ROOT / "docker-compose.yaml"
LAYOUT = ROOT / "config/layout.json"
REQUEST = ROOT / "config/switch/request.json"
IMAGE = "ghcr.io/jefkeny/photo-deduplication-center:2.0.0-rc.4"
PREVIOUS = "ghcr.io/jefkeny/photo-deduplication-center:2.0.0-rc.3"
RC2 = "ghcr.io/jefkeny/photo-deduplication-center:2.0.0-rc.2"
EARLIER = "ghcr.io/jefkeny/photo-deduplication-center:2.0.0-rc.1"
LEGACY_IMAGE = "pdc-local:2.0.0-rc.1"
DATA_NAMES = ("data", "outbox", "config/ui", "config/telegram", "config/switch")


def require(test, reason):
    if not test:
        raise ValueError(reason)


def canonical(d):
    return json.dumps(d, sort_keys=True, ensure_ascii=True, separators=(",", ":"))


def sha(b):
    return hashlib.sha256(b).hexdigest()


def read(path, uid=None):
    require(path.resolve() == path, "Keine Verknüpfungen verwenden.")
    with os.fdopen(os.open(str(path), os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb") as f:
        st = os.fstat(f.fileno())
        require(
            stat.S_ISREG(st.st_mode) and st.st_nlink == 1 and st.st_size < 524288,
            "Dateityp oder Größe prüfen.",
        )
        if uid is not None:
            require(
                st.st_uid == uid and not st.st_mode & 0o077,
                "Zugriffsrechte der Steuerdateien prüfen.",
            )
        return f.read()


def put(path, data, access=0o600):
    require(path.parent.resolve() == path.parent and not path.is_symlink(), "Unsicheres Ziel.")
    fd, tmp = tempfile.mkstemp(dir=str(path.parent), prefix=".pdc-")
    with os.fdopen(fd, "wb") as out:
        os.fchmod(fd, access)
        out.write(data)
        out.flush()
        os.fsync(fd)
    os.replace(tmp, path)
    d = os.open(str(path.parent), os.O_DIRECTORY | os.O_RDONLY)
    try:
        os.fsync(d)
    finally:
        os.close(d)


def parse(text):
    vals = {}
    valid = {
        "PDC_IMAGE",
        "PUID",
        "PGID",
        "WEB_BIND_IP",
        "WEB_PORT",
        "MAIN",
        "QUARANTINE",
        "TARGET",
        "SCAN_RAM",
        "PDC_NETWORK",
        "PID_LIMIT",
        "MAIN_RO",
        "EPOCH",
        "FORWARDED_ALLOW_IPS",
        "HTTPS_REQUIRED",
    }
    for i, line in enumerate(text.splitlines(), 1):
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        k, sep, v = line.strip().partition("=")
        require(
            sep and k not in vals and (k in valid or re.fullmatch("SECONDARY_[1-9][0-9]*", k)),
            "Unbekanntes oder doppeltes Feld in Zeile " + str(i),
        )
        if v.startswith("'") and v.endswith("'"):
            v = v[1:-1]
        require(v.isprintable() or not v, "Ungültiges Zeichen.")
        require(not any(ch in v for ch in "'\"#\x00$\\\x60"), "Unzulässiges Sonderzeichen.")
        vals[k] = v
    for k in ("PUID", "PGID", "MAIN", "WEB_BIND_IP", "WEB_PORT"):
        require(vals.get(k), k + " fehlt in .env.")
    for key in ("PUID", "PGID", "WEB_PORT"):
        require(
            re.fullmatch("[1-9][0-9]{0,9}", vals[key]) and int(vals[key]) < 2147483648,
            key + " muss größer als 0 sein.",
        )
    require(1 <= int(vals["WEB_PORT"]) <= 65535, "Port ungültig.")

    def lan(s):
        ip = ipaddress.IPv4Address(s)
        return s == "127.0.0.1" or any(
            ip in ipaddress.ip_network(n) for n in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")
        )

    require(
        lan(vals["WEB_BIND_IP"])
        and all(lan(s) for s in vals.get("FORWARDED_ALLOW_IPS", "127.0.0.1").split(",")),
        "Nur LAN-Adressen oder 127.0.0.1 verwenden.",
    )
    require(vals.get("HTTPS_REQUIRED", "false") in ("true", "false"), "HTTPS_REQUIRED prüfen.")
    # The image belongs to this release, never to the user's private configuration.
    require(
        vals.pop("PDC_IMAGE", IMAGE) in (IMAGE, PREVIOUS, RC2, EARLIER, LEGACY_IMAGE),
        "Abweichendes PDC_IMAGE. Die Version wird in docker-compose.yaml festgelegt.",
    )
    require(re.fullmatch("[1-9][0-9]?[g]", vals.get("SCAN_RAM", "4g")), "SCAN_RAM etwa 4g.")
    require(
        re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,62}", vals.get("PDC_NETWORK", "bridge"))
        and vals.get("PDC_NETWORK") not in ("host", "none"),
        "Bridge-Netz prüfen.",
    )
    require(vals.get("PID_LIMIT", "96") in ("96", "0"), "PID_LIMIT nur 96 oder 0.")
    return vals


def encode(d):
    return (
        "# PDC 2.0 | Pfade und Startwerte. Keine Geheimnisse. MAIN_RO und EPOCH verwaltet der Assistent.\n"
        + "".join(k + "='" + v + "'\n" for k, v in d.items())
    ).encode()


def libraries(d):
    return {
        "main": "MAIN",
        **{"s" + k[10:]: k for k in sorted(d) if k.startswith("SECONDARY_") and d[k]},
    }


def external(val):
    labels = {
        "amazon photos",
        "amazonphotos",
        "amazon drive",
        "icloud photos",
        "icloud-fotos",
        "icloud fotos",
        "icloudphotos",
        "lightroom",
        "adobe lightroom",
        "adobe photoshop lightroom",
        "lightroom catalogs",
        "apple photos",
    }
    return any(s.casefold() in labels for s in Path(val).parts)


def validated(d, old=None):
    sources = libraries(d)
    if len(sources) > 1:
        require(
            d.get("TARGET") and d.get("QUARANTINE"),
            "Für Secondary bitte TARGET und QUARANTINE setzen.",
        )
    roots = {}
    paths = [ROOT]
    for name, key in list(sources.items()) + [("quarantine", "QUARANTINE"), ("delivery", "TARGET")]:
        val = d.get(key, "")
        if not val:
            continue
        path = Path(val)
        require(
            path.is_absolute()
            and path.name
            and str(path) == val
            and path.resolve() == path
            and path.is_dir()
            and ":" not in val,
            key + " muss ein vorhandener absoluter, realer Ordner sein.",
        )
        require(
            not any(
                part.startswith((".", "@", "#"))
                or part.casefold().endswith(
                    (
                        ".photoslibrary",
                        ".photolibrary",
                        ".aplibrary",
                        ".lrlibrary",
                        ".lrdata",
                        ".lrcat-data",
                        ".lrcat",
                        ".cocatalog",
                    )
                )
                for part in path.parts[1:]
            ),
            "Geschützter Bibliotheks- oder Systempfad.",
        )
        for other in paths:
            if key == "TARGET" and other == Path(d["MAIN"]):
                require(other in path.parents, "TARGET muss ein eigener Unterordner von MAIN sein.")
                continue
            require(
                other not in path.parents
                and path not in other.parents
                and not path.samefile(other),
                "Überlappende Pfade oder Projektordner.",
            )
        s = path.stat()
        ident = [s.st_dev, s.st_ino]
        require(
            not any(x["id"] == ident for x in roots.values()),
            "Mehrfache Einbindung derselben Quelle.",
        )
        require(
            key not in ("TARGET", "QUARANTINE") or not external(val),
            "Extern verwaltete Ordner sind als Ziel gesperrt.",
        )
        roots[name] = {"path": val, "id": ident, "external": external(val)}
        paths.append(path)
    if old:
        # Never silently change what a source identifier means to the inventory or journal.
        for key, row in old["roots"].items():
            require(
                key in roots and row["id"] == roots[key]["id"],
                "Bisherige Bibliothek fehlt oder hat eine neue Identität. Keine automatische Neuzuordnung.",
            )
        if old.get("quarantine"):
            require(
                roots.get("quarantine", {}).get("id") == old["quarantine"]["id"],
                "Bisherige Quarantäne schützen.",
            )
    return {
        "instance": old["instance"] if old else secrets.token_hex(16),
        "revision": secrets.token_hex(16),
        "quarantine": roots.pop("quarantine", None),
        "delivery": roots.pop("delivery", None),
        "roots": roots,
    }


def compose(d):
    s = """# Von scripts/host.py erzeugt. Kritische Pfade stehen in der einzigen .env.
x-service: &base
  image: @PDC_IMAGE@
  pull_policy: missing
  user: "${PUID:?}:${PGID:?}"
  restart: unless-stopped
  logging: {driver: json-file, options: {max-size: "10m", max-file: "3"}}
  init: true
  read_only: true
  tmpfs: ["/tmp:rw,noexec,nosuid,size=128m,mode=1777"]
  cap_drop: [ALL]
  security_opt: ["no-new-privileges:true"]
  network_mode: none
  mem_limit: 1g
"""
    if d.get("PID_LIMIT", "96") == "96":
        s += "  pids_limit: 96\n"
    s += "services:\n"
    shared = {}
    for role in ("web", "scanner", "writer", "notify"):
        s += "  " + role + ":\n    <<: *base\n    command: [" + role + "]\n"
        if role == "web":
            s += '    network_mode: "${PDC_NETWORK:-bridge}"\n'
        if role == "notify":
            s += "    network_mode: bridge\n"
        if role == "web":
            s += """    ports: ["${WEB_BIND_IP:?}:${WEB_PORT:?}:8080"]
    environment:
      WEB_PORT: "${WEB_PORT:?}"
      WEB_BIND_IP: "${WEB_BIND_IP:?}"
      FORWARDED_ALLOW_IPS: "${FORWARDED_ALLOW_IPS:-127.0.0.1}"
      HTTPS_REQUIRED: "${HTTPS_REQUIRED:-false}"
"""
        if role == "scanner":
            s += '    mem_limit: "${SCAN_RAM:-4g}"\n    stop_grace_period: 90s\n'
        if role == "writer":
            s += '    stop_grace_period: 90s\n    environment: {MAIN_RO: "${MAIN_RO:?}", EPOCH: "${EPOCH:?}"}\n'
        s += (
            '    healthcheck: {test: ["CMD", "python", "-m", "pdc", "health", "'
            + role
            + '"], interval: 30s, timeout: 10s, retries: 4, start_period: 45s}\n    volumes:\n'
        )

        def mount(src, target, ro=True):
            obj = (src, target, ro)
            if obj in shared:
                return "      - *v" + str(shared[obj]) + "\n"
            k = len(shared) + 1
            shared[obj] = k
            r = str(ro).lower() if isinstance(ro, bool) else '"' + ro + '"'
            return (
                "      - &v"
                + str(k)
                + ' {type: bind, source: "'
                + src
                + '", target: '
                + target
                + ", read_only: "
                + r
                + ", bind: {create_host_path: false}}\n"
            )

        if role != "notify":
            s += mount("./data", "/data", False) + mount(
                "./config/layout.json", "/config/layout.json"
            )
            s += mount("./config/switch", "/config/switch", role != "web")
            s += mount("./keys/pdc_jobs", "/run/secrets/pdc_jobs")
            for name, key in libraries(d).items():
                ro = (
                    True
                    if role != "writer" or external(d[key])
                    else ("${MAIN_RO:?}" if name == "main" else False)
                )
                s += mount("${" + key + ":?}", "/libraries/" + name, ro)
            if d.get("QUARANTINE") and role != "scanner":
                s += mount("${QUARANTINE:?}", "/quarantine", role != "writer")
            if d.get("TARGET") and role == "writer":
                s += mount("${TARGET:?}", "/delivery", False)
        if role == "web":
            s += mount("./config/ui", "/config/ui", False) + mount(
                "./keys/pdc_switch", "/run/secrets/pdc_switch"
            )
        if role in ("web", "notify"):
            s += mount("./config/telegram", "/config/telegram", role == "notify") + mount(
                "./keys/pdc_telegram", "/run/secrets/pdc_telegram"
            )
        if role != "web":
            s += mount("./outbox", "/outbox", False)
    return s.replace("@PDC_IMAGE@", IMAGE).encode()


def private_dirs(d):
    uid, gid = int(d["PUID"]), int(d["PGID"])
    for rel in ("config", "keys", *DATA_NAMES):
        p = ROOT / rel
        require(p.resolve() == p, "Verknüpfungen verboten.")
        own = rel in DATA_NAMES
        if not p.exists():
            p.mkdir(mode=0o700)
            if own:
                os.chown(p, uid, gid, follow_symlinks=False)
        st = p.lstat()
        require(
            stat.S_ISDIR(st.st_mode)
            and st.st_uid == (uid if own else os.getuid())
            and not st.st_mode & 0o077,
            rel + " muss privat sein. Besitzer und Rechte 700 prüfen.",
        )
    for k in ("jobs", "switch", "telegram"):
        path = ROOT / "keys" / ("pdc_" + k)
        if not os.path.lexists(path):
            require(not LAYOUT.exists(), "Schlüssel fehlt. Sicherung verwenden.")
            put(path, secrets.token_bytes(32))
            os.chown(path, uid, gid, follow_symlinks=False)
            os.chmod(path, 0o400)
        require(len(read(path, uid)) == 32, "Schlüssel ungültig.")


def docker(*args, check=True):
    env = {
        "PATH": "/usr/local/bin:/usr/syno/bin:/usr/bin:/bin:/var/packages/ContainerManager/target/usr/bin",
        "HOME": "/root",
        "LANG": "C.UTF-8",
    }
    return subprocess.run(
        ["docker", *args],
        cwd=ROOT,
        env=env,
        check=check,
        stdout=subprocess.PIPE if not check else None,
        text=True,
        timeout=3600,
    )


def project_name():
    return "pdc2-" + json.loads(read(LAYOUT))["instance"][:10]


def dc(*args):
    docker(
        "compose", "--env-file", ".env", "-p", project_name(), "-f", "docker-compose.yaml", *args
    )


def port_check(d):
    try:
        with socket.socket() as test:
            test.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            test.bind((d["WEB_BIND_IP"], int(d["WEB_PORT"])))
    except OSError:
        raise ValueError(
            "WEB_BIND_IP nicht erreichbar oder WEB_PORT bereits belegt. Für die Abnahme freien Port wählen."
        ) from None


def control(d):
    return canonical([d["EPOCH"], d["MAIN_RO"]]).encode()


def save_control(d):
    put(ROOT / "config/host-state.json", control(d))


def prompt_paths(d):
    if not sys.stdin.isatty():
        return
    for name in ("MAIN", "SECONDARY_1", "QUARANTINE", "TARGET"):
        text = {
            "MAIN": "Main, Pflichtfeld und anfangs nur lesend",
            "SECONDARY_1": "Secondary, optional",
            "QUARANTINE": "Quarantäne, erforderlich für Dateiaktionen",
            "TARGET": "Ziel unter Main für Secondary-Übernahmen",
        }[name]
        chosen = input(
            text + " [" + (d.get(name) or "leer") + "] · Enter übernimmt den Wert  "
        ).strip()
        if chosen:
            d[name] = chosen
    for v in d.values():
        require(v.isprintable() or not v, "Ungültige Eingabe.")
    parse(encode(d).decode())


def deployment(d):
    return sha(encode({k: v for k, v in d.items() if k not in ("MAIN_RO", "EPOCH")}))


def compose_from_layout(cfg):
    local = {"PID_LIMIT": cfg["pid_limit"], "MAIN": cfg["roots"]["main"]["path"]}
    for k, item in cfg["roots"].items():
        if k != "main":
            local["SECONDARY_" + k[1:]] = item["path"]
    if cfg["quarantine"]:
        local["QUARANTINE"] = cfg["quarantine"]["path"]
    if cfg["delivery"]:
        local["TARGET"] = cfg["delivery"]["path"]
    return compose(local)


def verified_compose(cfg, content):
    # Allow exactly the generated RC template during migration, never custom commands.
    expected = compose_from_layout(cfg)
    if content == expected:
        return True
    previous = cfg.get("startup", {}).get("PDC_IMAGE")
    if previous in (PREVIOUS, RC2, EARLIER):
        return content == expected.replace(IMAGE.encode(), previous.encode(), 1)
    if cfg.get("startup", {}).get("PDC_IMAGE") != LEGACY_IMAGE:
        return False
    legacy = expected.replace(
        ("  image: " + IMAGE + "\n  pull_policy: missing").encode(),
        b'  image: "${PDC_IMAGE:?PDC_IMAGE fehlt}"',
        1,
    )
    return content == legacy


def pull_image():
    print("Lade das Image aus der GitHub Container Registry ·", IMAGE, flush=True)
    try:
        docker("pull", IMAGE)
    except subprocess.CalledProcessError:
        raise ValueError(
            "GHCR-Download fehlgeschlagen. Paketversion, Sichtbarkeit und Docker-Anmeldung prüfen. Bisherige Container bleiben unverändert."
        ) from None


def install(d, change=False, offline=False):
    old = json.loads(read(LAYOUT)) if change else None
    require(change or not LAYOUT.exists(), "Bereits eingerichtet. Verwende start oder reconfigure.")
    if not change:
        require(
            not (ROOT / "data/pdc2.sqlite3").exists()
            and not (ROOT / "config/ui/settings.json").exists(),
            "Frischen Projektordner wählen.",
        )
    cfg = validated(d, old)
    if not offline:
        port_check(d)
        if d.get("PDC_NETWORK", "bridge") != "bridge":
            bridge = docker(
                "network", "inspect", "--format", "{{.Driver}}", d["PDC_NETWORK"], check=False
            )
            require(
                bridge.returncode == 0 and bridge.stdout.strip() == "bridge",
                "PDC_NETWORK muss ein vorhandenes Docker-Bridge-Netz sein.",
            )
    if not offline and not change:
        pull_image()
    private_dirs(d)
    if not offline:
        pid = docker("info", "--format", "{{.PidsLimit}}", check=False)
        if pid.stdout.strip().lower() == "false":
            d["PID_LIMIT"] = "0"
            print("Hinweis · Kein PID-Limit auf diesem Host. Die Einrichtung wird fortgesetzt.")
    d.update(MAIN_RO="true", EPOCH=secrets.token_hex(16))
    cfg["environment"] = deployment(d)
    cfg["pid_limit"] = d.get("PID_LIMIT", "96")
    cfg["startup"] = {
        k: d[k]
        for k in (
            "PUID",
            "PGID",
            "WEB_BIND_IP",
            "WEB_PORT",
            "PDC_NETWORK",
            "FORWARDED_ALLOW_IPS",
            "HTTPS_REQUIRED",
            "SCAN_RAM",
            "PID_LIMIT",
        )
        if k in d
    }
    cfg["startup"]["PDC_IMAGE"] = IMAGE
    if old:
        cfg["bootstrap"] = old["bootstrap"]
    else:
        token = secrets.token_urlsafe(24)
        cfg["bootstrap"] = sha(token.encode())
    put(ENV, encode(d))
    put(PROJECT, compose(d), 0o644)
    put(LAYOUT, canonical(cfg).encode(), 0o644)
    save_control(d)
    if not old:
        print("Einrichtungscode für den Browser, nur jetzt sichtbar:", token, flush=True)
    print("Projektname", project_name())
    print(
        "Einrichtung vorbereitet. Standardmodus Manuell. Aufruf im Browser mit Port", d["WEB_PORT"]
    )


def verify(d):
    cfg = json.loads(read(LAYOUT))
    require(
        cfg["environment"] == deployment(d) and read(PROJECT) == compose(d),
        "Geänderte Konfiguration. Zuerst getrennt prüfen und reconfigure ausführen.",
    )
    require(
        d["MAIN_RO"] in ("true", "false") and re.fullmatch("[0-9a-f]{32}", d["EPOCH"]),
        "Steuerwerte ungültig.",
    )
    require(
        read(ROOT / "config/host-state.json", os.getuid()) == control(d),
        "MAIN_RO und EPOCH nur über einen geprüften Writer-Wechsel ändern.",
    )
    return cfg


def apply(d):
    cfg = verify(d)
    uid = int(d["PUID"])
    content = read(REQUEST, uid)
    r = json.loads(content)
    body = r["body"]
    expected = hmac.digest(
        read(ROOT / "keys/pdc_switch", uid), canonical(body).encode(), "sha256"
    ).hex()
    require(hmac.compare_digest(r["mac"], expected), "Auftrag nicht authentisch.")
    require(
        body["revision"] == cfg["revision"]
        and body["mode"] in ("auto", "manual")
        and 0 <= time.time() - body["created"] < 1800,
        "Abgelaufen oder falsche Konfiguration. Im Dashboard erneut bestätigen.",
    )
    token = body["token"]
    require(
        re.fullmatch("[0-9a-f]{32}", token)
        and (
            body["epoch"] == d["EPOCH"]
            or (token == d["EPOCH"] and d["MAIN_RO"] == str(body["mode"] == "manual").lower())
        ),
        "Veralteter Auftrag.",
    )
    if body["mode"] == "auto":
        require(
            cfg["quarantine"] and not cfg["roots"]["main"].get("external"),
            "Quarantäne fehlt oder Main ist extern geschützt.",
        )
    require(validated(d, cfg)["delivery"] == cfg["delivery"], "Zielordner geändert.")
    d.update(MAIN_RO="true" if body["mode"] == "manual" else "false", EPOCH=token)
    put(ENV, encode(d))
    save_control(d)
    dc("config", "--quiet")
    dc("up", "-d", "--no-deps", "--force-recreate", "--no-build", "writer")
    require(read(REQUEST, uid) == content, "Neuer Auftrag liegt vor. Erneut prüfen.")
    os.replace(REQUEST, ROOT / "config/switch/last.json")
    print("Writer neu erstellt. Status im Dashboard prüfen.")


def main():
    parser = argparse.ArgumentParser(
        description="PDC Host · einmalige Vorbereitung und Rechtewechsel"
    )
    parser.add_argument(
        "command",
        choices=["setup", "start", "apply", "scheduled", "check", "reconfigure", "status"],
    )
    parser.add_argument(
        "--offline", action="store_true", help="Nur Einrichtung, ohne Docker-Befehle"
    )
    a = parser.parse_args()
    require(os.getuid() == 0, "Mit sudo auf dem Docker-Host ausführen.")
    os.umask(0o077)
    for p in (ROOT, ROOT / "scripts", Path(__file__).resolve()):
        require(
            p.stat().st_uid == 0 and not p.stat().st_mode & 0o022,
            "Projektordner, scripts und host.py müssen root gehören und vor fremden Schreibzugriffen geschützt sein.",
        )
    if a.command == "scheduled" and not REQUEST.is_file():
        return
    if a.command != "setup":
        for p in (ENV, PROJECT, LAYOUT, ROOT / "config", ROOT / "keys"):
            require(
                p.resolve() == p and p.stat().st_uid == 0 and not p.stat().st_mode & 0o022,
                "Steuerdateien nur für root schreibbar halten. Eigentümer prüfen.",
            )
    with os.fdopen(
        os.open(str(ROOT / ".host.lock"), os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600), "r+"
    ) as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        env_path = (
            ROOT / "scripts/host.env.example"
            if a.command == "setup" and not os.path.lexists(ENV)
            else ENV
        )
        d = parse(read(env_path).decode("utf-8-sig"))
        if a.command == "setup":
            require(
                not (ROOT / "config/meta/layout.json").exists(),
                "Projekt ist bereits im Container Manager eingerichtet. Keine Host-Einrichtung anwenden.",
            )
            prompt_paths(d)
        if a.command in ("setup", "reconfigure"):
            if a.command == "reconfigure":
                verify_paths = json.loads(read(LAYOUT))
                validated(d, verify_paths)
                require(not REQUEST.exists(), "Moduswechsel zuerst abschließen.")
                require(
                    verified_compose(verify_paths, read(PROJECT)),
                    "Unerwartete Compose-Datei. Geprüfte Projektdatei wiederherstellen.",
                )
                if not a.offline:
                    pull_image()
                    docker("ps", "--quiet", check=True)
                    ids = docker(
                        "ps",
                        "-q",
                        "--filter",
                        "label=com.docker.compose.project=" + project_name(),
                        check=False,
                    )
                    require(ids.returncode == 0, "Containerliste nicht lesbar.")
                    if ids.stdout.strip():
                        containers = ids.stdout.split()
                        require(
                            all(re.fullmatch("[a-f0-9]{12,64}", i) for i in containers),
                            "Containerliste ungültig.",
                        )
                        docker("stop", "-t", "90", *containers)
                else:
                    raise ValueError("Für reconfigure ist Docker erforderlich.")
            install(d, a.command == "reconfigure", a.offline)
            if not a.offline:
                dc("config", "--quiet")
                dc("up", "-d", "--no-build", "--force-recreate")
            return
        verify(d)
        if a.command in ("scheduled", "apply"):
            apply(d)
        elif a.command == "start":
            dc("up", "-d", "--no-build")
        elif a.command == "status":
            dc("ps")
        else:
            dc("config", "--quiet")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError, subprocess.SubprocessError) as e:
        sys.exit("Stopp · " + str(e))
