# API reference
<!-- intro of the API reference; scripts/build_docs.py adds the list of tags at API_TAGS -->

Every function of Vereinsheim is a command with its own HTTP route; the web app uses the same routes. This reference is generated from the command registry of this version. A running Vereinsheim describes itself at `/api/openapi.json` ([this version's file](../files/openapi.json)), and the app shows the routes under *Settings › API reference*.

## Access

- **Administration commands** answer only through the administration site (port 8443, reached over WireGuard or the LAN) and from the networks in `VH_ADMIN_NETS`; anywhere else the route does not exist (404).
- **Scripts and AI agents** use an API token (*Settings › API tokens*): `Authorization: Bearer vh_…`. A token acts with the rights of the administrator who made it.
- **The web app** signs in with a session cookie; with it, every changing request needs the header `X-Vereinsheim: 1`.
- **Rights:** every administration command needs one right; an administrator holds roles, and each role grants a set of rights. An API token carries roles of its own, never more than its owner's. Each command below names its right. Without it the answer is 403.
- **Public and link commands** (`/api/v1/public/…`) are what the public site passes: the club's look, the sign-up portal, confirmation and unsubscribe links. Link commands check the personal token in their body.

### Rights and roles

<!-- API_RIGHTS -->

## Requests and answers

- `GET` commands take their input as query parameters, all others as a JSON body; `{id}` and the like are path parameters.
- Unknown fields are refused. Dates are ISO 8601 (`2026-12-20`), amounts in cents.
- Errors answer with an HTTP status and `{"detail": "…", "code": "…"}`; `detail` is in the request's language (`Accept-Language`), `code` is stable for programs. A wrong input answers 422 and names the fields.
- Commands that change data write an entry into the audit log: who, which command, on what, and the names of the given fields, never their values.

## Commands by tag

<!-- API_TAGS -->
