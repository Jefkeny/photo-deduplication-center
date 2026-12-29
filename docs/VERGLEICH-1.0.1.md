# Historischer Funktionsvergleich · PDC 1.0.1

Dieser frühere Vergleich ist zur Orientierung beigefügt. Er enthält keine aktuelle Marktprüfung und keine Aussage über die Freigabe von PDC 2.0.

Wie unterscheiden sich die Programme bei der Fotosuche und im täglichen Betrieb? **✅** bedeutet dokumentiert, **—** bedeutet in den verlinkten Quellen nicht eindeutig belegt. Zusätze nennen Voraussetzungen oder Einschränkungen.

| Funktion | PDC 1.0.1 | Czkawka | Visual Similarity DIF | Duplicate Photo Cleaner | Duplicate Cleaner Pro | AllDup |
|---|:---:|:---:|:---:|:---:|:---:|:---:|
| Identische Fotos finden | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| Ähnliche Fotos finden | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| Verkleinerte Kopien erkennen | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| Bildausschnitte vergleichen | ✅ Vorschläge | — | ✅ | ✅ Detailauswahl | — | — |
| Bilder mit einem trainierten Modell vergleichen | ✅ | — | — | — | — | — |
| Bildqualität mit einem trainierten Modell bewerten | ✅ | — | — | — | — | — |
| Prüfergebnisse für spätere Suchen speichern | ✅ | ✅ | ✅ | — | ✅ | ✅ |
| Bedienung per Kommandozeile | ✅ Verwaltung | ✅ | ✅ Corporate | — | ✅ | ✅ |
| Regelmäßige Suche nach Zeitplan | ✅ Integriert | Extern | Extern, Corporate | — | Extern | Extern |
| Betrieb mit Docker | ✅ | ✅ Drittanbieter | — | — | — | — |
| Bedienung im Browser | ✅ | ✅ Drittanbieter | — | — | — | — |
| Quarantäne mit Wiederherstellung im Programm | ✅ Staging | — | — | Rückgängig-Funktion | — | — |
| Telegram-Statusmeldungen | ✅ Optional | — | — | — | — | — |
| Öffentlich verfügbarer Quellcode | ✅ | ✅ | — | — | — | — |

**Extern** bedeutet, dass ein separater Aufgabenplaner die Suche per Kommandozeile starten kann. Bei Czkawka ermöglicht ein separates Docker-Projekt den Zugriff auf die Desktop-Oberfläche im Browser. Die Rückgängig-Funktion von Duplicate Photo Cleaner betrifft umkehrbare Aktionen.

Der Vergleich beschreibt verfügbare Funktionen. Wie zuverlässig ein Programm ein bestimmtes Foto findet, hängt unter anderem von der Bearbeitung und den Sucheinstellungen ab. Es wurde kein gemeinsamer Genauigkeitstest durchgeführt.

<details>
<summary>Quellen zum Vergleich</summary>

- PDC 1.0.1 – damaliger Stand der Projektdokumentation. Die aktuelle Funktionsübersicht steht in der [README](../README.md).
- Czkawka – [Projekt und Quellcode](https://github.com/qarmin/czkawka), [Bildvergleich](https://github.com/qarmin/czkawka/blob/master/instructions/INSTRUCTION_KROKIET.md) und [Docker-Projekt von jlesage](https://github.com/jlesage/docker-czkawka)
- Visual Similarity Duplicate Image Finder – [Bildsuche](https://www.mindgems.com/products/VS-Duplicate-Image-Finder/VSDIF-Tutorials.htm) und [Corporate-Edition und Cache](https://www.mindgems.com/products/VS-Duplicate-Image-Finder/VSDIF-About.htm)
- Duplicate Photo Cleaner – [Bildsuche](https://www.duplicatephotocleaner.com/faq), [Detailvergleich](https://www.duplicatephotocleaner.com/sector-detail-scan) und [Handbuch für Windows](https://www.duplicatephotocleaner.com/files/DPC_User_Manual.pdf#page=55)
- Duplicate Cleaner Pro – [Bildmodus](https://www.duplicatecleaner.com/manual/image_mode__pro_.htm) und [Kommandozeile](https://www.duplicatecleaner.com/manual/command_line_parameters__pro_.htm)
- AllDup – [Bildvergleich](https://alldup.de/de/alldup/dokumentation/suchmethoden/aehnliche-bilder.php), [Prüfsummen-Datenbank](https://alldup.de/de/alldup/dokumentation/pruefsummen-datenbank.php) und [Kommandozeile](https://alldup.de/de/alldup/dokumentation/kommandozeile.php)

</details>
