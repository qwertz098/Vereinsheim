# Public demo

A public demo shows Vereinsheim with an invented club, *Die Vereinsheimer e. V.* in German and the *Sporting Chance
Club* in English. Anyone can open the administration without a password, try it out and reset the demo. Nothing
leaves the server.

**No guarantee or warranty of any kind: whoever runs or uses the demo does so at their own risk.** The demo shows
the same notice on every page.

## What demo mode does

`VH_DEMO=1` switches it on:

- **No password, one board for all.** Every visitor is the user "Demo board" (`demo`) with every right, whatever its
  account says; cookies and API tokens are not looked at. Signing in, the first-run page, accounts, roles, API tokens
  and the own name and password are refused ("Not in the demo"), so no visitor can lock the others out. The language
  switch works.
- **Nothing is sent.** Messages are marked "would be sent (demo)" and never reach the SMTP server or the WhatsApp
  Cloud API; the SMTP test, the mail server (Stalwart) and the Git push of backups refuse. Behind that, the app refuses
  every network connection, datagram and name lookup to another machine and starting other programs (a Python audit
  hook), and in `compose.demo.yaml` the app sits on an internal network without a way out. WhatsApp "by hand" links
  open the visitor's own WhatsApp with a number from the range reserved for drama (+44 7700 900xxx). There is no SEPA
  submission: Vereinsheim only writes the file.
- **No real data.** Public forms (sign-up, consent, cancellation, unsubscribe, mailbox password) show a notice "This is
  a demo, enter nothing real" that must be confirmed first. Only the demo's invented IBANs are taken (members, sign-ups,
  member import, the club's creditor account). The club's name, short name and logo stay; the colours may change. New
  personal links (sign-up, consent, cancellation, mailbox password, coach links) are refused; the seeded
  ones work. On the website the layout and fonts may change, but not the own CSS, the hero texts or the description. Search engines
  are kept out (`robots.txt`, `X-Robots-Tag: noindex`).
- **Limits.** Request bodies of at most `VH_DEMO_MAX_BODY` bytes (default 2 MB, counted as they arrive); at most 60
  changes a minute per address; once the data folder holds more than `VH_DEMO_MAX_DATA_MB` (default 200 MB) the demo
  takes no more changes until its next reset (the reset itself still works). Backups are switched off: no nightly
  backup, no making, restoring, downloading or pushing one.
- **A banner on every page:** demo, invented data, nightly reset, nothing sent, no guarantee or warranty, the last
  reset and a **Reset demo** button. On a phone it is one line with "More"; the first visit shows everything once.
- **Only with the demo club.** On start the app seeds an empty database. Any other database stops the start, also one
  seeded to try Vereinsheim out (see below): demo mode never opens data without a password that may be real.
- `VH_ADMIN_NETS=0.0.0.0/0,::/0` (every address may use the administration) is allowed only together with
  `VH_DEMO=1`. `VH_BACKUP_DIR` is ignored in the demo.

## The demo club

Departments (ball games, gymnastics, chess) with five groups, 18 members with puns for names (Rainer Zufall,
Klara Fall, Anna Nass … / Justin Case, Sue Flay, Paige Turner …), three families with guardians, fee rules for
half-years with a child rate, a family rate and an admission fee, a final fee run of the last half-year with its SEPA
file, a payer without a mandate and one paying cash, an honorary member without fees, two sign-ups waiting for the
board and an open sign-up link, consents including photos one place at a time, a cancellation, a former member, two
messages, and for the mail module function addresses (board, treasurer, one per department) and a list (no
mailboxes: the demo has no mail server), and a website in the "classic" layout: start page, club and board page, a
page per department, a calendar with three dates and a blog with two posts (photos show landscapes only, no people)
and one coach link, and attendance lists: a weekly plan for every group, a break, about a month of attendance and
the consent for the coaches' address book. The colours are the demo club's own, the logo is the Vereinsheim mark drawn
in them.

Everything is invented: addresses in invented towns, e-mail addresses under `example.org`, mobile numbers from
Ofcom's drama range, IBANs with the bank code 00000000 (German bank codes start with their clearing area 1–8; they
may still coincide with an account somewhere, which does not matter because the demo sends nothing to a bank),
creditor ID `DE98ZZZ09999999999` (the Bundesbank's test ID). Dates follow today, so the demo looks current on every
day.

## Running it

Always with its own settings file, never a real club's `.env`:

```sh
cp .env.example .env.demo      # set VH_SITE (a real domain gets a certificate), VH_DATA_KEY, VH_HSTS=on for a domain
docker compose --env-file .env.demo -f compose.demo.yaml up -d --build
```

`--env-file .env.demo` feeds the variables of the compose file, and both containers read the same file. The stack has
its own project name (`vereinsheim-demo`), data volume and networks, so it shares nothing with a real club on the same
machine; the app refuses demo mode on a database with other data anyway. Caddy uses `caddy/Caddyfile.demo`: one
public site that passes everything to the app as the administration site, `noindex`, HSTS only with `VH_HSTS=on`.
The demo needs one app process (the image starts one; no `--workers`): the reset's cooldown, the write limit and the
reset schedule live in its memory.

| Key | Default | Meaning |
|---|---|---|
| `VH_DEMO` | set to `1` by the compose file | demo mode |
| `VH_EDGE_NET` | `172.31.252` | private network between Caddy and the demo app (a real club uses `172.31.250`, its mail server `172.31.251`) |
| `VH_DEMO_LANG` | `de` | language of the demo club (`de` or `en`); a second stack with `en` gives an English demo |
| `VH_DEMO_RESET_AT` | `03:30` | daily reset, club time (`VH_TIMEZONE`, default Europe/Berlin) |
| `VH_DEMO_RESET_HOURS` | `0` | also reset this many hours after the last reset (for busy demos); `0`: daily only |
| `VH_DEMO_MAX_BODY` | `2000000` | largest request body in bytes |
| `VH_DEMO_MAX_DATA_MB` | `200` | above this the demo takes no more changes until its next reset |

Two stacks on one machine (a real club and a demo, or demos in both languages) cannot share the ports 80 and 443: give
each an address of its own with `VH_PUBLIC_BIND`. A second demo also needs its own folder, project name
(`docker compose -p vereinsheim-demo-en …`) and `VH_EDGE_NET`.

The interface language can be switched in the demo as everywhere; the club's data stays in the language it was
seeded in.

**Updating the demo:** fetch the newest files (`git pull`), then

```sh
docker compose --env-file .env.demo -f compose.demo.yaml up -d --build --force-recreate
```

`--force-recreate` is needed for a changed Caddyfile or network ([Updates](updates.md)).

## Reset

A reset builds a fresh demo club in a new database file next to the live one (nothing of the build can reach the
live database or the background worker) and then copies it over the live database in one step (SQLite's backup API,
under the database's write lock): every request sees either the old club or the new one. It is refused while a
background job or a backup runs; the backup folder is locked and the worker stopped while it works. Everything of the
old club is removed: its files (SEPA files, PDFs, uploads), backups, restore leftovers, downloads, backup state and
keys (these before the build, so a full disk does not stop it). Open pages notice the reset with their next request,
say "The demo was reset" and start again from the first page.

- **By itself:** every day at `VH_DEMO_RESET_AT`, and every `VH_DEMO_RESET_HOURS` if set. A server that was down at
  that time resets as soon as it is up again.
- **By the host:** `docker compose --env-file .env.demo -f compose.demo.yaml exec app python -m app.demo reset`
  (`--lang en` for the English club). Refused outside demo mode.
- **By visitors:** the **Reset demo** button in the banner, after a confirmation. It needs no account, at most once in
  five minutes for everyone together.

## Trying Vereinsheim out locally

`python -m app.demo seed --lang de|en` (without `VH_DEMO`) fills an *empty* database with the same club as a
*sample*: the first-run page then asks for the first administrator, and from that moment the data counts as the
club's own. Demo mode never opens a sample database. A database that is not empty is refused; `--replace` throws away
everything in it (make a backup first).

## Other modules

Modules still on other branches (the club website) add their part once merged: the seed calls their
`demo_seed(ctx, lang)` if the module exists and skips it otherwise.
