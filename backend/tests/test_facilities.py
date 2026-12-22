"""Halls and inventory: the pure rules (parts that overlap, days of recurring bookings, opening hours), conflicts of
parts and trainings through the API, recurring bookings across summer time and school holidays, closures, coaches'
requests and their approval, the calendar feeds, lending with due days and losses, keys with signatures, members who
leave with keys, the archive's hooks, files, the change of the currency, letterhead and address form, and the module
switch."""

import io
import re
from datetime import date, timedelta

import pytest
from pypdf import PdfReader

from app import db, outbox, worker
from app.dates import today
from app.facilities import rules
from app.models import Member

from .conftest import make_client

API = "/api/v1"
PUBLIC = {"X-Vereinsheim-Site": "public"}
SIGNATURE = {"strokes": [[[0.1, 0.5], [0.3, 0.2], [0.5, 0.8], [0.7, 0.3], [0.9, 0.6]]], "ratio": 3}


def ok(r, status=200):
    assert r.status_code == status, r.text
    return r.json()


def code(r) -> str:
    assert r.status_code >= 400, r.text
    return r.json()["code"]


def ahead(days: int) -> str:
    return (today() + timedelta(days=days)).isoformat()


def next_weekday(weekday: int, after: int = 7) -> date:
    d = today() + timedelta(days=after)
    return d + timedelta(days=(weekday - d.weekday()) % 7)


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

def test_parts_overlap_by_what_they_take_up():
    n = rules.Node
    nodes = {1: n(1), 2: n(2, 1), 3: n(3, 1), 4: n(4, 1), 5: n(5, 1, (2, 3)), 9: n(9)}
    assert rules.footprint(1, nodes) == {2, 3, 4}  # the hall is its thirds
    assert rules.footprint(5, nodes) == {2, 3}  # the left two thirds
    assert rules.footprint(9, nodes) == {9}  # a pitch without parts
    assert rules.overlap(1, 2, nodes) and rules.overlap(1, 5, nodes) and rules.overlap(5, 3, nodes)
    assert not rules.overlap(2, 3, nodes) and not rules.overlap(5, 4, nodes) and not rules.overlap(1, 9, nodes)
    assert rules.related(2, nodes) == [1, 2, 5]
    assert rules.root(5, nodes) == 1
    nodes[1] = n(1, hours={"0": [["08:00", "22:00"]]})
    assert rules.hours_of(5, nodes) == {"0": [["08:00", "22:00"]]}  # parts follow the hall


def test_days_of_single_weekly_and_fortnightly_bookings():
    mon = date(2027, 3, 1)
    assert rules.days(mon, mon + timedelta(days=2), "none") == [mon, mon + timedelta(1), mon + timedelta(2)]
    weekly = rules.days(mon, date(2027, 3, 29), "weekly")
    assert weekly == [date(2027, 3, d) for d in (1, 8, 15, 22, 29)]
    assert rules.days(mon, date(2027, 3, 29), "biweekly") == [date(2027, 3, d) for d in (1, 15, 29)]
    # a window that starts between two days keeps the rhythm of the first day
    assert rules.days(mon, date(2027, 3, 29), "biweekly", (date(2027, 3, 10), date(2027, 3, 31))) == \
        [date(2027, 3, 15), date(2027, 3, 29)]
    assert rules.days(mon, date(2027, 3, 29), "weekly", skips=[date(2027, 3, 8)])[:2] == [mon, date(2027, 3, 15)]
    assert rules.days(mon, date(2027, 3, 29), "weekly", (date(2027, 4, 1), date(2027, 4, 30))) == []


def test_times_and_opening_hours():
    assert rules.times_overlap(("18:00", "19:30"), ("19:00", "20:00"))
    assert not rules.times_overlap(("18:00", "19:00"), ("19:00", "20:00"))  # back to back is fine
    assert rules.times_overlap(("22:00", "01:00"), ("23:00", "23:30"))  # a training past midnight
    hours = {"0": [["08:00", "12:00"], ["14:00", "24:00"]]}
    monday, tuesday = date(2027, 3, 1), date(2027, 3, 2)
    assert rules.within_hours(monday, "09:00", "11:00", hours)
    assert not rules.within_hours(monday, "11:00", "15:00", hours)  # across the lunch break
    assert rules.within_hours(monday, "22:00", "23:59", hours)
    assert not rules.within_hours(tuesday, "09:00", "10:00", hours)  # no window on Tuesdays: closed
    assert rules.within_hours(tuesday, "09:00", "10:00", {})  # no hours: always open
    assert rules.valid_hours(hours)
    assert not rules.valid_hours({"7": [["08:00", "09:00"]]})
    assert not rules.valid_hours({"0": [["10:00", "09:00"]]})
    assert not rules.valid_hours({"0": [["08:00", "12:00"], ["11:00", "13:00"]]})


# --- a club ----------------------------------------------------------------------------------------------------------

class Club:
    def __init__(self, admin):
        self.a = admin
        ok(admin.patch(f"{API}/club/modules", json={"facilities": True, "attendance": True}))
        self.u12 = ok(admin.post(f"{API}/groups", json={"name": "U12"}))["id"]
        self.chess = ok(admin.post(f"{API}/groups", json={"name": "Chess"}))["id"]
        self.coach = self.member("Carla", "Coach", self.u12, "coach", email="carla@example.org")
        self.kim = self.member("Kim", "Kid", self.u12, email="kim@example.org")
        self.hall = self.facility(name="Main hall", hours={str(d): [["08:00", "22:00"]] for d in range(7)})
        self.a3 = self.facility(name="Third A", parent_id=self.hall, kind="part")
        self.b3 = self.facility(name="Third B", parent_id=self.hall, kind="part")
        self.c3 = self.facility(name="Third C", parent_id=self.hall, kind="part")
        self.ab = self.facility(name="Thirds A+B", parent_id=self.hall, kind="part", covers=[self.a3, self.b3])
        self.pitch = self.facility(name="Pitch", kind="pitch")

    def member(self, first, last, group=None, role="participant", **kw):
        groups = [{"group_id": group, "role": role, "since": "2020-01-01"}] if group else []
        return ok(self.a.post(f"{API}/members", json={"first_name": first, "last_name": last,
                                                      "joined_on": "2020-01-01", "groups": groups, **kw}))["id"]

    def facility(self, **kw):
        return ok(self.a.post(f"{API}/facilities", json=kw))["id"]

    def book(self, status=200, **kw):
        body = {"title": "Match", "start_time": "18:00", "end_time": "20:00", **kw}
        r = self.a.post(f"{API}/facilities/bookings", json=body)
        return ok(r, status) if status == 200 else code(r)

    def slots(self, facility, first, last=None):
        return ok(self.a.get(f"{API}/facilities/occupancy", params={"facility_id": facility, "first": first,
                                                                    "last": last or first}))["slots"]


@pytest.fixture
def club(admin):
    return Club(admin)


def test_conflicts_between_parts_of_a_hall(club):
    day = ahead(10)
    club.book(facility_id=club.a3, first_day=day)
    club.book(facility_id=club.b3, first_day=day)  # another third at the same time: fine
    club.book(facility_id=club.c3, first_day=day, start_time="20:00", end_time="21:00")  # right after: fine
    assert club.book(409, facility_id=club.hall, first_day=day) == "fac_conflict"  # the whole hall
    assert club.book(409, facility_id=club.ab, first_day=day) == "fac_conflict"  # two thirds take A and B
    check = ok(club.a.post(f"{API}/facilities/bookings/check", json={
        "facility_id": club.ab, "title": "x", "first_day": day, "start_time": "19:00", "end_time": "21:00"}))
    assert check["days"] == 1 and sorted(c["facility_id"] for c in check["conflicts"]) == [club.a3, club.b3]
    club.book(facility_id=club.c3, first_day=day, start_time="10:00", end_time="11:00")
    # agreed on anyway: saved, and the occupancy marks both
    shared = club.book(facility_id=club.hall, first_day=day, title="Shared", allow_conflicts=True)
    mine = next(x for x in club.slots(club.hall, day) if x["booking_id"] == shared["id"])
    assert mine["conflict"] and len(mine["conflict_with"]) == 2  # thirds A and B (C is at 20:00 only)
    slots = club.slots(club.a3, day)
    assert {x["facility_id"] for x in slots} == {club.hall, club.a3}
    shown = ok(club.a.get(f"{API}/facilities/occupancy", params={"facility_id": club.a3, "first": day,
                                                                 "last": day}))["facilities"]
    assert {f["id"] for f in shown} == {club.hall, club.a3, club.ab}  # B and C share nothing with A


def test_trainings_come_from_the_attendance_plan_by_place_or_link(club):
    monday = next_weekday(0)
    sched = ok(club.a.post(f"{API}/attendance/schedules", json={
        "group_id": club.u12, "weekday": 0, "start_time": "17:00", "end_time": "18:30", "place": "main HALL",
        "valid_from": today().isoformat()}))
    slots = club.slots(club.hall, monday.isoformat())
    training = next(x for x in slots if x["kind"] == "training")
    assert training["title"] == "U12" and training["facility_id"] == club.hall and training["occupies"]
    assert club.book(409, facility_id=club.b3, first_day=monday.isoformat(), start_time="18:00") == "fac_conflict"
    rows = ok(club.a.get(f"{API}/facilities/schedules"))["items"]
    assert rows[0]["matched_id"] == club.hall and rows[0]["facility_id"] is None
    # linked to the first third: the other thirds are free, the place text stays for the attendance lists
    ok(club.a.put(f"{API}/facilities/schedules/{sched['id']}", json={"facility_id": club.a3}))
    club.book(facility_id=club.b3, first_day=monday.isoformat(), start_time="18:00")
    assert ok(club.a.get(f"{API}/attendance/schedules"))["items"][0]["place"] == "main HALL"
    # without the link the place text counts again
    ok(club.a.put(f"{API}/facilities/schedules/{sched['id']}", json={"facility_id": None}))
    assert club.book(409, facility_id=club.c3, first_day=monday.isoformat(), start_time="17:00") == "fac_conflict"
    # without the attendance module there are no trainings
    ok(club.a.patch(f"{API}/club/modules", json={"attendance": False}))
    club.book(facility_id=club.c3, first_day=monday.isoformat(), start_time="17:00")
    assert not ok(club.a.get(f"{API}/facilities/schedules"))["attendance"]


def test_schedules_matched_once_by_their_place_text(club):
    for place in ("Pitch", "Somewhere else", ""):
        ok(club.a.post(f"{API}/attendance/schedules", json={
            "group_id": club.chess, "weekday": 2, "start_time": "17:00", "end_time": "18:00", "place": place}))
    assert ok(club.a.post(f"{API}/facilities/schedules/match", json={})) == {"linked": 1, "unmatched": 1}
    assert ok(club.a.post(f"{API}/facilities/schedules/match", json={})) == {"linked": 0, "unmatched": 1}


def test_recurring_booking_over_summer_time_and_school_holidays(club):
    """Weekly on Wednesdays across the change to summer time (Europe/Berlin, 28 March 2027): always 18:00 local
    time, 17:00 UTC before and 16:00 UTC after; the Easter holidays of the club's state close the hall."""
    ok(club.a.post(f"{API}/facilities", json={"id": club.hall, "name": "Main hall", "holiday_closed": True}))
    ok(club.a.patch(f"{API}/facilities/settings", json={"state": "by"}))
    ok(club.a.post(f"{API}/facilities/closures", json={"kind": "holiday", "state": "BY", "label": "Easter",
                                                       "first_day": "2027-03-29", "last_day": "2027-04-09"}))
    ok(club.a.post(f"{API}/facilities/closures", json={"kind": "holiday", "state": "NW", "label": "Other state",
                                                       "first_day": "2027-03-17", "last_day": "2027-03-17"}))
    body = {"facility_id": club.c3, "title": "Renter, Inc.; yoga", "kind": "rental", "first_day": "2027-03-17",
            "last_day": "2027-04-21", "repeat": "weekly", "start_time": "18:00", "end_time": "19:30"}
    check = ok(club.a.post(f"{API}/facilities/bookings/check", json=body))
    assert check["days"] == 4 and check["conflicts"] == []  # 17, 24 March; 14, 21 April (31 March, 7 April closed)
    # without leaving closed days out, they are conflicts
    check = ok(club.a.post(f"{API}/facilities/bookings/check", json={**body, "skip_closed": False}))
    assert [c["day"] for c in check["conflicts"]] == ["2027-03-31", "2027-04-07"]
    assert {c["reason"] for c in check["conflicts"]} == {"closed"}
    b = club.book(**body)
    assert club.book(409, facility_id=club.hall, first_day="2027-03-24", start_time="19:00") == "fac_conflict"
    club.book(facility_id=club.hall, first_day="2027-03-31", start_time="19:00", allow_conflicts=True)
    # a day taken out frees it
    ok(club.a.post(f"{API}/facilities/bookings/{b['id']}/skip", json={"day": "2027-03-24"}))
    club.book(facility_id=club.c3, first_day="2027-03-24", start_time="19:00")
    assert code(club.a.post(f"{API}/facilities/bookings/{b['id']}/skip", json={"day": "2027-03-25"})) \
        == "fac_not_a_day"
    slots = [x for x in club.slots(club.c3, "2027-03-15", "2027-04-25") if x["booking_id"] == b["id"]]
    assert [x["day"] for x in slots] == ["2027-03-17", "2027-04-14", "2027-04-21"]
    assert all(x["start_time"] == "18:00" for x in slots)
    # the calendar link: UTC moves by an hour, the wall clock does not
    path = ok(club.a.post(f"{API}/facilities/{club.c3}/feed", json={}))["path"]
    ics = make_client().get(path, headers=PUBLIC)
    assert ics.status_code == 200 and ics.headers["content-type"].startswith("text/calendar")
    text = ics.text
    assert "DTSTART:20270317T170000Z" in text and "DTSTART:20270414T160000Z" in text
    assert "SUMMARY:Renter\\, Inc.\\; yoga" in text  # escaped
    assert "DTSTART;VALUE=DATE:20270329" in text and "DTEND;VALUE=DATE:20270410" in text  # holidays, whole days
    assert all(len(line.encode()) <= 75 for line in text.split("\r\n"))
    assert text.endswith("END:VCALENDAR\r\n")
    # a new link stops the old one; stopping ends it
    newer = ok(club.a.post(f"{API}/facilities/{club.c3}/feed", json={}))["path"]
    assert code(make_client().get(path, headers=PUBLIC)) == "link_invalid"
    ok(club.a.delete(f"{API}/facilities/{club.c3}/feed"))
    assert code(make_client().get(newer, headers=PUBLIC)) == "link_invalid"


def test_closures_and_opening_hours(club):
    day = ahead(12)
    ok(club.a.post(f"{API}/facilities/closures", json={"facility_id": club.a3, "first_day": day, "last_day": day,
                                                       "label": "Floor"}))
    assert club.book(409, facility_id=club.hall, first_day=day) == "fac_conflict"  # a third closed: not the hall
    club.book(facility_id=club.c3, first_day=day)
    assert club.book(409, facility_id=club.c3, first_day=ahead(13), start_time="21:00", end_time="23:00") \
        == "fac_conflict"  # after closing time
    check = ok(club.a.post(f"{API}/facilities/bookings/check", json={
        "facility_id": club.c3, "title": "x", "first_day": ahead(13), "start_time": "07:00", "end_time": "09:00"}))
    assert [c["reason"] for c in check["conflicts"]] == ["hours"]
    # a closure for every facility
    ok(club.a.post(f"{API}/facilities/closures", json={"first_day": ahead(14), "last_day": ahead(15)}))
    assert club.book(409, facility_id=club.pitch, first_day=ahead(15)) == "fac_conflict"
    slots = club.slots(club.pitch, ahead(14), ahead(15))
    assert [x["kind"] for x in slots] == ["closure"]
    # bad input
    assert code(club.a.post(f"{API}/facilities", json={"name": "x", "hours": {"0": [["10:00", "09:00"]]}})) \
        == "fac_bad_hours"
    assert code(club.a.post(f"{API}/facilities", json={"name": "x", "parent_id": club.a3})) == "fac_parts_one_level"
    assert code(club.a.post(f"{API}/facilities", json={"name": "x", "parent_id": club.hall,
                                                       "covers": [club.ab]})) == "fac_bad_covers"
    assert club.book(400, facility_id=club.pitch, first_day=ahead(3), repeat="weekly") == "fac_repeat_needs_end"
    assert club.book(400, facility_id=club.pitch, first_day=ahead(3), start_time="20:00") == "fac_bad_times"
    assert club.book(400, facility_id=club.pitch, first_day=ahead(3), last_day=ahead(900), repeat="weekly") \
        == "fac_too_long"
    assert code(club.a.delete(f"{API}/facilities/{club.hall}")) == "fac_in_use"
    pitch2 = club.facility(name="Spare pitch")
    ok(club.a.delete(f"{API}/facilities/{pitch2}"))


# --- coaches' requests -----------------------------------------------------------------------------------------------

def link(club):
    return ok(club.a.post(f"{API}/coaches", json={"member_id": club.coach}))["path"].split("#")[1]


def coach_call(token, lang="en"):
    c = make_client()

    def call(_path, **body):
        return c.post(f"{API}/public/coach/{_path}", json={"token": token, **body},
                      headers={**PUBLIC, "Accept-Language": lang})

    return call


def test_coach_requests_and_their_approval(club):
    call = coach_call(link(club))
    start = ok(call("start"))
    assert start["facilities"] and [g["name"] for g in start["groups"]] == ["U12"]
    halls = ok(call("facilities"))
    assert club.hall in [f["id"] for f in halls["facilities"]] and halls["requests"] == []
    day = ahead(5)
    club.book(facility_id=club.a3, first_day=day, start_time="16:00", end_time="17:00", title="Taken")
    body = {"facility_id": club.ab, "group_id": club.u12, "title": "Extra", "first_day": day,
            "start_time": "16:30", "end_time": "18:00"}
    check = ok(call("facilities/check", **body))
    assert [c["title"] for c in check["conflicts"]] == ["Taken"]
    assert code(call("facilities/requests", **{**body, "group_id": club.chess})) == "fac_not_own_group"
    assert code(call("facilities/requests", **{**body, "first_day": ahead(-1)})) == "fac_request_window"
    asked = ok(call("facilities/requests", **body))
    assert asked["status"] == "requested" and asked["requested_by"] == "Carla Coach"
    week = ok(call("facilities/week", facility_id=club.ab, first=day))
    assert any(x["mine"] and x["status"] == "requested" for x in week["slots"])
    # the board sees it waiting, with the conflict
    assert ok(club.a.get(f"{API}/facilities/notices"))["requests"] == 1
    listed = ok(club.a.get(f"{API}/facilities/bookings", params={"status": "requested"}))["items"]
    assert [b["title"] for b in listed] == ["Extra"]
    assert code(club.a.post(f"{API}/facilities/bookings/{asked['id']}/decide", json={"approve": True})) \
        == "fac_conflict"
    done = ok(club.a.post(f"{API}/facilities/bookings/{asked['id']}/decide",
                          json={"approve": False, "reason": "Taken already"}))
    assert done["status"] == "declined" and done["reason"] == "Taken already"
    assert ok(call("facilities"))["requests"][0]["status"] == "declined"
    # a free slot is approved and then occupies the hall
    second = ok(call("facilities/requests", **{**body, "start_time": "17:00"}))
    ok(club.a.post(f"{API}/facilities/bookings/{second['id']}/decide", json={"approve": True}))
    assert club.book(409, facility_id=club.b3, first_day=day, start_time="17:30") == "fac_conflict"
    assert code(club.a.post(f"{API}/facilities/bookings/{second['id']}/decide", json={"approve": True})) \
        == "fac_not_requested"
    # withdrawing: only own open requests
    third = ok(call("facilities/requests", **{**body, "facility_id": club.pitch}))
    ok(call("facilities/requests/withdraw", id=third["id"]))
    assert code(call("facilities/requests/withdraw", id=third["id"])) == "fac_not_requested"
    assert code(call("facilities/requests/withdraw", id=second["id"])) == "fac_not_requested"
    # the club switches requests off: the part closes
    ok(club.a.patch(f"{API}/facilities/settings", json={"coach_requests": False}))
    assert not ok(call("start"))["facilities"]
    assert code(call("facilities")) == "module_off"


def test_coach_link_with_only_the_halls_on(club):
    token = link(club)
    ok(club.a.patch(f"{API}/club/modules", json={"attendance": False}))
    call = coach_call(token)
    start = ok(call("start"))
    assert start["facilities"] and not start["attendance"]
    assert code(call("sessions")) == "module_off"


# --- public occupancy ------------------------------------------------------------------------------------------------

def test_public_occupancy_shows_no_names(club):
    monday = next_weekday(0)
    club.book(facility_id=club.a3, first_day=monday.isoformat(), title="Secret party", renter="Jane Doe")
    public = make_client()
    q = {"first": monday.isoformat()}
    assert public.get(f"{API}/public/facilities/occupancy", params=q, headers=PUBLIC).status_code == 404
    ok(club.a.patch(f"{API}/club/modules", json={"homepage": True}))
    week = ok(public.get(f"{API}/public/facilities/occupancy", params=q, headers=PUBLIC))
    assert week["facilities"] == []  # nothing marked public yet
    ok(club.a.post(f"{API}/facilities", json={"id": club.hall, "name": "Main hall", "public": True}))
    week = ok(public.get(f"{API}/public/facilities/occupancy", params=q, headers=PUBLIC))
    assert {f["name"] for f in week["facilities"]} == {"Main hall", "Main hall – Third A", "Main hall – Third B",
                                                       "Main hall – Third C", "Main hall – Thirds A+B"}
    assert [x["start_time"] for x in week["slots"]] == ["18:00"]
    assert "Secret" not in str(week) and "Jane" not in str(week)
    ics = public.get(f"{API}/public/facilities/{club.a3}/occupancy.ics", headers=PUBLIC)
    assert ics.status_code == 200 and "SUMMARY:Occupied" in ics.text and "Secret" not in ics.text
    assert public.get(f"{API}/public/facilities/{club.pitch}/occupancy.ics", headers=PUBLIC).status_code == 404


# --- inventory -------------------------------------------------------------------------------------------------------

def test_lending_due_overdue_and_losses(club):
    balls = ok(club.a.post(f"{API}/facilities/items", json={"name": "Balls", "category": "Balls", "stock": True,
                                                             "quantity": 10, "value": 2500}))
    assert balls["available"] == 10
    lent = ok(club.a.post(f"{API}/facilities/lendings", json={"item_id": balls["id"], "quantity": 4,
                                                               "member_id": club.kim}))
    assert lent["due_on"] == ahead(14) and not lent["overdue"]  # the settings' 14 days
    assert code(club.a.post(f"{API}/facilities/lendings", json={"item_id": balls["id"], "quantity": 7,
                                                                 "group_id": club.u12})) == "fac_not_available"
    assert code(club.a.post(f"{API}/facilities/lendings", json={"item_id": balls["id"], "member_id": club.kim,
                                                                 "group_id": club.u12})) == "fac_one_borrower"
    late = ok(club.a.post(f"{API}/facilities/lendings", json={
        "item_id": balls["id"], "quantity": 2, "group_id": club.u12, "lent_on": ahead(-10), "due_on": ahead(-1)}))
    assert late["overdue"] and late["borrower"] == "U12"
    assert ok(club.a.get(f"{API}/facilities/notices"))["overdue"] == 1
    assert [x["id"] for x in ok(club.a.get(f"{API}/facilities/lendings", params={"state": "overdue"}))["items"]] \
        == [late["id"]]
    assert code(club.a.post(f"{API}/facilities/items", json={"id": balls["id"], "name": "Balls", "stock": True,
                                                              "quantity": 5})) == "fac_still_lent"
    back = ok(club.a.post(f"{API}/facilities/lendings/{late['id']}/return", json={"missing": 1, "damage": "torn"}))
    assert back["returned_on"] == today().isoformat() and back["missing"] == 1
    detail = ok(club.a.get(f"{API}/facilities/items/{balls['id']}"))
    assert detail["item"]["quantity"] == 9 and detail["item"]["available"] == 5
    assert {n["kind"] for n in detail["notes"]} == {"loss", "damage"}
    assert code(club.a.post(f"{API}/facilities/lendings/{late['id']}/return", json={})) == "fac_already_returned"
    # single items: lost on a loss, damaged and repaired
    pump = ok(club.a.post(f"{API}/facilities/items", json={"name": "Pump", "number": "INV-1"}))
    assert code(club.a.post(f"{API}/facilities/items", json={"name": "Other", "number": "inv-1"})) \
        == "fac_number_taken"
    ok(club.a.post(f"{API}/facilities/items/{pump['id']}/notes", json={"kind": "damage", "text": "leaks"}))
    assert ok(club.a.get(f"{API}/facilities/items/{pump['id']}"))["item"]["condition"] == "damaged"
    ok(club.a.post(f"{API}/facilities/items/{pump['id']}/notes", json={"kind": "repair"}))
    ok(club.a.post(f"{API}/facilities/items/{pump['id']}/notes", json={"kind": "loss"}))
    gone = ok(club.a.get(f"{API}/facilities/items/{pump['id']}"))["item"]
    assert gone["condition"] == "lost" and gone["available"] == 0
    assert pump["id"] not in [i["id"] for i in ok(club.a.get(f"{API}/facilities/items"))["items"]]
    assert pump["id"] in [i["id"] for i in ok(club.a.get(f"{API}/facilities/items", params={"retired": True}))["items"]]
    # archived members borrow nothing; former members neither
    gone_member = club.member("Old", "Member", left_on=ahead(-5))
    assert code(club.a.post(f"{API}/facilities/lendings", json={"item_id": balls["id"],
                                                                 "member_id": gone_member})) == "fac_not_a_member"


def test_reminders_of_items_overdue_by_e_mail(club):
    item = ok(club.a.post(f"{API}/facilities/items", json={"name": "Projector", "number": "B-1"}))
    late = ok(club.a.post(f"{API}/facilities/lendings", json={"item_id": item["id"], "member_id": club.kim,
                                                               "lent_on": ahead(-20), "due_on": ahead(-3)}))
    assert code(club.a.post(f"{API}/facilities/lendings/remind", json={})) == "fac_need_messages"
    ok(club.a.patch(f"{API}/messages/settings", json={"smtp_host": "mail.example.org", "smtp_user": "verein",
                                                      "smtp_password": "pw-123456",
                                                      "sender_address": "info@example.org"}))
    sent = ok(club.a.post(f"{API}/facilities/lendings/remind", json={}, headers={"Accept-Language": "de"}))
    assert sent["emails"] == 1
    assert worker.wait(10)
    assert len(FakeSmtp.sent) == 1
    mail = FakeSmtp.sent[0]
    assert "Projector" in mail["Subject"]
    assert "Projector B-1" in mail.get_body(("plain",)).get_content()
    after = ok(club.a.get(f"{API}/facilities/lendings", params={"state": "overdue"}))["items"][0]
    assert after["id"] == late["id"] and after["reminders"] == 1
    ok(club.a.post(f"{API}/facilities/lendings/{late['id']}/return", json={}))
    assert code(club.a.post(f"{API}/facilities/lendings/remind", json={})) == "fac_nothing_overdue"


def export(client, **params):
    job = ok(client.post(f"{API}/facilities/export", json=params))
    assert worker.wait(20)
    r = client.get(f"{API}/facilities/downloads/{job['target_id']}")
    assert r.status_code == 200, r.text
    assert client.get(f"{API}/facilities/downloads/{job['target_id']}").status_code == 404  # fetched once
    return r


def test_inventory_and_key_lists_as_files(club):
    from openpyxl import load_workbook

    ok(club.a.post(f"{API}/facilities/items", json={"name": "=HYPERLINK(1)", "category": "Tech", "number": "T-1",
                                                     "value": 54900, "purchase_date": "2024-02-29"}))
    ok(club.a.post(f"{API}/facilities/keys", json={"number": "K-1", "doors": "Main door"}))
    book = load_workbook(io.BytesIO(export(club.a).content))
    rows = list(book.active.iter_rows(values_only=True))
    assert rows[0][0] == "Number" and rows[1][1] == "=HYPERLINK(1)" and rows[1][8] == 549.0
    csv = export(club.a, format="csv").content.decode("utf-8-sig")
    assert "T-1" in csv and "'=HYPERLINK" in csv  # defused for spreadsheets
    pdf = export(club.a, format="pdf")
    text = "\n".join(p.extract_text() for p in PdfReader(io.BytesIO(pdf.content)).pages)
    assert "Inventory" in text and "T-1" in text and "549" in text
    keys = export(club.a, what="keys", format="pdf")
    assert "K-1" in "\n".join(p.extract_text() for p in PdfReader(io.BytesIO(keys.content)).pages)


# --- keys ------------------------------------------------------------------------------------------------------------

def test_keys_issued_and_returned_with_signatures(club):
    key = ok(club.a.post(f"{API}/facilities/keys", json={"number": "K-01", "doors": "Hall, store", "deposit": 2000,
                                                          "facility_id": club.hall}))
    assert key["state"] == "available"
    body = {"member_id": club.kim, "deposit_paid": True}
    assert code(club.a.post(f"{API}/facilities/keys/{key['id']}/issue", json=body)) == "invalid_input"
    assert code(club.a.post(f"{API}/facilities/keys/{key['id']}/issue", json={
        **body, "signature": {"strokes": [[[0.5, 0.5], [0.51, 0.5]]], "ratio": 3}})) == "invalid_input"  # a dot
    held = ok(club.a.post(f"{API}/facilities/keys/{key['id']}/issue", json={**body, "signature": SIGNATURE}))
    assert held["state"] == "issued" and held["holder"] == "Kim Kid" and held["issue_deposit"] == 2000
    assert code(club.a.post(f"{API}/facilities/keys/{key['id']}/issue",
                            json={**body, "member_id": club.coach, "signature": SIGNATURE})) == "fac_key_out"
    assert code(club.a.delete(f"{API}/facilities/keys/{key['id']}")) == "fac_key_out"
    assert [k["number"] for k in ok(club.a.get(f"{API}/facilities/keys", params={"member_id": club.kim}))["items"]] \
        == ["K-01"]
    issue = held["issue_id"]
    assert code(club.a.post(f"{API}/facilities/key-issues/{issue}/return", json={})) == "invalid_input"
    back = ok(club.a.post(f"{API}/facilities/key-issues/{issue}/return", json={
        "signature": {"typed": "Kim Kid", "typed_confirmed": True}, "deposit_back": True}))
    assert back["signed_issue"] and back["signed_return"] and back["deposit_back"]
    receipt = club.a.get(f"{API}/facilities/key-issues/{issue}/receipt")
    assert receipt.status_code == 200
    text = "\n".join(p.extract_text() for p in PdfReader(io.BytesIO(receipt.content)).pages)
    for word in ("K-01", "Hall, store", "Kim Kid", "20.00", "paid back"):
        assert word in text, word
    assert code(club.a.post(f"{API}/facilities/key-issues/{issue}/return", json={"signature": SIGNATURE})) \
        == "fac_key_back"
    # lost: the key cannot be issued until it turns up
    again = ok(club.a.post(f"{API}/facilities/keys/{key['id']}/issue", json={**body, "signature": SIGNATURE}))
    ok(club.a.post(f"{API}/facilities/key-issues/{again['issue_id']}/lost", json={}))
    assert ok(club.a.get(f"{API}/facilities/keys/{key['id']}"))["key"]["state"] == "lost"
    assert code(club.a.post(f"{API}/facilities/keys/{key['id']}/issue", json={**body, "signature": SIGNATURE})) \
        == "fac_key_not_active"
    ok(club.a.post(f"{API}/facilities/keys", json={"id": key["id"], "number": "K-01", "state": "active"}))
    assert len(ok(club.a.get(f"{API}/facilities/keys/{key['id']}"))["issues"]) == 2
    assert code(club.a.post(f"{API}/facilities/keys", json={"number": "k-01"})) == "fac_number_taken"


def test_member_who_leaves_with_a_key(club):
    key = ok(club.a.post(f"{API}/facilities/keys", json={"number": "K-9", "doors": "Store"}))
    issued = ok(club.a.post(f"{API}/facilities/keys/{key['id']}/issue",
                            json={"member_id": club.kim, "signature": SIGNATURE}))
    item = ok(club.a.post(f"{API}/facilities/items", json={"name": "Bib", "stock": True, "quantity": 3}))
    ok(club.a.post(f"{API}/facilities/lendings", json={"item_id": item["id"], "member_id": club.kim}))
    assert ok(club.a.get(f"{API}/facilities/keys/due"))["items"] == []
    with db.session(write=True) as s:  # notice given: leaves at the end of next month
        s.get(Member, club.kim).left_on = ahead(40)
    due = ok(club.a.get(f"{API}/facilities/keys/due"))["items"]
    assert [(d["number"], d["holder"], d["leaving"]) for d in due] == [("K-9", "Kim Kid", ahead(40))]
    assert ok(club.a.get(f"{API}/facilities/notices"))["keys_to_collect"] == 1
    ok(club.a.patch(f"{API}/messages/settings", json={"smtp_host": "mail.example.org", "smtp_user": "verein",
                                                      "smtp_password": "pw-123456",
                                                      "sender_address": "info@example.org"}))
    assert ok(club.a.post(f"{API}/facilities/keys/remind", json={}))["emails"] == 1
    assert worker.wait(10)
    assert "K-9" in FakeSmtp.sent[0]["Subject"]
    # left and deleted for good: refused while the key is out
    with db.session(write=True) as s:
        s.get(Member, club.kim).left_on = ahead(-1)
    r = club.a.request("DELETE", f"{API}/members/{club.kim}", json={"confirm": "Kim Kid"})
    assert code(r) == "fac_delete_keys_out" and "K-9" in r.json()["detail"]
    ok(club.a.post(f"{API}/facilities/key-issues/{issued['issue_id']}/return", json={"signature": SIGNATURE}))
    ok(club.a.request("DELETE", f"{API}/members/{club.kim}", json={"confirm": "Kim Kid"}))
    history = ok(club.a.get(f"{API}/facilities/keys/{key['id']}"))["issues"]
    assert history[0]["holder"] == "(deleted person)" and not history[0]["signed_issue"]
    lendings = ok(club.a.get(f"{API}/facilities/lendings", params={"state": "all"}))["items"]
    assert lendings[0]["borrower"] == "(deleted person)" and lendings[0]["member_id"] is None


def test_archived_holder_stays_on_the_list(club):
    gone = club.member("Ann", "Archived", left_on=ahead(-3))
    key = ok(club.a.post(f"{API}/facilities/keys", json={"number": "K-7"}))
    with db.session(write=True) as s:  # handed out while still a member
        s.get(Member, gone).left_on = None
    ok(club.a.post(f"{API}/facilities/keys/{key['id']}/issue", json={"member_id": gone, "signature": SIGNATURE}))
    with db.session(write=True) as s:
        s.get(Member, gone).left_on = ahead(-3)
    ok(club.a.post(f"{API}/members/{gone}/archive"))
    due = ok(club.a.get(f"{API}/facilities/keys/due"))["items"]
    assert due[0]["leaving"] == "archived"
    assert code(club.a.post(f"{API}/facilities/keys/{key['id']}/issue",
                            json={"member_id": gone, "signature": SIGNATURE})) == "fac_key_out"


def test_key_lost_before_it_was_handed_out_is_refused(club):
    key = ok(club.a.post(f"{API}/facilities/keys", json={"number": "K-3"}))
    issue = ok(club.a.post(f"{API}/facilities/keys/{key['id']}/issue",
                           json={"member_id": club.kim, "signature": SIGNATURE}))["issue_id"]
    assert code(club.a.post(f"{API}/facilities/key-issues/{issue}/lost", json={"lost_on": ahead(-1)})) \
        == "fac_before_handout"
    ok(club.a.post(f"{API}/facilities/key-issues/{issue}/lost", json={"lost_on": ahead(0)}))


# --- currency --------------------------------------------------------------------------------------------------------

def money_of(club, key_id, item_id):
    detail = ok(club.a.get(f"{API}/facilities/keys/{key_id}"))
    return (ok(club.a.get(f"{API}/facilities/items/{item_id}"))["item"]["value"], detail["key"]["deposit"],
            [i["deposit"] for i in detail["issues"]], ok(club.a.get(f"{API}/facilities/settings"))["key_deposit"])


def test_currency_change_converts_values_and_deposits(club):
    """Item values, usual deposits (keys and setting) and the deposits of issues keep their value (12.50 -> 13 yen);
    no amount stays no amount; a currency with the same digits changes nothing."""
    ok(club.a.patch(f"{API}/facilities/settings", json={"key_deposit": 2550}))
    item = ok(club.a.post(f"{API}/facilities/items", json={"name": "Projector", "value": 1250}))["id"]
    key = ok(club.a.post(f"{API}/facilities/keys", json={"number": "K-1", "deposit": 2000}))["id"]
    issue = ok(club.a.post(f"{API}/facilities/keys/{key}/issue",
                           json={"member_id": club.kim, "signature": SIGNATURE, "deposit": 3000}))["issue_id"]
    ok(club.a.post(f"{API}/facilities/key-issues/{issue}/return", json={"signature": SIGNATURE}))
    bare_item = ok(club.a.post(f"{API}/facilities/items", json={"name": "Whistle"}))["id"]
    bare_key = ok(club.a.post(f"{API}/facilities/keys", json={"number": "K-2"}))["id"]
    ok(club.a.put(f"{API}/club/currency", json={"currency": "CHF"}))
    assert money_of(club, key, item) == (1250, 2000, [3000], 2550)
    ok(club.a.put(f"{API}/club/currency", json={"currency": "JPY"}))
    assert money_of(club, key, item) == (13, 20, [30], 26)
    assert money_of(club, bare_key, bare_item) == (None, None, [], 26)
    ok(club.a.patch(f"{API}/facilities/settings", json={"clear_deposit": True}))
    ok(club.a.put(f"{API}/club/currency", json={"currency": "KWD"}))
    assert money_of(club, key, item) == (13_000, 20_000, [30_000], None)


def test_amounts_grown_by_a_currency_change_can_be_saved_unchanged(club):
    top = 10**9
    ok(club.a.put(f"{API}/club/currency", json={"currency": "JPY"}))
    item = ok(club.a.post(f"{API}/facilities/items", json={"name": "Boathouse", "value": top}))["id"]
    key = ok(club.a.post(f"{API}/facilities/keys", json={"number": "K-1", "deposit": top}))["id"]
    ok(club.a.patch(f"{API}/facilities/settings", json={"key_deposit": top}))
    ok(club.a.put(f"{API}/club/currency", json={"currency": "EUR"}))
    grown = top * 100

    def save(amount):
        return [club.a.post(f"{API}/facilities/items", json={"id": item, "name": "Boathouse", "value": amount}),
                club.a.post(f"{API}/facilities/keys", json={"id": key, "number": "K-1", "deposit": amount}),
                club.a.patch(f"{API}/facilities/settings", json={"key_deposit": amount})]

    for r in save(grown):
        ok(r)
    for r in save(grown + 1):
        assert code(r) == "fac_amount_too_high"
    body = {"member_id": club.kim, "signature": SIGNATURE}
    assert code(club.a.post(f"{API}/facilities/keys/{key}/issue", json={**body, "deposit": grown + 1})) \
        == "fac_amount_too_high"
    ok(club.a.post(f"{API}/facilities/keys/{key}/issue", json={**body, "deposit": grown}))
    for path, new in (("items", {"name": "New", "value": top + 1}), ("keys", {"number": "K-9", "deposit": top + 1})):
        assert code(club.a.post(f"{API}/facilities/{path}", json=new)) == "fac_amount_too_high"


# --- letterhead and address form -------------------------------------------------------------------------------------

def test_lists_and_receipt_carry_the_letterhead(club):
    ok(club.a.patch(f"{API}/club/letterhead", json={"sender": "Club Street 1\n12345 Sampleton",
                                                     "footer": ["Board: Ida Example", "Register VR 123"]}))
    key = ok(club.a.post(f"{API}/facilities/keys", json={"number": "K-1", "deposit": 2000}))["id"]
    issue = ok(club.a.post(f"{API}/facilities/keys/{key}/issue",
                           json={"member_id": club.kim, "signature": SIGNATURE}))["issue_id"]
    made = [export(club.a, format="pdf").content, export(club.a, what="keys", format="pdf").content,
            club.a.get(f"{API}/facilities/key-issues/{issue}/receipt").content]
    for pdf in made:
        text = " ".join(" ".join(p.extract_text().split()) for p in PdfReader(io.BytesIO(pdf)).pages)
        for word in ("Club Street 1", "Ida Example", "VR 123", "Page 1 of 1"):
            assert word in text, word


def test_the_club_s_address_form_in_reminders_and_on_the_coach_s_link(club):
    ok(club.a.patch(f"{API}/messages/settings", json={"smtp_host": "mail.example.org", "smtp_user": "verein",
                                                      "smtp_password": "pw-123456",
                                                      "sender_address": "info@example.org"}))
    ok(club.a.patch(f"{API}/members/{club.kim}", json={"language": "de"}))
    item = ok(club.a.post(f"{API}/facilities/items", json={"name": "Beamer"}))["id"]
    ok(club.a.post(f"{API}/facilities/lendings", json={"item_id": item, "member_id": club.kim, "lent_on": ahead(-9),
                                                       "due_on": ahead(-2)}))
    path = link(club)
    for form, mail_word, error in (("sie", "Sie haben am", "die Sie heute leiten"),
                                   ("du", "du hast am", "die du heute leitest")):
        ok(club.a.patch(f"{API}/club/texts", json={"address": form}))
        ok(club.a.post(f"{API}/facilities/lendings/remind", json={}))
        assert worker.wait(10)
        assert mail_word in FakeSmtp.sent[-1].get_body(("plain",)).get_content()
        r = coach_call(path, "de")(
            "facilities/requests", facility_id=club.pitch, group_id=club.chess, title="X", first_day=ahead(2),
            start_time="10:00", end_time="11:00")
        assert error in r.json()["detail"]


# --- module, audit, texts --------------------------------------------------------------------------------------------

def test_module_off(admin):
    assert code(admin.get(f"{API}/facilities")) == "module_off"
    assert make_client().get(f"{API}/public/facilities/occupancy", headers=PUBLIC).status_code == 404
    ok(admin.patch(f"{API}/club/modules", json={"facilities": True}))
    assert ok(admin.get(f"{API}/facilities"))["items"] == []


def test_audit_without_values(club):
    from app.models import AuditLog

    ok(club.a.post(f"{API}/facilities/keys", json={"number": "SECRET-KEY-77", "doors": "Vault door"}))
    club.book(facility_id=club.pitch, first_day=ahead(3), title="Secret title", renter="Jane Doe",
              contact="+49 170 1234567")
    with db.session() as s:
        rows = list(s.query(AuditLog).filter(AuditLog.command.like("facility_%")))
    assert {r.command for r in rows} >= {"facility_key_save", "facility_booking_save", "facility_save"}
    blob = " ".join(f"{r.target} {r.detail}" for r in rows)
    for secret in ("SECRET-KEY-77", "Vault", "Secret title", "Jane", "1234567"):
        assert secret not in blob


def test_every_text_has_every_language():
    from app import i18n
    from app.facilities.messages import MESSAGES

    for code_, texts in MESSAGES.items():
        assert code_ in i18n.MESSAGES
        for lang in i18n.LANGUAGES:
            assert texts.get(lang), (code_, lang)
        if "de@du" in texts:
            assert texts["de@du"].count("{") == texts["de"].count("{"), code_
            assert not re.search(r"\b(Sie|Ihr|Ihnen)\b", texts["de@du"]), code_
    src = "\n".join(p.read_text() for p in __import__("pathlib").Path(i18n.__file__).parent.glob("facilities/*.py"))
    used = set(re.findall(r'(?:message|CommandError)\(\s*"(fac_[a-z_]+)"', src))
    assert len(used) > 40 and used - set(MESSAGES) == set()
