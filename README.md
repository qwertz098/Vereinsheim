# Vereinsheim

Open-source, mobile-friendly software for running a sports club (German: *Verein*): members and families, groups, membership fees with SEPA direct debit, a sign-up portal for new members, attendance lists for coaches, coach payments, petty cash, exports, statistics and a club website.

Built to run on your own server with Docker. The administration area with bank data is reachable only via VPN or the local network; only the website, the sign-up portal and the attendance links are public.

**Documentation:** <https://vereinsheim.readthedocs.io/en/latest/> (German: <https://vereinsheim.readthedocs.io/en/latest/de/>): user guide in English and German, operations and installation, API reference, downloads for switching. The same documentation is inside the app under *Help*.

**No warranty:** Vereinsheim comes without any guarantee or warranty; you run it at your own risk (AGPL-3.0, sections 15 and 16). Whoever runs it is responsible for the server, the backups and the protection of the members' data.

## Status

Version 1 is being built. Done so far: sign-in for administrators with a first-run page, API tokens, the club's look (name, colours, logo), optional modules, members with contacts and encrypted bank data, families, optional departments and groups with contact persons, fees with fee runs and SEPA direct debit files (pain.008), the sign-up portal and versioned consents, English and German. The full plan (in German) is in [docs/PLAN.md](docs/PLAN.md), decisions in [docs/decisions.md](docs/decisions.md). The project follows the conventions in [qwertz098/Konventionen](https://github.com/qwertz098/Konventionen).

## One computer, no server

For a small club with one computer there is a desktop app: an installer for Windows, macOS (Apple silicon) and Linux with everything inside, no Docker. One person uses it with every right, and several computers can take turns through a shared folder (OneDrive, Nextcloud, a network drive); what others would open from outside (sign-up portal, website, personal links) is left out. See [docs/ops/desktop.md](docs/ops/desktop.md).

## Quick start (Windows)

Needs Git for Windows and Docker Desktop. Put `start.bat` in an empty folder and double-click it: it fetches the code, creates `.env` with a fresh data key, builds and starts everything and opens the administration at <https://localhost:8443/admin> (the browser asks once about Caddy's local certificate). On the first visit the page asks for the first administrator's username and password.

Other systems: `cp .env.example .env`, fill in `VH_DATA_KEY`, then `docker compose up -d --build`.

Forgotten password: `docker compose exec app python -m app.cli set-password <username>`.

## Configuration

Everything is set in `.env`; [.env.example](.env.example) lists every key with an explanation. The important ones:

| Key | Meaning |
|---|---|
| `VH_DATA_KEY` | Encrypts IBANs. Required. Keep a copy outside the server. |
| `VH_ADMIN_LOGIN`, `VH_ADMIN_PASSWORD` | Optional, for set-ups by script: the first administrator, created on the first start. |
| `VH_SITE` | Host name of the club's site; a real domain gets a Let's Encrypt certificate. |
| `VH_PUBLIC_BIND` | Address of the public site (ports 80/443). |
| `VH_ADMIN_BIND`, `VH_ADMIN_PORT` | Address and port of the administration: the server's WireGuard or LAN address. |
| `VH_ADMIN_URL` | The administration's address as people type it; the public site names it. |
| `VH_HSTS` | `on` for a real domain (browsers keep to https), `off` for localhost. |
| `VH_ADMIN_NETS` | Client networks that may use the administration (second line of defence). |

## Deployment

Ready-made images for amd64 and arm64: `ghcr.io/qwertz098/vereinsheim-app` (tag `v1` for version 1, `latest` for `main`, `sha-<commit>` for one state; without `TAG` compose takes `latest`, so set `TAG=v1` for version 1), built by `.github/workflows/image.yml` on every push after all checks of `ci.sh`. On the server: `compose.yaml`, `caddy/Caddyfile` and a `.env` with `REGISTRY=ghcr.io/qwertz098` and `TAG=v1`, then `docker compose pull && docker compose up -d --force-recreate`.

Your own registry instead: `deploy.bat <host> <port>` builds the image and pushes it to your Docker registry (`registry:2`) as `:latest` and `:<commit>`; `deploy-verknuepfung.bat` puts a shortcut for that on the desktop. On the server: the same `compose.yaml` and `caddy/Caddyfile`, a `.env` with `REGISTRY=<host>:<port>`, then `docker compose pull && docker compose up -d --force-recreate`.

Two doors, both through Caddy: the public site on 80/443 passes only the website, the sign-up portal, the attendance links and `/api/v1/public/*`; the administration listens on port 8443, published only on `VH_ADMIN_BIND`. Bind that to the WireGuard or LAN address of the server, never to `0.0.0.0` on a server on the internet.

**Public demo:** `compose.demo.yaml` runs the invented demo club ("Die Vereinsheimer" / "Sporting Chance Club") with the administration open to everyone, nothing sent and a nightly reset; see [docs/ops/demo.md](docs/ops/demo.md). `python -m app.demo seed --lang de|en` fills an empty database with the same club as a sample for trying things out locally (the first-run page then asks for the first administrator).

**Small servers:** the app container gets four times Docker's default CPU weight, so clicks stay quick while background work runs; `VH_APP_CPUS` and `VH_APP_MEM` limit it (set `VH_APP_CPUS=1` on a one-core server).

## API and AI agents

Every function is a command with its own HTTP route, described in `/api/openapi.json` and, for people, in the app under Settings › API reference and in the [API reference](https://vereinsheim.readthedocs.io/en/latest/api/) of the documentation. Scripts and AI agents use an API token (Settings › API tokens) as `Authorization: Bearer <token>`; that is also the way to take over member data from Excel once, with an AI, without an import function of its own.

## Development

```sh
cd backend && uv sync && VH_DEV=1 uv run uvicorn app.main:create_app --factory --reload   # first visit: set-up page
cd frontend && npm install && npm run dev      # http://localhost:5173, forwards /api to :8000
./ci.sh                                        # every check before a push; ./ci.sh image also builds the image
```

The documentation site (MkDocs + Material) is made by `scripts/build_docs.py` from `docs/` and the server's code: it splits the guide into chapters, generates the API reference, the settings table and the downloads, and builds into `build/docs/site` (`--in-app <dir>` for the app's help). Run it in an environment from `uv sync --frozen --no-dev --group docs` (backend; the docs tools are a dependency group, locked in `uv.lock`); `ci.sh` does that. Read the Docs uses `.readthedocs.yaml`, GitHub Pages `.github/workflows/pages.yml` (by hand).

## License

[GNU Affero General Public License v3.0](LICENSE)
