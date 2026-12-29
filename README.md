# Photo Deduplication Center · 2.0.0-rc.1

PDC vergleicht deine Fotobibliotheken auf dem eigenen Server. Alle vier Dienste nutzen das gemeinsame Image aus der GitHub Container Registry. **2.0.0-rc.1 ist eine Abnahmeversion.** Starte in einem eigenen Ordner mit Testkopien. Die Freigabe für eine produktive Synology-Photos-Bibliothek steht aus.

[Image und Download prüfen](docs/REGISTRY.md) · [GitHub Actions](https://github.com/Jefkeny/photo-deduplication-center/actions/workflows/publish.yml) · [GitHub Packages](https://github.com/users/Jefkeny/packages/container/package/photo-deduplication-center)

[Installation in kleinen Schritten](docs/README.md) · [Testplan](docs/ABNAHME.md) · [Prüfnachweis](docs/PRUEFUNG.md) · [Grenzen und Risiken](docs/SICHERHEIT.md)

## Was PDC macht

PDC vergleicht alle eingebundenen Bibliotheken lokal. Die Übersicht zeigt identische und visuell ähnliche Aufnahmen. Klicke ein Bild an, um beide Varianten auf dem Computer nebeneinander oder auf einem schmalen Bildschirm untereinander zu sehen. Grün kennzeichnet die Empfehlung zum Behalten, Rot die zu prüfende Alternative. Für unklare Begleitdateien oder reine Motivähnlichkeit gibt es keine farbige Vorauswahl.

| Funktion | Main · Manuell | Secondary, falls vorhanden | Main · Automatisch |
|---|---|---|---|
| Gemeinsamer Vergleich, auch zwischen Ordnern | ✅ | ✅ | ✅ |
| Bestehende Dateien nur lesen | ✅ | Je Quelle wählbar | Web und Scanner bleiben nur lesend |
| Identische Kopie von Main automatisch aussortieren | — | ✅ Standard je freigegebener Quelle | Die Main-Referenz bleibt |
| Bei Duplikaten innerhalb der Quelle das Original festlegen | Nur ansehen | ✅ | ✅ |
| In Quarantäne verschieben | — | ✅ | ✅ Nach Originalwahl |
| Manuell bestätigte Übernahme aus Secondary | Nur neue Dateien im eigenen Ziel | ✅ | ✅ |
| Rückgabe aus Quarantäne an die Quelle | — | ✅ | ✅ |

**Manuell ist der Startzustand von Main.** Die Einstellung bezieht sich auf Main. Mit einer aktivierten Secondary-Automatik kann der Writer bereits jetzt exakte Kopien aus Secondary verschieben. Deaktiviere das jeweilige Häkchen bei der Einrichtung, wenn du zunächst ausschließlich vergleichen willst. Für eine erste rein lesende Prüfung reicht Main allein.

Zu einer Aufnahme gehörende Dateien werden gemeinsam behandelt. Neben JPEG und PNG kann PDC unter anderem lesbare HEIC-Bilder vergleichen. Für Kamera-RAW und Videos gibt es einen Dateivergleich. Die [Formatgrenzen](docs/SICHERHEIT.md) sind für Live Photos und externe Kataloge besonders wichtig.

## Installation mit Docker

Die [Compose-Datei](docker-compose.yaml) verwendet `ghcr.io/jefkeny/photo-deduplication-center:2.0.0-rc.1`. Auf dem Docker-Host ist kein lokaler Build nötig. Der [Veröffentlichungslauf](https://github.com/Jefkeny/photo-deduplication-center/actions/runs/52536958208) hat die Container für Linux AMD64 und ARM64 gestartet und den [Download ohne Anmeldung](docs/REGISTRY.md) geprüft.

1. Entpacke das [Projekt als ZIP](https://github.com/Jefkeny/photo-deduplication-center/archive/refs/heads/main.zip) in ein neues Verzeichnis. Lege daneben die Fototestordner an.
2. Kopiere `.env.example` einmalig nach `.env`. Prüfe Dienstkonto, LAN-Adresse, freien Port und die Fotopfade. Ändere weder `EPOCH` noch `MAIN_RO` von Hand.
3. Befolge die [Anleitung für Synology und Linux](docs/README.md). Der erste Start erfolgt im Projektordner mit `sudo python3 -I scripts/host.py setup`. Der Assistent lädt das Image, erstellt geschützte Schlüssel und Ordner und startet das Projekt.
4. Öffne PDC im Browser. Gib den einmaligen Einrichtungscode ein. Lege dein Konto an und prüfe die Bibliotheken. Für Telegram sind beide Angaben freiwillig.

Nur eine `.env` und eine `docker-compose.yaml` gehören zum Projekt. Die tatsächlich benötigten Einbindungen werden daraus erzeugt. Eine zusätzliche Staging-Datei, ein zweites Projekt und ein separater Outbox-Pfad entfallen. Für den Wechsel der Rechte von Main bleibt ein Host-Schritt erforderlich. Diesen kann der DSM-Aufgabenplaner übernehmen.

Für eine vorhandene RC-Installation beachte den [Umstieg vom lokalen Image](docs/REGISTRY.md).

## Unterlagen

- [Installation, Einstellungen, Moduswechsel und Fehlerhilfe](docs/README.md)
- [Dateisicherheit, Sonderfälle und Wiederherstellung](docs/SICHERHEIT.md)
- [Technische Prüfung und Messwerte](docs/PRUEFUNG.md)
- [Manuelle Abnahme mit Testkopien](docs/ABNAHME.md)
- [Quellen der Modelle](docs/SOURCES.md) und [früherer Produktvergleich für 1.0.1](docs/VERGLEICH-1.0.1.md)
- [Lizenz des PDC-Codes](LICENSE) und [Hinweise zu Abhängigkeiten, Nutzungsrechten und Haftung](docs/LIZENZEN.md)
