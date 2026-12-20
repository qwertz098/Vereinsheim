# Updates and rollback

## On the computer that builds (Windows)

- `start.bat` fetches the newest state of the repository, pulls current base images, rebuilds and restarts. Local changes stop it (`git status` shows them); `set NO_PULL=1` starts the state as it is.
- `deploy.bat <host> <port>` builds the image and pushes it to your Docker registry (`registry:2`) twice: as `:latest` and as `:<commit>`, the short commit hash, for going back. `deploy-verknuepfung.bat` puts a shortcut for it on the desktop.
- A registry that speaks only HTTP must be listed under *Settings › Docker Engine* › `"insecure-registries"` in Docker Desktop (on the server in `/etc/docker/daemon.json`); the script checks it and says so.

## On the server

With `REGISTRY=<host>:<port>` in `.env`:

```sh
docker compose pull && docker compose up -d
```

The new app starts, brings the database to its schema version (migrations run by themselves, each in its own transaction) and answers `/health`; Caddy waits for it. Background jobs cut off by the restart (sending messages) are shown in the app and continued by hand, so nobody gets a message twice.

**Before an update** make a backup ([Data, keys and backups](data.md)): a migration cannot be undone.

## Going back to an earlier version

1. Set `TAG=<commit>` in `.env` (the hash that `deploy.bat` printed, or one from `git log --oneline`).
2. `docker compose pull && docker compose up -d`.

An older version refuses a database that a newer one has already migrated ("database newer than this program"). Then restore the backup made before the update, or go forward again (remove `TAG`). Remove `TAG` from `.env` to follow `latest` again.

## Base images

The image is built on `python:3-slim` and `node:lts-alpine` (moving tags, conventions section 2), Caddy is `caddy:2-alpine`. Rebuilding (`start.bat`, `deploy.bat`) takes their newest state; `docker compose pull` on the server brings the newest Caddy.
