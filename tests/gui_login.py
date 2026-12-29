"""Exercise the initial form inside a disposable web container. No credentials in logs."""

import http.cookiejar
import re
import secrets
import urllib.parse
import urllib.request
from pathlib import Path

client = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
url = "http://127.0.0.1:8080"
file = Path("/config/ui/Einrichtungscode.txt")


def form(path, previous=None, **kw):
    data = None
    if previous:
        csrf = re.search(r'name="csrf" value="([^"]+)"', previous)[1]
        data = urllib.parse.urlencode(dict(kw, csrf=csrf)).encode()
    with client.open(url + path, data=data, timeout=30) as resp:
        assert resp.status == 200
        return resp.read().decode()


first = form("/")
assert "File Station" in first
code = file.read_text().strip()
assert len(code) == 32 and code not in first
second = form("/action", first, op="unlock", code=code)
assert "Bibliotheken prüfen" in second and code not in second and "<progress" in second
assert "Einrichtung bereits geöffnet" in form("/")
assert "Einrichtung bereits geöffnet" in form("/action", second, op="unlock", code=code)
ticket = re.search(r'name="ticket" value="([^"]+)"', second)[1]
pw = secrets.token_urlsafe(24)
third = form(
    "/action", second, op="setup", ticket=ticket, user="admin", new=pw, again=pw, confirm="1"
)
assert "Anmelden" in third and "Einrichtung abgeschlossen" in third and code not in file.read_text()
assert "Anmelden" in form("/action", second, op="unlock", code=code)
assert "Anmelden" in form("/setup/status")
fourth = form("/login", third, username="admin", password=pw)
assert "read only, nicht verändern" in fourth
print("PASS single-use setup, duplicate form blocked, status, login, Main read-only")
