# Persönliche Abnahme · PDC 2.0.0-rc.4

**Nur mit einem neuen Testbestand.** Die folgenden Schritte sind ein Prüfplan auf dem Zielgerät. Noch kein Schritt gilt dort als bestanden. Notiere Datum, DSM- und Container-Manager-Version, CPU-Architektur, verfügbaren Speicher, Status und Nachweis. Vergleiche bei Dateiaktionen die SHA-256-Werte aller Bestandteile vorher und nachher. Bei Abweichungen sofort pausieren.

## Kleine Testbibliothek

- Lege in Main zwei Kopien von A unter verschiedenen Namen und ein anderes Bild B ab.
- Lege in Secondary eine identische Kopie von A, eine verkleinerte Kopie von B, zwei unterschiedliche Serienbilder und eine neue Aufnahme C ab.
- Ergänze in einem eigenen Ordner ein zusammengehöriges HEIC/MOV-Paar, ein RAW/JPEG-Paar mit XMP und eine unlesbare Testdatei. Bewahre die unveränderten Vorlagen außerhalb aller eingebundenen Pfade auf.
- Beginne ohne Secondary-Automatik. Für die spätere Prüfung von Verschiebungen nutze eine getrennte Testinstallation mit SECONDARY_RO=false und nur entbehrlichen Kopien. Halte die Löschfrist immer auf 0. Die Schutzfrist beträgt standardmäßig 60 Minuten. Du kannst sie für den Test nach abgeschlossenen Kopiervorgängen auf eine Minute setzen. Die Frist berücksichtigt auch die letzte Änderung am Dateieintrag.

## Soll-Ergebnisse

| ID | Schritt | Erwartung | Status auf dem Zielgerät |
|---|---|---|---|
| A01 | Die Vorlage mit einem eigenen Testport installieren | GHCR-Download ohne lokalen Build, ein Docker-Projekt, einmalig `setup` mit Exit-Code 0, vier laufende Dienste, keine fehlende Outbox-Variable. Web und Scanner sehen Main und Secondary nur lesend. Writer sieht Main nur lesend. Bei Import sind Ziel und Quarantäne separat schreibbar. Secondary ist bei SECONDARY_RO=true schreibgeschützt. | UNVERIFIED |
| A02 | Browser privat öffnen, Code aus `config/ui/Einrichtungscode.txt` eingeben und Konto anlegen | Kein privater Bibliothekspfad vor dem richtigen Code. Danach eigene PDC-Anmeldung. Keine Bildvorschau ohne Sitzung. | UNVERIFIED |
| A02a | Code in zwei Fenstern eingeben und Abschluss doppelt anklicken | Nur ein aktives Formular und ein Konto. Zweites Fenster zeigt den Stand und wechselt zur Anmeldung. Nach Abschluss führen Zurück, Neuladen und alter Code zu keiner erneuten Einrichtung. | UNVERIFIED |
| A02b | Sofort anmelden und ersten Vergleich im Demoordner abwarten | Speichern und Fotovergleich sind erkennbar getrennt. Übersicht zeigt bei laufender Prüfung den Ladebalken. Mit den zwei Demo-JPEGs entsteht genau ein exaktes Paar. Beide Dateien bleiben unverändert. | UNVERIFIED |
| A02c | Nach Demo-Scan Projekt stoppen, sichern, auf eigene Testpfade mit `MAIN_RO=true` wechseln und Container neu erstellen | Bisheriges Konto funktioniert. Eigener Index ohne Demo-Treffer. Keine alten Aufträge oder automatischen Verschiebungen. Neustart behält den neuen Index. | UNVERIFIED |
| A02d | Bei einer separaten Demo mit Secondary vorübergehend `TARGET` leer lassen | `setup` stoppt. `data/setup.log` nennt die fehlende Angabe. Keine Folgedienste starten aus dem gestoppten Zustand. Nach Korrektur startet das Projekt. | UNVERIFIED |
| A02e | In der File Station die aktuellen Startmeldungen prüfen, danach den Scanner stoppen | Fünf private Logdateien. Bei gestopptem Scanner pausiert der Benachrichtigungsdienst. Anzeige im DSM-Protokoll getrennt prüfen. | UNVERIFIED |
| A03 | Manuell scannen und wiederholen | Main-Paare und quellübergreifende Vergleiche sichtbar. Kein Main-Foto verändert. Unveränderte Medien nutzen den Cache. | UNVERIFIED |
| A04 | Vergleich groß öffnen, Zoom verändern und Smartphone prüfen | Grün und Rot mit Beschriftung. Am Desktop nebeneinander, auf schmalem Display untereinander. | UNVERIFIED |
| A05 | Simulation aktivieren und exakte Secondary-Automatik einschalten | Vor Freigabe bleibt A am Ort. Nach Bestätigung verschwindet nur die passende Secondary-Kopie in die Quarantäne. Beide Main-Kopien bleiben. | UNVERIFIED |
| A06 | Anderen Inhalt unter dem alten Secondary-Namen anlegen, Rückgabe öffnen | Vergleich zeigt die aktuelle Datei. Abbruch ändert nichts. Nummerierte Wiederherstellung erhält beide Inhalte. Beim Folgescan keine erneute automatische Quarantäne des wiederhergestellten A. | UNVERIFIED |
| A07 | Ähnliche Bilder prüfen und beide behalten | Die markierten Aufnahmen sind geschützt. Ein neues zusätzliches Exemplar wird eigenständig bewertet. | UNVERIFIED |
| A08 | Eine identische Mehrdateigruppe und eine mit abweichender MOV- oder XMP-Datei prüfen | Nur die vollständige identische Gruppe kommt für die Standardautomatik infrage. Abweichende Bestandteile bleiben zusammen zur Prüfung. Defekte Dateien blockieren keinen anderen lesbaren Ordner. | UNVERIFIED |
| A09 | Offene Secondary-Vergleiche abschließen, zwei Unterordner für die Übernahme auswählen | Vorschau enthält nur diese Auswahl. Erst nach Bestätigung erscheint sie im festgelegten Ziel. Bei Namenskonflikten wird nichts überschrieben. | UNVERIFIED |
| A10 | Den Moduswechsel mit falschem und dann korrektem Passwort prüfen | Falsche oder fehlende Risikobestätigung ändert nichts. Die Schreibfreigabe erfordert einen gültigen Auftrag und die passende, neu angewandte Einbindung. Web und Scanner behalten den Leseschutz. | UNVERIFIED |
| A11 | Im freigegebenen Main bei einem exakten Paar das Original bestimmen | Ohne Auswahl bleibt das Paar erhalten. Nach Vorschau und Bestätigung wandert nur die andere Kopie in Quarantäne. Rückgabe prüfen und anschließend zu Manuell zurückkehren. | UNVERIFIED |
| A12 | Bei pausierter Arbeit einer Testquelle vorübergehend Leserechte entziehen, erreichbare Testquelle ergänzen, fortsetzen und erneut prüfen | Ausfall im Dashboard. Erreichbare neue Aufnahme wird erfasst, bisherige Entscheidungen bleiben. Alle Dateiaktionen bleiben gesperrt. Nach Rechtewiederherstellung vollständigen Abgleich abwarten. | UNVERIFIED |
| A13 | Einen Scan pausieren, fortsetzen und erst im Leerlauf die Container neu starten | Konto, Einstellungen, Index, Schutzentscheidungen und Journal bleiben erhalten. Keine ungeprüfte Wiederholung offener Schreibaufträge. | UNVERIFIED |
| A14 | Optional Telegram mit eigenem Testbot aktivieren | Nur Ereignisart und Anzahl kommen an. Keine Bilder, Dateinamen oder EXIF-Daten. | UNVERIFIED |
| A15 | Last erhöhen und Synology Photos parallel bedienen | Laufzeit, CPU, Spitzen-RAM, Speicherplatz und Photos-Reaktionszeit dokumentieren. Keine anhaltende Überlastung. Nachfolgende Läufe sparen Analysearbeit. | UNVERIFIED |

Für A12 den Scanner nach dem Einrichten der Störung wieder freigeben. Die Pause betrifft beide Arbeitsdienste. Ein nur umbenannter Bind-Quellordner kann für laufende Container weiterhin sichtbar sein. Ein echter Zugriffsausfall ist aussagekräftiger. Rechte ausschließlich an isolierten Testkopien ändern und vorher dokumentieren.

## Freigabegrenze

Bei einem überschriebenen Ziel, einer falschen Main-Bewegung, einer getrennten Aufnahme, einem unerklärten Journalrest, offenem Zugriff oder verlorener Schutzentscheidung ist der Test abzubrechen. Auch bei unklarer Zuordnung zu Alben oder ungetesteter Wiederherstellung bleibt die Produktivfreigabe offen.

Für eine Freigabe müssen die relevanten Prüfungen auf dem Zielgerät mit nachvollziehbaren Nachweisen bestehen. Telegram ist nur bei Nutzung erforderlich. Das endgültige Entfernen aus der Quarantäne wurde bewusst nicht freigegeben oder praktisch getestet. Lass die Aufbewahrung unbegrenzt.
