# Installation

!!! tip "Docker ist neu für dich?"
    Diese Seite ist für jemanden, der sich mit Servern und der Befehlszeile auskennt. Für einen Rechner, oder wenige, die sich abwechseln, ist die [Desktop-App](desktop.md) viel einfacher; auf einen Server umziehen kann der Verein später immer noch.

## Voraussetzungen

- Ein Server mit Docker Engine und Docker Compose v2 (Linux, amd64 oder arm64), oder zum Ausprobieren ein Windows-Rechner mit Docker Desktop und Git for Windows.
- Klein reicht: ein CPU-Kern und 1 GB Arbeitsspeicher. Der App-Container ist standardmäßig auf 2 Kerne und 512 MB begrenzt (`VH_APP_CPUS`, `VH_APP_MEM`); auf einem Server mit einem Kern `VH_APP_CPUS=1` setzen.
- Für die öffentliche Seite (Aufnahmeportal, Bestätigungslinks): eine Domain, die auf den Server zeigt, und die Ports 80 und 443 aus dem Internet erreichbar; Caddy holt das Zertifikat selbst bei Let's Encrypt.
- Für die Verwaltung: ein Weg ins Netz des Servers, den Fremde nicht haben, ein WireGuard-VPN oder das LAN des Vereins (siehe [Die zwei Türen](#die-zwei-türen)).

## Erster Start unter Windows (zum Ausprobieren)

`start.bat` in einen leeren Ordner legen und doppelklicken. Es holt den Code, legt die `.env` aus `.env.example` mit einem frischen `VH_DATA_KEY` an, baut und startet die Container und öffnet <https://localhost:8443/admin>. Der Browser fragt einmal nach Caddys lokalem Zertifikat. Beim ersten Besuch fragt die Seite nach Benutzername und Passwort des ersten Verwaltungsnutzers.

Jeder weitere Start von `start.bat` holt den neuesten Stand und baut neu. `docker compose down` hält alles an; die Daten bleiben im Volume.

## Erster Start auf einem Server

1. Dateien holen, auf einem von drei Wegen ([Aktualisieren](updates.md) beschreibt sie):
    - **Veröffentlichte Images (ghcr.io):** nur `compose.yaml`, `caddy/Caddyfile` und `.env.example`, mit Mailserver zusätzlich `compose.mail.yaml` und `caddy/mail.caddy`, in denselben Ordnern; in der `.env` dann `REGISTRY=ghcr.io/qwertz098` und `TAG=v1`. Auf dem Server wird nichts gebaut.
    - **Der Server baut selbst:** `git clone https://github.com/qwertz098/Vereinsheim.git`.
    - **Images aus der eigenen Registry** (`deploy.bat`): nur `compose.yaml`, `caddy/Caddyfile` und `.env.example`, mit Mailserver zusätzlich `compose.mail.yaml` und `caddy/mail.caddy`, in denselben Ordnern; in der `.env` dann `REGISTRY=<host>:<port>`.
2. `cp .env.example .env` und ausfüllen ([alle Schlüssel](environment.md)):
    - `VH_DATA_KEY`: einen erzeugen mit
      `docker run --rm python:3-slim python -c "import base64,os;print(base64.urlsafe_b64encode(os.urandom(32)).decode())"`
      und eine Kopie außerhalb des Servers aufbewahren ([warum](data.md#der-datenschlüssel)).
    - `VH_SITE` (die Domain), `VH_PUBLIC_URL` (`https://` und die Domain), `VH_PUBLIC_BIND=0.0.0.0`, `VH_HSTS=on`.
    - `VH_ADMIN_BIND` (LAN- oder WireGuard-Adresse des Servers; mit dem [eigenen VPN von Vereinsheim](vpn.md) bleibt `127.0.0.1`), `VH_ADMIN_URL` (wie man die Adresse der Verwaltung eintippt).
3. `docker compose up -d --build` (oder mit veröffentlichten Images bzw. Images aus der eigenen Registry `docker compose pull && docker compose up -d --force-recreate`).
4. Die Verwaltung unter `https://<VH_SITE>:8443/admin` aus dem VPN oder LAN öffnen und den ersten Verwaltungsnutzer anlegen. Für Einrichtungen per Skript legen `VH_ADMIN_LOGIN` und `VH_ADMIN_PASSWORD` ihn stattdessen beim ersten Start an; das Passwort danach aus der `.env` entfernen (das Log warnt, solange es dort steht).

Wie die Container zusammenarbeiten, auch mit VPN, Mailserver und Docs: [Die Container im Überblick](containers.md).

`docker compose ps` zeigt beide Container als *healthy*, sobald sie laufen; `docker compose logs app` zeigt, was die App meldet.

## Die zwei Türen

Vereinsheim antwortet auf zwei Seiten, beide über Caddy:

| | Öffentliche Seite | Verwaltung |
|---|---|---|
| Adresse | `https://<VH_SITE>` (80/443) | `https://<VH_SITE>:<VH_ADMIN_PORT>/admin` (8443) |
| Lauscht auf | `VH_PUBLIC_BIND` | nur `VH_ADMIN_BIND` |
| Lässt durch | die Web-App und `/api/v1/public/*` (Aufnahmeportal, Bestätigungs- und Abmeldelinks, Aussehen des Vereins) | alles, auch Mitglieds- und Bankdaten |
| Größe einer Anfrage | 1 MB | 25 MB |

Caddy sagt der App, durch welche Tür eine Anfrage kam (`X-Vereinsheim-Site`, ersetzt, was der Client geschickt hat); die App verweigert jede Verwaltungsroute, die nicht durch die Verwaltungstür kommt, und ein zweites Mal, wenn die Adresse des Clients außerhalb von `VH_ADMIN_NETS` liegt. `/admin` auf der öffentlichen Seite zeigt nur, wo die Verwaltung erreichbar ist (`VH_ADMIN_URL`).

!!! warning "Docker geht an der Firewall des Servers vorbei"
    Ports, die Docker veröffentlicht, filtern `ufw` und ähnliche Regeln auf dem Server nicht. Die Bind-Adressen sind die eigentliche Grenze: auf einem Server im Internet nie `VH_ADMIN_BIND=0.0.0.0`.

## WireGuard oder LAN für die Verwaltung

Die Verwaltung enthält Bankdaten und ist nur aus einem Netz erreichbar, das der Verein in der Hand hat:

- **Im LAN des Vereins:** `VH_ADMIN_BIND` auf die LAN-Adresse des Servers setzen (z. B. `192.168.1.10`). Die Vorgabe von `VH_ADMIN_NETS` erlaubt die privaten Adressbereiche schon.
- **Über das eigene VPN von Vereinsheim** (von außen am einfachsten): ein WireGuard-Container neben der App, Einladungen per QR-Code und Sperren in der App. Zwei Zeilen in der `.env` und ein offener UDP-Port: [VPN](vpn.md).
- **Über ein selbst eingerichtetes WireGuard:** WireGuard auf dem Server einrichten (z. B. das Paket `wireguard-tools` der Distribution) mit einer Adresse wie `10.13.13.1`, `VH_ADMIN_BIND=10.13.13.1` setzen und jedem Vorstandsmitglied eine WireGuard-Konfiguration für Handy oder Rechner geben. Die Geräte im VPN müssen `VH_SITE` unter der WireGuard-Adresse finden, über den DNS-Server des VPN oder einen Eintrag in ihrer hosts-Datei, weil das Zertifikat auf diesen Namen ausgestellt ist. `VH_ADMIN_NETS` auf das Netz des VPN setzen (z. B. `10.13.13.0/24`), wenn sonst nichts erlaubt sein soll.

## Ports und Ressourcen

| Einstellung | Vorgabe | Hinweis |
|---|---|---|
| `VH_PUBLIC_BIND` | `127.0.0.1` | `0.0.0.0` auf einem Server |
| `VH_ADMIN_BIND`, `VH_ADMIN_PORT` | `127.0.0.1`, `8443` | WireGuard- oder LAN-Adresse |
| `VH_APP_CPUS`, `VH_APP_MEM` | `2`, `512m` | Grenzen des App-Containers |
| `VH_EDGE_NET` | `172.31.250` | privates Netz zwischen Caddy und App; nur ändern, wenn es mit einem eigenen kollidiert |

Der App-Container hat das Vierfache von Dockers normalem CPU-Gewicht, damit Klicks schnell bleiben, während Hintergrundarbeit (Beitragsläufe, Nachrichtenversand) läuft.
