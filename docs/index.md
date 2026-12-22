---
title: Home
hide:
  - navigation
  - toc
---

<div class="vh-hero" markdown>

![](assets/logo.svg){ .vh-hero-logo }

# Vereinsheim

**Club management for sports clubs: members, fees with SEPA direct debit, sign-ups and messages, on your own server or on one computer.**

For the board and the treasurer of a club with tens to a few thousand members who want their data in their own hands, without a monthly fee and without spreadsheets passed around.

{{ demo_button: Try the demo | Demo coming soon }} [Get started](#get-started){ .md-button } [User guide](guide/index.md){ .md-button }

</div>

<!-- if demo_url -->
The demo shows the made-up club *Die Vereinsheimer*, in English and German. Its members are invented; do not enter real data there.
<!-- endif -->

## What it does

<div class="grid cards" markdown>

-   **Members and families**

    ---

    Every person with address, contacts (parents, emergency contacts) and encrypted bank data; families with one payer; departments and groups with their contact persons.

-   **Fees with SEPA direct debit**

    ---

    Fee rates by department and age, family fees, admission fees, cash payers. A fee run makes the SEPA file (pain.008) for your bank, as a draft you check first.

-   **Sign-up portal**

    ---

    New members sign up online with a personal link, give the SEPA mandate with their signature and agree to the club's texts; the board accepts them.

-   **Consents**

    ---

    Versioned texts (photos, privacy, messages) in several languages; every answer is kept with date and way, and members confirm new versions by link.

-   **Messages by e-mail and WhatsApp**

    ---

    To groups, departments or the whole club, by the club's mailbox or WhatsApp, also from a coach's own phone; with a log of who got what.

-   **Mail server, backups, roles**

    ---

    An optional mail server of its own with function addresses and lists, encrypted nightly backups (tested, also to a Git repository) and roles: board, treasurer, membership, messages, backup. Everything but the member list is a module you switch on when you need it.

</div>

Also as modules: a members' area, the club website, attendance lists for coaches, training plans, competitions, the Sports Badge, coach payments, qualifications, petty cash, donations with receipts, halls and inventory, work hours, honours, assemblies, exports and statistics. Guided procedures lead through the first set-up, a new coach, a change of coach and a change of the board.

**Two ways to run it:** on a server, where several people work at the same time and members and coaches use their phones, or as a [desktop app](ops/desktop.md) for one computer, also with a shared folder for several computers that take turns.

## A look inside

<div class="vh-shots" markdown>

![The member list](assets/screenshots/members-en.webp){ loading=lazy width=1360 height=760 }

![A fee run with its SEPA file](assets/screenshots/fees-en.webp){ loading=lazy width=1360 height=760 }

![The guided change of a coach](assets/screenshots/procedures-en.webp){ loading=lazy width=1360 height=760 }

![The week of all halls](assets/screenshots/facilities-en.webp){ loading=lazy width=1360 height=760 }

![Writing a message](assets/screenshots/messages-en.webp){ loading=lazy width=1360 height=760 }

![The sign-up portal on a phone](assets/screenshots/join-en.webp){ loading=lazy .vh-phone width=780 height=1300 }

![Attendance on a coach's phone](assets/screenshots/coach-en.webp){ loading=lazy .vh-phone width=780 height=1300 }

![The members' area on a phone](assets/screenshots/my-en.webp){ loading=lazy .vh-phone width=780 height=1300 }

</div>

## Built to be safe

- **Two doors:** only the public pages (website, sign-up portal, members' area, personal links) face the internet. The administration with bank data answers only through a VPN (WireGuard) or the club's LAN. An optional [VPN container](ops/vpn.md) lets the board invite people by QR code.
- **Encrypted:** IBANs, waiting sign-ups and stored passwords are encrypted with a key that stays with you.
- **Your own server:** a small server is enough; one `docker compose up` starts everything. No data goes to the makers of Vereinsheim.
- **Open:** every function is an HTTP route ([API reference](api/index.md)), usable by scripts and AI agents with a token.

## Get started

1. [Install](ops/installation.md) Vereinsheim with Docker on a server, or try it on Windows with `start.bat`. For one computer without a server there is the [desktop app](ops/desktop.md).
2. **Switch** with the help of an AI assistant: the [AI prompt](downloads.md) turns your club's website, flyers and fee rules into a setup file; the member list comes in from Excel or CSV ([template](downloads.md)).
3. Read the [user guide](guide/index.md); in the app, *Help* opens it.

!!! warning "No warranty"
    Vereinsheim is free software under the GNU Affero General Public License v3.0 and comes **without any guarantee or warranty**; you run it **at your own risk** (licence sections 15 and 16). Whoever runs it is responsible for the server, the backups and the protection of the members' data.

[Source code on GitHub](https://github.com/qwertz098/Vereinsheim) · [Operations](ops/index.md) · [API reference](api/index.md) · [Downloads](downloads.md) · Licence: [AGPL-3.0](https://github.com/qwertz098/Vereinsheim/blob/main/LICENSE)
