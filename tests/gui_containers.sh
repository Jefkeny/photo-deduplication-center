#!/usr/bin/env bash
# No preparation of runtime directories, host.py, host Python or credentials.
set -euo pipefail
[[ "${GITHUB_ACTIONS:-}" == true && "${RUNNER_ENVIRONMENT:-}" == github-hosted ]]
repo="$PWD"
work=$(mktemp -d)
project="$work/volume1/docker/PDC"
mkdir -p "$project"
cp -R demo docker-compose.yaml "$project/"
cp .env.example "$project/.env"
cd "$project"
compose=(docker compose -p pdc_v2 -f docker-compose.yaml)
cleanup(){
  result=$?
  if [[ $result != 0 ]]; then
    "${compose[@]}" ps -a || true
    "${compose[@]}" logs --no-color --tail=80 || true
  fi
  "${compose[@]}" down --timeout 20 || true
}
trap cleanup EXIT
start(){
  "${compose[@]}" up -d --no-build
  test "$(docker inspect --format '{{.State.ExitCode}}' "$("${compose[@]}" ps -aq setup)")" = 0
  for i in {1..65}; do
    ids=$("${compose[@]}" ps -q web writer scanner notify)
    if [[ -n "$ids" ]] && [[ $(docker inspect --format '{{.State.Health.Status}}' $ids | grep -c '^healthy$') == 4 ]]; then
      "${compose[@]}" ps -a
      return 0
    fi
    sleep 2
  done
  return 1
}
test ! -e config && test ! -e keys && test ! -e data && test ! -e outbox
start
for log in data/{setup,web,scanner,writer}.log outbox/notify.log; do
  sudo grep -q 'START ·' "$log"
  test "$(sudo stat -c '%a:%u:%g' "$log")" = "600:1026:100"
done
sudo grep -q 'BEREIT' data/setup.log
sudo grep -q 'Weboberfläche gestartet' data/web.log
echo "PASS five private logs including setup and web worker"
sudo test -d config/telegram
sudo test -f config/meta/layout.json
sudo test -s config/ui/Einrichtungscode.txt
sudo test -f data/pdc2.sqlite3
sudo test -f keys/telegram/pdc_telegram
sudo test -d outbox
"${compose[@]}" exec -T writer python -c 'import os; assert os.getuid()==1026 and os.getgid()==100; assert os.statvfs("/libraries/main").f_flag & os.ST_RDONLY; assert not os.path.exists("/config/ui") and not os.path.exists("/run/secrets/telegram")'
"${compose[@]}" exec -T notify python -c 'import os; assert not any(os.path.exists(p) for p in ("/libraries","/data","/run/secrets/jobs","/config/ui"))'
"${compose[@]}" exec -T web python - < "$repo/tests/gui_login.py"
sudo sha256sum config/ui/settings.json config/meta/layout.json keys/{jobs/pdc_jobs,telegram/pdc_telegram,switch/pdc_switch} > "$work/pre-restart"
"${compose[@]}" down --timeout 20
start
sudo sha256sum --quiet -c "$work/pre-restart"
curl -fsSL http://127.0.0.1:8096/ | grep -Fq 'Benutzername'
"${compose[@]}" exec -T web python -c 'import sqlite3; c=sqlite3.connect("/data/pdc2.sqlite3"); assert c.execute("PRAGMA quick_check").fetchone()[0]=="ok"; assert c.execute("SELECT value FROM settings WHERE key=?",("setup",)).fetchone()[0]=="1"'
echo "PASS fresh Compose-only setup, login, recreate, persistent account, keys and database"
"${compose[@]}" down --timeout 20

# Same project template with four explicit, temporary media paths.
other="$work/volume1/docker/PDC-second"
mkdir -p "$other" "$work/main/reviewed" "$work/secondary" "$work/quarantine"
cp -R demo docker-compose.yaml "$other/"
sed -e "s|^PUID=.*|PUID=$(id -u)|" -e "s|^PGID=.*|PGID=$(id -g)|" \
    -e "s|^MAIN=.*|MAIN=$work/main|" -e "s|^TARGET=.*|TARGET=$work/main/reviewed|" \
    -e "s|^SECONDARY_1=.*|SECONDARY_1=$work/secondary|" \
    -e "s|^QUARANTINE=.*|QUARANTINE=$work/quarantine|" .env > "$other/.env"
cd "$other"
# Simulate a NAS archive extractor recreating all private binds for the service UID at 0755.
runtime=(data outbox config/{meta,ui,switch,telegram} keys/{jobs,switch,telegram})
mkdir -p "${runtime[@]}"
for dir in "${runtime[@]}"; do
  test -f "$repo/$dir/.pdc-empty" && test ! -s "$repo/$dir/.pdc-empty"
  cp "$repo/$dir/.pdc-empty" "$dir/"
done
chmod 755 "${runtime[@]}"
start
for dir in "${runtime[@]}"; do
  test "$(stat -c '%a:%u:%g' "$dir")" = "700:$(id -u):$(id -g)"
done
echo "PASS extracted empty 0755 binds restricted to 0700 with original UID:GID"
"${compose[@]}" exec -T writer python -c 'import os; assert os.statvfs("/libraries/main").f_flag & os.ST_RDONLY; assert all(not os.statvfs(p).f_flag & os.ST_RDONLY for p in ("/libraries/s1","/quarantine","/delivery"))'
"${compose[@]}" exec -T scanner python -c 'import os; assert all(os.statvfs(p).f_flag & os.ST_RDONLY for p in ("/libraries/s1","/libraries/main")); assert not os.path.exists("/run/secrets/switch")'
echo "PASS secondary, target, quarantine and read-only mounts"

"${compose[@]}" down --timeout 20

# Previous public image, pinned by manifest. This is also a cold pull using only setup.
previous="ghcr.io/jefkeny/photo-deduplication-center@sha256:7292b5c57c0cf267dadcfb98d73fc44146e1774cdf1e30d62ddd804e0f770293"
upgrade="$work/volume1/docker/PDC-upgrade"
mkdir -p "$upgrade"
cp -R demo "$upgrade/"
sed "s|^x-image: .*|x-image: \\&image $previous|" docker-compose.yaml > "$upgrade/docker-compose.yaml"
sed -e "s|^PUID=.*|PUID=$(id -u)|" -e "s|^PGID=.*|PGID=$(id -g)|" "$repo/.env.example" > "$upgrade/.env"
cd "$upgrade"
start
"${compose[@]}" exec -T web python - < "$repo/tests/gui_login.py"
"${compose[@]}" exec -T web python -c 'from PIL import Image; import sys; Image.new("RGB",(42,32),"navy").save(sys.stdout.buffer,format="JPEG")' > "$work/main/A.jpg"
cp "$work/main/A.jpg" "$work/secondary/B.jpg"
"${compose[@]}" down --timeout 20
sha256sum config/ui/settings.json config/telegram/access.enc keys/{jobs/pdc_jobs,telegram/pdc_telegram,switch/pdc_switch} "$work/main/A.jpg" "$work/secondary/B.jpg" > "$work/before-switch"
cp "$repo/docker-compose.yaml" .
# Missing import target must be diagnosed, without starting dependent services.
sed 's/^TARGET=.*/TARGET=/' "$other/.env" > .env
if "${compose[@]}" up -d --no-build; then
  echo "Expected setup to refuse incomplete import configuration"
  exit 1
fi
grep -q 'STARTFEHLER.*QUARANTINE und TARGET' data/setup.log
test -z "$("${compose[@]}" ps -q --status running web writer scanner notify)"
sha256sum --quiet -c "$work/before-switch"
echo "PASS incomplete configuration logged in File Station path, dependents stopped"
"${compose[@]}" down --timeout 20
cp "$other/.env" .env
start
grep -q 'Wechsel abgeschlossen' data/setup.log
sha256sum --quiet -c "$work/before-switch"
curl -fsSL http://127.0.0.1:8096/ | grep -Fq 'Benutzername'
"${compose[@]}" exec -T web python - <<'PYTHON'
import time
from pdc import core as C
assert C.database() != C.DB and C.DB.is_file()
for _ in range(60):
    with C.db() as c:
        assert C.setting(c, "setup") == "1"
        assert not C.policy(c)["secondary"] and C.policy(c)["retention"] == 0
        if C.setting(c,"verified"):
            assert c.execute("SELECT COUNT(*) FROM pairs WHERE active=1 AND kind='exact'").fetchone()[0]==1
            assert not c.execute("SELECT 1 FROM tasks").fetchone()
            assert c.execute("PRAGMA quick_check").fetchone()[0]=="ok"
            break
    time.sleep(1)
else:
    raise RuntimeError("Initial photo comparison did not finish")
PYTHON
"${compose[@]}" stop scanner
"${compose[@]}" exec -T notify python -c 'from pdc import notify,core; assert not notify.allowed(core.OUTBOX)'
"${compose[@]}" down --timeout 20
start
sha256sum --quiet -c "$work/before-switch"
echo "PASS single pull, RC3 demo to real test mounts, separate index, no auto tasks, scanner gate, restart"
