# Docs, the document archive

Optional: Vereinsheim puts readable copies of chosen documents into [Docs](https://github.com/qwertz098/docs), which runs as its own stack. What it does and who can open what is in the guide: [Settings › Docs](../guide/settings.md#docs). This page is about the two servers reaching each other.

Docs needs the app link for any app (`POST /api/v1/apps/links`); an older Docs is refused with a message that says so. Docs must run with sign-in (`DOCS_AUTH` other than `none`): without it, it never asks who may read, and nobody can open the copies.

## Both on one server

1. In Vereinsheim's `.env`: `COMPOSE_FILE=compose.yaml:compose.docs.yaml` (Windows: `;` instead of `:`; with the mail server name all three files), then `docker compose up -d`. This makes the network `vereinsheim-docs`.
2. Let Docs join it: next to Docs' `compose.yaml` put a file `compose.vereinsheim.yaml`

    ```yaml
    services:
      docs:
        networks:
          vereinsheim: {}
    networks:
      vereinsheim:
        external: true
        name: vereinsheim-docs
    ```

    and add it in Docs' `.env`: `COMPOSE_FILE=compose.yaml:compose.vereinsheim.yaml`, then `docker compose up -d` there.
3. In Docs, *Administration › Apps*: a service token for the app `vereinsheim`.
4. In Vereinsheim, *Settings › Docs*: Docs is `http://docs:8080`, Vereinsheim is `http://vereinsheim:8000` (both filled in already).

Start Vereinsheim first: the network is its own. To take the network away again, first stop Docs or take the file out of its `COMPOSE_FILE`.

| | |
|---|---|
| Network | `vereinsheim-docs`, only the app and Docs, no way to the internet; `VH_DOCS_NET` if `172.31.253` is taken |
| What Docs reaches | one question, `POST /api/v1/docs/can-read`, with a token of its own that Vereinsheim makes when connecting; the administration is refused to this network |
| What Vereinsheim reaches | Docs with the service token, which opens only the documents of the app `vereinsheim` |

## On different servers

Docs under its `https://` address needs no extra file. Docs must reach Vereinsheim too, and the public site does not answer its question: give it a way to the administration site (WireGuard or the LAN, port 8443, a certificate Docs trusts) or to the app inside your own network. Plain `http://` is accepted only for addresses in your own network.

## Set on Docs' server

If Docs' operator pins the link in its environment (`DOCS_APP_VEREINSHEIM_URL`, `DOCS_APP_VEREINSHEIM_CAN_READ_TOKEN`), enter the value of the second one in *Settings › Docs* under *More › Read token*.

## Backups

The originals are in Vereinsheim's backup; Docs is not needed to restore the club. The service token is stored encrypted with `VH_DATA_KEY`. After a restore the link pauses until the board continues it, and so does a backup tried out on another server: there choose *Forget the connection here*, never *Continue*. Two installations on the same Docs delete each other's copies.

## Accounts

Docs asks about a person by login. Whoever manages accounts in Docs (or its sign-in proxy) can create one with the login of a board member and then read that member's copies. Give that task only to people who may see them, or use one sign-in service for both.
