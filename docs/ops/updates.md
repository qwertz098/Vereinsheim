# Updates and rollback

**Before every update** make a backup ([Data, keys and backups](data.md)): migrations bring the database to the new version by themselves and cannot be undone. The exception is databases of images older than `sha-943af29` (22 December 2026, 18:14 UTC): they are not converted, see [When the new version refuses the database](#when-the-new-version-refuses-the-database).

After the update the new app starts, checks and migrates the database (each step in its own transaction) and answers `/health`; Caddy waits for it. Background jobs cut off by the restart (sending messages) are shown in the app and continued by hand, so nobody gets a message twice.

The files on the server belong to the version too: whoever does not use Git fetches `compose.yaml` and `caddy/Caddyfile` (with the mail server also `compose.mail.yaml` and `caddy/mail.caddy`) again together with a new image, always all of them.

`--force-recreate` belongs to every update and every step back: it makes new containers (the data is in volumes and stays; the site is away for a few seconds). Without it Docker does not notice a changed `caddy/Caddyfile`. And when the network in `compose.yaml` changed, Caddy loses its fixed address: the app then sees Caddy's address instead of the visitors', and `VH_ADMIN_NETS` cannot tell them apart any more. To check it: `docker compose exec caddy hostname -i` must name an address that ends in `.2` (default `172.31.250.2`).

## A server that builds itself (from Git)

The server has a Git checkout of the repository and builds the image there (as after [Installation](installation.md)):

```sh
git pull
docker compose up -d --build --force-recreate
```

**Going back:** `git checkout <commit>` (a hash from `git log --oneline`), then `docker compose up -d --build --force-recreate`. Back to the newest state: `git checkout main && git pull`, then the same command.

## A server that takes the published images (ghcr.io)

The simplest way: nothing is built on the server. Every change on the branch `main` is checked and built by GitHub for amd64 and arm64 (a Raspberry Pi or ARM server too) and published as `ghcr.io/qwertz098/vereinsheim-app`; it can be pulled without signing in. In `.env`:

```sh
REGISTRY=ghcr.io/qwertz098
TAG=v1        # version 1
```

`v1` follows version 1. Without `TAG`, compose takes `latest`, the newest state of all; today both are the same, with a version 2 they part. Then, for the first start and for every update:

```sh
docker compose pull && docker compose up -d --force-recreate
```

**Going back:** every image also carries the tag `sha-<commit>` (the first seven characters of the commit, listed on the package's page on GitHub). Set `TAG=sha-<commit>`, then `docker compose pull && docker compose up -d --force-recreate`; set `TAG=v1` again to follow version 1.

## A server that takes images from your registry

A computer with the checkout builds, the server only pulls. On Windows:

- `start.bat` fetches the newest state, pulls current base images, rebuilds and restarts locally. Local changes stop it (`git status` shows them); `set NO_PULL=1` starts the state as it is.
- `deploy.bat <host> <port>` builds the image and pushes it to your Docker registry (`registry:2`) twice: as `:latest` and as `:<commit>`, the short commit hash, for going back. `deploy-verknuepfung.bat` puts a shortcut for it on the desktop.
- A registry that speaks only HTTP must be listed under *Settings › Docker Engine* › `"insecure-registries"` in Docker Desktop (on the server in `/etc/docker/daemon.json`); the script checks it and says so.

The server needs `REGISTRY=<host>:<port>` in `.env` and the files listed under [Installation](installation.md#first-start-on-a-server). Then:

```sh
docker compose pull && docker compose up -d --force-recreate
```

**Going back:** set `TAG=<commit>` in `.env` (the hash that `deploy.bat` printed), then `docker compose pull && docker compose up -d --force-recreate`. Remove `TAG` again to follow `latest`.

## When the new version refuses the database

Until the image `sha-943af29` (22 December 2026, 18:14 UTC) the database changed without a migration. A database of an older image lacks parts of today's, and the app does not start with it; its log (`docker compose logs app`) says "The database … was made by an earlier development version of Vereinsheim" and names what is missing. Nothing was changed. The way on:

1. Go back to the version used so far (*Going back* above, with its commit; without it, the package's page on GitHub lists the images by day).
2. There make a backup (*Settings › Backup*, or `docker compose exec app python -m app.cli backup`), and with every column you need an export of the member list (*Reports*) as well as the readable export (*Settings › Backup*).
3. Start the new version with a new, empty data volume (for example another project name: `docker compose -p vereinsheim-new …`), and take the members over with the list import (*Settings › Setup*). Settings, fees and everything else are entered again. Keep the old volume and the backup until everything is in place.

A backup of such an earlier state is refused with the same reason when it is tested or restored; it fits the version that made it. The public demo makes its club anew by itself.

## When the older version refuses the database

An older version refuses a database that a newer one has already migrated (its log says "The database has schema version …, this program knows up to …"). This also holds for `sha-943af29` and the first image after it, although their tables are the same: only the number of the database changes. Then restore the backup made before the update, or go forward again.

## Base images

The image is built on `python:3-slim` and `node:lts-alpine` (moving tags, conventions section 2), Caddy is `caddy:2-alpine`. Every build takes their newest state; `docker compose pull` brings the newest Caddy (and the mail server, if used).
