"""The members' area pages for training and competitions: the coming and last trainings of the own groups, saying
ahead that one will not come (window, own people and groups only, what the coach sees), the own attendance, plans only
once opened and without notes, the own results without fees and notes."""

from datetime import datetime, timedelta

import pytest
from sqlalchemy import func, select

from app import db
from app.attendance import member as att_member
from app.attendance.models import AttAbsence, AttEntry, AttSession
from app.dates import today
from app.models import AuditLog

from .conftest import delete_member, make_client
from .test_memberarea import API, MY, Club, born, code, enter, ok

GIF = "data:image/gif;base64,R0lGODlhAQABAIAAAAAAAP///yH5BAEAAAAALAAAAAABAAEAAAIBRAA7"


class Sport(Club):
    """A parent with a child in U12, another family's child in the same group, a coach."""

    def __init__(self, a):
        super().__init__(a)
        ok(a.patch(f"{API}/club/modules", json={"attendance": True, "training": True, "competitions": True}))
        self.u12 = ok(a.post(f"{API}/groups", json={"name": "U12"}))["id"]
        self.other = ok(a.post(f"{API}/groups", json={"name": "Chess"}))["id"]
        mine = [{"name": "Pat Kid", "email": "pat@example.org"}]
        self.kim = self.member("Kim", "Kid", born(10), contacts=mine, groups=self.within(self.u12))
        self.max = self.member("Max", "Foreign", born(10), contacts=[{"name": "Fay Foreign"}],
                               groups=self.within(self.u12))
        self.coach = self.member("Carla", "Coach", "1990-05-01", groups=self.within(self.u12, "coach"))
        self.day = today() + timedelta(days=2)
        self.slot = self.weekly(self.u12, self.day)
        self.parent = enter(self.token(next(r for r in self.rows()["items"] if r["name"] == "Pat Kid")["key"]))

    @staticmethod
    def within(group, role="participant", since="2020-01-01"):
        return [{"group_id": group, "role": role, "since": since}]

    def weekly(self, group, day, start="17:00", end="18:00"):
        ok(self.a.post(f"{API}/attendance/schedules", json={
            "group_id": group, "weekday": day.weekday(), "start_time": start, "end_time": end, "place": "Hall",
            "valid_from": (day - timedelta(days=21)).isoformat()}))
        rows = ok(self.a.get(f"{API}/training/sessions", params={"first": day.isoformat(), "last": day.isoformat()}))
        return next(r["schedule_id"] for r in rows["items"] if r["group_id"] == group)

    def mine(self, member=None, client=None):
        return ok((client or self.parent).get(f"{MY}/attendance/{member or self.kim}"))

    def tell(self, absent=True, member=None, client=None, **ref):
        given = {"group_id": self.u12, "schedule_id": self.slot, "day": self.day.isoformat(), "absent": absent, **ref}
        return (client or self.parent).post(f"{MY}/attendance/{member or self.kim}/absence", json=given)

    def coach_link(self):
        token = ok(self.a.post(f"{API}/coaches", json={"member_id": self.coach}))["path"].partition("#")[2]
        c = make_client()
        c.headers["X-Vereinsheim-Site"] = "public"
        return lambda path, **kw: c.post(f"{API}/public/coach/{path}", json={"token": token, **kw})

    def plan(self, day=None, **kw):
        return ok(self.a.post(f"{API}/training/plans", json={
            "group_id": self.u12, "day": (day or self.day).isoformat(), "schedule_id": self.slot,
            "note": "secret plan note", "items": [{"phase": "main", "title": "Relay", "minutes": 20,
                                                   "note": "secret item note"}], **kw}))


@pytest.fixture
def club(admin) -> Sport:
    return Sport(admin)


# --- trainings and absences ------------------------------------------------------------------------------------------

def test_the_coming_trainings_with_cancellations_and_breaks(club):
    second, third = club.day + timedelta(days=7), club.day + timedelta(days=14)
    ok(club.a.post(f"{API}/attendance/session", json={
        "group_id": club.u12, "schedule_id": club.slot, "day": second.isoformat(), "cancelled": True,
        "note": "coach is ill"}))
    ok(club.a.post(f"{API}/attendance/breaks", json={
        "first_day": third.isoformat(), "last_day": third.isoformat(), "label": "Holidays"}))
    r = club.parent.get(f"{MY}/attendance/{club.kim}")
    rows = ok(r)["coming"]
    assert [x["day"] for x in rows] == [(club.day + timedelta(days=7 * i)).isoformat() for i in range(4)]
    assert [x["cancelled"] for x in rows] == [False, True, True, False]
    assert [x["may_tell"] for x in rows] == [True, False, False, True]
    assert rows[2]["break_label"] == "Holidays"
    assert "coach is ill" not in r.text  # the note of a session stays with coach and board


def test_an_absence_is_told_and_taken_back_and_the_coach_sees_it(club):
    ask = club.coach_link()
    ref = {"group_id": club.u12, "schedule_id": club.slot, "day": club.day.isoformat()}
    assert ok(club.tell())["coming"][0]["absent"]
    ok(club.tell())  # twice is once
    with db.session() as s:
        assert s.scalar(select(func.count()).select_from(AttAbsence)) == 1
    listed = next(x for x in ok(ask("sessions"))["items"] if x["day"] == club.day.isoformat())
    assert listed["told"] == 1
    # a told absence is no attendance: the session does not count as held
    assert listed["recorded"] == 0
    detail = ok(club.a.get(f"{API}/attendance/session", params=ref))
    assert {p["name"]: p["told"] for p in detail["people"]} == {
        "Carla Coach": False, "Kim Kid": True, "Max Foreign": False}
    assert not ok(club.tell(False))["coming"][0]["absent"]
    detail = ok(club.a.get(f"{API}/attendance/session", params=ref))
    assert not any(p["told"] for p in detail["people"])


def test_an_absence_only_for_own_people_own_groups_and_coming_sessions(club, monkeypatch):
    assert club.tell(member=club.max).status_code == 404
    assert club.parent.get(f"{MY}/attendance/{club.max}").status_code == 404
    chess = club.weekly(club.other, club.day)
    assert club.tell(group_id=club.other, schedule_id=chess).status_code == 404
    for off in (-7, 35):
        assert code(club.tell(day=(club.day + timedelta(days=off)).isoformat())) == "att_absence_late"
    # until the training begins, by the club's clock
    begin = datetime.combine(club.day, datetime.min.time()).replace(hour=17)
    monkeypatch.setattr(att_member, "today", lambda: club.day)
    monkeypatch.setattr(att_member, "wall_clock", lambda: begin - timedelta(minutes=1))
    ok(club.tell())
    monkeypatch.setattr(att_member, "wall_clock", lambda: begin)
    assert code(club.tell(False)) == "att_absence_late"
    assert ok(club.parent.get(f"{MY}/attendance/{club.kim}"))["coming"][0]["day"] == club.day.isoformat()  # running


def test_a_cancelled_training_takes_no_absence_and_the_club_can_switch_it_off(club):
    ok(club.a.post(f"{API}/attendance/session", json={
        "group_id": club.u12, "schedule_id": club.slot, "day": club.day.isoformat(), "cancelled": True}))
    assert code(club.tell()) == "att_absence_late"
    ok(club.a.patch(f"{API}/attendance/settings", json={"member_absence": False}))
    assert code(club.tell(day=(club.day + timedelta(days=7)).isoformat())) == "att_absence_off"
    seen = club.mine()
    assert not seen["can_tell"] and not any(x["may_tell"] for x in seen["coming"])


def test_joining_and_leaving_a_group_bounds_the_trainings(club):
    late = club.member("Lea", "Kid", born(9), contacts=[{"name": "Pat Kid", "email": "pat@example.org"}],
                       groups=club.within(club.u12, since=(club.day + timedelta(days=1)).isoformat()))
    assert [x["day"] for x in club.mine(late)["coming"]][0] == (club.day + timedelta(days=7)).isoformat()
    assert club.tell(member=late).status_code == 404


def test_the_own_attendance_of_the_last_weeks(club):
    past = club.day - timedelta(days=7)
    ref = {"group_id": club.u12, "schedule_id": club.slot, "day": past.isoformat()}
    ok(club.a.post(f"{API}/attendance/session", json={**ref, "note": "secret session note", "entries": [
        {"member_id": club.kim, "status": "excused"}, {"member_id": club.max, "status": "present"}]}))
    r = club.parent.get(f"{MY}/attendance/{club.kim}")
    seen = ok(r)
    assert next(x for x in seen["past"] if x["day"] == past.isoformat())["status"] == "excused"
    assert sum(c["excused"] for c in seen["counts"]) == 1 and sum(c["present"] for c in seen["counts"]) == 0
    assert "Max" not in r.text and "secret" not in r.text


def test_absences_go_after_a_while_and_with_the_member(club):
    ok(club.tell())
    with db.session(write=True) as s:
        att_member.tidy(s, 10, club.day + timedelta(days=att_member.KEEP_DAYS))
        assert s.scalar(select(func.count()).select_from(AttAbsence)) == 1
        att_member.tidy(s, 10, club.day + timedelta(days=att_member.KEEP_DAYS + 1))
        assert s.scalar(select(func.count()).select_from(AttAbsence)) == 0
    ok(club.tell())
    delete_member(club.a, club.kim)
    with db.session() as s:
        assert s.scalar(select(func.count()).select_from(AttAbsence)) == 0


# --- plans ------------------------------------------------------------------------------------------------------------

def test_a_plan_shows_only_once_opened_and_without_notes(club):
    plan = club.plan()
    path = f"{MY}/training/{club.kim}/plans/{plan['id']}"
    assert not plan["shared"] and club.mine()["coming"][0]["plan_id"] is None
    assert club.parent.get(path).status_code == 404
    opened = ok(club.a.put(f"{API}/training/plans/{plan['id']}/shared", json={"shared": True}))
    assert opened["shared"] and club.mine()["coming"][0]["plan_id"] == plan["id"]
    r = club.parent.get(path)
    assert [(x["phase"], x["title"], x["minutes"]) for x in ok(r)["parts"]] == [("main", "Relay", 20)]
    assert "secret" not in r.text
    assert club.parent.get(f"{MY}/training/{club.max}/plans/{plan['id']}").status_code == 404
    # saving the plan again keeps it open, closing it hides it
    assert ok(club.a.post(f"{API}/training/plans", json={
        "id": plan["id"], "group_id": club.u12, "day": club.day.isoformat(), "schedule_id": club.slot,
        "items": [{"phase": "main", "title": "Relay 2", "minutes": 25}]}))["shared"]
    ok(club.a.put(f"{API}/training/plans/{plan['id']}/shared", json={"shared": False}))
    assert club.parent.get(path).status_code == 404


def test_the_coach_opens_a_plan_through_the_link(club):
    ask, plan = club.coach_link(), club.plan()
    assert ok(ask("training/plan/share", plan_id=plan["id"], shared=True))["shared"]
    ok(club.parent.get(f"{MY}/training/{club.kim}/plans/{plan['id']}"))
    foreign = ok(club.a.post(f"{API}/training/plans", json={
        "group_id": club.other, "day": club.day.isoformat(), "start_time": "10:00", "end_time": "11:00",
        "items": [{"phase": "main", "title": "Chess", "minutes": 10}]}))
    assert ask("training/plan/share", plan_id=foreign["id"], shared=True).status_code in (403, 404)
    # a plan of a group the child is not in stays shut although it is opened
    ok(club.a.put(f"{API}/training/plans/{foreign['id']}/shared", json={"shared": True}))
    assert club.parent.get(f"{MY}/training/{club.kim}/plans/{foreign['id']}").status_code == 404


def test_a_free_plan_opened_stands_among_the_trainings(club):
    plan = ok(club.a.post(f"{API}/training/plans", json={
        "group_id": club.u12, "day": (club.day + timedelta(days=1)).isoformat(), "start_time": "10:00",
        "end_time": "11:00", "items": [{"phase": "main", "title": "Extra", "minutes": 10}]}))
    assert plan["id"] not in [x["plan_id"] for x in club.mine()["coming"]]
    ok(club.a.put(f"{API}/training/plans/{plan['id']}/shared", json={"shared": True}))
    row = next(x for x in club.mine()["coming"] if x["plan_id"] == plan["id"])
    assert not row["may_tell"] and row["start_time"] == "10:00"
    ok(club.a.patch(f"{API}/club/modules", json={"training": False}))
    assert all(x["plan_id"] is None for x in club.mine()["coming"])
    assert code(club.parent.get(f"{MY}/training/{club.kim}/plans/{plan['id']}")) == "module_off"


# --- competitions -----------------------------------------------------------------------------------------------------

def test_the_own_results_without_fees_and_notes(club):
    jump = ok(club.a.post(f"{API}/competitions/disciplines", json={
        "name": "Long jump", "measure": "distance", "unit": "m", "decimals": 2}))["id"]
    for days, result in ((60, "2.05"), (30, "2.31"), (3, "2.20")):
        e = ok(club.a.post(f"{API}/competitions/events", json={
            "name": f"Meet {days}", "start_date": (today() - timedelta(days=days)).isoformat()}))["id"]
        for who, value in ((club.kim, result), (club.max, "9.99")):
            ok(club.a.post(f"{API}/competitions/entries", json={
                "event_id": e, "member_id": who, "discipline_id": jump, "state": "started", "result": value,
                "fee": 1234, "note": "secret entry note"}))
    ahead = ok(club.a.post(f"{API}/competitions/events", json={
        "name": "Cup", "start_date": (today() + timedelta(days=9)).isoformat(), "place": "Town hall"}))["id"]
    ok(club.a.post(f"{API}/competitions/entries", json={
        "event_id": ahead, "member_id": club.kim, "discipline_id": jump, "state": "registered"}))
    r = club.parent.get(f"{MY}/competitions/{club.kim}")
    seen = ok(r)
    assert [x["value"] for x in seen["results"]] == [2200, 2310, 2050]
    assert [b["value"] for b in seen["bests"]] == [2310]
    assert [(x["event_name"], x["place_name"]) for x in seen["coming"]] == [("Cup", "Town hall")]
    for hidden in ("secret", "1234", "fee", "Max", "9.99", "9990"):
        assert hidden not in r.text, hidden
    assert club.parent.get(f"{MY}/competitions/{club.max}").status_code == 404


def test_the_tabs_follow_what_there_is(club):
    def parts():
        return ok(club.parent.get(f"{MY}/start"))["parts"]

    assert "attendance" in parts() and "competitions" not in parts()
    ok(club.a.patch(f"{API}/club/modules", json={"attendance": False}))
    assert "attendance" not in parts()
    assert code(club.tell()) == "module_off"


# --- review (Fable, 2026-12-22) ---------------------------------------------------------------------------------------

def test_review_1_an_early_entry_for_another_child_leaves_absences_open(club):
    with db.session(write=True) as s:
        rec = AttSession(group_id=club.u12, schedule_id=club.slot, day=club.day.isoformat(), start_time="17:00",
                         end_time="18:00", created_by="test")
        s.add(rec)
        s.flush()
        s.add(AttEntry(session_id=rec.id, member_id=club.max, status="present", role="participant",
                       recorded_by="test"))
        rec_id = rec.id
    assert ok(club.tell())["coming"][0]["absent"]
    ok(club.tell(False))
    with db.session(write=True) as s:
        s.add(AttEntry(session_id=rec_id, member_id=club.kim, status="present", role="participant",
                       recorded_by="test"))
    assert not club.mine()["coming"][0]["may_tell"]
    assert code(club.tell()) == "att_absence_entered"


def test_review_2_two_groups_of_one_name_are_counted_apart(club):
    dep = ok(club.a.post(f"{API}/departments", json={"name": "Ball"}))["id"]
    twin = ok(club.a.post(f"{API}/groups", json={"name": "U12", "department_id": dep}))["id"]
    with db.session(write=True) as s:
        for group in (club.u12, twin):
            rec = AttSession(group_id=group, day=today().isoformat(), start_time="00:00", end_time="00:01",
                             created_by="test")
            s.add(rec)
            s.flush()
            s.add(AttEntry(session_id=rec.id, member_id=club.kim, status="present", role="participant",
                       recorded_by="test"))
    assert [(c["group_name"], c["present"]) for c in club.mine()["counts"]] == [("U12", 1), ("U12", 1)]


def test_review_5_an_absence_leaves_no_trace_in_the_log(club):
    ok(club.tell())
    with db.session() as s:
        assert not list(s.scalars(select(AuditLog).where(AuditLog.command == "my_absence")))


def test_review_6_a_plan_can_be_opened_only_where_a_page_shows_it(club):
    plan = club.plan()
    assert plan["can_share"]
    ok(club.a.patch(f"{API}/club/modules", json={"attendance": False}))
    assert not ok(club.a.get(f"{API}/training/plans/{plan['id']}"))["can_share"]


def test_review_7_a_deleted_weekly_time_takes_its_opened_plan_away(club):
    plan = club.plan()
    ok(club.a.put(f"{API}/training/plans/{plan['id']}/shared", json={"shared": True}))
    ok(club.a.delete(f"{API}/attendance/schedules/{club.slot}"))
    assert club.mine()["coming"] == []
    assert not ok(club.a.get(f"{API}/training/plans/{plan['id']}"))["shared"]


def test_review_9_and_10_somebody_whose_group_begins_soon(club):
    lea = club.member("Lea", "Kid", born(9), contacts=[{"name": "Pat Kid", "email": "pat@example.org"}],
                      groups=club.within(club.u12, since=(today() + timedelta(days=1)).isoformat()))
    assert lea in ok(club.parent.get(f"{MY}/start"))["parts"]["attendance"]
    ok(club.tell(member=lea))
    listed = next(x for x in ok(club.coach_link()("sessions"))["items"] if x["day"] == club.day.isoformat())
    assert listed["told"] == 1


def test_the_counts_of_this_and_the_last_year_at_the_turn_of_the_year(club):
    with db.session(write=True) as s:
        for day in ("2024-12-31", "2025-12-31", "2026-01-01"):
            rec = AttSession(group_id=club.u12, day=day, start_time="10:00", end_time="11:00", created_by="test")
            s.add(rec)
            s.flush()
            s.add(AttEntry(session_id=rec.id, member_id=club.kim, status="present", role="participant",
                       recorded_by="test"))
    with db.session() as s:
        assert [(c.year, c.present) for c in att_member._counts(s, club.kim, 2026)] == [(2026, 1), (2025, 1)]
