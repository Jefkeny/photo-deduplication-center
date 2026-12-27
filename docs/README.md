# Fotos prüfen mit PDC 1.0.1

[Installation mit Docker](../README.md#installation-mit-docker) · [Alle Einstellungen](FELDER.md) · [Getrennten Import einrichten](STAGING.md)

## Der erste Vergleich

Öffne **Übersicht**. Wenn du zuerst wissen möchtest, wie viele Dateien mehrfach vorhanden sind, wähle **Exakter Scan**. Für verkleinerte Kopien, bearbeitete Bilder und ähnliche Aufnahmen wähle **Vollscan / Fortsetzung (ML)**. Bei großen Sammlungen kann der erste Durchlauf mehrere Stunden dauern. Mit **Pause** und **Fortsetzen** steuerst du die Verarbeitung.

| Ansicht | Wofür du sie verwendest |
|---|---|
| Exakte Duplikate | Vergleiche die Ordner und Dateinamen identischer Bilder. |
| Ähnliche Fotos | Prüfe zum Beispiel, ob ein kleineres Bild eine Kopie oder ein anderer Ausschnitt ist. |
| Gruppen | Verschaffe dir einen Überblick, wenn mehrere Bilder zusammengehören. |
| Weitere ML-Kandidaten | Prüfe zusätzliche Vorschläge der Bildanalyse. Hier kannst du beide Fotos behalten. |
| Analysefehler | Sieh nach, welche Dateien PDC nicht vollständig prüfen konnte. |
| Aufträge und Protokolle | Verfolge den Fortschritt und lies Meldungen zu einzelnen Vorgängen. |

Klicke auf eine Vorschau, um beide Varianten groß zu sehen. Achte bei Serienaufnahmen besonders auf Gesichter und kleine Unterschiede. Wenn du beide Aufnahmen magst, wähle **Beide behalten / ignorieren**. PDC schließt den Vergleich und lässt beide Dateien stehen.

## Was bedeutet Quarantäne?

**Bibliothek prüfen (Managed)** ist die Standardeinstellung. Die Fotoordner sind schreibgeschützt. Wenn der Schreibdienst aktiv ist, kannst du bei geeigneten Paaren ein Bild als Sicherung kopieren. Danach existieren die beiden Fotos weiterhin am bisherigen Ort und eine zusätzliche Kopie in der Quarantäne.

**Import sortieren (Staging)** ist für einen getrennten Ordner mit neuen Bildern gedacht. Dort kann PDC eine ausgewählte Datei aus dem Import verschieben. Wähle in **Quarantäne** bei einem geeigneten Eintrag **Wiederherstellen** und prüfe vor dem Bestätigen den ursprünglichen Pfad. Die Sicherung bleibt erhalten. Eine abgeschlossene Übergabe in die Bibliothek lässt sich damit nicht rückgängig machen.

Die Quarantäne ist für geeignete JPEG- und PNG-Paare verfügbar. Andere Formate können je nach Datei verglichen werden, auch wenn keine Quarantäne angeboten wird. Lege vor dem Sortieren eine unabhängige Sicherung an.

## Einstellungen im Browser

Öffne **Einstellungen** und suche nach einem Begriff wie „Zoom“, „Zeitplan“ oder „Ordnerschutz“.

- **Darstellung** bestimmt, wie stark die Vorschau beim Darüberfahren vergrößert wird.
- **Zeitplan** legt fest, wann PDC täglich nach neuen Dateien und an welchem Wochentag es nach ähnlichen Bildern sucht.
- **Ordnerschutz und Automatik** legt fest, welche Ordner geschützt sind. Ein bevorzugter Ordner beeinflusst die Empfehlung. Starte nach Änderungen an den Vergleichsregeln einen Vollscan.
- **Anmeldung** erlaubt einen eigenen Benutzernamen und ein neues Passwort. Nach der Änderung musst du dich auf allen Geräten neu anmelden.
- **Telegram** versendet auf Wunsch Statusmeldungen. Hinterlege Bot-Token und Empfänger, prüfe das Ziel und aktiviere anschließend den Versand und das passende Zusatzprofil unter **Docker und NAS**. Telegram ist ein externer Dienst.

## Änderungen an Docker übernehmen

Unter **Einstellungen → Docker und NAS** speicherst du einen Entwurf. Die aktive Konfiguration bleibt bis zur Übernahme bestehen. Für Sicherungskopien in Managed aktiviere die Schreibfreigabe und das Profil **Writer**. Für Telegram verwende **Telegram**, für beide zusammen **Writer und Telegram**.

1. Warte, bis laufende Aufträge beendet sind. Sichere die aktive Startdatei und die betroffenen Ordner. Prüfe neue Pfade, Rechte und Netzwerk vorab.
2. Lade die Startdatei herunter. Stoppe das Managed-Projekt im Projektordner mit `sudo docker compose -p pdc stop`, solange die aktive Datei dort liegt.
3. Speichere den Download `pdc.env` im Projektordner als `.env`. Prüfe, dass der Dateiname keine weitere Endung hat.
4. Führe die folgenden Befehle nacheinander aus. Bei einem Fehler halte an und prüfe die Meldung.

```sh
sudo docker compose -p pdc config --quiet
sudo docker compose -p pdc up -d --no-build --force-recreate
sudo docker compose -p pdc ps -a
```

Prüfe, welche Dienste laufen. Ein abgewählter Schreibdienst muss gestoppt sein. Eine Änderung des Ordners verschiebt keine vorhandenen Daten. Verwende für [Staging](STAGING.md) ein eigenes Projekt mit eigener Startdatei.

## Zugriff im Heimnetz und per Smartphone

Die [Standardinstallation](../README.md#installation-mit-docker) erlaubt die Anmeldung auf dem Server oder über eine geschützte SSH-Verbindung. Für ein Smartphone eignet sich HTTPS im Heimnetz. Dafür brauchst du ein Zertifikat, dem das Gerät vertraut, und den zugehörigen Schlüssel. Bewahre beide außerhalb des Projekts auf. Das Dienstkonto muss sie lesen können.

Trage unter **Docker und NAS** die private Netzwerkadresse des Servers, beide Dateipfade und den Namen aus dem Zertifikat ein. Aktiviere die HTTPS-Pflicht und übernimm die Startdatei wie oben. Für direktes HTTPS verwende beim Prüfen und Starten diese Befehle.

```sh
sudo docker compose -p pdc -f docker-compose.yml -f compose.https.yml config --quiet
sudo docker compose -p pdc -f docker-compose.yml -f compose.https.yml up -d --no-build --force-recreate
sudo docker compose -p pdc -f docker-compose.yml -f compose.https.yml ps
```

Öffne `https://SERVERNAME:8096/` mit dem Namen aus dem Zertifikat. Melde dich nur an, wenn der Browser das Zertifikat akzeptiert. Beschränke den Zugriff auf das eigene Netz. Verwende die zusätzlichen Dateien bei allen weiteren Compose-Aufrufen für dieses Projekt.

## Hilfe

| Beobachtung | Nächster Schritt |
|---|---|
| Die Seite ist vom PC aus nicht erreichbar. | Bei der Voreinstellung öffnest du zuerst die [SSH-Verbindung](../README.md#installation-mit-docker). Verwende am PC Port 18096. |
| Eingabefelder für vertrauliche Daten fehlen. | Öffne PDC über HTTPS oder den lokalen SSH-Tunnel. |
| Keine Bilder gefunden. | Prüfe den Fotoordner, die Leserechte des Dienstkontos und **Analysefehler**. |
| Ein Auftrag bleibt offen. | Prüfe unter **Protokolle**, ob der Schreibdienst bereit ist und ob ein Scan läuft. |
| Einstellungen oder Schlüssel fehlen. | Prüfe die zusammengehörigen Ordner und die Zugriffsrechte. Überschreibe keine vorhandenen Schlüssel. |

### Passwort vergessen

Beende laufende Aufträge. Stoppe das Projekt vollständig. Im Projektordner setzt du das Passwort mit dem folgenden Befehl zurück. Für Staging ergänze `--staging`.

```sh
sudo python3 -I scripts/einrichten.py --passwort --ohne-build
```

Gib das neue Passwort zweimal ein und starte die Dienste mit ihrer jeweiligen Konfiguration.

### Was sollte ich sichern?

Sichere Fotos, Quarantäne, Datenordner und Startdatei. Bewahre außerdem Einstellungen und Schlüssel getrennt und geschützt auf. Beide gehören zur selben Installation. Für Managed sind die Vorgaben `/volume1/docker/pdc-config` und `/volume1/docker/pdc-keys`. Prüfe regelmäßig, ob sich die Sicherung wiederherstellen lässt.
