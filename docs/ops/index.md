# Operations

How Vereinsheim runs on a server: what it needs, how it is installed and set up, how it is kept current and how its data stays safe. Written for the person who looks after the server; the [user guide](../guide/index.md) covers the app itself.

!!! warning "No warranty"
    Vereinsheim comes without any guarantee or warranty; you run it at your own risk (GNU AGPL-3.0, sections 15 and 16). Whoever runs Vereinsheim is responsible for the server, the backups and the protection of the members' data.

- [Installation](installation.md) – requirements, first start, the two doors, WireGuard/LAN.
- [VPN](vpn.md) – reaching the administration from outside, invitations by QR code.
- [Settings](environment.md) – every key of `.env`.
- [Updates and rollback](updates.md) – new versions, going back to an earlier one.
- [Data, keys and backups](data.md) – what to keep safe, the data key, passwords.
- [Mail server](mail.md) – sending e-mail.
- [Docs](docs.md) – readable copies of chosen documents in the club's document archive.
- [Public demo](demo.md) – the invented demo club, open to everyone, reset every night.
- [On one computer without a server](desktop.md) – the desktop program for clubs with one computer.

## At a glance

| Part | What it is |
|---|---|
| `app` | One image `${REGISTRY:-local}/vereinsheim-app:${TAG:-latest}`: the API (FastAPI) and the built web app. Runs as an unprivileged user on a read-only file system. |
| `caddy` | `caddy:2-alpine` in front: HTTPS certificates (Let's Encrypt for a real domain), the public site on 80/443 and the administration on 8443. |
| `data` | Docker volume with the SQLite database `vereinsheim.sqlite3` and stored files. No database server. |
| `.env` | All settings and the data key; never in Git. |
