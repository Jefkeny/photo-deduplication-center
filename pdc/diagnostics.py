"""Private, bounded PDC service logs in existing mounts. Docker still receives stdout."""

import logging
import os
import stat
import sys
from collections import deque

from . import __version__
from . import core as C
from . import vault as V

LIMIT = 1024 * 1024
ROLES = ("setup", "web", "writer", "scanner", "notify")


def private_log(info):
    return (
        stat.S_ISREG(info.st_mode)
        and info.st_nlink == 1
        and info.st_uid == os.getuid()
        and stat.S_IMODE(info.st_mode) == 0o600
    )


def append(directory, name, line):
    """Pin the private directory and refuse links, devices and external ownership."""
    dirfd = os.open(directory, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        info = os.fstat(dirfd)
        if info.st_uid != os.getuid() or stat.S_IMODE(info.st_mode) != 0o700:
            raise PermissionError

        def get_info(filename):
            try:
                entry = os.stat(filename, dir_fd=dirfd, follow_symlinks=False)
            except FileNotFoundError:
                return None
            if not private_log(entry):
                raise PermissionError
            return entry

        info = get_info(name)
        if info and info.st_size + len(line) > LIMIT:
            get_info(name + ".1")
            os.replace(name, name + ".1", src_dir_fd=dirfd, dst_dir_fd=dirfd)
        flags = os.O_WRONLY | os.O_APPEND | os.O_CREAT | os.O_NOFOLLOW | os.O_NONBLOCK
        fd = os.open(name, flags, 0o600, dir_fd=dirfd)
        try:
            if not private_log(os.fstat(fd)):
                raise PermissionError
            os.write(fd, line)
        finally:
            os.close(fd)
    finally:
        os.close(dirfd)


class ServiceLog(logging.Handler):
    def __init__(self, role):
        super().__init__()
        if role not in ROLES:
            raise ValueError("Unbekannter Dienst.")
        self.directory = C.OUTBOX if role == "notify" else C.DATA
        self.name_on_disk = role + ".log"
        self.buffer = deque(maxlen=32)
        self.warned = False

    def emit(self, record):
        # Limit the file sink to messages produced by PDC. No HTTP or third-party logs.
        if record.name not in ("pdc", "pdc.telegram"):
            return
        try:
            line = self.format(record).replace("\r", " ").replace("\n", " ")[:700] + "\n"
            self.buffer.append(line.encode("utf-8"))
            # Setup checks the mounts and drops root before it may open a private file.
            if os.getuid() == 0:
                return
            while self.buffer:
                append(self.directory, self.name_on_disk, self.buffer[0])
                self.buffer.popleft()
        except OSError:
            if not self.warned:
                print(
                    "PDC · Dateiprotokoll nicht verfügbar. Ordnerrechte prüfen.",
                    file=sys.stderr,
                    flush=True,
                )
                self.warned = True


def configure(role):
    fmt = logging.Formatter(
        "%(asctime)s [PDC " + __version__ + "] [" + role + "] %(levelname)s · %(message)s"
    )
    logger = C.LOG
    logger.setLevel(logging.INFO)
    logger.propagate = False
    handlers = [logging.StreamHandler(sys.stdout)]
    if V.gui():
        handlers.append(ServiceLog(role))
    for handler in handlers:
        handler.setFormatter(fmt)
    logger.handlers = handlers
