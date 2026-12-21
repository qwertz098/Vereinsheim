"""End-to-end scenarios through the HTTP API, the way the web app calls it (session cookie, CSRF header, roles), and
the edge cases around them: calendar boundaries, names in other scripts, long input, two sessions at once, a restart
in the middle of a job, dead links and spreadsheet formulas. docs/testing.md lists what each test covers."""

import base64
import csv
import io
import json
import re
import threading
import time
import zipfile
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy import select

from app import backup, db, fees, jobs, outbox, sheets, worker
from app.dates import age_on, local, shown
from app.models import AuditLog, Job, MessageRecipient, PersonalLink

from .conftest import ADMIN, delete_member, make_client
from .test_feeruns import CREDITOR, SCHEMA, SIGNED, WHEN
from .test_mailserver import API_PASSWORD, FakeStalwart
from .test_messages import FakeSmtp
from .test_portal import SIG, person, token_of

IBAN_EVA = "DE89370400440532013000"
IBAN_JO = "DE02120300000000202051"
SMTP_PASSWORD = "smtp-secret-pw-scenario"
BACKUP_KEY = "a long backup passphrase for the scenario"

# Values the busy club sends; none may end up in the audit log (only field names do).
SECRETS = [IBAN_EVA, IBAN_JO, "eva@example.org", "0170 1234567", "Lindenweg 7", "Łukasz", "Żółć", "Muster",
           "long enough pass", SMTP_PASSWORD, "Allergie: Nüsse", "M-EVA-1"]


@pytest.fixture
def smtp(monkeypatch):
    """Messages leave through a fake SMTP connection: nothing is sent for real."""
    FakeSmtp.sent, FakeSmtp.refuse, FakeSmtp.logins = [], set(), []
    monkeypatch.setattr(outbox, "smtp_connect", FakeSmtp)
    monkeypatch.setattr(worker, "THROTTLE_SCALE", 0.0)
    from app import messages

    messages.TEST_THROTTLE.clear()
    yield FakeSmtp
    assert worker.wait(10)


def ok(r):
    assert r.status_code == 200, r.text
    return r.json()


def audit_rows() -> list[AuditLog]:
    with db.session() as s:
        return list(s.scalars(select(AuditLog)))


def assert_audit_holds_no_values(rows: list[AuditLog]) -> None:
    """Every entry: the detail is JSON with field names (and role names) only, the target an id, a file name or a
    command's own key; none of the values the club sent appears anywhere."""
    assert rows
    for row in rows:
        detail = json.loads(row.detail)
        assert set(detail) <= {"fields", "roles", "before"}, (row.command, detail)  # before: a backup file name
        assert all(re.fullmatch(r"[a-z_][a-z0-9_.]*", f) for f in detail.get("fields", [])), (row.command, detail)
        assert re.fullmatch(r"[\w.:@/-]{0,80}", row.target or ""), (row.command, row.target)  # "4/1": member/document
        for value in SECRETS:
            assert value not in f"{row.target} {row.detail}", (row.command, value)


def busy_club(admin) -> dict:
    """A club with structure, fee rules, a family with bank data, a member in another script, contacts and accounts:
    the data most commands touch. Returns the ids."""
    ok(admin.patch("/api/v1/club/look", json={"name": "Turn- und Sportverein Öhringen 1890 e. V.",
                                               "short_name": "TSV Öhringen"}))
    ok(admin.patch("/api/v1/fees/settings", json=CREDITOR))
    football = ok(admin.post("/api/v1/departments", json={"name": "Fußball"}))
    u12 = ok(admin.post("/api/v1/groups", json={"name": "U12", "department_id": football["id"]}))
    kids = ok(admin.post("/api/v1/fees/categories", json={"name": "Kinder", "age_from": 0, "age_to": 17}))
    ok(admin.post("/api/v1/fees/rates", json={"amount_cents": 6000, "valid_from": "2020-01-01"}))
    ok(admin.post("/api/v1/fees/rates", json={"category_id": kids["id"], "amount_cents": 3000,
                                              "valid_from": "2020-01-01"}))
    ok(admin.post("/api/v1/fees/rates", json={"kind": "family", "amount_cents": 9000, "valid_from": "2020-01-01"}))
    ok(admin.post("/api/v1/fees/rates", json={"department_id": football["id"],
                                              "amount_cents": 1200, "valid_from": "2020-01-01"}))
    deps = [{"department_id": football["id"], "joined_on": "2020-01-01"}]
    eva = ok(admin.post("/api/v1/members", json={
        "first_name": "Eva", "last_name": "Muster", "joined_on": "2020-01-01", "birth_date": "1985-02-28",
        "street": "Lindenweg 7", "postcode": "74613", "city": "Öhringen", "email": "eva@example.org",
        "phone": "0170 1234567", "iban": IBAN_EVA, "account_holder": "Eva Muster", "mandate_signed_on": SIGNED,
        "mandate_ref": "M-EVA-1", "notes": "Allergie: Nüsse"}))
    ben = ok(admin.post("/api/v1/members", json={
        "first_name": "Ben", "last_name": "Muster", "joined_on": "2020-01-01", "birth_date": "2016-02-29",
        "departments": deps, "groups": [{"group_id": u12["id"]}],
        "contacts": [{"kind": "guardian", "name": "Eva Muster", "email": "eva@example.org",
                      "phone": "0170 1234567"}]}))
    family = ok(admin.post("/api/v1/families", json={"name": "Muster", "member_ids": [eva["id"], ben["id"]],
                                                    "payer_member_id": eva["id"]}))
    jo = ok(admin.post("/api/v1/members", json={
        "first_name": "Łukasz", "last_name": "Żółć", "joined_on": "2020-01-01", "iban": IBAN_JO,
        "account_holder": "Łukasz Żółć", "mandate_signed_on": SIGNED, "departments": deps}))
    ok(admin.post("/api/v1/admin-users", json={"login": "kasse", "password": "long enough pass",
                                               "roles": ["treasurer"]}))
    return {"football": football, "u12": u12, "eva": eva, "ben": ben, "family": family, "jo": jo}


# --- the life of a club -----------------------------------------------------------------------------------------------

def test_club_life_from_setup_to_restore(admin, smtp):
    """Set up the club, collect the fees, take in a new member through the portal, write to the members, see members
    leave and come back, and get it all back from a backup."""
    club = busy_club(admin)

    # fee run -> SEPA file valid against pain.008.001.08, names in the SEPA character set
    run = ok(admin.post("/api/v1/fees/runs", json={"period_start": "2026-01-01"}))
    payers = {i["payer_name"]: i["amount_cents"] for i in run["items"]}
    assert payers == {"Eva Muster": 9000 + 1200, "Łukasz Żółć": 6000 + 1200}  # family rate + department
    final = ok(admin.post(f"/api/v1/fees/runs/{run['id']}/finalize", json={"collection_date": WHEN}))
    assert final["status"] == "final" and final["file_count"] == 2
    xml = admin.get(f"/api/v1/fees/runs/{run['id']}/file").content.decode()
    SCHEMA.validate(xml)
    assert "Lukasz Zolc" in xml and "Ł" not in xml and IBAN_EVA in xml

    # sign-up link -> public sign-up with a drawn signature -> accepted -> PDF filed, consents recorded
    privacy = ok(admin.post("/api/v1/consents/texts", json={
        "topic": "privacy", "required": True,
        "content": {"en": {"title": "Privacy", "body": "We keep …"}, "de": {"title": "Datenschutz", "body": "…"}}}))
    token = token_of(ok(admin.post("/api/v1/portal/links", json={"label": "Mia"})))
    stranger = make_client()
    public = {"X-Vereinsheim-Site": "public"}
    page = ok(stranger.post("/api/v1/public/join/page", json={"token": token}, headers=public))
    assert CREDITOR["creditor_name"] in page["mandate"]["mandate_text"]
    assert CREDITOR["creditor_id"] in page["mandate"]["mandate_text"]
    body = {"token": token, "person": person(), "account_holder": "Eva Neu", "iban": IBAN_EVA,
            "mandate_agreed": True, "signature": SIG, "signed_by": "Eva Neu",
            "answers": {str(privacy["id"]): True}}
    assert ok(stranger.post("/api/v1/public/join/submit", json=body, headers=public)) == {"ok": True}
    application = ok(admin.get("/api/v1/portal/applications"))["items"][0]
    mia = ok(admin.post(f"/api/v1/portal/applications/{application['id']}/accept", json={}))["member_id"]
    docs = ok(admin.get(f"/api/v1/members/{mia}/documents"))["items"]
    assert [d["kind"] for d in docs] == ["application"]
    pdf = admin.get(f"/api/v1/members/{mia}/documents/{docs[0]['id']}")
    assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF")
    consents = ok(admin.get(f"/api/v1/members/{mia}/consents"))["items"]
    assert [(c["topic"], c["agreed"]) for c in consents] == [("privacy", True)]

    # consent of an existing member by personal link
    made = ok(admin.post("/api/v1/consents/links", json={"member_ids": [club["eva"]["id"]]}))["items"][0]
    consent_token = made["path"].split("#", 1)[1]
    assert ok(stranger.post("/api/v1/public/consent/page", json={"token": consent_token}))["first_name"] == "Eva"
    ok(stranger.post("/api/v1/public/consent/answer", json={"token": consent_token,
                                                          "answers": {str(privacy["id"]): True}}))
    assert ok(admin.get("/api/v1/consents/overview"))["complete"] == 2

    # a message to the group: through the outbox (fake SMTP), to the guardian
    ok(admin.patch("/api/v1/messages/settings", json={"smtp_host": "mail.example.org", "smtp_user": "verein",
                                                      "smtp_password": SMTP_PASSWORD,
                                                      "sender_address": "info@tsv.example.org"}))
    sent = ok(admin.post("/api/v1/messages", json={
        "audience": {"kind": "group", "ids": [club["u12"]["id"]]}, "route": "email", "kind": "info",
        "subject": "Training", "body": "Training fällt aus."}))
    assert worker.wait(10)
    assert ok(admin.get(f"/api/v1/jobs/{sent['job']['id']}"))["status"] == "done"
    assert [m["To"].addresses[0].addr_spec for m in smtp.sent] == ["eva@example.org"]

    # cancellation by link: the link is used once, the member gets a last day and a cancellation PDF
    jo = club["jo"]["id"]
    cancel = ok(admin.post(f"/api/v1/members/{jo}/cancel-link"))["path"].split("#", 1)[1]
    page = ok(stranger.post("/api/v1/public/cancel/page", json={"token": cancel}, headers=public))
    assert page["outcome"] == "leave" and page["left_on"]
    done = ok(stranger.post("/api/v1/public/cancel/submit", json={"token": cancel, "signature": SIG,
                                                                "signed_by": "Łukasz Żółć"}, headers=public))
    assert ok(admin.get(f"/api/v1/members/{jo}"))["left_on"] == done["left_on"]
    assert [d["kind"] for d in ok(admin.get(f"/api/v1/members/{jo}/documents"))["items"]] == ["cancellation"]
    assert stranger.post("/api/v1/public/cancel/page", json={"token": cancel}).json()["code"] == "link_invalid"

    # withdrawal before the start: never a member, owes nothing
    start = (date.today() + timedelta(days=60)).isoformat()
    soon = ok(admin.post("/api/v1/members", json={"first_name": "Sam", "last_name": "Bald", "joined_on": start}))
    ok(admin.post(f"/api/v1/members/{soon['id']}/cancel", json={"notice_on": date.today().isoformat()}))
    assert ok(admin.get(f"/api/v1/members/{soon['id']}"))["status"] == "withdrawn"

    # a former member joins again: same record, same number
    old = ok(admin.post("/api/v1/members", json={"first_name": "Otto", "last_name": "Alt",
                                                 "joined_on": "2010-01-01", "left_on": "2015-12-31"}))
    back = ok(admin.post(f"/api/v1/members/{old['id']}/rejoin", json={"joined_on": "2026-01-01"}))
    assert back["member_no"] == old["member_no"] and back["status"] in ("active", "current")

    # backup: make, test, then restore after a change and find the state of the backup again
    roles_now = ok(admin.get("/api/v1/me"))["roles"]
    assert "backup" in roles_now
    ok(admin.post("/api/v1/backup/key", json={"passphrase": BACKUP_KEY}))
    ok(admin.post("/api/v1/backup/run", json={"push": False}))
    job = backup.wait_for_job(30)
    assert job.ok, job
    listed = ok(admin.get("/api/v1/backup"))["backups"]
    assert listed[0]["test"]["ok"]
    ok(admin.post(f"/api/v1/backup/files/{listed[0]['name']}/test", json={}))
    assert backup.wait_for_job(30).ok
    before = sorted(m["id"] for m in ok(admin.get("/api/v1/members", params={"limit": 200}))["items"])
    ok(delete_member(admin, club["ben"]["id"]))  # the board deletes, with the name typed again
    r = admin.post(f"/api/v1/backup/files/{listed[0]['name']}/restore", json={"confirm": listed[0]["day"]})
    assert r.status_code == 200, r.text
    assert backup.wait_for_job(30).ok
    after = sorted(m["id"] for m in ok(admin.get("/api/v1/members", params={"limit": 200}))["items"])
    assert after == before
    assert ok(admin.get(f"/api/v1/members/{club['eva']['id']}/bank"))["iban"].replace(" ", "") == IBAN_EVA

    # nothing of what was sent is in the audit log
    assert_audit_holds_no_values(audit_rows())


def test_mail_module_off_and_on_with_a_fake_mail_server(admin, monkeypatch):
    fake = FakeStalwart()
    from app import mailcommands, stalwart

    monkeypatch.setattr(stalwart, "TRANSPORT", [fake])
    monkeypatch.setattr(worker, "THROTTLE_SCALE", 0.0)
    monkeypatch.setenv("VH_MAIL_WORKER", "0")
    monkeypatch.setenv("VH_MAIL_ADMIN_PASSWORD", API_PASSWORD)
    for name in ("VH_MAIL_API_URL", "VH_MAIL_DOMAIN", "VH_MAIL_HOST", "VH_SITE"):
        monkeypatch.delenv(name, raising=False)
    mailcommands._STATUS.clear()

    assert admin.get("/api/v1/mail/status").json()["code"] == "module_off"
    ok(admin.patch("/api/v1/club/modules", json={"mail": True}))
    ok(admin.patch("/api/v1/mail/settings", json={"domain": "tsv.example", "hostname": "mail.tsv.example",
                                                  "outgoing": "relay", "relay_host": "smtp.provider.example",
                                                  "relay_user": "tsv", "relay_secret": "relay-secret-x"}))
    ok(admin.post("/api/v1/mail/addresses/generate"))
    r = ok(admin.post("/api/v1/mail/sync"))
    assert worker.wait(10)
    assert ok(admin.get(f"/api/v1/jobs/{r['id']}"))["status"] == "done"
    assert fake.named("Domain", "tsv.example")
    # off: every mail command refuses, the data stays; on again: it is all there
    ok(admin.patch("/api/v1/club/modules", json={"mail": False}))
    assert admin.get("/api/v1/mail/addresses").json()["code"] == "module_off"
    assert admin.post("/api/v1/mail/sync").json()["code"] == "module_off"
    ok(admin.patch("/api/v1/club/modules", json={"mail": True}))
    assert {a["local"] for a in ok(admin.get("/api/v1/mail/addresses"))["items"]} >= {"postmaster", "abuse"}
    assert "relay-secret-x" not in json.dumps(ok(admin.get("/api/v1/mail/settings")))


# --- calendar boundaries ----------------------------------------------------------------------------------------------

def test_year_and_leap_day_boundaries():
    assert fees.period_of(date(2026, 12, 31), 6) == fees.Period(date(2026, 7, 1), date(2026, 12, 31))
    assert fees.period_of(date(2027, 1, 1), 6) == fees.Period(date(2027, 1, 1), date(2027, 6, 30))
    assert fees.period_of(date(2028, 2, 29), 1) == fees.Period(date(2028, 2, 1), date(2028, 2, 29))
    assert fees.period_of(date(2028, 2, 29), 12, year_start_month=3) == \
        fees.Period(date(2027, 3, 1), date(2028, 2, 29))
    # born on 29 February: one year older on 1 March in common years, on 29 February in leap years
    assert age_on(date(2016, 2, 29), date(2026, 2, 28)) == 9
    assert age_on(date(2016, 2, 29), date(2026, 3, 1)) == 10
    assert age_on(date(2016, 2, 29), date(2028, 2, 29)) == 12
    # notice on 29 February (6 weeks before the half year: 19 May)
    assert fees.earliest_leaving(date(2028, 2, 29), 6, 6) == date(2028, 6, 30)
    assert fees.earliest_leaving(date(2026, 12, 31), 6, 6) == date(2027, 6, 30)
    assert fees.months_in(fees.Period(date(2026, 1, 1), date(2026, 12, 31)), date(2026, 12, 31), None) == 1
    assert shown("2028-02-29", "de") == "29.02.2028" and shown("2026-12-31", "en") == "31 December 2026"


def test_daylight_saving_days_in_berlin():
    berlin = ZoneInfo("Europe/Berlin")
    # UTC timestamps on both change days land on the right local hour and day
    assert local("2026-03-29T00:59:59+00:00").strftime("%H:%M %Z") == "01:59 CET"
    assert local("2026-03-29T01:00:00+00:00").strftime("%H:%M %Z") == "03:00 CEST"
    assert local("2026-10-25T00:30:00+00:00").strftime("%H:%M %Z") == "02:30 CEST"
    assert local("2026-10-25T01:30:00+00:00").strftime("%H:%M %Z") == "02:30 CET"
    assert local("2026-12-31T23:30:00+00:00").date() == date(2027, 1, 1)  # New Year in the club, not yet in UTC
    # the nightly backup at 02:00 still runs on the day 02:00 does not exist, and once on the day it exists twice
    cfg = backup.BackupConfig(nightly=True, hour=2)
    spring = datetime(2026, 3, 29, 1, 0, tzinfo=berlin)
    assert not backup.nightly_due(spring, cfg, {})
    assert backup.nightly_due(spring + timedelta(hours=1), cfg, {})  # 03:00 CEST
    autumn = datetime(2026, 10, 25, 2, 0, tzinfo=berlin)
    assert backup.nightly_due(autumn, cfg, {})
    assert not backup.nightly_due(autumn.replace(fold=1), cfg, {"last_success_day": "2026-10-25"})
    # the daily jobs run once per club day and once at 03:00, also across the change
    assert jobs.due(datetime(2026, 3, 29, 1, 0, tzinfo=berlin), datetime(2026, 3, 29, 3, 0, tzinfo=berlin))
    first = datetime(2026, 10, 25, 3, 0, tzinfo=berlin)
    assert not jobs.due(first, first + timedelta(minutes=30))
    for now in (datetime(2026, 3, 29, 1, 30, tzinfo=berlin), datetime(2026, 10, 25, 2, 30, tzinfo=berlin)):
        assert 60 <= jobs.seconds_until_next_wake(now) <= 3600


def test_fee_category_by_age_around_a_leap_day(admin):
    """The category goes by the age on the period's first day: born on 29 February 2008, Lea is 17 on 1 January
    2026 (her 18th birthday is 1 March 2026), Max born 1 January 2008 is 18 that day."""
    ok(admin.patch("/api/v1/fees/settings", json=CREDITOR))
    kids = ok(admin.post("/api/v1/fees/categories", json={"name": "Kinder", "age_from": 0, "age_to": 17}))
    ok(admin.post("/api/v1/fees/rates", json={"amount_cents": 6000, "valid_from": "2020-01-01"}))
    ok(admin.post("/api/v1/fees/rates", json={"category_id": kids["id"], "amount_cents": 3000,
                                              "valid_from": "2020-01-01"}))
    for first, born, iban in (("Lea", "2008-02-29", IBAN_EVA), ("Max", "2008-01-01", IBAN_JO)):
        ok(admin.post("/api/v1/members", json={"first_name": first, "last_name": "Schalt", "joined_on": "2020-01-01",
                                               "birth_date": born, "iban": iban, "account_holder": f"{first} Schalt",
                                               "mandate_signed_on": SIGNED}))
    run = ok(admin.post("/api/v1/fees/runs", json={"period_start": "2025-12-31"}))
    assert (run["period_start"], run["period_end"]) == ("2025-07-01", "2025-12-31")
    assert {i["payer_name"]: i["amount_cents"] for i in run["items"]} == {"Lea Schalt": 3000, "Max Schalt": 3000}
    run = ok(admin.post("/api/v1/fees/runs", json={"period_start": "2026-01-01"}))
    assert (run["period_start"], run["period_end"]) == ("2026-01-01", "2026-06-30")
    assert {i["payer_name"]: i["amount_cents"] for i in run["items"]} == {"Lea Schalt": 3000, "Max Schalt": 6000}


# --- names, length, empty ------------------------------------------------------------------------------------------

def test_names_in_other_scripts_are_found_and_transliterated(admin):
    for first, last in (("Zoë", "Ğüç"), ("Ηλέκτρα", "Παπαδοπούλου"), ("Анна", "Иванова"), ("明", "王"),
                        ("Søren", "Kierkegaard")):
        ok(admin.post("/api/v1/members", json={"first_name": first, "last_name": last, "joined_on": "2020-01-01"}))
    hits = ok(admin.get("/api/v1/members/search", params={"q": "zoe guc"}))["items"]
    assert [h["last_name"] for h in hits] == ["Ğüç"]
    assert [h["last_name"] for h in ok(admin.get("/api/v1/members/search", params={"q": "анна"}))["items"]] == \
        ["Иванова"]
    names = {m["first_name"] for m in ok(admin.get("/api/v1/members"))["items"]}
    assert names == {"Zoë", "Ηλέκτρα", "Анна", "明", "Søren"}


def test_very_long_and_odd_input_is_refused_cleanly(admin):
    long = "x" * 100_000
    r = admin.post("/api/v1/members", json={"first_name": long, "last_name": "A", "joined_on": "2020-01-01"})
    assert r.status_code == 422 and r.json()["fields"] == ["first_name"]
    r = admin.post("/api/v1/members", json={"first_name": "A\nB", "last_name": "A", "joined_on": "2020-01-01"})
    assert r.status_code == 422  # one line only
    r = admin.post("/api/v1/members", json={"first_name": "A", "last_name": "B", "joined_on": "2020-02-30"})
    assert r.status_code == 422 and r.json()["fields"] == ["joined_on"]
    r = admin.post("/api/v1/members", json={"first_name": "A", "last_name": "B", "joined_on": "2020-01-01",
                                            "contacts": [{"kind": "guardian", "name": "X"}] * 21})
    assert r.status_code == 422
    stranger = make_client()
    for token in ("", "x", "x" * 10_000, "ä" * 43, "../" * 15, None, 12):
        r = stranger.post("/api/v1/public/join/page", json={"token": token})
        assert r.status_code in (404, 422, 429), (token, r.status_code)
    r = stranger.post("/api/v1/public/join/submit", content=b"{" * 50_000, headers={"Content-Type": "application/json"})
    assert r.status_code == 422
    r = admin.get("/api/v1/members", params={"limit": 10**9})
    assert r.status_code == 422
    r = admin.get("/api/v1/members", params={"q": "x" * 5000})
    assert r.status_code == 422 and r.json()["fields"] == ["q"]  # a search text has at most 100 characters
    assert admin.get("/api/v1/members", params={"q": "x" * 100}).json()["total"] == 0


# --- two sessions at once ---------------------------------------------------------------------------------------------

def test_two_sessions_writing_at_once(admin):
    """Two administrators save at the same time: both succeed (SQLite's write lock serialises them), numbers stay
    unique, nothing answers 500 "database is locked"."""
    other = make_client()
    other.post("/api/v1/auth/login", json=ADMIN)
    other.headers["X-Vereinsheim"] = "1"
    results: list[int] = []
    numbers: list[str] = []
    lock = threading.Lock()

    def work(c, prefix):
        for i in range(15):
            r = c.post("/api/v1/members", json={"first_name": f"{prefix}{i}", "last_name": "P",
                                                "joined_on": "2020-01-01"})
            with lock:
                results.append(r.status_code)
                if r.status_code == 200:
                    numbers.append(r.json()["member_no"])

    threads = [threading.Thread(target=work, args=(c, p)) for c, p in ((admin, "a"), (other, "b"))]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert results == [200] * 30
    assert len(set(numbers)) == 30
    # the same record from both sessions: the last write wins, both answers are whole records
    m = ok(admin.post("/api/v1/members", json={"first_name": "Gleich", "last_name": "Zeit",
                                               "joined_on": "2020-01-01"}))
    answers: list[int] = []

    def edit(c, city):
        answers.append(c.patch(f"/api/v1/members/{m['id']}", json={"city": city}).status_code)

    threads = [threading.Thread(target=edit, args=(c, city)) for c, city in ((admin, "Bonn"), (other, "Köln"))]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert answers == [200, 200]
    assert ok(admin.get(f"/api/v1/members/{m['id']}"))["city"] in ("Bonn", "Köln")


# --- restart in the middle of a job -----------------------------------------------------------------------------------

def test_restart_mid_job_is_resumed_by_hand_and_sends_nobody_twice(admin, smtp, monkeypatch):
    ok(admin.patch("/api/v1/messages/settings", json={"smtp_host": "mail.example.org", "smtp_user": "verein",
                                                      "smtp_password": SMTP_PASSWORD,
                                                      "sender_address": "info@tsv.example.org"}))
    ids = [ok(admin.post("/api/v1/members", json={"first_name": f"M{i}", "last_name": "Z", "joined_on": "2020-01-01",
                                                  "email": f"m{i}@example.org"}))["id"] for i in range(6)]
    gate = threading.Event()
    real_send = FakeSmtp.send_message

    def slow_send(self, msg):
        real_send(self, msg)
        if len(FakeSmtp.sent) == 2:
            gate.wait(5)  # the server stops while the third waits

    monkeypatch.setattr(FakeSmtp, "send_message", slow_send)
    sent = ok(admin.post("/api/v1/messages", json={"audience": {"kind": "members", "ids": ids}, "route": "email",
                                                   "kind": "info", "subject": "Hallo", "body": "Text"}))
    _until(lambda: len(FakeSmtp.sent) >= 2)
    stopper = threading.Thread(target=worker.shutdown, args=(10,))
    stopper.start()
    _until(worker._stop.is_set)  # the stop is asked for while the third send waits
    gate.set()
    stopper.join()
    with db.session(write=True) as s:
        job = s.get(Job, sent["job"]["id"])
        assert job.status == "interrupted"
        # as if the process died while handing one over: it stays "sending"
        open_row = s.scalars(select(MessageRecipient).where(MessageRecipient.status == "pending")).first()
        assert open_row is not None  # the stop came before the end
        open_row.status = "sending"
    make_client()  # the restart
    assert worker.wait(10)
    detail = ok(admin.get(f"/api/v1/messages/{sent['id']}"))
    assert len(FakeSmtp.sent) < 6 and detail["unsure"] == 1
    assert admin.post(f"/api/v1/messages/{sent['id']}/resume", json={}).json()["code"] == "message_unsure"
    # the one marked "sending" was never handed over here, so it is sent again; the others continue
    r = admin.post(f"/api/v1/messages/{sent['id']}/resume", json={"unsure": "resend"})
    assert r.status_code == 200, r.text
    assert worker.wait(10)
    addresses = [m["To"].addresses[0].addr_spec for m in FakeSmtp.sent]
    assert sorted(addresses) == sorted(f"m{i}@example.org" for i in range(6))  # each exactly once


# --- dead and wrong links ---------------------------------------------------------------------------------------------

def test_expired_used_and_revoked_links(admin):
    stranger = make_client()
    join = token_of(ok(admin.post("/api/v1/portal/links", json={})))
    m = ok(admin.post("/api/v1/members", json={"first_name": "Al", "last_name": "B", "joined_on": "2020-01-01"}))
    cancel = ok(admin.post(f"/api/v1/members/{m['id']}/cancel-link"))["path"].split("#", 1)[1]
    consent = ok(admin.post("/api/v1/consents/links", json={"member_ids": [m["id"]]}))["items"][0]["path"]
    consent = consent.split("#", 1)[1]
    pages = {"join": (join, "/api/v1/public/join/page"), "cancel": (cancel, "/api/v1/public/cancel/page"),
             "consent": (consent, "/api/v1/public/consent/page")}
    for _, (token, path) in pages.items():
        assert stranger.post(path, json={"token": token}).status_code == 200
    # used: a cancellation link once sent; revoked: the board takes a sign-up link back
    other = ok(admin.post("/api/v1/members", json={"first_name": "Bo", "last_name": "C", "joined_on": "2020-01-01"}))
    used = ok(admin.post(f"/api/v1/members/{other['id']}/cancel-link"))["path"].split("#", 1)[1]
    ok(stranger.post("/api/v1/public/cancel/submit", json={"token": used, "signature": SIG, "signed_by": "Bo C"}))
    r = stranger.post("/api/v1/public/cancel/page", json={"token": used})
    assert r.status_code == 404 and r.json()["code"] == "link_invalid"
    revoked = ok(admin.post("/api/v1/portal/links", json={}))
    ok(admin.post(f"/api/v1/portal/links/{revoked['id']}/revoke"))
    r = stranger.post("/api/v1/public/join/page", json={"token": token_of(revoked)})
    assert r.status_code == 404 and r.json()["code"] == "link_invalid"
    # expired
    with db.session(write=True) as s:
        for link in s.scalars(select(PersonalLink)):
            link.expires_at = "2020-01-01T00:00:00+00:00"
    for kind, (token, path) in pages.items():
        r = stranger.post(path, json={"token": token})
        assert r.status_code == 404 and r.json()["code"] == "link_invalid", kind
        # the token of one kind of link opens no other kind
        for other, (_, other_path) in pages.items():
            if other != kind:
                assert stranger.post(other_path, json={"token": token}).json()["code"] == "link_invalid"
    for path in ("/api/v1/public/unsubscribe/page", "/api/v1/public/mail/password/page"):
        r = stranger.post(path, json={"token": "y" * 43})
        assert r.status_code in (404, 409) and r.json()["code"] in ("link_invalid", "module_off"), path


def test_invalid_session_and_token(client):
    client.cookies.set("vh_session", "made-up")
    assert client.get("/api/v1/me").status_code == 401
    bot = make_client()
    for header in ("Bearer vh_madeup", "Bearer ", "Basic YWRtaW46eA==", "Bearer " + "x" * 5000):
        bot.headers["Authorization"] = header
        assert bot.get("/api/v1/me").status_code == 401, header


# --- spreadsheet formulas ---------------------------------------------------------------------------------------------

FORMULAS = ["=HYPERLINK(\"http://evil.example\",\"x\")", "+1+1", "-2+3", "@SUM(A1)", "＝1+1", "＠SUM(A1)"]
DEFUSED = ["'=HYPERLINK(\"http://evil.example\",\"x\")", "'+1+1", "'-2+3", "'@SUM(A1)", "'＝1+1", "'＠SUM(A1)"]


def test_formulas_from_an_import_are_defused_in_every_export(admin):
    """Cells starting with = + - @ tab or CR come in unchanged (they may be real names) and leave every CSV export
    with an apostrophe, so no spreadsheet program runs them (decisions: "die Exporte müssen sie entschärfen")."""
    rows = ["Vorname;Nachname;Eintritt;Ort"] + [f"{f};Formel{i};01.01.2020;{f}" for i, f in enumerate(FORMULAS[:4])]
    body = {"file": base64.b64encode("\n".join(rows).encode()).decode()}
    preview = ok(admin.post("/api/v1/members/import/preview", json=body))
    assert preview["counts"]["problem"] == 0, preview["rows"]
    done = ok(admin.post("/api/v1/members/import", json={**body, "start": 0, "count": 250, "batch": "formulas-1"}))
    assert done["imported"] == 4, done
    for i, f in enumerate(FORMULAS):
        ok(admin.post("/api/v1/members", json={"first_name": "Direkt", "last_name": f"T{i}", "city": f,
                                               "joined_on": "2020-01-01"}))
    ok(admin.post("/api/v1/members", json={"first_name": "Tel", "last_name": "Plus", "phone": "+49 170 1234567",
                                           "joined_on": "2020-01-01"}))
    stored = {m["last_name"]: m for m in ok(admin.get("/api/v1/members", params={"limit": 200}))["items"]}
    assert stored["Formel0"]["first_name"].startswith("=HYPERLINK")  # kept as typed
    ok(admin.post("/api/v1/backup/key", json={"passphrase": BACKUP_KEY}))
    ok(admin.post("/api/v1/backup/downloads", json={"kind": "export", "understood": True}))
    job = backup.wait_for_job(30)
    assert job.ok, job
    export = admin.get(f"/api/v1/backup/downloads/{job.download}")
    cells: list[str] = []
    with zipfile.ZipFile(io.BytesIO(export.content)) as z:
        for name in z.namelist():
            if not name.endswith(".csv"):
                continue
            text = z.read(name).decode("utf-8-sig")
            for row in csv.reader(io.StringIO(text), delimiter=","):
                for cell in row:
                    assert not cell.startswith(sheets.FORMULA_START) or _numeric(cell), (name, cell)
                    cells.append(cell)
    for value in DEFUSED:  # each one is there, defused
        assert value in cells, value
    assert "'+49 170 1234567" in cells  # Excel would compute a phone number with +


def _numeric(cell: str) -> bool:
    try:
        float(cell)
        return True
    except ValueError:
        return False


def _until(check, seconds: float = 5.0) -> None:
    deadline = time.monotonic() + seconds
    while not check():
        assert time.monotonic() < deadline, f"{check} did not become true"
        time.sleep(0.01)


@pytest.fixture
def test_handlers():
    """Worker handlers a test registers are removed afterwards."""
    before = dict(worker._HANDLERS)
    yield
    worker._HANDLERS.clear()
    worker._HANDLERS.update(before)


def test_worker_starts_again_after_a_stop_in_the_middle_of_a_step(admin, test_handlers):
    """A stop while a job is in the middle of a step ends the loop at its next turn; the stop marker must not stay in
    the queue, or the next start of the worker ends at once and leaves what was queued undone."""
    release = threading.Event()
    entered = threading.Event()

    @worker.handler("test-step")
    def handler(run):
        yield worker.Step("lane", 0.0)
        entered.set()
        release.wait(5)
        yield worker.Step("lane", 0.0)

    with db.session(write=True) as s:
        job = Job(kind="test-step", total=2)
        s.add(job)
        s.flush()
        job_id = job.id
    worker._put(job_id)
    assert entered.wait(5)
    stopper = threading.Thread(target=worker.shutdown, args=(10,))
    stopper.start()
    _until(worker._stop.is_set)  # shutdown has set the stop and queued its marker
    release.set()
    stopper.join()
    with db.session() as s:
        assert s.get(Job, job_id).status == "interrupted"
    @worker.handler("test-quick")
    def quick(run):
        yield worker.Step("lane", 0.0)

    with db.session(write=True) as s:
        later = Job(kind="test-quick", total=1)
        s.add(later)
        s.flush()
        later_id = later.id
    worker.start()
    worker._put(later_id)
    assert worker.wait(5)
    with db.session() as s:
        assert s.get(Job, later_id).status == "done"
