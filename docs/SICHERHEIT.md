# Sicherheit, Dateigruppen und Grenzen

## Ersteinrichtung im Container Manager

Nur der Einrichtungsdienst startet mit UID 0. Er hat kein Netzwerk, kein Docker-Socket und ausschließlich lesende Medienpfade. Seine zusätzlichen Linux-Rechte beschränken sich auf CHOWN, SETGID und SETUID. Er prüft die Einbindungen, richtet leere Docker-Verzeichnisse ein und legt vor der Einrichtung von Schlüsseln, Datenbank und Konto seine Root-Rechte ab. Lege das Projekt in einem privaten, vertrauenswürdigen Verzeichnis ohne Verknüpfungen ab. Prüfe DSM-ACLs separat. Der einmalige Code liegt während der Ersteinrichtung in `config/ui/Einrichtungscode.txt`. Nach der Kontoeinrichtung ist er ungültig.

Container Manager und Host-Skript sind getrennte Verfahren. Das Projekt ohne SSH prüft den signierten Auftrag beim erneuten Erstellen mit der passenden Einstellung von MAIN_RO. In der Host-Variante führt das Host-Skript den Wechsel durch.

## Was verändert werden darf

- **Manuell** lässt den Main-Mount bei Web, Scanner und Writer schreibgeschützt. Löschungen in der Hauptbibliothek erledigst du selbst außerhalb von PDC. Ein separat eingebundenes Ziel unter Main ist zum Hinzufügen neuer Dateien aus Secondary vorgesehen. Dort wird keine vorhandene Aufnahme ersetzt.
- **Automatisch** gibt dem Writer nach Risikobestätigung, Passwort, angewendeter Einbindung und Abgleich Schreibzugriff auf Main. Für Gruppen, die nur in Main oder nur in Secondary vorliegen, wählst du zuerst das Original. Prüfe danach die Vorschau. Die Bestätigung bezieht sich bei einer Gruppenwahl auf alle angezeigten Kopien. Für eine einzelne Entscheidung wähle den entsprechenden Paarvergleich.
- **Secondary gegen Main** verwendet im Standard nur Gruppen mit gleichen Inhalten und passenden Bestandteilen. Main ist die Referenz. Eine abweichende oder hochwertigere Variante in Secondary wird zur Prüfung angezeigt, sofern die Ähnlichkeitssuche sie findet. Im manuellen Main-Modus kann die Main-Variante nicht aussortiert werden. Bei freigegebenem Main kannst du im direkten Vergleich auch die Secondary-Variante behalten. Die spätere Übernahme ist eine separate Aktion.
- **Simulation** hält automatische Treffer zur Bestätigung an. Manuell bestätigte Aktionen und eine ausdrücklich aktivierte Löschfrist sind eigenständig. Für eine rein lesende Probe nur Main einbinden und keine Frist setzen.
- **GB-Grenze** summiert die anstehenden automatischen Quarantäneaktionen des abgeschlossenen Scans einschließlich Begleitdateien. Voreinstellung 100 GB, dezimal. Überschreitung verlangt eine Gesamtfreigabe. Für manuelle Aufträge folgt ohnehin eine Vorschau. Es gibt keine zusätzliche automatische Mengenfreigabe nach Bildzahl oder Prozentanteil. Technische Sperren, unvollständige Prüfungen und Schutzregeln gelten unabhängig vom Volumen.

## Vergleich und Qualitätsvorschlag

PDC berechnet SHA-256 über den vollständigen Dateiinhalt. Für Gruppen werden zusätzlich die Endungen und die Prüfsummen aller erkannten Teile verglichen. JPG und JPEG, TIF und TIFF sowie HEIC und HEIF gelten jeweils als gleichartige Endungen. Ein gleiches Hauptbild mit unterschiedlichen Begleitdateien ist keine vollständige Dublette.

Für dekodierbare Bilder nutzt PDC unter anderem einen Wahrnehmungshash, Farbwerte, CPU-Inferenz mit MobileNetV2 und bei bestimmten Motivtreffern eine geometrische Prüfung mit ORB. Das Verfahren bildet Kandidaten. Es kann Serienaufnahmen verwechseln und Ausschnitte, Bearbeitungen oder komprimierte Kopien übersehen. Eine Qualitätsempfehlung berücksichtigt Pixelzahl, BRISQUE, Schärfe und das Vorhandensein von EXIF-Daten. Ein Bild mit höherer Auflösung kann hochskaliert sein. Bei gleichem Inhalt ist die Wahl eine Ordnungsentscheidung. Eine Bewertung beweist weder Herkunft noch persönliche Bedeutung.

Die erweiterten Kategorien Metadaten, Auflösung, Kompression und Format sind anfangs ausgeschaltet. Jede neue Aktivierung erfordert eine Risikoannahme. Sie betreffen einzelne Secondary-Bilder gegen Main, keine Mehrdateigruppen. Eine automatische Auswahl erfordert zusätzliche Pixel-, Größen- und Qualitätsprüfungen. Auch dann können Unterschiede verloren gehen, vor allem bei Metadaten. Reine Motivähnlichkeit berechtigt nicht zur Quarantäne. Für die Abnahme diese Zusatzoptionen zunächst ausgeschaltet lassen.

## Formate und Sonderfälle

| Situation | Verhalten oder notwendiger Ausschluss |
|---|---|
| JPEG, PNG, WebP, HEIC/HEIF, AVIF und weitere lesbare Einzelbilder | Bildvergleich und Vorschau innerhalb der Decodergrenzen. Defekte, mehrteilige oder zu große Bilder können nur als Hash erfasst oder übersprungen werden. Standardgrenzen 40 Megapixel und 128 MiB je dekodierter Datei. |
| Kamera-RAW wie NEF, CR2, CR3, ARW oder DNG | Dateihash und Erkennung gleichnamiger Bestandteile. Keine RAW-Entwicklung, keine Qualitätsbewertung für das RAW selbst. Die mehrdeutige Endung `.raw` bleibt geschützt. |
| MOV, MP4, M4V, WebM und weitere Videos | Dateihash. Eine Videovorschau hängt vom Browser und Codec ab. Keine Video-KI und keine vollständige Videointegritätsprüfung. Ein plausibler Dateikopf beweist keine Abspielbarkeit. |
| Live Photo, RAW/JPEG, XMP, AAE und andere bekannte Begleiter | Gruppierung innerhalb desselben Verzeichnisses nach gleichem Grundnamen, auch `Bild.jpg.xmp`. Die Gruppe folgt gemeinsam. Bei ungewöhnlichen oder mehrfachen Hauptdateien bleibt sie geschützt. |
| Abweichende Namen, umbenannte oder getrennt gespeicherte Begleiter | Ein begrenzter Abgleich von Kennungshinweisen kann unsichere MOV-/Bildpaare sperren. Er erkennt keine beliebige Beziehung. Bei getrennten Ordnern, herstellerspezifischen Medienpaketen und unklaren Zuordnungen die ganze Quelle nur lesend verwenden oder aus dem Test ausschließen. |
| Apple Fotos, iPhoto, Aperture, Adobe Lightroom und Capture One | Paket- und Katalogendungen wie `.photoslibrary`, `.photolibrary`, `.aplibrary`, `.lrlibrary`, `.lrdata`, `.lrcat`, `.lrcat-data` und `.cocatalog` bleiben außen vor. Keine internen Kataloge als Fotoordner angeben. |
| Amazon Photos, iCloud Photos, Lightroom und andere synchronisierte Ordner | Bekannte Verzeichnisnamen erhalten Schutz. Die Liste steht in `pdc/core.py` und `scripts/host.py`. Lokalisierungen, beliebige Namen, Platzhalter und externe Katalogbeziehungen sind nicht sicher erkennbar. Nur vollständig lokal gespeicherte, isolierte Kopien nutzen. |
| Verlinkte, versteckte oder systemverwaltete Dateien | Symlinks werden nicht verfolgt, Mehrfachverknüpfungen bleiben gesperrt. `@eaDir`, `#recycle`, versteckte Ordner und bestimmte Systemordner werden ausgelassen. Unbekannte Dateitypen ohne Bezug zu einem unterstützten Namen werden ignoriert. |

Der über Einstellungen aktivierte Schutz einer normalen Secondary-Quelle ist eine Anwendungsregel. Der zugehörige Writer-Mount wird dadurch nicht automatisch neu eingebunden. Für einen unabhängig erzwungenen Schutz zusätzlich die Dateisystemrechte entziehen. Bei erkannten externen Quellnamen verlangt die Container-Manager-Variante SECONDARY_RO=true. Die optionale Host-Einrichtung erzeugt die schreibgeschützte Einbindung automatisch.

## Quarantäne und Rückgabe

1. **Beide behalten und schützen** merkt sich die konkrete Gruppe unter ihrem Pfad. Bei eindeutigem Umbenennen im selben Dateisystem kann PDC den Schutz anhand von Dateinummer und Inhalt mitnehmen. Eine neue dritte Datei bleibt eigenständig prüfbar.
2. **Quarantäne** legt Gruppen unter ihrer Quellenkennung und dem relativen Pfad ab. Die Standardaufbewahrung ist unbegrenzt. Für endgültiges Löschen sind eine positive Frist, ein eigener Schalter, Passwort und die Eingabe `ENDGÜLTIG LÖSCHEN` erforderlich. Eine Frist gilt auch für bereits vorhandene Einträge. In dieser Abnahme nicht einschalten.
3. **Wiederherstellen** zeigt die Quarantäne und bei einem Konflikt die aktuelle Datei. Wähle Nummerierung, den freien Originalnamen, einen anderen relativen Unterordner oder Abbrechen. Nach Erfolg erhält die Gruppe einen Schutz vor erneuter Quarantäne. Für Rückgaben in Main muss der Writer dort freigegeben sein.
4. **Übernahme** verschiebt nach Prüfung aller offenen Secondary-Vergleiche die gewählte Auswahl in das festgelegte Ziel. Trage einzelne relative Unterordner zeilenweise ein oder lasse das Feld leer. Bei mehreren Quellen wirkt dieselbe Liste auf alle ausgewählten Quellen. In der Vorschau alle Seiten kontrollieren. Unlesbare und extern geschützte Dateien bleiben zurück. Bei Konflikten stehen fortlaufende Nummerierung, Dateidatum in UTC mit Nummer, Herkunftsordner oder Überspringen zur Verfügung. Auch im Herkunftsordner wird kein vorhandener Name überschrieben.

## Sicherheitsstopp

Sobald PDC im laufenden Betrieb eine Quelle als ausgefallen erkennt, sperrt es sämtliche Dateiaktionen und verwirft wartende Aufträge. Erreichbare Quellen werden weiter inventarisiert. Eine zuvor befüllte, unerwartet leere Quelle wird vorsichtshalber als unvollständig behandelt. Die Übersicht und bei konfiguriertem Versand Telegram melden den Ausfall. Ein vollständiger Abgleich ist nach der Rückkehr erforderlich. Bei fehlenden Bind-Quellen schon beim Containerstart kann Docker selbst den Start verhindern. Dann muss zuerst der Hostpfad wieder verfügbar sein.

Der Writer kontrolliert vor einer Aktion Quelle, Unverändertheit, Freigabe und Ziele. Er kopiert zunächst alle Teile, synchronisiert und prüft die Kopien, veröffentlicht sie ohne Überschreiben und entfernt erst danach die Ausgangsdateien. Das ist kein einziger atomarer Vorgang über verschiedene Dateisysteme. Ein technischer Fehler kann bereits vollständig ausgeführte Gruppen, zusätzliche Kopien oder versteckte temporäre Dateien hinterlassen. Das Verfahren erhält Dateiinhalte und Änderungszeiten. Es überträgt keine verbindliche Kopie aller DSM-ACLs, Dateieigentümer, erweiterten Attribute, Freigabelinks oder Albumbeziehungen.

Bei einem Abbruch oder einer unbekannten Journalphase gilt folgendes Vorgehen.

1. PDC pausieren und parallele Änderungen verhindern. Bei Zweifeln die Container des Abnahmeprojekts anhalten. Unveränderten Stand einschließlich versteckter Dateien sichern.
2. Unter **Protokoll** Quellpfad, Journal-ID und Ziel kontrollieren. Lokale Dateinamen mit `.pdc-` und dieser ID gehören möglicherweise zum unterbrochenen Vorgang. Die Phasen `preparing`, `copied`, `published`, `retiring` und `purging` verlangen eine manuelle Prüfung.
3. Prüfsummen von Original, Kopie und Sicherung für **jeden Teil** vergleichen. Keine temporären Dateien auf Verdacht entfernen. Bei unklarem Bestand die Sicherung in einen getrennten Bereich wiederherstellen und den Stopp bestehen lassen.
4. Erst nach manueller Klärung und gesicherter Vollständigkeit den Stopp mit Passwort und `GEPRÜFT` quittieren und neu prüfen. Die Quittierung markiert offene Schritte als manuell geprüft. Sie repariert keine Dateien und legt keine fehlenden Quarantäneeinträge an.

## Betrieb und Datenschutz

Web und Scanner lesen die Medien. Nur der Writer kann freigegebene Pfade beschreiben. Scanner und Writer laufen ohne externes Netzwerk. Web ist über das konfigurierte Netz erreichbar. Notify kann mit explizit eingerichteten Zugangsdaten Telegram kontaktieren. Web besitzt zur Einrichtung auch Zugriff auf lokale Vorschaudaten und die erforderlichen Schlüssel. Eine vollständige Netzisolation des Webcontainers wird durch diese Fassung nicht erzwungen. Keine Daten einer privaten Bibliothek als Testdaten verwenden.

Das Passwort wird mit scrypt geprüft. Telegram-ID und Bot-Token liegen gemeinsam verschlüsselt vor. Die Schlüssel liegen getrennt von den Daten in `keys`. Ein Administrator mit Zugriff auf diese Daten und Schlüssel kann die Angaben entschlüsseln. Die Dateipfade im Index und im lokalen Journal sind sensibel. Eine Sicherung muss die zusammengehörigen Stände von `data`, `config`, `keys`, `outbox`, `.env`, `docker-compose.yaml`, Quarantäne und Medien umfassen. Für eine konsistente Dateisicherung zuerst alle vier Container stoppen. Schlüssel geschützt und separat verwahren. Die Quarantäne ist kein Backup.

PDC arbeitet auf Dateiebene. Es nutzt keine interne Synology-Photos-Datenbank. Ein Verschieben über den Writer kann trotzdem Indizes, Alben und Links in Fotoanwendungen verändern. Auch ein wiederhergestelltes Foto erhält nicht zwangsläufig seine frühere Albumzuordnung. Eine Freigabe für einen Produktivbestand setzt eine gesonderte Prüfung der betroffenen Anwendung voraus.
