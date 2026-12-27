# Neue Fotos vor dem Import sortieren

**PDC 1.0.1** · [Zurück zur Übersicht](../README.md)

Staging ist ein separater Arbeitsbereich für neue Fotos. Du kannst Duplikate aussortieren und danach die übrigen Bilder in deine Fotobibliothek verschieben. Wähle dafür alle freigegebenen Bilder oder einzelne Ordner. PDC zeigt vor der Bestätigung das Ziel und die Anzahl der Fotos an.

**Nutze für Staging ein eigenes Projekt.** Die reguläre Bibliothek bleibt im Lesemodus. Der Import braucht eigene Ordner, Einstellungen und Anmeldedaten. Die folgenden Beispiele verwenden Port 8097.

## Schnellstart für einen getrennten Test

Dieser Ablauf richtet eine neue Instanz ohne Übergabe an die Fotobibliothek ein. Die manuelle Anleitung ab Abschnitt 1 ist ein eigener Weg, etwa für die optionale Übergabe. Führe für denselben Import nur einen der beiden Abläufe aus.

1. Entpacke PDC in einen **neuen Projektordner** ohne `.env`. Stoppe andere Anwendungen und Uploads, die denselben Import verwenden. Lege nur entbehrliche, gesicherte Bildkopien im Unterordner `Import` des Fotoordners ab. Der Writer benötigt dort Schreibrechte. PDC verschiebt bei der Einrichtung keine Bilder.
2. Falls noch keine `.env.staging.local` vorhanden ist, kopiere `.env.staging.example` unter diesem Namen. Prüfe die Pfade und setze UID, GID und die lokale Serveradresse. Die beiden Fotoordner müssen identisch sein. Verwende neue, getrennte Speicherorte außerhalb des Projektordners. Der Fotoordner muss existieren. Netzwerkname und Projektname sind `pdc-staging`, der vorgeschlagene Port ist 8097. Für eine andere Staging-Installation die manuelle Einrichtung verwenden.
3. Wechsle im Terminal in den neuen Projektordner. Prüfe die Werte mit dem ersten Befehl. Er prüft lokal und ändert keine Dateien. Erst beim zweiten Befehl bestätigst du mit **ISOLIERT**, dass der Import gesichert und frei von anderen Zugriffen ist. Wähle für **admin** ein neues Passwort mit mindestens 16 Zeichen.

```sh
sudo python3 -I scripts/staging.py
sudo python3 -I scripts/staging.py --einrichten
```

Der Assistent benötigt Python ab 3.8, Docker und Docker Compose v2. Er baut das Image, prüft oder erstellt das Netzwerk und legt fehlende Ordner sowie den Importmarker an. Er speichert die bestätigten Startwerte in `.env.staging`. Passwörter und Schlüssel bleiben außerhalb dieser Datei. Automatik, Telegram und Übergabe bleiben aus. Web und Scanner erhalten ausschließlich Lesezugriff auf die Fotos. Bei einem Startfehler **nach** dem Speichern der Startdatei kannst du den Start mit `sudo python3 -I scripts/staging.py --start` wiederholen.

4. Warte, bis Web und Scanner im Container Manager als gesund angezeigt werden. Starte erst dann den Writer mit dem folgenden Befehl. Dieser prüft die tatsächlichen Einbindungen vor dem Start.

```sh
sudo python3 -I scripts/staging.py --writer
```

5. Öffne die eingestellte Adresse und den Port im Browser. Verwende HTTP nur im vertrauenswürdigen lokalen Netz. Bei der Vorgabe 127.0.0.1 nutze den Tunnel aus Abschnitt 2. Zum Testen ein exaktes Paar im Ordner `Import` suchen, mindestens fünf Minuten alte Kopien verwenden und das Ergebnis unter Quarantäne prüfen. Direkte Dateien im Stammordner sind für Verschiebungen gesperrt.

## Wenn der Start abbricht

| Hinweis im Protokoll | Was zu prüfen ist |
|---|---|
| `STAGING_ACK` | Im Assistenten erst nach Prüfung bestätigen. Für die manuelle Einrichtung gilt `ISOLATED_OFFLINE_IMPORT` ausschließlich bei einem wirklich isolierten Import. |
| `COMPOSE_PROFILES` | Ohne Telegram leer lassen. Den Writer separat starten. Das Basisprojekt bindet die Fotos nur lesend ein. |
| `STAGING_DIRS` oder Auftragsschlüssel | Die Betriebsart lässt sich bei einer vorhandenen Einrichtung nicht allein in der Startdatei umstellen. Die Ordnerfreigaben, der Index und die Schlüssel gehören zur jeweiligen Instanz. Managed-Daten erhalten und Staging separat einrichten. |
| `IMPORTMARKER` | Im Fotoordner muss eine lesbare Datei `pdc-isolated-import` mit der eigenen `LIBRARY_ID` liegen. Fremde Marker nicht überschreiben. |
| `PIDs limit discarded` | Der Docker-Host verwirft die gewünschte Prozessgrenze. Die Einrichtung setzt bei explizit fehlender Unterstützung `PDC_PIDS_LIMIT=0`. Bei unterstützten Systemen bleibt die Grenze 96. Diese Meldung erklärt keinen Fehler beim Lesen von Einstellungen. |

## 1. Ordner und Rechte einrichten

Zuerst eine getrennte Sicherung mit geprüftem Wiederherstellungsweg vorhalten. Den ersten Test mit entbehrlichen Bildern und eindeutigen Ordnernamen durchführen. Die Übertragung schreibt echte neue Dateien in die Fotobibliothek. Prüfe, wer diese Bilder dort sehen darf. Eine versehentliche Auswahl lässt sich nach einer erfolgreichen Übergabe nicht über die PDC-Quarantäne zurücknehmen.

| Verzeichnis auf dem Server | Aufgabe |
|---|---|
| `/volume1/pdc-import-test/inbox` | Isolierter Staging-Bestand. Der Writer benötigt hier Lese- und Schreibrechte für Bewegungen. Web und Scanner bekommen diesen Ordner nur lesend. |
| `/volume1/pdc-import-test/inbox/Import` | Hier zum Test zwei eigene Unterordner mit Bildkopien ablegen. |
| `/volume1/pdc-import-test/data` | Eigene Datenbank, Protokolle und Lebenszeichen für alle drei Staging-Dienste. |
| `/volume1/pdc-import-test/outbox` | Separate Ablage für Benachrichtigungen. Versand bleibt in der Vorlage aus. |
| `/volume1/pdc-import-test/quarantine` | Separate Sicherung der aussortierten Duplikate. Der Writer schreibt, Web liest. |
| **`/volume1/photo/pdc_reviewed`** | Vorher auf dem Server anlegen. Nur der Staging-Writer bekommt diesen zusätzlichen, beschreibbaren Mount. Keine Schreibrechte auf die gesamte Fotobibliothek erteilen. |

Alle Ordner müssen real vorhanden und getrennt sein. Keine Symlinks oder zusätzlichen Untereinbindungen. Richte eine separate Benutzerkennung mit den benötigten Rechten einschließlich Durchqueren der Elternordner ein. Der Writer muss im Ziel auch Dateien erstellen, temporäre Dateien umbenennen und Verzeichnisse anlegen können. Das Ziel ist fest in `compose.reviewed.yml` hinterlegt. Kein Benutzer kann es im Webformular ändern.

Pausiere Uploads und Synchronisierungen. Während der Prüfung und Übergabe darf niemand die Dateien verändern. Prüfe danach, ob die Foto-App die Bilder anzeigt und die vorgesehenen Benutzer darauf zugreifen können. PDC überträgt keine Alben.

## 2. Eigenes Projekt vorbereiten

Verwende einen eigenen Projektordner mit den Dateien aus dem Repository. Wechsle im Terminal in diesen Ordner. Für die Beispiele gelten der Projektname `pdc-staging` und die Bibliothekskennung `isolated-import-test`. Erstelle das Netzwerk einmalig, falls es noch fehlt.

```sh
sudo docker network create --driver bridge pdc-staging
```

Der Assistent erstellt `.env.staging`. Gib das Dienstkonto an und bestätige die vorgeschlagene Adresse `127.0.0.1`. Bestätige mit **JA** nur dann, wenn der Import wirklich getrennt ist und keine anderen Programme darauf zugreifen. Lege ein eigenes Passwort fest.

```sh
sudo python3 -I scripts/einrichten.py --staging
```

Die Vorlage `.env.staging.example` enthält die Standardpfade. Einstellungen und Schlüssel liegen in `/volume1/docker/pdc-staging-config` und `/volume1/docker/pdc-staging-keys`. Sichere sie getrennt.

Öffne nach dem Start auf deinem Computer eine SSH-Verbindung mit `ssh -N -L 127.0.0.1:18097:127.0.0.1:8097 BENUTZER@SERVER`. Verwende deinen SSH-Benutzernamen und den Servernamen. Öffne anschließend `http://127.0.0.1:18097/`.

In den Docker-Startwerten bleiben `WRITE_ENABLED=true`, `LIBRARY_MODE=staging` und die beiden identischen Importpfade erhalten. Im Staging wird das Writer-Profil ausschließlich über das Startskript aktiviert. `COMPOSE_PROFILES` bleibt ohne Telegram leer. Für die Ersteinrichtung ist `Import` der freigegebene Unterordner. Die Automatik ist aus. Du findest diese Angaben in **Einstellungen → Ordnerschutz und Automatik**. Die Ordner gelten relativ zur Wurzel `inbox`. Bilder direkt unter `inbox` liegen außerhalb der Freigabe. Geschützte Ordner haben Vorrang.

Einmalig die Datei `pdc-isolated-import` im Staging-Ordner **inbox** anlegen. Ihr einziger Inhalt ist der Wert von `LIBRARY_ID`. Das folgende Kommando gilt für die Vorlage und verlangt Schreibberechtigung auf den Importordner. Es überschreibt keinen vorhandenen Marker.

```sh
(set -C; printf '%s\n' isolated-import-test > /volume1/pdc-import-test/inbox/pdc-isolated-import)
```

## 3. Starten

Die Einrichtung hat das Image `photo-dedup-center:1.0.1` bereits gebaut. Der folgende Ablauf verwendet es für alle drei Dienste. Für den Betrieb ohne Übergabe die Datei `-f compose.reviewed.yml` bei jedem Aufruf und `--reviewed` beim Writer-Start weglassen.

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

Öffne die oben beschriebene Browseradresse, melde dich mit dem Staging-Konto an und prüfe **Protokolle → Writer**. Erwartet werden die Schritte ÜBERGABE und JOURNAL und anschließend BEREIT. Während eines Scans wartet der Writer eventuell auf die Verarbeitungssperre.

Für ein späteres, kontrolliertes Stoppen nach Beendigung der Aufträge verwende den folgenden Befehl.

```sh
sudo docker compose --env-file .env.staging -p pdc-staging -f docker-compose.yml -f compose.staging.yml -f compose.reviewed.yml --profile write stop
```

Der beschriebene Startablauf verwendet die getrennte `.env.staging` und die aufgeführten Compose-Dateien. Bei einer HTTPS-Konfiguration die Webdienste mit der zusätzlichen Datei `-f compose.https.yml` starten. Das Skript kontrolliert den laufenden Webdienst und startet ausschließlich den Writer. Bei Änderungen an Docker-Startwerten die neue Startdatei als `.env.staging` einsetzen und das Projekt kontrolliert neu erstellen. Änderungen am Zeitplan brauchen keinen Neustart.

## 4. Im Browser prüfen und verschieben

1. **Vollscan / Fortsetzung (ML)** starten und vollständig abwarten. Beseitige Lese- und Analysefehler. Ein reiner Dateivergleich reicht für die Freigabe nicht aus.
2. **Exakte Duplikate**, **Ähnliche Fotos** und **Weitere ML-Kandidaten** prüfen. Bei den zusätzlichen ML-Kandidaten steht nur die Entscheidung zum Behalten beider Bilder zur Verfügung. Jede bewusst als „Beide behalten“ geschlossene Variante gehört zum verbleibenden Bestand.
3. Die Quarantäneaufträge beenden lassen. Nach Quarantäne, Wiederherstellung, neuen Bildern oder einer Teilübergabe erneut einen Vollscan starten. Vorhandene gültige Analysewerte werden wiederverwendet. Es können neue Vergleichspaare sichtbar werden.
4. **Geprüfte Fotos** öffnen. Hier zeigt PDC die Gründe einer Sperre an. Die Freigabe setzt im gesamten Staging eine abgeschlossene Sortierung voraus, auch bei einer Ordnerauswahl.
5. **Alle … Bilder prüfen** wählen oder einen bzw. mehrere Ordner markieren und **Ordnerauswahl prüfen** anklicken. Ein markierter Elternordner umfasst alle freigegebenen Unterordner. Die Auswahl gilt für die sichtbare Ergebnis-Seite mit maximal 250 Ordnern. Für mehr Ordner einen gemeinsamen Elternordner, alle Bilder oder mehrere Aufträge verwenden.
6. Ziel, Anzahl, Datenmenge, gewählte Ordner und bis zu acht Beispielpfade in der Vorschau prüfen. **Abbrechen** bringt dich zurück. Erst **Jetzt … verschieben** erteilt dem Writer einen einmaligen, an die Auswahl gebundenen Auftrag. Die Vorschau gilt fünf Minuten. Eine Änderung am geprüften Bestand kann eine neue Freigabe erfordern.
7. **Aktualisieren** und im Übergabejournal auf die Auftragsnummer klicken. Vergleiche den tatsächlichen Bestand im Zielordner und in der Foto-App. Nach einer Teilübertragung bleiben die anderen Bilder im Import.

Beispiel für einen freigegebenen Pfad

| Quelle | Ziel |
|---|---|
| `/volume1/pdc-import-test/inbox/Import/Alpen/A.jpg` | `/volume1/photo/pdc_reviewed/Import/Alpen/A.jpg` |

### Umfang und Grenzen

- PDC übernimmt indexierte Bilddateien in den freigegebenen Ordnern, darunter JPEG, PNG, WebP, HEIC/HEIF, AVIF, TIFF, BMP, GIF und die erkannten RAW-Formate. Für RAW gibt es nur einen Dateivergleich. Die Vorschau nennt deren Anzahl. Fehlerhaft analysierte Bilder blockieren die Freigabe.
- Das Aussortieren **in die Quarantäne** bleibt auf geeignete JPEG- und PNG-Paare beschränkt. Es ist eine eigene Funktion. Erfolgreich übertragene Bilder landen im Zielordner.
- Quarantäne, Holding, versteckte Dateien, geschützte Ordner, Videos, unerkannte Dateitypen und Begleitdateien werden nicht als Fotos verschoben. Erkannte gleichnamige Begleiter wie MOV, AAE oder XMP stoppen die Vorprüfung. Die Prüfung deckt nicht jede mögliche Form zusammengehöriger Dateien ab. Live Photos und externe Metadatensätze vorher separat prüfen.
- Der Auftrag bewahrt relative Pfade, Bildbytes einschließlich eingebetteter EXIF-Daten und die Änderungszeit, soweit das Dateisystem dies zulässt. Leere Quellordner bleiben stehen. Individuelle Zugriffsrechte, Besitzer, erweiterte Attribute und Alben werden nicht aus dem Import übertragen. Die neuen Dateien werden restriktiv erstellt. Prüfe insbesondere die tatsächlichen Leserechte im Ziel und die Indizierung anhand deiner Testbilder.
- Das Programm überprüft den kompletten Bestand auf neue oder seit dem Scan veränderte Dateien. Aufnahmen und parallele Uploads müssen während der Übergabe pausieren. Reserven hängen vom Dateisystem, Snapshots, Kontingenten und `MIN_FREE_MB` ab. Beim ersten Test ausreichend Platz für eine vollständige Kopie bereitstellen.

## 5. Konflikte und Unterbrechungen

Ein Namenskonflikt in der Vorprüfung stoppt den Auftrag vor der ersten Bewegung. PDC überschreibt keine vorhandene Zieldatei und vergibt keinen Ersatznamen. Kläre zuerst den Konflikt. Prüfe danach erneut den Bestand. Die Freigabe gilt nur für den beim Bestätigen geprüften Auftrag.

Die Übertragung ist pro Bild abgesichert. Ein ganzer Auftrag ist keine unteilbare Dateisystemtransaktion. PDC legt unter dem Ziel einen temporären Namen `.pdc-ID.part` an, prüft die SHA-256-Werte und veröffentlicht die Datei ohne Überschreiben. Der Writer sichert die Quelle kurzzeitig unter `inbox/.pdc-transfer/ID`. Erst wenn die veröffentlichte Datei und das zurückgehaltene Original verifiziert sind, entfernt er die temporär zurückgehaltene Quelle. Das ist eine echte Verschiebung. Dauerhafte Quarantänekopien entstehen nur bei der getrennten Duplikatquarantäne. Die Verschiebungen setzen Unterstützung für `renameat2(RENAME_NOREPLACE)` und die erforderlichen Dateisperren und Synchronisierungen voraus.

- **Pause** vor Beginn hält den wartenden Auftrag an. Während der Übertragung kann das aktuelle Bild noch abgeschlossen werden. Nach einem Abbruch oder einer Pause während der Verarbeitung bleiben fertige Bilder am Ziel. Für den Rest Betrieb fortsetzen, Vollscan abschließen und neu bestätigen.
- **Fehlgeschlagen** bedeutet, dass ein Auftrag nicht vollständig durchlief. Unter der Auftragsnummer die bereits fertiggestellten Dateien und die erste fehlerhafte Position prüfen.
- **attention** oder unerwartet dauerhaft **moving** nach Prozessabbruch erfordern eine Kontrolle. Writer stoppen, Bestand sichern und vor jeder Bereinigung Originalpfad, Zwischenablage, temporäre Datei und Ziel mit der angezeigten Vorgangs-ID abgleichen. Keine versteckten Dateien pauschal entfernen. Bei unklarer Zuordnung die Sicherung heranziehen.
- Beim nächsten Start prüft der Writer die offenen Vorgänge. Ein eindeutiger fertiger Zielbestand oder ein unveränderter Ausgangszustand wird erkannt. Bei widersprüchlichen Kopien bleibt die Sperre bestehen. Der Neustart setzt eine unterbrochene Bewegung nicht blind fort. Offene Übertragungen und die gesicherte Datenbank stets zusammen abgleichen.

[Installation prüfen](ABNAHME.md) · [Einstellungen](FELDER.md) · [Benutzerhandbuch](README.md)
