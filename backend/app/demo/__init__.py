"""The demo club and the public demo instance (docs/ops/demo.md).

Kristian, 2026-12-20: "Öffentliche Demo-Instanz mit dem Verein: Die Vereinsheimer. Nimm lustige Namen. Auf deutsch
und englisch." The English club is the "Sporting Chance Club" (his choice). Everyone in it is invented; names are
friendly puns, addresses lie in invented towns, e-mail addresses under example.org (RFC 2606), mobile numbers in
Ofcom's range for drama (+44 7700 900xxx), invented IBANs with the unused bank code 00000000 (demoguard.TEST_IBANS)
and the creditor ID is the Bundesbank's test ID DE98ZZZ09999999999.

Seeding goes through the usual commands (`commands.run`), so the data passes the same checks as data typed in. It is
deterministic: the same club every time, with dates relative to today.

Command line (in the container: `docker compose -f compose.demo.yaml exec app python -m app.demo reset`):

    python -m app.demo seed  [--lang de|en]   fill an empty database with the demo club (also without VH_DEMO)
    python -m app.demo reset [--lang de|en]   replace the database with a fresh demo club (demo mode only)

A reset builds the club in a new database file aside, then copies it over the live one with SQLite's backup API,
which takes the database's write lock: readers see the old club or the new one, never half of each. Files of the old
club (SEPA files, PDFs, uploads) are removed afterwards. The server resets by itself every day at VH_DEMO_RESET_AT
(and every VH_DEMO_RESET_HOURS if set); visitors may reset from the banner, at most once in five minutes.
"""

import asyncio
import importlib
import importlib.util
import json
import logging
import math
import shutil
import sqlite3
import tempfile
import threading
import time
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any, Literal, NamedTuple, cast
from zoneinfo import ZoneInfo

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .. import auth, db, demoguard, fees, sepa
from ..commands import CommandError, Context, command, run
from ..config import ConfigError, settings
from ..dates import today
from ..demoguard import TEST_IBANS
from ..models import Base, Job, Member, Setting, StoredFile
from ..schemas import Empty, In, Out

log = logging.getLogger("vereinsheim.demo")

Lang = Literal["de", "en"]
Kind = Literal["demo", "sample"]  # see "marker" below
MARKER = demoguard.MARKER
DEMO_LOGIN = auth.DEMO_LOGIN
COOLDOWN_SECONDS = 300  # visitors reset at most this often (all together)
CREDITOR_ID = "DE98ZZZ09999999999"  # Deutsche Bundesbank's creditor ID for tests
# Modules that add their part of the demo club with `demo_seed(ctx, lang)` (others may join from other branches).
OPTIONAL_SEEDS = ("homepage", "attendance", "pettycash", "payments", "coachpay", "competitions", "training",
                  "donations", "workhours", "honours", "assembly", "facilities", "qualifications", "memberarea",
                  "badges")


# --- the club --------------------------------------------------------------------------------------------------------

CLUB: dict[str, dict[str, Any]] = {
    "de": {
        "name": "Die Vereinsheimer e. V.", "short": "Vereinsheimer", "board": "Demo-Vorstand",
        "town": "Musterstadt", "street": "Am Vereinsheim", "domain": "vereinsheimer.example.org",
        "departments": {
            "ball": ("Ballsport", "Fußball und Volleyball auf dem Platz hinter dem Vereinsheim."),
            "gym": ("Turnen", "Turnen für alle Alter in der Halle an der Schulstraße."),
            "chess": ("Schach", "Ruhig, aber nicht leise: Schach im Clubraum."),
        },
        "groups": {
            "football": ("ball", "Fußball-Knirpse", "Samstag 10–11 Uhr, für 6- bis 10-Jährige."),
            "volley": ("ball", "Volleyball gemischt", "Dienstag 19–21 Uhr."),
            "kidsgym": ("gym", "Kinderturnen", "Montag 16–17 Uhr."),
            "fit": ("gym", "Fit ab 50", "Donnerstag 10–11 Uhr."),
            "chessclub": ("chess", "Springer-Treff", "Freitag ab 18 Uhr, Anfänger willkommen."),
        },
        "category": "Kinder und Jugendliche",
        "privacy": ("Datenschutz", "Der Verein verarbeitet deine Angaben, um die Mitgliedschaft zu führen und Beiträge "
                    "einzuziehen. (Demo-Text: kein echter Datenschutzhinweis.)"),
        "rules": ("Vereinsregeln", "Wir gehen freundlich miteinander um, räumen die Halle auf und lassen den "
                  "Schachspielern ihre Ruhe. (Demo-Text.)"),
        "messages": [
            ("club", "info", "both", "Sommerfest am Vereinsheim",
             "Liebe Vereinsheimer,\n\nam letzten Samstag im Juni feiern wir unser Sommerfest. Für Kuchen sorgt "
             "Klara Fall, für den Grill Frank Reich. Bringt gute Laune mit!\n\nEuer Vorstand"),
            ("ball", "duty", "email", "Neue Trainingszeiten im Ballsport",
             "Hallo zusammen,\n\nab nächster Woche beginnt das Volleyballtraining um 19:30 Uhr.\n\nSportliche Grüße"),
        ],
        "links": ["Für Wanda Lust", "Für Ben Zinn", "Für Kurt Schluss"],
        "cancel_reason": "Zieht nach Übersee.",
    },
    "en": {
        "name": "Sporting Chance Club", "short": "Sporting Chance", "board": "Demo board",
        "town": "Sampleton", "street": "Clubhouse Lane", "domain": "sportingchance.example.org",
        "departments": {
            "ball": ("Ball games", "Football and volleyball on the pitch behind the clubhouse."),
            "gym": ("Gymnastics", "Gymnastics for all ages in the hall on School Street."),
            "chess": ("Chess", "Quiet, but never dull: chess in the club room."),
        },
        "groups": {
            "football": ("ball", "Little Kickers", "Saturdays 10–11 am, ages 6 to 10."),
            "volley": ("ball", "Mixed volleyball", "Tuesdays 7–9 pm."),
            "kidsgym": ("gym", "Kids' gym", "Mondays 4–5 pm."),
            "fit": ("gym", "Fit over 50", "Thursdays 10–11 am."),
            "chessclub": ("chess", "Knight's Corner", "Fridays from 6 pm, beginners welcome."),
        },
        "category": "Children and young people",
        "privacy": ("Privacy", "The club processes your details to keep your membership and collect fees. "
                    "(Demo text: not a real privacy notice.)"),
        "rules": ("Club rules", "We are friendly to each other, tidy up the hall and let the chess players think. "
                  "(Demo text.)"),
        "messages": [
            ("club", "info", "both", "Summer party at the clubhouse",
             "Dear members,\n\non the last Saturday in June we celebrate our summer party. Sue Flay brings the "
             "cakes, Bill Board runs the grill. Bring your best mood!\n\nYour board"),
            ("ball", "duty", "email", "New training times in ball games",
             "Hello everyone,\n\nfrom next week volleyball training starts at 7:30 pm.\n\nSporty regards"),
        ],
        "links": ["For Wanda Lust", "For Sandy Beach", "For Will Power"],
        "cancel_reason": "Moving overseas.",
    },
}

class Person(NamedTuple):
    key: str
    de: tuple[str, str]  # first and last name in the German club
    en: tuple[str, str]  # in the English one
    age: int
    gender: str
    iban: int | None  # index into TEST_IBANS
    whatsapp: bool
    departments: list[str]
    groups: list[tuple[str, str]]  # group key, role
    family: str
    extra: frozenset[str]  # exempt, cash, paused, no_mandate, notice, former, archived, no_consent


def _p(key: str, de: tuple[str, str], en: tuple[str, str], age: int, gender: str, iban_no: int | None, whatsapp: bool,
       departments: list[str], groups: list[tuple[str, str]], family: str, extra: set[str]) -> Person:
    return Person(key, de, en, age, gender, iban_no, whatsapp, departments, groups, family, frozenset(extra))


PEOPLE: list[Person] = [
    _p("chair", ("Rainer", "Zufall"), ("Justin", "Case"), 52, "m", 1, True, ["chess"], [("chessclub", "coach")], "",
     set()),
    _p("deputy", ("Klara", "Fall"), ("Sue", "Flay"), 47, "f", 2, True, ["gym"],
       [("fit", "coach"), ("kidsgym", "coach")], "", set()),
    _p("treasurer", ("Ernst", "Haft"), ("Robin", "Banks"), 61, "m", 3, False, ["chess"], [("chessclub", "participant")],
     "", set()),
    _p("coach", ("Frank", "Reich"), ("Bill", "Board"), 35, "m", 4, True, ["ball"],
     [("football", "coach"), ("volley", "participant")], "", set()),
    _p("helper", ("Mario", "Nette"), ("Pete", "Sake"), 29, "m", 5, False, ["ball", "gym"],
     [("volley", "participant"), ("kidsgym", "helper")], "", {"no_consent"}),
    _p("hella", ("Hella", "Wahnsinn"), ("Barb", "Dwyer"), 41, "f", 6, True, ["ball"], [("volley", "participant")],
     "wahnsinn", set()),
    _p("toni", ("Toni", "Wahnsinn"), ("Toby", "Dwyer"), 9, "m", None, False, ["ball"], [("football", "participant")],
     "wahnsinn", set()),
    _p("anna", ("Anna", "Nass"), ("Paige", "Turner"), 38, "f", 7, True, ["gym"], [], "nass", set()),
    _p("lotta", ("Lotta", "Nass"), ("Lucy", "Turner"), 7, "f", None, False, ["gym"], [("kidsgym", "participant")],
     "nass", set()),
    _p("paul", ("Paul", "Nass"), ("Tim", "Turner"), 11, "m", None, False, ["ball", "chess"],
     [("football", "participant"), ("chessclub", "participant")], "nass", {"no_consent"}),
    _p("wilma", ("Wilma", "Ruhe"), ("Rose", "Bush"), 44, "f", 8, False, ["chess"], [("chessclub", "participant")],
     "ruhe", set()),
    _p("ida", ("Ida", "Ruhe"), ("Holly", "Bush"), 13, "f", None, False, ["chess", "ball"],
     [("chessclub", "participant"), ("volley", "participant")], "ruhe", set()),
    _p("claire", ("Claire", "Grube"), ("Ella", "Vator"), 33, "f", 9, True, ["gym"], [("fit", "helper")], "", set()),
    _p("eva", ("Eva", "Kuierung"), ("Anita", "Bath"), 56, "f", 10, False, ["gym"], [("fit", "participant")], "",
     {"notice"}),
    _p("lasse", ("Lasse", "Reden"), ("Ray", "Gun"), 24, "m", None, False, ["chess"], [("chessclub", "participant")], "",
     {"cash", "paused"}),
    _p("theo", ("Theo", "Retisch"), ("Al", "Beback"), 78, "m", None, False, ["chess"], [("chessclub", "participant")],
     "", {"exempt"}),
    _p("ali", ("Ali", "Bi"), ("Barry", "Cade"), 30, "m", 11, False, ["ball"], [("volley", "participant")], "",
     {"no_mandate", "no_consent"}),
    _p("rudi", ("Rudi", "Mentär"), ("Hugh", "Briss"), 66, "m", None, False, [], [], "", {"former", "no_consent"}),
    # left long ago and archived; past the retention period, so the archive shows its notice
    _p("volker", ("Volker", "Racho"), ("Rusty", "Nail"), 71, "m", None, False, [], [], "",
       {"former", "archived", "no_consent"}),
]
# earlier groups (statistics and exports on an earlier day show them): person -> (group, role) from joining until
# halfway to today, when they moved to their groups of today
EARLIER_GROUPS: dict[str, tuple[str, str]] = {
    "toni": ("kidsgym", "participant"), "paul": ("kidsgym", "participant"), "ida": ("football", "participant"),
    "helper": ("football", "participant"), "claire": ("fit", "participant"),
}
FAMILIES = {"wahnsinn": ("hella", "Wahnsinn", "Dwyer"), "nass": ("anna", "Nass", "Turner"),
            "ruhe": ("wilma", "Ruhe", "Bush")}
# sign-ups waiting for the board: (first, last) German, English; age; guardian (German, English) for a child
APPLICANTS = [
    (("Wanda", "Lust"), ("Wanda", "Lust"), 31, None, ["ball"]),
    (("Ben", "Zinn"), ("Sandy", "Beach"), 8, (("Petra", "Leum"), ("Shelly", "Beach")), ["gym"]),
]


def _ascii(text: str) -> str:
    return text.lower().replace("ä", "ae").replace("ö", "oe").replace("ü", "ue").replace("ß", "ss").replace(" ", "")


def _email(first: str, last: str) -> str:
    return f"{_ascii(first)}.{_ascii(last)}@example.org"


def _mobile(n: int) -> str:
    return f"+44 7700 900{n:03d}"  # Ofcom: reserved for drama, never a real line


def _signature(seed: int) -> dict[str, Any]:
    """A drawn squiggle (deterministic), as the signature pad sends it."""
    points = [(round(0.08 + 0.021 * i, 3), round(0.5 + 0.25 * math.sin(i * 0.7 + seed), 3)) for i in range(40)]
    return {"strokes": [points], "ratio": 3}


def _born(age: int, n: int) -> date:
    t = today()
    return date(t.year - age - 1, 1 + n % 12, 1 + (n * 7) % 28)


SWISS_IBAN = "CH0900000000000000001"  # invented like the German ones (institution 00000), for a club in francs


def seed(ctx: Context, lang: Lang, kind: Kind = "demo", currency: str = "EUR") -> None:
    """Fill an empty database with the demo club, through the usual commands. The demo club pays in euros by direct
    debit; another `currency` (tests, a sample club) makes the same club without SEPA: members pay by transfer after
    payment requests, and in francs the club's account is a (made-up) Swiss IBAN for the QR-bill."""
    c = CLUB[lang]
    t = today()
    s = ctx.session
    sepa_on = currency == "EUR"
    if kind == "demo":  # the public demo's board; a sample club leaves the first-run page to its user
        user = auth.create_first_admin(s, DEMO_LOGIN, c["board"], auth.new_token())  # nobody knows the password
        user.language = lang
        ctx.user_id = user.id

    run(ctx, "club_look_update", {"name": c["name"], "short_name": c["short"], "primary": "#1f7a4d",
                                  "accent": "#e0a24a"})
    if not sepa_on:
        run(ctx, "club_currency_update", {"currency": currency})
    # structure
    dep: dict[str, int] = {}
    for i, (key, (name, text)) in enumerate(c["departments"].items()):
        dep[key] = run(ctx, "department_create", {"name": name, "description": text, "sort": i}).id
    grp: dict[str, int] = {}
    for i, (key, (dkey, name, text)) in enumerate(c["groups"].items()):
        grp[key] = run(ctx, "group_create", {"department_id": dep[dkey], "name": name, "description": text,
                                             "sort": i}).id

    # fees: half-years, the previous one collected already
    current = fees.period_of(t, 6, 1)
    previous = fees.period_of(current.start - timedelta(days=1), 6, 1)
    since = date(t.year - 5, 1, 1)
    swiss = currency == "CHF"
    run(ctx, "fee_settings_update", {
        "period_months": 6, "year_start_month": 1, "notice_weeks": 6, "proration": "month",
        "creditor_name": c["name"], "creditor_iban": SWISS_IBAN if swiss else TEST_IBANS[0],
        "creditor_id": CREDITOR_ID if sepa_on else "",
        "creditor_street": f"{c['street']} 1", "creditor_postcode": "1234" if swiss else "12345",
        "creditor_city": c["town"], "creditor_country": "CH" if swiss else "DE",
        "admission_from": current.start.isoformat()})
    kids = run(ctx, "fee_category_create", {"name": c["category"], "age_from": 0, "age_to": 17}).id
    for rate_kind, department, category, cents in (
            ("person", None, None, 3000), ("person", None, kids, 1800), ("family", None, None, 6000),
            ("person", dep["ball"], None, 1200), ("person", dep["gym"], None, 600), ("person", dep["chess"], None, 300),
            ("admission", None, None, 1000)):
        run(ctx, "fee_rate_create", {"kind": rate_kind, "department_id": department, "category_id": category,
                                     "amount_cents": cents, "valid_from": since.isoformat()})

    # members
    ids: dict[str, int] = {}
    for n, person in enumerate(PEOPLE):
        key, age, iban_no, extra = person.key, person.age, person.iban, person.extra
        first, last = person.de if lang == "de" else person.en
        deps, groups = person.departments, person.groups
        joined = date(t.year - 2 - n % 6, 1 + (n * 5) % 12, 1)
        payload: dict[str, Any] = {
            "first_name": first, "last_name": last, "birth_date": _born(age, n).isoformat(), "gender": person.gender,
            "street": f"{c['street']} {n + 2}", "postcode": "12345", "city": c["town"], "country": "DE",
            "language": lang, "joined_on": joined.isoformat(),
            "departments": [{"department_id": dep[d], "joined_on": joined.isoformat()} for d in deps],
            "groups": [{"group_id": grp[g], "role": role} for g, role in groups],
        }
        if key in EARLIER_GROUPS:
            switch = joined + (t - joined) // 2
            earlier, earlier_role = EARLIER_GROUPS[key]
            payload["groups"] = [
                {"group_id": grp[earlier], "role": earlier_role, "since": joined.isoformat(),
                 "until": (switch - timedelta(days=1)).isoformat()},
                *({"group_id": grp[g], "role": role, "since": switch.isoformat()} for g, role in groups)]
        if age >= 18:
            payload["email"] = _email(first, last)
            payload["phone"] = _mobile(n)
            if person.whatsapp:
                payload["whatsapp_on"] = joined.isoformat()
        if iban_no is not None:
            payload |= {"account_holder": f"{first} {last}", "iban": TEST_IBANS[iban_no]}
            if "no_mandate" not in extra and sepa_on:
                # a mandate unused for 36 months expires (SEPA rules): renewed within the last two years
                payload["mandate_signed_on"] = max(joined, t - timedelta(days=700)).isoformat()
        if "paused" in extra:  # a year abroad
            payload["pauses"] = [{"first_day": current.start.isoformat(),
                                  "last_day": (current.start + timedelta(days=364)).isoformat()}]
        if "former" in extra:
            payload["notice_on"] = (previous.start - timedelta(days=60)).isoformat()
            payload["left_on"] = (previous.start - timedelta(days=1)).isoformat()
            payload["departments"] = []
        if "archived" in extra:
            payload["joined_on"] = date(t.year - 16, 3, 1).isoformat()
            payload["notice_on"] = date(t.year - 12, 4, 20).isoformat()
            payload["left_on"] = date(t.year - 12, 6, 30).isoformat()
            payload.pop("whatsapp_on", None)
        ids[key] = run(ctx, "member_create", payload).id
        if "archived" in extra:
            run(ctx, "member_archive", {"id": ids[key]})
    # children: a parent as guardian contact
    for fam, (parent, _de, _en) in FAMILIES.items():
        p = s.get(Member, ids[parent])
        if p is None:
            raise RuntimeError("demo seed: the parent is missing")
        for child in PEOPLE:
            if child.age < 18 and child.family == fam:
                run(ctx, "member_update", {"id": ids[child.key], "contacts": [{
                    "kind": "guardian", "name": f"{p.first_name} {p.last_name}", "relation": "",
                    "phone": p.phone, "email": p.email, "receives_messages": True}]})
    for fam, (payer, de_last, en_last) in FAMILIES.items():
        members = [ids[x.key] for x in PEOPLE if x.family == fam]
        name = f"Familie {de_last}" if lang == "de" else f"{en_last} family"
        run(ctx, "family_create", {"name": name, "member_ids": members, "payer_member_id": ids[payer]})
    for x in PEOPLE:
        if "exempt" in x.extra:
            run(ctx, "member_fee_update", {"id": ids[x.key], "exempt": True})
        if "cash" in x.extra:
            run(ctx, "member_fee_update", {"id": ids[x.key], "payment_method": "cash"})
    run(ctx, "club_contacts_update", {"contact_member_id": ids["chair"], "deputy_member_id": ids["deputy"]})
    run(ctx, "department_update", {"id": dep["ball"], "contact_member_id": ids["coach"],
                                   "deputy_member_id": ids["hella"]})
    run(ctx, "department_update", {"id": dep["gym"], "contact_member_id": ids["deputy"],
                                   "deputy_member_id": ids["claire"]})

    # consents: privacy and rules required, photos one place at a time (the shipped templates)
    from ..consent_templates import TEMPLATES

    texts: dict[str, int] = {}
    for topic, (title, body) in (("privacy", c["privacy"]), ("rules", c["rules"])):
        texts[topic] = run(ctx, "consent_text_publish", {
            "topic": topic, "required": True, "content": {lang: {"title": title, "body": body}}}).id
    for topic, wordings in TEMPLATES:
        texts[topic] = run(ctx, "consent_text_publish", {
            "topic": topic, "content": {k: {"title": v[0], "body": v[1]} for k, v in wordings.items()}}).id
    photo_topics = [topic for topic, _w in TEMPLATES]
    for n, x in enumerate(PEOPLE):
        if {"no_consent", "former"} & x.extra:
            continue
        answers = {texts["privacy"]: True, texts["rules"]: True}
        for i, topic in enumerate(photo_topics):
            answers[texts[topic]] = (n + i) % 3 != 0  # some yes, some no: per place
        run(ctx, "member_consents_record", {"id": ids[x.key], "answers": answers, "via": "paper",
                                            "recorded_by": c["board"]})

    # finished fee run of the previous half-year, with its SEPA file
    run_id = run(ctx, "fee_run_create", {"period_start": previous.start.isoformat()}).id
    run(ctx, "fee_run_finalize", {"id": run_id, "collection_date": sepa.earliest_collection(t).isoformat()}
        if sepa_on else {"id": run_id})

    # a cancellation the club received
    run(ctx, "member_cancel", {"id": ids["eva"], "notice_on": (t - timedelta(days=9)).isoformat(), "via": "letter",
                               "reason": c["cancel_reason"]})

    # sign-up links: two used (waiting sign-ups), one still open
    made = [run(ctx, "join_link_create", {"label": label}) for label in c["links"]]
    for n, ((de_n, en_n, age, guardian, _deps), link) in enumerate(zip(APPLICANTS, made, strict=False)):
        first, last = de_n if lang == "de" else en_n
        form: dict[str, Any] = {
            "first_name": first, "last_name": last, "birth_date": _born(age, 40 + n).isoformat(),
            "street": f"{c['street']} {30 + n}", "postcode": "12345", "city": c["town"], "country": "DE",
            "language": lang}
        signer = f"{first} {last}"
        if guardian:
            g_first, g_last = guardian[0] if lang == "de" else guardian[1]
            signer = f"{g_first} {g_last}"
            form["contacts"] = [{"kind": "guardian", "name": signer, "phone": _mobile(80 + n),
                                   "email": _email(g_first, g_last)}]
        else:
            form |= {"email": _email(first, last), "phone": _mobile(80 + n)}
        answers = {text_id: True for text_id in texts.values()}
        token = link.path.split("#", 1)[1]
        link_ctx = Context(session=s, actor="public", via="api", lang=lang, client_ip="127.0.0.1")
        run(link_ctx, "join_submit", {
            "token": token, "person": form, "wants_to_join_on": (t + timedelta(days=12)).isoformat(),
            "account_holder": signer, "iban": TEST_IBANS[12 + n], "answers": answers,
            **({"mandate_agreed": True} if sepa_on else {"payment_agreed": True}),
            "signature": _signature(n), "signed_by": signer, "place": c["town"]})

    # messages: the way out is set up, but nothing leaves (demoguard): recipients show "would be sent"
    run(ctx, "message_settings_update", {"smtp_host": "smtp.example.org", "smtp_port": 587,
                                         "sender_address": f"vorstand@{c['domain']}" if lang == "de"
                                         else f"board@{c['domain']}", "sender_name": c["short"]})
    for audience, msg_kind, route, subject, body in c["messages"]:
        target = {"kind": "club"} if audience == "club" else {"kind": "department", "ids": [dep[audience]]}
        run(ctx, "message_send", {"audience": target, "kind": msg_kind, "route": route, "subject": subject,
                                  "body": body})

    _seed_mail(ctx, c, dep, ids)
    _optional_seeds(ctx, lang)
    _store_marker(s, lang, kind)


def _seed_mail(ctx: Context, c: dict[str, Any], dep: dict[str, int], ids: dict[str, int]) -> None:
    """The club's own mail server: function addresses and a list (no mailboxes: those live on a real server; the demo
    has none, and every sync is refused there)."""
    from .. import mailserver

    run(ctx, "club_modules_update", {"mail": True})
    env_domain, env_host = mailserver.env_domain()
    settings_in: dict[str, Any] = {}
    if not env_domain:
        settings_in["domain"] = c["domain"]
    if not env_host:
        settings_in["hostname"] = f"mail.{c['domain']}"
    if settings_in:
        run(ctx, "mail_settings_update", settings_in)
    board, treasury = ("vorstand", "kasse") if c is CLUB["de"] else ("board", "treasurer")
    run(ctx, "mail_address_create", {"local": board, "kind": "club", "who": "both", "board": True})
    run(ctx, "mail_address_create", {"local": treasury, "kind": "function", "member_ids": [ids["treasurer"]],
                                     "board": True})
    for key in ("ball", "gym", "chess"):
        local = _ascii(c["departments"][key][0]).replace("&", "")
        run(ctx, "mail_address_create", {"local": local, "kind": "department", "ref_id": dep[key]})
    run(ctx, "mail_list_create", {"local": f"{_ascii(c['departments']['ball'][0])}-team", "kind": "department",
                                  "ref_id": dep["ball"]})


def _optional_seeds(ctx: Context, lang: Lang) -> None:
    """Modules from other branches add their part of the demo once they are merged; until then nothing happens."""
    for name in OPTIONAL_SEEDS:
        if importlib.util.find_spec(f"app.{name}") is None:
            continue
        hook = getattr(importlib.import_module(f"app.{name}"), "demo_seed", None)
        if hook is not None:
            hook(ctx, lang)


# --- marker, build and swap ------------------------------------------------------------------------------------------

# "demo": the public demo's club (VH_DEMO=1 opens it without password); "sample": the same club seeded to try
# Vereinsheim out without demo mode. Demo mode never opens a "sample" database: someone may have started to put the
# club's real data in, and the first real administrator removes the marker altogether (auth.forget_sample).
def _now() -> str:
    return datetime.now(UTC).replace(microsecond=0).isoformat()


def _store_marker(s: Session, lang: str, kind: Kind) -> None:
    value = json.dumps({"lang": lang, "kind": kind, "reset_at": _now()})
    row = s.get(Setting, MARKER)
    if row is None:
        s.add(Setting(key=MARKER, value=value))
    else:
        row.value = value


def marker(s: Session) -> dict[str, str] | None:
    row = s.get(Setting, MARKER)
    return json.loads(row.value) if row else None


def is_demo(s: Session) -> bool:
    found = marker(s)
    return found is not None and found.get("kind", "demo") == "demo"


def is_empty(s: Session) -> bool:
    """No row in any table (a database just created and migrated)."""
    return not any(s.scalar(select(func.count()).select_from(table)) for table in Base.metadata.tables.values())


def build(target: Path, lang: Lang, kind: Kind = "demo", currency: str = "EUR") -> None:
    """The demo club in a new database file `target`. The live database and the worker are out of reach meanwhile
    (demoguard.building: db.session and worker.create raise), so nothing of the build can land in the live club."""
    engine = db.make_engine(target)
    try:
        with demoguard.seeding():
            s = db.session_for(engine, write=True)
            try:
                ctx = Context(session=s, actor=f"admin:{DEMO_LOGIN}", via="cli", lang=lang, client_ip="127.0.0.1")
                seed(ctx, lang, kind, currency)
                s.commit()
            except BaseException:
                s.rollback()
                raise
            finally:
                s.close()
    finally:
        engine.dispose()


def _swap(source: Path) -> None:
    """Copy `source` over the open database in one step (SQLite backup API: it holds the write lock while it
    copies, so every reader sees the old club or the new one)."""
    src = sqlite3.connect(source)
    raw = db.engine().raw_connection()
    try:
        dest = raw.driver_connection
        if not isinstance(dest, sqlite3.Connection):
            raise TypeError("the database is not SQLite")
        dest.execute("PRAGMA query_only = OFF")  # the pooled connection may come from a read session
        src.backup(dest, sleep=0.05)
    finally:
        raw.close()
        src.close()


def _keep(name: str) -> bool:
    db_name = settings().db_path.name
    return name in {db_name, f"{db_name}-wal", f"{db_name}-shm", f"{db_name}-journal", "files", ".backup.lock"}


def _clear_scratch() -> int:
    """Everything of the old club in the data folder but the database and its files: backups (made by visitors),
    restore leftovers, downloads, backup state and keys, half-built clubs of an earlier reset. Done before the new
    club is built, so a full disk does not stop the reset."""
    removed = 0
    root = settings().data_dir
    for path in root.iterdir() if root.is_dir() else ():
        if _keep(path.name):
            continue
        if path.is_dir() and not path.is_symlink():
            shutil.rmtree(path, ignore_errors=True)
        else:
            path.unlink(missing_ok=True)
        removed += 1
    return removed


def _clear_files() -> int:
    """Remove files no row of the (new) database refers to: SEPA files, PDFs and uploads of the old club. Under the
    write lock, so no command adds a file meanwhile."""
    root = settings().data_dir / "files"
    if not root.is_dir():
        return 0
    removed = 0
    with db.session(write=True) as s:
        kept = {root / loc for loc in s.scalars(select(StoredFile.location).where(StoredFile.store == "folder"))}
        for path in sorted(root.rglob("*"), reverse=True):
            if path.is_file() and path not in kept:
                path.unlink()
                removed += 1
            elif path.is_dir() and not any(path.iterdir()):
                path.rmdir()
    return removed


def data_size() -> int:
    """Bytes in the data folder (the demo's quota), at most every 30 seconds counted again."""
    hit = _size_cache.get("v")
    if hit and time.monotonic() - hit[0] < 30:
        return hit[1]
    total = 0
    for path in settings().data_dir.rglob("*"):
        try:
            if path.is_file() and not path.is_symlink():
                total += path.stat().st_size
        except OSError:
            continue
    _size_cache["v"] = (time.monotonic(), total)
    return total


_size_cache: dict[str, tuple[float, int]] = {}
_reset_lock = threading.Lock()


def _jobs_running() -> bool:
    from ..worker import ACTIVE

    with db.session() as s:
        return bool(s.scalar(select(func.count()).select_from(Job).where(Job.status.in_(ACTIVE))))


def replace(lang: Lang, kind: Kind = "demo") -> None:
    """Build a fresh demo club aside and put it in place of the open database; then drop the old club's files.
    Refused while a background job or a backup runs (they work on the old club); the backup folder lock is held
    throughout, and the worker is stopped for the swap and started again."""
    from .. import backup, worker

    with _reset_lock:
        if _jobs_running() or backup.current_job().running:
            raise CommandError("demo_busy", 409)
        with backup.folder_lock():
            # the old club's backups and leftovers go only in the demo; elsewhere they may be a real club's backups
            scratch = _clear_scratch() if settings().demo and kind == "demo" else 0
            with tempfile.TemporaryDirectory(dir=settings().data_dir, prefix="demo-") as tmp:
                fresh = Path(tmp) / "demo.sqlite3"
                build(fresh, lang, kind)
                running = worker.running()
                worker.shutdown()
                try:
                    _swap(fresh)
                finally:
                    if running:
                        worker.start()
            removed = _clear_files()
        backup.forget_job()  # the old club's last backup job is not this club's
    _stamp_cache.clear()
    _size_cache.clear()
    log.info("demo club (%s, %s) put in place; %d old files and %d other leftovers removed", lang, kind, removed,
             scratch)


def prepare() -> None:
    """At the start of a demo server: refuse a database that is not the demo club; seed an empty one."""
    with db.session() as s:
        demo, empty = is_demo(s), is_empty(s)
    if not demo and not empty:
        raise ConfigError("VH_DEMO=1, but the database holds data that is not the public demo's club (also a club "
                          "seeded to try things out counts as real). The demo refuses to open it without a "
                          "password; use an empty data volume of its own (docs/ops/demo.md).")
    if empty:
        replace(cast(Lang, settings().demo_lang))


def reset(lang: Lang | None = None) -> None:
    """Reset the demo (demo mode only, and only a database that holds the demo club)."""
    if not settings().demo:
        raise CommandError("demo_off", 409)
    with db.session() as s:
        if not is_demo(s) and not is_empty(s):
            raise CommandError("demo_real_data", 409)
    replace(lang or cast(Lang, settings().demo_lang))


# --- schedule --------------------------------------------------------------------------------------------------------

def last_reset() -> datetime | None:
    with db.session() as s:
        found = marker(s)
    return datetime.fromisoformat(found["reset_at"]) if found else None


def next_reset(last: datetime | None, now: datetime) -> datetime:
    """The next daily reset at VH_DEMO_RESET_AT (club time) after `now`, or VH_DEMO_RESET_HOURS after the last one
    if sooner."""
    cfg = settings()
    zone = ZoneInfo(cfg.timezone)
    local = now.astimezone(zone)
    hour, minute = (int(x) for x in cfg.demo_reset_at.split(":"))
    daily = local.replace(hour=hour, minute=minute, second=0, microsecond=0)
    if daily <= local:
        daily += timedelta(days=1)
    nxt = daily.astimezone(UTC)
    if cfg.demo_reset_hours and last is not None:
        nxt = min(nxt, max(last + timedelta(hours=cfg.demo_reset_hours), now))
    return nxt


def first_due(last: datetime | None, now: datetime) -> datetime:
    """When the first reset after a start is due: the next one after the last reset, which is now (or past) if the
    server was down at its time (it catches up at once)."""
    return now if last is None else next_reset(last, last)


async def loop() -> None:
    """The demo server's own resets; wakes at least every five minutes, so a clock jump is caught soon. Needs one
    server process (uvicorn without --workers): the cooldown, the throttle and this loop live in its memory."""
    nxt = first_due(await asyncio.to_thread(last_reset), datetime.now(UTC))
    while True:
        try:
            now = datetime.now(UTC)
            if now >= nxt:
                await asyncio.to_thread(reset)
                nxt = next_reset(datetime.now(UTC), datetime.now(UTC))
            await asyncio.sleep(max(1.0, min(300.0, (nxt - datetime.now(UTC)).total_seconds())))
        except asyncio.CancelledError:
            raise
        except Exception:
            log.exception("demo reset failed; trying again in ten minutes")
            nxt = datetime.now(UTC) + timedelta(minutes=10)
            await asyncio.sleep(60)


_stamp_cache: dict[str, tuple[float, str]] = {}


def stamp() -> str:
    """When the demo was last reset (a header on every answer: the web app sees a reset made meanwhile)."""
    hit = _stamp_cache.get("v")
    if hit and time.monotonic() - hit[0] < 5:
        return hit[1]
    last = last_reset()
    value = last.isoformat() if last else ""
    _stamp_cache["v"] = (time.monotonic(), value)
    return value


# --- commands --------------------------------------------------------------------------------------------------------

class DemoInfo(Out):
    demo: bool
    lang: str
    last_reset: str | None
    next_reset: str | None
    reset_in_seconds: int  # until a visitor may reset again (0: now)


def _info() -> DemoInfo:
    if not settings().demo:
        return DemoInfo(demo=False, lang="", last_reset=None, next_reset=None, reset_in_seconds=0)
    with db.session() as s:
        found = marker(s) or {}
    last = datetime.fromisoformat(found["reset_at"]) if "reset_at" in found else None
    now = datetime.now(UTC)
    wait = 0 if last is None else max(0, COOLDOWN_SECONDS - int((now - last).total_seconds()))
    return DemoInfo(demo=True, lang=found.get("lang", settings().demo_lang),
                    last_reset=last.isoformat() if last else None,
                    next_reset=next_reset(last, now).isoformat(), reset_in_seconds=wait)


@command("demo_info", "Whether this is the public demo, when it was reset last and resets next (public).",
         input=Empty, output=DemoInfo, method="GET", path="/public/demo", access="public", tag="system")
def demo_info(ctx: Context, _: Empty) -> DemoInfo:
    return _info()


class ResetIn(In):
    pass


@command("demo_reset", "Demo only (public): put the demo club back as it was, at most once in five minutes for all "
         "visitors together. Everything changed since is gone.", input=ResetIn, output=DemoInfo, method="POST",
         path="/public/demo/reset", access="public", tag="system", write=False, audit=False)
def demo_reset(ctx: Context, _: ResetIn) -> DemoInfo:
    # write=False: the command's own session stays unused, the reset takes the write lock itself. Public on purpose:
    # it needs no account, so no visitor can lock the others out of restoring the demo.
    if not settings().demo:
        raise CommandError("demo_off", 409)
    if not _visitor_lock.acquire(blocking=False):
        raise CommandError("demo_reset_wait", 429, 1, retry_after=10)
    try:
        wait = _info().reset_in_seconds
        if wait:
            raise CommandError("demo_reset_wait", 429, (wait + 59) // 60, retry_after=wait)
        reset()
    finally:
        _visitor_lock.release()
    return _info()


_visitor_lock = threading.Lock()
