# Mail server

Vereinsheim sends e-mail (messages, sign-up and confirmation links, tests) in one of two ways:

- **Through an SMTP account** of the club at its provider (default). It is set in the app, not in `.env`: *Messages › Settings › E-mail (SMTP)*. The password is stored encrypted with `VH_DATA_KEY`. The server must reach the provider's mail server (outgoing port 587 or 465); a login without encryption is refused unless the mail server runs on the same machine.
- **Through the club's own mail server** (optional module *Mail*): a Stalwart container started next to Vereinsheim, with function addresses, mailboxes and lists that Vereinsheim manages. The chapter [Mail server](../guide/mail-server.md) of the guide describes the set-up step by step; below is what concerns the server.

## The own mail server on the server

| | |
|---|---|
| Compose file | `compose.mail.yaml`, switched on with `COMPOSE_FILE=compose.yaml:compose.mail.yaml` in `.env` (Windows: `;` instead of `:`), then `docker compose up -d` |
| Image | `stalwartlabs/stalwart:v1` (AGPL-3.0, a container of its own; major version fixed because of its data format) |
| Settings | `VH_MAIL_DOMAIN`, `VH_MAIL_HOST`, `VH_MAIL_ADMIN_PASSWORD` (first access only), `VH_MAIL_BIND`, `VH_MAIL_NET`, `VH_MAIL_CPUS`, `VH_MAIL_MEM` ([settings](environment.md)) |
| Ports | 25 (SMTP from other servers), 465 (sending with TLS: phones and Vereinsheim), 993 (IMAP with TLS), reachable from the internet; port 80 stays with Caddy, which passes the certificate check on |
| Management | Stalwart's management API (port 8080) only inside the network `mail`, never published; the app refuses the administration to the mail container's network |
| Data | volumes `mail-data` and `mail-etc`: **not** in Vereinsheim's backup, back them up separately ([Data, keys and backups](data.md)) |

**DNS:** the domain's MX record sends all its mail to this server; the app lists every record to set (A, MX, SPF, DKIM, DMARC, autoconfig, SRV, and PTR for direct delivery). On a home connection or a server without a fixed address, send through the provider's relay (*Mail › Settings › Outgoing mail*).

**Updates:** after a new mail server image within v1, Stalwart has to add new permissions to its roles once:

1. `docker compose pull && docker compose up -d --force-recreate`
2. In `.env`: `STALWART_UPDATE_ROLE_PERMISSIONS=1`, then `docker compose up -d mail` (the container starts again with it).
3. In `.env` empty it again (`STALWART_UPDATE_ROLE_PERMISSIONS=`), then `docker compose up -d mail`.

Vereinsheim warns on *Mail › Overview* when the server names another major version than 1. Stalwart 1.3 does not name its version there; `docker compose logs mail` shows it at the start.

**Vereinsheim's account lacks rights:** a new version of Vereinsheim may need rights on the mail server that its account does not have yet. *Mail › Overview* then says so, addresses and lists still follow, but mailboxes cannot be made, changed or locked (also not those of members who left), and the outgoing mail settings stay as they are. Once:

1. In `.env` set a new random `VH_MAIL_ADMIN_PASSWORD` (at least 24 characters), then `docker compose up -d`.
2. *Mail › Settings › Access › Make own account*.
3. Remove `VH_MAIL_ADMIN_PASSWORD` from `.env` again, then `docker compose up -d`: without it Stalwart has no recovery administrator.

**Good to know for the server:**

- **Relay:** the provider's password is only sent over an encrypted connection with a valid certificate. If the provider's certificate is wrong or missing, mail waits in the queue (three days at most) and `docker compose logs mail` says why. Whoever changes the encryption of outgoing mail on the mail server by hand switches the relay off for Vereinsheim: it does not point mail there without its own rule.
- **Certificate:** the mail server registers with Let's Encrypt during the first sync, so it needs a way to the internet then. If that fails, the sync log says so, and the next sync tries again. Until the certificate is there, mail apps warn, and Vereinsheim does not send through this server.
- **Limits of Stalwart** (its defaults): five connections a second from one address, ten messages per connection (Vereinsheim opens a new one by itself).
- **Asks other servers:** Stalwart itself fetches its web interface and lists of IP address ranges from GitHub at the start. Without a way there it works all the same and logs an error.
