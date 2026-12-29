import ctypes
import errno
import os
import stat

from . import core as C


def rename_noreplace(srcfd, src, dstfd, dst):
    """Linux atomic rename; fail closed if unsupported. Never overwrite."""
    libc = ctypes.CDLL(None, use_errno=True)
    fn = getattr(libc, "renameat2", None)
    if fn is None:
        raise OSError(errno.ENOSYS, "renameat2 fehlt")
    fn.argtypes = [ctypes.c_int, ctypes.c_char_p, ctypes.c_int, ctypes.c_char_p, ctypes.c_uint]
    fn.restype = ctypes.c_int
    if fn(srcfd, os.fsencode(src), dstfd, os.fsencode(dst), 1) != 0:
        err = ctypes.get_errno()
        raise OSError(err, os.strerror(err))
    os.fsync(srcfd)
    os.fsync(dstfd)


def verify_at(fd, name, sha, expected=None):
    f = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=fd)
    with os.fdopen(f, "rb") as stream:
        s = os.fstat(stream.fileno())
        if not stat.S_ISREG(s.st_mode) or s.st_nlink != 1:
            raise ValueError("Kein exklusives reguläres Bild")
        h, sig = C.digest_stream(stream)
        if h != sha or (expected is not None and sig != expected):
            raise ValueError("Datei geändert")
        return sig
