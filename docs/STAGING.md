# Geprüfte Fotos nach Synology Photos verschieben

**PDC 2.5.0 · DS920+ · 25. Dezember 2026**

In der Staging-Weboberfläche führt **Geprüfte Fotos** von der Ordnerauswahl zur Bestätigung. Erst dann darf der Writer die ausgewählten Bilder aus dem Import nach `/volume1/photo/pdc_reviewed` verschieben. Auch bei aktivierter automatischer Duplikatquarantäne erfolgt diese Übergabe ausschließlich auf ausdrückliche Bestätigung.

Das bisherige Managed-Projekt bleibt auf seiner bisherigen Adresse, typischerweise Port 8096. Für Staging nutzt du ein eigenes Projekt, eine eigene Datenbank, eine eigene Bridge und beispielsweise Port 8097. Für das Update des Managed-Projekts gilt [README.md](README.md). **Die bisherige Managed-Instanz niemals auf Staging umschalten.**

## 1. Ordner und Rechte einrichten

Zuerst eine getrennte Sicherung mit geprüftem Wiederherstellungsweg vorhalten. Den ersten Test mit entbehrlichen Bildern und eindeutigen Ordnernamen durchführen. Die Übertragung schreibt echte neue Dateien in den gemeinsamen Bereich. Prüfe, wer diese Bilder dort sehen darf. Eine versehentliche Auswahl lässt sich nach einer erfolgreichen Übergabe nicht über die PDC-Quarantäne zurücknehmen.

| Verzeichnis auf der NAS | Aufgabe |
|---|---|
| `/volume1/pdc-import-test/inbox` | Isolierter Staging-Bestand. Der Writer benötigt hier Lese- und Schreibrechte für Bewegungen. Web und Scanner bekommen diesen Ordner nur lesend. |
| `/volume1/pdc-import-test/inbox/Import` | Hier zum Test zwei eigene Unterordner mit Bildkopien ablegen. |
| `/volume1/pdc-import-test/data` | Eigene Datenbank, Protokolle und Lebenszeichen für alle drei Staging-Dienste. |
| `/volume1/pdc-import-test/outbox` | Separate Ablage für Benachrichtigungen. Versand bleibt in der Vorlage aus. |
| `/volume1/pdc-import-test/quarantine` | Separate Sicherung der aussortierten Duplikate. Der Writer schreibt, Web liest. |
| **`/volume1/photo/pdc_reviewed`** | Vorher in File Station anlegen. Nur der Staging-Writer bekommt diesen zusätzlichen, beschreibbaren Mount. Keine Schreibrechte auf die gesamte Photos-Freigabe erteilen. |

Alle Ordner müssen real vorhanden und getrennt sein. Keine Symlinks oder zusätzlichen Untereinbindungen. Richte eine separate DSM-Dienstkennung mit den benötigten Rechten einschließlich Durchqueren der Elternordner ein. Der Writer muss im Ziel auch Dateien erstellen, temporäre Dateien umbenennen und Verzeichnisse anlegen können. Das Ziel ist fest in `compose.reviewed.yml` hinterlegt. Kein Benutzer kann es im Webformular ändern.

Während der Prüfung und Übergabe dürfen keine anderen Programme oder Benutzer den Import und die übertragenen Dateien ändern. Den Import aus Synology Photos, Drive, Synchronisationen und laufenden Uploads heraushalten. Die Vorgänge sind für einen abgeschlossenen Import vorgesehen. PDC schreibt nicht in interne Synology-Datenbanken. Eine Aufnahme in Photos, Albumzuordnungen und tatsächliche Sichtbarkeit hängen von DSM ab. Prüfe mit Testbildern die Indizierung und die Zugriffe der vorgesehenen Konten im gemeinsamen Bereich.

## 2. Getrennte Instanz vorbereiten

Die Befehle in einer SSH-Sitzung im Ordner mit `docker-compose.yml` ausführen. Für die Beispiele gelten der Projektname `pdc-staging` und die ID `isolated-import-test`. Wer schon eine Staging-Instanz betreibt, wartet das Ende der aktuellen Aufträge ab, stoppt deren Dienste und sichert das vollständige Projekt einschließlich Datenbank, Import, versteckter Ordner, Quarantäne und Ziel. Bisherige Staging-ID, Pfade, Marker, Port und Schlüssel behalten. Bestehende Staging-Konfiguration und Marker bei einem Update nicht überschreiben.

Bei einer neuen Staging-Instanz im Container Manager ein eigenes Bridge-Netz `pdc-staging` anlegen. Alternativ einmalig bei fehlendem Netzwerk ausführen.

```sh
sudo docker network create --driver bridge pdc-staging
```

### Zugang und Startwerte

Für diese Instanz `.env.staging` verwenden. Die Datei `.env` bleibt dem Managed-Projekt vorbehalten. Für eine vorhandene 2.4-Installation die frühere `.env.staging` **vorher geschützt sichern** und dann im Projektordner belassen. Die Übernahme liest das bisherige Passwort, den Auftragsschlüssel und die Einstellungen. Bei einer neuen Installation ohne bisherige Startdatei fragt das Programm das Dienstkonto, die NAS-Adresse und dein neues Passwort ab. Die Standardordner aus Abschnitt 1 müssen bereits vorhanden sein.

```sh
sudo python3 -I scripts/einrichten.py --staging
```

Wenn das geprüfte Image für 2.5.0 schon in Managed gebaut wurde, kannst du `--ohne-build` ergänzen. Den Einrichtungsbefehl nur beim Wechsel auf die neue Ablage oder bei der Erstinstallation ausführen. Die Datei `.env.staging.example` ist eine Referenz der Docker-Startwerte für eigene Pfade. Vorlagen enthalten keine Passwörter oder Auftragsschlüssel.

PDC legt die Einstellungen im privaten Ordner `/volume1/docker/pdc-staging-config` und die Schlüssel in `/volume1/docker/pdc-staging-keys` ab. Prüfe für beide die effektiven DSM-Berechtigungen des Dienstkontos. Getrennt sichern. Die Schlüssel und Einstellungen dürfen nicht mit Managed geteilt werden.

Für die Vorlage gilt Port 8097. Für Zugriff im LAN die feste NAS-Adresse verwenden. Für die Ersteinrichtung und Änderungen an Zugängen die [Hinweise zur Verbindung](README.md) beachten. Bei direktem LAN-Port lautet der SSH-Befehl unter Windows beispielsweise `ssh -N -L 127.0.0.1:18097:192.168.10.2:8097 BENUTZER@192.168.10.2`. Ersetze beide NAS-Adressen und den Benutzernamen. Für eine ausschließlich lokale Portbindung die mittlere Adresse durch `127.0.0.1` ersetzen. Anschließend `http://127.0.0.1:18097/` aufrufen.

In den Docker-Startwerten bleiben `WRITE_ENABLED=true`, `LIBRARY_MODE=staging` und die beiden identischen Importpfade erhalten. Im Staging wird das Writer-Profil ausschließlich über das Startskript aktiviert. `COMPOSE_PROFILES` bleibt ohne Telegram leer. Für die Ersteinrichtung ist `Import` der freigegebene Unterordner. Die Automatik ist aus. Du findest diese Angaben in **Einstellungen → Ordnerschutz und Automatik**. Die Ordner gelten relativ zur Wurzel `inbox`. Bilder direkt unter `inbox` liegen außerhalb der Freigabe. Geschützte Ordner haben Vorrang.

Einmalig die Datei `pdc-isolated-import` im Staging-Ordner **inbox** anlegen. Ihr einziger Inhalt ist der Wert von `LIBRARY_ID`. Das folgende Kommando gilt für die Vorlage und verlangt Schreibberechtigung auf den Importordner. Es überschreibt keinen vorhandenen Marker.

```sh
(set -C; printf '%s\n' isolated-import-test > /volume1/pdc-import-test/inbox/pdc-isolated-import)
```

## 3. Starten

Die Einrichtung hat das Image `photo-dedup-center:2.5.0` bereits gebaut. Der folgende Ablauf verwendet es für alle drei Dienste. Für den Betrieb ohne Übergabe die Datei `-f compose.reviewed.yml` bei jedem Aufruf und `--reviewed` beim Writer-Start weglassen.

```sh
sudo sh scripts/verify-deployment.sh --network-only pdc-staging
sudo sh scripts/check-host.sh /volume1/pdc-import-test/inbox /volume1/pdc-import-test/quarantine /volume1/pdc-import-test/data /volume1/pdc-import-test/outbox staging isolated-import-test
sudo docker compose --env-file .env.staging -p pdc-staging -f docker-compose.yml -f compose.staging.yml -f compose.reviewed.yml config --quiet
sudo docker compose --env-file .env.staging -p pdc-staging -f docker-compose.yml -f compose.staging.yml -f compose.reviewed.yml up -d --no-build scanner web
sudo docker compose --env-file .env.staging -p pdc-staging -f docker-compose.yml -f compose.staging.yml -f compose.reviewed.yml ps
```

Warte, bis Web und Scanner gesund sind. Der erste Healthcheck kann etwa eine Minute dauern. Mit dem folgenden Skript erstellst und startest du den Writer. Es prüft die tatsächlichen Mounts, den Marker, die Image-Gleichheit, das abgeschaltete Writer-Netz und die Bereitschaft der anderen Dienste. Bei geänderter ID das letzte Argument anpassen.

```sh
sudo sh scripts/start-staging.sh --reviewed isolated-import-test
sudo docker compose --env-file .env.staging -p pdc-staging -f docker-compose.yml -f compose.staging.yml -f compose.reviewed.yml --profile write ps
```

Öffne die Adresse deiner NAS mit Port 8097, melde dich mit dem Staging-Konto an und prüfe **Protokolle → Writer**. Erwartet werden die Schritte ÜBERGABE und JOURNAL und anschließend BEREIT. Während eines Scans wartet der Writer eventuell auf die Verarbeitungssperre.

Für ein späteres, kontrolliertes Stoppen nach Beendigung der Aufträge verwende den folgenden Befehl.

```sh
sudo docker compose --env-file .env.staging -p pdc-staging -f docker-compose.yml -f compose.staging.yml -f compose.reviewed.yml --profile write stop
```

Der beschriebene Startablauf verwendet die getrennte `.env.staging` und die aufgeführten Compose-Dateien. Die früheren Compose-Ergänzungen für Passwörter und Schlüssel entfallen. Bei einer HTTPS-Konfiguration die Webdienste mit der zusätzlichen Datei `-f compose.https.yml` starten. Das Skript kontrolliert den laufenden Webdienst und startet ausschließlich den Writer. Bei Änderungen an Docker-Startwerten die neue Startdatei als `.env.staging` einsetzen und das Projekt kontrolliert neu erstellen. Änderungen am Zeitplan brauchen keinen Neustart.

## 4. Im Browser prüfen und verschieben

1. **Vollscan / Fortsetzung (ML)** starten und vollständig abwarten. Beseitige Lese- und Analysefehler. Ein reiner Dateivergleich reicht für die Freigabe nicht aus.
2. **Exakte Duplikate**, **Ähnliche Fotos** und **Weitere ML-Kandidaten** prüfen. Bei den zusätzlichen ML-Kandidaten steht nur die Entscheidung zum Behalten beider Bilder zur Verfügung. Jede bewusst als „Beide behalten“ geschlossene Variante gehört zum verbleibenden Bestand.
3. Die Quarantäneaufträge beenden lassen. Nach Quarantäne, Wiederherstellung, neuen Bildern oder einer Teilübergabe erneut einen Vollscan starten. Vorhandene gültige Analysewerte werden wiederverwendet. Es können neue Vergleichspaare sichtbar werden.
4. **Geprüfte Fotos** öffnen. Hier zeigt PDC die Gründe einer Sperre an. Die Freigabe setzt im gesamten Staging eine abgeschlossene Sortierung voraus, auch bei einer Ordnerauswahl.
5. **Alle … Bilder prüfen** wählen oder einen bzw. mehrere Ordner markieren und **Ordnerauswahl prüfen** anklicken. Ein markierter Elternordner umfasst alle freigegebenen Unterordner. Die Auswahl gilt für die sichtbare Ergebnis-Seite mit maximal 250 Ordnern. Für mehr Ordner einen gemeinsamen Elternordner, alle Bilder oder mehrere Aufträge verwenden.
6. Ziel, Anzahl, Datenmenge, gewählte Ordner und bis zu acht Beispielpfade in der Vorschau prüfen. **Abbrechen** bringt dich zurück. Erst **Jetzt … verschieben** erteilt dem Writer einen einmaligen, an die Auswahl gebundenen Auftrag. Die Vorschau gilt fünf Minuten. Eine Änderung am geprüften Bestand kann eine neue Freigabe erfordern.
7. **Aktualisieren** und im Übergabejournal auf die Auftragsnummer klicken. Vergleiche den tatsächlichen Bestand in File Station und Synology Photos. Nach einer Teilübertragung bleiben die anderen Bilder im Import.

Beispiel für einen freigegebenen Pfad

| Quelle | Ziel |
|---|---|
| `/volume1/pdc-import-test/inbox/Import/Alpen/A.jpg` | `/volume1/photo/pdc_reviewed/Import/Alpen/A.jpg` |

### Umfang und Grenzen

- PDC übernimmt indexierte Bilddateien in den freigegebenen Ordnern, darunter JPEG, PNG, WebP, HEIC/HEIF, AVIF, TIFF, BMP, GIF und die erkannten RAW-Formate. Für RAW gibt es nur einen Dateivergleich. Die Vorschau nennt deren Anzahl. Fehlerhaft analysierte Bilder blockieren die Freigabe.
- Das Aussortieren **in die Quarantäne** bleibt auf geeignete JPEG- und PNG-Paare beschränkt. Es ist eine eigene Funktion. Erfolgreich übertragene Bilder landen außerhalb des Holdings im gemeinsamen Bereich.
- Quarantäne, Holding, versteckte Dateien, geschützte Ordner, Videos, unerkannte Dateitypen und Begleitdateien werden nicht als Fotos verschoben. Erkannte gleichnamige Begleiter wie MOV, AAE oder XMP stoppen die Vorprüfung. Die Prüfung deckt nicht jede mögliche Form zusammengehöriger Dateien ab. Live Photos und externe Metadatensätze vorher separat prüfen.
- Der Auftrag bewahrt relative Pfade, Bildbytes einschließlich eingebetteter EXIF-Daten und die Änderungszeit, soweit das Dateisystem dies zulässt. Leere Quellordner bleiben stehen. DSM-ACLs, Besitzer, erweiterte Attribute und Alben werden nicht aus dem Import übertragen. Die neuen Dateien werden restriktiv erstellt. Prüfe insbesondere die tatsächlichen Leserechte im Ziel und die Indizierung anhand deiner Testbilder.
- Das Programm überprüft den kompletten Bestand auf neue oder seit dem Scan veränderte Dateien. Aufnahmen und parallele Uploads müssen während der Übergabe pausieren. Reserven hängen vom Dateisystem, Snapshots, Kontingenten und `MIN_FREE_MB` ab. Beim ersten Test ausreichend Platz für eine vollständige Kopie bereitstellen.

## 5. Konflikte und Unterbrechungen

Ein Namenskonflikt in der Vorprüfung stoppt den Auftrag vor der ersten Bewegung. PDC überschreibt keine vorhandene Zieldatei und vergibt keinen Ersatznamen. Kläre zuerst den Konflikt. Prüfe danach erneut den Bestand. Die Freigabe gilt nur für den beim Bestätigen geprüften Auftrag.

Die Übertragung ist pro Bild abgesichert. Ein ganzer Auftrag ist keine unteilbare Dateisystemtransaktion. PDC legt unter dem Ziel einen temporären Namen `.pdc-ID.part` an, prüft die SHA-256-Werte und veröffentlicht die Datei ohne Überschreiben. Der Writer sichert die Quelle kurzzeitig unter `inbox/.pdc-transfer/ID`. Erst wenn die veröffentlichte Datei und das zurückgehaltene Original verifiziert sind, entfernt er die temporär zurückgehaltene Quelle. Das ist eine echte Verschiebung. Dauerhafte Quarantänekopien entstehen nur bei der getrennten Duplikatquarantäne. Die Verschiebungen setzen Unterstützung für `renameat2(RENAME_NOREPLACE)` und die erforderlichen Dateisperren und Synchronisierungen voraus.

- **Pause** vor Beginn hält den wartenden Auftrag an. Während der Übertragung kann das aktuelle Bild noch abgeschlossen werden. Nach einem Abbruch oder einer Pause während der Verarbeitung bleiben fertige Bilder am Ziel. Für den Rest Betrieb fortsetzen, Vollscan abschließen und neu bestätigen.
- **Fehlgeschlagen** bedeutet, dass ein Auftrag nicht vollständig durchlief. Unter der Auftragsnummer die bereits fertiggestellten Dateien und die erste fehlerhafte Position prüfen.
- **attention** oder unerwartet dauerhaft **moving** nach Prozessabbruch erfordern eine Kontrolle. Writer stoppen, Bestand sichern und vor jeder Bereinigung Originalpfad, Zwischenablage, temporäre Datei und Ziel mit der angezeigten Vorgangs-ID abgleichen. Keine versteckten Dateien pauschal entfernen. Bei unklarer Zuordnung die Sicherung heranziehen.
- Beim nächsten Start prüft der Writer die offenen Vorgänge. Ein eindeutiger fertiger Zielbestand oder ein unveränderter Ausgangszustand wird erkannt. Bei widersprüchlichen Kopien bleibt die Sperre bestehen. Der Neustart setzt eine unterbrochene Bewegung nicht blind fort. Offene Übertragungen und die gesicherte Datenbank stets zusammen abgleichen.

## Quellen und Nachweise

- [QS-Bericht](QS-FINDINGS.md), [Testprotokoll](TESTSTATUS.txt), [Abnahme auf der DS920+](ABNAHME.md)
- [Docker · Bind Mounts](https://docs.docker.com/engine/storage/bind-mounts/) und [Compose-Profile](https://docs.docker.com/compose/how-tos/profiles/)
- [Linux · renameat2](https://man7.org/linux/man-pages/man2/rename.2.html) und [fsync](https://man7.org/linux/man-pages/man2/fsync.2.html)
