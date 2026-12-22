# Aktualisieren und zurückgehen

**Vor jedem Update** eine Sicherung machen ([Daten, Schlüssel und Sicherungen](data.md)): Migrationen bringen die Datenbank von selbst auf die neue Version und lassen sich nicht zurücknehmen.

Nach dem Update startet die neue App, migriert die Datenbank (jeder Schritt in einer eigenen Transaktion) und antwortet auf `/health`; Caddy wartet auf sie. Hintergrundaufträge, die der Neustart unterbrochen hat (Nachrichtenversand), zeigt die App an; sie werden von Hand fortgesetzt, damit niemand eine Nachricht doppelt bekommt.

Auch die Dateien auf dem Server gehören zur Version: Wer kein Git nutzt, holt mit einem neuen Image auch `compose.yaml` und `caddy/Caddyfile` neu (mit dem Mailserver auch `compose.mail.yaml` und `caddy/mail.caddy`), immer alle zusammen.

## Ein Server, der selbst baut (aus Git)

Der Server hat einen Git-Checkout des Repositorys und baut das Image dort (wie nach der [Installation](installation.md) mit `docker compose up -d --build`):

```sh
git pull
docker compose up -d --build
docker compose restart caddy
```

Die letzte Zeile zählt, wenn sich `caddy/Caddyfile` geändert hat: Caddy liest die Datei nur beim Start, und `up -d` bemerkt die Änderung nicht.

**Zurückgehen:** `git checkout <commit>` (ein Hash aus `git log --oneline`), dann `docker compose up -d --build`. Wieder zum neuesten Stand: `git checkout main && git pull`, dann neu bauen.

## Ein Server, der die veröffentlichten Images nimmt (ghcr.io)

Der einfachste Weg: Auf dem Server wird nichts gebaut. Jede Änderung von Version 1 (und von `main`) prüft und baut GitHub für amd64 und arm64 (auch Raspberry Pi oder ARM-Server) und veröffentlicht sie als `ghcr.io/qwertz098/vereinsheim-app`; das Image lässt sich ohne Anmeldung holen. In der `.env`:

```sh
REGISTRY=ghcr.io/qwertz098
TAG=v1        # Version 1; "latest" folgt dem Zweig main
```

Ohne `TAG` nimmt compose `latest`, das dem Zweig main folgt: für Version 1 `TAG=v1` setzen. Dann, beim ersten Start und bei jedem Update:

```sh
docker compose pull && docker compose up -d && docker compose restart caddy
```

**Zurückgehen:** Jedes Image trägt auch den Tag `sha-<commit>` (die ersten sieben Zeichen des Commits, aufgeführt auf der Seite des Pakets bei GitHub). `TAG=sha-<commit>` setzen, dann `docker compose pull && docker compose up -d`; `TAG=v1` wieder setzen, um Version 1 zu folgen.

## Ein Server, der Images aus der eigenen Registry nimmt

Ein Rechner mit dem Checkout baut, der Server holt nur. Unter Windows:

- `start.bat` holt den neuesten Stand, aktuelle Basis-Images, baut neu und startet lokal neu. Lokale Änderungen halten es an (`git status` zeigt sie); `set NO_PULL=1` startet den Stand, wie er ist.
- `deploy.bat <host> <port>` baut das Image und lädt es zweimal in die eigene Docker-Registry (`registry:2`): als `:latest` und als `:<commit>`, den kurzen Commit-Hash, zum Zurückgehen. `deploy-verknuepfung.bat` legt dafür eine Verknüpfung auf den Desktop.
- Eine Registry, die nur HTTP spricht, muss in Docker Desktop unter *Settings › Docker Engine* › `"insecure-registries"` stehen (auf dem Server in `/etc/docker/daemon.json`); das Skript prüft das und sagt es.

Der Server braucht `REGISTRY=<host>:<port>` in der `.env` und die Dateien, die unter [Installation](installation.md#erster-start-auf-einem-server) stehen. Dann:

```sh
docker compose pull && docker compose up -d && docker compose restart caddy
```

**Zurückgehen:** `TAG=<commit>` in die `.env` schreiben (den Hash, den `deploy.bat` ausgegeben hat), dann `docker compose pull && docker compose up -d`. `TAG` wieder entfernen, um `latest` zu folgen.

## Wenn die ältere Version die Datenbank verweigert

Eine ältere Version verweigert eine Datenbank, die eine neuere schon migriert hat („Datenbank neuer als dieses Programm“). Dann die Sicherung von vor dem Update zurückspielen oder wieder nach vorn gehen.

## Basis-Images

Das Image baut auf `python:3-slim` und `node:lts-alpine` (mitlaufende Tags, Konventionen Abschnitt 2), Caddy ist `caddy:2-alpine`. Jeder Bau nimmt deren neuesten Stand; `docker compose pull` holt das neueste Caddy (und den Mailserver, falls genutzt).
