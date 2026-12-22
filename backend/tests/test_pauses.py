"""Resting memberships (decisions 2026-12-22): the times on the member (order, overlap, rights, joining again), the pure
rule of whole resting months, and what follows from them: fees (free or a share, families, whole periods, runs), votes,
work hours, anniversaries, statistics, the federation report, exports and attendance lists."""

from datetime import date, timedelta

import pytest

from app import fees
from app.assembly import rules as asm
from app.dates import today
from app.honours import rules as honours
from app.workhours import rules as wh

from .test_exports import _export
from .test_roles import _account

API = "/api/v1"
P = fees.Period(date(2026, 1, 1), date(2026, 6, 30))
RATES = [fees.Rate("person", None, None, 6000, date(2020, 1, 1)), fees.Rate("person", 1, None, 1200, date(2020, 1, 1))]


def ok(r, status: int = 200):
    assert r.status_code == status, r.text
    return r.json()


def member(admin, first="Mia", **kw) -> dict:
    return ok(admin.post(f"{API}/members", json={"first_name": first, "last_name": "Muster", "joined_on": "2020-01-01",
                                                 "birth_date": "1990-01-01", **kw}))


def span(before: int, after: int | None) -> dict:
    t = today()
    return {"first_day": (t - timedelta(days=before)).isoformat(),
            "last_day": None if after is None else (t + timedelta(days=after)).isoformat()}


# --- the rule: whole months -------------------------------------------------------------------------------------------

def months(pauses, memberships=((date(2020, 1, 1), None),)) -> list[int]:
    return sorted(m % 12 + 1 for m in fees.resting_months(P, memberships, pauses))


def test_only_whole_months_rest():
    assert months([(date(2026, 2, 1), date(2026, 3, 31))]) == [2, 3]
    assert months([(date(2026, 2, 2), date(2026, 3, 30))]) == []
    assert months([(date(2026, 2, 15), None)]) == [3, 4, 5, 6]
    assert months([(date(2025, 1, 1), None)]) == [1, 2, 3, 4, 5, 6]
    # two times without a gap are one; a day between them wakes the month
    assert months([(date(2026, 2, 16), date(2026, 2, 28)), (date(2026, 2, 1), date(2026, 2, 15))]) == [2]
    assert months([(date(2026, 2, 17), date(2026, 2, 28)), (date(2026, 2, 1), date(2026, 2, 15))]) == []


def test_only_days_of_membership_count():
    joined = [(date(2026, 3, 15), date(2026, 5, 10))]
    assert months([(date(2026, 3, 15), date(2026, 5, 10))], joined) == [3, 4, 5]
    assert months([(date(2026, 3, 16), None)], joined) == [4, 5]
    # left and joined again within one month: it rests only when both memberships do
    twice = [(date(2020, 1, 1), date(2026, 2, 10)), (date(2026, 2, 20), None)]
    assert months([(date(2026, 1, 1), date(2026, 2, 10))], twice) == [1]


def charge(people, **kw):
    return fees.charges(people, kw.pop("rates", RATES), [], kw.pop("payers", {}), P, kw.pop("proration", "month"), **kw)


def facts(mid=1, **kw):
    return fees.MemberFacts(mid, str(mid), date(2020, 1, 1), None, **kw)


def test_fee_free_share_full():
    m = facts(pauses=((date(2026, 2, 15), date(2026, 4, 30)),), departments=((1, date(2020, 1, 1), None),))
    assert [(c.department_id, c.months, c.amount_cents, c.resting) for c in charge([m])] == [
        (None, 4, 4000, 0), (1, 4, 800, 0)]
    assert [(c.months, c.amount_cents, c.resting) for c in charge([m], paused_percent=50)] == [
        (6, 5000, 2), (6, 1000, 2)]
    assert [(c.months, c.amount_cents, c.resting) for c in charge([m], paused_percent=100)] == [
        (6, 6000, 0), (6, 1200, 0)]


def test_whole_periods():
    part, whole = ((date(2026, 2, 1), None),), ((date(2026, 1, 1), None),)
    assert [c.amount_cents for c in charge([facts(pauses=part)], proration="period")] == [6000]
    assert charge([facts(pauses=whole)], proration="period") == []
    assert [c.amount_cents for c in charge([facts(pauses=whole)], proration="period", paused_percent=25)] == [1500]


def test_family_rests_only_together():
    rates = [*RATES, fees.Rate("family", None, None, 9000, date(2020, 1, 1))]
    a = facts(1, family_id=7, pauses=((date(2026, 1, 1), date(2026, 4, 30)),))
    b = facts(2, family_id=7, pauses=((date(2026, 3, 1), None),))
    got = charge([a, b], rates=rates, payers={7: 1})
    assert [(c.months, c.amount_cents, c.individual_cents) for c in got] == [(4, 6000, 4000)]  # not March and April
    assert charge([a, b], rates=rates, payers={7: 1}, family_cap=True)[0].amount_cents == 4000
    half = charge([a, b], rates=rates, payers={7: 1}, paused_percent=50)[0]
    assert (half.months, half.amount_cents, half.individual_cents, half.resting) == (6, 7500, 8000, 2)


# --- the member -------------------------------------------------------------------------------------------------------

def test_enter_change_and_find(admin):
    m = member(admin)
    other = member(admin, "Jo")
    assert m["pauses"] == [] and m["paused"] is False
    m = ok(admin.patch(f"{API}/members/{m['id']}", json={"pauses": [span(3, 3), span(90, -60)]}))
    assert m["paused"] is True and m["status"] == "active"
    assert [x["first_day"] for x in m["pauses"]] == sorted(x["first_day"] for x in m["pauses"])
    keep = m["pauses"][1]
    m = ok(admin.patch(f"{API}/members/{m['id']}", json={"pauses": [{**keep, "last_day": None}]}))
    assert m["pauses"] == [{**keep, "last_day": None}]
    assert ok(admin.patch(f"{API}/members/{m['id']}", json={"city": "Bonn"}))["pauses"] == m["pauses"]
    rows = ok(admin.get(f"{API}/members"))["items"]
    assert {r["id"]: r["paused"] for r in rows} == {m["id"]: True, other["id"]: False}
    assert [r["id"] for r in ok(admin.get(f"{API}/members", params={"status": "paused"}))["items"]] == [m["id"]]
    assert ok(admin.patch(f"{API}/members/{m['id']}", json={"pauses": None}))["pauses"] == m["pauses"]


@pytest.mark.parametrize(("rows", "code"), [
    ([{"first_day": "2019-12-31"}], "pause_before_member"),
    ([{"first_day": "2024-01-01"}, {"first_day": "2025-01-01"}], "pause_overlap"),
    ([{"first_day": "2024-01-01", "last_day": "2024-02-01"}, {"first_day": "2024-02-01"}], "pause_overlap"),
])
def test_refused(admin, rows, code):
    m = member(admin)
    r = admin.patch(f"{API}/members/{m['id']}", json={"pauses": rows})
    assert r.status_code == 400 and r.json()["code"] == code
    assert ok(admin.get(f"{API}/members/{m['id']}"))["pauses"] == []


def test_last_day_before_first(admin):
    r = admin.post(f"{API}/members", json={"first_name": "A", "last_name": "B", "joined_on": "2020-01-01", "pauses": [
        {"first_day": "2024-02-01", "last_day": "2024-01-31"}]})
    assert r.status_code == 422


def test_treasurer_may_not(admin):
    m = member(admin)
    _, kasse = _account(admin, "kasse", ["treasurer"])
    assert kasse.patch(f"{API}/members/{m['id']}", json={"pauses": [span(1, 1)]}).status_code == 403


def test_joining_again_starts_awake(admin):
    t = today()
    left, again = (t - timedelta(days=40)).isoformat(), (t - timedelta(days=10)).isoformat()
    m = member(admin, pauses=[span(100, None)], left_on=left)
    assert m["paused"] is False  # no member any more
    m = ok(admin.post(f"{API}/members/{m['id']}/rejoin", json={"joined_on": again}))
    assert m["paused"] is False and m["pauses"][0]["last_day"] == left
    ok(admin.patch(f"{API}/members/{m['id']}", json={"pauses": [*m["pauses"], span(5, None)]}))
    m = ok(admin.post(f"{API}/members/{m['id']}/rejoin/undo"))
    assert len(m["pauses"]) == 1


# --- what follows -----------------------------------------------------------------------------------------------------

def test_fee_run(admin):
    ok(admin.post(f"{API}/fees/rates", json={"amount_cents": 6000, "valid_from": "2020-01-01"}))
    rests = [{"first_day": "2026-02-01", "last_day": "2026-04-30"}]
    m = member(admin, pauses=rests)
    member(admin, "Weg", pauses=[{"first_day": "2025-12-01"}])
    run = ok(admin.post(f"{API}/fees/runs", json={"period_start": "2026-01-01"}))
    assert [(i["payer_member_id"], i["amount_cents"], i["lines"][0]["months"], i["lines"][0]["resting"])
            for i in run["items"]] == [(m["id"], 3000, 3, None)]
    assert ok(admin.get(f"{API}/fees/settings"))["paused_percent"] == 0
    assert admin.patch(f"{API}/fees/settings", json={"paused_percent": 101}).status_code == 422
    ok(admin.patch(f"{API}/fees/settings", json={"paused_percent": 50}))
    ok(admin.delete(f"{API}/fees/runs/{run['id']}"))
    run = ok(admin.post(f"{API}/fees/runs", json={"period_start": "2026-01-01"}))
    assert sorted((i["amount_cents"], i["lines"][0]["resting"]) for i in run["items"]) == [(3000, 6), (4500, 3)]


def test_votes(admin):
    day = date(2026, 5, 1)
    kw = {"birth": None, "joined": date(2020, 1, 1), "active": True}
    assert asm.voting_right(asm.Rules(), day, **kw, paused=True) == "paused"
    assert asm.voting_right(asm.Rules(paused_vote=True), day, **kw, paused=True) == "vote"
    ok(admin.patch(f"{API}/club/modules", json={"assembly": True}))
    member(admin, "Wach")
    rests = member(admin, "Ruht", pauses=[span(5, 60)])
    later = member(admin, "Bald", pauses=[span(-20, 60)])

    def preview(body: dict) -> dict:
        b = ok(admin.post(f"{API}/assembly/bodies", json={"name": "MV", "invite_days": 0, **body}))
        m = ok(admin.post(f"{API}/assembly/meetings", json={
            "body_id": b["id"], "title": "MV", "start_time": "19:00",
            "day": (today() + timedelta(days=30)).isoformat()}))
        got = ok(admin.get(f"{API}/assembly/meetings/{m['id']}/invite"))
        return b | {"entitled": got["voters"], "excluded": got["excluded"]}

    b = preview({})
    assert b["paused_vote"] is False and (b["entitled"], b["excluded"]) == (1, {"paused": 2})  # on that day
    assert rests["paused"] is True and later["paused"] is False
    b = preview({"name": "Mit Ruhenden", "paused_vote": True})
    assert (b["entitled"], b["excluded"]) == (3, {})
    # who holds an office votes in the board, resting or not
    board = ok(admin.post(f"{API}/assembly/bodies", json={"name": "Vorstand", "kind": "board", "voters": "offices"}))
    office = ok(admin.post(f"{API}/assembly/offices", json={"body_id": board["id"], "name": "Vorsitz",
                                                              "kind": "chair"}))
    ok(admin.post(f"{API}/assembly/terms", json={"office_id": office["id"], "member_id": rests["id"],
                                                 "start_on": "2026-01-01"}))
    b = preview({"id": board["id"], "name": "Vorstand", "kind": "board", "voters": "offices"})
    assert (b["entitled"], b["excluded"]) == (1, {})


def test_work_hours(admin):
    def owed(pauses, **kw):
        p = wh.Person(1, "1", date(1980, 1, 1), periods=((date(2020, 1, 1), None),), pauses=pauses)
        o = wh.obligation(p, 2026, wh.Rules(**kw))
        return o.minutes, o.why, o.months

    half = ((date(2026, 1, 1), date(2026, 6, 30)),)
    assert owed(half) == (300, "prorated", 6)
    assert owed(half, prorate=False) == (600, "full", 6)
    assert owed(half, paused_free=False) == (600, "full", 12)
    assert owed(((date(2025, 5, 5), None),)) == (0, "paused", 0)
    assert owed(((date(2025, 5, 5), None),), prorate=False) == (0, "paused", 0)
    ok(admin.patch(f"{API}/club/modules", json={"workhours": True}))
    member(admin, pauses=[{"first_day": "2025-01-01"}])
    member(admin, "Jo")
    year = ok(admin.get(f"{API}/workhours/balances", params={"year": 2026}))
    assert [a["owed"] for a in year["accounts"]] == [600]
    ok(admin.patch(f"{API}/workhours/settings", json={"paused_free": False}))
    assert len(ok(admin.get(f"{API}/workhours/balances", params={"year": 2026}))["accounts"]) == 2


def test_anniversaries(admin):
    member_since = ((date(2000, 5, 1), None),)
    cut = honours.without(member_since, [(date(2010, 1, 1), date(2010, 12, 31))])
    assert honours.anniversary(cut, 25) == date(2026, 5, 1)
    assert honours.without(member_since, [(date(1999, 1, 1), None)]) == ()
    assert honours.without(member_since, [(date(2010, 1, 1), None)]) == ((date(2000, 5, 1), date(2009, 12, 31)),)
    ok(admin.patch(f"{API}/club/modules", json={"honours": True}))
    member(admin, joined_on="2000-05-01", pauses=[{"first_day": "2010-01-01", "last_day": "2010-12-31"}])

    def due(year):
        return [(x["years"], x["day"]) for x in ok(admin.get(f"{API}/honours/due", params={"year": year}))["items"]]

    assert due(2025) == [(25, "2025-05-01")] and due(2026) == []
    ok(admin.patch(f"{API}/honours/settings", json={"count_paused": False}))
    assert due(2025) == [] and due(2026) == [(25, "2026-05-01")]


def test_statistics_report_and_export(admin):
    member(admin)
    member(admin, "Ruht", pauses=[{"first_day": "2025-12-01", "last_day": "2026-03-31"}])
    at = {"as_of": "2026-01-01"}
    stats = ok(admin.get(f"{API}/statistics", params=at))
    assert (stats["total"], stats["paused"]) == (2, 1)
    assert ok(admin.get(f"{API}/statistics", params={"as_of": "2026-04-01"}))["paused"] == 0

    def reported(day="2026-01-01"):
        return ok(admin.get(f"{API}/statistics/report", params={"as_of": day}))["sections"][0]["total"]["total"]

    assert reported() == 2
    ok(admin.patch(f"{API}/statistics/settings", json={"report_paused": False}))
    assert reported() == 1 and reported("2026-04-01") == 2
    _, file = _export(admin, **{"format": "csv", "status": "paused", "on": "2026-01-01",
                             "columns": ["first_name", "paused_from", "paused_until"]})
    assert file.content.decode("utf-8-sig").splitlines()[1:] == ["Ruht;2025-12-01;2026-03-31"]


def test_attendance_list(admin):
    from sqlalchemy import select

    from app import db
    from app.attendance import core
    from app.models import MemberGroup

    gid = ok(admin.post(f"{API}/groups", json={"name": "Jugend"}))["id"]
    rest = [span(5, 5)]
    kid = member(admin, "Kind", groups=[{"group_id": gid}], pauses=rest)
    member(admin, "Wach", groups=[{"group_id": gid}])
    member(admin, "Leitung", groups=[{"group_id": gid, "role": "coach"}], pauses=rest)
    day = today()
    with db.session(write=True) as s:
        assert len(list(s.scalars(select(MemberGroup)))) == 3

        def names(d):
            return [p.name for p in core.people(s, gid, d.isoformat(), None, "de")]

        assert names(day) == ["Leitung Muster", "Wach Muster"]
        assert len(names(day - timedelta(days=6))) == 3
        # an entry sent all the same (a phone with an older list) is taken, and then shows
        rec = core.save(s, core.SaveIn(group_id=gid, day=day, start_time="18:00", end_time="19:00", entries=[
            core.EntryIn(member_id=kid["id"], status="present")]), "test", may_add=True, may_edit_times=True)
        assert "Kind Muster" in [p.name for p in core.people(s, gid, day.isoformat(), rec, "de")]
        s.rollback()
