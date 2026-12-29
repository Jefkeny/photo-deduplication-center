# Prüfprotokoll · PDC 2.0.0-rc.1

**Stand 29.12.2026. Ergebnis für den Produktivbetrieb auf der NAS bleibt UNVERIFIED.** Das Paket ist für die eigene Abnahme mit Testkopien vorgesehen. Die lokale Prüfung verwendet eine getrennte Testumgebung. Die Ergebnisse von GitHub Actions sind [separat einsehbar](https://github.com/Jefkeny/photo-deduplication-center/actions/workflows/publish.yml). Grundlage war der lokale PDC-Stand 1.0.1, entsprechend dem hier vorliegenden Git-Stand 13976c3. Die Abnahmefassung wird separat eingerichtet.

## Tatsächlich geprüft

| Bereich | Ergebnis | Nachweis und Grenze |
|---|---|---|
| Python-Funktionstests | PASS | 37 Tests in den vier Dateien `tests/test_*.py`. Synthetische Daten in temporären Ordnern. Abgedeckt sind Erkennung, Gruppen, Quarantäne, Rückgabe, Konflikte, Schutz, Freigaben, Webzugriff und Konfiguration. Zusätzlich werden die feste GHCR-Referenz, der Download, ein fehlgeschlagener Abruf und die Erkennung der alten RC-Vorlage geprüft. |
| Weboberfläche | PASS | Chromium mit Playwright an einer lokalen Testinstanz. Ersteinrichtung, Login, Zoom per Maus, Klickvergleich, 1366 × 840 und 390 × 844, Einstellungen speichern, Logout. Kein physisches iPhone. |
| Scanner und Writer | PASS | Zwei getrennte Linux-Prozesse auf Testverzeichnissen, echte Quarantäne einer Testkopie, Folgescan, Writer-Neustart und SQLite-Integritätsprüfung. Einstieg auf Ebene der Arbeitsprozesse, ohne Docker-Mountprüfung. |
| Docker Compose | PASS für die Konfiguration | Python 3.8.15 und Compose 2.20.1 sowie 2.40.3. Je vier Renderings mit null, einem oder zwei Secondary-Ordnern, PID-Limit an oder aus und beiden Main-Zugriffsarten. Docker-Auskunft über PID-Unterstützung simuliert. Der Compose-Parser lief tatsächlich. |
| Host-Auftrag für den Moduswechsel | PARTIAL | Kennwort, Warnbestätigung, signierter Auftrag, neue Freigabekennung und Rückwechsel geprüft. Der Befehl für das Neuerstellen nur des Writers wurde im Test abgefangen. |
| Lokale Modelle | PASS für Initialisierung und Testbilder | Alle drei SHA-256-Werte geprüft. CPU-Inferenz mit OpenCV, MobileNetV2 und BRISQUE an generierten Bildern. HEIC wurde erzeugt, gelesen und ausgewertet. Keine repräsentative Trefferquote. |
| Python-Abhängigkeiten | PASS für die Paketprüfung | Binärpakete mit Hashprüfung für CPython 3.12 unter Linux x86-64 und ARM64 heruntergeladen. Frische Installation und `pip check` unter x86-64. Die ARM64-Pakete wurden nicht ausgeführt. |
| Statische Prüfung | PASS im geprüften Umfang | Ruff, Gunicorn-Konfiguration, Hashlisten und Archivstruktur. Keine umfassende Prüfung auf veröffentlichte Schwachstellen. |
| Telegram | PARTIAL | Zugang verschlüsselt, Entschlüsselung und reduzierte Ereignismeldung geprüft. Kein realer Versand. |
| Löschfrist | PARTIAL | Ein Versuch ohne signierte Zustimmung wurde im Test abgewehrt. Die tatsächliche endgültige Löschung wurde nicht ausgeführt. |
| DSM und Docker-Betrieb | UNVERIFIED | Kein Docker-Daemon und keine NAS im lokalen Prüfsystem. Image-Build, Basisimage auf der Zielarchitektur, Linux-Mounts unter DSM, ACL, Aufgabenplaner, NAS-Neustart, Btrfs, Reverse Proxy, Photos-Alben und produktive Last bleiben offen. |

Wichtige Korrekturen aus der Prüfung waren die Browser-Anmeldung bei Formularen, ein eigener Docker-Projektname, sichere Prüfung des Writer-Wechsels, ein vollständiger Abgleich nach Bibliotheksausfall und eine Sperre bei nachträglich hinzugekommenen Begleitdateien. Ein Formatierungsproblem im eigenständigen Compose-Test für Python 3.8 wurde korrigiert und beide Parser wurden anschließend erneut ausgeführt.

## Gemessene Last im lokalen Prüfsystem

Linux x86-64, Python 3.12.16, SQLite 3.55.0, kein GPU-Einsatz. Je ein Erstlauf und Folgelauf mit ausgeschalteter künstlicher Pause. Die Zeiten betreffen den Scan ohne Erzeugung der Testdaten. Die Speicherwerte sind Prozess-Spitzen inklusive Testvorbereitung. Die Datenbankgröße ist die Hauptdatei ohne temporäre Dateien.

| Synthetischer Bestand | Erstlauf | Folgelauf | CPU-Zeit Erstlauf | Spitzen-RAM beider Läufe | DB nach Folgelauf |
|---|---:|---:|---:|---:|---:|
| 1.000 JPEGs, 320 × 240, mit Bildanalyse | 37,18 s | 0,32 s | 36,62 s | 136,9 MiB | 5,1 MiB |
| 10.000 reine Hash-Testdateien | 4,96 s | 2,57 s | 4,95 s | 92,0 MiB | 6,9 MiB |
| 50.000 reine Hash-Testdateien | 18,22 s | 13,35 s | 18,21 s | 101,6 MiB | 33,9 MiB |
| 100.000 reine Hash-Testdateien | 36,74 s | 26,65 s | 36,72 s | 102,9 MiB | 67,9 MiB |

Die Hash-Testdateien sind jeweils **128 Byte große Platzhalter** mit einer RAW-Endung. Sie testen das Durchlaufen vieler Pfade, den Index und die Wiederverwendung des Cache. Sie enthalten keine Kameraaufnahmen. Der JPEG-Folgelauf verwendete 1.000 gespeicherte Ergebnisse ohne neue Hashes und Bildanalysen. Auch die drei reinen Indexläufe berechneten beim unveränderten zweiten Durchlauf keine neuen Hashes. Ein vollständiger Abgleich nach einem Ausfall liest dagegen die Dateiinhalte erneut. Die Werte erlauben keine Laufzeitprognose für 100.000 echte Fotos, Videos oder eine DS920+.

## Nachvollziehen

Für lokale Tests in einem neuen Arbeitsordner als normaler Linux-Benutzer sind Python 3.12 und eine virtuelle Umgebung erforderlich. Der Host-Assistent selbst kommt mit Python 3.8 aus. Die Tests erzeugen temporäre eigene Dateien. Nie gegen vorhandene Bibliotheken richten. Die im ZIP enthaltenen Modelle werden für diesen Test in einem separaten temporären Ordner zusammengesetzt.

```bash
python3.12 -m venv .test-venv
. .test-venv/bin/activate
python -m pip install --only-binary=:all: --require-hashes -r requirements.txt
python -m pip check
export MODEL_DIR="$(mktemp -d)"
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
cp models/brisque*.yml "$MODEL_DIR/"
cat models/mobilenetv2-12.onnx.part1 models/mobilenetv2-12.onnx.part2 > "$MODEL_DIR/mobilenetv2-12.onnx"
python scripts/fetch_models.py --root "$MODEL_DIR"
python -m unittest discover -s tests -v
PYTHONPATH=. python tests/process_test.py
python -I tests/compose_test.py
PYTHONPATH=. python tests/benchmark.py jpeg 1000
PYTHONPATH=. python tests/benchmark.py hash 100000
```

`tests/compose_test.py` kann alternativ den absoluten Pfad zu einem installierten Compose-V2-Programm als Argument erhalten. Für den Browserlauf `node tests/browser.cjs` separat Node.js, Playwright und Chromium bereitstellen. Optional über `CHROMIUM_PATH` die ausführbare Chromium-Datei angeben. Diese Testwerkzeuge sind keine Laufzeitabhängigkeiten der App. Die Beispielanleitung zum Docker-Betrieb steht in [README.md](README.md).
