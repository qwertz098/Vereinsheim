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
| Management | Stalwart's management API (port 8080) only inside the network `mail`, never published; the mail container cannot reach the administration |
| Data | volumes `mail-data` and `mail-etc`: **not** in Vereinsheim's backup, back them up separately ([Data, keys and backups](data.md)) |

**DNS:** the domain's MX record sends all its mail to this server; the app lists every record to set (A, MX, SPF, DKIM, DMARC, autoconfig, SRV, and PTR for direct delivery). On a home connection or a server without a fixed address, send through the provider's relay (*Mail › Settings › Outgoing mail*).

**Updates:** `docker compose pull && docker compose up -d`; after an update within v1 start the mail container once with `STALWART_UPDATE_ROLE_PERMISSIONS=1`, then without.
