"""Gunicorn entry point. Report readiness once per worker on a successful probe."""

import threading

from .startup import Startup, emit

with Startup("web", worker=True) as boot:
    boot.step("WORKER", "Gunicorn-Worker lädt die Webanwendung", "Image und Abhängigkeiten prüfen.")
    from .web import application as serve

emit("web", "INFO", "Webanwendung geladen. Warte auf erfolgreichen Aufruf von /health.")
_lock = threading.Lock()
_ready = False


def application(env, start_response):
    if _ready or env.get("PATH_INFO") != "/health" or env.get("REQUEST_METHOD") != "GET":
        return serve(env, start_response)

    def observe(status, headers, *args):
        global _ready
        result = start_response(status, headers, *args)
        if status == "200 OK":
            with _lock:
                if not _ready:
                    emit(
                        "web", "BEREIT", "GET /health erfolgreich. Zugriff auf den Index bestätigt."
                    )
                    _ready = True
        return result

    return serve(env, observe)
