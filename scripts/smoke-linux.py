#!/usr/bin/env python3
"""Exercise the actual Python services over loopback on generated files only."""

import hashlib
import http.cookiejar
import os
import re
import secrets
import socket
import sqlite3
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]


def require(test, description):
    if not test:
        raise RuntimeError(description)


if os.getuid() == 0 or os.getgid() == 0:
    raise SystemExit("Mit normaler lokaler UID/GID ausführen")
with tempfile.TemporaryDirectory() as work:
    root = Path(work)
    photos, data, quarantine = [root / d for d in ("photos", "data", "quarantine")]
    for p in (photos, data, quarantine):
        p.mkdir()
    im = Image.new("RGB", (480, 324), "#324a88")
    draw = ImageDraw.Draw(im)
    for i in range(12):
        draw.ellipse((i * 24, i * 15, i * 24 + 110, i * 15 + 80), outline="white", width=4)
    for name in ["a.jpg", "b.jpg"]:
        im.save(photos / name)

    def snapshot():
        return {
            p.name: (
                p.stat().st_ino,
                p.stat().st_mtime_ns,
                hashlib.sha256(p.read_bytes()).hexdigest(),
            )
            for p in photos.iterdir()
        }

    before = snapshot()
    with socket.socket() as test:
        test.bind(("127.0.0.1", 0))
        port = test.getsockname()[1]
    password = secrets.token_hex(24)
    (root / "password").write_text(password)
    env = {
        "PATH": os.environ["PATH"],
        "HOME": work,
        "PHOTO_ROOT": str(photos),
        "DATA_ROOT": str(data),
        "QUARANTINE_ROOT": str(quarantine),
        "LIBRARY_ID": "smoke",
        "WEB_PASSWORD_FILE": str(root / "password"),
        "MODEL_DIR": os.getenv("MODEL_DIR", str(ROOT / "models")),
        "OPENBLAS_NUM_THREADS": "1",
        "OMP_NUM_THREADS": "1",
        "PYTHONDONTWRITEBYTECODE": "1",
        "SCAN_HOUR": "23",
        "TZ": "Europe/Berlin",
    }

    def sql(query):
        import contextlib

        with contextlib.closing(sqlite3.connect(data / "inventory.sqlite3")) as c:
            return c.execute(query).fetchone()

    jar = http.cookiejar.CookieJar()
    browser = urllib.request.build_opener(
        urllib.request.ProxyHandler({}), urllib.request.HTTPCookieProcessor(jar)
    )

    def request(path, post=None):
        body = urllib.parse.urlencode(post).encode() if post else None
        req = urllib.request.Request("http://127.0.0.1:" + str(port) + path, body)
        try:
            with browser.open(req, timeout=10) as res:
                return res.status, res.read()
        except urllib.error.HTTPError as error:
            with error:
                return error.code, error.read()

    def wait_for(check, child):
        for i in range(400):
            require(child.poll() is None, "Dienst beendet")
            try:
                if check():
                    return
            except (OSError, sqlite3.OperationalError):
                pass
            time.sleep(0.15)
        raise TimeoutError("Dienst nicht bereit")

    workers = []

    def launch(*args):
        p = subprocess.Popen([sys.executable, *args], cwd=ROOT, env=env)
        workers.append(p)
        return p

    def stop(p):
        p.terminate()
        p.wait(timeout=25)
        workers.remove(p)

    try:
        scanner = launch("-m", "pdc", "scanner")
        subprocess.run([sys.executable, "-m", "pdc", "init-web"], cwd=ROOT, env=env, check=True)
        web = launch(
            "-m",
            "gunicorn",
            "--no-control-socket",
            "--umask",
            "0o077",
            "--bind",
            f"127.0.0.1:{port}",
            "--workers",
            "1",
            "--threads",
            "2",
            "--timeout",
            "120",
            "--worker-tmp-dir",
            work,
            "pdc.wsgi:application",
        )
        wait_for(lambda: request("/health") == (200, b"ok"), web)
        status, login = request("/")
        require(
            status == 200 and b'action="/login"' in login and b"Exakter Scan" not in login,
            "Anmeldung fehlt",
        )
        challenge = re.search(rb'name="csrf" value="([^"]+)"', login)[1].decode()
        status, body = request(
            "/login", {"username": "admin", "password": password, "csrf": challenge}
        )
        require(
            status == 200 and b"Exakter Scan" in body and b'action="/logout"' in body, "Startseite"
        )
        token = re.search(rb'name="csrf" value="([^"]+)"', body)[1].decode()
        require(
            request("/action", post={"action": "scan", "target": "full", "csrf": "bad"})[0] == 403,
            "CSRF",
        )
        require(
            request("/action", post={"action": "scan", "target": "full", "csrf": token})[0] == 200,
            "Formular",
        )
        wait_for(lambda: sql("SELECT id FROM jobs WHERE target='full' AND status='done'"), scanner)
        require(
            sql("SELECT count(*) FROM files WHERE length(embedding)=2000")[0] == 2,
            "Modellinitialisierung",
        )
        pid = sql("SELECT id FROM pairs WHERE kind='exact' AND active=1")[0]
        require(
            request("/preview?pair=" + pid + "&side=a")[1].startswith(b"\xff\xd8"), "JPEG Vorschau"
        )
        for path in (
            "/groups",
            "/pairs?kind=exact",
            "/pairs?kind=similar",
            "/pairs?kind=review",
            "/jobs",
            "/errors",
            "/quarantine",
        ):
            require(request(path)[0] == 200, path)
        subprocess.run(
            [sys.executable, "-m", "pdc", "health", "scanner"], cwd=ROOT, env=env, check=True
        )
        stop(scanner)
        scanner = launch("-m", "pdc", "scanner")
        require(
            request("/action", post={"action": "scan", "target": "exact", "csrf": token})[0] == 200,
            "Scan nach Neustart",
        )
        wait_for(lambda: sql("SELECT id FROM jobs WHERE target='exact' AND status='done'"), scanner)
        require(
            "2 Cache"
            in sql("SELECT summary FROM runs WHERE mode='exact' ORDER BY rowid DESC LIMIT 1")[0],
            "Cache fehlt",
        )
        require(
            sql("PRAGMA quick_check")[0] == "ok"
            and snapshot() == before
            and not list(quarantine.iterdir()),
            "Integrität",
        )
        status, logged_out = request("/logout", {"csrf": token})
        require(
            status == 200 and b'action="/login"' in logged_out and b"abgemeldet" in logged_out,
            "Abmeldung",
        )
        require(
            request("/preview?pair=" + pid + "&side=a")[0] == 403, "Abgemeldeter Vorschauzugriff"
        )
        print(
            "OK · Gunicorn · Formular-Login · Abmeldung · CSRF · Vollscan · Modelle · Vorschau · 7 Ansichten · Scanner-Neustart · Cache · Dateiintegrität"
        )
    finally:
        while workers:
            stop(workers[-1])
