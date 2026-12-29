# GitHub Container Registry · PDC 2.0.0-rc.3

Alle Dienste laufen mit demselben Image `ghcr.io/jefkeny/photo-deduplication-center:2.0.0-rc.3`. Die [Projektdatei](../docker-compose.yaml) verwendet das feste Tag mit `pull_policy: missing`. Ein lokaler Build ist nicht erforderlich. Der Container Manager ruft beim ersten Start das passende Image ab. Die Fortschrittsanzeige kann mehrere Meldungen zur selben Schicht anzeigen.

[Einrichtung ohne SSH](README.md) · [Container-Paket](https://github.com/users/Jefkeny/packages/container/package/photo-deduplication-center) · [Workflow](../.github/workflows/publish.yml) · [Ergebnisse](https://github.com/Jefkeny/photo-deduplication-center/actions/workflows/publish.yml)

Der [Veröffentlichungslauf für 2.0.0-rc.2](https://github.com/Jefkeny/photo-deduplication-center/actions/runs/52625569614) hat beide Plattformen und den anonymen Pull bestätigt. Der Image-Index hat den Digest `sha256:7a703794ac71cd03f75e1cc2a67abd7c45b5e0865c21a04bec21a1ce6419aeeb`.

## Prüfen

- Bei `pull access denied for pdc-local` wird noch eine alte Compose-Datei verwendet. Prüfe die Projektansicht in DSM.
- Bei `unauthorized` oder `denied` für GHCR die Sichtbarkeit des Pakets und den exakten Namen prüfen. Die Sichtbarkeit des Repositorys allein reicht nicht aus.
- Bei `manifest unknown` den erfolgreichen Abschluss der Veröffentlichung prüfen. Vorgesehen sind Linux AMD64 und ARM64.
- Ein erfolgreicher Download bestätigt die Erreichbarkeit der Registry. Die Initialisierung erfolgt danach im Dienst `setup`.

## Bestehende Installationen

Ein bestehendes Projekt aus der direkten Container-Manager-Vorlage 2.0.0-rc.2 kann nach der [Anleitung](README.md) mit denselben Daten weitergeführt werden.

Die separate Variante mit `scripts/host.py` verwendete einzelne Dateien als Einbindungen. Die neue Container-Manager-Vorlage bindet private Verzeichnisse ein. Diese Datenstrukturen sind nicht direkt austauschbar. Bei einem fehlgeschlagenen Erststart einen neuen leeren Projektordner für die Abnahme verwenden. Frühere Konfiguration, Quarantäne, Datenbanken und Schlüssel zunächst unabhängig sichern. Eine bestehende Installation mit Aufgabenplaner bleibt bei der [Host-Variante](HOST.md).

## Veröffentlichung

Der Workflow prüft die Prüfsummen, beide Installationsverfahren und die Anwendung. Auf GitHub laufen getrennte Builds für AMD64 und ARM64. Vor der Veröffentlichung prüft das Skript [gui_containers.sh](../tests/gui_containers.sh) einen leeren Projektordner, Formularanmeldung über HTTP, erneutes Erstellen der Container und die Einbindungen einer zweiten Testinstallation. Erst nach den Plattformprüfungen wird das gemeinsame Manifest veröffentlicht. Der letzte Schritt prüft den Abruf mit leerer Docker-Anmeldung. Die Anwendung benötigt keine Registry-Zugangsdaten in der `.env`.

[GitHub Container Registry](https://docs.github.com/en/packages/working-with-a-github-packages-registry/working-with-the-container-registry) · [Startreihenfolge](https://docs.docker.com/compose/how-tos/startup-order/) · [Bind-Mounts](https://docs.docker.com/reference/compose-file/container-spec/#volumes) · [Lizenzhinweise](LIZENZEN.md)
