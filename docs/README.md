# PDC 2.0.0-rc.3 im Container Manager einrichten

Die Ersteinrichtung läuft über File Station, Container Manager und Browser. Auf dem NAS brauchst du Docker Compose V2 mit Unterstützung für `service_completed_successfully`. Das Image kommt aus GitHub Packages. Für die Abnahme zuerst einen neuen Projektordner und entbehrliche Testkopien verwenden. Vorhandene Installationen, Schlüssel, Datenbanken, Quarantäne und Originalfotos getrennt sichern.

## Bestehendes Projekt aus der Container-Manager-Vorlage 2.0.0-rc.2

1. Warte laufende Aufträge ab, stoppe das Projekt und sichere den Projektordner vollständig. Bewahre die vorhandene `.env`, die Einstellungen, den Index und die Schlüssel zusammen auf.
2. Ersetze in der aktiven `docker-compose.yaml` unter `x-image` nur `2.0.0-rc.2` durch `2.0.0-rc.3`. Prüfe, dass die Änderung auch im Container Manager im Reiter **YAML-Konfigurationen** steht.
3. Übernimm die Änderung mit neu erstellten Containern im selben Projekt und unveränderten Einbindungen. Melde dich mit deinem vorhandenen Konto an. Eine erneute Ersteinrichtung ist bei einem abgeschlossenen Konto unerwartet. In diesem Fall anhalten und zuerst Projektpfad und Einbindungen prüfen.

Entpacke kein Testpaket über bestehende Daten. Das folgende Vorgehen ist für einen neuen Installationstest gedacht.

## 1. Projekt vorbereiten

1. Entpacke die Dateien in einen leeren, geschützten Ordner, beispielsweise `/volume1/docker/PDC`. Nur vertrauenswürdige Administratoren und das Dienstkonto dürfen dort Änderungen vornehmen. Behalte die Groß- und Kleinschreibung bei.
2. Direkt dort müssen `docker-compose.yaml`, `demo/main` und `demo/leer` liegen. Beim Quellcode-ZIP von GitHub die zusätzliche Verzeichnisebene beachten.
3. Verwende die mitgelieferte `.env`. Beim Quellcode-ZIP einmalig `.env.example` als `.env` speichern. Das geht vor dem Hochladen mit einem Texteditor. Keine Endung .txt anhängen. Keine Anmeldedaten eintragen.
4. Prüfe `WEB_BIND_IP`, `WEB_PORT`, `PUID` und `PGID`. Das für die Einrichtung verwendete DSM-Konto braucht Zugriff auf den Projektordner und Leserechte an den Testfotos. Der Code wird für das Dienstkonto mit privaten Rechten geschrieben.

5. Prüfe vor dem Start diese neun leeren Ordner im Projekt. Das Synology-Testpaket enthält sie. Der GitHub-Quellcode enthält keine leeren Ordner. Wenn der Container Manager diese beim Start nicht selbst anlegt, erstelle die fehlenden Verzeichnisse in der File Station als Dienstbenutzer.

   | Bereich | Verzeichnisse |
   |---|---|
   | Index und Ausgang | `data`, `outbox` |
   | Einrichtung | `config/meta`, `config/ui`, `config/switch`, `config/telegram` |
   | Schlüssel | `keys/jobs`, `keys/switch`, `keys/telegram` |

   Beim Erststart beschränkt PDC die Rechte **leerer** privater Ordner des passenden Dienstkontos von 755 oder 750 auf 700. Fremde, nicht leere oder für andere beschreibbare Ordner mit ungeeigneten Rechten stoppen die Einrichtung. Die Prüfung betrifft nur die neun privaten Verzeichnisse. PDC ändert dabei keine Medienrechte.

## 2. Direkt starten

1. Öffne **Container Manager → Projekt → Erstellen**. Wähle den Ordner aus Schritt 1 und einen freien Projektnamen, etwa `pdc_v2`. Übernimm die vorhandene `docker-compose.yaml`. Lege das Projekt nur einmal an.
2. Starte das Projekt. Das Image wird bei Bedarf geladen. `setup` prüft die Einbindungen und bereitet die privaten Verzeichnisse, Schlüssel und Datenbank vor. Der Dienst endet nach Erfolg mit **Exit-Code 0**. Danach laufen `web`, `scanner`, `writer` und `notify`. Ein beendeter Einrichtungsdienst ist normal.
3. Öffne im Projektordner über File Station **config → ui → Einrichtungscode.txt**. Kopiere den einmaligen Code. Er erscheint in keinem Containerprotokoll. Behandle ihn bis zur Einrichtung wie ein Passwort.
4. Öffne die lokale Adresse der NAS mit dem konfigurierten Port, etwa `http://192.168.1.50:8096`. Verwende für HTTP nur ein vertrauenswürdiges Testnetz und ein separates Testpasswort. Über HTTP werden Zugangsdaten unverschlüsselt übertragen. Verwende für echten Betrieb HTTPS. Keine Internetfreigabe einrichten.
5. Gib den Code ein, richte Benutzer und Passwort mit mindestens 16 Zeichen ein und prüfe die Testpfade. Telegram ist optional. Wähle **Einrichtung abschließen** einmal. Der Ladebalken zeigt den Speichervorgang. Die Anmeldung öffnet sich automatisch. Verwende jetzt den Benutzernamen und das Passwort. Der Einrichtungscode ist verbraucht.
6. Der erste Fotovergleich beginnt im Hintergrund. Ein freier Scanner prüft etwa alle zehn Sekunden, ob er starten kann. Die Analysezeit kommt hinzu. Die Übersicht zeigt bei aktiviertem JavaScript den ersten Stand automatisch an und prüft ihn bis zu sechs Minuten lang. Danach oder ohne JavaScript verwende **Aktualisieren**. Die Analyse läuft unabhängig vom Browser.
7. Main startet schreibgeschützt. Öffne nach dem ersten Scan den Bereich **Vergleiche**. Sind Testkopien enthalten, sollte ein exaktes Paar angezeigt werden. Die Schutzfrist von 60 Minuten betrifft Dateiaktionen. Für die Anzeige von Duplikaten musst du sie nicht verkürzen.

## 3. Startwerte

| Feld | Bedeutung |
|---|---|
| `WEB_BIND_IP` | Lokale IPv4-Adresse der NAS. Die allgemeine Vorlage enthält 127.0.0.1 und ist damit nur am Server selbst erreichbar. |
| `WEB_PORT` | Freier Port für den Browser, voreingestellt 8096. |
| `PUID`, `PGID` | Numerische Benutzer- und Gruppennummer des Dienstkontos. 1026 und 100 sind Beispiele. Kein Root-Konto eintragen. |
| `MAIN` | Vorhandener Hauptordner. Die Vorgabe `./demo/main` ist ein isoliertes Testverzeichnis. Beim GitHub-Quellcode-ZIP eigene Testkopien hineinlegen. |
| `SECONDARY_1` | Optionaler, separater Importordner. Bei Aktivierung auch beide Ziele vorbereiten. |
| `QUARANTINE` | Eigener, vorhandener Ordner außerhalb aller Bibliotheken. Für Main allein optional. |
| `TARGET` | Bestehender Unterordner von Main für bestätigte Übernahmen. Nur bei Secondary belegen. |
| `SECONDARY_RO` | Bei true bleibt die Importquelle für den Writer schreibgeschützt. Für erkennbar extern verwaltete Ordner erforderlich. |
| `MAIN_RO` | Beim ersten Start true. Nur für einen zuvor in PDC bestätigten Wechsel ändern. |
| `PDC_NETWORK` | Vorhandenes lokales Bridge-Netz, voreingestellt bridge. Kein zusätzliches Netz erforderlich. |
| `SCAN_RAM` | Speicherobergrenze des Scanners. 4g bedeutet 4 GiB. |
| `HTTPS_REQUIRED`, `FORWARDED_ALLOW_IPS` | Nur bei korrekt eingerichtetem HTTPS-Proxy ändern. Der zweite Wert bezeichnet die vertraute Proxy-Adresse aus Sicht des Webcontainers. |

## Eigene Testordner statt Demo

Lege für diese Variante vor dem **ersten** Start die vier nachstehenden Ordner in der File Station an. Die Verzeichnisse dürfen keine Verknüpfungen, verschachtelten Laufwerke oder fremd verwalteten Kataloge enthalten. Stelle sicher, dass nur entbehrliche Kopien vorliegen. Verwende nur die für diesen Test benötigten Felder. Für Main allein bleiben die letzten drei Pfadfelder leer.

```dotenv
MAIN=/volume1/docker/pdc-test/main
SECONDARY_1=/volume1/docker/pdc-test/import
QUARANTINE=/volume1/docker/pdc-test/quarantaene
TARGET=/volume1/docker/pdc-test/main/pdc_reviewed
SECONDARY_RO=true
MAIN_RO=true
```

Der Dienstbenutzer braucht Lese- und Verzeichniszugriff auf alle Pfade, für Schreibaktionen zusätzlich Schreibrechte an den betroffenen Quellen und Zielen. `SECONDARY_RO=false` erlaubt dem Writer die Bearbeitung einer normalen Importquelle. Die automatische Quarantäne exakter Main-Kopien ist dann im Einrichtungsdialog vorausgewählt. Entferne das Häkchen für eine reine Sichtprüfung.

Die Einbindungen der aktiven Quellen und Ziele werden bei der Einrichtung festgehalten. Der Wechsel zu einer anderen Bibliothek oder von der Demo zu eigenen Testordnern erfordert eine getrennte Ersteinrichtung. Der unbenutzte Ordner `demo/leer` bleibt ein Platzhalter und wird nie als Bibliothek ausgewählt. Für mehrere Secondary-Quellen gibt es die [separate Host-Variante](HOST.md). Verwende immer nur ein Verfahren pro Projektordner.

## Berechtigungen von Main wechseln

Für den Installationstest ist kein Wechsel notwendig. Eine Freigabe erfordert einen vollständigen Abgleich und eine separate Quarantäne. In der Demo ist Main immer geschützt.

1. In PDC unter **Einstellungen → Betriebsart von Main** die gewünschte Betriebsart auswählen. Für Automatisch Passwort, Warnhinweis, Sicherung und Kontrolltext bestätigen. Bis zur Anwendung bleiben Dateiaktionen gesperrt.
2. Für Automatisch innerhalb von 30 Minuten das Projekt stoppen und `MAIN_RO=false` in der bestehenden `.env` setzen. Für Manuell `MAIN_RO=true` wählen. Das Projekt mit denselben Daten aus der aktualisierten Konfiguration neu erstellen. Ein reiner Neustart übernimmt keine geänderten Mounts. Anschließend den bestätigten Modus und den erneuten Scan kontrollieren.
3. Bei abgelaufener Schreibfreigabe mit `MAIN_RO=true` starten. Den Auftrag in PDC durch Manuell ersetzen und die manuelle Einstellung im Projekt erneut anwenden.

## Fehlerhilfe

| Beobachtung | Maßnahme |
|---|---|
| `bind source path does not exist` oder `Bind mount failed` | Kontrolliere im richtigen Projektordner die neun privaten Ordner, `demo/main` und `demo/leer`. Bei einem fehlenden, bereits benutzten Ordner zuerst die Sicherung und den Pfad prüfen. |
| Einrichtung bereits geöffnet | Schließe die Einrichtung im ersten Fenster ab. Wurde es versehentlich geschlossen, kannst du das ungespeicherte Formular im selben Browser freigeben. Sonst verfällt die Reservierung zehn Minuten nach dem Öffnen. Das ist keine Wartezeit für den Scan. |
| Einrichtung wird gespeichert | Warte auf die Anmeldung. Bei Verbindungsabbruch öffne dieselbe PDC-Adresse erneut. PDC prüft den Stand. Ein aktives Formular kann nicht doppelt abgeschlossen werden. |
| Einrichtung unvollständig | Konto und Index passen nicht zusammen. Keine neuen Dateien erzeugen oder Schlüssel ersetzen. Projekt anhalten und den gesicherten Stand prüfen. |
| Kein Protokoll im DSM-Fenster | Die Ausgabe des Dienstes `setup` im Container Manager prüfen. Optional lässt sie sich bei vorhandenem SSH-Zugang mit `sudo docker logs --tail 60 CONTAINERNAME` abrufen. Den Namen des beendeten Setup-Containers aus dem Projekt verwenden. |
| Fehlender Medienpfad | Schreibweise und Ordner mit File Station prüfen. `demo/main` und `demo/leer` mit entpacken. Medienordner werden absichtlich nicht automatisch angelegt. |
| `setup` endet mit 0 | Normal. Die vier laufenden Dienste und den Browserzugriff prüfen. |
| `setup` endet mit Fehler | Im Protokoll von `setup` die erste Fehlermeldung lesen. Eigentümer, Zugriff und Pfade prüfen. Keine vorhandenen Schlüssel, Fotos oder Datenbanken entfernen. |
| Kein Zugriff auf den Code | Als berechtigtes Konto die File Station öffnen. Eigentümer und Berechtigungen prüfen. Keine Freigabe für alle Benutzer erteilen. |
| Seite nicht erreichbar | Ist die .env direkt bei der Projektdatei? Prüfe die verwendete LAN-Adresse, Portbelegung, Firewall und Webprotokoll. |
| Zugang nach Neustart fehlt | Prüfen, ob das richtige Projekt und sein bisheriger Speicher eingebunden sind. Bestand anhalten und zuerst sichern. Keine neue Einrichtung in vorhandenen Daten erzwingen. |

Vor Aktualisierungen alle Dienste anhalten und den gesamten Projektordner einschließlich `.env`, `data`, `config`, `keys` und `outbox` konsistent und geschützt sichern. Medien und Quarantäne zusätzlich sichern. Zur Rückkehr das zum gesicherten Stand gehörende Image und die passenden Daten gemeinsam verwenden. Zur Deinstallation nur das Testprojekt nach Sicherung beenden und entfernen. Die Fotoordner bleiben erhalten.

[Technische Prüfung](PRUEFUNG.md) · [Testplan](ABNAHME.md) · [Sicherheit](SICHERHEIT.md) · [Image](REGISTRY.md)
