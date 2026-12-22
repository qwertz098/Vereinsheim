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

`VH_DATA_KEY` encrypts IBANs, waiting sign-ups, stored passwords (mail server, WhatsApp token) and every stored file: applications, receipts, minutes, SEPA files, pictures (Fernet). *Settings › Backup › Documents on the server* switches the encryption of the files off; everything else stays encrypted. Names, addresses and the other entries lie in the database unencrypted; the key lies on the same server. Encryption of the files protects a copied volume or backup, not a server somebody took over: encrypt the server's disk too (LUKS). The app does not start without it, except in development mode. Keep a copy outside the server, e.g. in the club's password manager, separate from the backups.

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

Make a backup now and check one (the app keeps running; backups lie in `/data/backups` inside the container, or in `VH_BACKUP_DIR`):

```sh
docker compose exec app python -m app.cli backup
docker compose exec app python -m app.cli test-restore /data/backups/<name>.vhbak
```

Take all documents out, decrypted and with readable names (not encrypted: keep the zip safe):

```sh
docker compose exec app python -m app.cli export-documents /data/documents.zip
docker compose cp app:/data/documents.zip .
docker compose exec app rm /data/documents.zip
```

Restore a backup file from the server's current folder. Stop the app first:

```sh
docker compose stop app
```

Into a new, empty installation:

```sh
docker compose run --rm -v "$PWD/<name>.vhbak:/restore.vhbak:ro" app python -m app.cli restore /restore.vhbak
```

Over an installation that already has data (its current state is backed up first):

```sh
docker compose run --rm -v "$PWD/<name>.vhbak:/restore.vhbak:ro" app python -m app.cli restore /restore.vhbak --replace
```

Then start it again:

```sh
docker compose up -d
```

The restore asks for the backup key.

A volume can always be copied by hand while its container is stopped:

```sh
docker compose stop app
docker run --rm -v vereinsheim_data:/data:ro -v "$PWD":/backup alpine tar czf /backup/vereinsheim-data-$(date +%F).tgz -C /data .
docker compose start app
```

Such an archive holds names and addresses in plain form: keep it as carefully as the server.
