#!/bin/sh
# Read-only host preflight. Usage: sh scripts/check-host.sh PHOTO QUARANTINE DATA OUTBOX [managed|staging] [ID]
set -eu
[ "$#" -ge 4 ] || { echo 'Fotos Quarantäne Daten Outbox [Modus] [ID]'; exit 1; }
for x in "$1" "$2" "$3" "$4"; do
  case "$x" in /*) ;; *) echo 'Absoluten Pfad angeben'; exit 1;; esac
  case "$x" in /|*'|'*) echo 'Pfad nicht zulässig'; exit 1;; esac
  [ -d "$x" ] && [ "$(readlink -f "$x")" = "$x" ] || { echo "Verzeichnis fehlt, Pfad nicht kanonisch oder Symlink: $x"; exit 1; }
done
p=$1; q=$2; d=$3; o=$4
for pair in "$p|$q" "$p|$d" "$p|$o" "$q|$d" "$q|$o" "$d|$o"; do
  a=${pair%%|*}; b=${pair#*|}
  case "$a/" in "$b/"*) echo "Überlappende Pfade: $a / $b"; exit 1;; esac
  case "$b/" in "$a/"*) echo "Überlappende Pfade: $a / $b"; exit 1;; esac
done
case "${5:-managed}" in
  managed) ;;
  staging)
    lower=$(printf '%s/' "$p" | tr '[:upper:]' '[:lower:]')
    case "$lower" in */photo/*|*/photos/*|*/home/*|*/homes/*) echo 'Photos-Pfad für Staging verboten'; exit 1;; esac
    marker=$p/pdc-isolated-import
    [ -n "${6:-}" ] && [ -f "$marker" ] && [ ! -L "$marker" ] && [ "$(wc -c < "$marker")" -le 256 ] && [ "$(cat "$marker")" = "$6" ] || { echo 'Staging-Marker fehlt oder ist ungültig'; exit 1; } ;;
  *) exit 1;;
esac
printf 'Getrennte Verzeichnisse geprüft\nFotos %s\nQuarantäne %s\nDaten %s\nOutbox %s\n' "$p" "$q" "$d" "$o"
