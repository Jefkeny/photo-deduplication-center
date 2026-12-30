# Prüfprotokoll · PDC 2.0.0-rc.4

## Bibliothekswechsel und Startdiagnose

Der [getestete Stand 4f290bc](https://github.com/Jefkeny/photo-deduplication-center/commit/4f290bc2053e595661ab2ead1c3d2edc7a39897168a1cbe1fb193ca4346833a9) trennt Demo und eigene Ordner. Der [Docker-Test](https://github.com/Jefkeny/photo-deduplication-center/actions/runs/52670057155) nutzt temporäre Pfade und Testbilder. Die [Abnahme auf dem Zielgerät](ABNAHME.md) steht noch aus.

| Prüfung | Ergebnis | Nachweis |
|---|---|---|
| Installation und Neustart | PASS auf Linux | [AMD64](https://github.com/Jefkeny/photo-deduplication-center/actions/runs/52670057155/job/162998889392) und [ARM64](https://github.com/Jefkeny/photo-deduplication-center/actions/runs/52670057155/job/162998888749) mit je 64 Python-Tests. Der [Containertest](../tests/gui_containers.sh) prüft Konto, private Ordner, Schreibschutz, HTTP und vier betriebsbereite Dienste. |
| Wechsel nach abgebrochenem Start | PASS lokal | Eine Demo mit dem Originalcode von [RC2](https://github.com/Jefkeny/photo-deduplication-center/commit/e789f7c988bb0d72d631cab6f125118177c6ba8c1e0760bd9c5d09b7b1518f6d) und getrennt mit [RC3](https://github.com/Jefkeny/photo-deduplication-center/commit/7ee76849fa6ec4ffa0b5282f53a2eebc232b4010d5bf5f92b40b318d3af91636) eingerichtet. Der alte Code stoppte beim neuen Main mit „Bibliothek geändert“. RC4 übernahm dieselbe Installation danach ohne Zurücksetzen. Das bisherige Passwort funktionierte und in der Vergleichsansicht erschien nur das neue Testpaar. Kontodatei, Schlüssel und Demo-Fotos blieben unverändert. |
| RC3-Image auf RC4 mit Importquelle | PASS auf Linux | Der Containerlauf bezieht RC3 mit festem Digest. Nach dem Wechsel ist der frühere Index vorhanden. Der neue Index enthält ein exaktes Paar und keine Aufträge. Schutz von Main, Kontodaten, Schlüssel, Fotos, Datenbankprüfung und erneuter Start geprüft. [Weitere Prüfungen bei Unterbrechung und offenen Aufträgen](../tests/test_bootstrap.py). |
| Fehlendes Importziel | PASS auf Linux | Bei leerem TARGET und gesetztem SECONDARY_1 endet der Dienst setup wie erwartet mit einem Fehler. Die Ursache steht im privaten Protokoll. Kein Folgedienst läuft nach dem Start aus dem gestoppten Zustand. Mit vollständigen Pfaden gelingt der Start. |
| Meldungen und Benachrichtigungen | PASS auf Linux | [Fünf Dienstprotokolle](../pdc/diagnostics.py) mit Modus 600, einschließlich des Webprozesses. Nach dem Scanner-Stopp sperrt die Prüfung im Benachrichtigungsdienst den Versand. Kein Telegram-Versand mit echten Zugangsdaten getestet. |
| Browser und Testpaket | PASS lokal | [Chromium-Prüfung](../tests/browser.cjs) mit zwei getrennten Browserkontexten, Doppelklick, Statusanzeige, Anmeldung und Fotovergleich. Entpacktes Testpaket mit Compose 2.20.1 und 2.40.3 aufgelöst. Die GitHub-Prüfung verwendet die allgemeine Vorlage. |
| Image | PASS | [AMD64, ARM64 und Abruf ohne Anmeldung](https://github.com/Jefkeny/photo-deduplication-center/actions/runs/52670057155/job/163000162649) für `2.0.0-rc.4` mit Digest `sha256:052e1307fd5b0ffcf266d91a26f466b1e41bdc4cc51ee28c9228ceb882d8bb60`. Nur setup fordert im regulären Start das Image bei Bedarf an. Das globale Limit paralleler Downloads wurde nicht geändert. |
| Physische NAS | UNVERIFIED | Die konkrete Fehlermeldung im früheren NAS-Lauf, die Anzeige im DSM-Protokoll, Dateirechte auf dem jeweiligen Volume und der Parallelbetrieb mit Synology Photos sind getrennt vor Ort zu prüfen. |

## Frühere Prüfung · PDC 2.0.0-rc.3

## Ersteinrichtung und erster Vergleich

Der [getestete Stand 7ee7684](https://github.com/Jefkeny/photo-deduplication-center/commit/7ee76849fa6ec4ffa0b5282f53a2eebc232b4010d5bf5f92b40b318d3af91636) trennt die Kontoanlage vom ersten Fotovergleich. Der Abschluss schreibt das Konto nur einmal. Die [Abnahme auf Synology DSM](ABNAHME.md) bleibt offen.

| Prüfung | Ergebnis | Nachweis |
|---|---|---|
| Docker und Kontoeinrichtung | PASS auf Linux | [AMD64](https://github.com/Jefkeny/photo-deduplication-center/actions/runs/52634049088/job/162879296228) und [ARM64](https://github.com/Jefkeny/photo-deduplication-center/actions/runs/52634049088/job/162879295668) mit je 54 Python-Tests. Der erste HTTP-Test sperrte ein zweites Formular. Alle vier laufenden Dienste waren betriebsbereit. Die Kontrollsummen von Konto, Schlüsseln und Konfiguration blieben nach Neuerstellung erhalten. |
| Leere Verzeichnisse nach dem Entpacken | PASS auf Linux | [Containertest](../tests/gui_containers.sh) mit neun leeren Bind-Mounts im Modus 755. Danach war jeder Ordner im Modus 700 bei gleicher UID und GID. Die [Einzeltests](../tests/test_bootstrap.py) prüfen auch Fremdbesitz und ungeeignete Pfade. |
| Gleichzeitige Aufrufe | PASS lokal | [Webtest](../tests/test_web.py) mit verzögerter Datenbankbestätigung, erneutem Absenden und gleichzeitigem Statusabruf. Ein Konto und genau ein Einrichtungsereignis. Eine unvollständige Einrichtung wird gesperrt. |
| Browser | PASS lokal in Chromium | [Browser-Test](../tests/browser.cjs) mit zwei getrennten Browserkontexten, 1366 und 390 Pixel Breite, Doppelklick, Fortschrittsanzeige, Zurück-Taste, automatischer Weiterleitung zur Anmeldung und Aktualisierung nach tatsächlichem Scan. Keine Prüfung auf physischem Smartphone. |
| Bestehende Testinstallation | PASS lokal | Konto, Schlüssel, Index und exaktes Paar mit dem [Quellstand rc.2](https://github.com/Jefkeny/photo-deduplication-center/commit/e789f7c988bb0d72d631cab6f125118177c6ba8c1e0760bd9c5d09b7b1518f6d) erzeugt. Nur den Image-Tag in der Compose-Vorlage geändert und mit rc.3 initialisiert. Dieselben Anmeldedaten, dasselbe Paar und unveränderte Demo-Dateien. Die aufgelösten Einbindungen blieben gleich. |
| Image-Publikation | PASS | [Gemeinsames Manifest und anonymer Abruf](https://github.com/Jefkeny/photo-deduplication-center/actions/runs/52634049088/job/162880109199) für `2.0.0-rc.3` mit Digest `sha256:7292b5c57c0cf267dadcfb98d73fc44146e1774cdf1e30d62ddd804e0f770293`. |
| Physische NAS | UNVERIFIED | Die Laufzeit auf dem jeweiligen Gerät, DSM-Zugriffslisten, Dateiverwaltung und Synology Photos müssen separat abgenommen werden. |

### Drei lokale Zeitmessungen mit zwei identischen Demo-JPEGs

Eine frische Testinstallation pro Lauf, lokaler HTTP-Server, separater Scanner-Prozess mit unveränderter Warteschleife. Das Formular wurde ungefähr 0, 4 bzw. 8 Sekunden nach dem ersten Lebenszeichen des Scanners abgesendet. Beide Zeiten zählen ab dem Absenden. Die zweite Messung endet beim Abruf des Paars nach bestätigtem Scan. Der Browser kann die Anzeige aufgrund des Aktualisierungsintervalls später ändern.

| Lauf | Anmeldeseite | Paar verfügbar |
|---|---:|---:|
| 1 | 0,65 s | 10,18 s |
| 2 | 1,13 s | 6,17 s |
| 3 | 1,09 s | 2,19 s |

Beide Demo-Dateien blieben in allen drei Läufen unverändert. Es wurde kein Schreibauftrag erzeugt. Die Messungen zeigen den Einfluss des [Prüfintervalls](../pdc/__main__.py) und erlauben keine Laufzeitgarantie für andere Systeme oder Bildbestände.

## Frühere Prüfung · PDC 2.0.0-rc.2

**Stand 29.12.2026. Abnahme auf einem physischen Synology-NAS offen.** [GitHub Actions · Lauf 52625569614](https://github.com/Jefkeny/photo-deduplication-center/actions/runs/52625569614) hat [den Stand fb8c87e](https://github.com/Jefkeny/photo-deduplication-center/commit/fb8c87e3fc151b6a804b9a55e761bfc81750cd34fb1f001af5105a715390e9c5) erfolgreich gebaut, gestartet und veröffentlicht.

| Prüfung | Ergebnis | Nachweis |
|---|---|---|
| Leerer Projektordner im Muster `volume1/docker/PDC` | PASS unter Linux | [AMD64](https://github.com/Jefkeny/photo-deduplication-center/actions/runs/52625569614/job/162850678608) und [ARM64](https://github.com/Jefkeny/photo-deduplication-center/actions/runs/52625569614/job/162850679064) mit je 45 erfolgreichen Python-Tests. Kein Host-Skript im Testprojekt. Der Dienst `setup` endete mit 0. Die vier laufenden Container meldeten Healthy. |
| Webzugang und Neustart | PASS unter Linux | Der [Containertest](../tests/gui_containers.sh) prüfte die HTTP-Formulare für Code, Konto und Login. Nach dem erneuten Erstellen blieben die Prüfsummen von Konto, Layout und drei Schlüsseln erhalten. SQLite meldete bei quick_check den Zustand ok. |
| Separate Testbibliotheken | PASS für die Einbindungen | Ein zweiter Start je Architektur prüfte die Mounts für Main, Secondary, Quarantäne und Ziel. Nur der Writer erhielt die vorgesehenen Schreibrechte an den Medien. |
| Image | PASS | [Veröffentlichung und Pull ohne Anmeldung](https://github.com/Jefkeny/photo-deduplication-center/actions/runs/52625569614/job/162851449357) für den gemeinsamen Tag `2.0.0-rc.2`. Image-Index `sha256:7a703794ac71cd03f75e1cc2a67abd7c45b5e0865c21a04bec21a1ce6419aeeb`. |
| Lokaler Test | PASS im geprüften Umfang | Compose 2.20.1 und 2.40.3 mit Python 3.8.15. Je zwei direkte Vorlagen und vier Host-Konfigurationen. Zusätzlich 45 Python-Tests, Prüfung der Scanner- und Writer-Prozesse, Chromium mit Desktop- und Mobilansicht. Die zwei synthetischen JPEG-Kopien aus dem Testpaket erschienen bei der lokalen Prüfung sofort als ein exaktes Paar. Die Dateien blieben unverändert. |
| Synology DSM | UNVERIFIED | Prüfung mit der lokal installierten Container-Manager-Version, File Station und DSM-ACLs, Btrfs, NAS-Neustart und Synology Photos steht aus. Die Tests enthalten keine privaten Bilder. |

## Frühere Messungen · 2.0.0-rc.1

Die folgenden Angaben dokumentieren den vorherigen Stand mit Host-Skript. Sie sind kein Nachweis für die automatische Einrichtung.


**Stand 29.12.2026. Ergebnis für den Produktivbetrieb auf der NAS bleibt UNVERIFIED.** Das Paket ist für die eigene Abnahme mit Testkopien vorgesehen. Die lokale Prüfung verwendet eine getrennte Testumgebung. Die Ergebnisse von GitHub Actions sind [separat einsehbar](https://github.com/Jefkeny/photo-deduplication-center/actions/workflows/publish.yml). Grundlage war der lokale PDC-Stand 1.0.1, entsprechend dem hier vorliegenden Git-Stand 13976c3. Die Abnahmefassung wird separat eingerichtet.

## Docker-Image auf GitHub

[GitHub Actions · Lauf 52536958208](https://github.com/Jefkeny/photo-deduplication-center/actions/runs/52536958208) hat den Stand `8a45305` verarbeitet. Der gemeinsame Tag lautet `ghcr.io/jefkeny/photo-deduplication-center:2.0.0-rc.1`. Der geprüfte Image-Index hat den Digest `sha256:1464e753b378c2675055ba75a1b003ee4685cae521ff1b55f975bf62f3b529d3`.

| Prüfschritt | Ergebnis | Nachweis |
|---|---|---|
| Linux AMD64 | PASS | [Build und Start](https://github.com/Jefkeny/photo-deduplication-center/actions/runs/52536958208/job/162544578319) mit 37 bestandenen Tests. Web, Scanner, Writer und Notify meldeten Healthy. |
| Linux ARM64 | PASS | [Build und Start](https://github.com/Jefkeny/photo-deduplication-center/actions/runs/52536958208/job/162544578734) mit 37 bestandenen Tests. Alle vier Dienste meldeten Healthy. |
| Veröffentlichung | PASS | [Registry-Protokoll](https://github.com/Jefkeny/photo-deduplication-center/actions/runs/52536958208/job/162545203877) mit beiden Architekturen, erfolgreichem authentifiziertem Pull und erneutem Pull mit leerer Docker-Konfiguration. |
| Alte RC-Vorlage | PASS für die Konfiguration | In der bisherigen ZIP-Fassung genügte `PDC_IMAGE=ghcr.io/jefkeny/photo-deduplication-center:2.0.0-rc.1` für alle vier Dienste. Mit beiden Compose-Versionen vor und nach dem Vorbereiten der Pfade geprüft. |

Die Runner verwendeten temporäre Testverzeichnisse. Eine Abnahme auf einem physischen NAS, mit seinen Dateisystemrechten und seiner Foto-App, steht weiter aus.

## Lokale Prüfung

| Bereich | Ergebnis | Nachweis und Grenze |
|---|---|---|
| Python-Funktionstests | PASS | 37 Tests in den vier Dateien `tests/test_*.py`. Synthetische Daten in temporären Ordnern. Abgedeckt sind Erkennung, Gruppen, Quarantäne, Rückgabe, Konflikte, Schutz, Freigaben, Webzugriff und Konfiguration. Zusätzlich werden die feste GHCR-Referenz, der Download, ein fehlgeschlagener Abruf und die Erkennung der alten RC-Vorlage geprüft. |
| Weboberfläche | PASS | Chromium mit Playwright an einer lokalen Testinstanz. Ersteinrichtung, Login, Zoom per Maus, Klickvergleich, 1366 × 840 und 390 × 844, Einstellungen speichern, Logout. Kein physisches iPhone. |
| Scanner und Writer | PASS | Zwei getrennte Linux-Prozesse auf Testverzeichnissen, echte Quarantäne einer Testkopie, Folgescan, Writer-Neustart und SQLite-Integritätsprüfung. Einstieg auf Ebene der Arbeitsprozesse, ohne Docker-Mountprüfung. |
| Docker Compose | PASS für die Konfiguration | Python 3.8.15 und Compose 2.20.1 sowie 2.40.3. Je vier Renderings mit null, einem oder zwei Secondary-Ordnern, PID-Limit an oder aus und beiden Main-Zugriffsarten. Docker-Auskunft über PID-Unterstützung simuliert. Der Compose-Parser lief tatsächlich. |
| Host-Auftrag für den Moduswechsel | PARTIAL | Kennwort, Warnbestätigung, signierter Auftrag, neue Freigabekennung und Rückwechsel geprüft. Der Befehl für das Neuerstellen nur des Writers wurde im Test abgefangen. |
| Lokale Modelle | PASS für Initialisierung und Testbilder | Alle drei SHA-256-Werte geprüft. CPU-Inferenz mit OpenCV, MobileNetV2 und BRISQUE an generierten Bildern. HEIC wurde erzeugt, gelesen und ausgewertet. Keine repräsentative Trefferquote. |
| Python-Abhängigkeiten | PASS für die Paketprüfung | Binärpakete mit Hashprüfung für CPython 3.12 unter Linux x86-64 und ARM64 heruntergeladen. Frische Installation und `pip check` unter x86-64. Der separate ARM64-Lauf auf GitHub ist oben dokumentiert. |
| Statische Prüfung | PASS im geprüften Umfang | Ruff, Gunicorn-Konfiguration, Hashlisten und Archivstruktur. Keine umfassende Prüfung auf veröffentlichte Schwachstellen. |
| Telegram | PARTIAL | Zugang verschlüsselt, Entschlüsselung und reduzierte Ereignismeldung geprüft. Kein realer Versand. |
| Löschfrist | PARTIAL | Ein Versuch ohne signierte Zustimmung wurde im Test abgewehrt. Die tatsächliche endgültige Löschung wurde nicht ausgeführt. |
| DSM und Synology Photos | UNVERIFIED | Dateisystemrechte und Mounts unter DSM, Btrfs, Aufgabenplaner, NAS-Neustart, Reverse Proxy, Photos-Alben und produktive Last sind offen. |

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
