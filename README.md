# Photo Deduplication Center

**Version 1.0.0** · [Installation mit Docker](#installation-mit-docker) · [Bedienung](docs/README.md) · [Fotos importieren](docs/STAGING.md)

Photo Deduplication Center (PDC) findet doppelte und ähnliche Fotos in deiner Sammlung. Im Browser vergleichst du zwei Aufnahmen und entscheidest, welche du behalten möchtest. **Beim ersten Start bleiben alle Fotos an ihrem Platz.**

## Was PDC findet

| Situation | Was du in PDC siehst |
|---|---|
| Eine Datei liegt unter zwei verschiedenen Namen in der Sammlung. | PDC erkennt den gleichen Dateiinhalt und zeigt beide Speicherorte. |
| Neben dem Original liegt eine verkleinerte oder komprimierte Kopie aus einem Messenger. | Die Bildsuche kann beide Varianten als ähnliches Paar vorschlagen. |
| Du hast mehrere fast gleiche Aufnahmen hintereinander gemacht. | Du kannst Details wie Gesichter, Schärfe und Bildausschnitt vergleichen und auch beide Fotos behalten. |

## Fotos vergleichen

1. **Suche starten.** Der exakte Scan findet identische Dateien. Der Vollscan sucht zusätzlich nach ähnlichen Bildern.
2. **Details ansehen.** Bewege die Maus über ein Foto, um es zu vergrößern. Ein Klick öffnet den Vergleich. Auf dem Computer stehen die Bilder nebeneinander, auf dem Smartphone untereinander.
3. **Entscheiden.** Grün markiert den Vorschlag zum Behalten, Rot die Alternative. Ohne eindeutigen Vorschlag bleiben die Rahmen neutral. Bei identischen Dateien kann der bevorzugte Ordner entscheiden. Eine Markierung allein verändert keine Datei.

PDC berücksichtigt unter anderem Auflösung und Schärfe. Die Empfehlung hilft bei der Auswahl. Welches Bild das Original ist oder den schönsten Moment zeigt, lässt sich daraus nicht sicher ableiten.

## Was passiert mit meinen Fotos?

| Betriebsart | Wirkung |
|---|---|
| **Bibliothek prüfen (Managed)** | PDC liest die Fotos. Mit dem optionalen Schreibdienst kannst du eine Sicherungskopie in der Quarantäne ablegen. Das Original bleibt im Fotoordner. Dadurch wird kein Speicherplatz frei. |
| **Import sortieren (Staging)** | In einem getrennten Importordner kann PDC ausgewählte Bilder in Quarantäne verschieben und von dort wiederherstellen. Nach der Prüfung kannst du alle freigegebenen Fotos oder einzelne Ordner in die Bibliothek verschieben. |

Die automatische Quarantäne ist anfangs ausgeschaltet. Sie ist für exakte Duplikate in ausdrücklich freigegebenen Importordnern vorgesehen. Ähnliche Bilder prüfst du selbst. PDC löscht keine Fotos automatisch endgültig.

## Weitere Funktionen

- **Regelmäßige Suche.** Du legst die Startzeit fest. PDC merkt sich Ergebnisse und verwendet sie für unveränderte Fotos wieder.
- **Ordnerschutz.** Du kannst bestimmte Ordner schützen und festlegen, wo PDC bevorzugt nach der Version zum Behalten sucht.
- **Lokale Bildanalyse.** Die Fotos werden auf deinem eigenen Gerät ausgewertet. Für die Suche ist kein Cloud-Konto erforderlich.
- **Benachrichtigungen.** Auf Wunsch sendet PDC kurze Statusmeldungen über Telegram. Der Versand ist freiwillig und enthält keine Fotos.

## Installation mit Docker

Diese Anleitung startet PDC im Lesemodus. Probiere den ersten Scan mit einem Ordner voller Testkopien aus. Bewahre eine getrennte Sicherung deiner Fotos auf.

### 1. Voraussetzungen prüfen

Du brauchst einen Linux-Server oder ein NAS mit Docker, Docker Compose v2 und Python 3.9 oder neuer. Für die Ersteinrichtung benötigst du ein Terminal mit Administratorrechten. Der erste Build lädt das Basisimage und die Programmpakete. Die Bildmodelle sind im Projekt enthalten.

Die Einrichtung erwartet echte Ordner unter `/volume1/`, `/volume2/` oder einem entsprechend nummerierten Volume. Die folgenden Beispiele verwenden `/volume1/`. Verknüpfungen zu anderen Ordnern sind dafür ungeeignet.

### 2. Projekt und Ordner vorbereiten

Lade unter **Code → Download ZIP** das Projekt herunter. Entpacke es und wechsle im Terminal in den Ordner mit `Dockerfile` und `docker-compose.yml`. Übernimm auch die versteckten Vorlagen. Lass die Datei `.env` bei der Ersteinrichtung vom Programm erstellen.

Lege ein eigenes Benutzerkonto ohne Administratorrechte für PDC an. Bereite die folgenden Verzeichnisse vor und gib diesem Konto die genannten Rechte.

| Ordner | Rechte für PDC |
|---|---|
| Fotoordner deiner Wahl, beispielsweise `/volume1/photo-test` | Lesen |
| `/volume1/docker/photo-dedup-center/data` | Lesen und Schreiben für Suchergebnisse |
| `/volume1/docker/photo-dedup-center/outbox` | Lesen und Schreiben für Statusmeldungen |
| `/volume1/photo-quarantine` | Lesen und Schreiben für Sicherungskopien |

Die Arbeitsordner müssen außerhalb des Fotoordners liegen. PDC legt Einstellungen und Schlüssel selbst unter `/volume1/docker/pdc-config` und `/volume1/docker/pdc-keys` an. Sind dort bereits Daten vorhanden, kläre zuerst, zu welcher Installation sie gehören.

### 3. PDC einrichten

Erstelle das Docker-Netzwerk einmalig, falls es noch kein eigenes Netzwerk namens `pdc` gibt.

```sh
sudo docker network create --driver bridge pdc
```

Starte den Einrichtungsassistenten im Projektordner.

```sh
sudo python3 -I scripts/einrichten.py
```

Gib den Namen des Dienstkontos ein. Bestätige für diese Anleitung die Adresse `127.0.0.1` mit der Eingabetaste. Gib den vollständigen Pfad zum Testordner an und wähle ein PDC-Passwort mit mindestens 16 Zeichen. Während der Eingabe bleibt das Passwort unsichtbar.

### 4. Docker starten

Führe die Befehle nacheinander aus. Wenn eine Fehlermeldung erscheint, kläre sie vor dem nächsten Schritt.

```sh
sudo docker compose -p pdc config --quiet
sudo docker compose -p pdc up -d --no-build
sudo docker compose -p pdc ps
```

Warte, bis `web` und `scanner` den Status `healthy` anzeigen. Der Schreibdienst und Telegram sind zunächst ausgeschaltet.

### 5. Im Browser anmelden

**Direkt auf dem Server** erreichst du PDC unter `http://127.0.0.1:8096/`.

**Von einem anderen Computer** öffnest du dort ein Terminal oder PowerShell. Ersetze `BENUTZER` und `SERVER` durch deinen SSH-Anmeldenamen und die Adresse des Servers. Lass das Fenster während der Nutzung geöffnet.

```sh
ssh -N -L 127.0.0.1:18096:127.0.0.1:8096 BENUTZER@SERVER
```

Öffne auf diesem Computer `http://127.0.0.1:18096/`. Melde dich mit **admin** und dem zuvor gewählten **PDC-Passwort** an. Wähle in der Übersicht **Exakter Scan** oder **Vollscan / Fortsetzung (ML)**.

Für den Zugriff vom Smartphone oder über das Heimnetz findest du im [Benutzerhandbuch](docs/README.md) Hinweise zu HTTPS. Eine Portfreigabe im Internet ist nicht erforderlich.

## Hilfe und Lizenz

[Benutzerhandbuch](docs/README.md) · [Einstellungen](docs/FELDER.md) · [Import und Quarantäne](docs/STAGING.md) · [Häufige Fragen](docs/QS-FINDINGS.md) · [Installation prüfen](docs/ABNAHME.md)

Der Projektcode steht unter der [BSD-3-Clause-Lizenz](LICENSE). Für Bibliotheken und [Bildmodelle](docs/SOURCES.md) gelten die jeweiligen Lizenzbedingungen.
