"""Regressions of the review of the training plan (Fable, 2026-12-21); docs/testing.md maps them to the findings."""

from datetime import UTC, date, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy import select, update

from app import db
from app.models import AuditLog, PersonalLink
from app.training import public

from .conftest import make_client
from .test_training import API, PUBLIC, club, coach_call, coach_link, iso, ok  # noqa: F401 - `club` is a fixture


@pytest.fixture(autouse=True)
def fresh_limits():
    public.SENDS.clear()


def ask_participants(club, **settings):  # noqa: F811
    ok(club.a.patch(f"{API}/training/settings", json={"participant_feedback": True, **settings}))


def open_link(club, plan_id):  # noqa: F811
    return ok(club.a.post(f"{API}/training/plans/{plan_id}/feedback-link"))["path"].split("#")[1]


def send(token, n=0, client=None, **kw):
    return (client or make_client()).post(f"{API}/public/training/feedback", headers=PUBLIC, json={
        "token": token, "device": f"device-{n:016d}", "rating": 4, **kw})


def page(token):
    return make_client().post(f"{API}/public/training/feedback/page", headers=PUBLIC, json={"token": token})


def test_2_titles_clash_whatever_their_letters(club):  # noqa: F811
    def save(path, name, status):
        key = "title" if path == "exercises" else "name"
        r = club.a.post(f"{API}/training/{path}", json={key: name})
        assert r.status_code == status, r.text
        return r.json()

    for path, code in (("exercises", "tr_exercise_exists"), ("templates", "tr_template_exists")):
        for first, second in (("Fußball", "Fußball"), ("Übung", "übung"), ("Ärger", "Ärger")):
            made = save(path, first, 200)
            assert save(path, second, 409)["code"] == code
            key = "title" if path == "exercises" else "name"
            ok(club.a.post(f"{API}/training/{path}", json={"id": made["id"], key: second}))  # its own name is free
    plan = club.plan()
    r = club.a.post(f"{API}/training/templates/from-plan", json={"plan_id": plan["id"], "name": "Übung"})
    assert r.status_code == 409 and r.json()["code"] == "tr_template_exists"


def test_3_29_31_filter_and_search_fold_letters_and_know_category_names(club):  # noqa: F811
    ok(club.a.patch(f"{API}/training/settings", json={"categories": ["warmup", "game", "Übungsspiel", "Fußballspiel"]}))
    club.exercise(title="Überkopf", category="Übungsspiel")
    club.exercise(title="Tore", category="Fußballspiel")

    def titles(lang="en", **params):
        got = ok(club.a.get(f"{API}/training/exercises", params=params, headers={"Accept-Language": lang}))
        return [x["title"] for x in got["items"]]

    assert titles(category="Übungsspiel") == ["Überkopf"] and titles(category="Fußballspiel") == ["Tore"]
    assert titles(q="uberkopf") == ["Überkopf"]
    assert titles("de", q="Aufwärmen") == ["Jog"] and titles("en", q="warm-up") == ["Jog"]
    call = coach_call(coach_link(club))
    assert [x["title"] for x in ok(call("training/exercises", q="uberkopf"))["items"]] == ["Überkopf"]
    # a category taken out of the settings can still be chosen: the answer names every one in use
    ok(club.a.patch(f"{API}/training/settings", json={"categories": ["warmup"]}))
    assert "Übungsspiel" in ok(club.a.get(f"{API}/training/exercises"))["categories"]


def test_29_the_search_knows_the_categories_as_the_web_app_shows_them():
    import json
    from pathlib import Path

    from app.i18n import message
    from app.training.settings import CATEGORIES

    for lang in ("en", "de"):
        path = Path(__file__).parents[2] / f"frontend/src/locales/{lang}.json"
        shown = json.loads(path.read_text(encoding="utf-8"))["training"]["categories"]
        assert {c: message(f"tr_category_{c}", lang) for c in CATEGORIES} == shown


def test_4_the_statistics_keep_ratings_below_the_set_number(club):  # noqa: F811
    ask_participants(club, min_answers=3)
    plan, other = club.plan(-7), club.plan(0)
    token = open_link(club, plan["id"])
    ok(send(token, 1, rating=1))

    def months():
        return ok(club.a.get(f"{API}/training/statistics", params={"first": iso(club.t - timedelta(days=8))}))["months"]

    assert all(m["participants"] is None and m["answers"] == 0 for m in months())
    # two sessions with too few answers each do not add up to enough
    second = open_link(club, other["id"])
    ok(send(second, 1))
    ok(send(second, 2))
    assert all(m["participants"] is None for m in months())
    ok(send(token, 2, rating=2))
    ok(send(token, 3, rating=3))
    assert [(m["participants"], m["answers"]) for m in months() if m["answers"]] == [(2.0, 3)]


def test_5_sending_an_answer_leaves_no_time_of_day(club):  # noqa: F811
    ask_participants(club)
    ok(send(open_link(club, club.plan()["id"]), comment="Fun"))
    with db.session() as s:
        assert not list(s.scalars(select(AuditLog).where(AuditLog.command == "training_feedback_send")))
        assert not list(s.scalars(select(AuditLog).where(AuditLog.actor.like("link:feedback:%"))))


def test_6_a_plan_whose_weekly_time_moved_opens_by_its_id(club):  # noqa: F811
    plan = club.plan(7)
    ok(club.a.post(f"{API}/attendance/schedules", json={
        "id": club.slot, "group_id": club.u12, "weekday": (club.t.weekday() + 1) % 7, "start_time": "17:00",
        "end_time": "18:30", "valid_from": iso(club.t - timedelta(days=70))}))
    params = {"first": iso(club.t + timedelta(days=7)), "last": iso(club.t + timedelta(days=7))}
    row = next(r for r in ok(club.a.get(f"{API}/training/sessions", params=params))["items"] if r["plan"])
    # neither slot nor session: the pages open such a row by the plan's id
    assert (row["schedule_id"], row["session_id"], row["plan"]["id"]) == (None, None, plan["id"])
    call = coach_call(coach_link(club))
    listed = next(r for r in ok(call("training"))["items"] if r["plan"])
    got = ok(call("training/plan", group_id=listed["group_id"], day=listed["day"], plan_id=listed["plan"]["id"]))
    assert [i["title"] for i in got["items"]] == ["Jog", "Small game"] and not got["linked"]
    ok(club.a.post(f"{API}/training/plans", json={**club.ref(7), "id": plan["id"], "items": []}))
    ok(club.a.delete(f"{API}/training/plans/{plan['id']}"))


def test_7_deleting_a_weekly_time_keeps_plans_with_their_held_sessions(club):  # noqa: F811
    days = [-35, -28, -21, -14, -7]
    for n, d in enumerate(days):
        plan = club.plan(d)
        club.attend(d, n % 4 + 1)
        ok(club.a.post(f"{API}/training/plans/{plan['id']}/feedback", json={"rating": n % 4 + 1}))
    ahead = club.plan(7)
    params = {"first": iso(club.t - timedelta(days=40)), "last": iso(club.t)}

    def group():
        return ok(club.a.get(f"{API}/training/statistics", params=params))["groups"]

    before = group()
    assert before[0]["with_plan"] == 5 and before[0]["pairs"] == 5
    ok(club.a.delete(f"{API}/attendance/schedules/{club.slot}"))
    assert group() == before
    rows = ok(club.a.get(f"{API}/training/sessions", params=params))["items"]
    assert len(rows) == 5 and all(r["plan"] and r["session_id"] for r in rows)
    found = ok(club.a.get(f"{API}/training/plan", params={k: rows[0][k] for k in ("group_id", "day", "session_id")}))
    assert found["id"] == rows[0]["plan"]["id"] and found["linked"]
    # one without a record becomes the plan of a free time
    free = ok(club.a.get(f"{API}/training/plans/{ahead['id']}"))
    assert not free["linked"] and free["start_time"] == "17:00"


def test_10_answers_only_from_the_sessions_day_and_while_it_is_held(club):  # noqa: F811
    ask_participants(club)
    r = club.a.post(f"{API}/training/plans/{club.plan(7)['id']}/feedback-link")
    assert r.status_code == 409 and r.json()["code"] == "tr_feedback_early"
    token = open_link(club, club.plan(0)["id"])
    ok(page(token))
    ok(club.a.post(f"{API}/attendance/session", json={**club.ref(0), "cancelled": True}))
    assert page(token).status_code == 404 and send(token).status_code == 404
    ok(club.a.post(f"{API}/attendance/session", json={**club.ref(0), "cancelled": False}))
    ok(page(token))


def test_11_the_link_ends_with_the_last_day_of_the_club(club):  # noqa: F811
    ask_participants(club, feedback_days=3)
    made = ok(club.a.post(f"{API}/training/plans/{club.plan(0)['id']}/feedback-link"))
    last = club.t + timedelta(days=3)
    assert made["plan"]["feedback_link"]["until"] == iso(last)
    with db.session(write=True) as s:
        link = s.scalars(select(PersonalLink).where(PersonalLink.kind == "feedback")).one()
        ends = datetime.fromisoformat(link.expires_at)
        assert ends.astimezone(ZoneInfo("Europe/Berlin")).replace(tzinfo=None) \
            == datetime(last.year, last.month, last.day, 23, 59, 59)
        link.expires_at = (datetime.now(UTC) - timedelta(seconds=2)).replace(microsecond=0).isoformat()
    assert page(made["path"].split("#")[1]).status_code == 404


def test_12_statistics_show_names_as_the_club_writes_them(club):  # noqa: F811
    ok(club.a.patch(f"{API}/training/settings", json={"categories": ["warmup", "Kraft"]}))
    first = club.exercise(title="A", category="Kraft", tags=["Fußball"])
    second = club.exercise(title="B", category="KRAFT", tags=["FUSSBALL"])
    club.plan(0, [{"phase": "main", "exercise_id": e, "minutes": 10} for e in (second, first)])
    st = ok(club.a.get(f"{API}/training/statistics"))
    assert [(r["key"], r["planned"]) for r in st["categories"]] == [("Kraft", 20)]
    assert [(r["key"], r["planned"]) for r in st["tags"]] == [("Fußball", 20)]


def test_13_a_whole_group_answers_from_one_network(club):  # noqa: F811
    ask_participants(club)
    client = make_client()
    tokens = [open_link(club, club.plan(d)["id"]) for d in (0, -7)]
    for token in tokens:  # two groups behind one address
        for n in range(60):
            ok(send(token, n, client))
    for n in range(60, public.PER_ADDRESS):
        ok(send(tokens[0], n, client))
    r = send(tokens[0], 999, client)
    assert r.status_code == 429 and r.json()["code"] == "tr_feedback_wait"
    ok(send(tokens[1], 60, client))


def test_14_lists_are_short_and_can_be_limited(club):  # noqa: F811
    for n in range(20):
        club.exercise(title=f"Drill {n:02d}", description="**long** " * 200)
    r = club.a.get(f"{API}/training/exercises")
    assert len(r.json()["items"]) == 22 and len(r.content) < 22 * 300
    assert "description_html" not in r.json()["items"][0]
    assert len(ok(club.a.get(f"{API}/training/exercises", params={"limit": 12}))["items"]) == 12
    call = coach_call(coach_link(club))
    listed = ok(call("training/exercises", q="drill", limit=12))["items"]
    assert len(listed) == 12 and "description_html" not in listed[0]
    assert "<strong>" in ok(call("training/exercise", id=listed[0]["id"]))["description_html"]


def test_16_a_plan_made_meanwhile_is_not_replaced(club):  # noqa: F811
    made = club.plan(items=[{"phase": "main", "title": "First"}])
    assert club.plan(items=[{"phase": "main", "title": "Second"}], status=409)["code"] == "tr_plan_exists"
    call = coach_call(coach_link(club))
    r = call("training/plan/save", **club.ref(), items=[{"phase": "main", "title": "Third"}])
    assert r.status_code == 409 and r.json()["code"] == "tr_plan_exists"
    assert [i["title"] for i in ok(club.a.get(f"{API}/training/plan", params=club.ref()))["items"]] == ["First"]
    # the one who has it open goes on
    ok(call("training/plan/save", **club.ref(), plan_id=made["id"], items=[{"phase": "main", "title": "Third"}]))


def test_22_days_out_of_the_calendar_are_refused(club):  # noqa: F811
    free = {"group_id": club.u12, "start_time": "18:00", "end_time": "19:00"}
    for day in ("0001-01-03", "9999-12-30"):
        r = club.a.post(f"{API}/training/plans/copy", json={**free, "day": day, "source": "last_week"})
        assert r.status_code == 422
        assert club.a.post(f"{API}/training/plans", json={**free, "day": day}).status_code == 422
        assert club.a.get(f"{API}/training/statistics", params={"last": day}).status_code == 422
        assert club.a.get(f"{API}/training/sessions", params={"first": day, "last": day}).status_code == 422
    assert club.a.post(f"{API}/training/plans", json={**free, "day": str(date(2200, 12, 31))}).status_code == 200


def test_23_ended_participants_links_are_deleted(club):  # noqa: F811
    ask_participants(club)
    first, second = club.plan(-7)["id"], club.plan(0)["id"]
    open_link(club, first)
    open_link(club, first)  # the earlier one stops
    keep = open_link(club, second)
    coach_link(club)

    def kinds():
        with db.session() as s:
            return sorted(s.scalars(select(PersonalLink.kind)))

    assert kinds() == ["coach", "feedback", "feedback", "feedback"]
    public.drop_ended_links()
    assert kinds() == ["coach", "feedback", "feedback"]
    with db.session(write=True) as s:
        s.execute(update(PersonalLink).where(PersonalLink.label == str(first)).values(
            expires_at="2020-01-01T00:00:00+00:00"))
    public.drop_ended_links()
    assert kinds() == ["coach", "feedback"]
    ok(page(keep))
    assert ok(club.a.get(f"{API}/training/plans/{first}"))["feedback_link"] is None


def test_24_the_readable_export_leaves_the_device_key_out(club, tmp_path):  # noqa: F811
    import zipfile

    from app import backup

    ask_participants(club)
    ok(send(open_link(club, club.plan()["id"]), comment="Fun"))
    out = tmp_path / "export.zip"
    backup.write_export(out, "en")
    with zipfile.ZipFile(out) as z:
        name = next(n for n in z.namelist() if "tr_answer" in n)
        text = z.read(name).decode("utf-8-sig")
    assert "Fun" in text and "device" not in text
