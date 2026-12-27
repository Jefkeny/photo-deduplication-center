# Photo Deduplication Center

**Version 1.0.1** · [Programmvergleich](#detaillierter-funktionsvergleich) · [Managed und Staging](#funktionsvergleich-zwischen-managed-und-staging) · [Installation mit Docker](#installation-mit-docker) · [Bedienung](docs/README.md) · [Fotos importieren](docs/STAGING.md) · [Lizenzen und Haftung](#lizenzen)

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

| Funktion | PDC 1.0.1 | Czkawka | Visual Similarity DIF | Duplicate Photo Cleaner | Duplicate Cleaner Pro | AllDup |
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

Bitte lies vor der Einrichtung die [Hinweise zu Lizenzen, Eigenverantwortung und Haftung](#lizenzen).

Diese Anleitung startet PDC im Lesemodus. Probiere den ersten Scan mit einem Ordner voller Testkopien aus. Bewahre eine getrennte Sicherung deiner Fotos auf.

**Für Staging** gibt es eine [eigene Einrichtung mit Startprüfung](docs/STAGING.md#schnellstart-für-einen-getrennten-test). Lass das Managed-Projekt unverändert. Staging braucht eine eigene Datenbank, eigene Zugangsdaten und einen isolierten Importordner. Der Writer startet separat.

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

## Hilfe

[Benutzerhandbuch](docs/README.md) · [Einstellungen](docs/FELDER.md) · [Import und Quarantäne](docs/STAGING.md) · [Häufige Fragen](docs/QS-FINDINGS.md) · [Installation prüfen](docs/ABNAHME.md)

## Lizenzen

Für den eigenen Quellcode von Photo Deduplication Center (PDC) gilt die [BSD-3-Clause-Lizenz](LICENSE). Sie erlaubt unter ihren Bedingungen die private und kommerzielle Nutzung, die Änderung und die Weitergabe. Für Bibliotheken, Bildmodelle und die Bestandteile des Docker-Images gelten jeweils eigene Lizenzen.

### Nutzung und Eigenverantwortung

Du entscheidest eigenverantwortlich über Installation, Konfiguration, Zugriffsrechte, Automatik und Dateiaktionen. Stelle sicher, dass du die ausgewählten Fotos verarbeiten darfst.

**Sichere deine Fotos unabhängig von PDC und teste die Wiederherstellung.** Probiere die Funktionen zuerst mit Kopien aus. PDC kann unterschiedliche Aufnahmen verwechseln und Duplikate übersehen. Prüfe deshalb Vorschläge und Ordner, bevor du Bilder verschiebst oder automatische Aktionen freigibst. Die Quarantäne ersetzt keine Datensicherung.

### Offene Lizenzfragen

**Prüfe selbst, welche Rechte du für deine Nutzung, Änderungen oder Weitergabe benötigst.** Kläre offene Fragen vorab mit den Rechteinhabern oder durch fachkundige Rechtsberatung. Verzichte im Zweifel auf die betroffene Nutzung oder Weitergabe, bis die Rechte geklärt sind. Diese Hinweise entbinden niemanden von eigenen gesetzlichen oder lizenzrechtlichen Pflichten.

- **Lokaler Betrieb.** Allein das Ausführen einer [GPLv2-Komponente](https://opensource.org/license/gpl-2-0) verpflichtet dich nicht, eigenen Quellcode zu veröffentlichen. Bei HEIC/HEVC können je nach Land und Einsatz zusätzlich [Patentrechte](https://www.x265.org/) zu prüfen sein.
- **HEIC-Unterstützung.** Der [Docker-Build](Dockerfile) verwendet das Binärpaket von `pillow-heif`. Der Anbieter nennt dafür [GPLv2](https://github.com/bigcat88/pillow_heif/blob/master/LICENSES_bundled.txt), für den Python-Quellcode BSD-3-Clause. Ob die Lizenzen aller kombinierten Bestandteile eine Weitergabe des fertigen Images in der jeweiligen Form erlauben, ist nicht abschließend geklärt.
- **Weitergabe, auch kostenlos.** Prüfe die Lizenzen aller enthaltenen Komponenten. Je nach Lizenz und Art der Einbindung musst du zum Beispiel den zugehörigen Quellcode bereitstellen oder den Austausch von Bibliotheken ermöglichen. Siehe [GPLv2, Abschnitt 3](https://opensource.org/license/gpl-2-0) und [LGPLv3, Abschnitt 4](https://opensource.org/license/lgpl-3-0).

Bei Weitergabe des PDC-Quellcodes müssen Urhebervermerk, Lizenzbedingungen und Haftungsausschluss erhalten bleiben. Bei Weitergabe in Binärform gehören sie in die Dokumentation oder sonstige mitgelieferte Materialien. **Das Dockerfile kopiert die [PDC-Lizenz](LICENSE) nicht automatisch ins Image.** Die Namen der Rechteinhaber und Mitwirkenden dürfen nur mit deren vorheriger ausdrücklicher schriftlicher Erlaubnis zur Empfehlung oder Bewerbung abgeleiteter Produkte verwendet werden.

### Lizenzübersicht für PDC 1.0.1

| Bestandteil | Lizenzangaben und Hinweise |
|---|---|
| [PDC-Quellcode](LICENSE) | BSD-3-Clause |
| [Python 3.12](https://docs.python.org/3.12/license.html) und [Docker-Basisimage](Dockerfile) | Python Software Foundation License 2.0 und weitere Python-Lizenzhinweise. Für die Debian-Pakete gelten jeweils eigene Bedingungen. |
| [NumPy 2.3.5](https://pypi.org/project/numpy/2.3.5/) | BSD-3-Clause. Das Binärpaket enthält weitere Lizenzhinweise, unter anderem für OpenBLAS und Laufzeitbibliotheken. |
| [opencv-contrib-python-headless 4.14.0.94](https://pypi.org/project/opencv-contrib-python-headless/4.14.0.94/) | [OpenCV](https://opencv.org/license/) unter Apache-2.0, Paketierung unter MIT. Für das enthaltene FFmpeg nennt das Paket LGPLv2.1. |
| [Pillow 13.0.0](https://pypi.org/project/pillow/13.0.0/) | MIT-CMU |
| [pillow-heif 1.9.0](https://pypi.org/project/pillow-heif/1.9.0/) | Quellcode unter BSD-3-Clause. Binärpaket laut Anbieter unter GPLv2. |
| [libheif 1.23.7, libde265 1.1.3 und x265 4.3](https://github.com/bigcat88/pillow_heif/blob/master/LICENSES_bundled.txt) | libheif und libde265 unter LGPLv3, x265 unter GPLv2. Quelle im Linux-Paket von pillow-heif 1.9.0 ist `LICENSES_bundled.txt`. |
| [Gunicorn 27.0.1](https://pypi.org/project/gunicorn/27.0.1/) | MIT |
| [cryptography 51.0.1](https://pypi.org/project/cryptography/51.0.1/) | Wahlweise Apache-2.0 oder BSD-3-Clause |
| [cffi 2.1.1](https://pypi.org/project/cffi/2.1.1/) | MIT-0 |
| [pycparser 3.12](https://pypi.org/project/pycparser/3.12/) | BSD-3-Clause |
| [MobileNetV2-12](https://huggingface.co/onnxmodelzoo/mobilenetv2-12) | [Apache-2.0](models/LICENSE) laut ONNX Model Zoo |
| [BRISQUE-Modell und Skalierungsdaten](docs/SOURCES.md) | Aus OpenCV Contrib 4.11.0 unter Apache-2.0. Beachte auch die [Hinweise der University of Texas at Austin](models/NOTICE) zur Referenzimplementierung und zur Quellenangabe bei Forschungspublikationen. |

Die Tabelle umfasst die [direkten Python-Abhängigkeiten](requirements.txt) und ausgewählte weitere Bestandteile. Maßgeblich sind die Lizenztexte der tatsächlich verwendeten Versionen. Die Übersicht deckt nicht sämtliche Bestandteile eines gebauten Images ab. Sie enthält keine Zusicherung, dass für deinen Einsatz alle Rechte vorliegen.

### Gewährleistung und Haftung

PDC wird im vorliegenden Zustand bereitgestellt. Die Rechteinhaber und Mitwirkenden garantieren weder einen fehlerfreien Betrieb noch bestimmte Erkennungsquoten, die Eignung für einen bestimmten Zweck oder den Schutz vor Datenverlust. Für Schäden, die du ausschließlich selbst verursachst, etwa durch eine falsche Ordnerauswahl oder eigene Änderungen, übernehmen sie keine Haftung. Die nachstehenden Ausnahmen bleiben auch hierbei unberührt.

Der [Haftungsausschluss der BSD-Lizenz](LICENSE) gilt im Rahmen des anwendbaren Rechts. Für die Rechteinhaber und Mitwirkenden gilt bei Anwendung deutschen Rechts Folgendes.

- **Unberührt bleibt die Haftung** für Vorsatz und grobe Fahrlässigkeit, für Schäden aus der Verletzung von Leben, Körper oder Gesundheit, bei arglistigem Verschweigen eines Mangels und im Umfang einer übernommenen Garantie. Zwingende gesetzliche Ansprüche, insbesondere aus dem Produkthaftungsrecht und dem Verbraucherschutz, bleiben bestehen.
- In den übrigen Fällen haften die Rechteinhaber und Mitwirkenden **bei einfacher Fahrlässigkeit** nur, wenn sie eine wesentliche Vertragspflicht verletzen. Wesentlich ist eine Pflicht, deren Erfüllung den Vertrag erst durchführbar macht und auf deren Einhaltung die andere Vertragspartei regelmäßig vertrauen darf. Bei einfacher Fahrlässigkeit ist die Haftung für die Verletzung einer solchen Pflicht auf den bei Vertragsschluss vorhersehbaren, vertragstypischen Schaden begrenzt.
- Diese Regeln erfassen auch das Verhalten gesetzlicher Vertreter und Erfüllungsgehilfen. Sie gelten ebenso für Datenverlust, Wiederherstellungskosten und Betriebsunterbrechungen.

Die Hinweise ändern die Lizenztexte nicht und begründen keine zusätzlichen Haftungsansprüche. Gesetzliche Haftungserleichterungen bleiben unberührt.
