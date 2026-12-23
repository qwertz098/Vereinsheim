# Installation

!!! tip "New to Docker?"
    This page needs somebody who knows servers and the command line. For one computer, or a few that take turns, the [desktop app](desktop.md) is much simpler; the club can still move to a server later.

## Requirements

- A server with Docker Engine and Docker Compose v2 (Linux, amd64 or arm64), or a Windows computer with Docker Desktop and Git for Windows to try it out.
- Small is enough: one CPU core and 1 GB of memory. The app container is limited to 2 cores and 512 MB by default (`VH_APP_CPUS`, `VH_APP_MEM`); on a one-core server set `VH_APP_CPUS=1`.
- For the public site (sign-up portal, confirmation links): a domain that points to the server, with ports 80 and 443 reachable from the internet; Caddy gets the certificate from Let's Encrypt by itself.
- For the administration: a way into the server's network that strangers do not have, a WireGuard VPN or the club's LAN (see [The two doors](#the-two-doors)).

## First start on Windows (trying it out)

Put `start.bat` into an empty folder and double-click it. It fetches the code, creates `.env` from `.env.example` with a fresh `VH_DATA_KEY`, builds and starts the containers and opens <https://localhost:8443/admin>. The browser asks once about Caddy's local certificate. On the first visit the page asks for the username and password of the first administrator.

Every later start of `start.bat` fetches the newest state and rebuilds. `docker compose down` stops everything; the data stays in the volume.

## First start on a server

1. Get the files, one of three ways ([Updates](updates.md) describes them):
    - **Published images (ghcr.io):** only `compose.yaml`, `caddy/Caddyfile` and `.env.example`, with the mail server also `compose.mail.yaml` and `caddy/mail.caddy`, in the same folders; in `.env` then `REGISTRY=ghcr.io/qwertz098` and `TAG=v1`. Nothing is built on the server.
    - **The server builds itself:** `git clone https://github.com/qwertz098/Vereinsheim.git`.
    - **Images from your registry** (`deploy.bat`): only `compose.yaml`, `caddy/Caddyfile` and `.env.example`, with the mail server also `compose.mail.yaml` and `caddy/mail.caddy`, in the same folders; in `.env` then `REGISTRY=<host>:<port>`.
2. `cp .env.example .env` and fill it in ([all keys](environment.md)):
    - `VH_DATA_KEY`: create one with
      `docker run --rm python:3-slim python -c "import base64,os;print(base64.urlsafe_b64encode(os.urandom(32)).decode())"`
      and keep a copy outside the server ([why](data.md#the-data-key)).
    - `VH_SITE` (the domain), `VH_PUBLIC_URL` (`https://` and the domain), `VH_PUBLIC_BIND=0.0.0.0`, `VH_HSTS=on`.
    - `VH_ADMIN_BIND` (the server's LAN or WireGuard address; with [Vereinsheim's own VPN](vpn.md) leave `127.0.0.1`), `VH_ADMIN_URL` (how people type the administration's address).
3. `docker compose up -d --build` (or, with published images or images from your registry, `docker compose pull && docker compose up -d --force-recreate`).
4. Open the administration at `https://<VH_SITE>:8443/admin` from the VPN or LAN and create the first administrator. For set-ups by script, `VH_ADMIN_LOGIN` and `VH_ADMIN_PASSWORD` create it at the first start instead; remove the password from `.env` afterwards (the log warns while it is there).

How the containers work together, also with VPN, mail server and Docs: [The containers at a glance](containers.md).

`docker compose ps` shows both containers as *healthy* once they run; `docker compose logs app` shows what the app says.

## The two doors

Vereinsheim answers on two sites, both served by Caddy:

| | Public site | Administration |
|---|---|---|
| Address | `https://<VH_SITE>` (80/443) | `https://<VH_SITE>:<VH_ADMIN_PORT>/admin` (8443) |
| Listens on | `VH_PUBLIC_BIND` | `VH_ADMIN_BIND` only |
| Passes | the web app and `/api/v1/public/*` (sign-up portal, confirmation and unsubscribe links, the club's look) | everything, including member and bank data |
| Request size | 1 MB | 25 MB |

Caddy tells the app which door a request came through (`X-Vereinsheim-Site`, replacing whatever the client sent); the app refuses every administration route that does not come through the administration door, and a second time when the client's address is outside `VH_ADMIN_NETS`. Opening `/admin` on the public site only shows where the administration is reached (`VH_ADMIN_URL`).

!!! warning "Docker passes the host firewall"
    Ports that Docker publishes are not filtered by `ufw` or similar rules on the host. The bind addresses are the real limit: never set `VH_ADMIN_BIND=0.0.0.0` on a server on the internet.

## WireGuard or LAN for the administration

The administration has bank data and is reached only from a network the club controls:

- **In the club's LAN:** set `VH_ADMIN_BIND` to the server's LAN address (e.g. `192.168.1.10`). The default `VH_ADMIN_NETS` already allows the private address ranges.
- **Over Vereinsheim's own VPN** (the simplest from outside): a WireGuard container beside the app, invitations by QR code and blocking in the app. Two lines in `.env` and one open UDP port: [VPN](vpn.md).
- **Over a WireGuard of your own:** run WireGuard on the server (e.g. the `wireguard-tools` package of the distribution) with an address such as `10.13.13.1`, set `VH_ADMIN_BIND=10.13.13.1`, and give each board member a WireGuard configuration for their phone or computer. The devices in the VPN must find `VH_SITE` at the WireGuard address, through the DNS server of the VPN or an entry in their hosts file, because the certificate is made for that name. Set `VH_ADMIN_NETS` to the VPN's network (e.g. `10.13.13.0/24`) if you want to allow nothing else.

## Ports and resources

| Setting | Default | Note |
|---|---|---|
| `VH_PUBLIC_BIND` | `127.0.0.1` | `0.0.0.0` on a server |
| `VH_ADMIN_BIND`, `VH_ADMIN_PORT` | `127.0.0.1`, `8443` | WireGuard or LAN address |
| `VH_APP_CPUS`, `VH_APP_MEM` | `2`, `512m` | limits of the app container |
| `VH_EDGE_NET` | `172.31.250` | private network between Caddy and the app; change only if it collides |

The app container has four times Docker's default CPU weight, so clicks stay quick while background work (fee runs, sending messages) runs.
