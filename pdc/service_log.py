"""Small bounded service logs. Only static messages and counters are accepted."""

import logging
import os
import stat
from pathlib import Path

SERVICES = {"web": "Web", "scanner": "Scanner", "writer": "Writer"}
CAP = 512 * 1024


def _root():
    return Path(os.getenv("DATA_ROOT", "/data"))


def _path(service):
    if service not in SERVICES:
        raise ValueError("Unbekannter Dienst")
    return _root() / f"pdc-{service}.log"


def _open(path, flags):
    fd = os.open(path, flags | os.O_NONBLOCK | os.O_NOFOLLOW, 0o600)
    info = os.fstat(fd)
    if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_uid != os.getuid():
        os.close(fd)
        raise OSError("Ungeeignete Protokolldatei")
    return fd


def append(service, message):
    # A missing or unwritable data mount must never hide the original stdout error.
    if service not in SERVICES:
        return
    try:
        path = _path(service)
        line = (message.replace("\r", " ").replace("\n", " ")[:800] + "\n").encode()
        with os.fdopen(_open(path, os.O_APPEND | os.O_CREAT | os.O_WRONLY), "ab") as out:
            if os.fstat(out.fileno()).st_size + len(line) <= CAP:
                out.write(line)
                return
        os.replace(path, str(path) + ".1")
        with os.fdopen(_open(path, os.O_APPEND | os.O_CREAT | os.O_WRONLY), "ab") as out:
            out.write(line)
    except OSError:
        pass


def tail(service):
    rows = []
    path = _path(service)
    for source in (str(path) + ".1", path):
        try:
            with os.fdopen(_open(source, os.O_RDONLY), "rb") as f:
                offset = max(0, os.fstat(f.fileno()).st_size - 65536)
                f.seek(offset)
                if offset:
                    f.readline(4096)
                rows.extend(f.read(65536).decode(errors="replace").splitlines())
        except OSError:
            continue
    return "\n".join(rows[-200:])


class ServiceHandler(logging.Handler):
    def __init__(self, service):
        super().__init__()
        self.service = service
        self.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(message)s"))

    def emit(self, record):
        if record.name in {"pdc.scan", "pdc.writer", "pdc.export"} and not record.exc_info:
            append(self.service, self.format(record))
