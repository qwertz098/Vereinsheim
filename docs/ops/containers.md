# The containers at a glance

What runs on the server when everything is switched on, and who reaches what. Two containers are always there, `caddy` and `app`; the others are optional and each can be added on its own.

!!! tip "Too much?"
    The [desktop app](desktop.md) needs none of this: one program on one computer.

[![The containers with everything switched on; the tables below say the same in words](../assets/diagrams/docker-en.svg){ width=960 }](../assets/diagrams/docker-en.svg)

Black arrows come from outside and name the open port. Coloured lines are Docker networks: only containers on the same network can talk to each other, and the arrow points to the one that is called.

## The containers

| Container | What it does | Switched on with |
|---|---|---|
| `caddy` | The only way to the app. Two doors: the public one for website, sign-up portal, members' area and personal links; the administration behind a port of its own. Gets the HTTPS certificates. | always there |
| `app` | Vereinsheim itself: web app, API, database, background work. No port of it is open to the outside. | always there |
| `vpn` | WireGuard: brings the board from outside to Caddy and nowhere else ([VPN](vpn.md)) | `compose.vpn.yaml` |
| `mail` | The club's own mail server, Stalwart ([Mail server](mail.md)) | `compose.mail.yaml` |
| `docs` | The document archive Docs, a program and a stack of its own. The file only makes the network to it ([Docs](docs.md)). | `compose.docs.yaml` |

## The open ports

| Port | Who uses it | Where it is open |
|---|---|---|
| 80, 443 | everybody: the public pages (80 only leads on to 443 and is needed for certificates) | internet |
| 8443 | the board: the administration | only at the LAN or WireGuard address (`VH_ADMIN_BIND`), **never** to the internet |
| 51820/udp | the board on the way, with the WireGuard app | internet; answers nobody without a valid key |
| 25, 465, 993 | other mail servers (25), mail apps for sending (465) and reading (993) | internet |

## The networks

| Network | Who is on it | What for |
|---|---|---|
| `edge` | `caddy`, `app` | every page and every click |
| `vpn` | `vpn`, `caddy` | from the tunnel to the doors, not to the app itself |
| `mail` | `mail`, `app`, `caddy` | the app sends mail and manages mailboxes; Caddy passes on the certificate check. The app refuses the administration to the mail container. |
| `docs` (called `vereinsheim-docs`) | `app`, `docs` | the app hands over copies and searches; Docs never calls back. No way to the internet. |

`app` and `vpn` share no network, only two volumes: the app writes who may connect, the tunnel reports what is in effect.

## The volumes

| Volume | Holds | Backup |
|---|---|---|
| `data` | database, documents, backups | Vereinsheim makes it itself every night; keep copies [outside the server](data.md) |
| `mail-data`, `mail-etc` | all mail and the mail server's settings | **not** in Vereinsheim's backup, copy them yourself |
| `vpn-config`, `vpn-state` | who may connect, and the state | written anew by the app and the container |
| `caddy-data`, `caddy-config` | certificates | made anew by themselves |

## Everything at once

One line in `.env` names the files, in this example all of them (leave out what you do not need; on Windows `;` instead of `:`):

```sh
COMPOSE_FILE=compose.yaml:compose.vpn.yaml:compose.mail.yaml:compose.docs.yaml
```

Then `docker compose up -d`. Before that, set what each part needs, as described on its page. Start with the two basic containers and add one part after the other, so that it is clear where to look if something does not work.
