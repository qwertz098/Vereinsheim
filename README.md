# Vereinsheim

Open-source, mobile-friendly software for running a sports club (German: *Verein*): members and families, fees with SEPA direct debit, sign-ups, messages, attendance, coach payments, halls, assemblies, donations, a members' area and the club website. In English and German.

It runs as a desktop app on a single computer, or on your own server with Docker. The member list is the core; everything else is a module you switch on when you need it. No monthly fee, and no data goes to the makers of Vereinsheim.

> **New here, and never run a server? Take the [desktop app](docs/ops/desktop.md)** ([German](docs/de/ops/desktop.md)): an ordinary program with an installer for Windows, Mac and Linux, no Docker and no command line. The installers come with each version under [Releases](https://github.com/qwertz098/Vereinsheim/releases); the first version is not out yet. Everything about Docker below is for people who look after a server.

**[Ways to run it](#ways-to-run-it)** · **[Features](#features)** · **[Quick start](#quick-start-windows)** · **[Deployment](#deployment)** · **[The containers](#the-containers)** · **[Documentation](https://vereinsheim.readthedocs.io/en/latest/)** ([German](https://vereinsheim.readthedocs.io/en/latest/de/))

![The member list](docs/assets/screenshots/members-en.webp)

| On a coach's phone | In the members' area | Signing up |
|---|---|---|
| ![Attendance on a coach's phone](docs/assets/screenshots/coach-en.webp) | ![The members' area on a phone](docs/assets/screenshots/my-en.webp) | ![The sign-up form on a phone](docs/assets/screenshots/join-en.webp) |

The pictures show the invented demo club.

**No warranty:** Vereinsheim comes without any guarantee or warranty; you run it at your own risk (AGPL-3.0, sections 15 and 16). Whoever runs it is responsible for the server, the backups and the protection of the members' data.

## Status

The features below are built and covered by automated tests, but there is no release yet. No club uses it for real yet. Updates bring the database along by themselves, except from development versions before 22 December 2026 (see [updates](docs/ops/updates.md)). Not tried in practice so far:

- SEPA files are checked against the official schema, but no bank has received one. The Swiss QR-bill has not been through SIX's validation tool.
- Certificates from Let's Encrypt, mail delivery to other providers, the arm64 image and `start.bat` on a Windows computer.
- The VPN on real phones and behind a home router.
- The desktop app has been started on Linux only, not yet on Windows or a Mac, and its shared folder not yet with a real cloud service such as OneDrive.
- The privacy notice and the donation receipts are templates: have them checked before you use them.

The plan and the decisions (both in German) are in [docs/PLAN.md](docs/PLAN.md) and [docs/decisions.md](docs/decisions.md). The project follows the conventions in [qwertz098/Konventionen](https://github.com/qwertz098/Konventionen).

## Ways to run it

| | For whom | What you need | More |
|---|---|---|---|
| **Desktop app, one computer** | A small club where one person does the administration | Windows 10 or 11, a Mac with an Apple chip, Debian or Ubuntu; no Docker, no server | [Desktop app](docs/ops/desktop.md) |
| **Desktop app, shared folder** | A few people who take turns: one works, the others read meanwhile | A folder all of them reach (OneDrive, Nextcloud, a network drive) | [Several computers](docs/ops/desktop.md#several-computers) |
| **Own server** | A club where several people work at the same time and members, parents and coaches use their phones | A small server with Docker; a domain for the public pages | [Deployment](#deployment), [installation](docs/ops/installation.md) |
| **Own server with mail server** | A club that also wants its own addresses, mailboxes and lists | The server above, the mail ports open to the internet and a mail domain | [Mail server](docs/ops/mail.md) |
| **Own server with VPN** | A club whose board administers from home or on the way | The server above and one UDP port open to the internet; can be combined with the mail server | [VPN](docs/ops/vpn.md) |
| **Trying it out** | Anyone curious | Docker Desktop on Windows, or Docker elsewhere; an invented club can be filled in | [Quick start](#quick-start-windows) |
| **Public demo** | Whoever wants to show Vereinsheim to others | A server with Docker; open to everyone, sends nothing, resets every night | [Demo](docs/ops/demo.md) |

**What the desktop app leaves out:** everything others would open from outside, that is the sign-up portal, the members' area, the website, the mail server, the VPN and all personal links. All other modules work there. Installers for Windows, macOS and Linux are built with every published release; until the first one you [build them yourself](docs/ops/desktop.md#building-the-installer). A club can move to a server later with a backup.

**Docs, the document archive (optional, server only):** Vereinsheim can put readable copies of chosen documents, such as receipts and minutes, into [Docs](https://github.com/qwertz098/docs) and search their text. It also reads amount and date from petty cash receipts and suggests them; a person checks and books. The originals stay in Vereinsheim. See [docs/ops/docs.md](docs/ops/docs.md).

## Who uses it, and how they get in

| Who | Way in |
|---|---|
| Board, treasurer and others who administer | An account with one or more of ten roles, only through the VPN or the local network |
| Coaches and helpers of a group | A personal link on the phone, with a PIN if wanted; attendance can be entered without network and is sent later |
| Members and parents | The members' area, by personal link, password or a sign-in link by e-mail |
| Volunteers at events | A personal link to sign up for shifts |
| New members | A sign-up link that works once |
| Everybody | The club's website and calendar |
| Scripts and AI agents | The HTTP API with a token |

## Features

### Always there

- **Members and families:** contacts such as parents and emergency contacts, bank data stored encrypted, departments and groups with contact persons, families with one payer.
- **The whole membership:** joining, resting for a while (free of fees unless you set a share), giving notice, leaving and joining again; an archive with retention periods, and final deletion only by hand.
- **Confirmation of membership:** as a PDF or by e-mail, signed on the screen if wanted, in English or German, for example for a health insurer or an employer.
- **Consents:** texts in versions (photos, privacy, club rules), with every answer on record and a personal link to answer.
- **Guided procedures:** first set-up, new coach, change of coach and change of the board, step by step. Many steps tick themselves once the data shows that they are done.
- **The club's own look:** name, logo, colours, letterhead for every PDF, own wording, and formal or informal German (Sie or Du).
- **Privacy and terms:** terms of use, imprint, and a privacy notice written from the modules in use and a questionnaire.
- **Backups:** encrypted, made every night and tested right away, on request also pushed to a private Git repository; restored in the app or on the command line.
- **Your data stays readable:** export of all tables as CSV and of all documents with readable names. Stored documents are encrypted; on a server that can be switched off.
- **Moving in:** a prompt lets an AI assistant turn the club's website and fee rules into a set-up file; the member list comes from Excel or CSV. Both show a preview first.
- **Audit log:** who did what and when, without the values.

![The guided change of a coach](docs/assets/screenshots/procedures-en.webp)

### Modules

Switched on and off under *Settings › Modules*; the data of a module that is off stays. The first five are on at the start. "Server" marks those the desktop app does not have.

| Module | What it does |
|---|---|
| **Fees and SEPA** | Rates by department, age and category, family and admission fees; fee runs with a draft to check first, released with a grace period if wanted; SEPA direct debit file (pain.008); payment requests as PDF, e-mail or WhatsApp text, with GiroCode or Swiss QR-bill; other currencies; open items, returned debits, bank statements (CAMT, MT940), reminders |
| **Sign-up portal** (server) | New members fill in their data, sign on the screen and give the SEPA mandate; the board accepts them, and the application is filed as a PDF |
| **Attendance lists** | Weekly times, breaks and lists that follow the group; entered by coaches on the phone; members can say ahead that they cannot come; the list marks whose consent is missing, and the coach can ask and record the answer; hours and statistics |
| **Messages** | E-mail and WhatsApp to groups, departments or the whole club, from your own phone or over the club's number; a log of who got what; automatic confirmations of sign-ups and cancellations and requests for consent, each switched on by the club |
| **Exports and statistics** | Membership statistics, the yearly report to the sports federation, member lists as Excel or CSV with saved column sets |
| **Members' area** (server) | Members and parents see their data, the club's dates, trainings and plans, results and Sports Badge progress, and download their confirmation of membership; no fees or bank data |
| **Website** (server) | Pages, calendar to subscribe to, news with photos; coaches can contribute; a photo appears only when everybody tagged in it agreed |
| **Mail server** (server) | Function addresses that follow the office, mailboxes and mailing lists on the club's own mail server (Stalwart) |
| **Coach payments** | Settlement from the attendance lists, rates per session or hour, German tax allowances, SEPA transfer file (pain.001), statements for each coach |
| **Petty cash** | Several cash boxes with their keepers, receipts as photo or PDF (with Docs connected, amount and date are suggested from the receipt), cash counts, cash book as PDF or Excel; entries are reversed, never deleted |
| **Donations** | Donations in money, in kind and as waived expenses; German donation receipts after the official samples, single or for a year |
| **Training plan** | Exercise library, session plans and templates, season cycles, feedback from coaches and, anonymously, from participants |
| **Competitions** | Starts, results, teams, personal bests, club records and season evaluation; results on the website only with consent |
| **Sports Badge** | Progress towards the German Sports Badge: points per area, swimming, what is missing, badges per year |
| **Qualifications** | Coaching licences, first aid and others with expiry and reminders; notes on extended police certificates (§ 72a SGB VIII) |
| **Halls and inventory** | Occupancy with conflicts, bookings and coaches' requests, equipment on loan, keys and who holds them |
| **Work hours** | Hours owed per member or family, shift lists with waiting lists, a fee for missing hours |
| **Honours** | Anniversaries and birthdays, honours given, certificates, the list for the general assembly |
| **Assemblies** | Invitations in time, check-in, proxies, quorum, votes and elections as counts, signed minutes, terms of office |

| A fee run | Halls in one week |
|---|---|
| ![A fee run](docs/assets/screenshots/fees-en.webp) | ![The week of all halls](docs/assets/screenshots/facilities-en.webp) |

**Not included:** online voting, electronic transmission of donation receipts to the tax office, and accounting. Every module is described in the [user guide](docs/guide.md).

### Security

- **Two doors:** the internet reaches only the public pages. The administration with bank data answers only through a VPN (WireGuard) or the local network. With the club's own VPN container the board invites people by QR code and blocks a device with a click; the VPN reaches nothing else in the server's network. A WireGuard you run yourself works too.
- **Encrypted:** bank data, stored passwords and the nightly backups always; documents unless the club switches it off. The key stays with the club.
- **Roles:** board, treasurer, membership, messages, website, petty cash, secretary, halls and equipment, child protection, backup. The server checks every request.

## Quick start (Windows)

This tries out the server version. To simply work with Vereinsheim on one computer, take the [desktop app](docs/ops/desktop.md) instead.

Needs Git for Windows and Docker Desktop. Put `start.bat` in an empty folder and double-click it: it fetches the code, creates `.env` with a fresh data key, builds and starts everything and opens the administration at <https://localhost:8443/admin> (the browser asks once about Caddy's local certificate). On the first visit the page asks for the first administrator's username and password, then the guided first set-up opens.

Other systems: `cp .env.example .env`, fill in `VH_DATA_KEY`, then `docker compose up -d --build`.

With an invented club to look around in, before the first administrator is made: `docker compose exec app python -m app.demo seed --lang en` (or `de`).

Forgotten password: `docker compose exec app python -m app.cli set-password <username>`.

## Configuration

Everything is set in `.env`; [.env.example](.env.example) lists every key with an explanation. The important ones:

| Key | Meaning |
|---|---|
| `VH_DATA_KEY` | Encrypts bank data, stored passwords and documents. Required. Keep a copy outside the server. |
| `VH_ADMIN_LOGIN`, `VH_ADMIN_PASSWORD` | Optional, for set-ups by script: the first administrator, created on the first start. |
| `VH_SITE` | Host name of the club's site; a real domain gets a Let's Encrypt certificate. |
| `VH_PUBLIC_BIND` | Address of the public site (ports 80/443). |
| `VH_ADMIN_BIND`, `VH_ADMIN_PORT` | Address and port of the administration: the server's WireGuard or LAN address. |
| `VH_ADMIN_URL` | The administration's address as people type it; the public site names it. |
| `VH_HSTS` | `on` for a real domain (browsers keep to https), `off` for localhost. |
| `VH_ADMIN_NETS` | Client networks that may use the administration (second line of defence). |

## Deployment

Ready-made images for amd64 and arm64: `ghcr.io/qwertz098/vereinsheim-app` (tags `v1` for version 1 and `latest`, today the same state of `main`; `sha-<commit>` for one state), built by `.github/workflows/image.yml` on every push to `main` after all checks of `ci.sh`. On the server: `compose.yaml`, `caddy/Caddyfile` and a `.env` with `REGISTRY=ghcr.io/qwertz098` and `TAG=v1`, then `docker compose pull && docker compose up -d --force-recreate`.

Your own registry instead: `deploy.bat <host> <port>` builds the image and pushes it to your Docker registry (`registry:2`) as `:latest` and `:<commit>`; `deploy-verknuepfung.bat` puts a shortcut for that on the desktop. On the server: the same `compose.yaml` and `caddy/Caddyfile`, a `.env` with `REGISTRY=<host>:<port>`, then `docker compose pull && docker compose up -d --force-recreate`.

Two doors, both through Caddy: the public site on 80/443 passes only the website, the sign-up portal, the members' area, the personal links and `/api/v1/public/*`; the administration listens on port 8443, published only on `VH_ADMIN_BIND`. Bind that to the WireGuard or LAN address of the server, never to `0.0.0.0` on a server on the internet.

**With the mail server:** add `compose.mail.yaml` in `.env` (`COMPOSE_FILE=compose.yaml:compose.mail.yaml`); see [docs/ops/mail.md](docs/ops/mail.md).

**With the VPN:** add `compose.vpn.yaml` the same way; the first access is made on the command line, everybody else is invited under Settings › VPN. See [docs/ops/vpn.md](docs/ops/vpn.md).

**Public demo:** `compose.demo.yaml` runs the invented demo club ("Die Vereinsheimer" / "Sporting Chance Club") with the administration open to everyone, nothing sent and a nightly reset; see [docs/ops/demo.md](docs/ops/demo.md).

**Small servers:** the app container gets four times Docker's default CPU weight, so clicks stay quick while background work runs; `VH_APP_CPUS` and `VH_APP_MEM` limit it (set `VH_APP_CPUS=1` on a one-core server).

### The containers

With everything switched on. `caddy` and `app` are always there; VPN, mail server and Docs are optional, each with a compose file of its own.

[![The Docker containers with everything switched on: Caddy receives the public pages on ports 80 and 443 and the administration on 8443 and passes them to the app; optional are the VPN (51820/udp), the mail server (25, 465, 993) and Docs](docs/assets/diagrams/docker-en.svg)](docs/assets/diagrams/docker-en.svg)

- **Only Caddy talks to the app from outside.** The app opens no port of its own.
- **Never open 8443 to the internet:** the board comes from the local network or through the VPN, which leads to Caddy and nowhere else.
- **Each optional part has its own Docker network.** The mail server and Docs cannot open the administration: the app refuses it to their networks.
- **To back up:** the volume `data` (Vereinsheim does it every night; keep copies elsewhere) and, with the mail server, `mail-data` and `mail-etc` by hand.

Ports, networks and volumes one by one: [docs/ops/containers.md](docs/ops/containers.md) ([German](docs/de/ops/containers.md), [German picture](docs/assets/diagrams/docker-de.svg)).

## API and AI agents

Every function is a command with its own HTTP route, described in `/api/openapi.json` and, for people, in the app under Settings › API reference and in the [API reference](https://vereinsheim.readthedocs.io/en/latest/api/) of the documentation. Scripts and AI agents use an API token (Settings › API tokens) as `Authorization: Bearer <token>`. Do not give member data to a public AI service: member lists are imported in the app under Settings › Setup.

## Development

```sh
cd backend && uv sync && VH_DEV=1 uv run uvicorn app.main:create_app --factory --reload   # first visit: set-up page
cd frontend && npm install && npm run dev      # http://localhost:5173, forwards /api to :8000
./ci.sh                                        # every check before a push; ./ci.sh image also builds the image
```

The documentation site (MkDocs + Material) is made by `scripts/build_docs.py` from `docs/` and the server's code: it splits the guide into chapters, generates the API reference, the settings table and the downloads, and builds into `build/docs/site` (`--in-app <dir>` for the app's help). Run it in an environment from `uv sync --frozen --no-dev --group docs` (backend; the docs tools are a dependency group, locked in `uv.lock`); `ci.sh` does that. Read the Docs uses `.readthedocs.yaml`, GitHub Pages `.github/workflows/pages.yml` (by hand).

## License

[GNU Affero General Public License v3.0](LICENSE) or any later version (AGPL-3.0-or-later). You may use, change and pass on Vereinsheim; whoever passes on a changed version, or lets others use it over a network, must offer them its source code.
