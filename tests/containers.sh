#!/usr/bin/env bash
# GitHub-hosted runner only. Use temporary test mounts and the just-built image.
set -euo pipefail
[[ "${GITHUB_ACTIONS:-}" == true && "${RUNNER_ENVIRONMENT:-}" == github-hosted ]]
work=$(mktemp -d)
project="$work/project"
mkdir -p "$project/scripts" "$work/main/reviewed" "$work/secondary" "$work/quarantine"
cp scripts/host.py "$project/scripts/"
sed -e "s|^PUID=.*|PUID=$(id -u)|" -e "s|^PGID=.*|PGID=$(id -g)|" \
    -e "s|^MAIN=.*|MAIN=$work/main|" -e "s|^TARGET=.*|TARGET=$work/main/reviewed|" \
    -e "s|^SECONDARY_1=.*|SECONDARY_1=$work/secondary|" \
    -e "s|^QUARANTINE=.*|QUARANTINE=$work/quarantine|" scripts/host.env.example > "$project/.env"
cd "$project"
sudo chown root:root . scripts scripts/host.py
sudo chmod go-w . scripts scripts/host.py
sudo python3 -I scripts/host.py setup --offline </dev/null >/dev/null
compose=(sudo docker compose --env-file .env -f docker-compose.yaml -p "pdc-test-${GITHUB_RUN_ID}")
cleanup() {
  result=$?
  if [[ $result != 0 ]]; then
    "${compose[@]}" ps -a || true
    "${compose[@]}" logs --no-color --tail=80 || true
  fi
  "${compose[@]}" down --timeout 20
}
trap cleanup EXIT
"${compose[@]}" up --no-build --pull never --wait --wait-timeout 180
curl -fsS http://127.0.0.1:8096/health | grep -Fxq 'OK'
curl -fsS http://127.0.0.1:8096/ | grep -Fq 'Einrichtungscode'
"${compose[@]}" exec -T web python -c 'import os; assert os.getuid() and os.statvfs("/libraries/main").f_flag & os.ST_RDONLY'
"${compose[@]}" exec -T writer python -c 'import os; assert os.getuid() and os.statvfs("/libraries/main").f_flag & os.ST_RDONLY; assert not os.statvfs("/libraries/s1").f_flag & os.ST_RDONLY'
