# Aktualisieren und zurückgehen

## Auf dem Rechner, der baut (Windows)

- `start.bat` holt den neuesten Stand des Repositorys, aktuelle Basis-Images, baut neu und startet neu. Lokale Änderungen halten es an (`git status` zeigt sie); `set NO_PULL=1` startet den Stand, wie er ist.
- `deploy.bat <host> <port>` baut das Image und lädt es zweimal in die eigene Docker-Registry (`registry:2`): als `:latest` und als `:<commit>`, den kurzen Commit-Hash, zum Zurückgehen. `deploy-verknuepfung.bat` legt dafür eine Verknüpfung auf den Desktop.
- Eine Registry, die nur HTTP spricht, muss in Docker Desktop unter *Settings › Docker Engine* › `"insecure-registries"` stehen (auf dem Server in `/etc/docker/daemon.json`); das Skript prüft das und sagt es.

## Auf dem Server

Mit `REGISTRY=<host>:<port>` in der `.env`:

```sh
docker compose pull && docker compose up -d
```

Die neue App startet, bringt die Datenbank auf ihren Stand (Migrationen laufen von selbst, jede in einer eigenen Transaktion) und antwortet auf `/health`; Caddy wartet auf sie. Hintergrundaufträge, die der Neustart unterbrochen hat (Nachrichtenversand), zeigt die App an, sie werden von Hand fortgesetzt, damit niemand eine Nachricht doppelt bekommt.

**Vor einem Update** eine Sicherung machen ([Daten, Schlüssel und Sicherungen](data.md)): Eine Migration lässt sich nicht zurücknehmen.

## Zu einer früheren Version zurück

1. `TAG=<commit>` in die `.env` schreiben (den Hash, den `deploy.bat` ausgegeben hat, oder einen aus `git log --oneline`).
2. `docker compose pull && docker compose up -d`.

Eine ältere Version verweigert eine Datenbank, die eine neuere schon migriert hat („Datenbank neuer als dieses Programm“). Dann die Sicherung von vor dem Update zurückspielen oder wieder nach vorn gehen (`TAG` entfernen). Ohne `TAG` in der `.env` folgt der Server wieder `latest`.

## Basis-Images

Das Image baut auf `python:3-slim` und `node:lts-alpine` (mitlaufende Tags, Konventionen Abschnitt 2), Caddy ist `caddy:2-alpine`. Neu bauen (`start.bat`, `deploy.bat`) nimmt deren neuesten Stand; `docker compose pull` auf dem Server holt das neueste Caddy.
