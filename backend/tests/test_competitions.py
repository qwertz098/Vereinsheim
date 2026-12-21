"""Competitions: the pure rules (age classes across the turn of the year, typed results, order, ties, personal bests,
seasons), entering through the administration and the coach's link (scope by the event day's group, days after),
teams, evaluations and records, files, results on the website by consent, deleted and archived members, the calendar
link that never duplicates, the module switch."""

from datetime import date, timedelta
from io import BytesIO

import pytest

from app.competitions import rules
from app.dates import today

from .conftest import make_client

API = "/api/v1"
PUBLIC = {"X-Vereinsheim-Site": "public"}


def ok(r, status=200):
    assert r.status_code == status, r.text
    return r.json()


def iso(d: date) -> str:
    return d.isoformat()


# --- pure rules ------------------------------------------------------------------------------------------------------

def test_age_class_by_year_changes_at_the_turn_of_the_year():
    classes = rules.DEFAULT_CLASSES
    born = "2015-12-31"
    # the federations' rule: the year of the competition minus the year of birth, whatever the birthday
    assert rules.age_class(classes, born, date(2026, 12, 31), "year") == "U12"  # 11
    assert rules.age_class(classes, born, date(2027, 1, 1), "year") == "U14"  # 12
    # by the exact age the birthday counts: still 10 on 30 December, 11 on 31 December
    assert rules.age_class(classes, born, date(2026, 12, 30), "day") == "U12"
    assert rules.age_class(classes, "2016-01-01", date(2026, 12, 31), "day") == "U12"  # 10
    assert rules.age_class(classes, "2016-01-01", date(2026, 12, 31), "year") == "U12"  # 10
    assert rules.age_class(classes, None, date(2026, 1, 1), "year") == ""
    assert rules.age_class(classes, "1950-05-05", date(2026, 1, 1), "year") == "Masters"
    assert rules.age_class([rules.AgeClass("Kids", 6, 9)], "2000-01-01", date(2026, 1, 1), "year") == ""


def test_typed_results_are_kept_exactly():
    assert rules.parse("12.34", "time", 2) == 12340
    assert rules.parse("12,34", "time", 2) == 12340
    assert rules.parse("1:02.35", "time", 2) == 62350
    assert rules.parse("1:02:03", "time", 0) == 3723000
    assert rules.parse("5,43", "distance", 2) == 5430
    assert rules.parse("38", "points", 2) == 38000
    for bad, measure, decimals in (("1:60", "time", 0), ("abc", "points", 2), ("1.2.3", "number", 2),
                                   ("-3", "points", 1), ("1:61:00", "time", 0)):
        with pytest.raises(ValueError, match="format"):
            rules.parse(bad, measure, decimals)  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="decimals"):
        rules.parse("12.345", "time", 2)  # refused, never rounded
    with pytest.raises(ValueError):
        rules.parse("3", "place", 0)
    assert rules.format_value(62350, "time", 2) == "1:02.35"
    assert rules.format_value(62350, "time", 2, "de") == "1:02,35"
    assert rules.format_value(3723000, "time", 0) == "1:02:03"
    assert rules.format_value(9870, "time", 2) == "9.87"
    assert rules.format_value(5430, "distance", 2, "de") == "5,43"
    assert rules.format_value(None, "time", 2) == ""
    assert rules.parse(rules.format_value(62350, "time", 2, "de"), "time", 2) == 62350  # round trip


def test_order_of_a_result_list_and_ties():
    lower = [("started", None, 12000), ("started", None, 11000), ("dns", None, None), ("started", None, 11000),
             ("dsq", None, 10000), ("planned", None, None)]
    order = sorted(range(len(lower)), key=lambda i: rules.result_key(*lower[i], "lower"))
    assert order == [1, 3, 0, 4, 2, 5]  # equal times next to each other, disqualified after, then not started
    higher = [("started", None, 30000), ("started", None, 38000)]
    assert sorted(range(2), key=lambda i: rules.result_key(*higher[i], "higher")) == [1, 0]  # points: more is better
    placed = [("started", 3, 1000), ("started", 1, 9000), ("started", None, 1)]
    assert sorted(range(3), key=lambda i: rules.result_key(*placed[i], "lower")) == [1, 0, 2]  # the place first
    assert rules.medal("started", 3) == 3 and rules.medal("started", 4) == 0 and rules.medal("dsq", 1) == 0


def test_personal_bests_need_a_strictly_better_result():
    r = rules.Result
    results = [r(1, "2026-01-01", 30000), r(2, "2026-02-01", 31000), r(3, "2026-03-01", 29000),
               r(4, "2026-04-01", 29000), r(5, "2026-04-01", 28000)]
    assert rules.personal_bests(results, "lower") == {1, 3, 5}  # the equal one (4) is no new best
    assert rules.personal_bests(results, "higher") == {1, 2}


def test_seasons():
    assert rules.season(2026, 1) == (date(2026, 1, 1), date(2026, 12, 31), "2026")
    assert rules.season(2026, 8) == (date(2026, 8, 1), date(2027, 7, 31), "2026/27")
    assert rules.season_of(date(2027, 3, 1), 8) == 2026 and rules.season_of(date(2027, 9, 1), 8) == 2027


# --- a club ----------------------------------------------------------------------------------------------------------

class Club:
    def __init__(self, admin):
        self.a = admin
        ok(admin.patch(f"{API}/club/modules", json={"competitions": True}))
        self.u12 = ok(admin.post(f"{API}/groups", json={"name": "U12"}))["id"]
        self.chess = ok(admin.post(f"{API}/groups", json={"name": "Chess"}))["id"]
        self.coach = self.member("Carla", "Coach", "1990-05-01", self.u12, "coach")
        self.kim = self.member("Kim", "Kid", "2015-12-31", self.u12)
        self.ada = self.member("Ada", "Adult", "1996-03-01", self.u12)
        self.otto = self.member("Otto", "Other", "2014-06-01", self.chess)
        self.sprint = self.discipline(name="60 m", measure="time", decimals=2)
        self.gym = self.discipline(name="All-round", measure="points", unit="P", decimals=2)
        self.relay = self.discipline(name="Relay", measure="time", decimals=2, team=True)

    def member(self, first, last, birth, group, role="participant", joined="2020-01-01"):
        return ok(self.a.post(f"{API}/members", json={
            "first_name": first, "last_name": last, "birth_date": birth, "joined_on": joined,
            "groups": [{"group_id": group, "role": role, "since": joined}]}))["id"]

    def discipline(self, **kw):
        return ok(self.a.post(f"{API}/competitions/disciplines", json=kw))["id"]

    def event(self, name="Meet", day=None, group=None, **kw):
        return ok(self.a.post(f"{API}/competitions/events", json={
            "name": name, "start_date": iso(day or today() - timedelta(days=3)), "group_id": group or self.u12,
            **kw}))

    def entry(self, event_id, status=200, **kw):
        r = self.a.post(f"{API}/competitions/entries", json={"event_id": event_id, **kw})
        assert r.status_code == status, r.text
        return r.json()


@pytest.fixture
def club(admin):
    return Club(admin)


def export(client, headers=None, **params):
    """A file of competitions: asked for, made in the background, fetched once (review, finding 12)."""
    from app import worker

    job = ok(client.post(f"{API}/competitions/export", json=params, headers=headers or {}))
    assert worker.wait(20)
    r = client.get(f"{API}/competitions/downloads/{job['target_id']}", headers=headers or {})
    assert r.status_code == 200, r.text
    return r


def by_name(event):
    return {x["name"]: x for x in event["items"]}


# --- the module ------------------------------------------------------------------------------------------------------

def test_off_by_default_and_refused(admin):
    r = admin.get(f"{API}/competitions/events")
    assert r.status_code == 409 and r.json()["code"] == "module_off"
    assert admin.get(f"{API}/public/club/modules").json()["competitions"] is False


def test_entries_results_age_classes_and_order(club):
    e = club.event(day=date(2026, 12, 31))
    for who, result, place in ((club.kim, "9.87", 1), (club.ada, "9.87", 1), (club.coach, "10.50", 3)):
        e = club.entry(e["id"], member_id=who, discipline_id=club.sprint, state="started", result=result,
                       place=place, fee=500)
    rows = by_name(e)
    assert rows["Kim Kid"]["age_class"] == "U12" and rows["Ada Adult"]["age_class"] == "Senior"
    assert rows["Kim Kid"]["result"] == "9.87" and rows["Kim Kid"]["value"] == 9870
    assert [x["medal"] for x in e["items"]] == [1, 1, 3]  # a shared first place counts for both
    assert e["medals"] == [2, 0, 1] and e["fees"] == 1500 and e["entries"] == 3
    # the first day moves into the next year: the classes worked out from birth dates follow
    moved = ok(club.a.post(f"{API}/competitions/events", json={
        "id": e["id"], "name": "Meet", "start_date": "2027-01-01", "group_id": club.u12}))
    assert by_name(moved)["Kim Kid"]["age_class"] == "U14"
    # set by hand, it stays
    kim = by_name(moved)["Kim Kid"]
    club.entry(e["id"], id=kim["id"], member_id=club.kim, discipline_id=club.sprint, state="started",
               result="9.87", place=1, age_class="U12")
    back = ok(club.a.post(f"{API}/competitions/events", json={
        "id": e["id"], "name": "Meet", "start_date": "2026-12-30", "group_id": club.u12}))
    assert by_name(back)["Kim Kid"]["age_class"] == "U12" and by_name(back)["Kim Kid"]["age_class_by_hand"]


def test_entry_checks(club):
    e = club.event()["id"]
    assert club.entry(e, 400, member_id=club.kim, discipline_id=club.sprint, state="registered",
                      result="9.5")["code"] == "comp_result_needs_start"
    assert club.entry(e, 400, member_id=club.kim, discipline_id=club.sprint, state="started",
                      result="9.555")["code"] == "comp_too_many_decimals"
    assert club.entry(e, 400, member_id=club.kim, discipline_id=club.sprint, state="started",
                      result="fast")["code"] == "comp_bad_result"
    assert club.entry(e, 400, member_id=club.kim, discipline_id=club.relay)["code"] == "comp_team_discipline"
    assert club.entry(e, 400, discipline_id=club.sprint)["code"] == "comp_one_entrant"
    club.entry(e, member_id=club.kim, discipline_id=club.sprint)
    assert club.entry(e, 409, member_id=club.kim, discipline_id=club.sprint)["code"] == "comp_entry_duplicate"
    club.entry(e, member_id=club.kim, discipline_id=club.sprint, category="Indoor")  # another category is another start
    late = club.member("Lea", "Late", "2015-01-01", club.u12, joined=iso(today()))
    assert club.entry(e, 400, member_id=late, discipline_id=club.sprint)["code"] == "comp_not_eligible"
    # a used discipline keeps how it measures and is switched off instead of deleted
    r = club.a.post(f"{API}/competitions/disciplines", json={"id": club.sprint, "name": "60 m", "measure": "points"})
    assert r.json()["code"] == "comp_discipline_used"
    assert club.a.delete(f"{API}/competitions/disciplines/{club.sprint}").json()["code"] == "comp_discipline_used"
    ok(club.a.post(f"{API}/competitions/disciplines", json={"id": club.sprint, "name": "60 m sprint", "active": False}))
    assert club.entry(e, 400, member_id=club.ada, discipline_id=club.sprint)["code"] == "comp_unknown_discipline"
    assert club.a.post(f"{API}/competitions/events", json={
        "name": "X", "start_date": "2026-05-02", "end_date": "2026-05-01"}).json()["code"] == "comp_bad_dates"
    assert club.a.post(f"{API}/competitions/events", json={
        "name": "X", "start_date": "2026-05-02", "kind": "Quidditch"}).json()["code"] == "comp_unknown_choice"


def test_personal_bests_history_and_records(club):
    days = [today() - timedelta(days=d) for d in (300, 200, 100, 50)]
    results = {club.kim: ["10.20", "9.90", "9.90", "9.80"], club.ada: ["9.70", "9.95", "9.60", "9.75"]}
    for i, d in enumerate(days):
        e = club.event(name=f"Meet {i}", day=d)["id"]
        for who, values in results.items():
            club.entry(e, member_id=who, discipline_id=club.sprint, state="started", result=values[i],
                       place=1 if who == club.ada else 2)
    h = ok(club.a.get(f"{API}/competitions/members/{club.kim}"))
    assert [x["pb"] for x in h["items"]] == [True, False, True, True]  # newest first; the equal 9.90 is no best
    assert h["bests"][0]["result"] == "9.80" and h["bests"][0]["starts"] == 4 and h["medals"] == [0, 4, 0]
    recs = ok(club.a.get(f"{API}/competitions/records"))["items"]
    senior = next(r for r in recs if r["age_class"] == "Senior")
    assert senior["result"] == "9.60" and senior["holders"][0]["name"] == "Ada Adult"
    u12 = [r for r in recs if r["age_class"] == "U12"]
    assert len(u12) == 1 and u12[0]["result"] == "9.80"
    # a tie for the record: both are listed, the first who set it first
    e = club.event(name="Tie", day=today() - timedelta(days=1))["id"]
    tie = club.member("Tia", "Tie", "1995-01-01", club.u12)
    club.entry(e, member_id=tie, discipline_id=club.sprint, state="started", result="9.60")
    senior = next(r for r in ok(club.a.get(f"{API}/competitions/records"))["items"] if r["age_class"] == "Senior")
    assert [(h["name"], h["first"]) for h in senior["holders"]] == [("Ada Adult", True), ("Tia Tie", False)]
    # points: higher is better
    e = club.event(name="Gym", day=today() - timedelta(days=2))["id"]
    club.entry(e, member_id=club.kim, discipline_id=club.gym, state="started", result="38,5")
    club.entry(e, member_id=club.ada, discipline_id=club.gym, state="started", result="37.25")
    detail = ok(club.a.get(f"{API}/competitions/events/{e}"))
    assert [x["name"] for x in detail["items"]] == ["Kim Kid", "Ada Adult"]  # 38.5 points before 37.25
    gym = [r for r in ok(club.a.get(f"{API}/competitions/records"))["items"] if r["discipline_name"] == "All-round"]
    assert [(r["overall"], r["age_class"], r["result"]) for r in gym] == [
        (True, "", "38.50"), (False, "U12", "38.50"), (False, "Senior", "37.25")]


def test_teams_evaluation_and_files(club):
    e = club.event(name="Relay day")
    team = ok(club.a.post(f"{API}/competitions/teams", json={"event_id": e["id"], "name": "U12 A",
                                                               "group_id": club.u12, "from_group": True}))
    t = team["teams"][0]
    assert {p["name"] for p in t["members"]} == {"Kim Kid", "Ada Adult"}  # participants only, not the coach
    e = club.entry(e["id"], team_id=t["id"], discipline_id=club.relay, state="started", place=1, result="45.10")
    assert e["items"][0]["name"] == "U12 A" and e["items"][0]["medal"] == 1 and not e["items"][0]["pb"]
    assert club.entry(e["id"], 400, team_id=t["id"], discipline_id=club.sprint)["code"] == "comp_single_discipline"
    club.entry(e["id"], member_id=club.kim, discipline_id=club.sprint, state="started", place=2, result="9.9")
    ev = ok(club.a.get(f"{API}/competitions/evaluation", params={"group_id": club.u12}))
    assert ev["competitions"] == 1 and ev["starts"] == 2 and ev["medals"] == [1, 1, 0] and ev["people"] == 2
    ranking = {r["name"]: r for r in ev["ranking"]}
    assert ranking["Kim Kid"]["medals"] == [1, 1, 0] and ranking["Kim Kid"]["pbs"] == 1
    assert ranking["Ada Adult"]["medals"] == [1, 0, 0]  # the team's gold counts for each of its people
    assert ev["ranking"][0]["name"] == "Kim Kid"
    h = ok(club.a.get(f"{API}/competitions/members/{club.ada}"))
    assert h["items"][0]["via_team"] and h["medals"] == [1, 0, 0]
    assert ok(club.a.get(f"{API}/competitions/evaluation", params={"group_id": club.chess}))["starts"] == 0
    from openpyxl import load_workbook

    for what in ("results", "records", "ranking"):
        r = export(club.a, what=what)
        sheet = load_workbook(BytesIO(r.content)).active
        assert sheet is not None and sheet.max_row >= 2
    csv = export(club.a, headers={"Accept-Language": "de"}, format="csv", what="results")
    text = csv.content.decode("utf-8-sig")
    assert "Wettkampf" in text and "gestartet" in text and "Relay day" in text


def test_deleted_member_stays_as_deleted_person(club):
    e = club.event()["id"]
    club.entry(e, member_id=club.ada, discipline_id=club.sprint, state="started", result="9.50", place=1)
    team = ok(club.a.post(f"{API}/competitions/teams", json={"event_id": e, "name": "Duo",
                                                               "member_ids": [club.ada, club.kim]}))
    ok(club.a.request("DELETE", f"{API}/members/{club.ada}", json={"confirm": "Ada Adult"}))
    detail = ok(club.a.get(f"{API}/competitions/events/{e}"))
    gone = next(x for x in detail["items"] if x["discipline_id"] == club.sprint)
    assert gone["member_id"] is None and gone["forgotten"] and gone["name"] == "" and gone["medal"] == 1
    assert [p["name"] for p in next(t for t in detail["teams"] if t["id"] == team["teams"][0]["id"])["members"]] \
        == ["Kim Kid"]
    rec = ok(club.a.get(f"{API}/competitions/records"))["items"][0]
    assert rec["holders"][0]["forgotten"] and rec["result"] == "9.50"  # records keep the anonymised result
    text = export(club.a, format="csv", what="records").content.decode()
    assert "(deleted person)" in text and "Ada" not in text


def test_archived_member_is_not_entered_anew(club):
    from app import db
    from app.models import Member

    e = club.event()["id"]
    club.entry(e, member_id=club.ada, discipline_id=club.sprint)
    with db.session(write=True) as s:
        s.get(Member, club.ada).archived_on = iso(today())
    assert club.entry(e, 400, member_id=club.ada, discipline_id=club.gym)["code"] == "comp_not_eligible"
    detail = ok(club.a.get(f"{API}/competitions/events/{e}"))
    assert detail["items"][0]["archived"]  # the earlier entry keeps its person
    assert not ok(club.a.get(f"{API}/competitions/people", params={"event_id": e, "q": "Ada"}))["items"]
    assert ok(club.a.get(f"{API}/competitions/people", params={"event_id": e, "q": "kim"}))["items"][0]["groups"] \
        == ["U12"]


# --- the coach's link ------------------------------------------------------------------------------------------------

def link(club):
    return ok(club.a.post(f"{API}/coaches", json={"member_id": club.coach}))["path"].split("#")[1]


def coach_call(token):
    c = make_client()

    def call(_path, **body):
        return c.post(f"{API}/public/coach/{_path}", json={"token": token, **body}, headers=PUBLIC)

    return call


def test_coach_enters_results_of_own_group_only(club):
    mine = club.event(name="Mine")["id"]
    other = club.event(name="Other", group=club.chess)["id"]
    call = coach_call(link(club))
    start = ok(call("start"))
    assert start["competitions"] and start["groups"][0]["name"] == "U12"
    listed = ok(call("competitions"))
    assert [x["name"] for x in listed["items"]] == ["Mine"] and listed["items"][0]["editable"]
    detail = ok(call("competition", event_id=mine))
    assert {p["name"] for p in detail["roster"]} == {"Carla Coach", "Kim Kid", "Ada Adult"}
    assert "birth_date" not in str(detail)
    assert call("competition", event_id=other).json()["code"] == "comp_not_own_group"
    saved = ok(call("competition/entry", event_id=mine, member_id=club.kim, discipline_id=club.sprint,
                    state="started", result="9.9", place=1))
    assert saved["items"][0]["name"] == "Kim Kid"
    r = call("competition/entry", event_id=mine, member_id=club.otto, discipline_id=club.sprint)
    assert r.status_code == 400 and r.json()["code"] == "comp_not_in_group"  # not in the group on that day
    assert call("competition/entry", event_id=other, member_id=club.otto).json()["code"] == "comp_not_own_group"
    team = ok(call("competition/team", event_id=mine, name="Kids", from_group=True))
    assert team["teams"][0]["members"]
    assert call("competition/team", event_id=mine, name="Mixed", member_ids=[club.otto]).json()["code"] \
        == "comp_not_in_group"
    # coaches add competitions for their own groups only, and never publish
    new = ok(call("competition/save", name="Coach's cup", start_date=iso(today() + timedelta(days=5)),
                  group_id=club.u12))
    assert new["editable"] and new["name"] == "Coach's cup"
    assert call("competition/save", name="X", start_date=iso(today()), group_id=club.chess).json()["code"] \
        == "comp_not_own_group"
    assert call("competition/save", name="X", start_date=iso(today()), group_id=club.u12,
                results_public=True).status_code == 422
    stats = ok(call("competition/statistics"))
    g = stats["groups"][0]
    assert g["name"] == "U12" and g["starts"] == 1 and g["medals"] == [1, 0, 0]
    assert g["ranking"][0]["name"] == "Kim Kid"


def test_coach_window_and_settings(club):
    old = club.event(name="Long ago", day=today() - timedelta(days=40))["id"]
    call = coach_call(link(club))
    item = ok(call("competitions"))["items"][0]
    assert not item["editable"]
    r = call("competition/entry", event_id=old, member_id=club.kim, discipline_id=club.sprint)
    assert r.status_code == 403 and r.json()["code"] == "comp_coach_too_old"
    ok(club.a.patch(f"{API}/competitions/settings", json={"coach_days": 60}))
    ok(call("competition/entry", event_id=old, member_id=club.kim, discipline_id=club.sprint))
    ok(club.a.patch(f"{API}/competitions/settings", json={"coach_events": False}))
    assert call("competition/save", name="X", start_date=iso(today()), group_id=club.u12).json()["code"] \
        == "comp_coach_no_events"
    ok(club.a.patch(f"{API}/competitions/settings", json={"coach_entries": False}))
    assert call("competitions").json()["code"] == "comp_coach_off"


def test_coach_link_with_only_competitions_on(club):
    token = link(club)
    ok(club.a.patch(f"{API}/club/modules", json={"attendance": False, "homepage": False}))
    call = coach_call(token)
    start = ok(call("start"))
    assert start["competitions"] and not start["attendance"]
    assert call("sessions").json()["code"] == "module_off"  # the attendance part stays closed
    ok(call("competitions"))
    ok(club.a.patch(f"{API}/club/modules", json={"competitions": False}))
    r = call("start")
    assert r.status_code == 409 and r.json()["code"] == "module_off"
    assert call("competitions").json()["code"] == "module_off"


# --- settings, website ----------------------------------------------------------------------------------------------

def test_settings_lists_and_classes(club):
    s = ok(club.a.get(f"{API}/competitions/settings"))
    assert s["kinds"][0] == "league" and s["age_classes"][0]["name"] == "U8" and not s["results_ok"]
    bad = club.a.patch(f"{API}/competitions/settings", json={"kinds": ["Cup", "cup"]})
    assert bad.json()["code"] == "comp_bad_list"
    bad = club.a.patch(f"{API}/competitions/settings", json={"age_classes": [{"name": "A", "min_age": 9,
                                                                               "max_age": 8}]})
    assert bad.json()["code"] == "comp_bad_classes"
    ok(club.a.patch(f"{API}/competitions/settings", json={
        "kinds": ["Cup"], "age_classes": [{"name": "Kids", "max_age": 13}, {"name": "Adults", "min_age": 14}],
        "season_start": 8}))
    e = club.event(kind="Cup", day=date(2026, 9, 1))
    e = club.entry(e["id"], member_id=club.kim, discipline_id=club.sprint)
    assert e["items"][0]["age_class"] == "Kids"
    lst = ok(club.a.get(f"{API}/competitions/events", params={"season": 2026}))
    assert lst["season_name"] == "2026/27" and len(lst["items"]) == 1
    assert ok(club.a.get(f"{API}/competitions/seasons"))["season_start"] == 8


def test_results_on_the_website_by_consent_and_calendar_link(club):
    a = club.a
    ok(a.patch(f"{API}/club/modules", json={"homepage": True}))
    e = club.event(name="Town run", results_public=True)
    for who, result in ((club.kim, "9.9"), (club.ada, "9.8"), (club.coach, "11.0")):
        club.entry(e["id"], member_id=who, discipline_id=club.sprint, state="started", result=result)
    club.entry(e["id"], member_id=club.otto, discipline_id=club.gym, state="registered")
    # make the date from the competition: a draft; asking again links the same one, never a second
    linked = ok(a.post(f"{API}/competitions/events/{e['id']}/calendar", json={"create": True}))
    hp = linked["calendar"]
    assert hp["title"] == "Town run" and hp["status"] == "draft"
    assert a.post(f"{API}/competitions/events/{e['id']}/calendar",
                  json={"create": True}).json()["code"] == "comp_calendar_linked"
    other = club.event(name="Town run", day=date.fromisoformat(e["start_date"]))
    again = a.post(f"{API}/competitions/events/{other['id']}/calendar", json={"create": True})
    assert again.json()["code"] == "comp_calendar_taken"  # the same title and day: that date, which is taken
    events = ok(a.get(f"{API}/homepage/events", params={"start": e["start_date"], "end": e["start_date"]}))["items"]
    assert len(events) == 1
    choices = ok(a.get(f"{API}/competitions/events/{other['id']}/calendar"))["items"]
    assert choices[0]["taken"]
    # not public while a draft
    public = make_client()
    assert public.get(f"{API}/public/competitions/results/{hp['id']}", headers=PUBLIC).status_code == 404
    ok(a.post(f"{API}/homepage/status", json={"kind": "event", "id": hp["id"], "status": "published",
                                              "updated_at": events[0]["updated_at"]}))
    shown = ok(public.get(f"{API}/public/competitions/results/{hp['id']}", headers=PUBLIC))
    assert shown["shown"] and len(shown["items"]) == 3  # only who started
    assert all(x["name"] == "" for x in shown["items"])  # no topic chosen: nobody is named
    settings = ok(a.post(f"{API}/competitions/settings/topic/from-template", json={}))
    assert settings["results_topic"] == "results_public" and settings["results_ok"]
    text_id = next(t["id"] for t in ok(a.get(f"{API}/consents/texts"))["items"] if t["topic"] == "results_public")
    ok(a.post(f"{API}/members/{club.kim}/consents", json={"answers": {str(text_id): True}}))
    ok(a.post(f"{API}/members/{club.ada}/consents", json={"answers": {str(text_id): False}}))
    shown = ok(make_client().get(f"{API}/public/competitions/results/{hp['id']}", headers=PUBLIC))
    # by time: Ada said no, Kim is named, the coach was not asked
    assert [(x["name"], x["age_class"]) for x in shown["items"]] == [("", "Senior"), ("Kim Kid", "U12"),
                                                                       ("", "Masters")]
    assert "birth" not in str(shown) and "member_id" not in str(shown)
    # results not ticked: the date shows none
    ok(a.post(f"{API}/competitions/events", json={"id": e["id"], "name": "Town run", "start_date": e["start_date"],
                                                   "group_id": club.u12, "results_public": False}))
    assert not ok(make_client().get(f"{API}/public/competitions/results/{hp['id']}", headers=PUBLIC))["shown"]
    ok(a.patch(f"{API}/club/modules", json={"competitions": False}))
    assert make_client().get(f"{API}/public/competitions/results/{hp['id']}", headers=PUBLIC).status_code == 404


def test_no_command_fails_with_the_module_on(admin):
    """Like the registry's check with the module off: every command with empty or odd input answers 4xx, never
    500, once competitions (and the website) are on."""
    from .test_registry import ADMIN_COMMANDS, PUBLIC_COMMANDS, call

    Club(admin)
    ok(admin.patch(f"{API}/club/modules", json={"homepage": True}))
    failed = []
    for cmd in [*ADMIN_COMMANDS, *PUBLIC_COMMANDS]:
        if cmd.tags[0] != "competitions":
            continue
        for bogus in (False, True):
            r = call(admin, cmd, bogus=bogus)
            if r.status_code >= 500:
                failed.append((cmd.name, bogus, r.status_code))
    assert failed == []


def test_currency_change_converts_fees(club):
    e = club.event()["id"]
    club.entry(e, member_id=club.kim, discipline_id=club.sprint, fee=1250)
    ok(club.a.put(f"{API}/club/currency", json={"currency": "JPY"}))
    assert ok(club.a.get(f"{API}/competitions/events/{e}"))["items"][0]["fee"] == 13  # 12.50 -> 13 yen


def test_coach_scope_is_the_group_on_the_competition_day(club):
    """Who is in the group on the first day counts, not who is in it today (like the attendance lists)."""
    e = club.event(name="Before", day=today() - timedelta(days=10))["id"]
    newcomer = ok(club.a.post(f"{API}/members", json={
        "first_name": "Nina", "last_name": "New", "birth_date": "2015-02-02", "joined_on": "2020-01-01",
        "groups": [{"group_id": club.u12, "role": "participant", "since": iso(today() - timedelta(days=2))}]}))["id"]
    call = coach_call(link(club))
    roster = {p["name"] for p in ok(call("competition", event_id=e))["roster"]}
    assert "Nina New" not in roster and "Kim Kid" in roster
    r = call("competition/entry", event_id=e, member_id=newcomer, discipline_id=club.sprint)
    assert r.json()["code"] == "comp_not_in_group"
    later = club.event(name="After", day=today())["id"]
    ok(call("competition/entry", event_id=later, member_id=newcomer, discipline_id=club.sprint))
    # the board enters any member of the club that day
    club.entry(e, member_id=newcomer, discipline_id=club.sprint)


def test_every_text_has_every_language():
    import re
    from pathlib import Path

    from app import i18n
    from app.competitions.messages import MESSAGES

    for code, texts in MESSAGES.items():
        assert set(texts) == set(i18n.LANGUAGES), code
    source = "\n".join(p.read_text() for p in Path(__file__).parents[1].glob("app/competitions/*.py"))
    for code in set(re.findall(r'CommandError\(\s*"(cp_[a-z_]+)"', source)) | set(
            re.findall(r'message\(\s*"(cp_[a-z_]+)"', source)):
        assert code in MESSAGES, code


def test_audit_without_values(club):
    from sqlalchemy import select

    from app import db
    from app.models import AuditLog

    e = club.event(name="Secret Cup")["id"]
    club.entry(e, member_id=club.kim, discipline_id=club.sprint, state="started", result="9.87", place=1,
               note="sprained ankle")
    ok(club.a.post(f"{API}/competitions/teams", json={"event_id": e, "name": "Rockets", "member_ids": [club.kim]}))
    export(club.a, what="results")
    with db.session() as s:
        rows = list(s.scalars(select(AuditLog).where(AuditLog.command.like("competition%"))))
    assert {r.command for r in rows} >= {"competition_save", "competition_entry_save", "competition_team_save",
                                         "competition_export"}
    for r in rows:
        for value in ("Secret Cup", "9.87", "sprained", "Rockets", "Kim"):
            assert value not in f"{r.target} {r.detail}", (r.command, value)
