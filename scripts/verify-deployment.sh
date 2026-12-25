#!/bin/sh
# Read-only checks. Compose options such as -f files can be passed as arguments.
set -eu
pdc_fail() { printf 'PDC-Prüfung fehlgeschlagen. %s\n' "$1" >&2; exit 1; }
pdc_verify_bridge() {
  details=$(docker network inspect --format '{{.Driver}} {{.Internal}} {{with .Options}}{{with index . "com.docker.network.bridge.gateway_mode_ipv4"}}{{.}}{{else}}nat{{end}}{{else}}nat{{end}}' "$1") || pdc_fail "Netz $1 nicht gefunden"
  [ "$details" = 'bridge false nat' ] || pdc_fail "Netz $1 erfordert Bridge mit Internal=false und IPv4-NAT. Gefunden $details"
}
if [ "${1:-}" = --network-only ]; then
  name=${2:-pdc}
  case "$name" in -*|*/*) pdc_fail 'Netzname prüfen';; esac
  pdc_verify_bridge "$name"
  printf 'Netz %s ist eine nicht-interne Docker-Bridge im IPv4-NAT-Modus.\n' "$name"
  exit 0
fi
docker compose "$@" config --quiet
pdc_photo=''
for svc in scanner web; do
  id=$(docker compose "$@" ps -q "$svc")
  [ -n "$id" ] || pdc_fail "Dienst $svc fehlt"
  docker inspect --format '{{.Name}} {{.State.Status}} {{if .State.Health}}{{.State.Health.Status}}{{end}} {{.Config.User}}' "$id"
  [ "$(docker inspect --format '{{range .Mounts}}{{if eq .Destination "/photos"}}{{.RW}}{{end}}{{end}}' "$id")" = false ] || pdc_fail "Fotomount von $svc muss nur lesbar sein"
  path=$(docker inspect --format '{{range .Mounts}}{{if eq .Destination "/photos"}}{{.Source}}{{end}}{{end}}' "$id")
  [ -n "$path" ] && { [ -z "$pdc_photo" ] || [ "$path" = "$pdc_photo" ]; } || pdc_fail 'Fotopfade weichen ab'
  pdc_photo=$path
  uid=$(docker compose "$@" exec -T "$svc" id -u)
  gid=$(docker compose "$@" exec -T "$svc" id -g)
  [ "$uid" -gt 0 ] && [ "$gid" -gt 0 ] || pdc_fail 'UID oder GID unsicher'
  [ "$(docker inspect --format '{{.HostConfig.Privileged}}' "$id")" = false ] || pdc_fail 'Privilegierter Dienst'
  [ "$(docker inspect --format '{{.HostConfig.ReadonlyRootfs}}' "$id")" = true ] || pdc_fail 'Container-Root ist beschreibbar'
  if [ "$svc" = scanner ]; then
    [ "$(docker inspect --format '{{.HostConfig.NetworkMode}}' "$id")" = none ] || pdc_fail 'Scanner hat Netzwerkzugriff'
    docker compose "$@" exec -T scanner python -m pdc health scanner
  else
    # Read only nonsecret runtime values, including overrides. Never source a .env file.
    address=$(docker compose "$@" exec -T web printenv WEB_BIND_IP)
    port=$(docker compose "$@" exec -T web printenv WEB_PORT)
    network=$(docker compose "$@" exec -T web printenv PDC_NETWORK)
    static_ip=$(docker compose "$@" exec -T web printenv PDC_CONTAINER_IP)
    case "$address" in ''|0.0.0.0|*:*|*[!0-9.]*) pdc_fail 'Ungültige IPv4-Bindung';; esac
    case "$network" in ''|-*|*/*) pdc_fail 'Netzname prüfen';; esac
    pdc_verify_bridge "$network"
    actual_net=$(docker inspect --format '{{range $name, $net := .NetworkSettings.Networks}}{{printf "%s;" $name}}{{end}}' "$id")
    [ "$actual_net" = "$network;" ] || pdc_fail "Unerwartetes Netzwerk $actual_net"
    if [ -n "$static_ip" ]; then
      actual_ip=$(docker inspect --format '{{range .NetworkSettings.Networks}}{{.IPAddress}}{{end}}' "$id")
      [ "$actual_ip" = "$static_ip" ] || pdc_fail "Container-IP weicht von $static_ip ab"
    fi
    # NetworkSettings reflects the active mapping, not just the requested binding.
    active=$(docker inspect --format '{{range $target, $bindings := .NetworkSettings.Ports}}{{range $bindings}}{{printf "%s=%s:%s;" $target .HostIp .HostPort}}{{end}}{{end}}' "$id")
    [ "$active" = "8080/tcp=$address:$port;" ] || pdc_fail "Portbindung fehlt oder weicht von $address:$port ab. Gefunden $active"
    [ "$(docker inspect --format '{{if .State.Health}}{{.State.Health.Status}}{{end}}' "$id")" = healthy ] || pdc_fail 'Web-Healthcheck noch nicht erfolgreich. Nach dem Start abwarten und erneut prüfen.'
    printf 'Aktive Docker-Bindung %s:%s auf Netz %s. Erreichbarkeit separat im LAN prüfen.\n' "$address" "$port" "$network"
  fi
done
docker compose "$@" exec -T scanner python scripts/fetch_models.py --root /models
docker compose "$@" exec -T scanner python -m pdc selftest
docker compose "$@" exec -T scanner python -c 'from pdc import core as C; c=C.connect(); res=c.execute("PRAGMA quick_check").fetchone()[0]; print("SQLite",res); raise SystemExit(0 if res=="ok" and c.execute("PRAGMA user_version").fetchone()[0]==C.SCHEMA_VERSION else 1)'
docker compose "$@" ps
