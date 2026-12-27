"""Assemblies and bodies: the pure rules (invitation deadline across weekends, holidays and summer time, voting rights
by age on the meeting's day, quorum, majorities with ties and abstentions, elections with several candidates and
seats, terms), and through the API: bodies and offices, a meeting from the agenda to the signed minutes (invitations
by e-mail and letter, late warning, check-in with proxies and their limit, guardians voting for minors, votes,
elections with a tie and a second ballot, applying them to the offices), locked minutes, terms that end on leaving,
archive and deletion, the secretary's role, the website, the module switch, audit and texts."""

import base64
import io
from datetime import UTC, date, timedelta

import pytest
from PIL import Image
from pypdf import PdfReader
from sqlalchemy import select

from app import db, outbox, worker
from app.assembly import rules
from app.dates import today

from .conftest import delete_member, make_client

API = "/api/v1"


def ok(r, status: int = 200):
    assert r.status_code == status, r.text
    return r.json()


def code(r) -> str:
    assert r.status_code >= 400, r.text
    return r.json()["code"]


def pdf_text(raw: bytes) -> str:
    return "\n".join(p.extract_text() for p in PdfReader(io.BytesIO(raw)).pages)


# --- pure rules: the invitation's deadline ---------------------------------------------------------------------------

def test_latest_invite_day_counts_full_days_and_moves_off_weekends():
    # 14 full days between invitation and meeting (neither counted): Saturday 20 March 2027 -> Friday 5 March
    assert rules.latest_invite_day(date(2027, 3, 20), 14) == date(2027, 3, 5)
    # Sunday 21 March: the 6th is a Saturday, so the Friday before
    assert rules.latest_invite_day(date(2027, 3, 21), 14) == date(2027, 3, 5)
    assert rules.latest_invite_day(date(2027, 3, 21), 14, workday=False) == date(2027, 3, 6)
    # by post the days a letter travels come on top
    assert rules.latest_invite_day(date(2027, 3, 20), 14, post_days=3) == date(2027, 3, 2)
    # no deadline: the day itself
    assert rules.latest_invite_day(date(2027, 3, 20), 0, workday=False) == date(2027, 3, 20)


def test_latest_invite_day_skips_holidays():
    assert rules.easter(2027) == date(2027, 3, 28)
    # the 14 days end on Good Friday 2027 (26 March): Thursday; without national holidays the Friday stays
    meeting = date(2027, 3, 26) + timedelta(days=15)
    assert rules.latest_invite_day(meeting, 14) == date(2027, 3, 25)
    assert rules.latest_invite_day(meeting, 14, national_holidays=False) == date(2027, 3, 26)
    # a state's own holiday from the settings (Ascension and Whit Monday are national anyway)
    assert rules.latest_invite_day(date(2027, 6, 18), 14, extra_holidays={date(2027, 6, 3)}) == date(2027, 6, 2)
    # 1 January and Christmas
    assert rules.latest_invite_day(date(2027, 1, 16), 14) == date(2026, 12, 31)
    assert rules.latest_invite_day(date(2027, 1, 11), 14) == date(2026, 12, 24)


def test_latest_invite_day_across_summer_time_counts_calendar_days():
    """Summer time began on 29 March 2026 (a day of 23 hours): the deadline is counted in days of the calendar, so it
    is the same as in any other week, not an hour short."""
    meeting = date(2026, 4, 12)  # 14 full days back reach over the change
    assert rules.latest_invite_day(meeting, 14, workday=False) == date(2026, 3, 28)
    assert rules.latest_invite_day(meeting, 14) == date(2026, 3, 27)  # Saturday -> Friday
    autumn = date(2026, 11, 7)  # winter time began on 25 October 2026 (a day of 25 hours)
    assert rules.latest_invite_day(autumn, 14, workday=False) == date(2026, 10, 23)


# --- pure rules: who may vote ----------------------------------------------------------------------------------------

def test_voting_right_by_age_on_the_meetings_day():
    r = rules.Rules(min_age=16)
    meeting = date(2027, 3, 20)
    joined = date(2020, 1, 1)
    # turns 16 on the meeting's day: may vote; one day later: may not
    assert rules.voting_right(r, meeting, birth=date(2011, 3, 20), joined=joined, active=True) == "vote"
    assert rules.voting_right(r, meeting, birth=date(2011, 3, 21), joined=joined, active=True) == "too_young"
    # born on 29 February: 16 on 1 March in a year without one
    assert rules.voting_right(r, date(2027, 2, 28), birth=date(2011, 2, 28), joined=joined, active=True) == "vote"
    assert rules.voting_right(rules.Rules(min_age=15), date(2027, 2, 28), birth=date(2012, 2, 29), joined=joined,
                              active=True) == "too_young"
    assert rules.voting_right(rules.Rules(min_age=15), date(2027, 3, 1), birth=date(2012, 2, 29), joined=joined,
                              active=True) == "vote"
    # no birth date: counted as old enough
    assert rules.voting_right(r, meeting, birth=None, joined=joined, active=True) == "vote"
    # minors through their guardians, youth up to an age, months of membership, active members only
    g = rules.Rules(min_age=14, minors="guardians_vote")
    assert rules.voting_right(g, meeting, birth=date(2015, 1, 1), joined=joined, active=True) == "guardian"
    youth = rules.Rules(min_age=10, max_age=26)
    assert rules.voting_right(youth, meeting, birth=date(2000, 3, 20), joined=joined, active=True) == "too_old"
    assert rules.voting_right(youth, meeting, birth=date(2000, 3, 21), joined=joined, active=True) == "vote"
    months = rules.Rules(min_months=3)
    assert rules.voting_right(months, meeting, birth=None, joined=date(2026, 12, 20), active=True) == "vote"
    assert rules.voting_right(months, meeting, birth=None, joined=date(2026, 12, 21), active=True) == "too_new"
    assert rules.months_between(date(2027, 1, 31), date(2027, 2, 28)) == 1  # the last of a shorter month
    assert rules.voting_right(rules.Rules(active_only=True), meeting, birth=None, joined=joined,
                              active=False) == "inactive"
    assert rules.guardians_invited(rules.Rules(minors="guardians_invited"), meeting, date(2010, 1, 1))
    assert not rules.guardians_invited(rules.Rules(minors="guardians_invited"), meeting, date(2009, 3, 20))


def test_quorum_and_majorities():
    assert rules.quorum_needed("none", 50, 100) == 0
    assert rules.quorum_needed("count", 7, 100) == 7
    assert rules.quorum_needed("percent", 10, 101) == 11  # rounded up
    assert rules.quorum_needed("percent", 10, 0) == 0
    d = rules.decide
    assert d("simple", 10, 9, 50) == "adopted"  # abstentions are not cast
    assert d("simple", 10, 9, 50, abstentions_count=True) == "rejected"  # unless the body says so
    assert d("simple", 10, 10, 0) == "rejected"  # a tie is no majority
    assert d("simple", 0, 0, 5) == "rejected"  # nobody for it
    assert d("two_thirds", 20, 10, 3) == "adopted"  # exactly two thirds
    assert d("two_thirds", 19, 10, 0) == "rejected"
    assert d("three_quarters", 30, 10, 0) == "adopted"  # exactly three quarters (§ 33 BGB)
    assert d("three_quarters", 29, 10, 0) == "rejected"
    assert d("absolute", 11, 0, 0, present=21) == "adopted"  # more than half of those present
    assert d("absolute", 10, 0, 0, present=20) == "rejected"


def test_elections_with_ties_and_several_seats():
    e = rules.elect
    # one seat, two candidates, equal votes: nobody, a further ballot
    assert e({1: 10, 2: 10}, 1, "simple") == rules.Election([], [1, 2], "tie")
    assert e({1: 11, 2: 10}, 1, "simple") == rules.Election([1], [], "elected")
    # a single candidate needs more yes than no
    assert e({1: 5}, 1, "simple", no=5) == rules.Election([], [], "none")
    assert e({1: 6}, 1, "simple", no=5, abstain=20) == rules.Election([1], [], "elected")
    # absolute majority of the votes cast: 10 of 21 is not enough
    assert e({1: 10, 2: 9}, 1, "absolute", abstain=2) == rules.Election([1], [], "elected")  # 10 of 19 cast
    assert e({1: 10, 2: 9}, 1, "absolute", abstain=2, abstentions_count=True).outcome == "none"
    # three seats, five candidates, a tie for the third: two elected, two tied
    r = e({1: 30, 2: 25, 3: 20, 4: 20, 5: 3}, 3, "simple", ballots=40)
    assert r == rules.Election([1, 2], [3, 4], "tie")
    # fewer qualified than seats: those are elected, the rest stays open
    assert e({1: 30, 2: 0}, 2, "simple") == rules.Election([1], [], "elected")
    # several votes per ballot: the absolute majority counts against the ballots, not the sum of votes
    assert e({1: 21, 2: 21, 3: 19}, 2, "absolute", ballots=40) == rules.Election([1, 2], [], "elected")


def test_term_end():
    assert rules.term_end(date(2027, 3, 20), 2) == date(2029, 3, 19)
    assert rules.term_end(date(2028, 2, 29), 1) == date(2029, 2, 28)
    assert rules.term_end(date(2027, 3, 20), 0) is None


# --- through the API -------------------------------------------------------------------------------------------------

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


def iso(d: date) -> str:
    return d.isoformat()


class Club:
    """A club with the module on: a general assembly from 16 with proxies (one each) and a quorum of 30 %, a board."""

    def __init__(self, admin):
        self.a = admin
        ok(admin.patch(f"{API}/club/modules", json={"assembly": True}))
        self.general = ok(admin.post(f"{API}/assembly/bodies", json={
            "name": "General assembly", "kind": "general", "min_age": 16, "proxies": True, "proxy_limit": 1,
            "quorum_kind": "percent", "quorum_value": 30, "invite_days": 14, "invite_forms": ["email", "post"]}))
        self.board = ok(admin.post(f"{API}/assembly/bodies", json={"name": "Board", "kind": "board",
                                                                     "voters": "offices"}))
        self.chair = self.office(self.board["id"], "Chair", "chair")
        self.deputy = self.office(self.board["id"], "Deputies", "deputy", seats=2)
        self.ann = self.member("Ann", "Adult", "1980-01-01", email="ann@example.org")
        self.ben = self.member("Ben", "Bauer", "1975-05-05")  # no e-mail: a letter
        self.cem = self.member("Cem", "Cetin", "1990-02-02", email="cem@example.org", language="de")
        self.kid = self.member("Kai", "Kind", "2015-06-01", contacts=[
            {"kind": "guardian", "name": "Gina Kind", "email": "gina@example.org"}])

    def member(self, first, last, birth, joined="2020-01-01", **kw):
        return ok(self.a.post(f"{API}/members", json={"first_name": first, "last_name": last, "birth_date": birth,
                                                       "joined_on": joined, **kw}))["id"]

    def office(self, body, name, kind, **kw):
        return ok(self.a.post(f"{API}/assembly/offices", json={"body_id": body, "name": name, "kind": kind, **kw}))

    def meeting(self, day=None, body=None, **kw):
        return ok(self.a.post(f"{API}/assembly/meetings", json={
            "body_id": body or self.general["id"], "title": "General assembly 2027",
            "day": iso(day or today() + timedelta(days=30)), "start_time": "19:00", "place": "Club house", **kw}))

    def item(self, meeting, title, **kw):
        return ok(self.a.post(f"{API}/assembly/items", json={"meeting_id": meeting, "title": title, **kw}))

    def mail_on(self):
        ok(self.a.patch(f"{API}/messages/settings", json={"smtp_host": "mail.example.org", "smtp_user": "verein",
                                                            "smtp_password": "pw-123456",
                                                            "sender_address": "info@example.org"}))


@pytest.fixture
def club(admin):
    return Club(admin)


def body_in(body, **changes):
    """A body's answer as input again, with changes."""
    keys = ("id", "name", "kind", "department_id", "invite_days", "invite_forms", "motion_days", "voters", "min_age",
            "max_age", "min_months", "active_only", "minors", "proxies", "proxy_limit", "quorum_kind", "quorum_value",
            "abstentions_count", "calendar", "active", "sort")
    return {**{k: body[k] for k in keys}, **changes}


def items(meeting):
    return {i["title"]: i for i in meeting["items"]}


def test_off_by_default_and_refused(admin):
    assert admin.get(f"{API}/public/club/modules").json()["assembly"] is False
    assert code(admin.get(f"{API}/assembly/bodies")) == "module_off"


def test_a_new_general_assembly_votes_from_18(club):
    def new(**body):
        return ok(club.a.post(f"{API}/assembly/bodies", json=body))["min_age"]

    assert new(name="Members") == 18  # "general" is the kind left out
    assert new(name="All ages", min_age=None) is None and new(name="From 16", min_age=16) == 16
    assert new(name="Youth", kind="youth") is None


def test_bodies_offices_and_terms(club):
    a = club.a
    bodies = ok(a.get(f"{API}/assembly/bodies"))["items"]
    assert [b["name"] for b in bodies] == ["Board", "General assembly"]
    assert code(a.post(f"{API}/assembly/bodies", json={"name": "general ASSEMBLY"})) == "asm_body_exists"
    assert code(a.post(f"{API}/assembly/bodies", json={"name": "X", "min_age": 20, "max_age": 10})) == "asm_bad_ages"
    assert code(a.post(f"{API}/assembly/bodies", json={"name": "X", "voters": "department"})) == "asm_needs_department"
    # a holder by hand: the term follows the office's years
    t = ok(a.post(f"{API}/assembly/terms", json={"office_id": club.chair["id"], "member_id": club.ann,
                                                   "start_on": "2025-05-01"}))
    assert (t["end_on"], t["state"]) == ("2027-04-30", "current")
    assert code(a.post(f"{API}/assembly/terms", json={"office_id": club.chair["id"], "member_id": club.ann,
                                                        "start_on": "2026-01-01"})) == "asm_term_overlap"
    # ending within the reminder (90 days by default): listed as expiring
    ok(a.patch(f"{API}/assembly/settings", json={"remind_days": 730}))
    assert [x["name"] for x in ok(a.get(f"{API}/assembly/bodies"))["expiring"]] == ["Ann Adult"]
    # an office with holders is kept, a body with offices too
    assert code(a.delete(f"{API}/assembly/offices/{club.chair['id']}")) == "asm_office_used"
    assert code(a.delete(f"{API}/assembly/bodies/{club.board['id']}")) == "asm_body_used"
    ok(a.delete(f"{API}/assembly/offices/{club.deputy['id']}"))
    # resigned: vacant from the next day
    ended = ok(a.post(f"{API}/assembly/terms/{t['id']}/end", json={"ended_on": iso(today() - timedelta(days=1)),
                                                                     "reason": "resigned"}))
    assert ended["state"] == "ended" and ended["end_reason"] == "resigned"
    chair = next(o for b in ok(a.get(f"{API}/assembly/bodies"))["items"] for o in b["offices"]
                 if o["id"] == club.chair["id"])
    assert chair["vacant"] == 1 and chair["holders"] == []
    history = ok(a.get(f"{API}/assembly/terms", params={"office_id": club.chair["id"]}))["items"]
    assert [h["name"] for h in history] == ["Ann Adult"]


def test_voting_rights_on_the_meetings_day_and_guardians(club):
    """Tim turns 16 on the day of one meeting and votes there himself, not at the one a day earlier; with "guardians
    vote" the minors' guardians vote for them."""
    a = club.a
    birthday = today() + timedelta(days=30)
    if (birthday.month, birthday.day) == (2, 29):
        birthday += timedelta(days=1)
    club.member("Tim", "Teen", iso(birthday.replace(year=birthday.year - 16)))
    on_day = club.meeting(day=birthday)
    before = club.meeting(day=birthday - timedelta(days=1))
    p_on = ok(a.get(f"{API}/assembly/meetings/{on_day['id']}/invite"))
    p_before = ok(a.get(f"{API}/assembly/meetings/{before['id']}/invite"))
    assert (p_on["voters"], p_on["excluded"]) == (4, {"too_young": 1})  # Ann, Ben, Cem, Tim; Kai too young
    assert (p_before["voters"], p_before["excluded"]) == (3, {"too_young": 2})
    ok(a.post(f"{API}/assembly/bodies", json=body_in(club.general, minors="guardians_vote")))
    p_on = ok(a.get(f"{API}/assembly/meetings/{on_day['id']}/invite"))
    p_before = ok(a.get(f"{API}/assembly/meetings/{before['id']}/invite"))
    assert (p_on["voters"], p_on["through_guardian"], p_on["excluded"]) == (5, 1, {})
    assert (p_before["voters"], p_before["through_guardian"]) == (5, 2)
    # Kai's guardian has an e-mail address; Tim's minority goes by letter (no guardian, his own address)
    assert (p_before["emails"], p_before["letters"]) == (3, 2)
    # guardians invited (no vote): Kai is not entitled, his guardian gets a copy
    ok(a.post(f"{API}/assembly/bodies", json=body_in(club.general, min_age=None, minors="guardians_invited")))
    p_on = ok(a.get(f"{API}/assembly/meetings/{on_day['id']}/invite"))
    assert (p_on["voters"], p_on["copies"]) == (5, 1)


def test_a_meeting_from_invitation_to_signed_minutes(club, monkeypatch):
    a = club.a
    club.mail_on()
    ok(a.post(f"{API}/assembly/bodies", json=body_in(club.general, minors="guardians_vote")))
    ok(a.post(f"{API}/assembly/terms", json={"office_id": club.chair["id"], "member_id": club.ben,
                                               "start_on": "2024-01-01"}))
    m = club.meeting()
    mid = m["id"]
    club.item(mid, "Report of the board")
    club.item(mid, "Budget 2027", kind="resolution")
    club.item(mid, "Change of the statutes", kind="statute", majority="three_quarters", secret=True)
    club.item(mid, "Chair", kind="election", office_id=club.chair["id"])
    assert code(a.post(f"{API}/assembly/items", json={"meeting_id": mid, "title": "x", "kind": "election",
                                                       "office_id": club.chair["id"], "seats": 2})) \
        == "asm_too_many_seats"
    m = club.item(mid, "Any other business", pos=0)  # put first
    assert [i["title"] for i in m["items"]][:2] == ["Any other business", "Report of the board"]
    assert [i["number"] for i in m["items"]] == [1, 2, 3, 4, 5]
    # an attachment (a PDF as it is) and a motion that came in late
    from app.pettycash.demo import sample_receipt

    budget = items(m)["Budget 2027"]["id"]
    m = ok(a.post(f"{API}/assembly/attachments", json={"meeting_id": mid, "item_id": budget,
                                                         "file": sample_receipt("en"), "name": "budget.pdf"}))
    att = items(m)["Budget 2027"]["attachments"][0]
    assert att["media_type"] == "application/pdf"
    assert a.get(f"{API}/assembly/attachments/{att['id']}/file").content.startswith(b"%PDF")
    assert code(a.post(f"{API}/assembly/attachments", json={"meeting_id": mid, "file": "data:x;base64,AAAA"})) \
        == "file_unreadable"
    deadline = m["motion_deadline"]
    m = ok(a.post(f"{API}/assembly/motions", json={"meeting_id": mid, "member_id": club.cem, "title": "New pitch",
                                                     "received_on": iso(today())}))
    assert m["motions"][0]["late"] is (iso(today()) > deadline) and m["motions"][0]["name"] == "Cem Cetin"
    # the invitation: e-mails to Ann, Cem and Kai's guardian, a letter to Ben
    preview = ok(a.get(f"{API}/assembly/meetings/{mid}/invite"))
    assert (preview["voters"], preview["through_guardian"], preview["emails"], preview["letters"]) == (4, 1, 3, 1)
    assert preview["late"] is False and preview["deadlines"]["post"] < preview["deadlines"]["email"]
    sent = ok(a.post(f"{API}/assembly/meetings/{mid}/invite", json={}))
    assert (sent["emails"], sent["letters"], sent["late"]) == (3, 1, False)
    assert sent["meeting"]["status"] == "invited" and sent["meeting"]["invited_on"] == iso(today())
    assert worker.wait(10)
    mails = {x["To"].addresses[0].addr_spec: x for x in FakeSmtp.sent}
    assert set(mails) == {"ann@example.org", "cem@example.org", "gina@example.org"}
    cem = mails["cem@example.org"]
    body = cem.get_body(("plain",)).get_content()
    assert "Guten Tag Cem Cetin" in body and "TOP 2: Report of the board" in body  # in Cem's language
    assert "Kai Kind" in mails["gina@example.org"].get_body(("plain",)).get_content()  # as his guardian
    files = [p.get_filename() for p in cem.iter_attachments()]
    assert len(files) == 2 and "budget.pdf" in files
    assert code(a.post(f"{API}/assembly/meetings/{mid}/invite", json={})) == "asm_invited_already"
    letters = a.get(f"{API}/assembly/meetings/{mid}/letters")
    assert letters.status_code == 200 and "Ben Bauer" in pdf_text(letters.content)
    invs = {i["name"]: i for i in ok(a.get(f"{API}/assembly/meetings/{mid}/invitations"))["items"]}
    assert invs["Ben Bauer"]["status"] == "printed" and invs["Gina Kind"]["guardian"] is True
    assert invs["Ann Adult"]["status"] == "sent"
    # a member joining later gets invited with "again"; moving the meeting needs a new invitation
    dora = club.member("Dora", "Neu", "1999-09-09", joined=iso(today()), email="dora@example.org")
    again = ok(a.post(f"{API}/assembly/meetings/{mid}/invite", json={"again": True}))
    assert (again["emails"], again["letters"]) == (1, 0)
    assert code(a.post(f"{API}/assembly/meetings", json={**_meeting_in(m), "place": "Town hall"})) \
        == "asm_invited_fixed"
    # check-in on the day: before opening refused
    assert code(a.post(f"{API}/assembly/meetings/{mid}/checkin", json={"member_id": club.ann,
                                                                         "state": "present"})) == "asm_not_open"
    m = ok(a.post(f"{API}/assembly/meetings/{mid}/open"))
    assert m["entitled_count"] == 5 and m["quorum_needed"] == 2  # 30 % of 5, rounded up
    ck = ok(a.post(f"{API}/assembly/meetings/{mid}/checkin", json={"member_id": club.ann, "state": "present"}))
    assert (ck["present_votes"], ck["quorum_met"]) == (1, False)
    # Kai votes through his guardian only
    assert code(a.post(f"{API}/assembly/meetings/{mid}/checkin", json={"member_id": club.kid, "state": "present"})) \
        == "asm_minor_guardian"
    ck = ok(a.post(f"{API}/assembly/meetings/{mid}/checkin", json={"member_id": club.kid, "state": "guardian",
                                                                     "guardian_name": "Gina Kind"}))
    # proxies: Cem gives his to Ann; Ben's would be Ann's second (limit 1)
    ck = ok(a.post(f"{API}/assembly/meetings/{mid}/checkin", json={"member_id": club.cem, "state": "proxy",
                                                                     "holder_member_id": club.ann}))
    assert code(a.post(f"{API}/assembly/meetings/{mid}/checkin", json={
        "member_id": club.ben, "state": "proxy", "holder_member_id": club.ann})) == "asm_proxy_limit"
    assert code(a.post(f"{API}/assembly/meetings/{mid}/checkin", json={
        "member_id": club.ben, "state": "proxy", "holder_member_id": club.kid})) == "asm_proxy_holder"
    ck = ok(a.post(f"{API}/assembly/meetings/{mid}/checkin", json={"member_id": club.ben, "state": "present"}))
    rows = {r["name"]: r for r in ck["people"]}
    assert rows["Cem Cetin"]["state"] == "proxy" and rows["Cem Cetin"]["holder_name"] == "Ann Adult"
    assert rows["Ann Adult"]["carries"] == 1 and ck["present_votes"] == 4 and ck["quorum_met"]
    ck = ok(a.post(f"{API}/assembly/meetings/{mid}/guests", json={"name": "Press"}))
    assert [g["name"] for g in ck["guests"]] == ["Press"]
    # Ann leaves early: her vote and the proxy she carries go
    ck = ok(a.post(f"{API}/assembly/meetings/{mid}/checkin", json={"member_id": club.ann, "state": "left"}))
    assert ck["present_votes"] == 2
    ok(a.post(f"{API}/assembly/meetings/{mid}/checkin", json={"member_id": club.ann, "state": "present"}))
    # votes
    statute = items(ok(a.get(f"{API}/assembly/meetings/{mid}")))["Change of the statutes"]["id"]
    assert code(a.post(f"{API}/assembly/items/{statute}/vote", json={"yes": 4, "no": 1})) == "asm_more_votes"
    m = ok(a.post(f"{API}/assembly/items/{statute}/vote", json={"yes": 3, "no": 1, "abstain": 0,
                                                                  "resolution": "§ 5 reads anew."}))
    assert items(m)["Change of the statutes"]["outcome"] == "adopted"  # exactly three quarters
    m = ok(a.post(f"{API}/assembly/items/{budget}/vote", json={"yes": 2, "no": 2}))
    assert items(m)["Budget 2027"]["outcome"] == "rejected"  # a tie
    info = items(m)["Report of the board"]["id"]
    assert code(a.post(f"{API}/assembly/items/{info}/vote", json={"yes": 1})) == "asm_no_vote"
    # the election: a tie, then a second ballot
    chair_item = items(m)["Chair"]["id"]
    m = ok(a.post(f"{API}/assembly/items/{chair_item}/candidates", json={"candidates": [
        {"member_id": club.ann}, {"member_id": club.ben}]}))
    cands = {c["name"]: c["id"] for c in items(m)["Chair"]["candidates"]}
    m = ok(a.post(f"{API}/assembly/items/{chair_item}/election", json={"votes": {
        str(cands["Ann Adult"]): 2, str(cands["Ben Bauer"]): 2}}))
    assert items(m)["Chair"]["outcome"] == "tie"
    m = ok(a.post(f"{API}/assembly/items/{chair_item}/election", json={"votes": {
        str(cands["Ann Adult"]): 3, str(cands["Ben Bauer"]): 1}, "new_round": True}))
    chair = items(m)["Chair"]
    assert chair["outcome"] == "elected" and len(chair["rounds"]) == 1
    assert [c["name"] for c in chair["candidates"] if c["elected"]] == ["Ann Adult"]
    # applying needs the acceptance; preview first, then confirmed
    assert code(a.post(f"{API}/assembly/items/{chair_item}/apply", json={"confirm": True})) == "asm_not_accepted"
    ok(a.post(f"{API}/assembly/candidates/{cands['Ann Adult']}/accept", json={"accepted": True}))
    preview = ok(a.post(f"{API}/assembly/items/{chair_item}/apply", json={}))
    assert preview["applied"] is False and [t["name"] for t in preview["ending"]] == ["Ben Bauer"]
    day = m["day"]
    done = ok(a.post(f"{API}/assembly/items/{chair_item}/apply", json={"confirm": True}))
    assert done["applied"] and done["start_on"] == day
    history = {(t["name"], t["end_reason"]): t for t in ok(a.get(f"{API}/assembly/terms", params={
        "office_id": club.chair["id"]}))["items"]}
    assert history[("Ben Bauer", "replaced")]["ended_on"] == iso(date.fromisoformat(day) - timedelta(days=1))
    assert history[("Ann Adult", "")]["meeting_title"] == "General assembly 2027"
    assert code(a.post(f"{API}/assembly/items/{chair_item}/apply", json={"confirm": True})) == "asm_applied"
    # minutes: draft PDF with attendance and results, signatures, then locked
    m = ok(a.post(f"{API}/assembly/meetings/{mid}/minutes", json={
        "chair_name": "Ann Adult", "taker_name": "Ben Bauer", "intro": "Opened at 19:05.",
        "items": [{"id": budget, "notes": "Discussion about the new pitch."}]}))
    draft = a.get(f"{API}/assembly/meetings/{mid}/minutes.pdf")
    text = pdf_text(draft.content)
    for part in ("DRAFT", "Discussion about the new pitch.", "Gina Kind for Kai Kind", "Cem Cetin by Ann Adult",
                 "Press", "adopted", "three-quarters majority", "secret ballot", "Earlier ballot"):
        assert part in text, part
    sig = {"strokes": [[[0.1, 0.5], [0.5, 0.2], [0.9, 0.6]]], "ratio": 3}
    assert code(a.post(f"{API}/assembly/meetings/{mid}/sign", json={"role": "chair", "name": "Ann Adult",
                                                                      "signature": sig})) == "asm_close_first"
    ok(a.post(f"{API}/assembly/meetings/{mid}/close"))
    m = ok(a.post(f"{API}/assembly/meetings/{mid}/sign", json={"role": "chair", "name": "Ann Adult",
                                                                 "signature": sig}))
    assert m["chair_signed"]["by"] == "Ann Adult" and m["locked_at"] is None
    # a change after a signature takes it back
    m = ok(a.post(f"{API}/assembly/meetings/{mid}/minutes", json={"end": "Closed at 21:00."}))
    assert m["chair_signed"] is None
    ok(a.post(f"{API}/assembly/meetings/{mid}/sign", json={"role": "chair", "name": "Ann Adult", "signature": sig}))
    m = ok(a.post(f"{API}/assembly/meetings/{mid}/sign", json={"role": "taker", "name": "Ben Bauer", "signature": {
        "typed": "Ben Bauer", "typed_confirmed": True}}))
    assert m["locked_at"] is not None and m["taker_signed"]["typed"] is True
    final = a.get(f"{API}/assembly/meetings/{mid}/minutes.pdf")
    assert "DRAFT" not in pdf_text(final.content) and "Closed at 21:00." in pdf_text(final.content)
    assert a.get(f"{API}/assembly/meetings/{mid}/minutes.pdf").content == final.content  # the stored file
    # locked: nothing changes any more
    for r in (a.post(f"{API}/assembly/meetings/{mid}/minutes", json={"intro": "x"}),
              a.post(f"{API}/assembly/items/{budget}/vote", json={"yes": 4}),
              a.post(f"{API}/assembly/meetings/{mid}/checkin", json={"member_id": club.ben, "state": "absent"}),
              a.post(f"{API}/assembly/items", json={"meeting_id": mid, "title": "late"}),
              a.delete(f"{API}/assembly/attachments/{att['id']}"),
              a.post(f"{API}/assembly/meetings/{mid}/open"),
              a.post(f"{API}/assembly/meetings/{mid}/sign", json={"role": "chair", "name": "X", "signature": sig})):
        assert code(r) == "asm_locked"
    assert code(a.delete(f"{API}/assembly/meetings/{mid}")) == "asm_meeting_kept"
    # sending the minutes to those present (Ann, Ben, Cem by proxy, and Gina, who voted for Kai)
    FakeSmtp.sent = []
    out = ok(a.post(f"{API}/assembly/meetings/{mid}/send", json={"to": "present"}))
    assert (out["emails"], out["without_email"]) == (3, 1)
    assert worker.wait(10)
    assert {x["To"].addresses[0].addr_spec for x in FakeSmtp.sent} == {"ann@example.org", "cem@example.org",
                                                                       "gina@example.org"}
    assert dora


def _meeting_in(m):
    return {"id": m["id"], "body_id": m["body_id"], "title": m["title"], "day": m["day"],
            "start_time": m["start_time"], "place": m["place"]}


def test_late_invitation_is_refused_unless_confirmed_by_the_local_day(club, monkeypatch):
    """The latest day is judged by the club's calendar: at 00:30 in Berlin on the day after (still the latest day in
    UTC) the invitation is late."""
    a = club.a
    import app.dates

    meeting_day = today() + timedelta(days=20)
    m = club.meeting(day=meeting_day)
    latest = date.fromisoformat(ok(a.get(f"{API}/assembly/meetings/{m['id']}/invite"))["latest"])
    after = latest + timedelta(days=1)
    real = app.dates.datetime

    class Frozen(real):  # type: ignore[misc, valid-type]
        @classmethod
        def now(cls, tz=None):  # 00:30 local = 22:30 or 23:30 UTC of the latest day
            local = real(after.year, after.month, after.day, 0, 30, tzinfo=tz)
            return local

    monkeypatch.setattr(app.dates, "datetime", Frozen)
    assert Frozen.now(app.dates.ZoneInfo("Europe/Berlin")).astimezone(UTC).date() == latest  # UTC: still the day
    preview = ok(a.get(f"{API}/assembly/meetings/{m['id']}/invite"))
    assert preview["late"] is True and preview["today"] == iso(after)
    r = a.post(f"{API}/assembly/meetings/{m['id']}/invite", json={})
    assert code(r) == "asm_late" and r.json()["args"] == [iso(latest)]
    sent = ok(a.post(f"{API}/assembly/meetings/{m['id']}/invite", json={"late_ok": True}))
    assert sent["late"] is True and sent["meeting"]["late"] is True
    rows = ok(a.get(f"{API}/assembly/meetings"))["items"]
    assert next(r for r in rows if r["id"] == m["id"])["late"] is True


def test_election_with_several_seats_and_reelection(club):
    a = club.a
    ok(a.post(f"{API}/assembly/terms", json={"office_id": club.deputy["id"], "member_id": club.ann,
                                               "start_on": "2024-01-01"}))
    ok(a.post(f"{API}/assembly/terms", json={"office_id": club.deputy["id"], "member_id": club.ben,
                                               "start_on": "2023-01-01"}))
    m = club.meeting(body=club.general["id"])
    mid = m["id"]
    m = club.item(mid, "Deputies", kind="election", office_id=club.deputy["id"], seats=2)
    el = items(m)["Deputies"]["id"]
    m = ok(a.post(f"{API}/assembly/items/{el}/candidates", json={"candidates": [
        {"member_id": club.ann}, {"member_id": club.cem}, {"name": "Guest Speaker"}]}))
    assert code(a.post(f"{API}/assembly/items/{el}/candidates", json={"candidates": [
        {"member_id": club.ann}, {"member_id": club.ann}]})) == "asm_candidate_twice"
    c = {x["name"]: str(x["id"]) for x in items(m)["Deputies"]["candidates"]}
    ok(a.post(f"{API}/assembly/meetings/{mid}/open"))
    for who in (club.ann, club.ben, club.cem):
        ok(a.post(f"{API}/assembly/meetings/{mid}/checkin", json={"member_id": who, "state": "present"}))
    # two votes per ballot: 3 ballots, Ann 3, Cem 2, the guest 1
    m = ok(a.post(f"{API}/assembly/items/{el}/election", json={"votes": {c["Ann Adult"]: 3, c["Cem Cetin"]: 2,
                                                                        c["Guest Speaker"]: 1}, "ballots": 3}))
    assert [x["name"] for x in items(m)["Deputies"]["candidates"] if x["elected"]] == ["Ann Adult", "Cem Cetin"]
    for name in ("Ann Adult", "Cem Cetin"):
        ok(a.post(f"{API}/assembly/candidates/{c[name]}/accept", json={"accepted": True}))
    plan = ok(a.post(f"{API}/assembly/items/{el}/apply", json={}))
    # Ann is re-elected (a new term), Ben's seat goes to Cem
    assert sorted(t["name"] for t in plan["ending"]) == ["Ann Adult", "Ben Bauer"]
    ok(a.post(f"{API}/assembly/items/{el}/apply", json={"confirm": True}))
    office = next(o for b in ok(a.get(f"{API}/assembly/bodies"))["items"] for o in b["offices"]
                  if o["id"] == club.deputy["id"])
    future = sorted(h["name"] for h in office["holders"] if h["state"] == "future")
    assert future == ["Ann Adult", "Cem Cetin"] and office["seats"] == 2
    # a candidate who is not a member cannot hold the office
    m2 = club.meeting(body=club.general["id"], title="Extra")
    m2 = club.item(m2["id"], "Chair", kind="election", office_id=club.chair["id"])
    el2 = items(m2)["Chair"]["id"]
    m2 = ok(a.post(f"{API}/assembly/items/{el2}/candidates", json={"candidates": [{"name": "Outsider"}]}))
    ok(a.post(f"{API}/assembly/meetings/{m2['id']}/open"))
    cid = items(m2)["Chair"]["candidates"][0]["id"]
    ok(a.post(f"{API}/assembly/meetings/{m2['id']}/checkin", json={"member_id": club.ann, "state": "present"}))
    ok(a.post(f"{API}/assembly/items/{el2}/election", json={"votes": {str(cid): 1}}))
    ok(a.post(f"{API}/assembly/candidates/{cid}/accept", json={"accepted": True}))
    assert code(a.post(f"{API}/assembly/items/{el2}/apply", json={})) == "asm_candidate_not_member"


def test_quorum_from_a_fixed_number_and_board_of_office_holders(club):
    a = club.a
    ok(a.post(f"{API}/assembly/bodies", json=body_in(club.board, quorum_kind="count", quorum_value=2,
                                                     invite_forms=["email"])))
    for who in (club.ann, club.ben):
        ok(a.post(f"{API}/assembly/terms", json={"office_id": club.chair["id"] if who == club.ann
                                                   else club.deputy["id"], "member_id": who,
                                                   "start_on": "2024-01-01"}))
    m = club.meeting(body=club.board["id"], title="Board meeting")
    preview = ok(a.get(f"{API}/assembly/meetings/{m['id']}/invite"))
    assert preview["voters"] == 2 and preview["emails"] == 1 and preview["without"] == 1  # Ben: no e-mail, no post
    m = ok(a.post(f"{API}/assembly/meetings/{m['id']}/open"))
    assert (m["entitled_count"], m["quorum_needed"]) == (2, 2)
    assert code(a.post(f"{API}/assembly/meetings/{m['id']}/checkin", json={"member_id": club.cem,
                                                                           "state": "present"})) == "asm_not_entitled"
    assert code(a.post(f"{API}/assembly/meetings/{m['id']}/checkin", json={
        "member_id": club.ben, "state": "proxy", "holder_member_id": club.ann})) == "asm_no_proxies"


def test_terms_end_on_leaving_archive_and_deletion_keeps_the_name(club):
    a = club.a
    from app import archive

    for who, office in ((club.ann, club.chair), (club.ben, club.deputy), (club.cem, club.deputy)):
        ok(a.post(f"{API}/assembly/terms", json={"office_id": office["id"], "member_id": who,
                                                   "start_on": "2024-01-01"}))
    left = iso(today() - timedelta(days=3))
    ok(a.patch(f"{API}/members/{club.ben}", json={"left_on": left}))
    archive.run_daily()
    terms = {t["name"]: t for t in ok(a.get(f"{API}/assembly/terms"))["items"]}
    assert (terms["Ben Bauer"]["ended_on"], terms["Ben Bauer"]["end_reason"]) == (left, "left")
    ok(a.post(f"{API}/members/{club.ben}/archive"))
    ok(a.patch(f"{API}/members/{club.cem}", json={"left_on": left}))
    ok(a.post(f"{API}/members/{club.cem}/archive"))
    terms = {t["name"]: t for t in ok(a.get(f"{API}/assembly/terms"))["items"]}
    assert terms["Cem Cetin"]["end_reason"] == "archived" and terms["Ben Bauer"]["end_reason"] == "left"
    ok(delete_member(a, club.cem))
    terms = {t["name"]: t for t in ok(a.get(f"{API}/assembly/terms"))["items"]}
    assert terms["Cem Cetin"]["member_id"] is None  # the name stays: a record of the association
    # an archived member is not chosen as holder
    assert code(a.post(f"{API}/assembly/terms", json={"office_id": club.chair["id"], "member_id": club.ben,
                                                        "start_on": iso(today())})) == "member_archived"


def test_terms_past_their_end_last_until_a_successor_unless_the_office_says_otherwise(club):
    a = club.a
    from app import archive

    ok(a.post(f"{API}/assembly/terms", json={"office_id": club.chair["id"], "member_id": club.ann,
                                               "start_on": "2020-01-01"}))  # ended 2021-12-31 on paper
    short = club.office(club.board["id"], "Auditor", "auditor", until_successor=False, term_years=1)
    ok(a.post(f"{API}/assembly/terms", json={"office_id": short["id"], "member_id": club.ben,
                                               "start_on": "2020-01-01"}))
    archive.run_daily()
    terms = {t["name"]: t for t in ok(a.get(f"{API}/assembly/terms"))["items"]}
    assert terms["Ann Adult"]["state"] == "overdue" and terms["Ann Adult"]["ended_on"] is None
    assert terms["Ben Bauer"]["ended_on"] == "2020-12-31" and terms["Ben Bauer"]["end_reason"] == "term"
    assert "Ann Adult" in [t["name"] for t in ok(a.get(f"{API}/assembly/bodies"))["expiring"]]


def test_a_term_ending_today_is_settled_and_neither_overdue_nor_ending_soon(club):
    a = club.a
    term = ok(a.post(f"{API}/assembly/terms", json={"office_id": club.chair["id"], "member_id": club.ann,
                                                      "start_on": "2020-01-01"}))  # ended 2021-12-31 on paper
    ok(a.post(f"{API}/assembly/terms/{term['id']}/end", json={"ended_on": iso(today()), "reason": "resigned"}))
    bodies = ok(a.get(f"{API}/assembly/bodies"))
    assert bodies["expiring"] == []
    holders = [t for b in bodies["items"] for o in b["offices"] for t in o["holders"] if t["name"] == "Ann Adult"]
    assert [t["state"] for t in holders] == ["current"]


def test_secretary_conducts_the_meeting_but_does_not_invite_or_apply(club):
    a = club.a
    ok(a.post(f"{API}/admin-users", json={"login": "sf", "password": "long enough pass", "roles": ["secretary"]}))
    sec = make_client()
    ok(sec.post(f"{API}/auth/login", json={"login": "sf", "password": "long enough pass"}))
    sec.headers["X-Vereinsheim"] = "1"
    m = club.meeting()
    assert ok(sec.get(f"{API}/assembly/meetings/{m['id']}"))["id"] == m["id"]
    assert code(sec.post(f"{API}/assembly/meetings/{m['id']}/invite", json={})) == "forbidden"
    assert code(sec.post(f"{API}/assembly/bodies", json={"name": "X"})) == "forbidden"
    assert code(sec.get(f"{API}/members")) == "forbidden"
    ok(sec.post(f"{API}/assembly/meetings/{m['id']}/open"))
    ok(sec.post(f"{API}/assembly/meetings/{m['id']}/checkin", json={"member_id": club.ann, "state": "present"}))
    assert ok(sec.get(f"{API}/assembly/people", params={"q": "ann"}))["items"][0]["name"] == "Ann Adult"


def test_website_calendar_draft_and_summary(club):
    a = club.a
    ok(a.patch(f"{API}/club/modules", json={"homepage": True}))
    m = club.meeting()
    assert m["calendar_id"] is not None and m["calendar_status"] == "draft"
    event = calendar(a)[m["calendar_id"]]
    assert event["title"] == "General assembly 2027" and event["start_time"] == "19:00"
    # moved before the invitation: the date follows
    moved = iso(today() + timedelta(days=40))
    m = ok(a.post(f"{API}/assembly/meetings", json={**_meeting_in(m), "day": moved}))
    assert calendar(a)[m["calendar_id"]]["start_date"] == moved
    # the board's meetings stay out of the calendar
    board = club.meeting(body=club.board["id"], title="Board")
    assert board["calendar_id"] is None
    # the summary of a signed meeting as a draft post; names of the elected only when asked
    el = items(club.item(m["id"], "Chair", kind="election", office_id=club.chair["id"]))["Chair"]["id"]
    ok(a.post(f"{API}/assembly/items/{el}/candidates", json={"candidates": [{"member_id": club.ann}]}))
    ok(a.post(f"{API}/assembly/meetings/{m['id']}/open"))
    ok(a.post(f"{API}/assembly/meetings/{m['id']}/checkin", json={"member_id": club.ann, "state": "present"}))
    mm = ok(a.post(f"{API}/assembly/items/{el}/election", json={"votes": {
        str(items(ok(a.get(f"{API}/assembly/meetings/{m['id']}")))["Chair"]["candidates"][0]["id"]): 1}}))
    assert items(mm)["Chair"]["outcome"] == "elected"
    assert code(a.post(f"{API}/assembly/meetings/{m['id']}/website", json={})) == "asm_not_signed"
    ok(a.post(f"{API}/assembly/meetings/{m['id']}/close"))
    sig = {"typed": "Ann Adult", "typed_confirmed": True}
    ok(a.post(f"{API}/assembly/meetings/{m['id']}/sign", json={"role": "chair", "name": "Ann", "signature": sig}))
    ok(a.post(f"{API}/assembly/meetings/{m['id']}/sign", json={"role": "taker", "name": "Ann", "signature": sig}))
    done = ok(a.post(f"{API}/assembly/meetings/{m['id']}/website", json={}))
    post = ok(a.get(f"{API}/homepage/posts/{done['post_id']}"))
    assert post["status"] == "draft" and "Ann" not in post["body"]
    again = ok(a.post(f"{API}/assembly/meetings/{m['id']}/website", json={"with_names": True}))
    assert again["post_id"] == done["post_id"]
    assert "Ann Adult" in ok(a.get(f"{API}/homepage/posts/{done['post_id']}"))["body"]
    # cancelling a meeting takes its draft date away
    other = club.meeting(title="Spare")
    ok(a.post(f"{API}/assembly/meetings/{other['id']}/cancel", json={"reason": "no need"}))
    assert other["calendar_id"] not in calendar(a)


def calendar(admin):
    return {e["id"]: e for e in ok(admin.get(f"{API}/homepage/events"))["items"]}


def test_cancelled_meeting_withdraws_queued_invitations(club):
    a = club.a
    club.mail_on()
    m = club.meeting()
    monkey_sent = ok(a.post(f"{API}/assembly/meetings/{m['id']}/invite", json={}))
    assert monkey_sent["emails"] >= 1
    assert worker.wait(10)
    from app.assembly.meetings import withdrawn
    from app.assembly.models import AsmInvitation

    ok(a.post(f"{API}/assembly/meetings/{m['id']}/cancel", json={"reason": "storm"}))
    with db.session() as s:
        inv = s.scalars(select(AsmInvitation)).first()
        assert withdrawn(s, inv.id) == "asm_withdrawn"
    assert code(a.post(f"{API}/assembly/meetings/{m['id']}/invite", json={"again": True})) == "asm_cancelled"


def test_no_command_fails_with_the_module_on(club):
    """Like the registry's check with the module off: every command with empty or odd input answers 4xx, never
    500, once assemblies (and the website) are on."""
    from .test_registry import ADMIN_COMMANDS, call

    ok(club.a.patch(f"{API}/club/modules", json={"homepage": True}))
    club.meeting()
    failed = []
    for cmd in ADMIN_COMMANDS:
        if cmd.tags[0] != "assembly":
            continue
        for bogus in (False, True):
            r = call(club.a, cmd, bogus=bogus)
            if r.status_code >= 500:
                failed.append((cmd.name, bogus, r.status_code))
    assert failed == []


def test_every_text_has_every_language():
    import re
    from pathlib import Path

    from app import i18n
    from app.assembly.messages import MESSAGES

    for code_, texts in MESSAGES.items():
        assert set(i18n.LANGUAGES) <= set(texts) <= {*i18n.LANGUAGES, "de@du"}, code_
        if "de@du" in texts:
            assert texts["de@du"].count("{") == texts["de"].count("{"), code_
    source = "\n".join(p.read_text() for p in Path(__file__).parents[1].glob("app/assembly/*.py"))
    for found in set(re.findall(r'(?:CommandError|message)\(\s*"(asm_[a-z_]+)"', source)):
        assert found in MESSAGES, found
    for prefix in ("asm_majority_", "asm_outcome_"):
        assert any(k.startswith(prefix) for k in MESSAGES)


def test_audit_without_values(club):
    from app.models import AuditLog

    m = club.meeting(title="Secret Summit")
    club.item(m["id"], "Hidden agenda", description="nobody knows")
    ok(club.a.post(f"{API}/assembly/motions", json={"meeting_id": m["id"], "name": "Max Motion",
                                                       "title": "Tea", "received_on": iso(today())}))
    with db.session() as s:
        rows = list(s.scalars(select(AuditLog).where(AuditLog.command.like("assembly%"))))
    assert {r.command for r in rows} >= {"assembly_meeting_save", "assembly_item_save", "assembly_motion_save",
                                         "assembly_body_save", "assembly_office_save"}
    for r in rows:
        for value in ("Secret Summit", "Hidden", "nobody knows", "Max Motion", "Tea"):
            assert value not in f"{r.target} {r.detail}", (r.command, value)


# --- after the rebase onto the own touch (letterhead, address form) and the first browser run -------------------------

def picture() -> str:
    out = io.BytesIO()
    Image.new("RGB", (300, 200), (200, 30, 30)).save(out, "PNG")
    return f"data:image/png;base64,{base64.b64encode(out.getvalue()).decode()}"


SIGNED = {"typed": "Ann Adult", "typed_confirmed": True}


def signed_once(club):
    """A closed meeting with a resolution, an election won by Ann, and the chair's signature."""
    a = club.a
    mid = club.meeting(day=today())["id"]
    club.item(mid, "Budget", kind="resolution")
    m = club.item(mid, "Chair", kind="election", office_id=club.chair["id"])
    ids = {k: v["id"] for k, v in items(m).items()}
    m = ok(a.post(f"{API}/assembly/items/{ids['Chair']}/candidates", json={"candidates": [{"member_id": club.ann}]}))
    ids["Ann"] = items(m)["Chair"]["candidates"][0]["id"]
    ok(a.post(f"{API}/assembly/meetings/{mid}/open"))
    ok(a.post(f"{API}/assembly/meetings/{mid}/checkin", json={"member_id": club.ann, "state": "present"}))
    ok(a.post(f"{API}/assembly/items/{ids['Chair']}/election", json={"votes": {str(ids["Ann"]): 1}}))
    ok(a.post(f"{API}/assembly/meetings/{mid}/close"))
    return ids, mid


def test_any_change_of_the_minutes_takes_the_first_signature_back(club):
    """Votes, elections, attendance, the agenda and opening again after the chair signed: the chair signs anew (only
    a change of the texts did so before, and the second signature locked a result the first never saw)."""
    a = club.a
    ids, mid = signed_once(club)
    url = f"{API}/assembly/meetings/{mid}"

    def sign():
        assert ok(a.post(f"{url}/sign", json={"role": "chair", "name": "Ann", "signature": SIGNED}))["chair_signed"]

    # by command; a new command of the module is classified here on purpose
    changes = {
        "assembly_item_vote": lambda: a.post(f"{API}/assembly/items/{ids['Budget']}/vote", json={"yes": 1}),
        "assembly_election_vote": lambda: a.post(f"{API}/assembly/items/{ids['Chair']}/election",
                                                 json={"votes": {str(ids["Ann"]): 1}, "new_round": True}),
        "assembly_candidate_accept": lambda: a.post(f"{API}/assembly/candidates/{ids['Ann']}/accept",
                                                    json={"accepted": True}),
        "assembly_candidates": lambda: a.post(f"{API}/assembly/items/{ids['Chair']}/candidates", json={
            "candidates": [{"member_id": club.ann}, {"member_id": club.ben}], "new_round": True}),
        "assembly_guest": lambda: a.post(f"{url}/guests", json={"name": "Press"}),
        "assembly_checkin": lambda: a.post(f"{url}/checkin", json={"member_id": club.ann, "state": "left"}),
        "assembly_item_save": lambda: a.post(f"{API}/assembly/items", json={"meeting_id": mid, "title": "Forgotten"}),
        "assembly_item_delete": lambda: a.delete(f"{API}/assembly/items/{ids['Budget']}"),
        "assembly_meeting_save": lambda: a.post(f"{API}/assembly/meetings", json={
            **_meeting_in(ok(a.get(url))), "title": "Another title"}),
        "assembly_minutes_update": lambda: a.post(f"{url}/minutes", json={"intro": "Opened at 19:00."}),
        "assembly_meeting_open": lambda: a.post(f"{url}/open"),
    }
    keeps = {  # what they change is not in the minutes, is fixed at opening, or is refused by now
        "assembly_attachment_add", "assembly_attachment_delete", "assembly_body_delete", "assembly_body_save",
        "assembly_election_apply", "assembly_invite", "assembly_meeting_cancel", "assembly_meeting_close",
        "assembly_meeting_delete", "assembly_meeting_tell", "assembly_meeting_unopen",
        "assembly_minutes_send", "assembly_minutes_sign",
        "assembly_minutes_website", "assembly_motion_delete", "assembly_motion_save", "assembly_office_delete",
        "assembly_office_save", "assembly_settings_update", "assembly_term_delete", "assembly_term_end",
        "assembly_term_save"}
    from app.commands import REGISTRY

    assert set(changes) | keeps == {c.name for c in REGISTRY.values()
                                    if c.tags[0] == "assembly" and c.method != "GET"}
    for what, change in changes.items():
        sign()
        ok(change())
        assert ok(a.get(url))["chair_signed"] is None, what
    # an attachment is not in the minutes: the signature stays
    ok(a.post(f"{url}/close"))
    sign()
    from app.pettycash.demo import sample_receipt

    assert ok(a.post(f"{API}/assembly/attachments", json={"meeting_id": mid, "file": sample_receipt("en"),
                                                            "name": "x.pdf"}))["chair_signed"]
    # a refused change changes nothing
    assert code(a.post(f"{API}/assembly/items/{ids['Chair']}/vote", json={"yes": 1})) == "asm_use_election"
    assert ok(a.get(url))["chair_signed"]


def test_letters_and_minutes_carry_the_letterhead_and_speak_the_members_language(club):
    """Letters: the DIN 5008 window with the guardian at the minor's address, each in the member's own language and
    the club's address form; the minutes have the footer and no address."""
    a = club.a
    ok(a.patch(f"{API}/club/letterhead", json={"sender": "Sportweg 1\n50667 Köln", "window": "b",
                                                 "footer": ["Vorstand: Erika Muster"]}))
    ok(a.patch(f"{API}/club/texts", json={"address": "du"}))
    ok(a.post(f"{API}/assembly/bodies", json=body_in(club.general, minors="guardians_vote", proxies=True,
                                                     invite_forms=["post"])))
    ok(a.patch(f"{API}/members/{club.ben}", json={"language": "de", "street": "Feldweg 2", "postcode": "50668",
                                                    "city": "Köln"}))
    ok(a.patch(f"{API}/members/{club.ann}", json={"language": "en"}))
    ok(a.patch(f"{API}/members/{club.kid}", json={"language": "de", "street": "Waldweg 3"}))
    mid = club.meeting()["id"]
    ok(a.post(f"{API}/assembly/meetings/{mid}/invite", json={}))
    letters = a.get(f"{API}/assembly/meetings/{mid}/letters", headers={"Accept-Language": "de"})
    pages = [p.extract_text() for p in PdfReader(io.BytesIO(letters.content)).pages]
    ann, ben, kai = (next(p for p in pages if n in p) for n in ("Ann Adult", "Ben Bauer", "Gina Kind"))
    assert "you are invited" in ann and "du bist herzlich" in ben and "Feldweg 2\n50668 Köln" in ben
    assert "bist du herzlich" in kai and "Gina Kind\nWaldweg 3" in kai and "von Kai Kind" in kai
    for page in pages:
        assert "Vorstand: Erika Muster" in page and "Sportweg 1 · 50667 Köln" in page  # footer, return address
    ok(a.post(f"{API}/assembly/meetings/{mid}/open"))
    draft = pdf_text(a.get(f"{API}/assembly/meetings/{mid}/minutes.pdf", headers={"Accept-Language": "de"}).content)
    assert "Vorstand: Erika Muster" in draft and "ENTWURF" in draft and "Seite 1 von" in draft


def test_invitation_mail_names_the_documents_that_go_along_or_are_too_large(club, monkeypatch):
    from app.assembly import papers
    from app.pettycash.demo import sample_receipt

    a = club.a
    club.mail_on()
    ok(a.patch(f"{API}/club/texts", json={"address": "sie"}))

    def body_of(meeting):
        FakeSmtp.sent = []
        ok(a.post(f"{API}/assembly/meetings/{meeting}/invite", json={}))
        assert worker.wait(10)
        mail = next(x for x in FakeSmtp.sent if x["To"].addresses[0].addr_spec == "cem@example.org")
        return mail.get_body(("plain",)).get_content(), [p.get_filename() for p in mail.iter_attachments()]

    text, files = body_of(club.meeting()["id"])
    assert "Unterlagen" not in text and len(files) == 1  # nothing attached to the agenda, nothing promised
    mid = club.meeting()["id"]
    for name in ("budget.pdf", "plan.pdf"):
        m = ok(a.post(f"{API}/assembly/attachments", json={"meeting_id": mid, "file": sample_receipt("en"),
                                                             "name": name}))
    monkeypatch.setattr(papers, "MAIL_FILES_LIMIT", m["attachments"][0]["size"] + 10)  # room for one
    text, files = body_of(mid)
    assert "dazu die Unterlagen" in text and "beim Verein erhältlich: plan.pdf" in text
    assert len(files) == 2 and "budget.pdf" in files


def test_texts_with_formatting_and_pictures_in_mail_letter_and_minutes(club):
    """Note, agenda, motions and minutes are Markdown; a picture is an attachment of the meeting."""
    a = club.a
    club.mail_on()
    mid = club.meeting()["id"]
    m = ok(a.post(f"{API}/assembly/attachments", json={"meeting_id": mid, "file": picture(), "name": "hall.png"}))
    m = ok(a.post(f"{API}/assembly/attachments", json={"meeting_id": mid, "file": picture(), "name": "extra.png"}))
    shown_, extra = (x["id"] for x in m["attachments"])
    other = club.meeting()["id"]
    foreign = ok(a.post(f"{API}/assembly/attachments", json={
        "meeting_id": other, "file": picture(), "name": "other.png"}))["attachments"][0]["id"]
    m = ok(a.post(f"{API}/assembly/motions", json={
        "meeting_id": mid, "name": "Cem", "title": "Pitch *A*", "received_on": iso(today()),
        "text": "Because:\n\n1. wet\n2. old"}))
    assert "<ol>" in m["motions"][0]["text_html"]
    m = club.item(mid, "Budget_2027_x", kind="resolution", motion_id=m["motions"][0]["id"],
                  description=f"**Costs**\n\n| What | EUR |\n|---|---|\n| Roof | 900 |\n\n![Hall](picture:{shown_})"
                              f" ![Other](picture:{foreign})")
    item = items(m)["Budget_2027_x"]
    assert f'src="/api/v1/assembly/attachments/{shown_}/file"' in item["description_html"]
    ok(a.post(f"{API}/assembly/meetings", json={**_meeting_in(m), "invite_note": "Bring [the form](https://x.example/f)"}))

    FakeSmtp.sent = []
    ok(a.post(f"{API}/assembly/meetings/{mid}/invite", json={}))
    assert worker.wait(10)
    mail = next(x for x in FakeSmtp.sent if x["To"].addresses[0].addr_spec == "cem@example.org")
    page = mail.get_body(("html",)).get_content()
    plain = mail.get_body(("plain",)).get_content()
    assert "<table" in page and "<ol>" in page and "Budget_2027_x" in page and "Pitch *A*" in page
    assert 'href="https://x.example/f"' in page and page.count("<img") == 1 and "cid:" in page
    assert "**" not in plain and "What | EUR" in plain and "the form (https://x.example/f)" in plain
    names = [p.get_filename() for p in mail.iter_attachments()]
    assert {"extra.jpg"} == {x for x in names if not x.endswith(".pdf")}  # shown inside already
    letter = next(p for p in mail.iter_attachments() if p.get_content_type() == "application/pdf").get_content()
    text = pdf_text(letter)
    assert "Roof" in text and "**" not in text and "the form (https://x.example/f)" in text
    assert sum(len(p.images) for p in PdfReader(io.BytesIO(letter)).pages) == 1

    ok(a.post(f"{API}/assembly/meetings/{mid}/open"))
    m = ok(a.post(f"{API}/assembly/meetings/{mid}/minutes", json={
        "intro": "## Welcome", "end": "*Thanks*", "items": [
            {"id": item["id"], "notes": f"- one\n- two\n\n![Extra](picture:{extra})", "resolution": "**Yes**"}]}))
    assert "<h2>" in m["minutes_intro_html"] and "<em>" in m["minutes_end_html"]
    assert "<ul>" in items(m)["Budget_2027_x"]["notes_html"]
    raw = a.get(f"{API}/assembly/meetings/{mid}/minutes.pdf").content
    text = pdf_text(raw)
    assert "Welcome" in text and "##" not in text and "one" in text and "picture:" not in text
    assert sum(len(p.images) for p in PdfReader(io.BytesIO(raw)).pages) == 1


def test_removing_a_picture_of_the_minutes_takes_the_signature_back(club):
    a = club.a
    mid = club.meeting(day=today())["id"]
    item = items(club.item(mid, "Report"))["Report"]["id"]
    ids = []
    for name in ("a.png", "b.png"):
        m = ok(a.post(f"{API}/assembly/attachments", json={"meeting_id": mid, "file": picture(), "name": name}))
        ids = [x["id"] for x in m["attachments"]]
    ok(a.post(f"{API}/assembly/meetings/{mid}/open"))
    ok(a.post(f"{API}/assembly/meetings/{mid}/minutes", json={"items": [
        {"id": item, "notes": f"![A](picture:{ids[0]})"}]}))
    ok(a.post(f"{API}/assembly/meetings/{mid}/close"))
    ok(a.post(f"{API}/assembly/meetings/{mid}/sign", json={"role": "chair", "name": "Ann", "signature": SIGNED}))
    assert ok(a.delete(f"{API}/assembly/attachments/{ids[1]}"))["chair_signed"]
    assert ok(a.delete(f"{API}/assembly/attachments/{ids[0]}"))["chair_signed"] is None
