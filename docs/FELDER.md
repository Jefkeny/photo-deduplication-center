# Einstellungen in PDC 1.0.1

Öffne **Einstellungen** und suche nach dem Feldnamen oder einem Begriff wie „Zoom“. Die Vorgaben gelten für Managed. Staging nutzt eigene Ordner und Port 8097. Für Passwörter und Schlüssel gibt es eigene Formulare. Schreibe sie nicht in die Startdatei.

## Darstellung

Beim nächsten Seitenaufruf aktiv.

| Feld | Name | Vorgabe | Bedeutung |
|---|---|---|---|
| Mauszoom für Bilder | `HOVER_ZOOM` | 1.6 | Fahre am PC über ein Foto. 1 zeigt die normale Größe, 1,6 macht es 60 % größer. Auf dem Handy ein Foto antippen. |
| Abmelden nach einer Pause | `SESSION_IDLE_MINUTES` | 30 | So viele Minuten darf PDC ohne Eingabe offen bleiben. An gemeinsam genutzten PCs lieber kurz einstellen. Erlaubt sind 1 bis 480. |

## Zeitplan

Beim nächsten Prüfen des Zeitplans aktiv.

| Feld | Name | Vorgabe | Bedeutung |
|---|---|---|---|
| Täglicher Start | `SCAN_HOUR` | 02:00 Uhr | Ab dieser Uhrzeit sucht PDC einmal am Tag nach neuen und identischen Fotos. Die Zeitzone ist Berlin. |
| Tag für den großen Vergleich | `FULL_SCAN_WEEKDAY` | Sonntag | An diesem Tag sucht PDC zusätzlich nach ähnlichen Motiven. Der erste und noch unvollständige Durchläufe können früher starten. |
| Pause zwischen Bildern in Millisekunden | `SCAN_DELAY_MS` | 20 | Höhere Zahlen entlasten das System. 100 bedeutet eine Zehntelsekunde Pause. 0 bedeutet keine zusätzliche Pause. Erlaubt sind 0 bis 1000. |
| Erneuter Versuch nach Fehlern | `RETRY_HOURS` | 24 | So viele Stunden wartet PDC nach einem Lesefehler, bevor es das Foto bei einem späteren Scan erneut versucht. Erlaubt sind 1 bis 168. |

## Bildanalyse

Ab dem nächsten Scan aktiv.

| Feld | Name | Vorgabe | Bedeutung |
|---|---|---|---|
| Toleranz für ähnliche Fotos | `SIMILAR_DISTANCE` | 6 | Eine höhere Zahl lässt mehr mögliche Treffer zu. Dann musst du mehr Paare prüfen. 6 ist der Startwert. Nach einer Änderung einen Vollscan ausführen. Erlaubt sind 1 bis 7. |
| Rechenaufgaben für die Bildanalyse | `CV_THREADS` | 1 | 1 schont das System. Mehr Aufgaben können die Bildanalyse beschleunigen, belasten aber andere Programme. Erlaubt sind 1 bis 4. |
| Größtes Bild in Bildpunkten | `MAX_IMAGE_PIXELS` | 40000000 | Breite mal Höhe. 40 Millionen entsprechen 40 Megapixeln. Sehr große Bilder brauchen viel Speicher. Erlaubt sind 10000 bis 80000000. |
| Maximale Bilddatei in MiB | `MAX_DECODE_MB` | 128 | PDC begrenzt die Dateigröße beim Öffnen. Große Bilder können im Arbeitsspeicher viel mehr Platz brauchen. Erlaubt sind 1 bis 512. |
| Arbeitsspeicher für Bildmerkmale in MiB | `VECTOR_RAM_MB` | 256 | Passt die Liste der Bildmerkmale nicht hinein, nutzt PDC eine temporäre Datei. Andere Programmteile benötigen zusätzlich Speicher. Erlaubt sind 8 bis 2048. |
| Vergleichskandidaten pro Suchschritt | `MAX_CANDIDATES` | 500 | So viele mögliche Treffer fragt PDC auf einmal ab. Kleinere Schritte sparen Speicher. Intern sind höchstens 1.024 pro Seite möglich. Erlaubt sind 100 bis 100000. |
| Vergleiche je Arbeitsabschnitt | `MAX_VISUAL_PAIRS` | 150000 | Nach so vielen Bildvergleichen speichert PDC einen Zwischenstand. Kleine Werte verkürzen die Abschnitte. Erlaubt sind 100 bis 1000000. |
| Arbeitsabschnitte je Vollscan | `VISUAL_BATCHES` | 0 | 0 lässt PDC alle Abschnitte abarbeiten. Bei 1 endet ein Lauf nach einem Abschnitt. Starte später die Fortsetzung. Erlaubt sind 0 bis 10000. |
| Offene Bildpaare begrenzen | `MAX_OPEN_VISUAL` | 250000 | Wenn zu viele Paare auf deine Entscheidung warten, pausiert die Suche nach weiteren ähnlichen Bildern. Erst sortieren, dann fortsetzen. Erlaubt sind 100 bis 2000000. |

## Ordnerschutz und Automatik

Gilt für neue Aufträge.

| Feld | Name | Vorgabe | Bedeutung |
|---|---|---|---|
| Geschützte Ordner | `PROTECTED_DIRS` | Originale;RAW | Diese Ordner samt Unterordnern dürfen weder in die Quarantäne noch ins Übergabeziel verschoben werden. Beispiel Originale;RAW. |
| Bevorzugte Ordner | `PREFERRED_DIRS` | Originale | Bei identischen Fotos behält PDC bevorzugt Bilder aus diesen Ordnern. Für einen festen Schutz oben eintragen. |
| Freier Speicher als Reserve in MiB | `MIN_FREE_MB` | 512 | Diese Reserve soll nach einem Schreibvorgang übrig bleiben. 1.024 MiB entsprechen 1 GiB. Erlaubt sind 16 bis 1048576. |
| Gültigkeit von Aufträgen in Stunden | `JOB_TTL_HOURS` | 24 | Wartet ein Schreibauftrag länger, verfällt er. Dann prüfst und bestätigst du ihn neu. Erlaubt sind 1 bis 168. |
| Freigegebene Importordner | `STAGING_DIRS` | leer | Nur in diesen Unterordnern des getrennten Imports darf PDC Fotos verschieben. Gib z. B. Import ein. In Managed leer lassen. |
| Mindestalter im Import in Sekunden | `STAGING_MIN_AGE` | 300 | Eine gerade geänderte Datei muss vor dem Verschieben warten. 300 entspricht fünf Minuten. Uploads vorher beenden. Erlaubt sind 0 bis 86400. |
| Identische Kopien automatisch aussortieren | `AUTO_QUARANTINE` | Aus | Nur im getrennten Import mit Writer. Verschiebt geeignete exakte Kopien ohne einzelne Rückfrage in die Quarantäne. Die Übergabe an Photos bleibt manuell. |
| Ordner für die Automatik | `AUTO_DIRS` | leer | Nur hier darf die Automatik arbeiten. Der Ordner muss zum freigegebenen Import gehören. Beispiel Import/Handy. |
| Nur innerhalb desselben Ordners | `AUTO_SAME_FOLDER_ONLY` | Ein | Ein beschränkt die Automatik auf Kopien im selben Ordner wie das behaltene Foto. Beim ersten Test eingeschaltet lassen. |
| Automatische Aufträge je Scan | `AUTO_MAX_PER_SCAN` | 100 | Begrenzt die Zahl automatisch aussortierter Kopien. Für einen Test 1 einstellen. 0 verhindert automatische Aufträge. Erlaubt sind 0 bis 10000. |

## Ordner und Bibliothek

Im Browser ändern. Für diese Werte muss das Docker-Projekt anschließend neu erstellt werden.

| Feld | Name | Vorgabe | Bedeutung |
|---|---|---|---|
| Betriebsart | `LIBRARY_MODE` | Managed · bestehende Fotos | Managed liest deine bestehende Fotobibliothek. Staging bearbeitet einen getrennten Import. Jede Betriebsart braucht ein eigenes Projekt mit eigener Datenbank. |
| Name der Bibliothek | `LIBRARY_ID` | shared-photos | Diese Kennung verbindet die Fotos mit ihrem Index. Verwende für jede Bibliothek eine eigene Kennung und einen eigenen Datenordner. |
| Fotoordner auf dem Server | `PHOTO_DIR` | /volume1/photo | Hier sucht PDC nach Bildern. Ein möglicher Fotoordner ist /volume1/photo. Im Staging nur den getrennten Importordner angeben. |
| Quarantäne | `QUARANTINE_DIR` | /volume1/photo-quarantine | Dort sichert PDC aussortierte Fotos. Wähle einen eigenen Ordner außerhalb deiner Fotobibliothek. |
| Datenbank und Protokolle | `DATA_DIR` | /volume1/docker/photo-dedup-center/data | Dort merkt sich PDC Vergleiche und Entscheidungen. Ein leerer Ordner beginnt mit einem neuen Index. Vor einem Wechsel sichern. |
| Postausgang | `OUTBOX_DIR` | /volume1/docker/photo-dedup-center/outbox | Eigener Ordner für vorbereitete Statusmeldungen. Auch bei ausgeschaltetem Telegram anlegen. |
| Schreibbarer Importordner | `STAGING_PHOTO_DIR` | leer | Nur bei Staging. Trage denselben isolierten Ordner wie unter Fotoordner ein. Der Writer darf darin Dateien bewegen. |
| Getrennten Import bestätigen | `STAGING_ACK` | Keine Bestätigung | Nur bestätigen, wenn keine App, kein Upload und kein anderer Nutzer während der Prüfung an diesem Import arbeitet. |

## Dienste und Rechte

Im Browser ändern. Für diese Werte muss das Docker-Projekt anschließend neu erstellt werden.

| Feld | Name | Vorgabe | Bedeutung |
|---|---|---|---|
| Schreibdienst erlauben | `WRITE_ENABLED` | Aus | Managed sichert eine Kopie. Nur Staging darf Dateien im Import verschieben. In Managed zusätzlich das Profil Writer wählen. |
| Telegram-Versand erlauben | `NOTIFY_ENABLED` | Aus | Wenn eingeschaltet, werden zusammengefasste Meldungen an Telegram gesendet. Keine Fotos. Zuerst Token und Empfänger unter Zugang speichern. |
| Zusatzdienste beim Start | `COMPOSE_PROFILES` | Keine | Wähle die Dienste passend zu den beiden Schaltern. Der Staging-Writer startet aus Sicherheitsgründen über das geprüfte Startskript. |
| Prozesslimit | `PDC_PIDS_LIMIT` | 96 | Anzahl der Prozesse und Threads je Container. Der Assistent setzt 0, wenn Docker keine PID-Grenze unterstützt. |
| Speichergrenze für den Scanner | `SCAN_RAM` | 4g | Docker begrenzt den Arbeitsspeicher des Scanners. 4g bedeutet 4 GiB. Lass genügend Speicher für das System und andere Dienste übrig. |
| Benutzer-ID des Dienstkontos | `PUID` | leer | Die Nummer des Dienstkontos, das auf die Ordner zugreifen darf. Der Befehl id BENUTZER liefert die Zahl hinter uid. Kein Administratorkonto verwenden. Erlaubt sind 1 bis 2147483647. |
| Gruppen-ID des Dienstkontos | `PGID` | leer | Die Gruppe des Dienstkontos. Verwende die Zahl hinter gid aus derselben Abfrage. 0 ist gesperrt. Erlaubt sind 1 bis 2147483647. |

## Netzwerk

Im Browser ändern. Für diese Werte muss das Docker-Projekt anschließend neu erstellt werden.

| Feld | Name | Vorgabe | Bedeutung |
|---|---|---|---|
| Adresse des Servers | `WEB_BIND_IP` | 127.0.0.1 | Trage die feste lokale IPv4-Adresse deines Servers ein. 127.0.0.1 erlaubt den Zugriff direkt am Server oder über einen Tunnel. |
| Port im Browser | `WEB_PORT` | 8096 | Die Zahl nach dem Doppelpunkt in der Adresse. Nimm einen freien Port, etwa 8096 für Managed und 8097 für Staging. Erlaubt sind 1 bis 65535. |
| Docker-Netzwerk | `PDC_NETWORK` | pdc | Name eines vorhandenen Docker-Netzes vom Typ Bridge. Verwende ein eigenes Netz für jede Instanz. |
| Feste Adresse im Docker-Netz | `PDC_CONTAINER_IP` | leer | Meist leer lassen. Docker vergibt dann eine Adresse. Bei fester Vergabe eine freie Adresse aus dem Docker-Netz wählen, keine Adresse des Servers. |

## HTTPS und Speicherorte

Im Browser ändern. Für diese Werte muss das Docker-Projekt anschließend neu erstellt werden.

| Feld | Name | Vorgabe | Bedeutung |
|---|---|---|---|
| Verschlüsselte Anmeldung verlangen | `HTTPS_REQUIRED` | Aus | Nur einschalten, wenn HTTPS schon vorbereitet ist. Sonst bleibt der Zugriff über HTTP gesperrt. |
| Vertrauenswürdige Vermittler | `FORWARDED_ALLOW_IPS` | 127.0.0.1 | Nur bei einem vorgeschalteten Server ändern. Seine interne IP hier eintragen. Mehrere IPs mit Komma trennen. Sonst 127.0.0.1 belassen. |
| Pfad zur Zertifikatsdatei | `PDC_TLS_CERT_PATH` | leer | Nur bei direktem HTTPS. Pfad zur vorhandenen PEM-Datei für den Browser. Die Datei bleibt auf dem Server. |
| Pfad zum privaten Zertifikatsschlüssel | `PDC_TLS_KEY_PATH` | leer | Nur den Dateipfad angeben. Der geheime Inhalt bleibt in der geschützten Schlüsseldatei außerhalb des Projekts. |
| Name im Zertifikat | `PDC_TLS_NAME` | leer | Beispiel fotos.example.org. Bei leerem Feld prüft PDC das Zertifikat gegen die Serveradresse. Der Name muss zum Zertifikat passen. |
| Privater Einstellungsordner | `PDC_CONFIG_DIR` | /volume1/docker/pdc-config | Enthält Einstellungen, den Passwortprüfwert und verschlüsselte Zugangsdaten. Vor einem Wechsel den ganzen Ordner geschützt übertragen. |
| Getrennter Schlüsselordner | `PDC_KEYS_DIR` | /volume1/docker/pdc-keys | Hier liegen die Schlüssel, mit denen PDC gespeicherte Auftrags- und Telegram-Daten lesen kann. Separat sichern. Nie als Fotoordner freigeben. |

## Anmeldung, Aufträge und Telegram

| Feld | Bedeutung |
|---|---|
| `WEB_USER` | Name für die Anmeldung im PDC. Ändert sich der Name, melde dich erneut an. |
| `WEB_PASSWORD` | Neues Passwort mit mindestens 16 Zeichen. Nur der Prüfwert und das dazugehörige Zufallssalz werden gespeichert. |
| `JOB_SECRET` | Bestätigt die Echtheit von Aufträgen zwischen den Diensten. Den automatisch erzeugten Wert kannst du beibehalten. |
| `TELEGRAM_BOT_TOKEN` | Zugang zum Telegram-Bot. Nur bei gewünschtem Versand angeben. |
| `TELEGRAM_CHAT_ID` | Empfänger der Meldung. Das kann eine Zahlenkennung oder ein mit @ beginnender Kanalname sein. |

Die beiden Speicherorte legst du über `PDC_CONFIG_DIR` und `PDC_KEYS_DIR` fest. Sichere beide getrennt. Zu einem neuen Speicherort müssen die vorhandenen Dateien mit korrekten Berechtigungen übertragen werden. [Zurück zur Anleitung](README.md).
