# Data, keys and backups

## What to keep safe

| What | Where | Why |
|---|---|---|
| The database and stored files | Docker volume `data` (`vereinsheim.sqlite3`, `files/`) | everything the club entered |
| `.env`, above all `VH_DATA_KEY` | next to `compose.yaml` | without the key the IBANs, sign-ups and stored passwords cannot be read, also not from a backup |
| Caddy's certificates | volumes `caddy-data`, `caddy-config` | made again by themselves if lost |

## The data key

`VH_DATA_KEY` encrypts IBANs, waiting sign-ups, stored passwords (mail server, WhatsApp token) and files with personal data (Fernet). The app does not start without it, except in development mode. Keep a copy outside the server, e.g. in the club's password manager, separate from the backups.

**Change the key:**

1. Put a new key first and the old one after it, separated by a comma: `VH_DATA_KEY=<new>,<old>`, then `docker compose up -d`.
2. `docker compose exec app python -m app.cli rotate-key` encrypts everything again with the new key.
3. Remove the old key from `.env` and `docker compose up -d` again.

## Passwords and tokens

- Passwords of administrators are stored as hashes; API tokens, sign-up links and other personal links only as SHA-256. Nothing of them can be read back.
- **Forgotten password** of the only administrator: `docker compose exec app python -m app.cli set-password <login>` (asks twice, ends that person's sign-ins).

## Backups

Vereinsheim gets its own encrypted backups (daily and monthly, with download and restore in the app); see the chapter *Backups* in the user guide as soon as it is there.

Until then, or in addition, copy the volume while the app is stopped:

```sh
docker compose stop app
docker run --rm -v vereinsheim_data:/data:ro -v "$PWD":/backup alpine tar czf /backup/vereinsheim-data-$(date +%F).tgz -C /data .
docker compose start app
```

The archive holds the database with encrypted IBANs, but names and addresses in plain form: keep it as carefully as the server. Restore by stopping the app, emptying the volume, unpacking the archive into it and starting again, with the same `VH_DATA_KEY`.
