"""Short, flushed container logs. Never format exception text or configuration values."""

import os
import sys
import time
from datetime import datetime
from ipaddress import IPv4Address, IPv4Network

from . import __version__, service_log


class SettingError(ValueError):
    """Only for static, developer-supplied setting names and constraints."""


def emit(service, state, message):
    timestamp = datetime.now().astimezone().isoformat(timespec="milliseconds")
    line = f"{timestamp} [PDC {__version__}] [{service}] [{state}] {message}"
    service_log.append(service, line)
    print(
        line,
        file=sys.stderr if state == "FEHLER" else sys.stdout,
        flush=True,
    )


def silent(code, description, hint):
    """No startup messages for maintenance or health-check commands."""


class Startup:
    """A phase ends only when the next one starts or the block exits successfully."""

    def __init__(self, service, *, worker=False):
        self.service = service
        self.worker = worker
        self.code = None
        self.hint = "Dienstkonfiguration prüfen."

    def __enter__(self):
        if not self.worker:
            emit(self.service, "START", "Initialisierung beginnt.")
        return self

    def step(self, code, description, hint):
        self._finish()
        self.code, self.hint = code, hint
        self.started = time.monotonic()
        emit(self.service, "BEGINN", f"{code} · {description}")

    def _finish(self):
        if self.code:
            elapsed = (time.monotonic() - self.started) * 1000
            emit(self.service, "OK", f"{self.code} · {elapsed:.0f} ms")
            self.code = None

    def __exit__(self, kind, error, traceback):
        if error is None:
            self._finish()
        elif isinstance(error, Exception):
            # OS/SQLite exceptions can contain paths. Log codes and fixed guidance only.
            detail = kind.__name__
            if isinstance(error, OSError) and error.errno is not None:
                detail += f" errno={error.errno}"
            if getattr(error, "sqlite_errorcode", None) is not None:
                detail += f" sqlite={error.sqlite_errorcode}"
            hint = str(error) if isinstance(error, SettingError) else self.hint
            emit(self.service, "FEHLER", f"{self.code or 'START'} · {detail} · {hint}")
            if self.worker:
                # Gunicorn must classify this as worker boot failure.
                raise RuntimeError("PDC-Worker konnte nicht starten") from None
            raise SystemExit(1) from None


def validate_binding():
    """Validate host-side settings before Gunicorn starts, without logging addresses."""
    try:
        host = IPv4Address(os.getenv("WEB_BIND_IP", "127.0.0.1"))
    except ValueError:
        raise SettingError("WEB_BIND_IP muss eine IPv4-Adresse sein.") from None
    networks = ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")
    if str(host) != "127.0.0.1" and not any(host in IPv4Network(net) for net in networks):
        raise SettingError("WEB_BIND_IP muss eine private LAN-Adresse oder 127.0.0.1 sein.")
    port = os.getenv("WEB_PORT", "8096")
    if not (
        port.isascii()
        and port.isdecimal()
        and len(port) <= 5
        and 1 <= int(port) <= 65535
        and str(int(port)) == port
    ):
        raise SettingError("WEB_PORT muss ein einzelner TCP-Port von 1 bis 65535 sein.")
    if address := os.getenv("PDC_CONTAINER_IP"):
        try:
            container = IPv4Address(address)
        except ValueError:
            raise SettingError("PDC_CONTAINER_IP muss leer oder eine IPv4-Adresse sein.") from None
        if container == host:
            raise SettingError("PDC_CONTAINER_IP und WEB_BIND_IP müssen verschieden sein.")
