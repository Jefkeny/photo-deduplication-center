# PDC 2.4.0 · Änderungen und Prüfergebnisse

**25.12.2026 · Zielgerät Synology DS920+ · Linux x86-64**

Die neue Version basiert auf der LAN-Ausgabe 2.3.0. Der Test unter Linux verlief erfolgreich. Ein produktiver Betrieb auf der konkreten NAS ist bis zur [Abnahme auf der DS920+](../ABNAHME.md) ungeprüft. Der Teststand einschließlich Messwerten und erwarteter Fehlerfälle steht in [TESTSTATUS.txt](TESTSTATUS.txt).

## Umgesetzte Änderungen

| ID | Änderung und Nachweis | Ergebnis |
|---|---|---|
| 24-01 | Getrennte Instanzen. Managed behält die Originale schreibgeschützt. Web und Scanner im Staging lesen den Import. Nur der Staging-Writer erhält über die zusätzliche Compose-Datei Zugriff auf das feste Ziel. Die Compose-Auflösung und das Sperren von Aufträgen im falschen Modus wurden geprüft. | PASS im Konfigurationstest und in der Anwendung |
| 24-02 | Geprüfte Fotos lassen sich vollständig oder ordnerweise übergeben. Vollscan, offene Entscheidungen, Einstellungen, Bestand und Ziel werden kontrolliert. Vorschau, Abbruch, Bestätigung und zweite Auswahl im Browser durchgespielt. | PASS unter Linux |
| 24-03 | Geschützte Ordner, manipulierte Auswahl, fremde Sitzung, erneuter Versand, zu junge Dateien, Begleiter, knapper Speicher, geänderte Quellen und Namenskonflikte im Test abgewiesen. | PASS für die getesteten Fälle |
| 24-04 | SHA-256, Veröffentlichung ohne Überschreiben und Journal pro Bild. Die Tests umfassen eine Änderung am Ziel und einen Abbruch nach Veröffentlichung. Bei unklarer Lage wird die weitere Übergabe gesperrt. | PASS unter Linux |
| 24-05 | Schwebende Vorschau, Vergleich per Klick, große Ansichten nebeneinander bzw. untereinander, farbige Empfehlungen und neutrale Darstellung bei Unsicherheit. | PASS in Chromium inklusive Touch-Emulation |
| 24-06 | Protokolle für Web, Scanner und Writer im geschützten Webbereich. Begrenzung auf zwei Dateien je Dienst mit jeweils höchstens 512 KiB für das PDC-Protokoll. | PASS in der Anwendung |
| 24-07 | Schema 4 ergänzt das Journal. Testdaten aus 2.1, 2.2 und 2.3 behielten Merkmale, Paarentscheidung und Index. Alte offene Schreibaufträge werden ungültig. | PASS für die drei Testdatenbanken |
| 24-08 | Sortierung der Anleitungen und Nachweise unter docs. Die Laufzeitdatei requirements.txt und die Modelllizenzen bleiben an ihren bisherigen Orten. | Statisch geprüft |

### Zuordnung zum Quellcode

- Die Freigabe und das Auswahlverfahren stehen in [reviewed.py](../../pdc/reviewed.py), die Dateiprüfung und das Journal in [transfer.py](../../pdc/transfer.py) und die Auftragsverarbeitung in [writer.py](../../pdc/writer.py).
- [compose.reviewed.yml](../../compose.reviewed.yml) ergänzt [compose.staging.yml](../../compose.staging.yml). [start-staging.sh](../../scripts/start-staging.sh) prüft die tatsächlichen Einbindungen vor dem Start des Writers.
- [web.py](../../pdc/web.py) und [views.py](../../pdc/views.py) liefern Browseransichten und Aktionen. [service_log.py](../../pdc/service_log.py) begrenzt die lokalen Dienstprotokolle.
- [test_v24.py](../../tests/test_v24.py) enthält die 29 neuen automatisierten Tests. Der [Lasttest der Ordnerauswahl](../../scripts/benchmark-reviewed.py) lässt sich ohne eigene Fotos ausführen.

## Vor dem Einsatz

| Risiko | Priorität | Stand und Maßnahme |
|---|---|---|
| Echte Bewegungen und unvollständiger Auftrag bei Abbruch | P0 | Zuerst Sicherung und Testkopien verwenden. Jeder abgeschlossene Eintrag bleibt am Ziel. Bei unklaren Zuständen nach [STAGING.md](../STAGING.md) vorgehen. Die Quarantäne bietet keine Rücknahme für bereits übergebene Fotos. |
| DSM-Rechte, Freigaben, Dateisystem und Indizierung | P0 | UNVERIFIED auf der DS920+. Ziel vorher anlegen, Schreibrecht eng begrenzen. Sichtbarkeit im gemeinsamen Bereich, freigegebene Konten, Zeitstempel und Verhalten bei Dateikonflikten mit Kopien prüfen. Keine parallelen Änderungen während einer Übergabe. |
| Fotopaare mit Begleitdateien oder unsicherer Qualitätsentscheidung | P1 | Erkannte Begleiter können den Auftrag sperren. Live Photos, Metadatendateien und RAW-Fälle separat kontrollieren. Die Anzeige ersetzt keine manuelle Prüfung. Es wurde keine neue Trefferquote für die Erkennung ermittelt. |
| Upgrade oder Rückkehr zur alten Version | P1 | Zuerst alle Dienste stoppen und Konfiguration, Datenbank, Arbeitsverzeichnisse und Fotobestand sichern. Eine alte Version benötigt ihren passenden Datenstand. Nach echten Übertragungen zusätzlich den Dateibestand abgleichen. |
| Zugriffe im LAN | P1 | Die Vorlagen auf das eigene Netz und freie Ports abstimmen. Für vertrauliche Zugriffe HTTPS konfigurieren und die DSM-Firewall prüfen. Keine Veröffentlichung ins Internet. |
| Vollbestand und übrige NAS-Dienste | P1 | 100.000 synthetische Indexeinträge wurden für die Auswahl getestet. Die Dauer für Scan, ML und Dateiübertragung hängt vom realen Bestand ab. Kleine Testcharge und Parallelbetrieb mit Synology Photos prüfen. |
| Leerer Protokollreiter im Container Manager | P2 | UNVERIFIED in DSM. Der eingestellte Docker-Standardtreiber bleibt erhalten. PDC zeigt eigene Dienstmeldungen auch separat an. Bei Startfehlern vor der Initialisierung zusätzlich die Docker-/DSM-Meldungen prüfen. |

Die Dateien in den beiden Archivordnern dokumentieren frühere Versionen. Für diese Version gelten die [Hauptanleitung](../README.md) und die [Staging-Anleitung](../STAGING.md). Modellherkunft und Lizenzhinweise stehen in [SOURCES.md](../SOURCES.md).
