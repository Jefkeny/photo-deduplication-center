import os
import signal
import sys
import tempfile
from pathlib import Path

sys.path[:0] = [os.getcwd(), os.path.abspath("tests")]
from wsgiref.simple_server import make_server

from support import C, S, picture, setup

from pdc.web import application

with tempfile.TemporaryDirectory() as d:

    def stop(signum, frame):
        raise SystemExit(0)

    signal.signal(signal.SIGTERM, stop)
    code = setup(Path(d))
    img = picture(4)
    for n in ("main/A.jpg", "s1/B.jpg"):
        (C.PHOTOS / n).write_bytes(img)
    S.scan()
    with make_server("127.0.0.1", 0, application) as srv:
        print(srv.server_port, code, flush=True)
        srv.serve_forever()
