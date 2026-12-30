"""Non-root container entry points. One scanner, one writer, one authenticated Web worker."""

import os
import re
import sys
import time
from pathlib import Path

from . import bootstrap, diagnostics
from . import core as C


def validate(role):
    cfg = C.layout()
    if not os.getuid() or not os.getgid():
        raise ValueError("Keine Root-Kennung zulässig.")
    mounts = {l.split()[4] for l in Path("/proc/self/mountinfo").read_text().splitlines()}
    if C.vault.gui():
        bootstrap.verify_runtime(cfg, role)
    required = {str(C.PHOTOS / n) for n in cfg["roots"]}
    if cfg["quarantine"] and role in ("writer", "web"):
        required.add(str(C.QUARANTINE))
    if cfg["delivery"] and role == "writer":
        required.add(str(C.TARGET))
    if not required <= mounts:
        raise ValueError("Bibliotheken und Mounts kontrollieren.")
    for m in required:
        if any(other.startswith(m + "/") for other in mounts):
            raise ValueError("Untergeordnete Mounts sind gesperrt.")
        expected = role != "writer" or (
            m == str(C.PHOTOS / "main") and os.environ["MAIN_RO"] != "false"
        )
        if m.startswith(str(C.PHOTOS) + "/") and cfg["roots"][Path(m).name].get("external"):
            expected = True
        if bool(os.statvfs(m).f_flag & os.ST_RDONLY) != expected:
            raise ValueError("Schreibschutz entspricht nicht der Freigabe.")
    return cfg


def report_writer(c, cfg):
    from . import writer

    mode = "manual" if os.environ.get("MAIN_RO") == "true" else "auto"
    epoch = cfg["epoch"] if C.vault.gui() else os.environ["EPOCH"]
    if not re.fullmatch("[a-f0-9]{32}", epoch):
        raise ValueError("EPOCH ungültig.")
    if mode == "auto" and C.setting(c, "mode_signature") != C.sign(
        ["auto", cfg["revision"], epoch]
    ):
        raise ValueError("Aktivierung im Dashboard erforderlich.")
    if C.setting(c, "epoch") != epoch:
        C.set_setting(c, "verified", "")
        C.set_setting(c, "reconcile", 1)
        C.set_setting(c, "scan", 1)
    C.set_setting(c, "epoch", epoch)
    C.set_setting(c, "active", mode)
    C.set_setting(c, "authorized", cfg["revision"] if mode == "auto" else "")
    if not C.mode_pending():
        writer.ready(c)
    C.event(
        c,
        "Writer online · " + ("Main schreibgeschützt" if mode == "manual" else "Main freigegeben"),
    )


def watch_state():
    import hashlib

    h = hashlib.sha256()

    def failed(err):
        raise err

    for root, dirs, files in os.walk(C.PHOTOS, followlinks=False, onerror=failed):
        dirs[:] = sorted(n for n in dirs if not C.ignored(n))
        for name in sorted(files):
            if C.ignored(name):
                continue
            f = Path(root) / name
            h.update(os.fsencode(str(f)))
            h.update(repr(C.signature(f.lstat())).encode())
    return h.hexdigest()


def due(c, p):
    from datetime import datetime

    previous = int(C.setting(c, "last_scan", "0"))
    now = datetime.now()
    last = datetime.fromtimestamp(previous)
    if C.setting(c, "scan") == "1" or not previous:
        return True
    if C.setting(c, "missing") or C.setting(c, "visual_retry") == "1":
        return C.now() - previous >= 900
    if p["period"] == "hourly":
        return C.now() - previous >= 3600
    if p["period"] == "watch":
        if C.now() - int(C.setting(c, "watched", 0)) < 120:
            return False
        state = watch_state()
        changed = state != C.setting(c, "tree")
        C.set_setting(c, "watched", C.now())
        C.set_setting(c, "tree", state)
        return changed or C.now() - previous >= 3600
    if p["period"] == "weekly" and now.weekday() != p["weekday"]:
        return False
    return now.hour >= p["hour"] and last < now.replace(
        hour=p["hour"], minute=0, second=0, microsecond=0
    )


def loop(role):
    from . import plans, scanner, writer

    if role == "writer":
        with C.operation_lock(), C.db() as c:
            writer.recover(c)
            report_writer(c, C.layout())
    else:
        with C.operation_lock(), C.db() as c:
            C.set_setting(c, "scan", 1)
            C.set_setting(c, "verified", "")
            c.execute("UPDATE tasks SET status='veraltet' WHERE status='queued'")
            c.execute("UPDATE plans SET status='veraltet' WHERE status='queued'")
    last_purge = 0
    C.LOG.info("BEREIT · %s", role)
    while True:
        try:
            C.heartbeat(role)
            with C.db() as c:
                if C.setting(c, "setup") != "1":
                    wait = True
                else:
                    C.monitor(c)
                    wait = C.mode_pending() or C.setting(c, "paused") == "1"
                pending = c.execute(
                    "SELECT 1 FROM tasks WHERE status IN ('queued','running') LIMIT 1"
                ).fetchone()
                if not wait:
                    if role == "scanner":
                        wait = bool(pending) or not due(c, C.policy(c))
                    else:
                        wait = bool(
                            C.setting(c, "missing") or C.setting(c, "attention") or not pending
                        )
                        if pending and not C.setting(c, "verified"):
                            c.execute("UPDATE tasks SET status='veraltet' WHERE status='queued'")
                            c.execute("UPDATE plans SET status='veraltet' WHERE status='queued'")
                            C.set_setting(c, "scan", 1)
                            wait = True
                        if (
                            not pending
                            and not C.setting(c, "attention")
                            and C.now() - last_purge > 3600
                            and C.setting(c, "verified")
                        ):
                            plans.age_out(c)
                            last_purge = C.now()
            if not wait:
                if role == "scanner":
                    status = scanner.scan()
                    C.LOG.info("Abgleich · %s", status)
                else:
                    writer.run_next()
        except BlockingIOError:
            pass
        except Exception as exc:  # noqa: BLE001 - role boundary, do not leak paths or access data
            C.LOG.error("FEHLER · %s · %s", role, type(exc).__name__)
            with C.db() as c:
                C.set_setting(c, "verified", "")
                C.set_setting(c, "reconcile", 1)
                C.set_setting(c, "scan", 1)
                C.event(c, role + " · technischer Stopp · " + type(exc).__name__, "error")
            time.sleep(60)
        time.sleep(4 if role == "writer" else 10)


def scanner_loop():
    # The notifier can check liveness even when Compose retained the old notify container.
    import fcntl

    fd = os.open(C.OUTBOX, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        loop("scanner")
    finally:
        os.close(fd)


def main():
    os.umask(0o077)
    role = sys.argv[1]
    if role == "health":
        name = sys.argv[2]
        if name == "web":
            from http.client import HTTPConnection

            h = HTTPConnection("127.0.0.1", 8080, timeout=4)
            h.request("GET", "/health")
            if h.getresponse().status != 200:
                raise SystemExit(1)
        else:
            p = C.OUTBOX / "heartbeat" if name == "notify" else C.DATA / ("heartbeat-" + name)
            if name == "notify" and C.vault.gui():
                from .notify import scanner_online

                if not scanner_online(C.OUTBOX):
                    raise SystemExit(1)
            if not p.is_file() or not 0 <= time.time() - p.stat().st_mtime < 300:
                raise SystemExit(1)
        return
    diagnostics.configure(role)
    C.LOG.info("START · Rechte und Dienste prüfen")
    if role == "setup":
        bootstrap.run()
        return
    if os.getuid() == 0 or os.getgid() == 0:
        raise ValueError("PUID und PGID prüfen.")
    if role == "notify":
        from . import notify

        if C.vault.gui():
            C.vault.private_dir(C.OUTBOX)
            C.vault.private_dir(C.vault.home() / "telegram")
            if len(C.vault.read(C.vault.key_file("telegram"))) != 32:
                raise ValueError("Telegram-Schlüssel prüfen.")
        C.LOG.info("BEREIT · Nur freigegebene Telegram-Ereignisse")
        notify.loop()
        return
    if role not in ("web", "writer", "scanner"):
        raise ValueError("Rolle unbekannt.")
    validate(role)
    C.LOG.info("Mounts geprüft · öffne Index")
    C.init_db()
    if role == "web":
        C.LOG.info("Webstart · Port 8080")
        os.environ["PDC_WEB_WORKER"] = "1"
        os.execvp(
            "gunicorn",
            [
                "gunicorn",
                "--umask",
                "0o077",
                "--no-control-socket",
                "--bind",
                "0.0.0.0:8080",
                "--workers",
                "1",
                "--threads",
                "3",
                "--timeout",
                "120",
                "--worker-tmp-dir",
                "/tmp",
                "pdc.web:application",
            ],
        )
    if role == "scanner" and C.vault.gui():
        scanner_loop()
    else:
        loop(role)


if __name__ == "__main__":
    try:
        main()
    except Exception as e:  # noqa: BLE001 - process entry point
        if isinstance(e, bootstrap.SetupError):
            message = str(e)
        elif isinstance(e, BlockingIOError):
            message = (
                "Projekt noch in Benutzung. Alle zugehörigen Dienste stoppen und erneut starten."
            )
        elif isinstance(e, PermissionError):
            message = "Dienstkonto, private Ordner und DSM-Berechtigungen prüfen."
        elif isinstance(e, FileNotFoundError):
            message = "Einbindung, Schlüssel oder Index fehlt. Projektordner und Sicherung prüfen."
        elif isinstance(e, OSError):
            message = f"Dateisystem prüfen. Betriebssystemfehler {e.errno}."
        elif sys.argv[1:2] == ["setup"]:
            message = "Startwerte in .env, private Ordner, Schlüssel und Index prüfen."
        else:
            message = "Konfiguration, Einbindungen und Berechtigungen prüfen."
        C.LOG.error("STARTFEHLER · %s · %s", type(e).__name__, message)
        sys.exit(1)
