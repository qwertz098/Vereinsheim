# Data, keys and backups

## What to keep safe

| What | Where | Why |
|---|---|---|
| The database and stored files | Docker volume `data` (`vereinsheim.sqlite3`, `files/`) | everything the club entered |
| `.env`, above all `VH_DATA_KEY` | next to `compose.yaml` | without the key the IBANs, sign-ups and stored passwords cannot be read, also not from a backup |
| The backup key | set in the app (*Settings › Backup*), kept by you | backups cannot be read without it |
| Mail server (module *Mail*) | volumes `mail-data`, `mail-etc` | all mail; not in Vereinsheim's backup |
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

Vereinsheim makes encrypted backups itself: every night into the backup folder (`/data/backups` in the volume `data`, or `VH_BACKUP_DIR`, e.g. a NAS mounted into the container), each one tested, 14 daily and 12 monthly kept, optionally pushed to a private Git repository, with download and restore in the app (role *backup* only). How to set it up and how to restore, also on a new server, is in the guide: [Settings › Backups](../guide/settings.md#backups).

What the backup does **not** hold, and what you keep yourself:

- `VH_DATA_KEY` and the **backup key** (set in the app): both outside the server, together. Restoring needs both.
- The mail server's volumes `mail-data` and `mail-etc`, if you use the module *Mail*: stop the mail container or take a snapshot, then copy them like below.

From the command line (stop the app before a restore):

```sh
docker compose exec app python -m app.cli backup                 # make, test and clean up now
docker compose exec app python -m app.cli test-restore <file>    # only check a backup
docker compose stop app
docker compose run --rm -v "$PWD/name.vhbak:/restore.vhbak:ro" app python -m app.cli restore /restore.vhbak [--replace]
docker compose up -d
```

A volume can always be copied by hand while its container is stopped:

```sh
docker compose stop app
docker run --rm -v vereinsheim_data:/data:ro -v "$PWD":/backup alpine tar czf /backup/vereinsheim-data-$(date +%F).tgz -C /data .
docker compose start app
```

Such an archive holds names and addresses in plain form: keep it as carefully as the server.
