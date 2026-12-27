# Vereinsheim – notes for agents

Follow the conventions in `qwertz098/Konventionen` (README). This file lists what is specific to this project and
where it deviates (with the reason). The plan (German) is `docs/PLAN.md`, decisions are in `docs/decisions.md`.
Work in progress and what to do next: `docs/UEBERGABE.md` (German; delete it once it is worked off).

- **What it is:** club management for a sports club: members and families, groups, fees with SEPA direct debit,
  a sign-up portal, attendance lists, coach payments, petty cash, exports, statistics and the club website.
  AGPL-3.0-or-later.
- **Layout:** `backend/` FastAPI app (`app/`, tests in `tests/`), `frontend/` Vue 3 + Vite + TypeScript, `caddy/`
  the web server config, `scripts/` checks, `docs/` plan, decisions and the user guide.
- **Language:** code, comments, commit messages, reference docs in English. UI and user guide default to English,
  German is the first translation and always complete (English fallback). UI texts only through
  `frontend/src/locales/*.json` (checked by `scripts/check-i18n.mjs`); server texts through `backend/app/i18n.py`.
  Guide: `docs/<name>.md` and `docs/de/<name>.md`, updated together (`docs/ops/` and `docs/de/ops/` likewise). Dates in the UI follow the language
  (deviation, see decisions 2026-12-20); in the database, API and files ISO 8601.
- **Dependencies:** newest versions, no pins in manifests (`uv.lock` and `package-lock.json` are committed); resolve
  incompatibilities instead of pinning old versions. Raise them with `./ci.sh update` whenever you work here
  (`scripts/latest.py` lists what is behind); if a new version breaks something, fix the cause (adapt the code, replace the
  package), never go back. `tests/test_latest.py` refuses pins, upper bounds and fixed image tags. Licences MIT, Apache-2.0, BSD, ISC, Zlib only (fonts OFL),
  checked by `scripts/check_licenses.py` (image build) and `frontend/scripts/check-licenses.mjs` (web build).
  Exceptions: cffi (MIT-0, via cryptography); Pillow (MIT-CMU, accepted by Kristian 2026-12-20); certifi and
  pathspec (MPL-2.0) only as build tools of the documentation (dependency group `docs`, `check_licenses.py --docs`,
  never shipped); TypeScript comes as `@typescript/typescript6` because vue-tsc needs the JavaScript API that
  TypeScript 7 does not have (decisions 2026-12-20).
- **Containers:** `compose.yaml` runs everything; built image `${REGISTRY:-local}/vereinsheim-app:${TAG:-latest}`
  (API and web app in one), plus Caddy. `start.bat` starts locally, `deploy.bat <host> <port>` pushes to the
  registry, `deploy-verknuepfung.bat` makes the desktop shortcut. SQLite in the volume `data` (no database
  container). `compose.mail.yaml` adds the mail server, `compose.demo.yaml` is the public demo. Caddy has the fixed
  address `.2` in the network `edge` (the app believes forwarded addresses only from there; Docker gives out addresses
  from `ip_range` only) and calls the app `app-edge`, never `app`. Updates always with `up -d --force-recreate`. All of
  this is checked by `tests/test_stacks.py`.
- **Architecture:** every feature is a command in the registry (`backend/app/commands.py`, `@command`); the HTTP API
  is generated from it (`app/api.py`, OpenAPI at `/api/openapi.json`, shown in the app under Settings › API
  reference); the web app only calls these routes. Commands that
  strangers may call (`access="public"` or `"link"`) live under `/public/`, administration commands never do;
  Caddy's public site passes only `/api/v1/public/*`. Schema changes: always a new entry in `app/migrations.py`
  plus the ORM class in `app/models.py` or the module's (a test checks both agree). Migrations 1 (core) and 2 (the
  modules' `schema.py`) never change, before 0.1.0 too (`tests/test_migrations.py` holds them). A migration may
  rebuild a table: foreign keys are off while it runs and checked before it is committed. Settings that a club changes are stored settings
  (`app/settings.py`), not code.
- **Modules:** everything but the member list is an optional module (`app/modules.py`); a module's commands call
  `modules.require(ctx, "<module>")` first, the app hides switched-off modules.
- **Menu:** a new administration page gets its route in `frontend/src/router.ts` and its entry (right, module, group) in
  `frontend/src/menu.ts`; the menu and the first page after signing in follow that list. The web app loads only the
  chosen language's texts (`i18n.ts`); `scripts/check-bundle.mjs` limits the entry script.
- **Website:** module "homepage" in `backend/app/homepage/` (its tables in `schema.py`, made by migration 2;
  its server texts in `messages.py`; right "homepage" in `roles.py`). Addresses come from the page structure
  (`paths.py`: resolve, redirects of old addresses, short links `/p/<code>`, reserved names); public pages are one
  catch-all route in `frontend/src/views/site/`, editing in `views/homepage/`. Markdown is rendered on the server
  (`markdown.py`, no raw HTML); pictures are made anew with Pillow (`images.py`); a photo is public only when
  published content uses it and everybody tagged agreed (`consent.py`, topics chosen in `topics.py`).
- **Own touch:** address form Sie/Du (`app/owntexts.py`, setting "address", put into `i18n.ADDRESS` by `commands.run`
  and the worker; formal German under "de", the informal variant under "de@du" in `i18n_own.py` or beside the text;
  `i18n.MEMBER_FACING_*` names what members read; web app: `de-du.json` overlaid on `de.json` by `setAddressForm`,
  checked by `check-i18n.mjs`). Own texts with named placeholders (`owntexts.CATALOG`, filled by plain replacement).
  Every PDF comes from `letterhead.document` (no `pdfs.Document` elsewhere, a test checks it): letterhead, DIN 5008
  window, footer columns, page numbers. Receipt numbers get their label when they are given (`receipt_label`,
  `pc_entry.label`, never changed). Terms (`app/terms.py`): terms of use are the consent topic "terms", required at
  sign-up; per version the board chooses whether existing members are asked too (`consent_text.ask_members`); privacy
  notice and imprint are a setting; public page `/terms/<doc>`.
- **Resting membership:** `member_pause` (first and last day, no reason: it would be health data), changed with the
  member (`pauses`); `members.member_paused(day)` in SQL. The person stays a member (`member_current`), so every other
  query is right without knowing of it; only fees (`fees.resting_months`, whole months, `paused_percent`), assemblies
  (`paused_vote`), work hours, anniversaries, the federation report and attendance lists ask.
- **Archive:** `app/archive.py`: former members archived (hidden everywhere, data kept, statistics of earlier days
  count them), the guard `check_not_archived` in every command that changes a member, retention marks by the daily
  job, final deletion (right `members.delete`, board, typed name) through the forget hooks; a module from another
  branch registers its own with `archive.on_forget`. Daily hooks (`archive.on_daily`) run each in its own
  transaction (`jobs.step`); a failure is logged and shown to the board on the start page. A message that names members
  stores their ids too (`messages.named`), so the log can forget them. Fee runs keep deleted people until their own retention ends
  (`app/feeforget.py`).
- **Attendance:** module "attendance" in `backend/app/attendance/` (tables in `schema.py`, made by migration 2;
  pure plan rules in `plan.py`; texts in `messages.py`; right "attendance"). The coach's personal link is general
  (`app/coachlinks.py`, kind "coach", `/coach#<token>`, tag/right "coaches") and also opens the website part
  (`homepage/coach.py`); the coach page is `frontend/src/views/coach/` and installs as an app (`app/pwa.py`,
  `frontend/public/coach-sw.js`, offline queue `src/coachQueue.ts`, the link on the device `src/coachLink.ts`). Links
  are made only with the right "attendance"; the PIN count sits on the link row (`check_pin`, its own short write
  before the request's session); missing consents in
  the coach's list, asked in person: `consent.py` (coach role only, never the address book's topic); audited reads run without the write lock (`commands.run_new`).
- **Petty cash:** module "pettycash" (off by default) in `backend/app/pettycash/` (tables and triggers in `schema.py`,
  made by migration 2; texts in `messages.py`; rights "pettycash" for keepers' own boxes and "pettycash.all").
  Entries are never deleted or changed in what they booked (triggers; `PRAGMA recursive_triggers` in `db.py`);
  amounts in the club's currency (`money.py`; `settings.on_currency_change` refuses a change once booked); files are
  background jobs with temporary files (`reports.py`); PDF receipts are checked with pypdf, never rewritten.
- **Coach payments:** module "coachpay" (off by default) in `backend/app/coachpay/` (tables in `schema.py`, made by
  migration 2; texts in `messages.py`; right "coachpay": board and treasurer, "coachpay.confirm": board). Runs per period from the
  attendance lists (`core.compute`, idempotent; sessions coaches added count once confirmed), rates inherited club →
  department → group → person, allowances per year (`cp_allowance`, defaults in `core.DEFAULT_ALLOWANCES`). Transfer
  file pain.001.001.09 in `app/sepa_transfer.py` (XSD-checked in the tests); statements by e-mail through
  `messages.MAIL_BUILDERS` (`message_recipient.mail_ref`); anonymised after the retention through `archive.on_daily`.
- **Competitions:** module "competitions" (off by default) in `backend/app/competitions/` (tables in `schema.py`,
  made by migration 2; pure rules in `rules.py`: age classes, typed results as integers in thousandths, order,
  personal bests, seasons; texts in `messages.py`; right "competitions"). Coaches enter their groups' results through
  the coach link (`coach.py`; `coachlinks.Coach.competition_groups`); results on the website only with the consent
  topic of the template "results_public" (`public.py`); deleted members stay as "(deleted person)" (`core.forget_member`).
- **Training plan:** module "training" (off by default) in `backend/app/training/` (tables `tr_*` in `schema.py`, made
  by migration 2; pure rules in `rules.py`: minutes, the week before, cycles, statistics, correlation; texts in
  `messages.py`; right "training"). Plans belong to attendance sessions by slot and day or record, or are free;
  coaches plan through the coach link (`coach.py`, `coachlinks.Coach.training_groups`, online only); participants'
  anonymous feedback through `/feedback#<token>` (`public.py`, off by default); web app `frontend/src/views/training/`
  (the plan editor is shared with the coach page).
- **Privacy notice:** `backend/app/privacy/` (tag "privacy", board only; table in `schema.py`, made by migration 2):
  facts from the modules and settings (`facts.py`, never member data), questionnaire (`answers.py`), the notice per
  GDPR Art. 13/14 in de/en (`texts.py`; **every module in `modules.MODULES` needs a paragraph in `MODULE_TEXTS`**, a
  test fails otherwise), AI prompt (`prompt.py`), versions with diff, publishing (each version once) as the club's
  privacy notice (`terms.publish_info`, /terms/privacy). It states what the code does: change retention, deletion,
  encryption, recipients or browser storage and its sentence changes too. German texts neutral or in both address forms (`_l(…, du)`, a test checks).
- **Donations:** module "donations" (off by default) in `backend/app/donations/` (tables and triggers in `schema.py`,
  made by migration 2; texts in `messages.py`, the official German receipt wording in `messages.FORM`, never
  translated; right "donations": board and treasurer). Receipts (Zuwendungsbestätigungen) after the BMF samples of
  2013 (`forms.py`, euros only, on the letterhead with the issuer on top, one page, amounts in words `words.py`),
  checked against the notice's age on the day of issue (`core.valid_until`, § 63 Abs. 5 AO), numbered per year, stored as the club's copy, duplicates are the stored
  copy stamped, cancelled never deleted, a donation certified once (trigger `don_line_once`). Membership fees are never
  donations. Bank rows become donations through `payments.core.on_booked_elsewhere` (`bank.py`); retention through
  `archive.on_daily`, deleted members through `archive.on_forget`.
- **Work hours:** module "workhours" (off by default) in `backend/app/workhours/` (tables in `schema.py`, made by
  migration 2; pure rules in `rules.py`: what a member owes, families together, the amount; texts in `messages.py`;
  rights "workhours": board and membership, "workhours.charge": board). Shifts with places and waiting lists; members
  sign up through their helper link (`link.py`, kind "helper", `/helper#<token>`, at most `CHANGES` per 15 minutes),
  leads confirm there or in the coach link (`coachlinks.Coach.workhours`); closing a year (`years.py`, once, with the
  balances' check) makes further claims (`payments` `fee_claim`, kind "charge"), keeps each account with its people
  (`wh_charge_person`) and locks the year.
- **Honours:** module "honours" (off by default) in `backend/app/honours/` (tables in `schema.py`, made by migration
  2; pure rules in `rules.py`: anniversaries over every membership, 29 February, birthdays; right "honours": board and
  membership, "honours.birthdays": board). Certificates with the letterhead's name, logo and colour only, a text per
  occasion, placeholders replaced without `str.format`;
  congratulations in public only with the consent template "congratulations_public".
- **Assemblies:** module "assembly" (off by default) in `backend/app/assembly/` (tables in `schema.py`, made by
  migration 2; pure rules in `rules.py`: invitation deadline with holidays, voting rights on the day, quorum, majorities,
  elections, terms; texts in `messages.py`; rights "assembly" for the board and "assembly.minutes" also for the role
  "secretary"). Counts only, never who voted how. The body's rules are fixed on the meeting when it opens (`asm_meeting.rules`,
  `core.keep_rules`): read them with `core.meeting_body`, never from the body. Every other change of what the minutes
  say calls `core.unsign` (takes the first signature back); both signatures store the PDF and lock the meeting. Invitations by e-mail through
  `messages.MAIL_BUILDERS`, letters and minutes in `papers.py`; terms end through the archive hooks (`core.py`).
- **Halls and inventory:** module "facilities" (off by default) in `backend/app/facilities/` (tables in `schema.py`,
  made by migration 2; pure rules in `rules.py`: parts that overlap (`footprint`), days of recurring bookings,
  opening hours; texts in `messages.py` with "de@du" for member texts; right and role "facilities"). Trainings come
  from the attendance plan without changing it (`fac_schedule_link`, else the place text matched by name,
  `core.trainings`); bookings and coaches' requests (`coach.py`, `coachlinks.Coach.facility_groups`) are checked by
  `core.check`; calendar link and the website's anonymous occupancy in `public.py`; inventory with lending and
  reminders (`inventory.py`, `messages.MAIL_BUILDERS`), keys with signatures (`keys.py`; `archive.on_deletable` refuses
  deleting a holder, `on_forget` leaves "(deleted person)"); renters' data ends with the retention (`keys.daily`).
- **Qualifications:** module "qualifications" (off by default) in `backend/app/qualifications/` (tables in `schema.py`,
  made by migration 2; pure rules in `rules.py`: validity, renewals, traffic lights, certificate interval and age,
  who needs what; texts in `messages.py`, "de" formal and "de@du" where a person is addressed; rights "qualifications":
  board, membership, role "childprotection"; "qualifications.certificates": board and childprotection). Police
  certificates only as § 72a (5) SGB VIII notes (seen, date of issue, by whom, relevant entries), deleted by the daily job
  after the activity ends (`archive.on_daily`); the lead check hooks into `members.LEAD_HOOKS`; reminders through
  `messages.MAIL_BUILDERS` (and `MAIL_FOOTERS`) once per item (`qual_reminder`); licences beside the coach payments via
  `coachpay.core.PERSON_LABELS`; coaches see their own on the link (`coach.py`).
- **Formatted texts:** Markdown, never HTML from people. `app/homepage/markdown.py` renders pages (photos `photo:<id>`),
  `app/richtext.py` messages and consent texts (line breaks kept, pictures `picture:<number>`, also as plain text and for
  WhatsApp). Web app: `components/MarkdownEditor.vue` with `src/markdown.ts`; shown in class `prose`. Messages go out as HTML
  plus text with their pictures inside (`messages._letter`, files in `message_file`). A
  mail builder that returns `richtext.Markdown` gets the same (a plain `str` stays plain): put its parts together with
  `richtext.join`, which escapes everything that is no `Markdown`; own texts through `own.rich`. PDFs: `richtext.paper` makes
  a `pdfs.Rich` for a section's row. Assembly texts show the meeting's attachments (`picture:<attachment id>`,
  `assembly/papers.pictures`; web app `views/assembly/MeetingText.vue`). Short notes keep a textarea.
- **Automatic e-mails:** `app/automails.py` (switches under "messages", board only, all off at first; whom to write to:
  `recipient`, a minor's guardian; `queue`, `text`). Texts and builders stand with their subject: `portal.py` (sign-up
  received, accepted), `consents.py` (requests by hand and by the daily round `ask_about_new_texts`), `cancellation.py`.
  Register a kind with `automails.register` (its switch, builder, reason not to send); `send_left` sends at every start
  and night what a job left. Links are made when the e-mail goes out. What is written to somebody who is no member goes with the sign-up (`forget`).
- **Confirmation of membership:** `app/membership_letter.py` (no module: made anew each time, never stored):
  PDF and e-mail on the member (right "members"), signed on screen if wanted (table `message_signature` until sent, a day at most; `messages.RECIPIENT` tells a mail builder whose e-mail it makes), `my_proof` in the members' area (setting `proof`).
- **Desktop app:** one computer, no Docker (`VH_LOCAL`, set only by the app itself). `desktop/` is the Tauri window
  (`src-tauri/src/main.rs` window, menu, links, downloads; `server.rs` the child process), `backend/app/desktop.py`
  the process it starts (JSON lines on stdout, ends when stdin closes), `local.py` who gets in (one-time ticket,
  optional password, the one account "local" with every right), `localdata.py` the files `data.key` and
  `password.json`. `modules.SERVER_ONLY` are always off and `links.make` refuses (`needs_server`); the web app hides
  them with `look.local`: a new feature that hands out a link or needs a public address does the same, and leaves out the
  settings about it. Texts that say something else there: `locales/<language>-desktop.json` (laid over the others by
  `setDesktop`); `e2e/desktop.spec.ts` reads every page for words of a server. Its encrypted
  backups hold the data key (`Manifest.data_key`, `backup._adopt_key`). `desktop/scripts/build_server.py` bundles
  Python, app and web app; installers with every published release or by hand
  (`.github/workflows/desktop.yml`). Rust licences: `scripts/check_crates.py`.
- **Shared folder** (desktop app, several computers): `backend/app/shared/` (`folder.py` states and who works,
  `documents.py` the files, `core.py` working/reading, publish and adopt, `admin.py` commands, tag "shared"). `core.decide`
  is the only place that judges the folder. A computer that reads refuses every `write` command (`commands.write_guard`) and
  runs no worker and no daily jobs (`shared.may_write`): a new background task must ask it too. A new kind of stored file goes
  into `documents.READABLE` (its name comes from `app/filenames.py`) or `SEALED` (a test asks). What the data came from lies in
  `shared.json`, never in the database.
- **Key rotation:** `app/keyrotation.py` finds encrypted values by the name `*_enc` (columns and stored settings): name
  new ones so.
- **Guided procedures:** `backend/app/guides/` (always there, no module; tables in `schema.py`, made by migration 2; tag
  "guides", right "members", set-up and change of the board also "club"): `steps.STEPS` lists the steps of each kind with
  their check, module and right; a step's state is computed from the data, only people, ticks and skips are stored.
  `POST /guides/{id}/groups` changes both coaches at once. Web app `frontend/src/views/guides/`: the tools of a step
  (`tools.ts`) are the existing pages' components (prop `embedded`) or links; texts under `guides.steps.<kind>.<step>`
  (`title`, `text`, optional `points`, one per line). `guides.ts` keeps the way back shown by `AdminLayout.vue`. A new
  module that a new coach or board has to think of gets a step here.
- **Members' area:** module "memberarea" (off by default) in `backend/app/memberarea/` (tables `ma_*` in `schema.py`,
  made by migration 2; pure rules in `rules.py`: ages, one parent behind several contacts; texts in `messages.py`;
  right "memberarea": board and membership). Members and guardians sign in at `/my` (`signin.py`: personal link, link
  that works once, password; cookie `__Host-vh_member`, never the administration's). Commands of signed-in members have
  `access="member"` under `/public/my/`, call `access.viewer(ctx)` first and take every member id through
  `viewer.person(id)`. A module adds its page with `@access.part("<module>")` on the server and an entry in
  `frontend/src/views/my/parts.ts` (page and a short block for the start; tab text `my.tabs.<module>`).
- **Training in the members' area:** `attendance/member.py` (part "attendance": coming and last sessions, `att_absence` =
  told ahead, no reason, no attendance; kept `KEEP_DAYS`), `training/member.py` (only plans with `tr_plan.shared`, never
  notes or feedback), `competitions/member.py` (no fee, no note); pages in `frontend/src/views/my/`, `useWho`/`WhoSelect`
  for the person; lines over time through `components/LineChart.vue` (`competitions/ResultCurve.vue`).
- **Sports Badge:** module "badges" (off by default) in `backend/app/badges/` (tables `bdg_*` in `schema.py`, made by
  migration 2; pure rules in `rules.py`: points, levels, age in the year, how long swimming counts; right "badges": board
  and membership). The DOSB's performance tables are not shipped: the club enters the points. Coaches enter results and
  swimming on their link (`coach.py`, `coachlinks.Coach.badge_groups`, this and the last year); badges only the board.
  Everything goes with the member (CASCADE).
- **Layout:** one look for all pages; the shared rules are classes in `styles.css`, never copied, changed or named again
  in a component (`src/layout.test.ts` asks), colours only from its tokens. Page: `h1` (`.title-row` with buttons beside
  it), tabs only through `components/SectionTabs.vue` (`groups` for many: a list beside the page from 1000 px), then
  `.toolbar` (what it is or filters left, steps right, the most important one last and `primary`), then `.card`s, their
  heading with buttons in `.head`. Lists stand in a `.card`: `table.list` where entries have columns (`num` on head and
  cell of amounts and counts; dates and numbers of receipts left), else lines `.row` with `.grow` and buttons, or
  `components/ListRow.vue` where the whole line opens something. Row buttons in `<div class="row-actions">` inside the
  cell, the deleting one last. States are one mark, `<span class="state …">`. One of a few views is `.segment`; the way back
  from an entry is `components/BackLink.vue` above its title. Words: "Edit" for changing an entry, "New …" for a record,
  "Add …" for a part of one, "Create" for links, tokens and what there is once; `common.change` ("Change") only for
  picking somebody else. A form opened from a list gets `v-reveal="key"`
  (`composables.ts`; a key that survives saving; `.edit` for a form that is always there). Icons only through `WbIcon`
  (`snap.ts` keeps them on whole pixels; the set is a copy from Konventionen, new icons go there first).
  `e2e/layout.spec.ts` checks every page and tab of the menu at four widths.
- **Asking first:** one way for every step that deletes or cannot be taken back: the question in the page with
  `frontend/src/components/DeleteButton.vue` (a button that asks; `tone` for steps that are not red) or `ConfirmBox.vue`
  (asked in the middle of a step, or with more in its slot). It says what is lost. No `confirm()`, `alert()`,
  `prompt()` (`src/confirm.test.ts` refuses them), no button that turns into "really delete"; only the guard on leaving
  unsaved input asks with the browser's dialog, as the browser does itself on a reload.
- **Files:** what people upload is checked once in `app/filecheck.py` (PDF kept, picture made anew; pettycash,
  assembly, coachpay, qualifications); generated files and receipts go through `app/filestore.py` (`store()`); without Docs they land in
  `data/files`, encrypted unless the server's club switched that off (`filestore.encrypts`, `app/fileencryption.py`;
  never off in the desktop app, for the store's temporary files or for `*_enc` values). A new kind of file needs a folder and a query in `app/filenames.py` (names for people, a
  test asks); `app/docexport.py` writes all documents decrypted into a zip.
- **Docs:** `backend/app/docslink/` (optional; tag "docs", board only but for the search; table `docs_copy` in
  `schema.py`, made by migration 2): readable copies of chosen kinds of documents in Docs (qwertz098/Docs); the
  original always stays in `filestore`. No module knows of it: a thread (`sync.py`) compares the tables named in
  `kinds.py` with `docs_copy`. **A new module that stores documents people look for gets a `Kind` there** (its download
  command decides who finds it, `search.py`, and gives the path; the web app's name for it, `privacy/texts.DOCS_KINDS`).
  Never SEPA files or statements. `reading.py` lets Docs read a receipt before it is booked (`/files/inspect`, stores
  nothing; right "receipts.read" in `/me` only): suggestions, never values taken unseen. Only Vereinsheim calls
  Docs, never the other way round; people read in Docs itself only through a group that Docs' administrators gave the
  right (`client.let_groups_read`). After a restore the link is paused (`core.after_restore`). `compose.docs.yaml` is the shared network; the value of `VH_UNTRUSTED_NETS` there and in
  `compose.mail.yaml` stays the same line.
- **VPN:** `backend/app/vpn/` (optional, no module; tag "vpn", board only; table `vpn_device`, a migration of its own),
  `vpn/` the container (WireGuard, CoreDNS, nftables), `compose.vpn.yaml`. The app writes `/vpn/config/wg0.conf`, the container
  applies it and answers in `/vpn/state/status`; they share no network. The file follows every committed change of
  `VpnDevice` and `AdminUser` made through the ORM (`core._note_change`); a bulk UPDATE needs `core.try_apply()`. Private keys
  are only in the answer, never stored or logged. `scripts/smoke-vpn.sh` tries it with a real tunnel (`./ci.sh image`, image.yml).
- **Fees:** pure rules in `app/fees.py` (tested without a database), commands in `app/feeruns.py`, SEPA XML in
  `app/sepa.py` (pain.008.001.08, validated against the XSD in the tests). A changed mandate or creditor: `app/amendments.py`
  (`member.prev_*`: what the bank last saw; carried by the next final run; a new mandate is the member's explicit choice).
- **Payments:** `backend/app/payments/` (module "fees", tag/right "fees"; tables in `schema.py`, made by migration
  2; texts in `messages.py`): a claim is a fee item of a final run, its state is computed from sums of its entries
  per way (`core.py`, never stored); entries are never deleted or changed (triggers, CHECKs): undo is a reversal
  entry; the daily job takes SEPA debits as collected; further claims (return fees), credits and carrying
  open amounts into runs in `claims.py` (hooks in `feeruns` finalize/cancel and `_compute`; extra runs of kind
  "extra" ask for claims at once); bank statements `camt.py`/`mt940.py` (expat, DTD refused) and `imports.py`
  (job, matching, booked once by bank reference, `payment.base_ref`); receipts, reminders, pre-notifications and
  background files `papers.py` (reminders reuse `payrequests.build` with a level). Requests and reminders go by e-mail or as a WhatsApp text
  (`payrequests.whatsapp`; `message_get` answers each recipient's own text for the right "fees" only). Web app:
  `frontend/src/views/fees/` (OpenItems, ClaimPanel, ClaimSearch, BankImport, PaymentSettings, MemberAccount).
- **Release first:** `app/releases.py` (tag "releases", settings right "club"; table `release_hold`): fee runs with direct
  debits and messages to many wait for a release, a grace period or both (`none|delay|approval|both`, all off at first). A
  held run stays a draft (`feeruns.finalize_released` makes it final with every check again), a held message has no job
  (`messages.start_job` asks `hold_message`; only what a person sends from the administration waits). A change is a new
  hold; tokens never release; after a restore and more than a day late it asks again. A module that notes "sent on" when it
  makes e-mails registers in `MAIL_WAITED`. Web app: `src/releases.ts`, `components/ReleaseBox.vue`,
  `views/settings/ReleaseSettings.vue`.
- **Roles:** each command needs a right (`app/roles.py`), defaulted from its tag (`TAG_RIGHTS`, read and change
  apart) or set with `@command(right=…)`; checked in `commands.run` for sessions and API tokens. A new tag needs an
  entry there, else only the board may use it. The web app asks `can(right)` (`session.ts`) to hide what is refused.
- **Backups:** `app/backup.py` (commands, nightly run asked by `jobs.py`, retention, restore, CSV export), `app/backupfile.py`
  (format and encryption), `app/backupgit.py` (push with dulwich); backup role only; CLI `backup`, `restore`, `export-documents`,
  `test-restore`.
- **Audit log:** command, actor, target id and the names of the given fields, never values (`commands.audit`).
- **Texts of errors** come only from `backend/app/i18n.py` (the server answers in the request's language); the web
  app has its own only for errors that never reach the server.
- **Security:** the administration answers only through Caddy's admin site (port 8443, bound to WireGuard/LAN) and
  from `VH_ADMIN_NETS`; IBANs are encrypted (`VH_DATA_KEY`, Fernet); tokens and links are stored as SHA-256 only;
  pages send `Referrer-Policy: no-referrer` because links carry tokens.
- **Performance:** must stay quick on a small server; long work (fee runs, mail to many) runs in the background with
  progress, see the conventions README, section 6.
- **Documentation site:** MkDocs + Material, `mkdocs.yml`; `scripts/build_docs.py` builds it from `docs/` and the
  server's code (guide split at its `##` chapters, API reference, `.env.example` table, downloads) for Read the Docs
  (`.readthedocs.yaml`), GitHub Pages (`.github/workflows/pages.yml`, by hand) and the app's help (`/help`, built in
  the Dockerfile, admin site only). Tools: dependency group `docs` (`uv sync --no-dev --group docs`). Both languages
  need the same guide chapters and pages (the build fails otherwise); nothing generated is committed (`build/`). The
  help must ask no other server (checked by the script; no web fonts, no repo box); in the app it starts at
  `docs/help.md`. Material for MkDocs ends 2027-05-05: move to Zensical once it is stable.
- **Decisions:** `docs/decisions.md` (date, decision, reason; Kristian's words quoted).
- **Tests:** `docs/testing.md` says how they are organised and run, and maps every review finding to its test.
  Backend: pytest (`-n auto`), scenarios through the HTTP API in `tests/test_scenarios.py`, properties of every
  command in `tests/test_registry.py` (rights, sites, CSRF, audit, texts, modules: new commands are covered without a
  test of their own, but a new tag or an unaudited change must be classified there). Browser: Playwright in
  `frontend/e2e` with the installed Chrome (`./ci.sh e2e`). Under test, scrypt runs with a small cost and the routes
  are built once per process (`tests/conftest.py`).
- **Before pushing:** `./ci.sh` (ruff, mypy, pytest; docs build --strict; oxlint, vitest, i18n and licence checks, vue-tsc, vite build;
  browser tests); `./ci.sh image` also builds and starts the image. Check UI changes in the browser (Playwright), also
  at phone size. Every review finding gets a regression test that fails without the fix; `docs/testing.md` maps
  findings to tests. CI runs by hand only, with two exceptions: published releases
  build the desktop installers (`desktop.yml`, Kristian, 2026-12-22), and (Kristian, 2026-12-21) `.github/workflows/image.yml`
  runs `./ci.sh` on every push to `main` and then publishes `ghcr.io/qwertz098/vereinsheim-app`
  and `vereinsheim-vpn` (amd64 and arm64, after a smoke start of the amd64 images; tags `latest` and `v1` for `main`, `branch-<name>`, `sha-<commit>`).
- **Branches:** `main` is the trunk (Kristian, 2026-12-23: "Main hauptstrang"): start work from it and bring it back
  there once it is reviewed and green. `claude/v1` is history, nothing goes there any more.
