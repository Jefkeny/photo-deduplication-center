# Prüfbericht · Photo Deduplication Center 2.3.0 LAN

**24. Dezember 2026 · Formularanmeldung und Sitzungsverwaltung**

Die Webanwendung wurde mit Gunicorn lokal geprüft. Eine Betriebsfreigabe für eine konkrete Synology ist erst nach der [Geräteabnahme](../ABNAHME.md) möglich.

| Prüfbereich | Status | Nachweis |
|---|---|---|
| Anmeldefenster | PASS · Chromium und WSGI | Die Startseite liefert das Anmeldeformular mit HTTP 200. Der Browser erhält keine Basic-Aufforderung. Eine Basic-Kopfzeile allein gewährt keinen Zugang. |
| Bedienung | PASS · Chromium | Anmeldung, Passwortanzeige, verständlicher Fehler bei falschen Daten, Navigation und Abmeldung einschließlich Zurück-Taste. Anmeldung und Abmeldung funktionieren auch ohne JavaScript. Keine externen Seitenressourcen. |
| Zeitablauf | PASS · Browser und WSGI | Einminütiger Inaktivitätstest im Browser mit tatsächlicher Wartezeit. Standardfrist und achtstündige Obergrenze mit kontrollierter Uhr im Test. Vorschauen und Healthchecks verlängern die Sitzung nicht. |
| Schutz der Fotos | PASS · Linux | Ein direkter Aufruf der Vorschau ohne gültige Sitzung wird abgewiesen. Vollscan mit Testkopien, Bildvorschau nach Anmeldung und identische Dateiprüfsummen nach dem Test. |
| Authentifizierung | PASS · Testfälle | Eigene Kennungen vor und nach Anmeldung. Ungültige Formulartoken und falsche Herkunft abgewiesen. Getrennte Sitzungen, Begrenzung falscher Eingaben und Abmeldung geprüft. |
| Sitzungsende | PASS · Testfälle | Eine abgemeldete oder abgelaufene Kennung ist serverseitig ungültig. Änderung der Passwortdatei und Zurücksetzen des Sitzungsspeichers führen im Test zur Neuanmeldung. |
| HTTP und HTTPS | PASS · Linux | Anmeldung per Formular, Fehlerfall, Abmelden und Zugriffsschutz jeweils über Loopback geprüft. Bei HTTPS zusätzlich Secure-Cookie und Prüfung des Zertifikatsnamens. |
| Vorversionen | PASS · Testbibliothek | Direkter Wechsel von 2.1.0 und 2.2.0 auf 2.3.0 mit Schema 3. Zwei Cache-Treffer, unveränderte Vektoren und gespeicherte Entscheidung je Lauf. |
| Docker-Konfiguration | PASS · statisch | Compose 2.20.1 und 2.40.3 mit je zehn Varianten. Feste CPU-Quoten entfallen weiterhin. RAM-Limits, Logrotation, LAN-Bindung und Startprotokolle erhalten. |
| Docker auf DSM | UNVERIFIED | Kein lokaler Docker-Daemon, kein Test auf der DS920+. Gerätespezifische Berechtigungen, reale Bridge und DSM-Neustart sind offen. |

## Hinweise für den Betrieb

- **P1 · Transport.** HTTP bleibt für bestehende LAN-Installationen verfügbar und bietet keine Vertraulichkeit. Für den Schutz von Passwort, Bildern und Sitzung HTTPS aktivieren. Ein eigener Hostname trennt die Cookies besser von anderen NAS-Diensten als eine eigene Portnummer.
- **P2 · Einzelprozess.** Die Sitzungen liegen lokal im Arbeitsspeicher eines Web-Workers. Diese Konfiguration beibehalten. Nach einem Neustart ist eine neue Anmeldung erforderlich. Die Scan- und Bilddaten bleiben im bisherigen Speicher.
- **P2 · Bedienung.** Ohne JavaScript wird eine abgelaufene Sitzung bei der nächsten Anfrage sichtbar. Die serverseitige Prüfung bleibt aktiv. Auf geteilten Endgeräten abmelden.
- **P2 · Wartung.** Paketversionen der Python-Abhängigkeiten und Bildmodelle wurden beibehalten. Die frühere Bewertung einschließlich des Pillow-Hinweises steht im [historischen Prüfbericht](../archiv-2.2/QS-FINDINGS.md). Die damaligen Messwerte und Basic-Auth-Tests beschreiben den früheren Stand.

## Nachweise und Referenzen

[TESTSTATUS.txt](TESTSTATUS.txt) enthält die Ergebnisse. [README.md](../README.md) beschreibt Update, Anmeldung und Fehlersuche.

- [OWASP · Sitzungsverwaltung](https://cheatsheetseries.owasp.org/cheatsheets/Session_Management_Cheat_Sheet.html)
- [OWASP · Schutz von Login-Formularen](https://cheatsheetseries.owasp.org/cheatsheets/Cross-Site_Request_Forgery_Prevention_Cheat_Sheet.html)
- [OWASP · Fehlermeldungen bei der Anmeldung](https://cheatsheetseries.owasp.org/cheatsheets/Authentication_Cheat_Sheet.html)
- [MDN · Set-Cookie](https://developer.mozilla.org/en-US/docs/Web/HTTP/Reference/Headers/Set-Cookie)
- [RFC 6265 · Cookie-Grenzen](https://www.rfc-editor.org/rfc/rfc6265.html#section-8.5)
