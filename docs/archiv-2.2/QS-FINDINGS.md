# Prüfbericht · Photo Deduplication Center 2.2.0 LAN

**24. Dezember 2026 · Startprotokolle und Kompatibilität der DS920+**

| Prüfbereich | Status | Nachweis |
|---|---|---|
| Startablauf | PASS · Linux | Pro Dienst Beginn und Dauer der abgeschlossenen Phasen. Der Wartehinweis erscheint bereits während einer gezielt gehaltenen SQLite-Schemasperre. |
| Web | PASS · Linux | Bei HTTP und HTTPS jeweils drei erfolgreiche lokale Healthchecks und eine Bereitschaftsmeldung. Ein zusätzlicher Test simuliert erst einen DB-Fehler, dann 16 parallele bzw. wiederholte Prüfungen. |
| Scanner | PASS · Linux | Unterbrochener Scan bei gespeicherter Pause erneut eingereiht. Fehler beim ersten Lebenszeichen erzeugt keine Bereitschaftsmeldung. Echter Vollscan mit beiden Modellen und Neustart im Prozesstest. |
| Datenschutz | PASS · Testfälle | Platzhalter, ungültige Netz- und Zeitplanwerte, Zeilenumbrüche sowie nicht lesbare Secret-Datei getestet. Eingesetzte Testwerte und private Testpfade fehlten in den Startmeldungen. |
| Bestehender Index | PASS · Testbibliothek | Schema 3 unverändert. Zwei Cache-Treffer, unveränderte Vektoren und gespeicherte Entscheidung nach Wechsel von 2.1.0. |
| Docker-Konfiguration | PASS · statisch | Compose 2.20.1 und 2.40.3 mit je zehn Varianten. Keine feste CPU-Quote. Bestehende RAM-Limits, Logrotation und LAN-Bindung erhalten. |
| Docker auf DSM | UNVERIFIED | Keine Docker Engine und keine DS920+ im Test. Die Geräteabnahme bleibt offen. |

**Betriebsgrenzen.** Die Meldung „BEREIT“ bestätigt einen Startzeitpunkt. Für die spätere Betriebsüberwachung gelten die separaten Healthchecks. Ein Fehler im Docker-Daemon vor dem Prozessstart kann nur über DSM bzw. Docker ausgewertet werden. Der frühere Hinweis zu Pillow im historischen Prüfbericht bleibt dokumentiert. Abhängigkeiten und Bildmodelle wurden in dieser Version unverändert übernommen.

[TESTSTATUS.txt](TESTSTATUS.txt) enthält die Ergebnisse. [README.md](../README.md) beschreibt den Wechsel und die Fehlersuche. Für die NAS ist [ABNAHME.md](../ABNAHME.md) vorgesehen.

---

## Historischer Prüfbericht 2.1.0

Die nachfolgenden Abschnitte dokumentieren ausschließlich die Vorgängerversion. Für Image-Tag, CPU-Quoten und Aktualisierung gelten die Angaben zu 2.2.0.


**24. Dezember 2026 · Ziel Synology DS920+ · erneute Prüfung und Korrektur des Pakets 2.0**

## Ergänzung zur LAN-Ausgabe

**PDC 2.1.0 LAN** verwendet weiterhin dasselbe Image, denselben Anwendungscode und dieselben Modelldateien. Das vollständige Paket berücksichtigt die vom bisherigen Prüfskript fest vorausgesetzte Loopback-Adresse. Diese Ergänzung ist für die Netzwerkbewertung maßgeblich. Alle historischen Tests weiter unten beziehen sich auf die ursprünglich ausgelieferte 2.1.0.

| Prüfung | Ergebnis | Nachweis |
|---|---|---|
| Dienstzuordnung | PASS · Konfiguration | `web` verwendet `default`, das auf die bestehende Bridge `pdc` verweist. Benachrichtigung über eine separate Bridge. Scanner und Writer ohne Netz. |
| LAN-IP und Port | PASS · Konfiguration | Compose 2.20.1 und 2.40.3 verarbeiten NAS-IP, Port und optional eine interne Docker-IP. Alte Konfigurationen ohne `WEB_BIND_IP` fallen auf Loopback zurück. |
| Server und Anmeldung | PASS · Linux | HTTP und direktes HTTPS mit Testzertifikat nur auf Loopback. Healthcheck, 401 ohne und 200 mit gültiger Anmeldung. Falscher Zertifikatsname abgelehnt. |
| Deployment-Prüfung | PASS · Simulation | 13 Szenarien mit Docker CLI 27.5.1 und lokalen simulierten Antworten. Fehlende und zu breite Bindungen, falsche Netze und unsichere Mounts erkannt. |
| Zielsystem | UNVERIFIED | Netz, IP-Belegung, effektive Portveröffentlichung, DSM-Firewall und Zugriff aus dem LAN müssen an der NAS geprüft werden. Keine Docker Engine in der Testumgebung. |

**P1 · Zugriffsschutz.** Ein extern verwaltetes Netzwerk stellt keine Firewallregel dar. Andere Teilnehmer derselben Bridge können den internen Web-Port erreichen. Netzwerk auf berechtigte Teilnehmer beschränken, ausgehenden Verkehr bei Bedarf getrennt regeln und für vertrauliche Anmeldungen direktes HTTPS oder einen sicheren Tunnel verwenden. Die Freigabe einer Host-IP grenzt die zugelassenen Clients nicht ein.

Quellen sind die Docker-Dokumentation zu [externen Netzwerken](https://docs.docker.com/compose/how-tos/networking/#use-an-existing-external-network), [Portfreigaben](https://docs.docker.com/engine/network/port-publishing/), [Bridge-Netzen](https://docs.docker.com/engine/network/drivers/bridge/), [Gunicorn TLS](https://gunicorn.org/reference/settings/) und [RFC 7617](https://www.rfc-editor.org/rfc/rfc7617).

## Ursprüngliches Ergebnis für 2.1.0

**Der lokale Funktionstest ist bestanden. Eine produktive Docker-Freigabe für die DS920+ bleibt offen.** Für den nächsten Schritt eignet sich ein lesender Pilot auf einer getrennten Testbibliothek. Die NAS, ihr Container Manager, die DSM-ACLs und der Photos-Index standen für diese Prüfung nicht zur Verfügung.

Der geprüfte Ausgangsstand war `Photo_Deduplication_Center_DS920plus_v2.0_QS.zip` mit 26 Dateien und SHA-256 `1480344ae2a7efefea53f8b057aa5627194c0b8093ff832af954ebf5e931f40a`. Der Quellstand blieb erhalten. Änderungen erfolgten an einer separaten Kopie. Alle Bild- und Schreibtests nutzten lokal erzeugte Testdaten. Kein Zugriff auf private Fotos und kein Versand an Telegram.

| Prüfgegenstand | Ergebnis | Nachweis |
|---|---|---|
| Ausgangsstand | PASS | Archiv und Prüfsumme geprüft. 40 Tests des alten Codes in der aktualisierten Testumgebung bestanden. |
| Korrigierter Stand | PASS | 81 Tests, Modell-Selbsttest und Ruff-Prüfung bestanden. |
| Web und Dienste | PASS | Gunicorn, HTTP-Anmeldung, CSRF, Vollscan, JPEG-Vorschau, sieben weitere Ansichten und Scanner-Neustart unter Linux. |
| Migration | PASS | Durch 2.0 erzeugte Testdatenbank mit drei Dateien auf Schema 3 migriert. Drei Cachetreffer, Nutzerentscheidung erhalten, alter Schreibauftrag storniert und `quick_check` erfolgreich. |
| Sicherheit der Abhängigkeiten | PARTIAL | Ein offener Hinweis im neuen Python-Lock. Container-Basis und native Bibliotheken sind durch diese Abfrage nicht vollständig abgedeckt. |
| Erkennungsqualität | PARTIAL | Kontrollierte Positiv- und Negativfälle bestanden. Kein repräsentativer privater Bildbestand. |
| Betrieb auf der DS920+ | UNVERIFIED | Kein Docker-Daemon und keine DSM-Testinstanz verfügbar. Die Installation und Last auf dem Zielgerät sind offen. |

PASS gilt für die jeweils benannte Prüfung. PARTIAL bezeichnet einen unvollständigen Nachweis, FAIL einen belegten Fehler und UNVERIFIED eine offene Prüfung. P0 bedeutet kritisch, P1 hoch, P2 mittel und P3 niedrig. Die Priorität bezieht sich bei behobenen Punkten auf den Ausgangszustand.

## Befunde und Korrekturen

Die Zeilennummern beziehen sich, soweit angegeben, auf die genannte Version. Die Funktionsnamen erlauben die Zuordnung auch nach einer Neuformatierung. `TESTSTATUS.txt` im ZIP enthält die ausgeführten Tests und Messwerte.

| ID | Risiko | Befund in 2.0 und Auswirkung | Umsetzung in 2.1 und Nachweis |
|---|---|---|---|
| F01 | P1 | `web.py`, Zeile 206, prüfte ein statisches Bestätigungsfeld. Ein angemeldeter Client mit gültiger Formularberechtigung konnte den zweiten Dialog auslassen. | `core.py`, `confirmation` ab Zeile 355, und `web.py`, `authorize_selection` ab 443. Einmalwert für exakt diese Aktion, Auswahl, Richtlinie und diesen Scan. Tests gegen Wiederverwendung, Tausch, Ablauf, doppelte Felder und neue Scans. |
| F02 | P1 | `core.py`, `enqueue`, und `writer.py`, `process_one`, verließen sich auf den Datensatz in der gemeinsamen Datenbank. Nach Änderung eines Auftrags war die ursprüngliche Auswahl nicht gesondert nachweisbar. | Signierte Aufträge und zeitliche Begrenzung, atomare Übernahme, Abgleich vor der Bewegung. Geänderte, unsignierte und veraltete Aufträge werden abgelehnt. `verify_job` ab Zeile 348. |
| F03 | P1 | `writer.py`, `restore` ab 126, verwendete den Holding-Namen aus dem Journal. Auch `attention` war für die Rückgabe zugelassen. | `check_move_record` ab Zeile 853 prüft ID, Pfade, Modus, Freigabe und Hashformat. `restore` prüft zusätzlich Kopie und Holding und verweigert belegte Ziele. Tests mit ungültigem Journal und beschädigter Sicherung. |
| F04 | P1 | `bind_library` band in 2.0 die Fotoquelle, jedoch weder Betriebsart noch Quarantäneidentität. Ein Konfigurationswechsel konnte alte Aktionen mit neuen Rechten zusammenbringen. | Separate Bindung an Betriebsart und Quarantäne. Kontrolle von Hostpfaden, echten Mount-Flags und Marker. `scripts/start-staging.sh` vergleicht die effektiven Mounts und Image-IDs. DSM-Lauf offen. |
| F05 | P1 | `writer.move` konnte im reinen Hashmodus identische beschädigte oder gerade übertragene Dateien als Foto behandeln. Eine geänderte Referenz konnte eine frühere Behalten-Entscheidung umgehen. | Staging prüft JPEG/PNG-Format, Dekodierbarkeit, Begleitdateien, Alter, Hardlinks, beide Hashes und freien Platz. Der automatische Schreibweg berücksichtigt geschützte Pfad-/Inhaltskombinationen. Tests mit leeren Dateien, unterbrochener Übertragung, neuer Referenz und Speichermangel. |
| F06 | P1 | `requirements.txt` enthielt ältere Bildbibliotheken. Der alte Build bezog Modelle aus dem Netz. | Neue Paketversionen mit Wheel-Hashes für zwei Architekturen und per Digest gebundene Python-Basis. Modellgewichte sind beigefügt und werden vor dem Selbsttest geprüft. Offener Hinweis unter „Sicherheit“. |
| F07 | P2 | `scanner.py`, Zeile 162, wartete auch nach Cachetreffern. Unveränderte Einträge wurden erneut in die Hauptdatenbank geschrieben. | `process_file` ab Zeile 180 liest nur benötigte Felder. Temporäre Bestandsliste, Wiederverwendung von Merkmalen gleicher Inhalte, keine künstliche Wartezeit für Treffer. Bei 100.000 Treffern entfallen rechnerisch 2.000 Sekunden Wartezeit bei 20 ms Vorgabe. |
| F08 | P2 | `visual_pairs` ab 75 und `invalidate_visual` ab 120 verwarfen bei Änderungen den bisherigen Fortschritt. Kandidaten erforderten viele einzelne SQL-Abfragen. | `visual.py`, `changed` und `match`. Stabile Reihenfolge, Vergleichsposition pro Vertreter, gebündelte Checkpoints, Distanzvorfilter, begrenzter ORB-Cache und temporärer Vektorpuffer. Tests gegen Vollvergleich, dichte Gruppen, Abbruch, neue Dateien und geänderte Schwellen. |
| F09 | P2 | `notify.py` vertraute bereits gespeicherten Meldungen. Bei späterer Aktivierung konnten noch alte Einträge anstehen. | Opt-in vor Erzeugung, erneute Formatprüfung vor Versand, Altersgrenze, blockierte Umleitung, kein Inventar- oder Fotomount. Lokale Grenztests bestanden. Versand an den externen Dienst offen. |
| F10 | P2 | `core.py` aktivierte WAL unabhängig von der SQLite-Version. `__main__.py` nutzte abschaltbare Assertions für Healthchecks. | `journal_mode` ab 146 wählt für ältere SQLite-Versionen konservativ ein Rollback-Journal. Zusätzlich echte Fehlerrückgaben und ein Startlock. Datenbankinitialisierung mit SQLite 3.46.1 und 3.55.0 geprüft. |
| F11 | P2 | Der bisherige Start erlaubte eine frei konfigurierbare direkte Hostbindung. Der optionale Steuer-Socket von Gunicorn war im Linux-Test nicht zulässig. | Web-Port auf Loopback festgelegt. Unbenutzter Steuer-Socket deaktiviert. Geschützte Dateimodi und optionale Secret-Dateien. Lokaler HTTP-Test nach der Korrektur ohne diesen Socketfehler bestanden. |

## Performance

Gemessen auf Linux x86-64, Intel Xeon Platinum 8573C, CPython 3.12.16, CPU-Inferenz und einem OpenCV-Thread. Die Messwerte stammen aus einer geteilten Testumgebung. Ergebnisse auf der DS920+ können erheblich abweichen.

**Vergleich des Indexverfahrens.** Gleiche fünf aktualisierte Laufzeitbibliotheken, gleicher Startwert 42 und je 10.000 zufällige 64-Bit-Fingerabdrücke mit Farbwerten. Beide Versionen prüften 51.557 Kandidaten und fanden in dieser Zufallsmenge keine Paare. Median über jeweils drei Durchläufe. Keine Bilddekodierung und keine ML-Inferenz während dieses Benchmarks.

| Metrik | 2.0 | 2.1 |
|---|---:|---:|
| Indexaufbau | 0,771 s | 0,878 s |
| Vergleichsphase | 4,456 s | 0,206 s |
| Maximaler Prozessspeicher, Median | 93.488 KiB | 106.008 KiB |
| SQLite-Hauptdatei | 9.297.920 Byte | 11.137.024 Byte |

Die isolierte Vergleichsphase war rund **21,6-mal schneller**. Der Indexaufbau, der Speicherbedarf und die Datenbankgröße stiegen. Aus dem Verhältnis folgt kein entsprechender Geschwindigkeitsgewinn für einen Vollscan.

**Skalierung des synthetischen Indexes in 2.1.** Für die größeren Mengen je ein Durchlauf mit `--continuous` und einer Million Vergleichen je Block. Die Anzahl offener visueller Paare lag bei null. Die Speicherwerte enthalten den Python-Prozess einschließlich der importierten Bibliotheken.

| Datensätze | Vergleiche | Aufbau | Vergleich | Spitzen-RSS |
|---:|---:|---:|---:|---:|
| 10.000 | 51.557 | 0,878 s | 0,206 s | 106.008 KiB |
| 50.000 | 1.296.049 | 4,572 s | 1,992 s | 151.736 KiB |
| 100.000 | 5.185.577 | 9,714 s | 6,398 s | 193.196 KiB |
| 500.000 | 129.625.925 | 49,981 s | 118,504 s | 415.228 KiB |

**Echter CPU-Modelllauf auf generierten Dateien.** 900 lokal erzeugte Motive mit 288 × 192 Pixeln und 100 binär identische JPEG-Kopien. Erster Lauf mit 900 Analysen, 100 exakten Paaren, 282.427 Kandidatenvergleichen, 140,595 Sekunden und 174.376 KiB Spitzen-RSS. Die direkt anschließende Wiederholung brauchte 0,181 Sekunden, lieferte 1.000 Cachetreffer und führte keine neue Analyse aus. Beide Läufe ohne gemeldete Lese- oder Analysefehler. Für diese Messung war `SCAN_DELAY_MS=0`. Der Dateisystemcache war beim zweiten Lauf warm.

Die künstlich ähnlichen Motive führten zu vielen Vergleichen. Die Kandidatenzahl kann bei großen oder stark ähnlichen Beständen annähernd quadratisch wachsen. 100.000 vollständige Fotos mit ML wurden nicht gemessen. Keine Hochrechnung der Laufzeit auf die NAS. Bei großer Last lassen sich die Vergleiche mit `VISUAL_BATCHES=1` pro Vollscan begrenzen. Ein Scan mit sehr vielen exakten Kopien kann trotzdem Zeit für Gruppenbildung, I/O und Schreibsperren beanspruchen.

## Bilderkennung und Grenzen

`scripts/validate-variants.py` prüft neun Varianten gegen ein einzelnes synthetisches, strukturiertes Ausgangsmotiv. Pro Zeile zählt nur die direkte Beziehung zum Ausgangsbild.

| Kontrollfall | Ergebnis |
|---|---|
| A · Bytegleiche Kopie unter anderem Namen | Exakt |
| B · Erneut komprimiertes JPEG | Ähnlich |
| C · Halbierte Kantenlängen | Ähnlich |
| D · Verkleinerung auf 360 × 240, JPEG-Qualität 55 | Ähnlich. Simulation einer Messenger-Kopie, kein echter WhatsApp-Durchlauf. |
| E · PNG statt JPEG | Ähnlich |
| F · Leicht erhöhte Helligkeit | Ähnlich |
| G · Bildausschnitt | Prüfkandidat mit Geometrienachweis, pHash-Abstand 18 |
| H · Gleichartige Szene mit anderer Anordnung | Kein direkter Treffer |
| I · Nur JPEG-Kommentar ergänzt | Ähnlich |

SHA-256 dient dem Bytevergleich. `quality.compare` kombiniert pHash, Farbe, Seitenverhältnis und bei verfügbarem Vektor die Kosinusähnlichkeit. MobileNetV2 liefert Klassifikationswerte. Ein hoher semantischer Wert allein genügt im zusätzlichen Prüfpfad nicht, da ORB und RANSAC noch lokale Übereinstimmung prüfen. Die Kandidatenauswahl kann beschnittene, gedrehte oder stark bearbeitete Varianten übersehen. Sehr ähnliche Serienbilder können als Kandidaten erscheinen. BRISQUE und Laplace-Schärfe liefern Hinweise, keinen Originalnachweis. Aus den Kontrollen lassen sich keine belastbaren Fehlerraten ableiten.

## Docker- und Synology-Matrix

| ID | Prüfbereich | Status | Risiko | Nachweis | Nächster Schritt |
|---|---|---|---|---|---|
| 11.1 | Plattform | UNVERIFIED | P1 | x86-64 lokal, ARM64-Wheels bezogen. Keine DS920+-Ausführung. | Start und Modelle auf Zielhardware prüfen. |
| 11.2 | Build | PARTIAL | P1 | Dockerfile geprüft, Pakete in neuer Umgebung mit Hashpflicht installiert. | Image bauen, integrierte Tests und Image-Scan prüfen. |
| 11.3 | Compose | PARTIAL | P1 | 12 Konfigurationsprüfungen, je sechs Varianten mit 2.20.1 und 2.40.3. | Dienste in Container Manager starten und Healthchecks abnehmen. |
| 11.4 | Mounts | PARTIAL | P1 | Konfiguration, lokale Pfad-/Rechte-Tests und fünf Host-Vorprüfungen. | Bind-Mounts, Unter-Mounts und effektive DSM-ACLs kontrollieren. |
| 11.5 | Sicherheit | PARTIAL | P1 | Rechte, geschützte Aktionen und Abhängigkeitsprüfung. | Image, Secrets, LAN und Proxy prüfen. |
| 11.6 | Ressourcen | PARTIAL | P2 | Linux-Messungen und erzwungene Nutzung einer temporären Vektordatei. | RAM, CPU, I/O, knappen Speicher und Photos-Reaktionszeit auf DSM messen. |
| 11.7 | Persistenz | PARTIAL | P1 | Backup, Migration, Wiederaufnahme und zwei SQLite-Modi lokal. | Container-Neuanlage und Rückkehr mit gesicherter Kopie testen. |
| 11.8 | Netzwerk und Web | PARTIAL | P1 | Echter Gunicorn-HTTP-Test über Loopback. | Browser, TLS, Proxy und LAN-Isolation auf DSM prüfen. |
| 11.9 | Neustart | PARTIAL | P1 | Scanner-Prozess neu gestartet. Abbruchfälle mit Testdateien geprüft. | DSM-Start und Dateisystemverhalten bei Unterbrechung verifizieren. |
| 11.10 | Updates | PARTIAL | P2 | 2.0-Testdatenbank erfolgreich migriert. | Imagewechsel auf dem Zielgerät mit Rücksicherung erproben. |
| 11.11 | Photos parallel | UNVERIFIED | P1 | Keine interne Datenbankschnittstelle. Keine laufende Synology-Photos-Instanz. | Alben, Indizes, Berechtigungen und Parallelbetrieb kontrollieren. |
| 11.12 | Installation | PARTIAL | P2 | Anleitung, Konfigurationsprüfung und Prüfshellskripte im Paket. | Vollständigen Durchlauf auf einem Testprojekt dokumentieren. |

## Offene Sicherheits- und Betriebsrisiken

- **P1 · Zielumgebung.** Die Dateioperationen setzen ein lokales, zuverlässiges Dateisystem voraus. Holding und Quarantäne müssen dem Journal entsprechen. Externe Schreiber, privilegierte Administratoren oder ein kompromittierter Dienst mit Zugriff auf das Auftragsgeheimnis können die Schutzgrenzen beeinträchtigen. Der Webdienst, Scanner und Writer teilen das Inventar. Signaturen schützen Änderungen ohne Schlüssel. Staging bleibt auf einen isolierten Import beschränkt.
- **P1 · Netzgrenze.** In der ersten Auslieferung war die Hostbindung auf 127.0.0.1 festgelegt. Die LAN-Ausgabe ersetzt diese Vorgabe. Die Docker-Dokumentation nennt bei älteren Versionen eine Ausnahme für Geräte im selben Layer-2-Netz. LAN-Zugriff separat testen. HTTPS oder SSH-Tunnel und Zugriffskontrolle auf Netzwerkebene verwenden.
- **P2 · Abhängigkeiten.** `pip-audit` 2.10.1 meldete für die fünf alten Pins 79 Hinweise, davon 78 zu Pillow 12.1.1 und einen zu pillow-heif 1.2.0. Im neuen Lock verbleibt CVE-2026-137940 für Pillow 13.0.0. Zum Prüfzeitpunkt war im Audit kein Fix genannt. Die betroffene ImageMath-Division beziehungsweise Modulo-Operation wird von PDC im geprüften Quellcode nicht aufgerufen. Eine allgemeine Unbedenklichkeit lässt sich daraus nicht ableiten. Vor der Bereitstellung erneut prüfen. Keine Untersuchung sämtlicher nativer Decoder, des Kernels oder des fertigen Images.
- **P2 · Auslieferung.** Nicht aktiviert sind automatische Quarantäne, Kopierdienst und Telegram. Die Weboberfläche ist auf Bedienung durch einen vertrauenswürdigen Administrator ausgelegt. Der lokale HTTP-Test prüft Inhalte und Statuscodes. Visuelle Darstellung auf Mobilgeräten, echter Telegram-Versand und DSM-Reverse-Proxy bleiben offen.

**Reihenfolge der Abnahme.** Zuerst Sicherung, Hashprüfung, Ziel-Build und lesender Pilot. Danach Netzgrenzen, Wiederanlauf und Last mit Photos prüfen. Die Freigabe eines isolierten Writers erfolgt separat nach erfolgreicher Wiederherstellung. Die Schritte und leeren Messfelder stehen in `ABNAHME.md`. Ohne diese Nachweise bleibt die produktive Betriebsfähigkeit auf der konkreten NAS **mangels Nachweisen nicht bewertbar**.

## Technische Quellen

- [Synology Photos · Freigaben und persönliche Bereiche](https://kb.synology.com/en-us/DSM/tutorial/Quick_Start_Synology_Photos)
- [Docker · Host-Portbindung und Versionshinweis](https://docs.docker.com/engine/network/port-publishing/)
- [Docker · Compose-Netzwerke](https://docs.docker.com/reference/compose-file/networks/)
- [SQLite · WAL und Versionshinweise zum WAL-Reset](https://sqlite.org/wal.html) und [Online Backup](https://sqlite.org/backup.html)
- [GitHub Advisory · CVE-2026-137940](https://github.com/advisories/GHSA-rr9w-vmjp-9cg9)
- [MobileNetV2-12 · Modellkarte](https://huggingface.co/onnxmodelzoo/mobilenetv2-12) und [OpenCV Contrib · BRISQUE](https://github.com/opencv/opencv_contrib/tree/4.11.0/modules/quality/samples)
- [PyPI · Pillow 13.0.0](https://pypi.org/project/pillow/13.0.0/), [pillow-heif 1.9.0](https://pypi.org/project/pillow-heif/1.9.0/), [OpenCV 4.14.0.94](https://pypi.org/project/opencv-contrib-python-headless/4.14.0.94/), [NumPy 2.3.5](https://pypi.org/project/numpy/2.3.5/), [Gunicorn 27.0.1](https://pypi.org/project/gunicorn/27.0.1/)
