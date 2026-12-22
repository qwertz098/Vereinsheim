"""Work hours (module "workhours", decisions 2026-12-21): the pure rules (what a member owes by age, fee category,
fee exemption, exemptions and the months of membership; families together with their cap; the amount), shifts with
places and waiting lists (overbooked by the board, fewer places, moving up), the helper link (family only, waiting
list, cancelling in time, reporting hours, its limit of changes), confirming shifts by the lead through the helper and
the coach link (booked once), the year's balances and closing it (once, after the year, only with the balances seen,
further claims for the payers, nothing booked into a closed year, opening again only while no run charged them),
archiving and deleting a member, statements and files. Rights, module switch, CSRF and "no 500" for every command
come from test_registry.py."""

from datetime import date, datetime, time, timedelta
from io import BytesIO

import pytest
from openpyxl import load_workbook
from pypdf import PdfReader
from sqlalchemy import select

from app import db
from app.auth import THROTTLE
from app.dates import today
from app.payments.models import FeeClaim
from app.workhours import rules
from app.workhours.messages import MESSAGES

from .conftest import delete_member
from .test_roles import _account

API = "/api/v1"
LAST = date.today().year - 1  # the club's today needs the settings, read per test


def ok(r, status: int = 200) -> dict:
    assert r.status_code == status, r.text
    return r.json()


def code(r) -> str:
    assert r.status_code >= 400, r.text
    return r.json()["code"]


@pytest.fixture
def admin(admin):
    ok(admin.patch(f"{API}/club/modules", json={"workhours": True}))
    return admin


def member(admin, first: str, last: str = "Helfer", **kw) -> int:
    body = {"first_name": first, "last_name": last, "joined_on": "2015-01-01", "birth_date": "1980-05-05", **kw}
    return ok(admin.post(f"{API}/members", json=body))["id"]


def iso(d: date) -> str:
    return d.isoformat()


# --- rules ------------------------------------------------------------------------------------------------------------

def person(pid: int, **kw) -> rules.Person:
    return rules.Person(id=pid, name=str(pid), **({"birth_date": date(1980, 1, 1),
                                                  "periods": ((date(2010, 1, 1), None),)} | kw))


def test_obligation_by_age_category_exemption_and_months():
    r = rules.Rules(minutes=600, age_from=18, age_to=65, category_minutes={7: 0, 8: 300})
    assert rules.obligation(person(1), 2026, r) == rules.Owed(600, "full", 12)
    # the age reached in the year counts: whoever turns 18 in 2026 owes the whole year, a 17-year-old nothing
    assert rules.obligation(person(2, birth_date=date(2008, 12, 31)), 2026, r).minutes == 600
    assert rules.obligation(person(3, birth_date=date(2009, 1, 1)), 2026, r).why == "age"
    assert rules.obligation(person(4, birth_date=date(1960, 6, 1)), 2026, r).why == "age"  # 66
    assert rules.obligation(person(5, birth_date=None), 2026, r).minutes == 600  # unknown age: within the range
    assert rules.obligation(person(6, category_id=7), 2026, r).why == "category"
    assert rules.obligation(person(7, category_id=8), 2026, r).minutes == 300
    assert rules.obligation(person(8, fee_exempt=True), 2026, r).why == "fee_exempt"
    assert rules.obligation(person(9, fee_exempt=True, exemption=120), 2026, r) == rules.Owed(120, "set", 12)
    assert rules.obligation(person(10, exemption=0), 2026, r).minutes == 0
    # joining on 31 October: November and December and the begun October, 3 of 12 months, rounded down
    joined = person(11, periods=((date(2026, 10, 31), None),))
    assert rules.obligation(joined, 2026, r) == rules.Owed(150, "prorated", 3)
    assert rules.obligation(joined, 2026, rules.Rules(prorate=False)).minutes == 600
    # left on 1 January: one month; a member of the year before only: nothing
    assert rules.obligation(person(12, periods=((date(2010, 1, 1), date(2026, 1, 1)),)), 2026, r).minutes == 50
    assert rules.obligation(person(13, periods=((date(2010, 1, 1), date(2025, 12, 31)),)), 2026, r).why == "none"
    # left and joined again within the year: each month once
    twice = person(14, periods=((date(2020, 1, 1), date(2026, 3, 15)), (date(2026, 3, 20), None)))
    assert rules.obligation(twice, 2026, r).months == 12


def test_families_do_their_hours_together_with_a_cap():
    r = rules.Rules(minutes=600, age_from=18, family_cap=900)
    mum, dad = person(1, family_id=5), person(2, family_id=5)
    kid = person(3, family_id=5, birth_date=date(2015, 1, 1))
    alone = person(4)
    accounts = {a.key: a for a in rules.balances([mum, dad, kid, alone], {3: 240, 4: 700}, 2026, r, 1500,
                                                 {5: None})}
    fam = accounts["f5"]
    assert (fam.owed, fam.done, fam.missing, fam.capped) == (900, 240, 660, True)  # the child's hours count
    assert fam.amount == 16500 and fam.payer_id == 1  # no payer set: who owes most, the lowest id
    assert accounts["m4"].missing == 0 and accounts["m4"].amount == 0  # more hours carry nothing over
    apart = {a.key for a in rules.balances([mum, dad, kid], {}, 2026, rules.Rules(family=False), 1500)}
    assert apart == {"m1", "m2"}  # the child owes nothing and did nothing: no account
    assert rules.balances([mum, dad], {}, 2026, r, 1500, {5: 2})[0].payer_id == 2


def test_amount_is_rounded_half_up():
    assert rules.amount_for(1, 1500) == 25
    assert rules.amount_for(1, 1000) == 17  # 16.67
    assert rules.amount_for(3, 1010) == 51  # 50.5
    assert rules.amount_for(0, 1500) == 0


# --- shifts and waiting lists ---------------------------------------------------------------------------------------

def fest(admin, days: int = 30, needed: int = 2, **kw) -> dict:
    day = iso(today() + timedelta(days=days))
    return ok(admin.post(f"{API}/workhours/tasks", json={
        "name": "Sommerfest", "day": day, "slots": [{"label": "Grill", "start_time": "12:00", "end_time": "15:30",
                                                     "needed": needed}], **kw}))


def test_full_shifts_fill_the_waiting_list_and_move_people_up(admin):
    task = fest(admin)
    slot = task["slots"][0]
    assert slot["minutes"] == 210
    a, b, c, d = (member(admin, n) for n in ("Anna", "Ben", "Cem", "Dora"))
    for mid in (a, b, c):
        slot = ok(admin.post(f"{API}/workhours/slots/{slot['id']}/signups", json={"member_id": mid}))
    assert (slot["signed"], slot["waiting"]) == (2, 1)
    assert code(admin.post(f"{API}/workhours/slots/{slot['id']}/signups", json={"member_id": a})) == \
        "wh_signed_already"
    # the board may overbook on purpose
    slot = ok(admin.post(f"{API}/workhours/slots/{slot['id']}/signups", json={"member_id": d, "over": True}))
    assert (slot["signed"], slot["waiting"]) == (3, 1)
    # fewer places keep everybody (overbooked); more places move the waiting one up
    slot = ok(admin.patch(f"{API}/workhours/slots/{slot['id']}", json={"needed": 1}))
    assert (slot["signed"], slot["waiting"]) == (3, 1)
    slot = ok(admin.patch(f"{API}/workhours/slots/{slot['id']}", json={"needed": 4}))
    assert (slot["signed"], slot["waiting"]) == (4, 0)
    # someone signed leaves: with places left nobody waits
    first = next(x for x in slot["signups"] if x["member_id"] == a)
    slot = ok(admin.delete(f"{API}/workhours/signups/{first['id']}"))
    assert (slot["signed"], slot["waiting"]) == (3, 0)
    # times change: the time counted follows unless set
    slot = ok(admin.patch(f"{API}/workhours/slots/{slot['id']}", json={"start_time": "22:00", "end_time": "02:00"}))
    assert slot["minutes"] == 240  # over midnight
    assert code(admin.patch(f"{API}/workhours/slots/{slot['id']}",
                            json={"day": iso(today() + timedelta(days=31))})) == "wh_slot_outside"


def test_leaving_the_list_moves_the_first_waiting_up(admin):
    slot = fest(admin, needed=1)["slots"][0]
    a, b, c = (member(admin, n) for n in ("Anna", "Ben", "Cem"))
    for mid in (a, b, c):
        slot = ok(admin.post(f"{API}/workhours/slots/{slot['id']}/signups", json={"member_id": mid}))
    first = next(x for x in slot["signups"] if x["member_id"] == a)
    slot = ok(admin.delete(f"{API}/workhours/signups/{first['id']}"))
    state = {x["member_id"]: x["state"] for x in slot["signups"]}
    assert state == {b: "signed", c: "waiting"}


def test_archived_and_former_members_get_no_shifts(admin):
    slot = fest(admin)["slots"][0]
    gone = member(admin, "Gone", left_on=iso(today() - timedelta(days=10)), notice_on=iso(today() - timedelta(days=90)))
    assert code(admin.post(f"{API}/workhours/slots/{slot['id']}/signups", json={"member_id": gone})) == \
        "wh_not_member"


# --- the helper link ------------------------------------------------------------------------------------------------

def link(admin, mid: int) -> str:
    return ok(admin.post(f"{API}/workhours/links", json={"member_ids": [mid]}))["items"][0]["path"].split("#")[1]


def test_helper_link_signs_up_the_family_and_cancels_in_time(admin, client):
    mum = member(admin, "Mama", "Fam")
    kid = member(admin, "Kind", "Fam", birth_date="2014-02-02")
    other = member(admin, "Fremd")
    ok(admin.post(f"{API}/families", json={"name": "Fam", "member_ids": [mum, kid], "payer_member_id": mum}))
    token = link(admin, mum)
    slot = fest(admin, needed=1)["slots"][0]
    page = ok(client.post(f"{API}/public/helper/page", json={"token": token}))
    assert page["first_name"] == "Mama" and {p["id"] for p in page["people"]} == {mum, kid}
    assert page["tasks"][0]["slots"][0]["id"] == slot["id"]
    assert code(client.post(f"{API}/public/helper/signup", json={"token": token, "slot_id": slot["id"],
                                                                "member_id": other})) == "wh_not_family"
    page = ok(client.post(f"{API}/public/helper/signup", json={"token": token, "slot_id": slot["id"],
                                                              "member_id": mum}))
    page = ok(client.post(f"{API}/public/helper/signup", json={"token": token, "slot_id": slot["id"],
                                                              "member_id": kid}))
    states = {s["member_id"]: s["state"] for s in page["signups"]}
    assert states == {mum: "signed", kid: "waiting"}  # the shift had one place
    signup = next(s for s in page["signups"] if s["member_id"] == mum)
    assert signup["cancellable"]
    page = ok(client.post(f"{API}/public/helper/cancel", json={"token": token, "signup_id": signup["id"]}))
    assert {s["member_id"]: s["state"] for s in page["signups"]} == {kid: "signed"}
    # a shift tomorrow at midnight: within the 24 hours, cancelling goes through the club
    soon = ok(admin.post(f"{API}/workhours/slots", json={"task_id": slot["task_id"], "start_time": "00:00",
                                                        "end_time": "02:00", "day": iso(today() + timedelta(days=30))}))
    early = ok(admin.post(f"{API}/workhours/tasks", json={"name": "Aufbau", "day": iso(today() + timedelta(days=1)),
                                                         "slots": [{"start_time": "00:00", "end_time": "04:00"}]}))
    page = ok(client.post(f"{API}/public/helper/signup", json={"token": token, "slot_id": early["slots"][0]["id"],
                                                              "member_id": mum}))
    late = next(s for s in page["signups"] if s["slot_id"] == early["slots"][0]["id"])
    assert not late["cancellable"]
    assert code(client.post(f"{API}/public/helper/cancel", json={"token": token, "signup_id": late["id"]})) == \
        "wh_cancel_late"
    assert soon["needed"] == 1
    # a closed task takes no sign-ups through links; the board still adds people
    ok(admin.patch(f"{API}/workhours/tasks/{slot['task_id']}", json={"open": False}))
    assert code(client.post(f"{API}/public/helper/signup", json={"token": token, "slot_id": soon["id"],
                                                                "member_id": mum})) == "wh_shift_closed"
    # a new link stops the old one
    link(admin, mum)
    assert code(client.post(f"{API}/public/helper/page", json={"token": token})) == "link_invalid"


@pytest.fixture
def noon(monkeypatch):
    """The club's clock at noon: at 23:59 no shift of today could begin later (the tests failed in that minute)."""
    moment = datetime.combine(today(), time(12))
    monkeypatch.setattr("app.dates.wall_clock", lambda: moment)
    monkeypatch.setattr("app.workhours.core.wall_clock", lambda: moment)


def test_shifts_that_began_take_no_sign_ups(admin, client, noon):
    mum = member(admin, "Mama")
    token = link(admin, mum)
    now = ok(admin.post(f"{API}/workhours/tasks", json={"name": "Jetzt", "day": iso(today()),
                                                       "slots": [{"start_time": "00:00", "end_time": "23:59"}]}))
    assert code(client.post(f"{API}/public/helper/signup", json={"token": token, "slot_id": now["slots"][0]["id"],
                                                                "member_id": mum})) == "wh_shift_begun"
    # it is not offered on the page either; one later today is
    assert ok(client.post(f"{API}/public/helper/page", json={"token": token}))["tasks"] == []
    later = ok(admin.post(f"{API}/workhours/slots", json={"task_id": now["id"], "start_time": "23:59",
                                                         "end_time": "02:00"}))
    page = ok(client.post(f"{API}/public/helper/page", json={"token": token}))
    assert [s["id"] for t in page["tasks"] for s in t["slots"]] == [later["id"]]


def test_a_shift_later_today_is_not_confirmed_yet(admin, client, noon):
    lead = member(admin, "Leitung")
    token = link(admin, lead)
    task = ok(admin.post(f"{API}/workhours/tasks", json={
        "name": "Heute", "day": iso(today()), "lead_member_id": lead,
        "slots": [{"start_time": "00:00", "end_time": "01:00"}, {"start_time": "23:59", "end_time": "02:00"}]}))
    begun, later = task["slots"]
    assert (begun["begun"], later["begun"]) == (True, False)
    ok(admin.post(f"{API}/workhours/slots/{later['id']}/signups", json={"member_id": lead}))
    page = ok(client.post(f"{API}/public/helper/page", json={"token": token}))
    assert [x["slot"]["id"] for x in page["leads"]] == [begun["id"]]
    sid = str(page["signups"][0]["id"])
    assert code(admin.post(f"{API}/workhours/slots/{later['id']}/confirm", json={"outcomes": {sid: "done"}})) == \
        "wh_shift_ahead"


def test_the_helper_page_answers_in_the_clubs_address_form(admin, client):
    mum, other = member(admin, "Mama"), member(admin, "Fremd")
    body = {"token": link(admin, mum), "slot_id": fest(admin)["slots"][0]["id"], "member_id": other}
    for form, text in (("sie", "Nur für Sie selbst oder Ihre Familie."),
                       ("du", "Nur für dich selbst oder deine Familie.")):
        ok(admin.patch(f"{API}/club/texts", json={"address": form}))
        r = client.post(f"{API}/public/helper/signup", json=body, headers={"Accept-Language": "de"})
        assert r.json()["detail"] == text


def test_helper_link_counts_its_changes(admin, client):
    mum = member(admin, "Viel")
    token = link(admin, mum)
    task = ok(admin.post(f"{API}/workhours/tasks", json={
        "name": "Lang", "day": iso(today() + timedelta(days=50)),
        "slots": [{"start_time": f"{h:02d}:00", "end_time": f"{h:02d}:30"} for h in range(20)]}))
    THROTTLE.clear()
    answers = []
    for i in range(32):
        slot = task["slots"][i % 20]
        r = client.post(f"{API}/public/helper/signup", json={"token": token, "slot_id": slot["id"], "member_id": mum})
        if r.status_code == 200:
            signup = next(s for s in r.json()["signups"] if s["slot_id"] == slot["id"])
            r = client.post(f"{API}/public/helper/cancel", json={"token": token, "signup_id": signup["id"]})
        answers.append(r.status_code)
    assert 429 in answers and answers.count(200) == 15  # 30 changes: 15 sign-ups and 15 cancellations
    # reading goes on; another member's link is not affected
    ok(client.post(f"{API}/public/helper/page", json={"token": token}))
    other_id = member(admin, "Andere")
    other = link(admin, other_id)
    ok(client.post(f"{API}/public/helper/signup", json={"token": other, "slot_id": task["slots"][0]["id"],
                                                       "member_id": other_id}))


def test_reported_hours_count_once_confirmed(admin, client):
    mum = member(admin, "Melde")
    token = link(admin, mum)
    day = iso(today() - timedelta(days=2))
    page = ok(client.post(f"{API}/public/helper/report", json={"token": token, "member_id": mum, "day": day,
                                                              "minutes": 90, "note": "Trikots gewaschen"}))
    mine = next(y for y in page["years"] if y["year"] == int(day[:4]))
    assert mine["proposed"] == 90 and mine["accounts"][0]["done"] == 0
    booking = ok(admin.get(f"{API}/workhours/bookings", params={"year": int(day[:4]), "state": "proposed"}))
    assert booking["total"] == 0
    bid = booking["items"][0]["id"]
    ok(admin.post(f"{API}/workhours/bookings/{bid}/confirm"))
    assert code(admin.post(f"{API}/workhours/bookings/{bid}/confirm")) == "wh_not_proposed"
    page = ok(client.post(f"{API}/public/helper/page", json={"token": token}))
    mine = next(y for y in page["years"] if y["year"] == int(day[:4]))
    assert mine["proposed"] == 0 and mine["accounts"][0]["done"] == 90
    assert code(client.post(f"{API}/public/helper/report", json={
        "token": token, "member_id": mum, "day": iso(today() + timedelta(days=1)), "minutes": 30,
        "note": "x"})) == "wh_report_day"
    ok(admin.patch(f"{API}/workhours/settings", json={"report_hours": False}))
    assert code(client.post(f"{API}/public/helper/report", json={"token": token, "member_id": mum, "day": day,
                                                                "minutes": 30, "note": "x"})) == "wh_report_off"


def test_the_lead_confirms_a_shift_once_through_the_helper_and_the_coach_link(admin, client):
    lead = member(admin, "Leiterin")
    grp = ok(admin.post(f"{API}/groups", json={"name": "Turnen"}))["id"]
    coach = member(admin, "Coach", groups=[{"group_id": grp, "role": "coach", "since": "2020-01-01"}])
    a, b = member(admin, "Anna"), member(admin, "Ben")
    day = iso(today() - timedelta(days=1))
    task = ok(admin.post(f"{API}/workhours/tasks", json={
        "name": "Arbeitseinsatz", "day": day, "lead_member_id": lead,
        "slots": [{"start_time": "09:00", "end_time": "12:00", "needed": 2},
                  {"start_time": "12:00", "end_time": "13:00", "needed": 1, "lead_member_id": coach}]}))
    first, second = task["slots"]
    for mid in (a, b):
        ok(admin.post(f"{API}/workhours/slots/{first['id']}/signups", json={"member_id": mid}))
    ok(admin.post(f"{API}/workhours/slots/{second['id']}/signups", json={"member_id": a}))
    token = link(admin, lead)
    page = ok(client.post(f"{API}/public/helper/page", json={"token": token}))
    assert [x["slot"]["id"] for x in page["leads"]] == [first["id"]]  # the second has a lead of its own
    rows = {x["member_id"]: x["id"] for x in page["leads"][0]["slot"]["signups"]}
    outcomes = {str(rows[a]): "done", str(rows[b]): "absent"}
    for _ in range(2):  # twice: booked once
        ok(client.post(f"{API}/public/helper/confirm", json={"token": token, "slot_id": first["id"],
                                                            "outcomes": outcomes}))
    hours = ok(admin.get(f"{API}/workhours/bookings", params={"year": int(day[:4])}))["items"]
    assert [(h["member_id"], h["minutes"], h["from_shift"]) for h in hours] == [(a, 180, True)]
    assert code(admin.delete(f"{API}/workhours/bookings/{hours[0]['id']}")) == "wh_from_shift"
    assert code(client.post(f"{API}/public/helper/confirm", json={"token": token, "slot_id": second["id"],
                                                                 "outcomes": {"1": "done"}})) == "wh_not_lead"
    # taking the outcome back takes the hours back
    ok(client.post(f"{API}/public/helper/confirm", json={"token": token, "slot_id": first["id"],
                                                        "outcomes": {str(rows[a]): ""}}))
    assert ok(admin.get(f"{API}/workhours/bookings", params={"year": int(day[:4])}))["items"] == []
    # the coach confirms their own shift through the coach link
    coach_token = ok(admin.post(f"{API}/coaches", json={"member_id": coach}))["path"].split("#")[1]
    start = ok(client.post(f"{API}/public/coach/start", json={"token": coach_token}))
    assert start["workhours"]
    shifts = ok(client.post(f"{API}/public/coach/workhours/page", json={"token": coach_token}))["leads"]
    row = shifts[0]["slot"]["signups"][0]["id"]
    ok(client.post(f"{API}/public/coach/workhours/confirm", json={"token": coach_token, "slot_id": second["id"],
                                                                 "outcomes": {str(row): "done"}}))
    hours = ok(admin.get(f"{API}/workhours/bookings", params={"year": int(day[:4]), "member_id": a}))
    assert hours["total"] == 60
    # a shift ahead is confirmed afterwards
    ahead = fest(admin)["slots"][0]
    ok(admin.post(f"{API}/workhours/slots/{ahead['id']}/signups", json={"member_id": a}))
    sid = ok(admin.get(f"{API}/workhours/tasks/{ahead['task_id']}"))["slots"][0]["signups"][0]["id"]
    assert code(admin.post(f"{API}/workhours/slots/{ahead['id']}/confirm", json={"outcomes": {str(sid): "done"}})) \
        == "wh_shift_ahead"


# --- the year ---------------------------------------------------------------------------------------------------------

def test_closing_a_year_makes_further_claims_once(admin):
    ok(admin.patch(f"{API}/workhours/settings", json={"minutes": 600, "rate": 1500, "family": True}))
    mum = member(admin, "Mama", "Jahr")
    dad = member(admin, "Papa", "Jahr")
    alone = member(admin, "Allein", "Jahr")
    busy = member(admin, "Fleißig", "Jahr")
    exempt = member(admin, "Krank", "Jahr")
    ok(admin.post(f"{API}/families", json={"name": "Jahr", "member_ids": [mum, dad], "payer_member_id": dad}))
    ok(admin.put(f"{API}/workhours/exemptions", json={"member_id": exempt, "year": LAST, "minutes": 0,
                                                     "reason": "krank"}))
    # hours on 31 December count for that year, on 1 January for the next
    ok(admin.post(f"{API}/workhours/bookings", json={"member_id": mum, "day": f"{LAST}-12-31", "minutes": 300}))
    ok(admin.post(f"{API}/workhours/bookings", json={"member_id": busy, "day": f"{LAST}-06-01", "minutes": 700}))
    if date(LAST + 1, 1, 1) <= today():
        ok(admin.post(f"{API}/workhours/bookings", json={"member_id": alone, "day": f"{LAST + 1}-01-01",
                                                        "minutes": 600}))
    b = ok(admin.get(f"{API}/workhours/balances", params={"year": LAST}))
    by = {a["name"]: a for a in b["accounts"]}
    assert (by["Jahr"]["owed"], by["Jahr"]["done"], by["Jahr"]["amount"]) == (1200, 300, 22500)
    assert by["Jahr"]["payer_id"] == dad
    assert by["Allein Jahr"]["missing"] == 600 and by["Fleißig Jahr"]["missing"] == 0
    assert "Krank Jahr" not in by
    # the year that runs is not closed; a stale check is refused
    assert code(admin.post(f"{API}/workhours/close", json={"year": today().year, "check": "x"})) == "wh_year_running"
    ok(admin.post(f"{API}/workhours/bookings", json={"member_id": alone, "day": f"{LAST}-03-03", "minutes": 60}))
    assert code(admin.post(f"{API}/workhours/close", json={"year": LAST, "check": b["check"]})) == \
        "wh_balances_changed"
    b = ok(admin.get(f"{API}/workhours/balances", params={"year": LAST}))
    # the fees module off: no claims can be made
    ok(admin.patch(f"{API}/club/modules", json={"fees": False}))
    assert code(admin.post(f"{API}/workhours/close", json={"year": LAST, "check": b["check"]})) == "wh_need_fees"
    ok(admin.patch(f"{API}/club/modules", json={"fees": True}))
    done = ok(admin.post(f"{API}/workhours/close", json={"year": LAST, "check": b["check"]}))
    assert done["claims"] == 2 and done["total"] == 22500 + 13500
    assert code(admin.post(f"{API}/workhours/close", json={"year": LAST, "check": b["check"]})) == "wh_year_closed"
    claims = ok(admin.get(f"{API}/payments/further"))["items"]
    assert sorted((c["member_id"], c["amount_cents"]) for c in claims) == sorted([(dad, 22500), (alone, 13500)])
    assert all(c["kind"] == "charge" and str(LAST) in c["note"] for c in claims)
    # nothing is booked into or out of a closed year
    assert code(admin.post(f"{API}/workhours/bookings", json={"member_id": mum, "day": f"{LAST}-05-05",
                                                             "minutes": 60})) == "wh_year_closed"
    assert code(admin.put(f"{API}/workhours/exemptions", json={"member_id": mum, "year": LAST, "minutes": 0})) == \
        "wh_year_closed"
    closed = ok(admin.get(f"{API}/workhours/balances", params={"year": LAST}))
    assert closed["closed"] and closed["total"] == 36000 and all(a["charged"] for a in closed["accounts"]
                                                                  if a["amount"])
    # statements and the file of a closed year
    pdf = admin.get(f"{API}/workhours/statement", params={"year": LAST, "member_id": dad})
    text = "".join(p.extract_text() for p in PdfReader(BytesIO(pdf.content)).pages)
    assert "Jahr" in text and "225" in text
    sheet = load_workbook(BytesIO(admin.get(f"{API}/workhours/export", params={"year": LAST}).content))
    assert sheet.sheetnames[0] in ("Accounts", "Konten")
    # opened again: the claims go; once a fee run charged one, the year stays closed
    ok(admin.post(f"{API}/workhours/reopen", json={"year": LAST}))
    assert ok(admin.get(f"{API}/payments/further"))["items"] == []
    b = ok(admin.get(f"{API}/workhours/balances", params={"year": LAST}))
    ok(admin.post(f"{API}/workhours/close", json={"year": LAST, "check": b["check"]}))
    with db.session(write=True) as s:
        from app.models import FeeRun

        run = FeeRun(period_start=f"{LAST + 1}-01-01", period_end=f"{LAST + 1}-06-30", status="final", currency="EUR")
        s.add(run)
        s.flush()
        for c in s.scalars(select(FeeClaim)):
            c.run_id = run.id
    assert code(admin.post(f"{API}/workhours/reopen", json={"year": LAST})) == "wh_claims_charged"


def test_a_closed_year_keeps_hours_its_confirmations_cannot_change(admin, client):
    lead = member(admin, "Lead")
    a = member(admin, "Anna")
    task = ok(admin.post(f"{API}/workhours/tasks", json={
        "name": "Silvester", "day": f"{LAST}-12-31", "slots": [{"start_time": "20:00", "end_time": "01:00"}],
        "lead_member_id": lead}))
    slot = ok(admin.post(f"{API}/workhours/slots/{task['slots'][0]['id']}/signups", json={"member_id": a}))
    sid = slot["signups"][0]["id"]
    slot = ok(admin.post(f"{API}/workhours/slots/{slot['id']}/confirm", json={"outcomes": {str(sid): "done"}}))
    hours = ok(admin.get(f"{API}/workhours/bookings", params={"year": LAST}))
    assert hours["total"] == 300  # over midnight, counted in the year of the shift's day
    b = ok(admin.get(f"{API}/workhours/balances", params={"year": LAST}))
    ok(admin.post(f"{API}/workhours/close", json={"year": LAST, "check": b["check"]}))
    assert code(admin.post(f"{API}/workhours/slots/{slot['id']}/confirm", json={"outcomes": {str(sid): ""}})) == \
        "wh_year_closed"


def test_archiving_and_deleting_a_member(admin, client):
    gone = member(admin, "Weg", left_on=iso(today() - timedelta(days=5)), notice_on=iso(today() - timedelta(days=60)))
    other = member(admin, "Bleibt")
    slot = fest(admin)["slots"][0]
    ok(admin.post(f"{API}/workhours/slots/{slot['id']}/signups", json={"member_id": other}))
    ok(admin.post(f"{API}/workhours/bookings", json={"member_id": other, "day": f"{LAST}-04-04", "minutes": 120}))
    ok(admin.post(f"{API}/workhours/bookings", json={"member_id": gone, "day": f"{LAST}-04-04", "minutes": 60}))
    # the shift was taken before the member left (made by the board directly in the database)
    with db.session(write=True) as s:
        from app.workhours.models import WhSignup

        s.add(WhSignup(slot_id=slot["id"], member_id=gone, state="signed"))
    ok(admin.post(f"{API}/members/{gone}/archive"))
    signups = ok(admin.get(f"{API}/workhours/tasks/{slot['task_id']}"))["slots"][0]["signups"]
    assert [x["member_id"] for x in signups] == [other]
    assert all(x["member_id"] != gone for x in ok(admin.get(f"{API}/workhours/bookings",
                                                            params={"year": LAST}))["items"])
    # deleting for good: the member's hours go; a closed year keeps its account without the name (a further claim
    # still waiting for a fee run holds the deletion back: the payments' rule)
    token = link(admin, other)
    ok(admin.put(f"{API}/workhours/exemptions", json={"member_id": other, "year": LAST, "minutes": 0}))
    b = ok(admin.get(f"{API}/workhours/balances", params={"year": LAST}))
    ok(admin.post(f"{API}/workhours/close", json={"year": LAST, "check": b["check"]}))
    assert delete_member(admin, other).status_code == 200
    closed = ok(admin.get(f"{API}/workhours/balances", params={"year": LAST}))
    assert [a["name"] for a in closed["accounts"]] == [""]
    assert code(client.post(f"{API}/public/helper/page", json={"token": token})) == "link_invalid"


def test_module_off_refuses_and_the_task_pdf(admin, client):
    task = fest(admin)
    pdf = admin.get(f"{API}/workhours/tasks/{task['id']}/pdf")
    assert pdf.status_code == 200 and "Grill" in PdfReader(BytesIO(pdf.content)).pages[0].extract_text()
    # the statement and the shift list carry the club's letterhead: its footer columns, its footer line, page numbers
    ok(admin.patch(f"{API}/club/letterhead", json={"footer": ["Musterbank"]}))
    member(admin, "Konto")
    for path in (f"tasks/{task['id']}/pdf", f"statement?year={today().year}"):
        text = PdfReader(BytesIO(admin.get(f"{API}/workhours/{path}").content)).pages[0].extract_text()
        assert "Musterbank" in text and "· work hours" in text and "Page 1 of" in text, path
    token = link(admin, member(admin, "Aus"))
    ok(admin.patch(f"{API}/club/modules", json={"workhours": False}))
    assert code(admin.get(f"{API}/workhours/tasks")) == "module_off"
    assert code(client.post(f"{API}/public/helper/page", json={"token": token})) == "module_off"


def test_membership_role_books_but_does_not_charge(admin):
    _, office = _account(admin, "office", ["members"])
    mid = member(admin, "Büro")
    ok(office.post(f"{API}/workhours/bookings", json={"member_id": mid, "day": f"{LAST}-02-02", "minutes": 60}))
    b = ok(office.get(f"{API}/workhours/balances", params={"year": LAST}))
    assert office.post(f"{API}/workhours/close", json={"year": LAST, "check": b["check"]}).status_code == 403
    _, treasurer = _account(admin, "kasse", ["treasurer"])
    assert treasurer.get(f"{API}/workhours/tasks").status_code == 403


def test_texts_of_the_module_have_both_languages():
    for key, texts in MESSAGES.items():
        assert texts["en"] and texts["de"], key
