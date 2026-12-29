## Lizenzen

Für den eigenen Quellcode von Photo Deduplication Center (PDC) gilt die [BSD-3-Clause-Lizenz](../LICENSE). Sie erlaubt unter ihren Bedingungen die private und kommerzielle Nutzung, die Änderung und die Weitergabe. Für Bibliotheken, Bildmodelle und die Bestandteile des Docker-Images gelten jeweils eigene Lizenzen.

### Nutzung und Eigenverantwortung

Du entscheidest eigenverantwortlich über Installation, Konfiguration, Zugriffsrechte, Automatik und Dateiaktionen. Stelle sicher, dass du die ausgewählten Fotos verarbeiten darfst.

**Sichere deine Fotos unabhängig von PDC und teste die Wiederherstellung.** Probiere die Funktionen zuerst mit Kopien aus. PDC kann unterschiedliche Aufnahmen verwechseln und Duplikate übersehen. Prüfe deshalb Vorschläge und Ordner, bevor du Bilder verschiebst oder automatische Aktionen freigibst. Die Quarantäne ersetzt keine Datensicherung.

### Offene Lizenzfragen

**Prüfe selbst, welche Rechte du für deine Nutzung, Änderungen oder Weitergabe benötigst.** Kläre offene Fragen vorab mit den Rechteinhabern oder durch fachkundige Rechtsberatung. Verzichte im Zweifel auf die betroffene Nutzung oder Weitergabe, bis die Rechte geklärt sind. Diese Hinweise entbinden niemanden von eigenen gesetzlichen oder lizenzrechtlichen Pflichten.

- **Lokaler Betrieb.** Allein das Ausführen einer [GPLv2-Komponente](https://opensource.org/license/gpl-2-0) verpflichtet dich nicht, eigenen Quellcode zu veröffentlichen. Bei HEIC/HEVC können je nach Land und Einsatz zusätzlich [Patentrechte](https://www.x265.org/) zu prüfen sein.
- **HEIC-Unterstützung.** Der [Docker-Build](../Dockerfile) verwendet das Binärpaket von `pillow-heif`. Der Anbieter nennt dafür [GPLv2](https://github.com/bigcat88/pillow_heif/blob/master/LICENSES_bundled.txt), für den Python-Quellcode BSD-3-Clause. Ob die Lizenzen aller kombinierten Bestandteile eine Weitergabe des fertigen Images in der jeweiligen Form erlauben, ist nicht abschließend geklärt.
- **Weitergabe, auch kostenlos.** Prüfe die Lizenzen aller enthaltenen Komponenten. Je nach Lizenz und Art der Einbindung musst du zum Beispiel den zugehörigen Quellcode bereitstellen oder den Austausch von Bibliotheken ermöglichen. Siehe [GPLv2, Abschnitt 3](https://opensource.org/license/gpl-2-0) und [LGPLv3, Abschnitt 4](https://opensource.org/license/lgpl-3-0).

Bei Weitergabe des PDC-Quellcodes müssen Urhebervermerk, Lizenzbedingungen und Haftungsausschluss erhalten bleiben. Bei Weitergabe in Binärform gehören sie in die Dokumentation oder sonstige mitgelieferte Materialien. Das Dockerfile kopiert die [PDC-Lizenz](../LICENSE) ins Image. Die Namen der Rechteinhaber und Mitwirkenden dürfen nur mit deren vorheriger ausdrücklicher schriftlicher Erlaubnis zur Empfehlung oder Bewerbung abgeleiteter Produkte verwendet werden.

### Lizenzübersicht für PDC 2.0.0-rc.1

| Bestandteil | Lizenzangaben und Hinweise |
|---|---|
| [PDC-Quellcode](../LICENSE) | BSD-3-Clause |
| [Python 3.12](https://docs.python.org/3.12/license.html) und [Docker-Basisimage](../Dockerfile) | Python Software Foundation License 2.0 und weitere Python-Lizenzhinweise. Für die Debian-Pakete gelten jeweils eigene Bedingungen. |
| [NumPy 2.3.5](https://pypi.org/project/numpy/2.3.5/) | BSD-3-Clause. Das Binärpaket enthält weitere Lizenzhinweise, unter anderem für OpenBLAS und Laufzeitbibliotheken. |
| [opencv-contrib-python-headless 4.14.0.94](https://pypi.org/project/opencv-contrib-python-headless/4.14.0.94/) | [OpenCV](https://opencv.org/license/) unter Apache-2.0, Paketierung unter MIT. Für das enthaltene FFmpeg nennt das Paket LGPLv2.1. |
| [Pillow 13.0.0](https://pypi.org/project/pillow/13.0.0/) | MIT-CMU |
| [pillow-heif 1.9.0](https://pypi.org/project/pillow-heif/1.9.0/) | Quellcode unter BSD-3-Clause. Binärpaket laut Anbieter unter GPLv2. |
| [libheif 1.23.7, libde265 1.1.3 und x265 4.3](https://github.com/bigcat88/pillow_heif/blob/master/LICENSES_bundled.txt) | libheif und libde265 unter LGPLv3, x265 unter GPLv2. Quelle im Linux-Paket von pillow-heif 1.9.0 ist `LICENSES_bundled.txt`. |
| [Gunicorn 27.0.1](https://pypi.org/project/gunicorn/27.0.1/) | MIT |
| [cryptography 52.0.0-rc.1](https://pypi.org/project/cryptography/52.0.0-rc.1/) | Wahlweise Apache-2.0 oder BSD-3-Clause |
| [cffi 2.1.1](https://pypi.org/project/cffi/2.1.1/) | MIT-0 |
| [pycparser 3.12](https://pypi.org/project/pycparser/3.12/) | BSD-3-Clause |
| [MobileNetV2-12](https://huggingface.co/onnxmodelzoo/mobilenetv2-12) | [Apache-2.0](../models/LICENSE) laut ONNX Model Zoo |
| [BRISQUE-Modell und Skalierungsdaten](SOURCES.md) | Aus OpenCV Contrib 4.11.0 unter Apache-2.0. Beachte auch die [Hinweise der University of Texas at Austin](../models/NOTICE) zur Referenzimplementierung und zur Quellenangabe bei Forschungspublikationen. |

Die Tabelle umfasst die [direkten Python-Abhängigkeiten](../requirements.txt) und ausgewählte weitere Bestandteile. Maßgeblich sind die Lizenztexte der tatsächlich verwendeten Versionen. Die Übersicht deckt nicht sämtliche Bestandteile eines gebauten Images ab. Sie enthält keine Zusicherung, dass für deinen Einsatz alle Rechte vorliegen.

### Gewährleistung und Haftung

PDC wird im vorliegenden Zustand bereitgestellt. Die Rechteinhaber und Mitwirkenden garantieren weder einen fehlerfreien Betrieb noch bestimmte Erkennungsquoten, die Eignung für einen bestimmten Zweck oder den Schutz vor Datenverlust. Für Schäden, die du ausschließlich selbst verursachst, etwa durch eine falsche Ordnerauswahl oder eigene Änderungen, übernehmen sie keine Haftung. Die nachstehenden Ausnahmen bleiben auch hierbei unberührt.

Der [Haftungsausschluss der BSD-Lizenz](../LICENSE) gilt im Rahmen des anwendbaren Rechts. Für die Rechteinhaber und Mitwirkenden gilt bei Anwendung deutschen Rechts Folgendes.

- **Unberührt bleibt die Haftung** für Vorsatz und grobe Fahrlässigkeit, für Schäden aus der Verletzung von Leben, Körper oder Gesundheit, bei arglistigem Verschweigen eines Mangels und im Umfang einer übernommenen Garantie. Zwingende gesetzliche Ansprüche, insbesondere aus dem Produkthaftungsrecht und dem Verbraucherschutz, bleiben bestehen.
- In den übrigen Fällen haften die Rechteinhaber und Mitwirkenden **bei einfacher Fahrlässigkeit** nur, wenn sie eine wesentliche Vertragspflicht verletzen. Wesentlich ist eine Pflicht, deren Erfüllung den Vertrag erst durchführbar macht und auf deren Einhaltung die andere Vertragspartei regelmäßig vertrauen darf. Bei einfacher Fahrlässigkeit ist die Haftung für die Verletzung einer solchen Pflicht auf den bei Vertragsschluss vorhersehbaren, vertragstypischen Schaden begrenzt.
- Diese Regeln erfassen auch das Verhalten gesetzlicher Vertreter und Erfüllungsgehilfen. Sie gelten ebenso für Datenverlust, Wiederherstellungskosten und Betriebsunterbrechungen.

Die Hinweise ändern die Lizenztexte nicht und begründen keine zusätzlichen Haftungsansprüche. Gesetzliche Haftungserleichterungen bleiben unberührt.
