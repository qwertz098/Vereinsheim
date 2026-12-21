"""Training plan: the pure rules (minutes, the week before across summer time, cycles, correlation, statistics), the
exercise library (Markdown, links, picture, used exercises), plans of attendance sessions (planned, recorded, added,
free, cancelled), templates and copying, the season, the coach's feedback, the participants' anonymous link (rate
limit, one answer per device, nothing that names anyone), statistics, the coach's link (scope, window, settings), a
deleted coach, the module switch and the audit log."""

import base64
import io
from datetime import date, timedelta

import pytest
from sqlalchemy import select

from app import db
from app.dates import today
from app.training import rules

from .conftest import delete_member, make_client

API = "/api/v1"
PUBLIC = {"X-Vereinsheim-Site": "public"}


def ok(r, status=200):
    assert r.status_code == status, r.text
    return r.json()


def iso(d: date) -> str:
    return d.isoformat()


# --- pure rules ------------------------------------------------------------------------------------------------------

def test_minutes_planned_and_done():
    items = [rules.Item(10, None), rules.Item(20, 15), rules.Item(5, 0)]
    assert rules.planned(items) == 35
    assert rules.done(items) == 25  # as planned where the coach left it, else what was done


def test_the_week_before_is_a_calendar_step_across_summer_time():
    # 25 October 2026: summer time ends in Europe; the Sunday before is still the Sunday before
    assert rules.week_before(date(2026, 10, 25)) == date(2026, 10, 18)
    assert rules.week_before(date(2026, 3, 29)) == date(2026, 3, 22)  # summer time begins
    assert rules.week_before(date(2026, 1, 3)) == date(2025, 12, 27)


def test_cycles_inside_and_overlapping():
    d = date.fromisoformat
    assert rules.inside(d("2026-02-01"), d("2026-02-28"), d("2026-01-01"), d("2026-06-30"))
    assert not rules.inside(d("2025-12-31"), d("2026-02-28"), d("2026-01-01"), d("2026-06-30"))
    assert rules.overlaps(d("2026-01-01"), d("2026-01-31"), d("2026-01-31"), d("2026-02-28"))
    assert not rules.overlaps(d("2026-01-01"), d("2026-01-30"), d("2026-01-31"), d("2026-02-28"))


def test_correlation_needs_pairs_and_variation():
    assert rules.pearson([(1, 2)] * 4) is None  # too few
    assert rules.pearson([(3, 5)] * 6) is None  # nothing varies
    assert rules.pearson([(1, 4), (2, 6), (3, 8), (4, 10), (5, 12)]) == 1.0
    assert rules.pearson([(1, 12), (2, 10), (3, 8), (4, 6), (5, 4)]) == -1.0


def test_summary_counts_held_reported_and_tags_once_each():
    d = date(2026, 5, 4)
    plans = [
        rules.PlanFacts(1, 7, d, 11, False, True, True, 4,
                        [rules.Item(10, None, "warmup", ("run",), "warmup"),
                         rules.Item(30, 20, "game", ("ball", "team"), "main")], present=8, answers=3, answer_sum=12),
        rules.PlanFacts(2, 7, d, 11, False, True, False, None, [rules.Item(40, None, "game", ("ball",), "main")]),
        rules.PlanFacts(3, 7, d, None, True, False, True, 5, [rules.Item(60, None, "game", (), "main")]),  # cancelled
    ]
    s = rules.summarise(plans)
    assert (s.plans, s.not_held, s.reported) == (2, 1, 1)
    assert (s.planned, s.planned_reported, s.done) == (80, 40, 30)
    assert (s.by_category["game"].planned, s.by_category["game"].done) == (70, 20)
    assert (s.by_tag["ball"].planned, s.by_tag["team"].planned, s.by_tag["run"].done) == (70, 30, 10)
    month = s.by_month["2026-05"]
    assert (month.ratings, month.rating_sum, month.answers, month.answer_sum) == (1, 4, 3, 12)
    assert s.by_coach[(11, False)].plans == 2 and (None, True) not in s.by_coach  # not held: not counted


# --- a club ----------------------------------------------------------------------------------------------------------

class Club:
    def __init__(self, admin):
        self.a = admin
        ok(admin.patch(f"{API}/club/modules", json={"training": True, "attendance": True}))
        self.t = today()
        self.u12 = ok(admin.post(f"{API}/groups", json={"name": "U12"}))["id"]
        self.chess = ok(admin.post(f"{API}/groups", json={"name": "Chess"}))["id"]
        self.coach = self.member("Carla", "Coach", self.u12, "coach")
        self.other_coach = self.member("Olli", "Other", self.chess, "coach")
        self.kids = [self.member(f"Kid{n}", "Kicker", self.u12) for n in range(4)]
        self.slot = ok(admin.post(f"{API}/attendance/schedules", json={
            "group_id": self.u12, "weekday": self.t.weekday(), "start_time": "17:00", "end_time": "18:30",
            "valid_from": iso(self.t - timedelta(days=70))}))["id"]
        self.warm = self.exercise(title="Jog", category="warmup", tags=["run"], minutes=10)
        self.game = self.exercise(title="Small game", category="game", tags=["Ball", "team"], minutes=20)

    def member(self, first, last, group, role="participant"):
        return ok(self.a.post(f"{API}/members", json={
            "first_name": first, "last_name": last, "birth_date": "2014-04-04", "joined_on": "2020-01-01",
            "groups": [{"group_id": group, "role": role, "since": "2020-01-01"}]}))["id"]

    def exercise(self, **kw):
        return ok(self.a.post(f"{API}/training/exercises", json=kw))["id"]

    def ref(self, days=0, **kw):
        return {"group_id": self.u12, "day": iso(self.t + timedelta(days=days)), "schedule_id": self.slot, **kw}

    def plan(self, days=0, items=None, status=200, **kw):
        body = {**self.ref(days), "items": items if items is not None else [
            {"phase": "warmup", "exercise_id": self.warm, "minutes": 10},
            {"phase": "main", "exercise_id": self.game, "minutes": 30}], **kw}
        r = self.a.post(f"{API}/training/plans", json=body)
        assert r.status_code == status, r.text
        return r.json()

    def attend(self, days, present):
        detail = ok(self.a.get(f"{API}/attendance/session", params=self.ref(days)))
        entries = [{"member_id": p["member_id"], "status": "present" if n < present else "absent"}
                   for n, p in enumerate(x for x in detail["people"] if x["role"] == "participant")]
        ok(self.a.post(f"{API}/attendance/session", json={**self.ref(days), "entries": entries}))


@pytest.fixture
def club(admin):
    return Club(admin)


def coach_link(club, member=None):
    return ok(club.a.post(f"{API}/coaches", json={"member_id": member or club.coach}))["path"].split("#")[1]


def coach_call(token):
    c = make_client()

    def call(_path, **body):
        return c.post(f"{API}/public/coach/{_path}", json={"token": token, **body}, headers=PUBLIC)

    return call


# --- the module ------------------------------------------------------------------------------------------------------

def test_off_by_default_and_refused(admin):
    assert admin.get(f"{API}/public/club/modules").json()["training"] is False
    r = admin.get(f"{API}/training/exercises")
    assert r.status_code == 409 and r.json()["code"] == "module_off"


def test_no_command_fails_with_the_module_on(admin):
    from .test_registry import ADMIN_COMMANDS, PUBLIC_COMMANDS, call

    Club(admin)
    ok(admin.patch(f"{API}/club/modules", json={"competitions": True}))
    failed = []
    for cmd in [*ADMIN_COMMANDS, *PUBLIC_COMMANDS]:
        if cmd.tags[0] != "training":
            continue
        for bogus in (False, True):
            r = call(admin, cmd, bogus=bogus)
            if r.status_code >= 500:
                failed.append((cmd.name, bogus, r.status_code))
    assert failed == []


# --- exercises -------------------------------------------------------------------------------------------------------

def _png() -> str:
    from PIL import Image

    buf = io.BytesIO()
    Image.new("RGB", (40, 30), (200, 30, 30)).save(buf, "PNG")
    return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode()


def test_exercise_library(club):
    a = club.a
    e = ok(a.post(f"{API}/training/exercises", json={
        "title": "Rondo", "description": "**Four** against one <script>alert(1)</script>", "minutes": 15,
        "intensity": "medium", "equipment": "cones", "min_age": 8, "max_age": 14, "category": "technique",
        "tags": ["Ball", "ball", "passing"], "links": ["https://video.example.org/rondo"], "picture": _png()}))
    assert "<strong>Four</strong>" in e["description_html"] and "<script>" not in e["description_html"]
    assert e["tags"] == ["Ball", "passing"] and e["picture"]
    pic = a.get(f"{API}/training/exercises/{e['id']}/picture")
    assert pic.status_code == 200 and pic.headers["content-type"] == "image/jpeg" and pic.content[:2] == b"\xff\xd8"
    # links only to web addresses, no embedded videos; titles once; ages in order
    for bad in ({"links": ["javascript:alert(1)"]}, {"links": ["ftp://x.example"]}):
        assert a.post(f"{API}/training/exercises", json={"title": "X", **bad}).json()["code"] == "tr_bad_link"
    assert a.post(f"{API}/training/exercises", json={"title": "rondo"}).json()["code"] == "tr_exercise_exists"
    assert a.post(f"{API}/training/exercises", json={"title": "Y", "min_age": 9, "max_age": 8}).json()["code"] \
        == "tr_bad_ages"
    # a discipline only with competitions on
    assert a.post(f"{API}/training/exercises", json={"title": "Z", "discipline_id": 1}).json()["code"] \
        == "tr_unknown_discipline"
    # search by words, age, tag
    found = ok(a.get(f"{API}/training/exercises", params={"q": "ron", "age": 10}))
    assert [x["title"] for x in found["items"]] == ["Rondo"] and "passing" in found["tags"]
    assert not ok(a.get(f"{API}/training/exercises", params={"age": 16, "q": "rondo"}))["items"]
    assert [x["title"] for x in ok(a.get(f"{API}/training/exercises", params={"tag": "BALL"}))["items"]] \
        == ["Rondo", "Small game"]
    # a used exercise is switched off, not deleted; an unused one goes with its picture
    club.plan()
    r = a.delete(f"{API}/training/exercises/{club.game}")
    assert r.status_code == 409 and r.json()["code"] == "tr_exercise_used"
    ok(a.delete(f"{API}/training/exercises/{e['id']}"))
    assert a.get(f"{API}/training/exercises/{e['id']}/picture").status_code == 404


# --- plans -----------------------------------------------------------------------------------------------------------

def test_plan_of_a_planned_session_stays_when_it_gets_a_record(club):
    a = club.a
    empty = ok(a.get(f"{API}/training/plan", params=club.ref()))
    assert empty["id"] is None and empty["linked"] and empty["session_minutes"] == 90
    plan = club.plan()
    assert plan["minutes"] == 40 and [i["category"] for i in plan["items"]] == ["warmup", "game"]
    club.attend(0, 3)  # the session gets its record in the attendance lists
    again = ok(a.get(f"{API}/training/plan", params=club.ref()))
    assert again["id"] == plan["id"]
    rows = ok(a.get(f"{API}/training/sessions", params={"first": iso(club.t), "last": iso(club.t)}))["items"]
    assert [r["plan"]["id"] for r in rows if r["group_id"] == club.u12] == [plan["id"]]
    # the same session named by its record finds the same plan
    session_id = ok(a.get(f"{API}/attendance/session", params=club.ref()))["session"]["session_id"]
    by_record = ok(a.get(f"{API}/training/plan", params={"group_id": club.u12, "day": iso(club.t),
                                                         "session_id": session_id}))
    assert by_record["id"] == plan["id"]
    # saving again keeps one plan; a phase must be one of the settings
    club.plan(items=[{"phase": "main", "title": "Water break", "minutes": 5}])
    assert club.plan(items=[{"phase": "nap", "title": "x"}], status=400)["code"] == "tr_unknown_phase"
    assert club.plan(items=[{"phase": "main"}], status=400)["code"] == "tr_item_needs_title"


def test_free_plans_and_plans_without_attendance(club):
    a = club.a
    body = {"group_id": club.chess, "day": iso(club.t), "items": [{"phase": "main", "title": "Puzzles",
                                                                   "minutes": 45}]}
    assert a.post(f"{API}/training/plans", json=body).json()["code"] == "tr_times_required"
    plan = ok(a.post(f"{API}/training/plans", json={**body, "start_time": "18:00", "end_time": "19:30"}))
    assert not plan["linked"] and plan["session_minutes"] == 90
    ok(a.patch(f"{API}/club/modules", json={"attendance": False}))
    rows = ok(a.get(f"{API}/training/sessions", params={"first": iso(club.t), "last": iso(club.t)}))["items"]
    assert [r["key"] for r in rows] == [f"t{plan['id']}"]  # sessions of the attendance lists are hidden


def test_free_plans_take_templates_and_the_week_before(club):
    """A free plan is found only by its id: copying names it (`target_id`) or gives the times of a new one."""
    a = club.a
    tpl = ok(a.post(f"{API}/training/templates", json={"name": "Short", "items": [{"title": "Relay", "minutes": 30}]}))
    free = {"group_id": club.chess, "day": iso(club.t), "source": "template", "template_id": tpl["id"]}
    r = a.post(f"{API}/training/plans/copy", json=free)
    assert r.status_code == 400 and r.json()["code"] == "tr_times_required"
    made = ok(a.post(f"{API}/training/plans/copy", json={**free, "start_time": "18:00", "end_time": "19:00"}))
    assert (made["linked"], made["session_minutes"], made["minutes"]) == (False, 60, 30)
    named = {**free, "target_id": made["id"]}
    assert a.post(f"{API}/training/plans/copy", json=named).json()["code"] == "tr_plan_not_empty"
    again = ok(a.post(f"{API}/training/plans/copy", json={**named, "replace": True}))
    assert again["id"] == made["id"] and [i["title"] for i in again["items"]] == ["Relay"]
    # another group's plan is no target; the week before of a free time is the group's plan of that day
    r = a.post(f"{API}/training/plans/copy", json={**named, "group_id": club.u12, "replace": True})
    assert r.status_code == 409 and r.json()["code"] == "tr_plan_moved"
    later = ok(a.post(f"{API}/training/plans/copy", json={
        "group_id": club.chess, "day": iso(club.t + timedelta(days=7)), "source": "last_week",
        "start_time": "18:30", "end_time": "19:30"}))
    assert later["id"] != made["id"] and later["minutes"] == 30
    # a free plan's times stay a time when it is changed
    r = a.post(f"{API}/training/plans", json={"id": made["id"], "group_id": club.chess, "day": iso(club.t),
                                              "start_time": "18:00", "end_time": "18:00", "items": []})
    assert r.status_code == 400 and r.json()["code"] == "tr_bad_times"


def test_plan_on_a_cancelled_session(club):
    a = club.a
    plan = club.plan(-7)
    # a session cancelled later keeps its plan, takes no feedback and counts as not held
    ok(a.post(f"{API}/attendance/session", json={**club.ref(-7), "cancelled": True}))
    r = a.post(f"{API}/training/plans/{plan['id']}/feedback", json={"rating": 4})
    assert r.status_code == 409 and r.json()["code"] == "tr_session_cancelled"
    assert ok(a.get(f"{API}/training/plans/{plan['id']}"))["cancelled"]
    stats = ok(a.get(f"{API}/training/statistics", params={"first": iso(club.t - timedelta(days=14))}))
    assert (stats["plans"], stats["not_held"]) == (0, 1)
    # a cancelled session (here by a break) takes no new plan
    ok(a.post(f"{API}/attendance/breaks", json={"first_day": iso(club.t + timedelta(days=7)),
                                                "last_day": iso(club.t + timedelta(days=7))}))
    assert club.plan(7, status=409)["code"] == "tr_session_cancelled"
    # a day without a session of that slot is no session
    assert club.plan(1, status=404)["code"] == "not_found"


def test_templates_and_copies_are_independent(club):
    a = club.a
    tpl = ok(a.post(f"{API}/training/templates", json={
        "name": "Monday basics", "schedule_id": club.slot,
        "items": [{"phase": "warmup", "exercise_id": club.warm, "minutes": 12}]}))
    assert ok(a.get(f"{API}/training/plan", params=club.ref(7)))["slot_template_id"] == tpl["id"]
    assert a.post(f"{API}/training/templates", json={"name": "Second", "schedule_id": club.slot}).json()["code"] \
        == "tr_slot_has_template"
    copied = ok(a.post(f"{API}/training/plans/copy", json={**club.ref(7), "source": "template",
                                                            "template_id": tpl["id"]}))
    assert [(i["title"], i["minutes"]) for i in copied["items"]] == [("Jog", 12)]
    # changing the plan leaves the template as it was, and the other way round
    ok(a.post(f"{API}/training/plans", json={**club.ref(7), "id": copied["id"],
                                             "items": [{"phase": "main", "title": "Relay", "minutes": 20}]}))
    assert [i["title"] for i in ok(a.get(f"{API}/training/templates"))["items"][0]["items"]] == ["Jog"]
    # copying over a plan with parts needs "replace"; a switched-off exercise of the template is still copied
    ok(a.post(f"{API}/training/exercises", json={"id": club.warm, "title": "Jog", "active": False}))
    r = a.post(f"{API}/training/plans/copy", json={**club.ref(7), "source": "template", "template_id": tpl["id"]})
    assert r.status_code == 409 and r.json()["code"] == "tr_plan_not_empty"
    again = ok(a.post(f"{API}/training/plans/copy", json={**club.ref(7), "source": "template",
                                                           "template_id": tpl["id"], "replace": True}))
    assert again["items"][0]["exercise_active"] is False
    # a template deleted: plans keep their copy; a plan kept as a new template
    ok(a.delete(f"{API}/training/templates/{tpl['id']}"))
    assert ok(a.get(f"{API}/training/plans/{again['id']}"))["items"][0]["title"] == "Jog"
    kept = ok(a.post(f"{API}/training/templates/from-plan", json={"plan_id": again["id"], "name": "From plan"}))
    assert [i["title"] for i in kept["items"]] == ["Jog"]


def test_copy_last_week_across_summer_time(admin):
    """A weekly Sunday session across the end of summer time (25 October 2026): the plan of the Sunday before is
    found by the calendar, and the session's length is that of the clock."""
    ok(admin.patch(f"{API}/club/modules", json={"training": True, "attendance": True}))
    g = ok(admin.post(f"{API}/groups", json={"name": "Night owls"}))["id"]
    slot = ok(admin.post(f"{API}/attendance/schedules", json={
        "group_id": g, "weekday": 6, "start_time": "01:30", "end_time": "03:30", "valid_from": "2026-10-01"}))["id"]
    before = {"group_id": g, "day": "2026-10-18", "schedule_id": slot}
    ok(admin.post(f"{API}/training/plans", json={**before, "note": "keep it",
                                                 "items": [{"phase": "main", "title": "Stars", "minutes": 120}]}))
    night = {"group_id": g, "day": "2026-10-25", "schedule_id": slot}
    copied = ok(admin.post(f"{API}/training/plans/copy", json={**night, "source": "last_week"}))
    assert copied["day"] == "2026-10-25" and copied["session_minutes"] == 120 and copied["note"] == "keep it"
    assert [i["title"] for i in copied["items"]] == ["Stars"]
    r = admin.post(f"{API}/training/plans/copy", json={"group_id": g, "day": "2026-10-11", "schedule_id": slot,
                                                       "source": "last_week"})
    assert r.status_code == 404 and r.json()["code"] == "tr_no_source"


def test_season_cycles(club):
    a = club.a
    t = club.t
    macro = ok(a.post(f"{API}/training/cycles", json={
        "group_id": club.u12, "kind": "macro", "name": "Season", "first_day": iso(t - timedelta(days=30)),
        "last_day": iso(t + timedelta(days=150)), "goals": "Everybody plays every position"}))
    meso = ok(a.post(f"{API}/training/cycles", json={
        "group_id": club.u12, "kind": "meso", "parent_id": macro["id"], "name": "Passing", "first_day": iso(t),
        "last_day": iso(t + timedelta(days=20)), "goals": "Two touches"}))
    plan = club.plan()
    assert [c["name"] for c in plan["cycles"]] == ["Season", "Passing"]
    bad = [
        {"kind": "meso", "parent_id": macro["id"], "name": "Out", "first_day": iso(t + timedelta(days=140)),
         "last_day": iso(t + timedelta(days=200))},  # outside its macro cycle
        {"kind": "meso", "name": "Orphan", "first_day": iso(t), "last_day": iso(t)},  # no macro cycle
        {"kind": "macro", "name": "Second", "first_day": iso(t), "last_day": iso(t + timedelta(days=5))},  # overlap
    ]
    for body in bad:
        r = a.post(f"{API}/training/cycles", json={"group_id": club.u12, **body})
        assert r.status_code in (400, 409) and r.json()["code"] in ("tr_cycle_parent", "tr_cycle_overlap"), body
    # the macro cycle cannot shrink past its meso cycle; deleting it takes the meso cycle along
    r = a.post(f"{API}/training/cycles", json={**macro, "last_day": iso(t + timedelta(days=5))})
    assert r.json()["code"] == "tr_cycle_children"
    ok(a.delete(f"{API}/training/cycles/{macro['id']}"))
    assert not ok(a.get(f"{API}/training/cycles", params={"group_id": club.u12}))["items"]
    assert meso["id"]


# --- feedback --------------------------------------------------------------------------------------------------------

def test_coach_feedback_and_done_minutes(club):
    a = club.a
    plan = club.plan(-7)
    future = club.plan(7)
    r = a.post(f"{API}/training/plans/{future['id']}/feedback", json={"rating": 4})
    assert r.status_code == 409 and r.json()["code"] == "tr_feedback_early"
    game = plan["items"][1]["id"]
    got = ok(a.post(f"{API}/training/plans/{plan['id']}/feedback", json={
        "rating": 4, "note": "loud", "worked": "the game", "done": [{"item_id": game, "done_minutes": 20}]}))
    assert got["reported"] and got["rating"] == 4 and got["items"][1]["done_minutes"] == 20
    # changing the plan afterwards keeps the done minutes of the kept part
    kept = ok(a.post(f"{API}/training/plans", json={**club.ref(-7), "id": plan["id"], "items": [
        {"id": game, "phase": "main", "exercise_id": club.game, "minutes": 30}]}))
    assert kept["items"][0]["done_minutes"] == 20
    cleared = ok(a.post(f"{API}/training/plans/{plan['id']}/feedback", json={"clear": True}))
    assert not cleared["reported"] and cleared["items"][0]["done_minutes"] is None


def test_participants_feedback_is_anonymous_and_limited(club):
    from app.models import AuditLog
    from app.training import public
    from app.training.models import TrAnswer

    a = club.a
    public.SENDS.clear()
    plan = club.plan(-7)
    r = a.post(f"{API}/training/plans/{plan['id']}/feedback-link")
    assert r.status_code == 409 and r.json()["code"] == "tr_feedback_off"  # off by default
    ok(a.patch(f"{API}/training/settings", json={"participant_feedback": True, "min_answers": 3}))
    token = ok(a.post(f"{API}/training/plans/{plan['id']}/feedback-link"))["path"].split("#")[1]
    c = make_client()

    def send(device, rating=4, **kw):
        return c.post(f"{API}/public/training/feedback", headers=PUBLIC,
                      json={"token": token, "device": device, "rating": rating, **kw})

    page = ok(c.post(f"{API}/public/training/feedback/page", headers=PUBLIC, json={"token": token}))
    assert page["group_name"] == "U12" and page["who"] == "both" and page["rating"] is None
    ok(send("device-aaaaaaaaaaaaaaaa", 5, comment="Fun"))
    ok(send("device-aaaaaaaaaaaaaaaa", 2, comment="Too   long"))  # the same device changes its answer
    ok(send("device-bbbbbbbbbbbbbbbb", 4))
    mine = ok(c.post(f"{API}/public/training/feedback/page", headers=PUBLIC,
                     json={"token": token, "device": "device-aaaaaaaaaaaaaaaa"}))
    assert (mine["rating"], mine["comment"]) == (2, "Too long")
    # below the set number nothing is shown, from it the average and the comments sorted by text
    hidden = ok(a.get(f"{API}/training/plans/{plan['id']}"))["answers"]
    assert hidden == {"count": 2, "shown": False, "average": None, "comments": []}
    assert send("device-cccccccccccccccc", 3, comment="see www.spam.example").json()["code"] \
        == "tr_feedback_no_links"
    ok(send("device-dddddddddddddddd", 3, website="http://bot"))  # the honeypot: accepted, nothing stored
    ok(send("device-cccccccccccccccc", 3, comment="ok"))
    shown = ok(a.get(f"{API}/training/plans/{plan['id']}"))["answers"]
    assert shown == {"count": 3, "shown": True, "average": 3.0, "comments": ["ok", "Too long"]}
    # nothing that names anyone: no device key, no address, no time of day; audit only field names
    with db.session() as s:
        rows = list(s.scalars(select(TrAnswer)))
        assert all(len(r.device_hash) == 64 and "device" not in r.device_hash for r in rows)
        assert all(r.created_on == iso(club.t) for r in rows)
        audit = [x for x in s.scalars(select(AuditLog).where(AuditLog.command == "training_feedback_send"))]
    assert audit and all("Fun" not in x.detail and "device-" not in x.detail and "testclient" not in x.detail
                         for x in audit)
    columns = set(TrAnswer.__table__.columns.keys())
    assert columns == {"id", "plan_id", "device_hash", "rating", "comment", "created_on"}
    # rate limit per address and hour (four sends so far counted; the refused and the bot's are not)
    for n in range(public.PER_ADDRESS - 4):
        ok(send(f"device-{n:016d}"))
    r = send("device-zzzzzzzzzzzzzzzz")
    assert r.status_code == 429 and r.json()["code"] == "tr_feedback_wait"
    # closing the link: the page is gone, answers stay
    public.SENDS.forgive("tr-feedback:link-ip:192.168.1.20")
    ok(a.delete(f"{API}/training/plans/{plan['id']}/feedback-link"))
    assert c.post(f"{API}/public/training/feedback/page", headers=PUBLIC, json={"token": token}).status_code == 404
    assert ok(a.get(f"{API}/training/plans/{plan['id']}"))["answers"]["count"] > 3


def test_feedback_link_ends_after_the_set_days(club):
    a = club.a
    ok(a.patch(f"{API}/training/settings", json={"participant_feedback": True, "feedback_days": 7}))
    old = club.plan(-14)
    r = a.post(f"{API}/training/plans/{old['id']}/feedback-link")
    assert r.status_code == 409 and r.json()["code"] == "tr_feedback_closed"
    recent = ok(a.post(f"{API}/training/plans/{club.plan(-7)['id']}/feedback-link"))
    assert recent["plan"]["feedback_link"]["open"] and recent["plan"]["feedback_link"]["until"]


# --- statistics ------------------------------------------------------------------------------------------------------

def test_statistics(club):
    a = club.a
    days = [-35, -28, -21, -14, -7]
    for n, d in enumerate(days):
        plan = club.plan(d, coach_member_id=club.coach)
        club.attend(d, n % 4 + 1)
        ok(a.post(f"{API}/training/plans/{plan['id']}/feedback", json={
            "rating": n % 4 + 1, "done": [{"item_id": plan["items"][1]["id"], "done_minutes": 25}] if n == 0 else []}))
    club.attend(-42, 2)  # a session with attendance and no plan
    club.plan(0)  # today's: held, not reported
    club.plan(7)  # ahead: not held
    st = ok(a.get(f"{API}/training/statistics", params={"first": iso(club.t - timedelta(days=50)),
                                                         "last": iso(club.t + timedelta(days=10))}))
    assert (st["plans"], st["not_held"], st["reported"]) == (6, 1, 5)
    assert (st["planned"], st["planned_reported"], st["done"]) == (240, 200, 195)
    cats = {r["key"]: r for r in st["categories"]}
    assert (cats["game"]["planned"], cats["game"]["done"]) == (180, 145)
    tags = {r["key"]: r["planned"] for r in st["tags"]}
    assert tags == {"ball": 180, "team": 180, "run": 60}  # case-insensitive, each tag once
    group = next(g for g in st["groups"] if g["group_id"] == club.u12)
    # present 1,2,3,4,1 with ratings 1,2,3,4,1: perfectly correlated; the session without a plan had 2
    assert (group["sessions"], group["with_plan"], group["correlation"]) == (6, 5, 1.0)
    assert group["present_with_plan"] == 2.2 and group["present_without_plan"] == 2.0
    coach = next(c for c in st["coaches"] if c["member_id"] == club.coach)
    assert (coach["plans"], coach["reported"], coach["rating"]) == (5, 5, 2.2)
    assert sum(m["ratings"] for m in st["months"]) == 5
    only = ok(a.get(f"{API}/training/statistics", params={"first": iso(club.t - timedelta(days=50)),
                                                           "coach_member_id": club.coach}))
    assert only["plans"] == 5
    assert a.get(f"{API}/training/statistics", params={"first": "2020-01-01"}).json()["code"] == "tr_bad_period"


# --- the coach's link ------------------------------------------------------------------------------------------------

def test_coach_plans_own_groups_within_the_window(club):
    call = coach_call(coach_link(club))
    start = ok(call("start"))
    assert start["training"] and [g["name"] for g in start["groups"]] == ["U12"]
    listed = ok(call("training"))
    assert all(r["group_id"] == club.u12 for r in listed["items"]) and "warmup" in listed["phases"]
    ref = club.ref()
    plan = ok(call("training/plan/save", **ref, items=[{"phase": "main", "exercise_id": club.game, "minutes": 25}]))
    assert plan["coach_name"] == "Carla Coach"
    ok(call("training/feedback", plan_id=plan["id"], rating=5))
    # another group, a day out of the window, a plan of another group by id
    other = {"group_id": club.chess, "day": iso(club.t), "start_time": "18:00", "end_time": "19:00"}
    assert call("training/plan/save", **other).json()["code"] == "tr_not_own_group"
    far = club.ref(28)
    assert call("training/plan/save", **far).json()["code"] == "tr_coach_window"
    chess_plan = ok(club.a.post(f"{API}/training/plans", json=other))
    assert call("training/feedback", plan_id=chess_plan["id"], rating=1).json()["code"] == "tr_not_own_group"
    # the library and one exercise with its picture as data
    ok(club.a.post(f"{API}/training/exercises", json={"id": club.game, "title": "Small game", "picture": _png()}))
    ex = ok(call("training/exercise", id=club.game))
    assert ex["picture_data"].startswith("data:image/jpeg;base64,")
    assert [x["title"] for x in ok(call("training/exercises", q="small"))["items"]] == ["Small game"]
    # copying the week before (today's plan into next week's session)
    copied = ok(call("training/plan/copy", **club.ref(7), source="last_week"))
    assert [i["title"] for i in copied["items"]] == ["Small game"] and copied["coach_name"] == "Carla Coach"
    # the club switches the part off
    ok(club.a.patch(f"{API}/training/settings", json={"coach_access": False}))
    assert not ok(call("start"))["training"]
    assert call("training").json()["code"] == "tr_coach_off"


def test_coach_link_with_only_training_on(club):
    ok(club.a.patch(f"{API}/club/modules", json={"attendance": False}))
    call = coach_call(coach_link(club))
    start = ok(call("start"))
    assert start["training"] and not start["attendance"]
    rows = ok(call("training"))["items"]
    assert rows == []  # without the attendance lists only free plans are listed
    ok(call("training/plan/save", group_id=club.u12, day=iso(club.t), start_time="17:00", end_time="18:00",
            items=[{"phase": "main", "title": "Game"}]))
    assert len(ok(call("training"))["items"]) == 1
    ok(club.a.patch(f"{API}/club/modules", json={"training": False}))
    assert call("start").status_code == 409


def test_coach_participant_link(club):
    call = coach_call(coach_link(club))
    plan = ok(call("training/plan/save", **club.ref(), items=[{"phase": "main", "title": "Game"}]))
    assert call("training/feedback-link", plan_id=plan["id"]).json()["code"] == "tr_feedback_off"
    ok(club.a.patch(f"{API}/training/settings", json={"participant_feedback": True}))
    made = ok(call("training/feedback-link", plan_id=plan["id"]))
    assert made["path"].startswith("/feedback#") and made["plan"]["feedback_link"]["open"]
    closed = ok(call("training/feedback-link", plan_id=plan["id"], close=True))
    assert closed["path"] == "" and not closed["plan"]["feedback_link"]["open"]


def test_deleted_coach_stays_as_deleted_person(club):
    plan = club.plan(-7, coach_member_id=club.coach)
    ok(club.a.post(f"{API}/training/plans/{plan['id']}/feedback", json={"rating": 3}))
    assert [x["name"] for x in plan["leaders"]] == ["Carla Coach"] and plan["coach_name"] == "Carla Coach"
    assert club.plan(0, coach_member_id=club.kids[0], status=400)["code"] == "tr_not_a_coach"
    ok(delete_member(club.a, club.coach))
    kept = ok(club.a.get(f"{API}/training/plans/{plan['id']}"))
    assert kept["coach_member_id"] is None and kept["coach_name"] == "(deleted person)"
    st = ok(club.a.get(f"{API}/training/statistics", params={"first": iso(club.t - timedelta(days=10))}))
    assert [c["name"] for c in st["coaches"]] == ["(deleted person)"]


def test_deleting_a_group_takes_its_plans(club):
    plan = club.plan(7)
    ok(club.a.delete(f"{API}/groups/{club.u12}"))
    assert club.a.get(f"{API}/training/plans/{plan['id']}").status_code == 404


def test_settings_lists(club):
    a = club.a
    assert a.patch(f"{API}/training/settings", json={"phases": ["A", "a"]}).json()["code"] == "tr_bad_list"
    assert a.patch(f"{API}/training/settings", json={"phases": []}).json()["code"] == "tr_bad_list"
    got = ok(a.patch(f"{API}/training/settings", json={"phases": ["Start", "Middle"], "min_answers": 5}))
    assert got["phases"] == ["Start", "Middle"] and got["min_answers"] == 5
    assert club.plan(items=[{"phase": "Start", "title": "Go"}])["items"][0]["phase"] == "Start"


def test_every_text_has_every_language():
    import re
    from pathlib import Path

    from app import i18n
    from app.training.messages import MESSAGES

    for code, texts in MESSAGES.items():
        assert set(texts) - {"de@du"} == set(i18n.LANGUAGES), code
        assert i18n.member_facing(code), code  # coaches and participants read them: checked by test_owntexts
    source = "\n".join(p.read_text() for p in Path(__file__).parents[1].glob("app/training/*.py"))
    for code in set(re.findall(r'CommandError\(\s*"(tr_[a-z_]+)"', source)) | set(
            re.findall(r'message\(\s*"(tr_[a-z_]+)"', source)):
        assert code in MESSAGES, code


def test_errors_follow_the_clubs_address_form(club):
    token = coach_link(club)
    body = {"token": token, "pin": "", "group_id": club.chess, "day": iso(club.t), "start_time": "18:00",
            "end_time": "19:00"}

    def detail():
        r = make_client().post(f"{API}/public/coach/training/plan/save", json=body,
                               headers={**PUBLIC, "Accept-Language": "de"})
        assert r.json()["code"] == "tr_not_own_group"
        return r.json()["detail"]

    assert "Ihrer Gruppen" in detail()
    ok(club.a.patch(f"{API}/club/texts", json={"address": "du"}))
    assert "deiner Gruppen" in detail()


def test_audit_without_values(club):
    from app.models import AuditLog

    club.exercise(title="Secret drill", description="hidden words", tags=["covert"])
    plan = club.plan(-7, note="sprained ankle")
    ok(club.a.post(f"{API}/training/plans/{plan['id']}/feedback", json={"rating": 2, "note": "tears"}))
    with db.session() as s:
        rows = list(s.scalars(select(AuditLog).where(AuditLog.command.like("training%"))))
    assert {r.command for r in rows} >= {"training_exercise_save", "training_plan_save", "training_feedback_save"}
    for r in rows:
        for value in ("Secret", "hidden", "covert", "sprained", "tears"):
            assert value not in f"{r.target} {r.detail}", (r.command, value)


def test_demo_terms_are_translated():
    """The German demo club shows German tags and equipment (they are plain text, not keys the web app translates)."""
    from app.training.demo import EXERCISES, TERMS

    used = {t for e in EXERCISES for t in [*e[7], *e[8].split(", ")] if t}
    assert used <= set(TERMS["de"])
