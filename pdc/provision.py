"""One-time, offline setup inside the image. Input is a private pipe, never argv."""

import json
import os
import sys

from . import vault as V


def main():
    if os.getuid() == 0 or os.getgid() == 0:
        raise ValueError("Einrichtung braucht eine normale Dienstkennung.")
    obj = json.loads(sys.stdin.buffer.read(131072))
    if set(obj) == {"reset"}:
        old = V.account()
        V.save("ui", V.login_record(old["user"], obj["reset"]))
        if not V.check_password(obj["reset"]):
            raise RuntimeError()
    else:
        V.initialize(**obj)
    print("Privater Speicher geprüft.")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:  # noqa: BLE001 - prevent credential data in diagnostics
        print(
            "Einrichtung nicht abgeschlossen. Ordner, Rechte und Eingaben prüfen. Fehlerklasse "
            + type(exc).__name__,
            file=sys.stderr,
        )
        raise SystemExit(1) from None
