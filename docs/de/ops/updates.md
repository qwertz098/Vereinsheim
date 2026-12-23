# Aktualisieren und zurückgehen

**Vor jedem Update** eine Sicherung machen ([Daten, Schlüssel und Sicherungen](data.md)): Migrationen bringen die Datenbank von selbst auf die neue Version; sie lassen sich nicht zurücknehmen. Die Ausnahme sind Datenbanken von Images, die älter sind als `sha-943af29` (22. Dezember 2026, 19:14 Uhr): Sie werden nicht umgewandelt, siehe [Wenn die neue Version die Datenbank verweigert](#wenn-die-neue-version-die-datenbank-verweigert).

Nach dem Update startet die neue App, prüft und migriert die Datenbank (jeder Schritt in einer eigenen Transaktion) und antwortet auf `/health`; Caddy wartet auf sie. Hintergrundaufträge, die der Neustart unterbrochen hat (Nachrichtenversand), zeigt die App an; sie werden von Hand fortgesetzt, damit niemand eine Nachricht doppelt bekommt.

Auch die Dateien auf dem Server gehören zur Version: Wer kein Git nutzt, holt mit einem neuen Image auch `compose.yaml` und `caddy/Caddyfile` neu (mit dem Mailserver auch `compose.mail.yaml` und `caddy/mail.caddy`), immer alle zusammen.

`--force-recreate` gehört zu jedem Update und zu jedem Zurückgehen: Es legt die Container neu an (die Daten liegen in Volumes und bleiben; die Seite ist einige Sekunden weg). Ohne es bemerkt Docker eine geänderte `caddy/Caddyfile` nicht. Und hat sich in `compose.yaml` das Netz geändert, verliert Caddy seine feste Adresse: Die App sieht dann statt der Adressen der Besucher nur noch die von Caddy, und `VH_ADMIN_NETS` kann sie nicht mehr unterscheiden. Prüfen lässt sich das mit `docker compose exec caddy hostname -i`: Eine der Adressen muss auf `.2` enden (Vorgabe `172.31.250.2`).

## Ein Server, der selbst baut (aus Git)

Der Server hat einen Git-Checkout des Repositorys und baut das Image dort (wie nach der [Installation](installation.md)):

```sh
git pull
docker compose up -d --build --force-recreate
```

**Zurückgehen:** `git checkout <commit>` (ein Hash aus `git log --oneline`), dann `docker compose up -d --build --force-recreate`. Wieder zum neuesten Stand: `git checkout main && git pull`, dann derselbe Befehl.

## Ein Server, der die veröffentlichten Images nimmt (ghcr.io)

Der einfachste Weg: Auf dem Server wird nichts gebaut. Jede Änderung auf dem Zweig `main` prüft und baut GitHub für amd64 und arm64 (auch Raspberry Pi oder ARM-Server) und veröffentlicht sie als `ghcr.io/qwertz098/vereinsheim-app`; das Image lässt sich ohne Anmeldung holen. In der `.env`:

```sh
REGISTRY=ghcr.io/qwertz098
TAG=v1        # Version 1
```

`v1` folgt Version 1. Ohne `TAG` nimmt compose `latest`, den neuesten Stand überhaupt; heute ist beides dasselbe, mit einer Version 2 trennt es sich. Dann, beim ersten Start und bei jedem Update:

```sh
docker compose pull && docker compose up -d --force-recreate
```

**Zurückgehen:** Jedes Image trägt auch den Tag `sha-<commit>` (die ersten sieben Zeichen des Commits, aufgeführt auf der Seite des Pakets bei GitHub). `TAG=sha-<commit>` setzen, dann `docker compose pull && docker compose up -d --force-recreate`; `TAG=v1` wieder setzen, um Version 1 zu folgen.

## Ein Server, der Images aus der eigenen Registry nimmt

Ein Rechner mit dem Checkout baut, der Server holt nur. Unter Windows:

- `start.bat` holt den neuesten Stand, aktuelle Basis-Images, baut neu und startet lokal neu. Lokale Änderungen halten es an (`git status` zeigt sie); `set NO_PULL=1` startet den Stand, wie er ist.
- `deploy.bat <host> <port>` baut das Image und lädt es zweimal in die eigene Docker-Registry (`registry:2`): als `:latest` und als `:<commit>`, den kurzen Commit-Hash, zum Zurückgehen. `deploy-verknuepfung.bat` legt dafür eine Verknüpfung auf den Desktop.
- Eine Registry, die nur HTTP spricht, muss in Docker Desktop unter *Settings › Docker Engine* › `"insecure-registries"` stehen (auf dem Server in `/etc/docker/daemon.json`); das Skript prüft das und sagt es.

Der Server braucht `REGISTRY=<host>:<port>` in der `.env` und die Dateien, die unter [Installation](installation.md#erster-start-auf-einem-server) stehen. Dann:

```sh
docker compose pull && docker compose up -d --force-recreate
```

**Zurückgehen:** `TAG=<commit>` in die `.env` schreiben (den Hash, den `deploy.bat` ausgegeben hat), dann `docker compose pull && docker compose up -d --force-recreate`. `TAG` wieder entfernen, um `latest` zu folgen.

## Wenn die neue Version die Datenbank verweigert

Bis zum Image `sha-943af29` (22. Dezember 2026, 19:14 Uhr) änderte sich die Datenbank ohne Migration. Der Datenbank eines älteren Images fehlen Teile der heutigen, und die App startet mit ihr nicht; ihr Protokoll (`docker compose logs app`) sagt auf Englisch „The database … was made by an earlier development version of Vereinsheim“ und nennt, was fehlt. Geändert wurde nichts. So geht es weiter:

1. Zurück zur bisher genutzten Version (*Zurückgehen* oben, mit ihrem Commit; ist er nicht bekannt, führt die Seite des Pakets bei GitHub die Images nach Tagen auf).
2. Dort eine Sicherung machen (*Einstellungen › Sicherung* oder `docker compose exec app python -m app.cli backup`) und die Mitgliederliste mit allen nötigen Spalten exportieren (*Auswertungen*), dazu den lesbaren Export (*Einstellungen › Sicherung*).
3. Die neue Version mit einem neuen, leeren Datenvolume starten (zum Beispiel unter einem anderen Projektnamen: `docker compose -p vereinsheim-neu …`) und die Mitglieder mit dem Listenimport übernehmen (*Einstellungen › Einrichten*). Einstellungen, Beiträge und alles Weitere werden neu eingegeben. Das alte Volume und die Sicherung aufheben, bis alles stimmt.

Die Sicherung eines solchen früheren Stands wird beim Testen und Zurückspielen aus demselben Grund abgelehnt; sie passt zu der Version, die sie erstellt hat. Die öffentliche Demo legt ihren Verein von selbst neu an.

## Wenn die ältere Version die Datenbank verweigert

Eine ältere Version verweigert eine Datenbank, die eine neuere schon migriert hat (ihr Protokoll sagt „The database has schema version …, this program knows up to …“). Das gilt auch für `sha-943af29` und das erste Image danach, obwohl ihre Tabellen gleich sind: Nur die Nummer der Datenbank ändert sich. Dann die Sicherung von vor dem Update zurückspielen oder wieder nach vorn gehen.

## Basis-Images

Das Image baut auf `python:3-slim` und `node:lts-alpine` (mitlaufende Tags, Konventionen Abschnitt 2), Caddy ist `caddy:2-alpine`. Jeder Bau nimmt deren neuesten Stand; `docker compose pull` holt das neueste Caddy (und den Mailserver, falls genutzt).
