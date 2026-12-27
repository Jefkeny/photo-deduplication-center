import logging
import os
import sys
import time
from pathlib import Path

from . import core, options, service_log
from .startup import SettingError, Startup, emit, validate_binding

os.umask(0o077)
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
role = sys.argv[1] if len(sys.argv) > 1 else "init"


def validate_service(boot):
    if core.vault.active():
        host = options.current_host()
        if host["LIBRARY_MODE"] == "staging":
            boot.step(
                "STAGING",
                "Importpfad, Freigabe und Startprofil prüfen",
                "Eigene .env.staging und compose.staging.yml verwenden.",
            )
            issues = options.staging_issues(host)
            if issues:
                raise SettingError(" ".join(issues))
        boot.step(
            "EINSTELLUNGEN",
            "Geschützte Einstellungen lesen",
            "PDC_CONFIG_DIR/options/settings.json sowie Eigentümer und Zugriffsrechte prüfen.",
        )
        core.vault.refresh()
    core.validate_runtime(role, step=boot.step)
    if not core.flag("CHECK_MOUNTS"):
        emit(
            boot.service,
            "WARNUNG",
            "Mountprüfung deaktiviert. Für den NAS-Betrieb CHECK_MOUNTS aktivieren.",
        )


if role in ("scanner", "writer"):
    logging.getLogger("pdc").addHandler(service_log.ServiceHandler(role))
if role in ("init", "notify", "cancel-writes", "backup"):
    core.validate_runtime(role)
if role == "init":
    core.init_db()
elif role == "init-web":
    with Startup("web") as boot:
        boot.step(
            "NETZ",
            "NAS-Adresse, Port und optionale Container-IP prüfen",
            "WEB_BIND_IP, WEB_PORT und PDC_CONTAINER_IP prüfen.",
        )
        validate_binding()
        validate_service(boot)
        core.init_db(step=boot.step)
        boot.step(
            "WEB-MODULE",
            "Webanwendung und Bilddecoder laden",
            "Abhängigkeiten und Version des PDC-Images prüfen.",
        )
        from .web import auth

        boot.step(
            "ANMELDUNG",
            "Lokale Anmeldekonfiguration prüfen",
            "Zugangsspeicher für WEB_USER und WEB_PASSWORD prüfen. Bei einem Update zuerst einrichten.",
        )
        auth.credentials()
    emit("web", "INFO", "Vorprüfung beendet. Gunicorn kann starten.")
elif role == "scanner":
    with Startup("scanner") as boot:
        validate_service(boot)
        boot.step(
            "SCAN-MODULE",
            "OpenCV, Bilddecoder und Vergleichsfunktionen laden",
            "Abhängigkeiten und Version des PDC-Images prüfen.",
        )
        from .scanner import loop, prepare

        hour, weekday, recovered = prepare(boot.step)
    day = ("Mo", "Di", "Mi", "Do", "Fr", "Sa", "So")[weekday]
    emit(
        "scanner",
        "BEREIT",
        f"Zeitplan täglich ab {hour:02d}:00 Uhr, Vollscan {day}. "
        f"Erneut eingereihte Scans · {recovered}. Modelle werden beim Vollscan geladen.",
    )
    loop(hour, weekday)
elif role == "writer":
    with Startup("writer") as boot:
        validate_service(boot)
        from .writer import loop, prepare

        prepare(boot.step)
    emit("writer", "BEREIT", "Schreibdienst bereit. Warte auf freigegebene Aufträge.")
    loop()
elif role == "notify":
    from .notify import loop

    loop()
elif role == "backup":
    core.backup_to(sys.argv[2])
elif role == "cancel-writes":
    core.init_db()
    with core.operation_lock(block=False), core.db() as c:
        count = c.execute(
            "UPDATE jobs SET status='cancelled',finished=?,message='Administrativ abgebrochen' WHERE action IN ('move','restore','export') AND status='queued'",
            (core.now(),),
        ).rowcount
        print(f"{count} offene Schreibaufträge abgebrochen; keine Dateien geändert")
elif role == "health":
    service = sys.argv[2]
    if service == "web":
        import urllib.request

        with urllib.request.urlopen("http://127.0.0.1:8080/health", timeout=5) as r:
            if r.status != 200 or r.read(8) != b"ok":
                raise SystemExit("Web nicht bereit")
    else:
        base = Path(os.getenv("OUTBOX_ROOT", "/outbox")) if service == "notify" else core.DATA
        age = time.time() - (base / f"heartbeat-{service}").stat().st_mtime
        if not 0 <= age < 300:
            raise SystemExit(f"Heartbeat {age:.0f}s alt")
elif role == "selftest":
    import tempfile

    import numpy as np
    from PIL import Image

    from .quality import features, model

    with tempfile.TemporaryDirectory() as d:
        p = Path(d) / "test.jpg"
        Image.fromarray(
            np.random.default_rng(42).integers(0, 255, (192, 256, 3), dtype=np.uint8)
        ).save(p)
        result, color, embedding = features(p, model())
        if result[4] is None or len(embedding) != 2000 or len(color) != 192:
            raise RuntimeError("Modell-Selbsttest fehlgeschlagen")
        print("BRISQUE + MobileNetV2 + pHash + Farbe: OK")
else:
    raise SystemExit("Unbekannte Rolle")
