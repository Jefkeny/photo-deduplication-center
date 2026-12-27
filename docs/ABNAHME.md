# PDC 1.0.1 · Checkliste für die Installation

Die [lokalen Prüfergebnisse](TESTSTATUS.txt) betreffen den Quellcode und die Docker-Konfiguration. Die Felder in diesem Protokoll bleiben bis zum Test auf dem Zielsystem offen. Testkopien verwenden. Keine Originale umbenennen, löschen oder an externe Dienste übermitteln.

## A. Zielsystem und Ausgangslage

| Merkmal | Einzutragen |
|---|---|
| Datum, Prüfer, Modell, CPU und tatsächlich eingebauter RAM | |
| Betriebssystem, Fotoverwaltung und Docker-Umgebung | |
| `sudo docker version` und `sudo docker compose version` | |
| CPU-Architektur aus `uname -m`, Dateisystem und freier Platz | |
| Foto-Testpfad, Benutzer, UID/GID, ACLs und Mounts ohne Geheimnisse | |
| Getesteter Tag und lokale Image-ID aus `sudo docker image inspect --format '{{.Id}}' photo-dedup-center:1.0.1` | |
| Letzte verifizierte Sicherung und Wiederanlaufweg | |

Status je Zeile mit PASS, PARTIAL, FAIL oder UNVERIFIED und Beleg festhalten. Ein fehlender Lauf ist UNVERIFIED. Vor den Tests einen geschützten Referenzbestand mit Prüfsummen, Dateigrößen und erforderlichen Berechtigungen außerhalb der Testinstanz ablegen.

## A.1 Einstellungen und Zugangsdaten

Anmeldung und sensible Eingaben ausschließlich über eine geprüfte Verbindung. Keine Bildschirmfotos oder Protokolle mit echten Kennwörtern weitergeben.

| Prüfung | Erwartung | Status / Beleg |
|---|---|---|
| Erstanmeldung | Das bei der Einrichtung gewählte Passwort funktioniert. Die Startdatei und Container-Umgebung enthalten keine Geheimnisse. | |
| Private Dateien | Dienstkonto ist Eigentümer. Ordner 700, Dateien 600. Zugriffsrechte mit einem anderen Konto gegenprüfen. Schlüssel und Einstellungsordner separat sichern. | |
| Eingaben | Zoom und Startzeit speichern und nach einem Neustart kontrollieren. Fehlerhafte Werte werden abgelehnt. Zweiter Tab überschreibt keine neueren Änderungen. | |
| Sensible Änderungen | Über unverschlüsselte LAN-Adresse keine Felder für neue Passwörter. Über gesicherte Verbindung Benutzername oder Passwort im Test ändern. Alte Sitzung endet. | |
| Docker-Entwurf | Probeweise einen freien Port auswählen. Der alte Port bleibt bis zum Neuerstellen wirksam. Startdatei vor Übernahme prüfen, anschließend Originalprofil wiederherstellen. | |
| Rollen | Die Webanwendung hat keinen Docker-Socket. Nur Web erhält den privaten Anmeldeordner. Scanner und Writer haben keinen Telegram-Schlüssel. Der Telegram-Dienst erhält keinen Zugriff auf die Fotos. | |
| Neustart | Gespeicherte Einstellungen bleiben erhalten. Bei fehlendem oder falschem Schlüssel keine ungeprüften Schreibaufträge. Wiederherstellung an einer separaten Testinstanz prüfen. | |

## B. Nur lesender Betrieb

| Test | Vorgehen und erwartetes Ergebnis | Status / Beleg |
|---|---|---|
| 01 · Vorprüfung | Getrennte Ordner und ausschließlich Foto-Leserechte prüfen. `check-host.sh` und `docker compose config --quiet` sind erfolgreich. | |
| 02 · Build | Frisch bauen. Hashprüfung, pip check, Modell-Selbsttest und die automatisierten Tests laufen durch. Architektur dokumentieren. | |
| 03 · Start | Nur Scanner und Web starten. `verify-deployment.sh` prüft unter anderem Rechte, Fotomount, Gesundheitszustand und SQLite. | |
| 03a · Webprotokoll | Im Containerprotokoll nach `[PDC 1.0.1]` suchen. Netzwerk, Mounts, DB-Sperre, Datenbank, Anmeldung und Worker abschließen. Nach drei erfolgreichen Aufrufen von `/health` pro Worker einmal `[web] [BEREIT]`. | |
| 03b · Scannerprotokoll | Auf Zeitplan, Zahl erneut eingereihter Scans und erstes Lebenszeichen achten. Nach `[scanner] [BEREIT]` Warte-, Pausen- oder Auftragsstatus prüfen. Modelle erst beim Vollscan erwarten. | |
| 03c · Fehlerfall | Nur in einer isolierten Testinstanz eine ungültige `SCAN_HOUR` setzen. `[FEHLER] ZEITPLAN` und den Namen der Variable erwarten. Keine Bereitschaft im selben Startversuch. Wert zurücksetzen und neu bereitstellen. Keine Anmeldedaten oder Fotopfade in PDC-Startmeldungen. | |
| 03d · Kompatibilität | Keine aktiven CPU-Quoten. RAM-Limits und Logrotation prüfen. | |
| 04 · Netzwerk | `--network-only pdc` vor dem Start prüfen. Danach aktive Bindung an exakt die eingestellte Serveradresse und den Port prüfen. Über `/health` von einem erlaubten Client `ok` erwarten, ohne Anmeldung an `/` das PDC-Formular mit HTTP 200. Einen gesperrten IoT- oder Gast-Client gegenprüfen. Keine Freigabe ins Internet. | |
| 04a · Docker | Port 8080 im Container, optional konfigurierte interne IPv4, Mitglieder der Bridge und erlaubten ausgehenden Verkehr prüfen. Scanner und Writer netzlos, optionaler Notifier in eigener Bridge. | |
| 04b · Anmeldung | Startseite ohne Browserdialog öffnen. Falsche Daten führen zu einer verständlichen Fehlermeldung. Mit den Testdaten aus der Konfiguration öffnet sich die Übersicht. Das Passwort erscheint weder im HTML noch im Protokoll. | |
| 04c · Abmelden | Foto-Testvorschau öffnen. Abmelden. Zurück-Taste und einen direkten Vorschaulink prüfen. Der Server darf keine weitere Vorschau ausliefern. | |
| 04d · Inaktivität | In einer separaten Testinstanz unter Darstellung die Abmeldezeit auf eine Minute setzen und die Seite neu laden. Anmelden und mindestens 65 Sekunden ohne Eingabe warten. Ohne JavaScript anschließend die Seite neu laden. Erneute Anmeldung muss erforderlich sein. | |
| 04e · Neustart | Laufenden Test-Webcontainer neu starten. Alte Sitzung bleibt ungültig. Scanner, Index und bestehende Paare prüfen. | |
| 05 · Optionales HTTPS | Direkten Zugriff ohne Proxy mit `compose.https.yml`, gültigem Namen und gültiger Zertifikatskette prüfen. Nach Neustart weiterhin nur HTTPS. Bei Proxybetrieb Proxy-IP und Header separat abnehmen. | |
| 06 · Bildbestand | Mit entbehrlichen Kopien exakte, komprimierte, verkleinerte, beschnittene, neu benannte und ähnliche Motive prüfen. Ergebnisse getrennt je Fall protokollieren. Kein Schreibauftrag. | |
| 07 · Cache | Unverändert wiederholen. Keine neue Analyse gültiger Treffer. Separat eine neue Datei und eine umbenannte Kopie prüfen. Upload erst abschließen lassen. | |
| 08 · Abbruch | Im isolierten Test während eines Scans pausieren, fortsetzen und Scanner kontrolliert neu starten. Fortschritt und `quick_check` prüfen. Neue Vergleiche dürfen bereits entschiedene Paare nicht automatisch verschieben. | |
| 09 · Persistenz | Container im Testprojekt neu erstellen. Daten, Entscheidungen und Cache bleiben erhalten. | |
| 10 · Photos | Vorher und nachher dieselben Testalben, Metadaten, Zugriffe und Suchergebnisse in Photos prüfen. Die Vergleichsprüfsummen müssen gleich bleiben. | |
| 11 · Serverneustart | Beim nächsten geplanten Wartungstermin Startreihenfolge, Mounts, Bibliotheksidentität und Dienststatus prüfen. Kein Neustart des produktiven Servers allein für dieses Protokoll erforderlich. | |
| 12 · Optionaler Versand | Zuerst deaktiviert belassen. Eine freigegebene Testmeldung darf nur feste Statuswerte und Zähler enthalten. Kein Bild und kein Dateiname. | |

## C. Messprotokoll

Rechnerlast vor, während und nach dem Test mit der Systemüberwachung und `sudo docker stats --no-stream` erfassen. Mehrere Messpunkte verwenden. Kalten und warmen Lauf trennen. Neben PDC die Reaktionszeit von Photos sowie die Verfügbarkeit anderer Dienste prüfen. Für einen Speicherdrucktest nur den Scanner einer Testinstanz begrenzen. Den NAS-Arbeitsspeicher niemals absichtlich erschöpfen.

| Bilder | Scanart | Dauer | CPU | RAM Spitze | Datenbank / I/O | Photos bedienbar | Fehler |
|---:|---|---|---|---|---|---|---|
| 1.000 | Erstlauf und Wiederholung | | | | | | |
| 10.000 | Erstlauf und Wiederholung | | | | | | |
| 50.000 | Erstlauf und Wiederholung | | | | | | |
| 100.000+ | Nach Abnahme der kleineren Stufen | | | | | | |

## D. Staging gesondert bewerten

Nur eine freigegebene, vollständig isolierte Kopienbibliothek verwenden. In der regulären Fotobibliothek ist dieser Abschnitt ausgeschlossen. Ein erfolgreicher Lesetest reicht für diesen Modus nicht.

1. Sicherung von Journal, Holding und Testkopien kontrollieren. Marker, Freigabeliste und Zuordnung der drei Dienste prüfen.
2. Automatik ausschalten. Eine manuelle Verschiebung und anschließende Rücksicherung ausprobieren. SHA-256, Dateigröße, Inode und Zugriffsrechte vor und nach dem Vorgang vergleichen. Externe Sicherung muss erhalten bleiben.
3. Belegtes Ziel, geschützten Ordner, Begleitdatei und nachträglich veränderte Testkopie prüfen. PDC muss die riskante Aktion verweigern. Bei `attention` keinen weiteren Schreibtest ausführen, bis die Situation geklärt ist.
4. Eine optionale Automatik mit `AUTO_MAX_PER_SCAN=1` erst nach gesonderter Freigabe prüfen. Nur die exakte Kopie darf im Holding landen. Ein visuell ähnliches Bild bleibt unverändert.
5. Schreibprofil ausschalten und den Testbestand auf Vollständigkeit prüfen. Die Rückkehr zu einer älteren Datenbank darf keine neueren Dateivorgänge verdecken.

## D.1 Abnahme der Übergabe

Mit gesicherten Testkopien, einem eindeutig benannten Testunterordner und getrennten Projekten arbeiten. Die Übergabe legt echte neue Dateien unter `/volume1/photo/pdc_reviewed` an. Das Ziel vorher sichern. Berechtigungen und Sichtbarkeit im gemeinsamen Bereich absprechen.

| Test | Erwartetes Ergebnis | Status / Beleg |
|---|---|---|
| Vergleich | Zoom aus und Faktor 1,6 testen. Grün und Rot stimmen mit dem Vorschlag überein. Große Bilder stehen am PC nebeneinander, mobil übereinander. | |
| Protokolle | Nach der Anmeldung sind für laufende Dienste Startschritte sichtbar. Auch nach einer Neuerstellung bleiben die PDC-Logdateien im Datenverzeichnis. Docker-Protokoll separat erfassen. | |
| Managed | Kein Übergabemenü, kein zusätzlicher Zielmount, Fotoquelle aller drei Container nur lesbar. | |
| Staging | Nur der Writer sieht das Ziel als zusätzlichen Mount. Der Writer hat keinen Netzwerkzugang. Gleiche Image-ID, korrekte UID/GID und getrennte Verzeichnisse prüfen. | |
| Sperren | Vor Vollscan, mit offenem Paar, während eines Auftrags und bei Analysefehlern keine Freigabe möglich. | |
| Ordner und Abbruch | Zwei Testordner wählen, Vorschau abbrechen. Alle Dateien unverändert. Anschließend einen Ordner verbindlich übertragen. | |
| Erfolg | SHA-256, relativer Pfad, Änderungszeit, tatsächliche Zugriffsrechte und Sichtbarkeit in der Foto-App kontrollieren. Die Quelle fehlt nur für erfolgreiche Aufträge. Quarantäne und übrige Bilder unverändert. | |
| Kollision | Gleichnamige Zieldatei im Testbereich bleibt unverändert. Beim Vorabkonflikt startet keine Übertragung. | |
| Fortsetzung | Vollscan nach Teilübergabe. Rest übertragen. Journal inklusive Detailansicht prüfen. Für einen simulierten Prozessabbruch nur Kopien verwenden. Hinweise in STAGING.md beachten. | |
| Rückkehr | Datenbank und Fotos gemeinsam sichern. Die Wiederherstellung an einer getrennten Kopie prüfen. | |

## E. Tests auf einem separaten Linux-Rechner wiederholen

Mit Python 3.12 als unprivilegierter Benutzer in einer frischen Shell ohne produktive PDC-Variablen arbeiten. Diese Tests erzeugen temporäre Daten.

```sh
python3.12 -m venv .venv
. .venv/bin/activate
python -m pip install --require-hashes --only-binary=:all: -r requirements.txt
python -m pip check
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
export MODEL_DIR="$(mktemp -d)"
cp models/brisque_*.yml "$MODEL_DIR/"
cat models/mobilenetv2-12.onnx.part1 models/mobilenetv2-12.onnx.part2 > "$MODEL_DIR/mobilenetv2-12.onnx"
python scripts/fetch_models.py --root "$MODEL_DIR"
python -m pdc selftest
python -m unittest discover -s tests -v
python scripts/smoke-linux.py
python scripts/validate-variants.py
python scripts/benchmark-ml.py
python scripts/benchmark-reviewed.py
MAX_VISUAL_PAIRS=1000000 python scripts/benchmark-index.py 100000 --continuous
```

Die größeren Indextests nutzen ausschließlich synthetische Merkmale. Für die Vergleichsmessung die Zahl durch 10000, 50000 oder 500000 ersetzen. Die Testdateien dürfen außerhalb des Projekts nicht mit echten Fotopfaden verwechselt werden. Für die Betriebsfreigabe müssen die kritischen Tests auf der vorgesehenen Zielplattform selbst bestanden sein.
