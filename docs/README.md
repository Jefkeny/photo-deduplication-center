# Photo Deduplication Center 2.5.0

**Einrichtung im Browser für die Synology DS920+ · 25. Dezember 2026**

Öffne nach der Installation **Einstellungen** in der oberen Menüleiste. Suche zum Beispiel nach „Port“, „Passwort“ oder „Zoom“. Neben jedem Feld stehen die Bedeutung und, soweit sinnvoll, ein Beispiel. Die Suche versteht auch die Namen aus der alten Startdatei. Ohne JavaScript kannst du die acht Bereiche über die Links öffnen.

| Was möchtest du tun? | Wo findest du es? |
|---|---|
| Bilder vergrößern oder nach einer Pause abmelden | Darstellung |
| Uhrzeit, Wochentag und Pausen ändern | Zeitplan |
| Empfindlichkeit und Arbeitsspeicher einstellen | Bildanalyse |
| Ordner schützen oder automatische Quarantäne einrichten | Ordnerschutz und Automatik |
| Benutzernamen oder Passwort wechseln | Anmeldung |
| Schlüssel für Dateiaktionen erneuern | Auftragsschlüssel |
| Telegram einrichten | Telegram und danach Docker und NAS |
| Port, IP, Ordner, Dienstkonto oder Zusatzdienste ändern | Docker und NAS |

**Beachte vor dem ersten Start** die einmalige Übernahme unten. Das bisherige PDC 2.4 verwendet eine andere Ablage für die Zugangsdaten. Die Bilddatenbank bleibt bei Schema 4. Die App ändert anlässlich dieses Updates keine Fotos. Ein eingerichteter Staging-Betrieb kann nach dem Start entsprechend der bisherigen Automatik reguläre Aufträge ausführen.

## 1. Von 2.4.0 aktualisieren

Diese Anleitung gilt für das bestehende Projekt `pdc` im Modus Managed. Für eine getrennte Importinstanz gilt [STAGING.md](STAGING.md). Verwende bei einem anderen Projektnamen deinen bisherigen Namen. Wer bisher 2.3 oder älter verwendet, sollte die Migration zuerst an einem gesicherten Teststand prüfen. Der direkte Umstieg wurde mit 2.4 getestet.

1. Beende offene Aufträge und stoppe im Container Manager alle PDC-Dienste. Falls eine automatische Quarantäne eingerichtet ist, zuerst den bisherigen Staging-Betrieb kontrolliert beenden.
2. Sichere den ganzen Projektordner **einschließlich der versteckten alten `.env`** und eventuell externer Geheimnisdateien an einem geschützten Ort. Sichere Datenbankordner, Quarantäne, Postausgang, Fotobestand und bei Staging die versteckten Zwischenordner und das Ziel. Prüfe, dass du diese Sicherung wieder öffnen kannst.
3. Entpacke die neue ZIP separat. Kopiere den Inhalt von `photo-dedup-center` in den Projektordner und ersetze die Programmdateien. Übernimm auch `.dockerignore`. Lass deine bisherige `.env` und alle Datenordner bestehen. Benutze die alte Compose-Konfiguration anschließend nur mit der alten Version.
4. Öffne eine SSH-Sitzung auf der NAS. Wechsle in den Projektordner, in dem das neue `Dockerfile` und die bisherige `.env` liegen. Der Pfad im Beispiel muss zu deinem Ordner passen.
5. Prüfe die vorhandene Konfiguration und führe dann die Einrichtung **einmal** aus. Du benötigst auf der NAS Python 3 ab 3.9 und Docker mit Compose v2. Die Bildverarbeitung und Verschlüsselung laufen mit dem Python aus dem Container. Ein Erstbau benötigt Zugriff auf das Basisimage und die festgelegten Python-Pakete.

```sh
cd /volume1/docker/photo-dedup-center
sudo python3 -I scripts/einrichten.py --pruefen
sudo python3 -I scripts/einrichten.py
```

Die erste Zeile mit `--pruefen` kontrolliert die Syntax der Startwerte. Sie prüft keine DSM-Rechte. Die zweite Zeile baut das Image einschließlich Selbsttests und richtet den privaten Speicher für das Dienstkonto ein. Wenn das identische 2.5.0-Image schon erfolgreich gebaut wurde, kannst du `--ohne-build` ergänzen. Das Hilfsprogramm übergibt die alten Zugangsdaten per Standardeingabe an einen einmaligen Container ohne Netzwerk und ohne Fotomount. Es prüft die gespeicherten Werte, bevor es die alte Startdatei durch eine neue ohne Zugangsdaten ersetzt. Bei einem Fehler die Meldung lesen und die vorhandenen Ordner erhalten.

**Du behältst dein bisheriges PDC-Passwort.** Fehlt ein gültiges Passwort bei einer neuen Einrichtung, fragt das Programm danach. Ein leerer Auftragsschlüssel wird automatisch erzeugt. Wenn die alte Datei Variablenverweise, doppelte Felder, unbekannte Optionen oder uneindeutige Anführungszeichen enthält, bricht der Import ab. Bei wörtlichen Dollarzeichen den tatsächlichen Wert in einfache Anführungszeichen setzen. Eine ungeschützte Kopie der alten Datei gehört weder in ein Supportforum noch in einen Chat.

6. Die bisherigen Ergänzungsdateien `compose.web-secret.yml`, `compose.jobs.yml` und `compose.secrets.yml` aus der Startkonfiguration herausnehmen. Externe Altdateien werden weder verschoben noch gelöscht. Bei direktem HTTPS und anderen weiterhin benötigten Ergänzungen die jeweils passenden Compose-Dateien in **allen** Befehlen angeben. In DSM die gespeicherte Projekt-YAML mit der Datei aus 2.5 abgleichen.
7. Starte das Projekt. Das folgende Beispiel bezieht sich auf Managed ohne zusätzliche Compose-Dateien. Die Übernahme aktiviert bei bisherigem `WRITE_ENABLED=true` das Writer-Profil. Der Webdienst, Scanner und jeder aktivierte Zusatzdienst müssen dasselbe 2.5.0-Image verwenden.

```sh
sudo docker compose -p pdc config --quiet
sudo docker compose -p pdc up -d --no-build --force-recreate
sudo docker compose -p pdc ps
```

8. Warte auf den Status `healthy`. Melde dich über eine geschützte Verbindung an. Öffne **Einstellungen → Docker und NAS**. Vergleiche die Ordner, den Port und die Dienste mit deiner bisherigen Installation. Prüfe unter **Protokolle** die Startmeldungen und unter **Übersicht** die Zahl deiner Bilder. Kontrolliere den Writer, bevor du neue Aufträge erteilst.

## 2. Sicher verbinden

Ein lokaler Port allein verschlüsselt keine Daten. Das gilt auch dann, wenn die FRITZ!Box den Port nicht ins Internet weiterleitet. Richte möglichst vor der Anmeldung HTTPS oder einen SSH-Tunnel ein. Der Zugriff auf PDC und die Docker-Bridge gehören in ein vertrauenswürdiges Netz. Keine öffentliche Portweiterleitung einrichten.

### Mit dem vorhandenen LAN-Port und einem SSH-Tunnel

Unter Windows eine PowerShell öffnen. Ersetze `BENUTZER` durch den für SSH freigegebenen DSM-Benutzernamen und beide Beispieladressen durch die tatsächliche NAS-Adresse. In diesem Beispiel lauscht Managed auf `192.168.10.2:8096`. Der Befehl läuft auf dem PC.

```powershell
ssh -N -L 127.0.0.1:18096:192.168.10.2:8096 BENUTZER@192.168.10.2
```

Prüfe den SSH-Hostschlüssel beim ersten Verbindungsaufbau. Lass das Fenster offen. Öffne im Browser **http://127.0.0.1:18096/**. Melde dich dort mit dem PDC-Konto an. Nach der Abmeldung schließt du den Tunnel mit Strg+C. Wenn PDC nur auf `127.0.0.1` der NAS lauscht, lautet der mittlere Teil `18096:127.0.0.1:8096`. Für Staging 18097 und 8097 verwenden.

PDC zeigt die Eingabefelder für Passwort, Auftragsschlüssel, Telegram und Änderungen am Ordnerschutz über HTTPS oder eine lokale Browseradresse an. PDC kann den Tunnel selbst nicht überprüfen. Öffne diese Adresse nur über einen von dir eingerichteten Tunnel oder auf dem lokalen Rechner. Bereits über unverschlüsseltes LAN-HTTP verwendete Passwörter bei Bedarf über einen geschützten Zugang erneuern.

### Direktes HTTPS ohne Reverse Proxy

Du brauchst ein Zertifikat im PEM-Format und die passende private Schlüsseldatei. Bewahre beide außerhalb des Projekts auf. Das Dienstkonto muss sie lesen können. Der Schlüssel gehört ausschließlich in seine geschützte Datei. Trage unter **Docker und NAS → HTTPS und Speicherorte** beide Pfade und den Namen aus dem Zertifikat ein. Schalte die HTTPS-Pflicht erst ein, wenn die Dateien und der Zugriff vorbereitet sind. Übernimm die Startdatei nach Abschnitt 3. Nutze anschließend für Managed beispielsweise die folgenden Befehle.

```sh
sudo docker compose -p pdc -f docker-compose.yml -f compose.https.yml config --quiet
sudo docker compose -p pdc -f docker-compose.yml -f compose.https.yml up -d --no-build --force-recreate
sudo docker compose -p pdc -f docker-compose.yml -f compose.https.yml ps
```

Öffne die Adresse mit `https://` und dem passenden DNS-Namen oder der zertifizierten IP. Ist das Zertifikat unbekannt oder der Name falsch, kläre die Ursache vor der Anmeldung. Bei einem HTTPS-Proxy stattdessen den Proxy für TLS nutzen. Den Host einschließlich Port weitergeben, die Protokollangabe selbst setzen und ausschließlich die tatsächliche Proxy-IP zulassen. Der Zugriff über Proxy und Zertifikatsprüfung ist auf dem Zielgerät separat zu testen.

## 3. Änderungen im Dashboard

1. **Einstellungen** öffnen. Bei Bedarf oben im Einstellungsmenü den gesuchten Begriff eingeben. Die vollständige Übersicht steht in [FELDER.md](FELDER.md).
2. Werte ändern und speichern. Die Darstellung gilt ab dem nächsten Aufruf. Der Scanner liest Zeitplan und Suchwerte vor neuen Durchläufen. Ein laufender Scan wird nicht nachträglich umgestellt. Prüfe nach geänderten Ordnerregeln oder geänderter Toleranz mit einem Vollscan weiter.
3. Für geschützte Änderungen das aktuelle PDC-Passwort noch einmal eingeben und das Häkchen setzen. Das bestehende Passwort, ein Token oder der Auftragsschlüssel werden niemals zurück ins Formular geladen. Ein Wechsel des Benutzernamens oder Passworts meldet alle Geräte ab.
4. Bei **Docker und NAS** erst den Entwurf speichern. Prüfe die orange markierten Änderungen. Die laufende Installation bleibt bis zur Übernahme unverändert.
5. Lade die Startdatei herunter. Für Managed heißt der Download `pdc.env`. Benenne ihn im Projektordner in `.env` um. Für Staging heißt der Download `pdc-staging.env` und der Name auf der NAS `.env.staging`. Achte auf den führenden Punkt und auf eine eventuell zusätzlich angehängte Dateiendung. Sichere vorher die aktive Datei. Zugänge befinden sich in keiner dieser neuen Startdateien.
6. Bereite neue Verzeichnisse, Netzwerk und Rechte in DSM vor. Stoppe vor Änderungen an Pfaden oder Diensten alle bisherigen Projektcontainer mit ihren bisherigen Profilen. Stelle danach das Projekt mit der neuen Startdatei wieder bereit. Ein einfacher Neustart übernimmt keine neuen Docker-Parameter. Wenn du einen Zusatzdienst abgeschaltet hast, prüfe, ob dessen alter Container wirklich gestoppt bleibt. Das Starten von Staging erfolgt gesondert nach [STAGING.md](STAGING.md).

Der Webcontainer erhält keinen Zugriff auf die Docker-Steuerung. Wer die Fotoquelle, das Dienstkonto oder den Schlüsselordner wechselt, muss die zugehörigen Daten, Besitzer und Rechte auf der NAS selbst vorbereiten. Wechsle niemals die Betriebsart einer bestehenden Datenbank. Für eine andere Bibliothek ein eigenes Projekt mit neuen privaten Ordnern einrichten.

### Telegram

Unter **Einstellungen → Telegram** Bot-Token und Empfänger angeben und bestätigen. Danach unter **Docker und NAS** den Versand einschalten und das passende Zusatzprofil auswählen. Erst das Neuerstellen der Dienste aktiviert einen bisher fehlenden Telegram-Dienst. Ein bereits aktiver Dienst liest neue Zugangsdaten vor dem nächsten Versand. Prüfe den Empfänger vor dem Speichern. Es können noch vorherige Statusmeldungen warten. Die Bildanalyse läuft weiter lokal. Der Telegram-Dienst hat keinen Foto- oder Indexmount.

### Passwort vergessen

Beende das betroffene Projekt vollständig. Im Projektordner das folgende Kommando ausführen. Für Staging `--staging` ergänzen. Das Programm fragt das neue Passwort zweimal verdeckt ab. Danach die Dienste wieder starten.

```sh
sudo python3 -I scripts/einrichten.py --passwort --ohne-build
```

## 4. Neuinstallation ohne alte Startdatei

1. Lege in DSM ein eigenes Dienstkonto ohne Administratorrechte an. Gib ihm nur Leserechte an den gewünschten Fotos. Gib ihm Schreibrechte an den drei PDC-Arbeitsordnern. Binde für persönliche Fotos nur den passenden Benutzerordner ein.
2. Lege für die Standardwerte die Ordner `/volume1/docker/photo-dedup-center/data`, `/volume1/docker/photo-dedup-center/outbox` und `/volume1/photo-quarantine` an. Prüfe die Leserechte am Fotoordner, üblicherweise `/volume1/photo`. Lege im Container Manager das Bridge-Netz `pdc` an, falls es noch fehlt.
3. Entpacke das Projekt. Ohne vorhandene `.env` fragt `sudo python3 -I scripts/einrichten.py` im Projektordner nur das benötigte Dienstkonto, die NAS-Adresse, den Fotoordner und ein neues PDC-Passwort ab. Der Anmeldename ist anfangs `admin`. Nutze mindestens 16 Zeichen. Die Vorgabe `127.0.0.1` ist für die Anmeldung per Tunnel vorgesehen. Für direkten LAN-Zugriff die feste private NAS-Adresse angeben.
4. Starte Managed mit den Befehlen aus Schritt 7 in Abschnitt 1. Der Standardport ist 8096. Writer, automatische Quarantäne und Telegram sind zunächst aus. Die Vorlagen enthalten ausschließlich Docker-Startwerte. Eine vorhandene, individuell vorbereitete Startdatei erfordert bereits passende Werte für `PUID` und `PGID`.
5. Melde dich im Browser an und konfiguriere die weiteren Einstellungen. Beginne mit Testkopien. Für die separate Staging-Instanz gilt [STAGING.md](STAGING.md).

## 5. Private Dateien und Sicherung

| Speicherort bei Managed | Inhalt |
|---|---|
| `/volume1/docker/pdc-config/options` | Aktive Einstellungen der Anwendung |
| `/volume1/docker/pdc-config/ui` | Benutzername, Passwortprüfwert mit zufälligem Salz und Docker-Entwurf |
| `/volume1/docker/pdc-config/jobs` | Verschlüsselter Auftragsschlüssel |
| `/volume1/docker/pdc-config/telegram` | Verschlüsselter Bot-Token und Empfänger |
| `/volume1/docker/pdc-keys` | Getrennte Schlüssel für Aufträge und Telegram |

PDC nutzt scrypt für die Passwortprüfung und AES-256-GCM für die wieder benötigten Daten. Das Einrichtungsprogramm erstellt private Ordner mit Modus 700 und Dateien mit Modus 600. Der zusätzliche DSM-Berechtigungseintrag eines anderen Nutzers oder einer Gruppe kann den beabsichtigten Schutz beeinträchtigen. Prüfe die effektiven Berechtigungen in File Station. Die beiden Schlüsseldateien werden nur lesend in die jeweils zuständigen Container eingebunden.

**Beide Ordner getrennt und verschlüsselt sichern.** Wer beide Teile oder den laufenden Webdienst kontrolliert, kann technisch auch die wieder benötigten Geheimnisse nutzen. Die Verschlüsselung schützt insbesondere eine einzelne Kopie des Einstellungsordners. Sie schützt nicht vor einem kompromittierten NAS-Administrator. Die bisherige `.env` kann in Sicherungen, DSM-Snapshots, alten Containern und alten Dateikopien noch Klartext enthalten. Nach erfolgreicher Übernahme die Zugänge bei Bedarf erneuern. Ein neu gespeicherter Telegram-Token widerruft keinen alten Token beim Anbieter.

Für die Rückkehr zu 2.4 alle 2.5-Dienste stoppen. Stelle den gesicherten Stand von Projekt, damaliger Konfiguration, Datenbank und dazugehörigen Ordnern gemeinsam wieder her. Nach tatsächlichen Dateiaktionen vorher das Journal mit dem Fotobestand abgleichen. Eine ältere Datenbank allein versetzt verschobene Fotos nicht an ihren alten Ort.

## 6. Fotos vergleichen und prüfen

In Managed bleiben die Fotoquellen auch mit Writer schreibgeschützt. Ein bestätigter Quarantäneauftrag erzeugt eine Sicherungskopie. Das ausgewählte Bild bleibt im bisherigen Ordner. Das Verschieben aus einem isolierten Import ist ausschließlich im Staging möglich.

Bewege die Maus über die Vorschau. Ein Klick öffnet beide Fotos nebeneinander. Auf dem Smartphone stehen die Fotos übereinander. Antippen in dieser Vergleichsansicht öffnet die jeweilige Einzelvorschau. Die größeren Vorschauen haben bis zu 1.280 Pixel Kantenlänge. Die Originaldaten bleiben unverändert.

Grün markiert den Vorschlag zum Behalten. Rot kennzeichnet die zu prüfende Alternative. Fehlt ein belastbarer Qualitätsvorschlag oder würde ein geschützter Pfad rot markiert, bleiben die Rahmen neutral. Bei exakt gleichem Inhalt zeigt Grün die Referenz nach Ordnerpriorität und Pfad. Das ist bei identischen Bilddaten kein Qualitätsunterschied. Die Farbe löst keinen Auftrag aus. Die optionale Automatik in Staging folgt weiterhin den eigenen Regeln für exakte Duplikate.

## 7. Häufige Probleme

| Beobachtung | Hilfe |
|---|---|
| Die Seite zeigt keine Felder für Passwörter | HTTPS oder den Tunnel aus Abschnitt 2 verwenden. |
| Der Scanner blockiert eine Regeländerung | Aktive und wartende Aufträge zuerst abschließen. Unter Aufträge den Fortschritt prüfen. |
| Die Ansicht ist veraltet | Ein anderer Tab hat bereits gespeichert. Seite neu laden und die aktuellen Werte erneut prüfen. |
| Privater Ordner oder Schlüssel fehlt | Den ursprünglichen Einstellungs- und Schlüsselordner, Eigentümer, Rechte und Bibliothekskennung prüfen. Keinen neuen Schlüssel über vorhandene Dateien schreiben. |
| Neues Profil ohne Wirkung | Startdateinamen, Projektname und aktive Compose-Dateien prüfen. Die betroffenen Container neu erstellen. |
| Keine Einträge im DSM-Protokoll | In PDC unter Protokolle den Dienst auswählen. Bei Startfehlern zusätzlich Docker-Protokolle prüfen. |
| Nach einer Neuinstallation fehlen alte Fotos im Index | Richtigen Datenpfad und bisherige Bibliotheks-ID kontrollieren. Keine zweite Instanz mit derselben Datenbank starten. |

Weitere Nachweise stehen in [QS-FINDINGS.md](QS-FINDINGS.md), [TESTSTATUS.txt](TESTSTATUS.txt) und [ABNAHME.md](ABNAHME.md). Die [Modellquellen](SOURCES.md) bleiben dokumentiert.

