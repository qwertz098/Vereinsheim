"""Qualifications: the pure rules (validity and its last day, renewals in time and late, traffic lights at the
boundaries, the certificate's interval and greatest age, minors by today's age, who needs what), then through the API:
kinds, records with renewals and scans, the dashboard, certificate notes and their scope by right, the check when
somebody becomes coach or helper (warn and block), reminders once per item and period, retention after the end of the
activity, the coach's own view, the coach payments' licences, forgetting a member, the letter, the module switch."""

import base64
import io
from datetime import date, timedelta

import pytest
from PIL import Image
from pypdf import PdfReader, PdfWriter
from pypdf.generic import ArrayObject, DictionaryObject, NameObject, TextStringObject
from sqlalchemy import event, select

from app import archive, coachlinks, db, outbox, worker
from app.dates import today
from app.models import AuditLog, Member, MemberGroup, StoredFile
from app.qualifications import core, rules
from app.qualifications.models import QualCertificate, QualRecord, QualReminder

from .conftest import delete_member, make_client

API = "/api/v1"
PW = "long enough pass"


def ok(r, status=200):
    assert r.status_code == status, r.text
    return r.json()


def code(r) -> str:
    assert r.status_code >= 400, r.text
    return r.json()["code"]


def iso(d: date) -> str:
    return d.isoformat()


def data_url(raw: bytes, media="application/octet-stream") -> str:
    return f"data:{media};base64,{base64.b64encode(raw).decode()}"


def png() -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (40, 30), (20, 120, 200)).save(buf, "PNG")
    return buf.getvalue()


def pdf(build=None) -> bytes:
    w = PdfWriter()
    w.add_blank_page(200, 200)
    if build:
        build(w)
    out = io.BytesIO()
    w.write(out)
    return out.getvalue()


def _javascript(w: PdfWriter) -> None:
    action = w._add_object(DictionaryObject({NameObject("/S"): NameObject("/JavaScript"),
                                             NameObject("/JS"): TextStringObject("app.alert(1)")}))
    w._root_object[NameObject("/Names")] = DictionaryObject({NameObject("/JavaScript"): DictionaryObject(
        {NameObject("/Names"): ArrayObject([TextStringObject("x"), action])})})


class FakeSmtp:
    sent: list = []

    def __init__(self, cfg, password):
        pass

    def send_message(self, msg):
        FakeSmtp.sent.append(msg)

    def quit(self):
        pass


@pytest.fixture(autouse=True)
def quiet(monkeypatch):
    FakeSmtp.sent = []
    monkeypatch.setattr(outbox, "smtp_connect", FakeSmtp)
    monkeypatch.setattr(worker, "THROTTLE_SCALE", 0.0)
    yield
    assert worker.wait(10)


# --- pure rules ------------------------------------------------------------------------------------------------------

def test_validity_runs_to_the_day_before_and_leap_days():
    assert rules.valid_until(date(2024, 3, 1), 4) == date(2028, 2, 29)
    assert rules.valid_until(date(2024, 2, 29), 1) == date(2025, 2, 27)  # 28 Feb 2025 is the day it lapses
    assert rules.valid_until(date(2024, 1, 1), None) is None
    assert rules.add_years(date(2024, 2, 29), 4) == date(2028, 2, 29)


def test_traffic_light_boundaries():
    until = date(2026, 12, 31)
    assert rules.state(until, date(2026, 12, 31), 30) == "due"  # the last valid day
    assert rules.state(until, date(2027, 1, 1), 30) == "expired"  # the day after
    assert rules.state(until, date(2026, 12, 1), 30) == "due"  # exactly 30 days ahead
    assert rules.state(until, date(2026, 11, 30), 30) == "valid"  # 31 days ahead
    assert rules.state(until, date(2026, 12, 31), 0) == "due"  # no days ahead: amber only on the last day
    assert rules.state(None, date(2026, 1, 1), 30) == "valid"  # unlimited


def test_renewal_in_time_continues_late_starts_anew():
    previous = date(2026, 6, 30)
    assert rules.renewal_until(date(2026, 3, 1), previous, 4) == date(2030, 6, 30)  # early: nothing lost
    assert rules.renewal_until(date(2026, 6, 30), previous, 4) == date(2030, 6, 30)  # on the last day: still in time
    assert rules.renewal_until(date(2026, 7, 1), previous, 4) == date(2030, 6, 30)  # a day late: from that day
    assert rules.renewal_until(date(2026, 9, 15), previous, 4) == date(2030, 9, 14)
    # a coaching licence: at most its years and 92 days from the renewal (DOSB licence system)
    assert rules.renewal_until(date(2026, 3, 30), previous, 4, 92) == date(2030, 6, 29)
    assert rules.renewal_until(date(2026, 4, 1), previous, 4, 92) == date(2030, 6, 30)
    assert rules.renewal_until(date(2026, 1, 10), previous, 2, 92) == date(2028, 4, 10)
    assert rules.renewal_until(date(2026, 9, 15), None, 4) == date(2030, 9, 14)
    assert rules.renewal_until(date(2026, 9, 15), previous, None) is None


def test_certificate_interval_and_greatest_age():
    assert rules.certificate_until(date(2021, 12, 21), 5) == date(2026, 12, 20)
    assert not rules.too_old(date(2026, 9, 21), date(2026, 12, 21), 3)  # exactly three months
    assert rules.too_old(date(2026, 9, 21), date(2026, 12, 22), 3)
    assert rules.add_months(date(2026, 11, 30), 3) == date(2027, 2, 28)
    assert rules.add_months(date(2027, 11, 30), 3) == date(2028, 2, 29)
    assert not rules.too_old(date(2026, 11, 30), date(2027, 2, 28), 3)
    assert rules.too_old(date(2026, 11, 30), date(2027, 3, 1), 3)


def test_minors_by_age_today():
    day = date(2026, 12, 21)
    assert rules.is_minor(date(2008, 12, 22), day)  # 18 tomorrow
    assert not rules.is_minor(date(2008, 12, 21), day)  # 18 today
    assert not rules.is_minor(None, day)
    assert rules.is_minor(date(2008, 2, 29), date(2026, 2, 27))
    assert not rules.is_minor(date(2008, 2, 29), date(2026, 2, 28))  # no 29 February in 2026: the day before March


def test_who_needs_what():
    kids, adults = rules.Lead(1, "coach", True), rules.Lead(2, "coach", False)
    helper = rules.Lead(3, "helper", True)
    assert rules.needed([kids], "certificate", "declaration") == "certificate"
    assert rules.needed([adults], "certificate", "declaration") == "none"
    assert rules.needed([helper], "certificate", "declaration") == "declaration"
    assert rules.needed([helper, kids], "certificate", "declaration") == "certificate"  # the strongest
    assert rules.needed([], "certificate", "certificate", "declaration") == "declaration"  # set by hand
    assert rules.needed([kids], "certificate", "certificate", "none") == "none"


# --- a club ----------------------------------------------------------------------------------------------------------

def born(years: int, days: int = 0) -> str:
    """A birth date `years` (and `days`) before today."""
    return iso(rules.add_years(today(), -years) - timedelta(days=days))


class Club:
    def __init__(self, admin):
        self.a = admin
        ok(admin.patch(f"{API}/club/modules", json={"qualifications": True}))
        self.kids = ok(admin.post(f"{API}/groups", json={"name": "Kids"}))["id"]
        self.adults = ok(admin.post(f"{API}/groups", json={"name": "Seniors"}))["id"]
        self.kim = self.member("Kim", "Kid", born(10), self.kids)
        self.sam = self.member("Sam", "Senior", born(60), self.adults)
        self.carla = self.member("Carla", "Coach", born(35), self.kids, "coach", email="carla@example.org")
        self.hank = self.member("Hank", "Helper", born(30), self.kids, "helper")
        self.adam = self.member("Adam", "Adult", born(45), self.adults, "coach")
        types = ok(admin.post(f"{API}/qualifications/types/defaults", json={}))["items"]
        self.types = {t["kind"] if t["kind"] != "licence" else t["name"]: t["id"] for t in types}
        self.c_licence = self.types["Coach C licence (DOSB)"]
        self.first_aid = self.types["first_aid"]

    def member(self, first, last, birth, group, role="participant", email=""):
        return ok(self.a.post(f"{API}/members", json={
            "first_name": first, "last_name": last, "birth_date": birth, "joined_on": "2020-01-01", "email": email,
            "groups": [{"group_id": group, "role": role, "since": "2020-01-01"}]}))["id"]

    def record(self, member, type_id, obtained, **kw):
        return self.a.post(f"{API}/qualifications/records", json={
            "member_id": member, "type_id": type_id, "obtained_on": iso(obtained), **kw})

    def certificate(self, member, issued=None, seen=None, **kw):
        body = {"member_id": member, "seen_by": "Bea Board", **kw}
        if issued is not None:
            body["issued_on"] = iso(issued)
        if seen is not None:
            body["seen_on"] = iso(seen)
        return self.a.post(f"{API}/qualifications/certificates", json=body)

    def person(self, member, client=None):
        return ok((client or self.a).get(f"{API}/qualifications/people/{member}"))

    def overview(self, client=None):
        return {p["member_id"]: p for p in ok((client or self.a).get(f"{API}/qualifications/overview"))["people"]}


@pytest.fixture
def club(admin):
    return Club(admin)


def account(admin, login: str, role_list: list[str], email: str = ""):
    ok(admin.post(f"{API}/admin-users", json={"login": login, "password": PW, "roles": role_list, "email": email}))
    c = make_client()
    ok(c.post(f"{API}/auth/login", json={"login": login, "password": PW}))
    c.headers["X-Vereinsheim"] = "1"
    return c


# --- kinds and records -----------------------------------------------------------------------------------------------

def test_module_is_off_by_default(admin):
    r = admin.get(f"{API}/qualifications/overview")
    assert r.status_code == 409 and r.json()["code"] == "module_off"
    assert admin.get(f"{API}/public/club/modules").json()["qualifications"] is False


def test_kinds_shipped_once_in_the_callers_language_and_used_ones_stay(admin):
    ok(admin.patch(f"{API}/club/modules", json={"qualifications": True}))
    de = {"Accept-Language": "de"}
    first = ok(admin.post(f"{API}/qualifications/types/defaults", json={}, headers=de))["items"]
    again = ok(admin.post(f"{API}/qualifications/types/defaults", json={}, headers=de))["items"]
    assert len(first) == len(again) == 7
    by_name = {t["name"]: t for t in first}
    assert by_name["Trainer-C-Lizenz (DOSB)"]["validity_years"] == 4 and by_name["Trainer-C-Lizenz (DOSB)"]["coaching"]
    assert by_name["Jugendleiter-Card (Juleica)"]["validity_years"] == 3
    assert by_name["Erste-Hilfe-Kurs"]["validity_years"] == 2
    assert code(admin.post(f"{API}/qualifications/types", json={"name": "erste-hilfe-kurs"})) == "qual_type_exists"
    own = ok(admin.post(f"{API}/qualifications/types", json={"name": "Trampoline", "validity_years": 1}))
    m = ok(admin.post(f"{API}/members", json={"first_name": "T", "last_name": "T", "joined_on": "2020-01-01"}))["id"]
    ok(admin.post(f"{API}/qualifications/records", json={"member_id": m, "type_id": own["id"],
                                                          "obtained_on": iso(today())}))
    assert code(admin.delete(f"{API}/qualifications/types/{own['id']}")) == "qual_type_used"
    ok(admin.post(f"{API}/qualifications/types", json={**{k: own[k] for k in ("id", "name")}, "active": False}))
    r = admin.post(f"{API}/qualifications/records", json={"member_id": m, "type_id": own["id"],
                                                           "obtained_on": iso(today())})
    assert code(r) == "qual_unknown_type"  # switched off: no new records
    ok(admin.delete(f"{API}/qualifications/types/{by_name['Schiedsrichter-Lizenz']['id']}"))


def test_records_default_validity_renewals_and_history(club):
    obtained = today() - timedelta(days=100)
    rec = ok(club.record(club.carla, club.c_licence, obtained, number="C-1", issuer="LSB"))
    assert rec["valid_until"] == iso(rules.valid_until(obtained, 4)) and rec["state"] == "valid"
    unlimited = ok(club.record(club.carla, club.first_aid, obtained, valid_until=None))
    assert unlimited["valid_until"] is None and unlimited["state"] == "valid"
    assert code(club.record(club.carla, club.first_aid, today() + timedelta(days=1))) == "qual_obtained_future"
    assert code(club.record(club.carla, club.first_aid, obtained,
                            valid_until=iso(obtained - timedelta(days=1)))) == "qual_until_before"
    # renewed in time: continues from the previous end; the previous one stays as history
    renewed = ok(club.a.post(f"{API}/qualifications/records/{rec['id']}/renew", json={"obtained_on": iso(today())}))
    # (a licence renewed years early: at most four years and 92 days from the renewal, as the DOSB's licence system)
    assert renewed["valid_until"] == iso(rules.valid_until(today(), 4) + timedelta(days=92))
    assert renewed["number"] == "C-1" and renewed["issuer"] == "LSB" and renewed["renews_id"] == rec["id"]
    r = club.a.post(f"{API}/qualifications/records/{rec['id']}/renew", json={"obtained_on": iso(today())})
    assert code(r) == "qual_already_renewed"
    history = club.person(club.carla)["records"]
    states = {x["id"]: (x["current"], x["state"]) for x in history}
    assert states[rec["id"]] == (False, "renewed") and states[renewed["id"]] == (True, "valid")
    assert [x["id"] for x in club.overview()[club.carla]["records"]].count(rec["id"]) == 0  # only current ones
    # deleting the renewal makes the previous one current again
    ok(club.a.delete(f"{API}/qualifications/records/{renewed['id']}"))
    assert {x["id"]: x["current"] for x in club.person(club.carla)["records"]}[rec["id"]] is True
    # renewed late (after it lapsed): from the day of the renewal
    old = ok(club.record(club.hank, club.first_aid, today() - timedelta(days=3 * 365)))
    assert old["state"] == "expired"
    late = ok(club.a.post(f"{API}/qualifications/records/{old['id']}/renew", json={"obtained_on": iso(today())}))
    assert late["valid_until"] == iso(rules.valid_until(today(), 2))
    r = club.a.post(f"{API}/qualifications/records/{late['id']}/renew",
                    json={"obtained_on": iso(today() - timedelta(days=4 * 365))})
    assert code(r) == "qual_renewal_before"


def test_record_expiry_boundary_through_the_api(club):
    ok(club.a.patch(f"{API}/qualifications/settings", json={"days_ahead": 30}))

    def state(until: date) -> str:
        r = ok(club.record(club.adam, club.first_aid, today() - timedelta(days=400), valid_until=iso(until)))
        return r["state"]

    assert state(today() - timedelta(days=1)) == "expired"
    assert state(today()) == "due"
    assert state(today() + timedelta(days=30)) == "due"
    assert state(today() + timedelta(days=31)) == "valid"


def test_scans_are_checked_stored_encrypted_downloaded_with_audit_and_removed(club):
    rec = ok(club.record(club.carla, club.first_aid, today(), scan=data_url(png(), "image/png"),
                         scan_name="card.png"))
    assert rec["scan"]["media_type"] == "image/jpeg" and rec["scan"]["name"] == "card.jpg"  # made anew
    with db.session() as s:
        f = s.scalars(select(StoredFile).where(StoredFile.owner == f"qual_record:{rec['id']}")).one()
        assert f.encrypted
    got = club.a.get(f"{API}/qualifications/records/{rec['id']}/scan")
    assert got.status_code == 200 and got.content[:2] == b"\xff\xd8"
    with db.session() as s:
        assert s.scalar(select(AuditLog.id).where(AuditLog.command == "qualification_scan")) is not None
    good = pdf()
    rec2 = ok(club.record(club.hank, club.first_aid, today(), scan=data_url(good), scan_name="first aid.pdf"))
    assert club.a.get(f"{API}/qualifications/records/{rec2['id']}/scan").content == good  # never rewritten
    for raw, expected in ((pdf(_javascript), "file_active"),
                          (pdf(lambda w: w.encrypt("x")), "file_encrypted"),
                          (b"<svg xmlns='http://www.w3.org/2000/svg'/>", "file_unreadable"),
                          (good + b"\n<script>alert(1)</script>", "file_unreadable")):
        r = club.record(club.sam, club.first_aid, today(), scan=data_url(raw))
        assert code(r) == expected
        assert r.json()["detail"] and "pc_" not in r.json()["detail"]
    assert club.person(club.sam)["records"] == []  # nothing stored on a refusal
    ok(club.record(club.carla, club.first_aid, today(), id=rec["id"], remove_scan=True))
    with db.session() as s:
        assert s.scalars(select(StoredFile).where(StoredFile.owner == f"qual_record:{rec['id']}")).first() is None
    assert club.a.get(f"{API}/qualifications/records/{rec['id']}/scan").status_code == 404


# --- certificates, requirements, the dashboard -----------------------------------------------------------------------

def test_minors_group_by_age_on_today(club):
    with db.session() as s:
        assert core.minors_groups(s, today()) == {club.kids}
    # a participant of the seniors who turns 18 today does not make it a minors' group; one day younger does
    eighteen = club.member("Eddie", "Eighteen", born(18), club.adults)
    with db.session() as s:
        assert club.adults not in core.minors_groups(s, today())
    ok(club.a.patch(f"{API}/members/{eighteen}", json={"birth_date": born(18, -1)}))
    with db.session() as s:
        assert club.adults in core.minors_groups(s, today())
    # an archived or former participant does not count
    ok(club.a.patch(f"{API}/members/{eighteen}", json={"left_on": iso(today() - timedelta(days=1)),
                                                       "notice_on": iso(today() - timedelta(days=30))}))
    with db.session() as s:
        assert club.adults not in core.minors_groups(s, today())


def test_requirements_from_groups_settings_and_by_hand(club):
    people = club.overview()
    assert people[club.carla]["proof"]["needed"] == "certificate" and people[club.carla]["proof"]["state"] == "missing"
    assert people[club.hank]["proof"]["needed"] == "certificate"
    assert people[club.adam]["proof"]["state"] == "not_required"  # coach of adults only
    assert people[club.carla]["state"] == "expired"  # red on the dashboard
    ok(club.a.patch(f"{API}/qualifications/settings", json={"helper_needs": "declaration"}))
    ok(club.certificate(club.hank, kind="declaration"))
    assert club.overview()[club.hank]["proof"]["state"] == "valid"
    assert club.overview()[club.hank]["proof"]["kind"] == "declaration"
    # a declaration is not enough where a certificate is needed
    ok(club.certificate(club.carla, kind="declaration"))
    assert club.overview()[club.carla]["proof"]["state"] == "missing"
    # by hand: the youth officer without a group needs one; Carla set to none
    ok(club.a.patch(f"{API}/qualifications/people/{club.sam}/requirement", json={"requirement": "certificate"}))
    assert club.overview()[club.sam]["proof"]["needed"] == "certificate"
    ok(club.a.patch(f"{API}/qualifications/people/{club.carla}/requirement", json={"requirement": "none"}))
    assert club.overview()[club.carla]["proof"]["state"] == "not_required"


def test_certificate_notes_follow_the_law(club):
    seen = today()
    assert code(club.certificate(club.carla)) == "qual_issued_missing"
    assert code(club.certificate(club.carla, issued=seen + timedelta(days=1), seen=seen + timedelta(days=1))) \
        == "qual_seen_future"
    assert code(club.certificate(club.carla, issued=seen, seen=seen - timedelta(days=1))) == "qual_issued_after_seen"
    too_old = club.certificate(club.carla, issued=rules.add_months(seen, -3) - timedelta(days=1), seen=seen)
    assert code(too_old) == "qual_certificate_too_old" and "3" in too_old.json()["detail"]
    ok(club.certificate(club.carla, issued=rules.add_months(seen, -3), seen=seen))  # exactly three months: fine
    p = club.overview()[club.carla]["proof"]
    assert p["state"] == "valid" and p["until"] == iso(rules.certificate_until(rules.add_months(seen, -3), 5))
    # a note with relevant entries: red, whatever else there is
    ok(club.certificate(club.hank, issued=seen, seen=seen, clear=False))
    assert club.overview()[club.hank]["proof"]["state"] == "entries"
    # never more than § 72a (5) allows: no field for content, no file
    r = club.a.post(f"{API}/qualifications/certificates", json={"member_id": club.adam, "issued_on": iso(seen),
                                                                 "seen_by": "B", "content": "x"})
    assert r.status_code == 422
    assert {c.name for c in QualCertificate.__table__.columns} == {
        "id", "member_id", "kind", "issued_on", "seen_on", "seen_by", "clear", "created_by", "created_at"}


def test_certificate_due_after_five_years_and_sooner_by_setting(club):
    issued = rules.add_years(today(), -5) + timedelta(days=10)
    with db.session(write=True) as s:  # seen five years ago (the API refuses notes older than today's rules allow)
        s.add(QualCertificate(member_id=club.carla, issued_on=iso(issued), seen_on=iso(issued), seen_by="B"))
    p = club.overview()[club.carla]["proof"]
    assert p["state"] == "due" and p["until"] == iso(rules.add_years(issued, 5) - timedelta(days=1))
    ok(club.a.patch(f"{API}/qualifications/settings", json={"recheck_years": 4}))
    assert club.overview()[club.carla]["proof"]["state"] == "expired"


def test_certificate_data_only_for_board_and_child_protection(club):
    ok(club.certificate(club.carla, issued=today(), seen=today()))
    office = account(club.a, "office", ["members"])
    officer = account(club.a, "kinderschutz", ["childprotection"])
    cash = account(club.a, "kasse", ["treasurer"])
    # the membership role: licences and the dashboard, no certificate state, no notes, no letters, no settings
    seen = {p["member_id"]: p for p in ok(office.get(f"{API}/qualifications/overview"))["people"]}
    assert seen[club.carla]["proof"] is None
    assert ok(office.get(f"{API}/qualifications/overview"))["certificates"] is False
    assert club.person(club.carla, office)["certificates"] is None and club.person(club.carla, office)["proof"] is None
    assert club.adam not in seen or seen[club.adam]["proof"] is None
    assert code(office.post(f"{API}/qualifications/certificates", json={
        "member_id": club.hank, "issued_on": iso(today()), "seen_by": "x"})) == "forbidden"
    assert code(office.get(f"{API}/qualifications/people/{club.carla}/letter")) == "forbidden"
    assert code(office.patch(f"{API}/qualifications/settings", json={"days_ahead": 1})) == "forbidden"
    ok(office.post(f"{API}/qualifications/records", json={"member_id": club.carla, "type_id": club.first_aid,
                                                           "obtained_on": iso(today())}))
    # the child protection officer: everything of this module, nothing else
    assert len(club.person(club.carla, officer)["certificates"]) == 1
    ok(officer.post(f"{API}/qualifications/certificates", json={"member_id": club.hank, "issued_on": iso(today()),
                                                                 "seen_by": "Olga Officer"}))
    assert officer.get(f"{API}/members").status_code == 403
    assert cash.get(f"{API}/qualifications/overview").status_code == 403
    # a sole token with the membership role is scoped the same way
    token = ok(club.a.post(f"{API}/api-tokens", json={"name": "t", "roles": ["members"]}))["token"]
    t = make_client()
    t.headers["Authorization"] = f"Bearer {token}"
    assert club.person(club.carla, t)["certificates"] is None


def test_lead_check_warns_or_blocks_new_leads_of_minors_groups(club):
    new = club.member("Nora", "New", born(25), club.adults)
    rows = [{"group_id": club.adults, "role": "participant"}, {"group_id": club.kids, "role": "coach"}]
    check = ok(club.a.post(f"{API}/qualifications/lead-check", json={"member_id": new, "groups": rows}))
    assert check == {"mode": "warn", "needed": "certificate", "groups": ["Kids"]}
    office = account(club.a, "office", ["members"])  # whoever edits groups may ask; it says only "missing"
    assert ok(office.post(f"{API}/qualifications/lead-check", json={"member_id": new, "groups": rows}))["groups"]
    # warn: the server lets it pass (the web app asked first)
    ok(club.a.patch(f"{API}/members/{new}", json={"groups": rows}))
    ok(club.a.patch(f"{API}/qualifications/settings", json={"lead_check": "block"}))
    other = club.member("Otto", "Other", born(25), club.adults)
    r = club.a.patch(f"{API}/members/{other}", json={"groups": rows})
    assert code(r) == "qual_lead_blocked" and "Kids" in r.json()["detail"]
    r = club.a.post(f"{API}/members", json={"first_name": "X", "last_name": "Y", "joined_on": "2020-01-01",
                                            "groups": [{"group_id": club.kids, "role": "helper"}]})
    assert code(r) == "qual_lead_blocked"
    # a lead of a group of adults, and existing leads, are never refused
    ok(club.a.patch(f"{API}/members/{other}", json={"groups": [{"group_id": club.adults, "role": "coach"}]}))
    ok(club.a.patch(f"{API}/members/{new}", json={"phone": "+49 30 1234567"}))  # Nora leads Kids without proof
    # with a valid certificate it passes; an expired one does not
    with db.session(write=True) as s:
        s.add(QualCertificate(member_id=other, issued_on=iso(rules.add_years(today(), -6)),
                              seen_on=iso(rules.add_years(today(), -6)), seen_by="B"))
    assert code(club.a.patch(f"{API}/members/{other}", json={"groups": rows})) == "qual_lead_blocked"
    ok(club.certificate(other, issued=today(), seen=today()))
    ok(club.a.patch(f"{API}/members/{other}", json={"groups": rows}))
    check = ok(club.a.post(f"{API}/qualifications/lead-check", json={"member_id": other, "groups": rows}))
    assert check["groups"] == []
    # off, or the module off: nothing is checked
    ok(club.a.patch(f"{API}/qualifications/settings", json={"lead_check": "off"}))
    third = club.member("Tom", "Third", born(25), club.adults)
    ok(club.a.patch(f"{API}/members/{third}", json={"groups": rows}))
    ok(club.a.patch(f"{API}/qualifications/settings", json={"lead_check": "block"}))
    ok(club.a.patch(f"{API}/club/modules", json={"qualifications": False}))
    fourth = club.member("Fay", "Fourth", born(25), club.adults)
    ok(club.a.patch(f"{API}/members/{fourth}", json={"groups": rows}))


# --- reminders and retention ---------------------------------------------------------------------------------------

def _mail_on(club):
    ok(club.a.patch(f"{API}/messages/settings", json={"smtp_host": "mail.example.org", "smtp_user": "verein",
                                                      "smtp_password": "pw-123456",
                                                      "sender_address": "info@example.org"}))


def _remind(day: date | None = None) -> int:
    with db.session(write=True) as s:
        return core.remind(s, day or today())


def test_reminders_once_per_item_and_period(club):
    ok(club.a.patch(f"{API}/qualifications/settings", json={"days_ahead": 30, "language": "de"}))
    me = ok(club.a.get(f"{API}/me"))
    ok(club.a.patch(f"{API}/admin-users/{me['id']}", json={"email": "board@example.org"}))
    office_mail = "office@example.org"
    account(club.a, "office", ["members"], office_mail)
    due = ok(club.record(club.carla, club.first_aid, today() - timedelta(days=700),
                         valid_until=iso(today() + timedelta(days=30))))
    ok(club.record(club.carla, club.c_licence, today() - timedelta(days=100)))  # valid for years: nothing
    assert _remind() == 0  # no mail server yet: nothing marked, it goes once there is one
    with db.session() as s:
        assert s.scalar(select(QualReminder.id)) is None
    _mail_on(club)
    assert _remind() == 3  # Carla's own reminder, the board's digest, the office's digest without certificates
    assert worker.wait(10)
    by_to = {m["To"].addresses[0].addr_spec: m for m in FakeSmtp.sent}
    own = by_to["carla@example.org"].get_body(("plain",)).get_content()
    assert "First aid course" in own and "Ihr" in own  # the club's language (German), formal
    board = by_to["board@example.org"].get_body(("plain",)).get_content()
    office = by_to[office_mail].get_body(("plain",)).get_content()
    assert "Carla Coach" in board and "Hank Helper" in board
    assert "Nachweis fehlt" in board and "erweitertes Führungszeugnis" in board
    assert "Carla Coach" in office and "Führungszeugnis" not in office and "Hank Helper" not in office
    # the same day and the next days: nothing again for the same item and stage
    FakeSmtp.sent = []
    assert _remind() == 0 and _remind(today() + timedelta(days=1)) == 0
    # expired: once more, as a new stage
    assert _remind(today() + timedelta(days=31)) >= 2
    assert worker.wait(10)
    assert any("abgelaufen" in m.get_body(("plain",)).get_content() for m in FakeSmtp.sent)
    # renewed: the next period's reminder is a new one; a reminder of the renewed record is withdrawn
    FakeSmtp.sent = []
    renewed = ok(club.a.post(f"{API}/qualifications/records/{due['id']}/renew", json={"obtained_on": iso(today())}))
    with db.session(write=True) as s:
        assert core.reminder_withdrawn(s, s.scalars(select(QualReminder.id).where(
            QualReminder.ref_id == due["id"], QualReminder.audience == "person")).first()) == "qual_withdrawn"
    until = date.fromisoformat(renewed["valid_until"])
    assert _remind(until - timedelta(days=10)) >= 1
    with db.session() as s:
        assert s.scalar(select(QualReminder.id).where(QualReminder.ref_id == renewed["id"])) is not None
    # people without e-mail get none; the settings can stop both kinds
    ok(club.a.patch(f"{API}/qualifications/settings", json={"remind_people": False, "remind_board": False}))
    ok(club.record(club.adam, club.first_aid, today() - timedelta(days=700), valid_until=iso(today())))
    assert _remind() == 0


def test_daily_job_runs_reminders_and_retention(club):
    _mail_on(club)
    left = club.member("Lea", "Left", born(30), club.adults)
    ok(club.certificate(club.carla, issued=today(), seen=today()))
    active = iso(rules.add_months(today(), -9))  # seen while Lea and Hank still led their group
    with db.session(write=True) as s:
        # Lea led the kids until seven months ago; Hank until five months ago (both ended)
        s.add(MemberGroup(member_id=left, group_id=club.kids, role="coach", since="2020-01-01",
                          until=iso(rules.add_months(today(), -7))))
        s.add(QualCertificate(member_id=left, issued_on=active, seen_on=active, seen_by="B"))
        s.add(QualCertificate(member_id=club.hank, issued_on=active, seen_on=active, seen_by="B"))
        for g in s.scalars(select(MemberGroup).where(MemberGroup.member_id == club.hank)):
            g.until = iso(rules.add_months(today(), -5))
        # never took up an activity, seen seven months ago
        s.add(QualCertificate(member_id=club.sam, issued_on=iso(rules.add_months(today(), -7)),
                              seen_on=iso(rules.add_months(today(), -7)), seen_by="B"))
    ok(club.a.patch(f"{API}/qualifications/people/{club.adam}/requirement", json={"requirement": "certificate"}))
    with db.session(write=True) as s:
        s.add(QualCertificate(member_id=club.adam, issued_on=iso(rules.add_years(today(), -1)),
                              seen_on=iso(rules.add_years(today(), -1)), seen_by="B"))
    archive.run_daily()
    with db.session() as s:
        kept = set(s.scalars(select(QualCertificate.member_id)))
    assert kept == {club.carla, club.hank, club.adam}  # Lea and Sam gone; Adam set by hand keeps his
    assert worker.wait(10)
    ok(club.a.patch(f"{API}/qualifications/settings", json={"retention_months": 3}))
    archive.run_daily()
    with db.session() as s:
        assert club.hank not in set(s.scalars(select(QualCertificate.member_id)))
    assert code(club.a.patch(f"{API}/qualifications/settings", json={"retention_months": 7})) == "invalid_input"


def test_certificate_notes_go_after_leaving_the_club_and_with_the_module_off(club):
    """Leaving ends the activity although the group still names the person or the proof was set by hand, and the law's
    time limit does not wait for a switched-off module."""
    from app import archive
    ok(club.a.patch(f"{API}/qualifications/people/{club.adam}/requirement", json={"requirement": "certificate"}))
    long_ago, recently = iso(rules.add_months(today(), -7)), iso(rules.add_months(today(), -5))
    with db.session(write=True) as s:
        for mid, left in ((club.carla, long_ago), (club.adam, long_ago), (club.hank, recently)):
            s.add(QualCertificate(member_id=mid, issued_on=long_ago, seen_on=long_ago, seen_by="B"))
            s.get(Member, mid).left_on = left
    ok(club.a.patch(f"{API}/club/modules", json={"qualifications": False}))
    archive.run_daily()
    with db.session() as s:
        assert set(s.scalars(select(QualCertificate.member_id))) == {club.hank}


def test_reminders_are_not_marked_when_nobody_gets_them(club):
    ok(club.record(club.adam, club.first_aid, today() - timedelta(days=700), valid_until=iso(today())))
    ok(club.a.patch(f"{API}/qualifications/settings", json={"remind_people": False}))
    _mail_on(club)
    assert _remind() == 0  # no administrator has an address
    office = account(club.a, "office", ["members"], "office@example.org")
    assert _remind() == 1  # the licence line; missing certificates wait for somebody who may read them
    with db.session() as s:
        assert set(s.scalars(select(QualReminder.subject))) == {"record"}
    account(club.a, "kinderschutz", ["childprotection"], "kids@example.org")
    assert _remind() == 1
    assert office is not None


def test_reminder_names_the_proof_and_is_withdrawn_once_renewed(club):
    ok(club.a.patch(f"{API}/qualifications/settings", json={"helper_needs": "declaration", "max_age_months": 4,
                                                            "language": "de"}))
    issued = iso(rules.add_years(today(), -5) + timedelta(days=10))
    with db.session(write=True) as s:
        s.add(QualCertificate(member_id=club.hank, kind="declaration", seen_on=issued, seen_by="B"))
        s.add(QualCertificate(member_id=club.carla, issued_on=issued, seen_on=issued, seen_by="B"))
        due = rules.certificate_until(date.fromisoformat(issued), 5).isoformat()
        rows = {}
        for mid in (club.hank, club.carla):
            rows[mid] = QualReminder(subject="certificate", ref_id=mid, member_id=mid, due_on=due, stage="due",
                                     audience="person", sent_on=iso(today()))
            s.add(rows[mid])
        s.flush()
        ids = {mid: r.id for mid, r in rows.items()}
        _, text, _ = core.reminder_mail(s, ids[club.hank], "de", "Hank")
        assert "Selbstverpflichtung" in text and "Führungszeugnis" not in text
        _, text, _ = core.reminder_mail(s, ids[club.carla], "de", "Carla")
        assert "Führungszeugnis" in text and "innerhalb von 4 Monaten" in text
        assert core.reminder_withdrawn(s, ids[club.carla]) == ""
    ok(club.certificate(club.carla, issued=today(), seen=today()))
    with db.session() as s:
        assert core.reminder_withdrawn(s, ids[club.carla]) == "qual_withdrawn"
        assert core.reminder_withdrawn(s, ids[club.hank]) == ""


def test_deleting_one_in_the_middle_keeps_the_history_linked(club):
    first = ok(club.record(club.carla, club.first_aid, today() - timedelta(days=1500)))
    second = ok(club.a.post(f"{API}/qualifications/records/{first['id']}/renew",
                            json={"obtained_on": iso(today() - timedelta(days=800))}))
    third = ok(club.a.post(f"{API}/qualifications/records/{second['id']}/renew", json={"obtained_on": iso(today())}))
    ok(club.a.delete(f"{API}/qualifications/records/{second['id']}"))
    records = {r["id"]: r for r in club.person(club.carla)["records"]}
    assert records[third["id"]]["renews_id"] == first["id"]
    assert [r["id"] for r in records.values() if r["current"]] == [third["id"]]  # the first is not back as expired


# --- the coach's link, the coach payments, forgetting, the letter ----------------------------------------------------

def test_coach_link_shows_only_the_own_qualifications(club):
    ok(club.record(club.carla, club.c_licence, today() - timedelta(days=10), number="C-77"))
    ok(club.record(club.hank, club.first_aid, today()))
    token = ok(club.a.post(f"{API}/coaches", json={"member_id": club.carla}))["path"].split("#")[1]
    c = make_client()
    start = ok(c.post(f"{API}/public/coach/start", json={"token": token}))
    assert start["qualifications"] is True
    own = ok(c.post(f"{API}/public/coach/qualifications", json={"token": token}))
    assert [r["number"] for r in own["records"]] == ["C-77"]
    assert own["proof"] == {"needed": "certificate", "state": "missing", "until": None}
    ok(club.certificate(club.carla, issued=today(), seen=today()))
    own = ok(c.post(f"{API}/public/coach/qualifications", json={"token": token}))
    assert own["proof"]["state"] == "valid" and "seen_by" not in str(own) and "Bea" not in str(own)
    # with only this module on, the link still opens this part
    ok(club.a.patch(f"{API}/club/modules", json={"attendance": False}))
    assert ok(c.post(f"{API}/public/coach/start", json={"token": token}))["qualifications"] is True
    ok(club.a.patch(f"{API}/club/modules", json={"qualifications": False}))
    r = c.post(f"{API}/public/coach/qualifications", json={"token": token})
    assert r.status_code in (404, 409)


def test_coach_payments_show_valid_coaching_licences(club):
    ok(club.a.patch(f"{API}/club/modules", json={"coachpay": True}))
    ok(club.record(club.carla, club.c_licence, today() - timedelta(days=10)))
    ok(club.record(club.adam, club.c_licence, today() - timedelta(days=2000)))  # expired
    ok(club.record(club.hank, club.first_aid, today()))  # no coaching licence
    ok(club.a.post(f"{API}/coachpay/rates", json={"scope": "member", "scope_id": club.carla, "role": "coach",
                                                   "unit": "hour", "amount": 2000, "valid_from": iso(today())}))
    rates = ok(club.a.get(f"{API}/coachpay/rates"))["items"]
    assert rates[0]["licences"] == ["Coach C licence (DOSB)"]
    for mid in (club.carla, club.adam, club.hank):
        ok(club.a.patch(f"{API}/coachpay/people/{mid}", json={"allowance": "uel"}))
    people = {p["member_id"]: p["licences"] for p in ok(club.a.get(f"{API}/coachpay/people"))["items"]}
    assert people[club.carla] == ["Coach C licence (DOSB)"] and people[club.adam] == [] and people[club.hank] == []
    ok(club.a.patch(f"{API}/club/modules", json={"qualifications": False}))
    assert ok(club.a.get(f"{API}/coachpay/rates"))["items"][0]["licences"] == []


def test_deleting_a_member_for_good_deletes_scans_and_certificate_notes(club):
    rec = ok(club.record(club.hank, club.first_aid, today(), scan=data_url(png(), "image/png")))
    ok(club.a.post(f"{API}/qualifications/records/{rec['id']}/renew", json={"obtained_on": iso(today()),
                                                                            "scan": data_url(pdf())}))
    ok(club.certificate(club.hank, issued=today(), seen=today()))
    ok(club.a.patch(f"{API}/qualifications/people/{club.hank}/requirement", json={"requirement": "certificate"}))
    with db.session() as s:
        files = list(s.scalars(select(StoredFile.location).where(StoredFile.owner.like("qual_record:%"))))
    assert len(files) == 2
    ok(delete_member(club.a, club.hank))
    with db.session() as s:
        assert s.scalar(select(QualRecord.id).where(QualRecord.member_id == club.hank)) is None
        assert s.scalar(select(QualCertificate.id).where(QualCertificate.member_id == club.hank)) is None
        assert s.scalar(select(StoredFile.id).where(StoredFile.owner.like("qual_record:%"))) is None
    from app.config import settings

    for location in files:
        assert not (settings().data_dir / "files" / location).exists()


def test_invitation_letter_as_pdf_notes_the_day(club):
    r = club.a.get(f"{API}/qualifications/people/{club.carla}/letter", headers={"Accept-Language": "de"})
    assert r.status_code == 200 and r.headers["content-type"] == "application/pdf"
    text = "".join(p.extract_text() for p in PdfReader(io.BytesIO(r.content)).pages)
    assert "Carla Coach" in text and "§ 30a" in text and "Gebührenbefreiung" in text and "Kids" in text
    paid = club.a.get(f"{API}/qualifications/people/{club.carla}/letter", params={"volunteer": "false"})
    assert "übliche Gebühr" in "".join(p.extract_text() for p in PdfReader(io.BytesIO(paid.content)).pages)
    p = club.overview()[club.carla]["proof"]
    assert p["invited_on"] == iso(today())
    # the club's letterhead: its address, and with window envelopes the person's address in the field
    ok(club.a.patch(f"{API}/members/{club.carla}", json={"street": "Hauptstr. 5", "postcode": "12345", "city": "Ort"}))
    ok(club.a.patch(f"{API}/club/letterhead", json={"sender": "Vereinsweg 9\n54321 Musterdorf", "window": "b"}))
    ok(club.a.patch(f"{API}/qualifications/settings", json={"retention_months": 0}))
    r = club.a.get(f"{API}/qualifications/people/{club.carla}/letter", headers={"Accept-Language": "de"})
    text = " ".join("".join(p.extract_text() for p in PdfReader(io.BytesIO(r.content)).pages).split())
    assert "Vereinsweg 9" in text and text.count("Hauptstr. 5") == 2
    assert "sobald die Tätigkeit endet" in text and "0 Monate" not in text
    ok(club.a.patch(f"{API}/members/{club.carla}", json={"country": "AT"}))  # another country than the club's
    r = club.a.get(f"{API}/qualifications/people/{club.carla}/letter")
    text = " ".join("".join(p.extract_text() for p in PdfReader(io.BytesIO(r.content)).pages).split())
    assert text.lower().count("österreich") == 2 and "Austria" not in text
    with db.session() as s:
        assert s.scalar(select(AuditLog.id).where(AuditLog.command == "qualification_letter")) is not None


def test_audit_without_values(club):
    ok(club.record(club.carla, club.c_licence, today(), number="SECRET-NO-42", note="secret note text"))
    ok(club.certificate(club.carla, issued=today(), seen=today(), seen_by="Secret Seer"))
    with db.session() as s:
        rows = list(s.scalars(select(AuditLog)))
    blob = " ".join(f"{r.target} {r.detail}" for r in rows)
    for value in ("SECRET-NO-42", "secret note", "Secret Seer"):
        assert value not in blob


def test_every_text_has_every_language_and_both_german_forms_where_it_addresses_people():
    from app.qualifications.messages import MESSAGES

    for key, texts in MESSAGES.items():
        assert key.startswith("qual_") and texts["en"] and texts["de"], key
        if any(word in texts["de"].split() for word in ("Sie", "Ihr", "Ihnen")):
            assert texts.get("de@du"), key


def test_no_command_fails_with_the_module_on(club):
    from .test_registry import ADMIN_COMMANDS, PUBLIC_COMMANDS, call

    failed = []
    for cmd in [*ADMIN_COMMANDS, *PUBLIC_COMMANDS]:
        if cmd.tags[0] != "qualifications":
            continue
        for bogus in (False, True):
            r = call(club.a, cmd, bogus=bogus)
            if r.status_code >= 500:
                failed.append((cmd.name, bogus, r.status_code))
    assert failed == []


# --- review (Fable, 2026-12-22): one test per finding, see docs/testing.md --------------------------------------------

def _notes(member: int) -> list[str]:
    with db.session() as s:
        return sorted(s.scalars(select(QualCertificate.seen_on).where(QualCertificate.member_id == member)))


def _due_reminder(kind: str, ref: int, member: int, due: str, audience: str = "person") -> int:
    with db.session(write=True) as s:
        row = QualReminder(subject=kind, ref_id=ref, member_id=member, due_on=due, stage="due", audience=audience,
                           sent_on=iso(today()))
        s.add(row)
        s.flush()
        return row.id


def test_review_1_a_participant_made_coach_in_the_same_group_is_refused_too(club):
    ok(club.a.patch(f"{API}/qualifications/settings", json={"lead_check": "block"}))
    pia = club.member("Pia", "Player", born(25), club.kids)
    as_coach = [{"group_id": club.kids, "role": "coach"}]
    assert code(club.a.patch(f"{API}/members/{pia}", json={"groups": as_coach})) == "qual_lead_blocked"
    row = ok(club.a.get(f"{API}/members/{pia}"))["groups"][0]
    assert row["role"] == "participant"
    as_helper = [{"id": row["id"], "group_id": club.kids, "role": "helper"}]
    assert code(club.a.patch(f"{API}/members/{pia}", json={"groups": as_helper})) == "qual_lead_blocked"
    ok(club.certificate(pia, issued=today(), seen=today()))
    ok(club.a.patch(f"{API}/members/{pia}", json={"groups": as_helper}))


def test_review_2_kinds_differ_by_more_than_the_case_of_an_umlaut(club):
    ok(club.a.post(f"{API}/qualifications/types", json={"name": "Übungsleiter C"}))
    for again in ("Übungsleiter C", "übungsleiter c"):
        assert code(club.a.post(f"{API}/qualifications/types", json={"name": again})) == "qual_type_exists"


def test_review_3_a_fresh_note_of_somebody_coming_back_stays(club):
    def daily():
        archive.run_daily()

    long_ago = iso(rules.add_months(today(), -9))
    with db.session(write=True) as s:
        for g in s.scalars(select(MemberGroup).where(MemberGroup.member_id == club.hank)):
            g.until = iso(rules.add_months(today(), -8))
        s.add(QualCertificate(member_id=club.hank, issued_on=long_ago, seen_on=long_ago, seen_by="B"))
    ok(club.certificate(club.hank, issued=today(), seen=today()))
    daily()
    assert _notes(club.hank) == [iso(today())]  # the note of the earlier activity goes, the fresh one waits for him
    with db.session(write=True) as s:
        c = s.scalars(select(QualCertificate).where(QualCertificate.member_id == club.hank)).one()
        c.issued_on = c.seen_on = iso(rules.add_months(today(), -7))
    daily()
    assert _notes(club.hank) == []


def test_notes_go_on_the_last_day_of_the_six_months_not_after_it(club):
    def run(day):
        with db.session(write=True) as s:
            core.retention(s, day)

    for until, last in ((date(2026, 6, 10), date(2026, 12, 10)), (date(2026, 8, 31), date(2027, 2, 28))):
        with db.session(write=True) as s:
            for g in s.scalars(select(MemberGroup).where(MemberGroup.member_id == club.hank)):
                g.until = iso(until)
            s.add(QualCertificate(member_id=club.hank, issued_on="2026-05-01", seen_on="2026-05-02", seen_by="B"))
        run(last - timedelta(days=1))
        assert _notes(club.hank) == ["2026-05-02"]
        run(last)
        assert _notes(club.hank) == []


def test_review_4_usual_kinds_are_known_in_every_language(club):
    before = len(ok(club.a.get(f"{API}/qualifications/types"))["items"])
    again = ok(club.a.post(f"{API}/qualifications/types/defaults", json={}, headers={"Accept-Language": "de"}))
    assert len(again["items"]) == before == 7


def test_review_5_a_changed_record_still_fits_its_history(club):
    first = ok(club.record(club.carla, club.first_aid, today() - timedelta(days=700)))
    second = ok(club.a.post(f"{API}/qualifications/records/{first['id']}/renew",
                            json={"obtained_on": iso(today() - timedelta(days=100))}))
    for rec in (first, second):
        obtained = date.fromisoformat(rec["obtained_on"])
        assert code(club.record(club.carla, club.c_licence, obtained, id=rec["id"])) == "qual_renewed_kind"
    late = club.record(club.carla, club.first_aid, today() - timedelta(days=99), id=first["id"])
    assert code(late) == "qual_obtained_after_renewal" and "{" not in late.json()["detail"]
    german = club.a.post(f"{API}/qualifications/records", headers={"Accept-Language": "de"}, json={
        "member_id": club.carla, "type_id": club.first_aid, "obtained_on": iso(today()), "id": first["id"]})
    assert (today() - timedelta(days=100)).strftime("%d.%m.%Y") in german.json()["detail"]  # final review b 6
    early = club.record(club.carla, club.first_aid, today() - timedelta(days=701), id=second["id"])
    assert code(early) == "qual_renewal_before"
    ok(club.record(club.carla, club.first_aid, today() - timedelta(days=100), id=first["id"], number="N-1"))


def test_review_6_7_the_digest_is_no_members_mail_and_the_subject_fits_every_noun(club):
    ok(club.a.patch(f"{API}/qualifications/settings", json={"language": "de"}))
    ok(club.a.patch(f"{API}/admin-users/{ok(club.a.get(f'{API}/me'))['id']}", json={"email": "board@example.org"}))
    account(club.a, "office", ["members"], "office@example.org")
    ok(club.a.post(f"{API}/qualifications/types", json={"id": club.c_licence, "name": "Trainer-C-Lizenz (DOSB)",
                                                         "kind": "licence", "validity_years": 4}))
    ok(club.record(club.carla, club.c_licence, today() - timedelta(days=700), valid_until=iso(today())))
    _mail_on(club)
    assert _remind() == 3 and worker.wait(10)
    sent = {m["To"].addresses[0].addr_spec: m for m in FakeSmtp.sent}
    texts = {to: m.get_body(("plain",)).get_content() for to, m in sent.items()}
    for to in ("board@example.org", "office@example.org"):
        assert "als Mitglied von" not in texts[to] and "as a member of" not in texts[to]
        assert "Verwaltungsnutzer von" in texts[to] or "administrators of" in texts[to]
    assert "als Mitglied von" in texts["carla@example.org"]
    assert "Ihr Nachweis „Trainer-C-Lizenz (DOSB)“" in sent["carla@example.org"]["Subject"]


def test_review_9_a_reminder_with_an_old_last_day_is_withdrawn(club):
    until = today() + timedelta(days=5)
    rec = ok(club.record(club.carla, club.first_aid, today() - timedelta(days=700), valid_until=iso(until)))
    rid = _due_reminder("record", rec["id"], club.carla, iso(until))
    with db.session() as s:
        assert core.reminder_withdrawn(s, rid) == ""
    ok(club.record(club.carla, club.first_aid, today() - timedelta(days=700), id=rec["id"],
                   valid_until=iso(until + timedelta(days=300))))
    with db.session() as s:
        assert core.reminder_withdrawn(s, rid) == "qual_withdrawn"


def test_review_10_records_of_archived_members_are_read_only(club):
    rec = ok(club.record(club.adam, club.first_aid, today()))
    with db.session(write=True) as s:
        s.get(Member, club.adam).archived_on = iso(today())
    assert code(club.a.delete(f"{API}/qualifications/records/{rec['id']}")) == "member_archived"
    assert [r["id"] for r in club.person(club.adam)["records"]] == [rec["id"]]


def test_review_12_the_letter_is_german_whatever_the_languages_are(club):
    ok(club.a.patch(f"{API}/members/{club.carla}", json={"language": "en"}))
    r = club.a.get(f"{API}/qualifications/people/{club.carla}/letter", headers={"Accept-Language": "en"})
    text = " ".join("".join(p.extract_text() for p in PdfReader(io.BytesIO(r.content)).pages).split())
    assert "Aufforderung zur Vorlage" in text and "Übungsleitung Kids" in text and "Request for" not in text
    assert "Aufforderung-Fuehrungszeugnis" in r.headers["content-disposition"]


def test_review_15_days_at_the_end_of_the_calendar(club):
    assert rules.add_years(date(9990, 1, 1), 20) == date.max
    for early_days in (None, 92):
        until = rules.renewal_until(date(9999, 12, 1), date.max, 4, early_days)
        assert until is not None and until >= date(9999, 12, 30)
    long = ok(club.a.post(f"{API}/qualifications/types", json={"name": "Long", "validity_years": 20}))["id"]
    assert code(club.record(club.carla, long, date(9990, 1, 1))) == "qual_obtained_future"
    rec = ok(club.record(club.carla, long, today(), valid_until="9990-01-01"))
    r = club.a.post(f"{API}/qualifications/records/{rec['id']}/renew", json={"obtained_on": iso(today())})
    assert ok(r)["valid_until"].startswith("9999-12-")


def test_review_16_the_coach_link_asks_for_the_led_groups_once(club, monkeypatch):
    token = ok(club.a.post(f"{API}/coaches", json={"member_id": club.carla}))["path"].split("#")[1]
    calls = []
    real = coachlinks.led_groups
    monkeypatch.setattr(coachlinks, "led_groups", lambda *a: calls.append(a) or real(*a))
    ok(make_client().post(f"{API}/public/coach/qualifications", json={"token": token}))
    assert len(calls) == 1


def test_review_17_the_digest_asks_the_same_whatever_its_length(club):
    def statements() -> int:
        seen = []
        with db.session() as s:
            conn = s.connection()

            def count(*_args) -> None:
                seen.append(1)

            event.listen(conn, "before_cursor_execute", count)
            _, text, _ = core.digest_mail(s, int(today().strftime("%Y%m%d")), "en", "B")
            event.remove(conn, "before_cursor_execute", count)
        assert "Carla Coach: extended police certificate" in text
        return len(seen)

    _due_reminder("certificate", club.carla, club.carla, "", "board")
    one = statements()
    for mid in (club.hank, club.adam, club.sam, club.kim):
        _due_reminder("certificate", mid, mid, "", "board")
        rec = ok(club.record(mid, club.first_aid, today()))
        _due_reminder("record", rec["id"], mid, "", "board")
    assert statements() == one


def test_review_8_19_the_answers_name_the_proof_and_the_greatest_age(club):
    """What the web app's texts are chosen by (the texts themselves: types.test.ts and the browser tests)."""
    ok(club.a.patch(f"{API}/qualifications/settings", json={"helper_needs": "declaration", "max_age_months": 5}))
    check = ok(club.a.post(f"{API}/qualifications/lead-check", json={
        "member_id": club.sam, "groups": [{"group_id": club.kids, "role": "helper"}]}))
    assert check["needed"] == "declaration" and check["groups"] == ["Kids"]
    assert club.person(club.hank)["max_age_months"] == 5


def test_review_the_coach_link_never_says_relevant_entries(club):
    ok(club.certificate(club.carla, issued=today(), seen=today(), clear=False))
    token = ok(club.a.post(f"{API}/coaches", json={"member_id": club.carla}))["path"].split("#")[1]
    own = ok(make_client().post(f"{API}/public/coach/qualifications", json={"token": token}))
    assert own["proof"] == {"needed": "certificate", "state": "talk", "until": None}
