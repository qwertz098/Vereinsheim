"""Review of competitions (Fable, 2026-12-21): one regression test per finding, each failing without its fix
(docs/testing.md maps them)."""

from datetime import date, timedelta

from app.competitions import rules
from app.dates import today

from .conftest import make_client
from .test_competitions import API, PUBLIC, Club, coach_call, iso, link, ok


def club_of(admin) -> Club:
    return Club(admin)


# 1. Coaches neither send nor see entry fees and the board's notes; their saves keep both

def test_1_coaches_never_see_or_change_fees_and_notes(admin):
    club = club_of(admin)
    e = club.event(note="board only: pay the bus")["id"]
    entry = club.entry(e, member_id=club.kim, discipline_id=club.sprint, fee=700, note="parents pay")["items"][0]
    call = coach_call(link(club))
    listed = ok(call("competitions"))["items"][0]
    assert "fees" not in listed and "note" not in listed
    detail = ok(call("competition", event_id=e))
    assert "fees" not in detail and "note" not in detail
    assert "fee" not in detail["items"][0] and "note" not in detail["items"][0]
    r = call("competition/entry", event_id=e, id=entry["id"], member_id=club.kim, discipline_id=club.sprint, fee=0)
    assert r.status_code == 422  # no such field for coaches
    ok(call("competition/entry", event_id=e, id=entry["id"], member_id=club.kim, discipline_id=club.sprint,
            state="started", result="9.9"))
    ok(call("competition/save", event_id=e, name="Meet", start_date=detail["start_date"], group_id=club.u12))
    board = ok(admin.get(f"{API}/competitions/events/{e}"))
    assert board["items"][0]["fee"] == 700 and board["items"][0]["note"] == "parents pay"
    assert board["note"] == "board only: pay the bus"


# 2. The website names a team only when all its people agreed, shows only the settings' age classes, no DSQ

def test_2_website_teams_classes_and_disqualified(admin):
    club = club_of(admin)
    ok(admin.patch(f"{API}/club/modules", json={"homepage": True}))
    e = club.event(name="Relay day", results_public=True)
    team = ok(admin.post(f"{API}/competitions/teams", json={"event_id": e["id"], "name": "Kim and Ada",
                                                           "member_ids": [club.kim, club.ada]}))["teams"][0]
    club.entry(e["id"], team_id=team["id"], discipline_id=club.relay, state="started", result="50.10", place=1)
    club.entry(e["id"], member_id=club.kim, discipline_id=club.sprint, state="started", result="9.9",
               age_class="Speedy Kim")
    club.entry(e["id"], member_id=club.ada, discipline_id=club.sprint, state="dsq")
    hp = ok(admin.post(f"{API}/competitions/events/{e['id']}/calendar", json={"create": True}))["calendar"]
    events = ok(admin.get(f"{API}/homepage/events", params={"start": e["start_date"], "end": e["start_date"]}))
    ok(admin.post(f"{API}/homepage/status", json={"kind": "event", "id": hp["id"], "status": "published",
                                                  "updated_at": events["items"][0]["updated_at"]}))
    ok(admin.post(f"{API}/competitions/settings/topic/from-template", json={}))
    text_id = next(t["id"] for t in ok(admin.get(f"{API}/consents/texts"))["items"] if t["topic"] == "results_public")
    ok(admin.post(f"{API}/members/{club.kim}/consents", json={"answers": {str(text_id): True}}))

    def shown():
        return ok(make_client().get(f"{API}/public/competitions/results/{hp['id']}", headers=PUBLIC))["items"]

    items = shown()
    assert len(items) == 2  # the disqualified start is left out
    relay = next(x for x in items if x["team"])
    assert relay["name"] == ""  # Ada did not agree: the team's name could name her
    sprint = next(x for x in items if not x["team"])
    assert sprint["name"] == "Kim Kid" and sprint["age_class"] == ""  # a class typed by hand is not published
    ok(admin.post(f"{API}/members/{club.ada}/consents", json={"answers": {str(text_id): True}}))
    assert next(x for x in shown() if x["team"])["name"] == "Kim and Ada"


# 3. A discipline with a department that does not exist

def test_3_discipline_with_unknown_department(admin):
    club_of(admin)
    r = admin.post(f"{API}/competitions/disciplines", json={"name": "Shot put", "measure": "distance",
                                                            "department_id": 999999})
    assert r.status_code == 400 and r.json()["code"] == "comp_unknown_department"


# 4. The coach's start shows competitions only when the club takes entries through the link

def test_4_coach_start_follows_the_setting(admin):
    club = club_of(admin)
    call = coach_call(link(club))
    assert ok(call("start"))["competitions"]
    ok(admin.patch(f"{API}/competitions/settings", json={"coach_entries": False}))
    assert not ok(call("start"))["competitions"]


# 5. Entries of deleted people: corrected without a person, never given to somebody else, note cleared

def test_5_forgotten_entries_stay_nobodys(admin):
    club = club_of(admin)
    e = club.event()["id"]
    club.entry(e, member_id=club.ada, discipline_id=club.sprint, state="started", result="9.5",
               note="Ada's knee")
    ok(admin.request("DELETE", f"{API}/members/{club.ada}", json={"confirm": "Ada Adult"}))
    gone = ok(admin.get(f"{API}/competitions/events/{e}"))["items"][0]
    assert gone["forgotten"] and gone["note"] == ""
    fixed = club.entry(e, id=gone["id"], discipline_id=club.sprint, state="started", result="9.45", place=2)
    assert fixed["items"][0]["result"] == "9.45" and fixed["items"][0]["forgotten"]
    r = club.entry(e, 409, id=gone["id"], member_id=club.kim, discipline_id=club.sprint)
    assert r["code"] == "comp_forgotten_fixed"


# 6. Coaches keep the days of a competition that has begun; a new one is judged by its last day

def test_6_coach_dates_fixed_once_begun_and_new_by_last_day(admin):
    club = club_of(admin)
    begun = club.event(day=today() - timedelta(days=2))
    call = coach_call(link(club))
    r = call("competition/save", event_id=begun["id"], name="Meet", start_date=iso(today()), group_id=club.u12)
    assert r.status_code == 403 and r.json()["code"] == "comp_coach_dates_fixed"
    ok(call("competition/save", event_id=begun["id"], name="Meet renamed", start_date=begun["start_date"],
            group_id=club.u12))
    old_start = today() - timedelta(days=45)  # began longer ago than the 30 days, but ended yesterday
    ok(call("competition/save", name="Long camp", start_date=iso(old_start),
            end_date=iso(today() - timedelta(days=1)), group_id=club.u12))


# 7. Coming age classes follow the class list and corrected birth dates; class names are trimmed

def test_7_age_classes_follow_settings_and_birth_dates(admin):
    club = club_of(admin)
    past = club.event(name="Past", day=today() - timedelta(days=10))["id"]
    coming = club.event(name="Coming", day=today() + timedelta(days=10))["id"]
    for e in (past, coming):
        club.entry(e, member_id=club.kim, discipline_id=club.sprint)
    before = ok(admin.get(f"{API}/competitions/events/{past}"))["items"][0]["age_class"]
    ok(admin.patch(f"{API}/competitions/settings", json={"age_classes": [{"name": "  Youth  ", "max_age": 17},
                                                                          {"name": "Adults", "min_age": 18}]}))
    assert ok(admin.get(f"{API}/competitions/settings"))["age_classes"][0]["name"] == "Youth"
    assert ok(admin.get(f"{API}/competitions/events/{coming}"))["items"][0]["age_class"] == "Youth"
    assert ok(admin.get(f"{API}/competitions/events/{past}"))["items"][0]["age_class"] == before  # held so
    ok(admin.patch(f"{API}/members/{club.kim}", json={"birth_date": "1990-01-01"}))
    assert ok(admin.get(f"{API}/competitions/events/{coming}"))["items"][0]["age_class"] == "Adults"
    assert ok(admin.get(f"{API}/competitions/events/{past}"))["items"][0]["age_class"] == before


# 9. Categories and age classes match whatever their case; an overall record per discipline and category

def test_9_case_insensitive_categories_and_overall_records(admin):
    club = club_of(admin)
    e = club.event()["id"]
    club.entry(e, member_id=club.kim, discipline_id=club.sprint, category="Women", state="started", result="9.9")
    assert club.entry(e, 409, member_id=club.kim, discipline_id=club.sprint, category="wömen ")["code"] \
        == "comp_entry_duplicate"
    detail = club.entry(e, member_id=club.ada, discipline_id=club.sprint, category="women", state="started",
                        result="9.7", age_class="senior")
    assert {x["category"] for x in detail["items"]} == {"Women"}  # one spelling
    assert detail["categories"] == ["Women"] and "U12" in detail["age_classes"]
    assert next(x for x in detail["items"] if x["name"] == "Ada Adult")["age_class"] == "Senior"
    recs = ok(admin.get(f"{API}/competitions/records"))["items"]
    assert [(r["overall"], r["age_class"], r["category"], r["result"]) for r in recs] == [
        (True, "", "Women", "9.70"), (False, "U12", "Women", "9.90"), (False, "Senior", "Women", "9.70")]


# 10. Calendar: dates on the same days are offered first, far dates confirmed, unlinking takes the results back

def test_10_calendar_offers_overlaps_confirms_far_dates_and_unlink_resets(admin):
    club = club_of(admin)
    ok(admin.patch(f"{API}/club/modules", json={"homepage": True}))
    e = club.event(name="Town run", results_public=True)
    other = ok(admin.post(f"{API}/homepage/events", json={"title": "Stadtlauf", "start_date": e["start_date"]}))
    r = admin.post(f"{API}/competitions/events/{e['id']}/calendar", json={"create": True})
    assert r.status_code == 409 and r.json()["code"] == "comp_calendar_overlap"
    far = ok(admin.post(f"{API}/homepage/events", json={
        "title": "Autumn", "start_date": iso(date.fromisoformat(e["start_date"]) + timedelta(days=30))}))
    r = admin.post(f"{API}/competitions/events/{e['id']}/calendar", json={"hp_event_id": far["id"]})
    assert r.status_code == 409 and r.json()["code"] == "comp_calendar_far"
    ok(admin.post(f"{API}/competitions/events/{e['id']}/calendar", json={"hp_event_id": other["id"]}))
    unlinked = ok(admin.post(f"{API}/competitions/events/{e['id']}/calendar", json={"unlink": True}))
    assert unlinked["hp_event_id"] is None and not unlinked["results_public"]
    made = ok(admin.post(f"{API}/competitions/events/{e['id']}/calendar", json={"create": True, "anyway": True}))
    assert made["calendar"]["id"] not in (other["id"], far["id"])
    ok(admin.post(f"{API}/competitions/events/{e['id']}/calendar", json={"unlink": True}))
    ok(admin.post(f"{API}/competitions/events/{e['id']}/calendar", json={"hp_event_id": far["id"], "anyway": True}))


# 11. Parsing: two digits after a colon, no time of nothing, the thousands separator of the language, negatives

def test_11_parsing_rules():
    for bad in ("1:2.35", "1:2:03", "1:02:3"):
        try:
            rules.parse(bad, "time", 2)
            raise AssertionError(bad)
        except ValueError as exc:
            assert str(exc) == "format", bad
    for zero in ("0", "0:00.00"):
        try:
            rules.parse(zero, "time", 2)
            raise AssertionError(zero)
        except ValueError as exc:
            assert str(exc) == "zero"
    try:
        rules.parse("1,234", "points", 3, "en")
        raise AssertionError("ambiguous")
    except ValueError as exc:
        assert str(exc) == "ambiguous"
    assert rules.parse("1,234", "points", 3, "de") == 1234
    assert rules.parse("1.234", "points", 3, "en") == 1234
    assert rules.parse("75:00", "time", 0) == 4_500_000
    assert rules.parse("-2,5", "points", 1, "de", negative=True) == -2500


def test_11_negative_points_only_where_allowed(admin):
    club = club_of(admin)
    judged = club.discipline(name="Style", measure="points", decimals=1, allow_negative=True)
    e = club.event()["id"]
    assert club.entry(e, 400, member_id=club.kim, discipline_id=club.gym, state="started",
                      result="-1")["code"] == "comp_bad_result"
    got = club.entry(e, member_id=club.kim, discipline_id=judged, state="started", result="-1.5")
    assert next(x for x in got["items"] if x["discipline_id"] == judged)["result"] == "-1.5"
    assert club.entry(e, 400, member_id=club.ada, discipline_id=club.sprint, state="started",
                      result="0.00")["code"] == "comp_zero_time"
    assert club.entry(e, 400, member_id=club.ada, discipline_id=club.gym, state="started",
                      result="1,234")["code"] == "comp_too_many_decimals"


# 12. Files are a background job with a temporary file fetched once; personal bests worked out once

def test_12_export_is_a_job_fetched_once(admin, monkeypatch):
    from app.competitions import core

    club = club_of(admin)
    for i in range(3):
        e = club.event(name=f"Meet {i}", day=today() - timedelta(days=10 + i))["id"]
        club.entry(e, member_id=club.kim, discipline_id=club.sprint, state="started", result=f"9.{i}")
    calls = []
    original = core.personal_bests
    monkeypatch.setattr(core, "personal_bests", lambda *a, **k: calls.append(1) or original(*a, **k))
    job = ok(admin.post(f"{API}/competitions/export", json={"what": "results"}))
    assert job["kind"] == "competitions_file"
    from app import worker

    assert worker.wait(20)
    assert len(calls) == 1
    url = f"{API}/competitions/downloads/{job['target_id']}"
    assert admin.get(url).status_code == 200
    assert admin.get(url).status_code == 404  # fetched once


# 13. Public results: raw values, not cached, the same in every language

def test_13_public_results_raw_and_uncached(admin):
    club = club_of(admin)
    ok(admin.patch(f"{API}/club/modules", json={"homepage": True}))
    e = club.event(name="Sprint day", results_public=True)
    club.entry(e["id"], member_id=club.kim, discipline_id=club.sprint, state="started", result="62.35")
    hp = ok(admin.post(f"{API}/competitions/events/{e['id']}/calendar", json={"create": True}))["calendar"]
    events = ok(admin.get(f"{API}/homepage/events", params={"start": e["start_date"], "end": e["start_date"]}))
    ok(admin.post(f"{API}/homepage/status", json={"kind": "event", "id": hp["id"], "status": "published",
                                                  "updated_at": events["items"][0]["updated_at"]}))
    c = make_client()
    en = c.get(f"{API}/public/competitions/results/{hp['id']}", headers={**PUBLIC, "Accept-Language": "en"})
    de = c.get(f"{API}/public/competitions/results/{hp['id']}", headers={**PUBLIC, "Accept-Language": "de"})
    assert en.content == de.content
    item = en.json()["items"][0]
    assert item["value"] == 62350 and item["measure"] == "time" and item["decimals"] == 2 and "result" not in item
    assert "public" not in en.headers.get("cache-control", "")


# 14. A coach's save keeps the department; only departments of their groups; a grown fee saved unchanged

def test_14_coach_department_and_grown_fees(admin):
    club = club_of(admin)
    athletics = ok(admin.post(f"{API}/departments", json={"name": "Athletics"}))["id"]
    other = ok(admin.post(f"{API}/departments", json={"name": "Chess club"}))["id"]
    ok(admin.patch(f"{API}/groups/{club.u12}", json={"department_id": athletics}))
    e = club.event(department_id=athletics)
    call = coach_call(link(club))
    ok(call("competition/save", event_id=e["id"], name="Meet", start_date=e["start_date"], group_id=club.u12))
    assert ok(admin.get(f"{API}/competitions/events/{e['id']}"))["department_id"] == athletics
    r = call("competition/save", event_id=e["id"], name="Meet", start_date=e["start_date"], group_id=club.u12,
             department_id=other)
    assert r.json()["code"] == "comp_not_own_group"
    # a fee above the limit after a currency change can be saved as it is, not raised further
    from app import db
    from app.competitions.core import MAX_FEE
    from app.competitions.models import CompEntry

    entry = club.entry(e["id"], member_id=club.kim, discipline_id=club.sprint, fee=100)["items"][0]
    with db.session(write=True) as s:
        row = s.get(CompEntry, entry["id"])
        assert row is not None
        row.fee = MAX_FEE * 100
    club.entry(e["id"], id=entry["id"], member_id=club.kim, discipline_id=club.sprint, fee=MAX_FEE * 100)
    assert club.entry(e["id"], 400, id=entry["id"], member_id=club.kim, discipline_id=club.sprint,
                      fee=MAX_FEE * 100 + 1)["code"] == "comp_fee_too_high"
