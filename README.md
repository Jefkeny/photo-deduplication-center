# Photo Deduplication Center

**Version 1.0.0** · [Programmvergleich](#detaillierter-funktionsvergleich) · [Managed und Staging](#funktionsvergleich-zwischen-managed-und-staging) · [Installation mit Docker](#installation-mit-docker) · [Bedienung](docs/README.md) · [Fotos importieren](docs/STAGING.md)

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

## Weitere Funktionen

- **Regelmäßige Suche.** Du legst die Startzeit fest. PDC merkt sich Ergebnisse und verwendet sie für unveränderte Fotos wieder.
- **Ordnerschutz.** Du kannst bestimmte Ordner schützen und festlegen, wo PDC bevorzugt nach der Version zum Behalten sucht.
- **Lokale Bildanalyse.** Die Fotos werden auf deinem eigenen Gerät ausgewertet. Für die Suche ist kein Cloud-Konto erforderlich.
- **Benachrichtigungen.** Auf Wunsch sendet PDC kurze Statusmeldungen über Telegram. Der Versand ist freiwillig und enthält keine Fotos.

## Detaillierter Funktionsvergleich

Wie unterscheiden sich die Programme bei der Fotosuche und im täglichen Betrieb? **✅** bedeutet dokumentiert, **—** bedeutet in den verlinkten Quellen nicht eindeutig belegt. Zusätze nennen Voraussetzungen oder Einschränkungen.

| Funktion | PDC 1.0.0 | Czkawka | Visual Similarity DIF | Duplicate Photo Cleaner | Duplicate Cleaner Pro | AllDup |
|---|:---:|:---:|:---:|:---:|:---:|:---:|
| Identische Fotos finden | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| Ähnliche Fotos finden | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| Verkleinerte Kopien erkennen | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| Bildausschnitte vergleichen | ✅ Vorschläge | — | ✅ | ✅ Detailauswahl | — | — |
| Bilder mit einem trainierten Modell vergleichen | ✅ | — | — | — | — | — |
| Bildqualität mit einem trainierten Modell bewerten | ✅ | — | — | — | — | — |
| Prüfergebnisse für spätere Suchen speichern | ✅ | ✅ | ✅ | — | ✅ | ✅ |
| Bedienung per Kommandozeile | ✅ Verwaltung | ✅ | ✅ Corporate | — | ✅ | ✅ |
| Regelmäßige Suche nach Zeitplan | ✅ Integriert | Extern | Extern, Corporate | — | Extern | Extern |
| Betrieb mit Docker | ✅ | ✅ Drittanbieter | — | — | — | — |
| Bedienung im Browser | ✅ | ✅ Drittanbieter | — | — | — | — |
| Quarantäne mit Wiederherstellung im Programm | ✅ Staging | — | — | Rückgängig-Funktion | — | — |
| Telegram-Statusmeldungen | ✅ Optional | — | — | — | — | — |
| Öffentlich verfügbarer Quellcode | ✅ | ✅ | — | — | — | — |

**Extern** bedeutet, dass ein separater Aufgabenplaner die Suche per Kommandozeile starten kann. Bei Czkawka ermöglicht ein separates Docker-Projekt den Zugriff auf die Desktop-Oberfläche im Browser. Die Rückgängig-Funktion von Duplicate Photo Cleaner betrifft umkehrbare Aktionen.

Der Vergleich beschreibt verfügbare Funktionen. Wie zuverlässig ein Programm ein bestimmtes Foto findet, hängt unter anderem von der Bearbeitung und den Sucheinstellungen ab. Es wurde kein gemeinsamer Genauigkeitstest durchgeführt.

<details>
<summary>Quellen zum Vergleich</summary>

- PDC – [Bildanalyse](pdc/quality.py), [Zeitplan](pdc/scanner.py), [Kommandozeile](pdc/__main__.py), [Quarantäne](pdc/writer.py) und [Docker-Dienste](docker-compose.yml)
- Czkawka – [Projekt und Quellcode](https://github.com/qarmin/czkawka), [Bildvergleich](https://github.com/qarmin/czkawka/blob/master/instructions/INSTRUCTION_KROKIET.md) und [Docker-Projekt von jlesage](https://github.com/jlesage/docker-czkawka)
- Visual Similarity Duplicate Image Finder – [Bildsuche](https://www.mindgems.com/products/VS-Duplicate-Image-Finder/VSDIF-Tutorials.htm) und [Corporate-Edition und Cache](https://www.mindgems.com/products/VS-Duplicate-Image-Finder/VSDIF-About.htm)
- Duplicate Photo Cleaner – [Bildsuche](https://www.duplicatephotocleaner.com/faq), [Detailvergleich](https://www.duplicatephotocleaner.com/sector-detail-scan) und [Handbuch für Windows](https://www.duplicatephotocleaner.com/files/DPC_User_Manual.pdf#page=55)
- Duplicate Cleaner Pro – [Bildmodus](https://www.duplicatecleaner.com/manual/image_mode__pro_.htm) und [Kommandozeile](https://www.duplicatecleaner.com/manual/command_line_parameters__pro_.htm)
- AllDup – [Bildvergleich](https://alldup.de/de/alldup/dokumentation/suchmethoden/aehnliche-bilder.php), [Prüfsummen-Datenbank](https://alldup.de/de/alldup/dokumentation/pruefsummen-datenbank.php) und [Kommandozeile](https://alldup.de/de/alldup/dokumentation/kommandozeile.php)

</details>

## Funktionsvergleich zwischen Managed und Staging

**Managed** prüft eine bestehende Fotobibliothek. **Staging** sortiert einen getrennten Import, bevor die Fotos in die Bibliothek gelangen. Die Tabelle zeigt beide Betriebsarten mit aktiviertem Schreibdienst (Writer).

| Funktion | Managed mit Writer | Staging mit Writer |
|---|:---:|:---:|
| Exakte Duplikate erkennen | ✅ | ✅ |
| Ähnliche Bilder finden | ✅ | ✅ |
| Bildqualität mit KI bewerten | ✅ | ✅ |
| Sicherungskopie in der Quarantäne erstellen | ✅ | ✅ |
| Dateiinhalt und Sicherung überprüfen | ✅ | ✅ |
| Vorhandene Dateien vor Überschreiben schützen | ✅ | ✅ |
| Aussortiertes Bild aus seinem Quellordner entfernen | ❌ | ✅ |
| Exakte Duplikate automatisch in Quarantäne verschieben | ❌ | ✅ Optional |
| Aus der Quarantäne per Klick wiederherstellen | ❌ | ✅ |
| Geprüfte Fotos nach Bestätigung in die Bibliothek verschieben | ❌ | ✅ Alle oder ausgewählte Ordner |
| Dateien direkt aus der bestehenden Fotobibliothek entfernen | ❌ | ❌ |
| Fotos automatisch endgültig löschen | ❌ | ❌ |
| Durch Quarantäne sofort Speicherplatz auf demselben Laufwerk freigeben | ❌ | ❌ |

**Warum sehe ich in Managed weiterhin beide Fotos?** Der Writer erstellt eine zusätzliche Kopie. Beide Originaldateien bleiben an ihrem Platz. Im [Staging](docs/STAGING.md) verschwindet das aussortierte Bild aus dem Importordner. Die Wiederherstellung gilt für die Quarantäne. Eine abgeschlossene Übergabe in die Bibliothek lässt sich damit nicht rückgängig machen.

Die Automatik ist anfangs ausgeschaltet. Sie gilt nur für geeignete, exakt identische JPEG- oder PNG-Dateien in freigegebenen Importordnern. Ähnliche Bilder prüfst du selbst.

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
