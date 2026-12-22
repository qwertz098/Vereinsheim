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


def test_invited_without_a_vote(admin):
    """Kristian, 2026-12-22: "Ja, einladen": who rests gets the invitation, says so, and still does not vote."""
    from sqlalchemy import select

    from app import db
    from app.assembly import core, meetings, papers
    from app.assembly.models import AsmInvitation, AsmMeeting

    adult = asm.Rules(min_age=18)
    kid = {"birth": date(2015, 1, 1), "joined": date(2020, 1, 1), "active": True}
    assert asm.voting_right(adult, date(2026, 5, 1), **kid, paused=True) == "too_young"  # not the rest's doing
    ok(admin.patch(f"{API}/club/modules", json={"assembly": True}))
    wach = member(admin, "Wach")
    ruht = member(admin, "Ruht", pauses=[span(5, 60)])
    teen = member(admin, "Teen", birth_date="2012-01-01", pauses=[span(5, 60)],
                  contacts=[{"kind": "guardian", "name": "Eva Eltern", "receives_messages": True}])
    member(admin, "Kind", birth_date="2020-01-01", pauses=[span(5, 60)])
    b = ok(admin.post(f"{API}/assembly/bodies", json={
        "name": "MV", "invite_days": 0, "invite_forms": ["post"], "min_age": 12, "proxies": True,
        "minors": "guardians_invited"}))
    m = ok(admin.post(f"{API}/assembly/meetings", json={"body_id": b["id"], "title": "MV", "start_time": "19:00",
                                                        "day": (today() + timedelta(days=30)).isoformat()}))
    url = f"{API}/assembly/meetings/{m['id']}"
    p = ok(admin.get(f"{url}/invite"))
    ok(admin.patch(f"{API}/members/{ruht['id']}", json={"birth_date": None}))
    assert ok(admin.get(f"{url}/invite"))["no_birth_date"] == 1  # counted among those invited too
    assert (p["voters"], p["resting"], p["copies"], p["letters"]) == (1, 2, 1, 4)
    assert p["excluded"] == {"paused": 2, "too_young": 1}
    assert ok(admin.post(f"{url}/invite", json={}))["letters"] == 4
    with db.session() as s:
        row = s.get(AsmMeeting, m["id"])
        body = core.meeting_body(s, row)
        said = {(i.member_id, i.guardian): papers.mail_text(s, row, i, "de", i.name)
                for i in s.scalars(select(AsmInvitation))}
        assert set(said) == {(wach["id"], False), (ruht["id"], False), (teen["id"], False), (teen["id"], True)}
        assert "ruht" not in said[wach["id"], False] and "Vollmacht" in said[wach["id"], False]
        assert "Mitgliedschaft ruht an diesem Tag" in said[ruht["id"], False]
        assert "Vollmacht" not in said[ruht["id"], False]
        assert "Die Mitgliedschaft von Teen Muster ruht" in said[teen["id"], True]
        from app.assembly import minutes
        assert {x.member_id for x in minutes._recipients(s, row, "entitled", "de")} == {wach["id"]}
        assert {v.member_id for v in core.circle(s, body, row.day).voters} == {wach["id"]}
        assert len(meetings.plan(s, row, body, ["post"], "de")[1]) == 4
    # the rest ends before the day: the invitation without a vote no longer holds, the letter is printed anew
    assert admin.get(f"{url}/letters").status_code == 200
    assert admin.post(f"{url}/invite", json={"again": True}).json()["code"] == "asm_nobody"
    ok(admin.patch(f"{API}/members/{ruht['id']}", json={"pauses": [span(5, 5)]}))
    again = ok(admin.post(f"{url}/invite", json={"again": True}))
    assert (again["letters"], again["failed"]) == (1, 0)
    states = {x["member_id"]: x["status"] for x in ok(admin.get(f"{url}/invitations"))["items"]}
    assert (states[ruht["id"]], states[wach["id"]]) == ("to_print", "printed")
    ok(admin.patch(f"{API}/members/{ruht['id']}", json={"pauses": [span(5, 60)]}))  # and back
    assert ok(admin.post(f"{url}/invite", json={"again": True}))["letters"] == 1
    ok(admin.post(f"{url}/open", json={}))
    seen = ok(admin.get(f"{url}/checkin"))
    assert [x["member_id"] for x in seen["people"]] == [wach["id"]] and seen["entitled"] == 1


def test_work_hours(admin):
    def owed(pauses, **kw):
        p = wh.Person(1, "1", date(1980, 1, 1), periods=((date(2020, 1, 1), None),), pauses=pauses)
        o = wh.obligation(p, 2026, wh.Rules(**kw))
        return o.minutes, o.why, o.months

    half = ((date(2026, 1, 1), date(2026, 6, 30)),)
    assert owed(half) == (300, "paused_part", 6)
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
    """Who rests stays on the list, marked and last, and is not expected; an entry made by hand counts."""
    from app import db
    from app.attendance import admin as att_admin
    from app.attendance import core

    gid = ok(admin.post(f"{API}/groups", json={"name": "Jugend"}))["id"]
    rest = [span(0, 5)]
    kid = member(admin, "Anna", groups=[{"group_id": gid}], pauses=rest)
    member(admin, "Wach", groups=[{"group_id": gid}])
    member(admin, "Leitung", groups=[{"group_id": gid, "role": "coach"}], pauses=rest)
    day = today()
    with db.session(write=True) as s:

        def rows(d, rec=None):
            return [(p.name.split()[0], p.resting, p.status) for p in core.people(s, gid, d.isoformat(), rec, "de")]

        assert rows(day) == [("Leitung", True, None), ("Wach", False, None), ("Anna", True, None)]
        assert not any(r[1] for r in rows(day + timedelta(days=6)))
        assert core.roster(s, gid, day.isoformat())[kid["id"]] == "participant"

        def cells():
            table = att_admin.month_table(s, gid, day.isoformat()[:7], "de")
            return {r.name.split()[0]: r.cells for r in table.rows}

        ref = {"group_id": gid, "day": day, "start_time": "18:00", "end_time": "19:00"}
        rec = core.save(s, core.SaveIn(**ref), "test", may_add=True, may_edit_times=True)
        assert cells() == {"Leitung": ["-"], "Wach": [""], "Anna": ["-"]}
        core.save(s, core.SaveIn(group_id=gid, day=day, session_id=rec.id, entries=[
            core.EntryIn(member_id=kid["id"], status="present")]), "test", may_add=True, may_edit_times=True)
        assert ("Anna", True, "present") in rows(day, rec) and cells()["Anna"] == ["present"]
        s.rollback()


# --- findings of the review (Fable, 2026-12-22) -----------------------------------------------------------------------

def test_review_1_a_whole_period_names_no_lower_rate():
    part = facts(pauses=((date(2026, 2, 1), None),))
    for percent in (0, 50):
        c, = charge([part], proration="period", paused_percent=percent)
        assert (c.amount_cents, c.resting, c.free) == (6000, 0, 0)
    rates = [*RATES, fees.Rate("family", None, None, 9000, date(2020, 1, 1))]
    awake = facts(2, family_id=7)
    c, = charge([facts(1, family_id=7, pauses=part.pauses), awake], rates=rates, payers={7: 1}, proration="period",
                paused_percent=50)
    assert (c.amount_cents, c.resting, c.free) == (9000, 0, 0)


def test_review_9_the_free_months_are_named(admin):
    import json

    from sqlalchemy import select

    from app import db, payrequests
    from app.models import FeeItem

    c, = charge([facts(pauses=((date(2026, 2, 15), date(2026, 4, 30)),))])
    assert (c.months, c.resting, c.free) == (4, 0, 2)
    ok(admin.post(f"{API}/fees/rates", json={"amount_cents": 6000, "valid_from": "2020-01-01"}))
    ok(admin.post(f"{API}/fees/rates", json={"kind": "family", "amount_cents": 9000, "valid_from": "2020-01-01"}))
    rests = [{"first_day": "2026-02-01", "last_day": "2026-03-31"}]
    member(admin, "Solo", pauses=rests)
    two = [member(admin, x, pauses=rests)["id"] for x in ("Eva", "Ben")]
    ok(admin.post(f"{API}/families", json={"name": "Muster", "member_ids": two, "payer_member_id": two[0]}))

    def said() -> list[str]:
        run = ok(admin.post(f"{API}/fees/runs", json={"period_start": "2026-01-01"}))
        with db.session() as s:
            items = list(s.scalars(select(FeeItem).where(FeeItem.run_id == run["id"]).order_by(FeeItem.payer_name)))
            lines = [x for i in items for x in json.loads(i.lines)]
            assert sum(bool(x.get("rest_free") or x.get("resting")) for x in lines) == 2  # a family says it once (19)
            texts = [text for i in items for text, _ in payrequests.positions(i, "de")]
        ok(admin.delete(f"{API}/fees/runs/{run['id']}"))
        return texts

    free = said()
    assert len(free) == 2 and all(x.endswith("4 Monate, weitere 2 ruhend, beitragsfrei") for x in free), free
    ok(admin.patch(f"{API}/fees/settings", json={"paused_percent": 50}))
    half = said()
    assert all(x.endswith("6 Monate, davon 2 ruhend zum ermäßigten Satz") for x in half), half


def test_review_5_6_joining_again_keeps_what_belongs_to_the_new_membership(admin):
    t = today()

    def at(days: int) -> str:
        return (t + timedelta(days=days)).isoformat()

    m = member(admin, left_on=at(60), pauses=[{"first_day": at(-90), "last_day": at(-80)}, span(50, None)])
    # the leaving day moves forward, planned times stay behind it
    m = ok(admin.patch(f"{API}/members/{m['id']}", json={"left_on": None, "pauses": [
        *m["pauses"][:1], {**m["pauses"][1], "last_day": at(-30)},
        {"first_day": at(-15), "last_day": at(-12)}, {"first_day": at(5), "last_day": at(30)}]}))
    m = ok(admin.patch(f"{API}/members/{m['id']}", json={"left_on": at(-40)}))
    assert len(m["pauses"]) == 4  # and refuse nothing
    m = ok(admin.post(f"{API}/members/{m['id']}/rejoin", json={"joined_on": at(-10)}))
    assert [(x["first_day"], x["last_day"]) for x in m["pauses"]] == [
        (at(-90), at(-80)), (at(-50), at(-40)), (at(5), at(30))]
    m = ok(admin.post(f"{API}/members/{m['id']}/rejoin/undo"))
    assert [(x["first_day"], x["last_day"]) for x in m["pauses"]] == [(at(-90), at(-80)), (at(-50), at(-40))]


def test_review_7_a_time_outside_every_membership_is_refused(admin):
    gone = {"first_day": "2024-02-01", "last_day": "2024-03-01"}
    r = admin.post(f"{API}/members", json={"first_name": "A", "last_name": "B", "joined_on": "2020-01-01",
                                           "left_on": "2023-12-31", "pauses": [gone]})
    assert r.status_code == 400 and r.json()["code"] == "pause_outside_member"
    m = member(admin, pauses=[gone])
    # planned first, then the member leaves before: the form sends the time again, and that is no error
    m = ok(admin.patch(f"{API}/members/{m['id']}", json={"left_on": "2023-12-31"}))
    ok(admin.patch(f"{API}/members/{m['id']}", json={"city": "Bonn", "pauses": m["pauses"]}))
    r = admin.patch(f"{API}/members/{m['id']}", json={"pauses": [*m["pauses"], {"first_day": "2024-05-01"}]})
    assert r.status_code == 400 and r.json()["code"] == "pause_outside_member"


def test_review_8_10_supplementary_runs_follow_the_times_and_the_share(admin):
    ok(admin.post(f"{API}/fees/rates", json={"amount_cents": 6000, "valid_from": "2020-01-01"}))
    ok(admin.patch(f"{API}/fees/settings", json={"direct_debit": False, "creditor_name": "TSV",
                                                 "creditor_iban": "DE89370400440532013000"}))
    m = member(admin, pauses=[{"first_day": "2026-02-01", "last_day": "2026-05-31"}])
    run = ok(admin.post(f"{API}/fees/runs", json={"period_start": "2026-01-01"}))
    ok(admin.post(f"{API}/fees/runs/{run['id']}/finalize", json={"due_on": (today() + timedelta(30)).isoformat()}))

    def more() -> list[int]:
        extra = ok(admin.post(f"{API}/fees/runs", json={"period_start": "2026-01-01", "kind": "supplement"}))
        ok(admin.delete(f"{API}/fees/runs/{extra['id']}"))
        return [i["amount_cents"] for i in extra["items"]]

    assert more() == []
    ok(admin.patch(f"{API}/members/{m['id']}", json={"pauses": [{"first_day": "2026-02-01",
                                                                 "last_day": "2026-03-31"}]}))
    assert more() == [2000]  # back two months earlier
    ok(admin.patch(f"{API}/members/{m['id']}", json={"pauses": [{"first_day": "2026-01-01"}]}))
    assert more() == []  # a longer rest pays nothing back
    ok(admin.patch(f"{API}/fees/settings", json={"paused_percent": 50}))
    assert more() == [1000]  # six months at half the fee, 20.00 collected


def test_review_12_work_hours_say_that_the_membership_rested():
    p = wh.Person(1, "1", date(1980, 1, 1), periods=((date(2026, 3, 1), None),),
                  pauses=((date(2026, 7, 1), date(2026, 12, 31)),))
    assert wh.obligation(p, 2026, wh.Rules()) == wh.Owed(200, "paused_part", 4)
    assert wh.obligation(p, 2026, wh.Rules(paused_free=False)) == wh.Owed(500, "prorated", 10)


def test_review_16_the_list_needs_no_query_more(admin):
    from sqlalchemy import event

    from app import db
    from app.attendance import core

    gid = ok(admin.post(f"{API}/groups", json={"name": "Jugend"}))["id"]
    member(admin, groups=[{"group_id": gid}], pauses=[span(1, 1)])
    seen: list[str] = []
    with db.session() as s:
        event.listen(s.get_bind(), "before_cursor_execute", lambda *a: seen.append(a[2]))
        core.people(s, gid, today().isoformat(), None, "de")
    assert len([x for x in seen if x.lstrip().upper().startswith("SELECT")]) == 2, seen


def test_review_21_a_family_with_a_cap_and_a_fee_year_from_july():
    rates = [*RATES, fees.Rate("family", None, None, 9000, date(2020, 1, 1))]
    whole = ((date(2025, 12, 1), None),)
    both = [facts(1, family_id=7, pauses=whole), facts(2, family_id=7, pauses=whole)]
    assert charge(both, rates=rates, payers={7: 1}, family_cap=True) == []
    one = [facts(1, family_id=7, pauses=whole), facts(2, family_id=7)]
    assert [c.amount_cents for c in charge(one, rates=rates, payers={7: 1}, family_cap=True)] == [6000]
    assert [c.amount_cents for c in charge(one, rates=rates, payers={7: 1})] == [9000]
    year = fees.period_of(date(2026, 1, 15), 12, 7)
    assert year == fees.Period(date(2025, 7, 1), date(2026, 6, 30))
    c, = fees.charges([facts(pauses=((date(2025, 11, 1), date(2026, 1, 31)),))], RATES, [], {}, year, "month")
    assert (c.months, c.amount_cents, c.free) == (9, 4500, 3)


def test_review_21_the_departments_of_the_report(admin):
    dep = ok(admin.post(f"{API}/departments", json={"name": "Turnen"}))["id"]
    belongs = {"departments": [{"department_id": dep, "joined_on": "2020-01-01"}]}
    member(admin, "Wach", **belongs)
    member(admin, "Ruht", pauses=[{"first_day": "2025-12-01"}], **belongs)

    def totals():
        got = ok(admin.get(f"{API}/statistics/report", params={"as_of": "2026-01-01"}))["sections"]
        return [x["total"]["total"] for x in got]

    assert totals() == [2, 2]
    ok(admin.patch(f"{API}/statistics/settings", json={"report_paused": False}))
    assert totals() == [1, 1]


def test_review_21_final_deletion_takes_the_times_along(admin):
    from sqlalchemy import func, select

    from app import db
    from app.models import MemberPause

    from .test_archive import archive_it, purge

    m = member(admin, left_on="2024-12-31", pauses=[{"first_day": "2024-01-01"}])
    ok(archive_it(admin, m["id"]))
    ok(purge(admin, m["id"], "Mia Muster"))
    with db.session() as s:
        assert s.scalar(select(func.count()).select_from(MemberPause)) == 0
