# Docker-Image aus GitHub Packages

PDC 2.0.0-rc.1 verwendet für Web, Scanner, Writer und Notify dieselbe Image-Version. Die NAS lädt die für ihren Prozessor passende Variante. Die Compose-Datei hat keinen `build:`-Block. Dockerfile, Python-Abhängigkeiten und Bildmodelle dienen der Erstellung des Images auf GitHub.

[Workflow und Status](https://github.com/Jefkeny/photo-deduplication-center/actions/workflows/publish.yml) · [Container-Paket](https://github.com/users/Jefkeny/packages/container/package/photo-deduplication-center) · [Docker Compose](../docker-compose.yaml)

## Download prüfen

Der [Veröffentlichungslauf](https://github.com/Jefkeny/photo-deduplication-center/actions/runs/52536958208) hat die Version mit und ohne Registry-Anmeldung abgerufen. Der geprüfte Digest des gemeinsamen Image-Index ist `sha256:1464e753b378c2675055ba75a1b003ee4685cae521ff1b55f975bf62f3b529d3`.

Prüfe zunächst, ob das Paket für deine Architektur veröffentlicht und erreichbar ist. Der Aufruf lädt nur das Image. Er startet keine Container und verarbeitet keine Bilder.

```bash
sudo docker pull ghcr.io/jefkeny/photo-deduplication-center:2.0.0-rc.1
```

Bei Erfolg steht das Image unter **Container Manager → Image**. Ein normaler Start nutzt ein vorhandenes Image derselben Version. Bei fehlendem Image lädt Compose es aus GHCR. Der Einrichtungsassistent prüft den Download beim Einrichten und vor dem Umstellen einer bestehenden Installation.

| Meldung | Prüfung |
|---|---|
| `pull access denied for pdc-local` | Eine alte Projektdatei wird verwendet. In der aktiven `docker-compose.yaml` muss unter `x-service` die vollständige GHCR-Adresse stehen. Das frühere ZIP enthält die lokale Variante. |
| `denied`, `unauthorized` oder `403` für GHCR | Veröffentlichung, Paketname und Sichtbarkeit prüfen. GitHub legt neue Container-Pakete standardmäßig privat an. Die Sichtbarkeit des Repositorys allein reicht nicht aus. |
| `manifest unknown` | Prüfe im Workflow, ob der Job zur Veröffentlichung des gemeinsamen Tags erfolgreich war. |
| `no matching manifest` | Prüfe `sudo docker info` und die im Paket veröffentlichten Plattformen. Ziel sind Linux amd64 und arm64. |
| Fehlender Ordner, fehlendes `layout.json` oder Schlüssel | Erst einmalig den Host-Assistenten ausführen. Docker braucht die vorbereiteten Einbindungen. |

## Schnellweg für das bereits entpackte Abnahme-ZIP

Wenn du die ursprüngliche Datei `PDC_2.0.0-rc.1_Abnahme.zip` verwendest und der Erststart wegen `pdc-local` scheiterte, kannst du die Originalskripte dieses ZIP weiterverwenden. Ersetze in der bestehenden `.env` die Zeile `PDC_IMAGE=pdc-local:2.0.0-rc.1` durch

```dotenv
PDC_IMAGE=ghcr.io/jefkeny/photo-deduplication-center:2.0.0-rc.1
```

Dein bisheriges `docker-compose.yaml` liest diese Variable für alle vier Dienste aus. Wenn die Ersteinrichtung noch fehlt, folge den Berechtigungsschritten der [Anleitung](README.md) und verwende im richtigen Projektordner `sudo python3 -I scripts/host.py setup`. Liegt bereits eine vollständige Einrichtung mit `config/layout.json` vor, nach Sicherung stattdessen `sudo python3 -I scripts/host.py reconfigure` ausführen. Verwende nur einen dieser beiden Befehle. In der neuen GitHub-Fassung steht die Image-Referenz unmittelbar in der YAML.

## Umstieg auf die Hostskripte aus GitHub

Verwende die geprüfte Fassung von `scripts/host.py` aus diesem Repository. Kontrolliere vor der Übernahme die Dateien und sichere den Projektordner. Die vorhandenen Laufzeitordner `config`, `keys`, `data`, `outbox` sowie deine eigene `.env` bleiben erhalten. Die ursprüngliche Compose-Datei einer bereits eingerichteten RC-Installation im Projektordner belassen. Der neue Assistent vergleicht sie mit der alten Vorlage und erzeugt danach die zur eigenen Installation passende neue Fassung.

1. Wenn du das alte ZIP nur entpackt und in DSM importiert hast, ist das meist eine **Ersteinrichtung**. Unter `config/layout.json` liegt dann keine Einrichtung. Im Projektordner `sudo python3 -I scripts/host.py setup` verwenden. Das Passwort für PDC legst du anschließend im Browser fest. Ein mitgelieferter Wert `PDC_IMAGE=pdc-local:2.0.0-rc.1` aus der alten RC wird beim Schreiben der Einstellungen entfernt.
2. Wenn `config/layout.json` und die zugehörigen Schlüssel bereits existieren, zuerst anstehende Aktionen abschließen und sichern. Mit `sudo python3 -I scripts/host.py reconfigure` wechselt der Assistent auf GHCR und behält die Bibliothekskennungen. Main startet wieder Manuell. Die ursprünglichen Pfade müssen weiterhin erreichbar sein.
3. Bei unvollständigen oder unklaren vorhandenen Daten keine zweite Initialisierung vornehmen. Bei einer Version 1.x weiterhin ein separates Testprojekt mit frischen Daten und eigenen Testkopien verwenden.

Der Assistent verlangt einen geschützten Projektordner und einen geschützten Skriptpfad. Die Befehle und die Rechte für die Ersteinrichtung stehen in der [Installationsanleitung](README.md). Der Name des Projekts wird aus der Installationskennung gebildet. Vermeide parallele Projekte mit denselben Pfaden.

## Für den Herausgeber

Der [Workflow](../.github/workflows/publish.yml) ist auf Änderungen an der Anwendung auf `main` und manuelles Auslösen über **Actions → PDC image → Run workflow** ausgelegt. Der Build ist für zwei native Linux-Runner vorgesehen. Die Modellprüfungen, Funktionstests und ein Start aller vier Dienste mit temporären Testordnern gehen der Veröffentlichung voraus. Erst wenn beide Plattformen erfolgreich waren, kombiniert der letzte Job die Plattform-Images unter dem gemeinsamen Versions-Tag. Prüfe sowohl das Manifest als auch den separaten Test des anonymen Downloads.

GitHub Actions nutzt das temporäre `GITHUB_TOKEN` mit den Berechtigungen `contents: read` und `packages: write`. In der Anwendung oder in der `.env` werden keine Registry-Zugangsdaten gespeichert. Für eine private Registry muss das Konto, unter dem Docker läuft, über einen gültigen GHCR-Zugang verfügen. Für einen allgemein zugänglichen Download eines neu veröffentlichten Pakets muss der Paketinhaber die Sichtbarkeit unter **Package settings → Change visibility** freigeben. Beachte die [Lizenzhinweise einschließlich offener Fragen zur binären Weitergabe](LIZENZEN.md).

Neue Releases erhalten einen eigenen Tag. Aktualisiere die Version in `pdc/__init__.py`, `scripts/host.py`, den Tests, der Compose-Vorlage und der Dokumentation gemeinsam. Die Datei `SHA256SUMS` umfasst die im Repository gespeicherten Dateien bis auf die Prüfsummendatei selbst.

[GitHub Container Registry](https://docs.github.com/en/packages/working-with-a-github-packages-registry/working-with-the-container-registry) · [Sichtbarkeit von Paketen](https://docs.github.com/en/packages/learn-github-packages/configuring-a-packages-access-control-and-visibility) · [Docker Compose und Pull-Policy](https://docs.docker.com/reference/compose-file/container-spec/#pull_policy)
