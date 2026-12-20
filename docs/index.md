---
title: Home
hide:
  - navigation
  - toc
---

<div class="vh-hero" markdown>

![](assets/logo.svg){ .vh-hero-logo }

# Vereinsheim

**Club management for sports clubs: members, fees with SEPA direct debit, sign-ups and messages, on your own server.**

For the board and the treasurer of a club with tens to a few thousand members who want their data in their own hands, without a monthly fee and without spreadsheets passed around.

[Try the demo]({{ extra.demo_url }}){ .md-button .md-button--primary } [Get started](#get-started){ .md-button } [User guide](guide/index.md){ .md-button }

</div>

The demo shows the made-up club *Die Vereinsheimer*, in English and German. Its members are invented; do not enter real data there.

## What it does

<div class="grid cards" markdown>

-   **Members and families**

    ---

    Every person with address, contacts (parents, emergency contacts) and encrypted bank data; families with one payer; departments and groups with their contact persons.

-   **Fees with SEPA direct debit**

    ---

    Fee rates by department and age, admission fees, family caps, cash payers. A fee run makes the SEPA file (pain.008) for your bank, as a draft you check first.

-   **Sign-up portal**

    ---

    New members sign up online with a personal link, give the SEPA mandate with their signature and agree to the club's texts; the board accepts them.

-   **Consents**

    ---

    Versioned texts (photos, privacy, messages) in several languages; every answer is kept with date and way, and members confirm new versions by link.

-   **Messages by e-mail and WhatsApp**

    ---

    To groups, departments or the whole club, by the club's mailbox or WhatsApp, also from a coach's own phone; with a log of who got what.

-   **Website, mail server, backups, roles**

    ---

    An optional club website, an optional mail server of its own, encrypted daily backups and roles for board, treasurer and coaches. Everything but the member list is a module you switch on when you need it.

</div>

Planned: attendance lists for coaches, coach payments, petty cash, exports and statistics.

## A look inside

<div class="vh-shots" markdown>

![The member list](assets/screenshots/members-en.webp){ loading=lazy }

![A fee run with its SEPA file](assets/screenshots/fees-en.webp){ loading=lazy }

![Writing a message](assets/screenshots/messages-en.webp){ loading=lazy }

![The sign-up portal on a phone](assets/screenshots/join-en.webp){ loading=lazy .vh-phone }

</div>

## Built to be safe

- **Two doors:** only the sign-up portal and the website are public. The administration with bank data answers only through a VPN (WireGuard) or the club's LAN.
- **Encrypted:** IBANs, waiting sign-ups and stored passwords are encrypted with a key that stays with you.
- **Your own server:** a small server is enough; one `docker compose up` starts everything. No data goes to the makers of Vereinsheim.
- **Open:** every function is an HTTP route ([API reference](api/index.md)), usable by scripts and AI agents with a token.

## Get started

1. [Install](ops/installation.md) Vereinsheim with Docker on a server, or try it on Windows with `start.bat`.
2. **Switch** with the help of an AI assistant: the [AI prompt](downloads.md) turns your club's website, flyers and fee rules into a setup file; the member list comes in from Excel or CSV ([template](downloads.md)).
3. Read the [user guide](guide/index.md); in the app, *Help* opens it.

!!! warning "No warranty"
    Vereinsheim is free software under the GNU Affero General Public License v3.0 and comes **without any guarantee or warranty**; you run it **at your own risk** (licence sections 15 and 16). Whoever runs it is responsible for the server, the backups and the protection of the members' data.

[Source code on GitHub](https://github.com/qwertz098/Vereinsheim) · [Operations](ops/index.md) · [API reference](api/index.md) · [Downloads](downloads.md) · Licence: [AGPL-3.0](https://github.com/qwertz098/Vereinsheim/blob/main/LICENSE)
