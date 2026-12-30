# Photo Deduplication Center · 2.0.0-rc.4

PDC vergleicht deine Fotobibliotheken auf dem eigenen Server. Einrichtungsdienst und vier laufende Dienste nutzen das gemeinsame Image aus der GitHub Container Registry. **2.0.0-rc.4 ist eine Abnahmeversion.** Starte in einem eigenen Ordner mit Testkopien. Die Freigabe für eine produktive Synology-Photos-Bibliothek steht aus.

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

## Vom Demoordner zur Fotobibliothek

Stoppe und sichere das gesamte Projekt. Übernimm die vollständige [Compose-Vorlage](docker-compose.yaml) und trage in deiner bestehenden `.env` den absoluten Hauptordner mit `MAIN_RO=true` ein. Erstelle die Container im selben Projekt neu. Dein Konto bleibt erhalten, die bisherige Demo und ihr Index bleiben getrennt. Diesen Wechsel kannst du einmal vornehmen. [Anleitung für bestehende Projekte](docs/README.md#von-der-demo-zu-eigenen-ordnern-wechseln)

Bei Startfehlern findest du die Meldungen über die File Station in `data/setup.log`. [Protokolle aller Dienste](docs/README.md#protokolle-ohne-ssh)

## Synology Container Manager · Installation ohne SSH

1. Entpacke die [Projektdateien](https://github.com/Jefkeny/photo-deduplication-center/archive/refs/heads/main.zip) in einen neuen, geschützten Ordner. Wähle die Ebene, in der `docker-compose.yaml` und `demo` liegen. Falls DSM leere Ordner nicht anlegt, bereite die [neun privaten Ordner](docs/README.md#1-projekt-vorbereiten) vor.
2. Speichere `.env.example` als `.env`, sofern diese Datei noch fehlt. Trage unter `WEB_BIND_IP` die lokale NAS-Adresse ein. Prüfe Port und Dienstkonto. Mit `MAIN=./demo/main` bleibt die echte Fotobibliothek getrennt.
3. Erstelle im Container Manager ein Projekt mit der vorhandenen [docker-compose.yaml](docker-compose.yaml). PDC lädt `ghcr.io/jefkeny/photo-deduplication-center:2.0.0-rc.4`. Der Dienst `setup` legt die geschützte Einrichtung an und endet regulär mit Code 0.
4. Öffne in der File Station `config/ui/Einrichtungscode.txt`. Rufe PDC an der gewählten Adresse auf und lege mit dem einmaligen Code dein Konto an. Öffne nur ein Formular und wähle einmal **Einrichtung abschließen**.
5. Nach dem Speichern öffnet sich die Anmeldung. Verwende Benutzername und Passwort. Du kannst dich sofort anmelden. Der erste Fotovergleich läuft im Hintergrund.

[Schritt für Schritt, eigene Testordner und Fehlerhilfe](docs/README.md) · [Prüfung der Veröffentlichung](docs/REGISTRY.md)

Für die automatische Ersteinrichtung brauchst du weder ein Host-Skript noch eine lokale Python-Installation. Die Vorlage unterstützt Main und einen optionalen Importordner. Die [optionale Installation mit Host-Skript](docs/HOST.md) unterstützt mehrere Eingänge und den Aufgabenplaner. Die Verfahren haben verschiedene Ordnerstrukturen. Für eine neue Abnahme die bisherigen Daten getrennt sichern.

## Unterlagen

- [Installation, Einstellungen, Moduswechsel und Fehlerhilfe](docs/README.md)
- [Dateisicherheit, Sonderfälle und Wiederherstellung](docs/SICHERHEIT.md)
- [Technische Prüfung und Messwerte](docs/PRUEFUNG.md)
- [Manuelle Abnahme mit Testkopien](docs/ABNAHME.md)
- [Quellen der Modelle](docs/SOURCES.md) und [früherer Produktvergleich für 1.0.1](docs/VERGLEICH-1.0.1.md)
- [Lizenz des PDC-Codes](LICENSE) und [Hinweise zu Abhängigkeiten, Nutzungsrechten und Haftung](docs/LIZENZEN.md)
