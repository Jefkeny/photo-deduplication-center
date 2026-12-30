# Optionale Installation mit einem Host-Skript

Für die [Installation im Container Manager ohne SSH](README.md) brauchst du diese Anleitung nicht. Die folgenden Schritte betreffen eine getrennte Installation für mehrere Secondary-Quellen oder Aufgabenplaner. Beide Verfahren verwenden verschiedene Einbindungen und Steuerdateien. Niemals beide Verfahren auf denselben Projektordner anwenden. Das Host-Skript ersetzt die Compose-Vorlage.

[Image, Download und Umstellung der bisherigen RC-Installation](REGISTRY.md)

## 1. Testbereich vorbereiten

**Nimm leere Ordner und entbehrliche Kopien.** Verwende weder die Originalbibliothek noch die bisherige PDC-Datenbank, Konfiguration, Schlüssel oder Quarantäne. Die Abnahmeversion erstellt einen eigenen Index und übernimmt keine früheren Schutzentscheidungen. Die frühere Installation kann getrennt bestehen bleiben. Beide Installationen dürfen keine gemeinsamen Schreibziele haben.

Vorausgesetzt sind Linux, ein laufender Docker-Dienst mit `docker compose` V2, ein Dienstkonto ohne Root-Rechte, Python ab 3.8 auf dem Host und genug freier Speicher für das Image, die Datenbank und Kopien. Auf Synology zuerst Container Manager installieren bzw. starten. Bei Proxmox ist eine eigene Linux-VM mit lokalem Docker der vorgesehene Testweg. Direktbetrieb in LXC, Windows, macOS und entfernte Docker-Daemons wurden nicht abgenommen.

Diese Ordner sind Beispiele für File Station. Die ersten vier Ordner legst du selbst an. Kopiere zunächst wenige Testbilder hinein. Der fünfte Ordner entsteht beim Entpacken.

| Ordner | Zweck und Rechte für das Dienstkonto |
|---|---|
| `/volume1/docker/pdc-test/main` | Pflicht. Vorhandene Bibliothek lesen und Unterordner öffnen |
| `/volume1/docker/pdc-test/secondary` | Optional. Isolierter Import. Für Verschiebungen lesen, anlegen, umbenennen und entfernen |
| `/volume1/docker/pdc-test/quarantaene` | Eigener, leerer Ordner außerhalb aller Bibliotheken. Für Quarantäne und Rückgabe lesen und schreiben |
| `/volume1/docker/pdc-test/main/pdc_reviewed` | Eigener Zielordner innerhalb von Main. Für die bestätigte Übernahme lesen und schreiben |
| `/volume1/docker/pdc-2.0.0-rc.4` | Neuer Projektordner mit `docker-compose.yaml`, `scripts/host.py` und `scripts/host.env.example` |

Für Main allein können alle drei optionalen Pfade leer bleiben. Bei Secondary verlangt der Assistent beide Ziele. Willst du nur Main im Automatikmodus testen, musst du eine Quarantäne angeben. Der Host benötigt zusätzlich Schreibrechte des Dienstkontos in den betroffenen Main-Unterordnern. Docker kann fehlende DSM-Rechte nicht erteilen.

Kein Projektordner darf unter einem Medienpfad liegen oder umgekehrt. Nur `TARGET` liegt innerhalb von `MAIN`. Keine Symlinks, versteckten Systempfade oder verschachtelten Dateisysteme verwenden. Nutze für die erste Prüfung ein lokales Laufwerk mit POSIX-Rechten. Vermeide gleichzeitige Uploads, Synchronisation und fremde Schreibzugriffe.

## 2. Die eine .env bearbeiten

Entpacke das ZIP vollständig. Schalte bei Bedarf die Anzeige versteckter Dateien ein. Kopiere `scripts/host.env.example` einmalig nach `.env`. Bewahre eine bestehende `.env` auf. Öffne `.env` mit einem Texteditor. Speichere als UTF-8. Die folgenden Werte sind ein Ausschnitt. Die restlichen Zeilen in der Vorlage belassen.

```dotenv
PUID=1026
PGID=100
WEB_BIND_IP=192.168.1.50
WEB_PORT=8097
PDC_NETWORK=bridge
MAIN=/volume1/docker/pdc-test/main
SECONDARY_1=/volume1/docker/pdc-test/secondary
QUARANTINE=/volume1/docker/pdc-test/quarantaene
TARGET=/volume1/docker/pdc-test/main/pdc_reviewed
PID_LIMIT=0
```

| Feld | So wählst du den Wert |
|---|---|
| `PUID`, `PGID` | `id DEIN_DIENSTKONTO` zeigt die Zahlen nach uid und gid. Das Beispiel ist keine Vorgabe. Rechte an jedem Pfad prüfen, auch bei DSM-ACLs. |
| `WEB_BIND_IP` | Feste lokale IPv4 des Docker-Hosts im eigenen LAN. Die Vorlage `127.0.0.1` ist nur lokal oder über einen Tunnel erreichbar. Keine öffentliche Adresse verwenden. |
| `WEB_PORT` | Freier Port. Die Vorlage verwendet 8096. Wähle beispielsweise 8097, falls 8096 bereits belegt ist. |
| `PDC_NETWORK` | `bridge` ist voreingestellt. Ein vorhandenes eigenes Docker-Bridge-Netz wie `pdc` ist möglich. Der Assistent kontrolliert den Treiber. |
| `FORWARDED_ALLOW_IPS` | Die IP des vertrauenswürdigen Reverse Proxys aus Sicht des Webcontainers. Ohne Proxy bei `127.0.0.1` belassen. |
| `HTTPS_REQUIRED` | Erst nach Einrichtung eines HTTPS-Proxys auf `true` stellen. Der Proxy muss Host einschließlich Port und das externe Protokoll richtig weiterreichen. PDC selbst hört intern auf HTTP-Port 8080. |
| `MAIN` | Vollständiger Pfad zur Pflichtbibliothek. Main startet immer im Modus Manuell. |
| `SECONDARY_1` | Optionaler Eingang. Weitere Pfade mit `SECONDARY_2`, `SECONDARY_3` usw. ergänzen. Die Nummer ist Bestandteil der dauerhaften Zuordnung. |
| `QUARANTINE` | Gemeinsames separates Rückgabeziel. PDC unterteilt nach Quelle und bisherigem Unterordner. |
| `TARGET` | Eigener Unterordner von Main für die manuelle Übernahme. Verwende nie Main selbst. |
| `SCAN_RAM` | Speichergrenze des Scanners. Die Vorlage verwendet 4g. Web, Writer und Benachrichtigungsdienst haben jeweils eine eigene Grenze von 1g. Das sind Obergrenzen. |
| `PID_LIMIT` | 96 oder 0. Bei der bekannten DSM-Warnung über fehlende PID-Unterstützung direkt 0 wählen. Meldet Docker fehlende Unterstützung, lässt der Assistent die Vorgabe weg. Keine NanoCPU- oder CFS-Vorgabe. |
| `MAIN_RO`, `EPOCH` | Der Host verwaltet den Schreibschutz und die Kennung der aktuellen Freigabe. Diese Werte nicht selbst ändern. |

Zusätzliche Bibliotheks-IDs, Telegram-Zugangsdaten, Anmeldepasswort, `OUTBOX_DIR`, `COMPOSE_PROFILES`, `WRITE_ENABLED` und `STAGING_ACK` gehören nicht in diese Datei. Die Kennungen `main`, `s1`, `s2` entstehen aus den Quellfeldern. Der Assistent speichert die geprüften Werte in derselben Datei mit einfachen Anführungszeichen. Die ursprünglichen Kommentare werden dabei ersetzt.

## 3. Erststart auf dem Host

Öffne eine SSH-Sitzung oder ein Terminal auf dem Docker-Host. Prüfe den Ordner. **Führe die Eigentümerbefehle nur in dem neuen, frisch entpackten Paket aus.** Der Pfad darf auch in den übergeordneten Verzeichnissen von keinem nicht vertrauenswürdigen Nutzer ausgetauscht werden. Das gilt besonders für eine spätere Root-Aufgabe.

```bash
cd /volume1/docker/pdc-2.0.0-rc.4
pwd
ls -la
python3 --version
sudo docker compose version
sha256sum -c SHA256SUMS
```

Die Prüfsummen gelten für die Dateien des unveränderten Archivs. Deine eigene `.env` ist davon ausgenommen. Wenn `sha256sum` auf dem Host fehlt, kannst du die Prüfung in einer separaten Linux-Umgebung durchführen.

```bash
sudo chown root:root . scripts scripts/host.py
sudo chmod go-w . scripts scripts/host.py
sudo python3 -I scripts/host.py setup
```

1. Kontrolliere die vier abgefragten Pfade. Mit Enter übernimmst du den jeweiligen Wert aus der `.env`. Für einen reinen Main-Test bleiben die anderen Werte leer.
2. Der Assistent lädt das Image aus der GitHub Container Registry. Bei einem Fehler bleiben die bisherigen Container unverändert. Prüfe die [Download-Hinweise](REGISTRY.md). Die Image-Version steht fest in der Compose-Datei.
3. **Notiere den Einrichtungscode direkt aus dem Terminal.** Der Code wird nur als Prüfsumme gespeichert. Bewahre ihn bis zur ersten Anmeldung geschützt auf. Alle Modelle und Laufzeitabhängigkeiten sind im Image enthalten.
4. Der Assistent erzeugt ein eigenes Projekt mit dem Namen `pdc2-` und einer zufälligen Endung. Damit sind die Container von früheren Projekten getrennt. Er startet Web, Scanner, Writer und Notify. Öffne in DSM die Ansicht **Container** und kontrolliere die Protokolle. Ein zusätzliches gleichnamiges Projekt im Container Manager ist unnötig.
5. Prüfe bei Bedarf den Status im selben Projektordner.

```bash
sudo python3 -I scripts/host.py status
```

Die Daten liegen nach der Einrichtung in `data`, `config`, `keys` und `outbox` direkt beim Projekt. Die automatisch erzeugte Compose-Datei enthält die Einbindungen für genau diese Installation. Starte die Vorlage vor der Einrichtung nicht über den DSM-Import. Der Host-Assistent übergibt den Projektnamen und die einzige Umgebungsdatei ausdrücklich. Ohne diese Angaben könnte ein zweites Projekt entstehen.

## 4. Im Browser einrichten

Öffne die Adresse aus deiner IP und deinem Port, im Beispiel `http://192.168.1.50:8097`. HTTP schützt Zugangsdaten nicht gegen Mitlesen. Für echte Zugangsdaten nutze einen eingerichteten HTTPS-Zugang oder einen geschützten Tunnel. Gib den Port im Router nicht frei. Beschränke ihn mit der Firewall auf berechtigte Geräte. Bei lokalem Standardzugriff lässt sich auf dem PC zum Beispiel ein Tunnel mit `ssh -L 8097:127.0.0.1:8096 BENUTZER@NAS-IP` öffnen. Im Browser auf diesem PC gilt dann `http://127.0.0.1:8097`.

1. Gib den Einrichtungscode ein. Wähle Namen und ein eigenes Passwort mit mindestens 16 Zeichen.
2. Kontrolliere die Pfade und die unabhängige Sicherung. **Main beginnt immer Manuell.** Bei normalen Secondary-Quellen ist die automatische Quarantäne exakter Main-Kopien vorausgewählt. Entferne das Häkchen für reine Sichtprüfung. Wähle bei extern verwalteten Quellen zusätzlich den Leseschutz.
3. Telegram ist freiwillig. Lasse beide Felder leer oder trage Chat-ID und Bot-Token zusammen ein. Der Erstassistent aktiviert bei vollständigen Angaben die vier Ereignisarten. Ändere sie später unter Einstellungen. Notify erhält keine Fotos und keine Indexdatenbank. PDC verschickt nur Ereignisart und Anzahl.
4. Schließe die Einrichtung ab und melde dich mit deinem PDC-Konto an. Verwende dafür weder das DSM-Passwort noch den Einrichtungscode.
5. Unter **Übersicht** siehst du den Fortschritt. Klicke auf **Aktualisieren**. Die Voreinstellung ist täglich um 02 Uhr Berliner Zeit, mit 60 Minuten Schutzfrist seit der letzten Dateiänderung. Ändere Zeitplan, Simulation, GB-Grenze, Zoom und weitere Regeln in **Einstellungen**. Änderungen verlangen das aktuelle Passwort.

## 5. Main bei Bedarf freigeben

**Für Secondary ist kein Wechsel von Main erforderlich.** Die bestehende Main-Bibliothek bleibt im manuellen Modus für PDC schreibgeschützt. Der speziell eingebundene Zielordner nimmt ausschließlich bestätigte Übernahmen an.

Für den Test der Main-Quarantäne zuerst den vollständigen Abgleich abwarten. Unter **Einstellungen → Betriebsart von Main** Automatisch auswählen, Warnung lesen, Passwort eingeben, Sicherung bestätigen und `AUF EIGENE GEFAHR` eingeben. Ein automatischer Moduswechsel kann Fotos verschieben und die Zuordnung in Foto-Apps beeinträchtigen. Für den Rückweg Manuell wählen und das Passwort bestätigen. Die Anwendung sperrt neue Dateiaktionen bei der Anforderung.

**Variante A · DSM-Aufgabenplaner.** Erstelle in der Systemsteuerung unter Aufgabenplaner eine geplante Aufgabe mit benutzerdefiniertem Skript. Wähle root, zum Beispiel alle fünf Minuten. Prüfe und schütze den absoluten Programmpfad vor fremden Änderungen. Diese eine Zeile gehört ins Aufgabenfeld.

```bash
/bin/python3 -I /volume1/docker/pdc-2.0.0-rc.4/scripts/host.py scheduled
```

Ohne Auftrag beendet sich das Skript direkt. Es überprüft Signatur und Gültigkeit. Ein Wechselauftrag gilt 30 Minuten. Bei Erfolg erstellt Docker nur den Writer neu. Erst mit bestätigtem Modus und vollständigem Neuabgleich sind Dateiaktionen wieder möglich. Unter Linux kann dieselbe Zeile über einen passenden Systemzeitplan laufen. Keine Aufgabe aus einem durch andere Nutzer austauschbaren Verzeichnis ausführen.

**Variante B · Einmal manuell anwenden.** Im Projektordner läuft der gleiche Wechsel mit dem folgenden Befehl.

```bash
sudo python3 -I scripts/host.py apply
```

Der Webcontainer erhält keinen Zugriff auf den Docker-Socket. Ein bloßer Container-Neustart ändert die Mount-Rechte nicht. Bleibt ein Auftrag ausstehend, kontrolliere die Ausgabe von `apply`. Bei abgelaufenem Wechsel zuerst Manuell anfordern und anwenden. Danach erneut abgleichen und bei Bedarf neu freigeben.

## 6. Später einen Eingang ergänzen

Unter **Einstellungen** kannst du die aktuellen Startwerte ansehen und eine Pfadliste vorbereiten. Diese enthält nur Pfadfelder. Prüfe sie auf dem Host und übertrage die gewünschten Änderungen in die bestehende `.env`. Keine zweite Umgebungsdatei anlegen. Pausiere PDC vorher, warte auf einen abgeschlossenen Writer-Auftrag und sichere die gesamte Installation konsistent. Die bestehenden Quellen und die bisherige Quarantäne müssen ihre tatsächliche Ordneridentität behalten.

```bash
sudo python3 -I scripts/host.py reconfigure
```

Der Host prüft die Pfade und lädt zunächst das Image. Danach stoppt er die Container dieses Projekts, erstellt die Einbindungen und startet die Container wieder. Das kann bei Fehlern eine Betriebsunterbrechung verursachen. Main beginnt wieder Manuell. Die Automatik für einen später ergänzten Eingang aktivierst du bewusst in den Einstellungen. Vorhandene Quellnummern dürfen nicht für eine andere Bibliothek wiederverwendet werden.

## 7. Fehlerhilfe

| Beobachtung | Nächster Schritt |
|---|---|
| Port belegt oder IP nicht erreichbar | Freie Portnummer und die exakte IPv4 des Docker-Hosts prüfen. Bei Parallelbetrieb einen anderen Port wählen. |
| Keine Loginmaske | Prüfe zuerst Web-Port und Web-Protokoll. Bei einer Neuinstallation erscheint zuerst die Codeabfrage. Cookies müssen erlaubt sein. Hinter einem Proxy müssen Host, Schema und vertrauenswürdige Proxy-Adresse zusammenpassen. |
| Einrichtungscode verloren | Bei noch leerer Testinstallation in einem neuen Ordner mit freiem Port neu einrichten. Bereits eingerichtete Zugangsdaten lassen sich nicht im Klartext auslesen. Sichere Konto- und Schlüsseldaten gemeinsam mit dem Index. |
| UID, Besitzer, Rechte oder ACL fehlerhaft | Prüfe die Zahlen und die Rechte durch alle Elternpfade. Die privaten Laufzeitordner verlangen 700. Keine pauschale Freigabe mit 777. |
| `OUTBOX_DIR` fehlt oder `STAGING_ACK` verlangt | Es wird eine ältere Projektdatei eingelesen. Arbeite im frisch entpackten Ordner und starte über `scripts/host.py`. |
| Docker kennt kein PID-Limit | `PID_LIMIT=0` einstellen. Bei bestehender Abnahmeinstallation kontrolliert neu konfigurieren. Die generierte YAML enthält dann kein PID-Limit. |
| Fehler beim Image-Download | Prüfe `sudo docker pull ghcr.io/jefkeny/photo-deduplication-center:2.0.0-rc.4` und die [Hinweise zu GitHub Packages](REGISTRY.md). |
| Keine Verschiebung | Prüfe Schutzfrist, Simulation, Sperren, Modus, Ordnerrechte, vollständigen Abgleich und offene Vergleiche. Bei zwei Kopien nur innerhalb derselben Bibliothek musst du zuerst das Original wählen. |
| Technischer Stopp oder unvollständiges Journal | Folge [Sicherheitsstopp](SICHERHEIT.md). Keine geratenen Reparaturen an Datenbank oder Quarantäne. |

Weitere Prüfungen im Projektordner sind `sudo python3 -I scripts/host.py check` für die gerenderte Compose-Datei und `sudo python3 -I scripts/host.py status` für den Laufzustand. Ein geplantes Stoppen erfolgt über die zum angezeigten Projekt gehörenden Container in DSM. Zum Rückbau erst die geplante Aufgabe deaktivieren und die neuen Container stoppen. Index, Schlüssel, Quarantäne und übernommene Dateien aufbewahren. Die alte Installation benötigt keine Änderung.
