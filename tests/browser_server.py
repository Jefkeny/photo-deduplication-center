"""Temporary browser fixture. Exercise a slow account write, concurrent tabs and first scan."""

import os
import signal
import sys
import tempfile
import threading
import time
from pathlib import Path
from socketserver import ThreadingMixIn
from wsgiref.simple_server import WSGIServer, make_server

sys.path[:0] = [os.getcwd(), os.path.abspath("tests")]

from support import C, S, V, picture, setup

from pdc.web import application


class Server(ThreadingMixIn, WSGIServer):
    daemon_threads = True


login_record = V.login_record


def slow_record(*args):
    time.sleep(1.6)
    return login_record(*args)


status_read = threading.Event()


def fixture(env, start_response):
    response = application(env, start_response)
    if env["PATH_INFO"] == "/scan/status":
        status_read.set()
    return response


def scan_after_login():
    if status_read.wait(40):
        S.scan()


with tempfile.TemporaryDirectory() as d:

    def stop(signum, frame):
        raise SystemExit(0)

    signal.signal(signal.SIGTERM, stop)
    code = setup(Path(d))
    img = picture(4)
    for n in ("main/A.jpg", "s1/B.jpg"):
        (C.PHOTOS / n).write_bytes(img)
    V.login_record = slow_record
    threading.Thread(target=scan_after_login, daemon=True).start()
    with make_server("127.0.0.1", 0, fixture, server_class=Server) as srv:
        print(srv.server_port, code, flush=True)
        srv.serve_forever()
