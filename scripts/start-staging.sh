#!/bin/sh
# Start a single isolated writer only after validating the actual mounts of all three services.
set -eu
reviewed=false
if [ "${1:-}" = --reviewed ]; then reviewed=true; shift; fi
[ "$#" -eq 1 ] || { echo 'Aufruf: sh scripts/start-staging.sh [--reviewed] BIBLIOTHEKS-ID'; exit 1; }
lib=$1
pdc_compose() {
  if [ "$reviewed" = true ]; then set -- -f compose.reviewed.yml --profile write "$@"
  else set -- --profile write "$@"; fi
  docker compose --env-file .env.staging -p pdc-staging -f docker-compose.yml -f compose.staging.yml "$@"
}
pdc_source() { docker inspect --format "{{range .Mounts}}{{if eq .Destination \"$2\"}}{{.Source}}{{end}}{{end}}" "$1"; }
pdc_photos_rw() { docker inspect --format '{{range .Mounts}}{{if eq .Destination "/photos"}}{{.RW}}{{end}}{{end}}' "$1"; }
pdc_compose config --quiet
dest=/volume1/photo/pdc_reviewed
if [ "$reviewed" = true ]; then
  [ -d "$dest" ] && [ "$(readlink -f "$dest")" = "$dest" ] || { echo 'Zielordner fehlt oder ist ein Alias'; exit 1; }
fi
[ -z "$(pdc_compose ps -q --status running writer)" ] || { echo 'Writer zuerst stoppen'; exit 1; }
scanner=$(pdc_compose ps -q scanner)
web=$(pdc_compose ps -q web)
[ -n "$scanner" ] && [ -n "$web" ] || { echo 'Zuerst Staging-Scanner und Web starten'; exit 1; }
pdc_compose create --no-build writer
id=$(pdc_compose ps -aq writer)
[ -n "$id" ] || exit 1
p=$(pdc_source "$id" /photos);q=$(pdc_source "$id" /quarantine);d=$(pdc_source "$id" /data);o=$(pdc_source "$id" /outbox)
sh scripts/check-host.sh "$p" "$q" "$d" "$o" staging "$lib"
for svc in "$scanner" "$web"; do
  [ "$(pdc_source "$svc" /photos)" = "$p" ] && [ "$(pdc_source "$svc" /data)" = "$d" ] || { echo 'Mount-Abweichung'; exit 1; }
  [ "$(pdc_photos_rw "$svc")" = false ] || exit 1
  [ -z "$(pdc_source "$svc" /reviewed)" ] || { echo 'Zusätzlicher Zielmount an Web oder Scanner'; exit 1; }
  [ "$(docker inspect --format '{{.Image}}' "$svc")" = "$(docker inspect --format '{{.Image}}' "$id")" ] || exit 1
done
[ "$(pdc_source "$web" /quarantine)" = "$q" ] && [ "$(pdc_source "$scanner" /outbox)" = "$o" ] || exit 1
[ "$(pdc_photos_rw "$id")" = true ] || exit 1
[ "$(docker inspect --format '{{.HostConfig.NetworkMode}}' "$id")" = none ] || exit 1
if [ "$reviewed" = true ]; then
  [ "$(pdc_source "$id" /reviewed)" = "$dest" ] || { echo 'Falscher Zielmount'; exit 1; }
  [ "$(docker inspect --format '{{range .Mounts}}{{if eq .Destination "/reviewed"}}{{.RW}}{{end}}{{end}}' "$id")" = true ] || exit 1
  [ "$(pdc_compose exec -T web printenv REVIEWED_ENABLED)" = true ] || { echo 'Web auch mit compose.reviewed.yml starten.'; exit 1; }
  for path in "$p" "$d" "$o" "$q"; do
    case "$path/" in /volume1/photo/*) echo 'Betriebsverzeichnisse aus Photos heraushalten'; exit 1;; esac
    case "$dest/" in "$path/"*) echo 'Überschneidung mit Übergabeziel'; exit 1;; esac
  done
else
  [ -z "$(pdc_source "$id" /reviewed)" ] || exit 1
fi
pdc_compose exec -T scanner python -m pdc health scanner
[ "$(docker inspect --format '{{if .State.Health}}{{.State.Health.Status}}{{end}}' "$web")" = healthy ] || { echo 'Webdienst noch nicht bereit'; exit 1; }
printf 'Isolierte Mounts geprüft. Writer wird gestartet.\n'
pdc_compose start writer
