# Docs, the document archive

Optional: Vereinsheim puts readable copies of chosen documents into [Docs](https://github.com/qwertz098/docs), which runs as its own stack. What it does and who can open what is in the guide: [Settings › Docs](../guide/settings.md#docs). This page is about Vereinsheim reaching Docs; Docs never calls Vereinsheim.

Docs must be able to give groups read access to an app's documents (`POST /api/v1/apps/readers`, since 2026-12-22); an older Docs is refused with a message that says so.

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
4. In Vereinsheim, *Settings › Docs*: Docs is `http://docs:8080` (filled in already).

Start Vereinsheim first: the network is its own. To take the network away again, first stop Docs or take the file out of its `COMPOSE_FILE`.

| | |
|---|---|
| Network | `vereinsheim-docs`, only the app and Docs, no way to the internet; `VH_DOCS_NET` if `172.31.253` is taken |
| What Docs reaches | nothing: it asks Vereinsheim no question, and the administration is refused to this network |
| What Vereinsheim reaches | Docs with the service token, which opens only the documents of the app `vereinsheim` |

## On different servers

Docs under its `https://` address needs no extra file and no way back to Vereinsheim. Plain `http://` is accepted only for addresses in your own network.

## Backups

The originals are in Vereinsheim's backup; Docs is not needed to restore the club. The service token is stored encrypted with `VH_DATA_KEY`. After a restore the link pauses until the board continues it, and so does a backup tried out on another server: there choose *Forget the connection here*, never *Continue*. Two installations on the same Docs delete each other's copies.

## Who reads in Docs itself

Nobody needs an account in Docs to search and open the documents: that happens in Vereinsheim, by its roles. An account in Docs with the same login as somebody here opens nothing.

Docs' administrators can give a **group** of theirs read access to the documents of the app `vereinsheim`: *Administration › People › Groups*. Its members can then find and read **all** copies there, whatever their kind and whatever their role here, and change none. No group has it at first. Those who run Docs' server or hold its backups can read the copies too.
