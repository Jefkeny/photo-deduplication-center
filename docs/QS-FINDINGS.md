# PDC 2.5.0 · Qualitätssicherung

**Stand 25. Dezember 2026 · Ausgangspunkt 2.4.0 LAN · Datenbankschema 4**

Die aktualisierte Anwendung wurde mit synthetischen Testbildern und eigens angelegten Testkonten unter Linux ausgeführt. Vor einem produktiven Einsatz ist die [Abnahme auf der DS920+](ABNAHME.md) offen. Die [Testprotokolle](TESTSTATUS.txt) enthalten auch die gezielt ausgelösten Ablehnungen.

## Änderungen und Ergebnisse

| ID | Prüfung | Ergebnis |
|---|---|---|
| 25-01 | Alle 56 Namen der bisherigen Managed-Vorlage sind in der Suche und in der [Feldübersicht](FELDER.md) zu finden. 25 Anwendungseinstellungen, 23 bisherige Docker-Parameter, fünf Zugangsfelder und drei durch die neue Ablage ersetzte Pfadangaben. Hinzu kommen zwei Docker-Ordner für Einstellungen und Schlüssel. | PASS, statisch und automatisiert |
| 25-02 | 155 automatische Tests einschließlich 19 neuer Tests für Einstellungen, Zugangsspeicher und Import. Ungültige Eingaben, fremde Herkunft, falsche Formularbestätigung, veraltete Bearbeitungsstände und aktive Aufträge geprüft. | PASS, Linux |
| 25-03 | Acht Bereiche im Chromium-Browser mit 320, 390, 844 und 1366 Pixel Breite. Feldsuche, Sprung zum Port, Zoom, Docker-Entwurf, Download, Verwerfen, Passwortwechsel und Neuanmeldung. | PASS, Browser mit emulierten Bildschirmgrößen |
| 25-04 | Das bisherige Passwort wird als gesalzener scrypt-Prüfwert gespeichert. Auftragsschlüssel und Telegram-Zugang liegen getrennt in authentifiziert verschlüsselten Dateien. Die Prüfroutine erkennt eine unvollständige Datei und verweigert ungeeignete Rechte. In den geprüften neuen Dateien, Exporten und Compose-Konfigurationen lagen die verwendeten Testgeheimnisse nicht im Klartext vor. | PASS in den getesteten Fällen |
| 25-05 | Compose 2.20.1 und 2.40.3 lösen die geprüften Varianten auf. Keine Klartextzugänge in den Dienstumgebungen, kein Docker-Socket. Getrennte Mounts je Rolle. Direkte HTTP- und HTTPS-Starts von Gunicorn mit temporären Testordnern und Zertifikatsprüfung. | PASS für Konfiguration und Prozesse. Docker-Laufzeit UNVERIFIED |
| 25-06 | Die Übernahme beider 2.4-Vorlagen wurde mit temporären Dateien geprüft. Docker-Aufruf, Hostrechte und NAS-Pfade wurden simuliert. Programm zur Ersteinrichtung, geschützte Dateien und erneute Compose-Auflösung wurden real ausgeführt. Alle 25 ausgegebenen Startwerte stimmten mit Web überein. | PASS mit den genannten Testgrenzen |
| 25-07 | Der Umstieg von 2.4 behielt Index, Merkmale und Paarentscheidung der Testdatenbank. Staging mit zwei aufeinanderfolgenden, bestätigten Übergaben sowie einem weiteren Test zwischen unterschiedlichen Linux-Dateisystemen. | PASS, Testkopien |
| 25-08 | Übertragung an einen echten Telegram-Bot, native Smartphones, Container-Build, NAS-Neustart, DSM-ACLs, reale Netzwerkisolation und Synology-Photos-Indizierung. | UNVERIFIED |

## Architektur und verbleibende Risiken

- **P0 · Berechtigung und Datenbestand.** Die Vertrauensgrenze umfasst DSM-Administrator, Docker-Administrator und laufenden Webdienst. Die Anwendung benötigt für die Bearbeitung der geschützten Zugangsdaten Zugriff auf beide Schlüssel. Die Webanwendung erhält keine Docker-Steuerung. Die tatsächlichen NAS-Rechte und die Trennung von Managed und Staging sind vor der produktiven Nutzung zu prüfen.
- **P1 · Zugangsdaten und Sicherungen.** Der geschützte Speicher schützt gegen das isolierte Auslesen der Einstellungsdateien. Werden Schlüssel und verschlüsselte Dateien gemeinsam entwendet, ist dieser Schutz aufgehoben. Private Dateien und Schlüssel separat sichern. Altdateien, alte Container und Snapshots können frühere Klartextwerte enthalten. Der Assistent entfernt keine Altdateien außerhalb der aktiv übernommenen Startdatei.
- **P1 · Verbindungsweg.** Bestehender direkter LAN-Zugriff über HTTP bleibt möglich. Für vertrauliche Eingaben HTTPS oder den eigenen SSH-Tunnel verwenden. Die Webanwendung erkennt HTTPS oder die lokale Browseradresse. Sie kann weder den SSH-Tunnel beweisen noch einen falsch konfigurierten Proxy korrigieren. Normale HTTP-Anmeldungen sind unverschlüsselt.
- **P1 · Inhalte der Startdatei.** Vor der manuellen Aktivierung den Entwurf auf richtige NAS-Ordner, Benutzer, Netz und Port prüfen. Ein Web-Entwurf erteilt keine Hostrechte. Die drei alten individuellen Geheimnisdateien wurden durch zwei verwaltete Ordner ersetzt. Der Import akzeptiert einfache einzeilige Werte und lehnt unbekannte oder mehrdeutige Einträge ab.
- **P1 · Kompatibilität.** Der Hostteil benötigt Python ab 3.9. Seine Syntax wurde für 3.9 geprüft, ausgeführt wurde er mit 3.12.16. Der Dienst verwendet weiterhin CPython 3.12. Die neuen Pakete sind mit SHA-256 für Linux x86-64 und ARM64 festgeschrieben. Ein nativer ARM64-Test und ein unabhängiges Sicherheitsaudit der gesamten Abhängigkeitskette stehen aus.
- **P2 · Ressourcen.** scrypt mit N = 131072, r = 8 und p = 1 benötigt für die Passwortprüfung ungefähr 128 MiB zusätzlich. Der Wert ergibt sich aus den Parametern. Die Messung mit 100.000 synthetischen Datensätzen betrifft ausschließlich die Vorbereitung einer Übergabe. Sie liefert keine Schätzung für den gesamten Fotobestand oder die Dauer auf der NAS.

## Nachvollziehbarkeit und Quellen

- [Felddefinitionen](../pdc/options.py), [Formulare](../pdc/settings_ui.py), [Validierung und Speicherung](../pdc/settings.py), [Zugangsverwaltung](../pdc/vault.py) und [Übernahmeskript](../scripts/einrichten.py)
- [Containerkonfiguration](../docker-compose.yml), [Tests für die Einstellungen](../tests/test_settings.py) und [Anleitungen](README.md)
- [Docker Engine und Rechte am Dienst](https://docs.docker.com/engine/security/), [Docker Compose und Geheimnisse](https://docs.docker.com/compose/how-tos/use-secrets/), [Docker Compose und Neuerstellung](https://docs.docker.com/reference/cli/docker/compose/up/)
- [OWASP zur Passwortspeicherung](https://cheatsheetseries.owasp.org/cheatsheets/Password_Storage_Cheat_Sheet.html) und [OWASP zum Umgang mit Geheimnissen](https://cheatsheetseries.owasp.org/cheatsheets/Secrets_Management_Cheat_Sheet.html)

