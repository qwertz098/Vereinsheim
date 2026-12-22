"""Findings of the review of every function from set-up to leaving (2026-12-22): dead ends, and things that were
possible though they should not be. docs/testing.md maps the findings to these tests."""

from datetime import date, timedelta

import pytest

from app import db

from .test_coachpay import (
    API,
    CLUB_IBAN,
    code,
    d,
    finalize,
    group,
    held,
    lead,
    member,
    new_run,
    ok,
)
from .test_coachpay import rate as coach_rate

T = date.today()


def mem(c, first: str, joined: str = "2020-01-01", **kw) -> dict:
    return ok(c.post(f"{API}/members", json={"first_name": first, "last_name": "X", "joined_on": joined, **kw}))


def family(c, ids: list[int], payer: int | None = None) -> dict:
    return ok(c.post(f"{API}/families", json={"name": "F", "member_ids": ids, "payer_member_id": payer}))


def run(c, kind: str = "main") -> dict:
    return ok(c.post(f"{API}/fees/runs", json={"period_start": "2026-01-01", "kind": kind}))


def fin(c, r: dict) -> dict:
    return ok(c.post(f"{API}/fees/runs/{r['id']}/finalize", json={}))


def cancel(c, r: dict) -> dict:
    return ok(c.post(f"{API}/fees/runs/{r['id']}/cancel", json={"reason": "wrong"}))


def amounts(r: dict) -> list[tuple[str, int, str]]:
    return sorted((i["payer_name"], i["amount_cents"], i["problem"]) for i in r["items"])


@pytest.fixture
def fees(admin):
    """No direct debit; 60 a year alone, 90 for a family."""
    ok(admin.patch(f"{API}/fees/settings", json={"direct_debit": False}))
    for kind, cents in (("person", 6000), ("family", 9000)):
        ok(admin.post(f"{API}/fees/rates", json={"kind": kind, "amount_cents": cents, "valid_from": "2020-01-01"}))
    return admin


# --- fees after a change of families ---------------------------------------------------------------------------------

def test_a_family_formed_after_the_run_is_not_charged_again(fees):
    a, b = mem(fees, "A"), mem(fees, "B")
    first = fin(fees, run(fees))
    each = first["items"][0]["amount_cents"]
    family(fees, [a["id"], b["id"]], a["id"])
    draft = run(fees, "supplement")
    assert draft["items"] == []
    ok(fees.delete(f"{API}/fees/runs/{draft['id']}"))
    # a new member of the family: what the two paid alone counts for the family fee
    f = ok(fees.get(f"{API}/families"))["items"][0]
    kid = mem(fees, "C")
    ok(fees.patch(f"{API}/families/{f['id']}", json={"member_ids": [a["id"], b["id"], kid["id"]]}))
    due = sum(i["amount_cents"] for i in run(fees, "supplement")["items"])
    assert due == max(0, each * 3 // 2 - each * 2) == 0  # 90 for the family, 120 are paid


def test_a_family_dissolved_after_the_run_is_not_charged_again(fees):
    a, b = mem(fees, "A"), mem(fees, "B")
    f = family(fees, [a["id"], b["id"]], a["id"])
    fin(fees, run(fees))
    ok(fees.delete(f"{API}/families/{f['id']}"))
    assert run(fees, "supplement")["items"] == []


def test_somebody_new_is_still_charged_by_the_supplementary_run(fees):
    mem(fees, "A")
    each = fin(fees, run(fees))["items"][0]["amount_cents"]
    mem(fees, "B")
    assert amounts(run(fees, "supplement")) == [("B X", each, "transfer")]


def test_a_main_run_made_again_leaves_out_what_the_supplementary_run_collected(fees):
    mem(fees, "A")
    main = fin(fees, run(fees))
    mem(fees, "B")
    fin(fees, run(fees, "supplement"))
    cancel(fees, main)
    assert [i["payer_name"] for i in run(fees)["items"]] == ["A X"]


def test_a_family_that_gets_its_payer_after_the_run_can_be_asked(fees):
    a = mem(fees, "A")
    f = family(fees, [a["id"]])
    mem(fees, "Z")
    main = fin(fees, run(fees))
    lost = next(i for i in main["items"] if i["problem"] == "no_payer")
    ok(fees.patch(f"{API}/families/{f['id']}", json={"payer_member_id": a["id"]}))

    def open_claims() -> dict[int, int]:
        rows = ok(fees.get(f"{API}/payments/claims", params={"state": "open"}))["items"]
        return {x["item_id"]: x["open_cents"] for x in rows}

    assert open_claims()[lost["id"]] == lost["amount_cents"]
    again = fin(fees, run(fees, "supplement"))
    assert amounts(again) == [("A X", lost["amount_cents"], "transfer")]
    claims = open_claims()
    assert lost["id"] not in claims and claims[again["items"][0]["id"]] == lost["amount_cents"]
    assert run(fees, "supplement")["items"] == []  # asked once
    # the supplementary run cancelled: the first claim is back, and can be asked for again
    draft = next(r for r in ok(fees.get(f"{API}/fees/runs"))["items"] if r["status"] == "draft")
    ok(fees.delete(f"{API}/fees/runs/{draft['id']}"))
    cancel(fees, again)
    assert open_claims()[lost["id"]] == lost["amount_cents"]
    assert amounts(run(fees, "supplement")) == [("A X", lost["amount_cents"], "transfer")]


# --- leaving and joining again ----------------------------------------------------------------------------------------

def test_joining_again_does_not_bring_the_old_groups_back(admin):
    g = ok(admin.post(f"{API}/groups", json={"name": "G"}))
    a = mem(admin, "A", groups=[{"group_id": g["id"], "role": "coach", "since": "2020-01-01"}])
    ok(admin.patch(f"{API}/members/{a['id']}", json={"left_on": "2023-12-31"}))
    back = ok(admin.post(f"{API}/members/{a['id']}/rejoin", json={"joined_on": T.isoformat()}))
    assert [(x["role"], x["until"]) for x in back["groups"]] == [("coach", "2023-12-31")]
    # groups of the new membership go when the joining again is taken back
    old = {k: v for k, v in back["groups"][0].items() if k not in ("group", "current")}
    ok(admin.patch(f"{API}/members/{a['id']}", json={"groups": [
        old, {"group_id": g["id"], "role": "participant", "since": T.isoformat()}]}))
    undone = ok(admin.post(f"{API}/members/{a['id']}/rejoin/undo"))
    assert [x["role"] for x in undone["groups"]] == ["coach"]


def test_a_notice_entered_after_the_last_day_does_not_block_joining_again(admin):
    a = mem(admin, "A")
    ok(admin.patch(f"{API}/members/{a['id']}", json={"notice_on": "2024-01-05", "left_on": "2023-12-31"}))
    assert ok(admin.post(f"{API}/members/{a['id']}/rejoin", json={"joined_on": T.isoformat()}))["status"] == "active"


def test_the_consent_link_ends_with_the_archive(admin):
    text = ok(admin.post(f"{API}/consents/texts", json={"content": {"de": {"title": "Foto", "body": "x"}}}))
    a = mem(admin, "A")
    path = ok(admin.post(f"{API}/consents/links", json={"member_ids": [a["id"]]}))["items"][0]["path"]
    body = {"token": path.split("#")[1], "answers": {str(text["id"]): True}}
    ok(admin.patch(f"{API}/members/{a['id']}", json={"left_on": "2023-12-31"}))
    ok(admin.post(f"{API}/members/{a['id']}/archive"))
    assert code(admin.post(f"{API}/public/consent/answer", json=body)) == "link_invalid"
    ok(admin.post(f"{API}/members/{a['id']}/unarchive"))
    ok(admin.post(f"{API}/public/consent/answer", json=body))


# --- coaches ----------------------------------------------------------------------------------------------------------

def test_a_paid_session_is_not_deleted_and_paid_again(admin):
    ok(admin.patch(f"{API}/club/modules", json={"coachpay": True}))
    ok(admin.patch(f"{API}/coachpay/settings", json={"period": "month"}))
    ok(admin.patch(f"{API}/fees/settings", json={"creditor_name": "TSV Muster", "creditor_iban": CLUB_IBAN}))
    g = group(admin, "U12")
    coach = member(admin, "Cleo", groups=lead(g))
    coach_rate(admin, "club", 0, "coach", "session", 1500, d(-400))
    sid = held(admin, g, d(3), {coach: "p"})["session"]["session_id"]
    paid = finalize(admin, new_run(admin, d(0)))
    assert paid["total"] == 1500
    assert code(admin.delete(f"{API}/attendance/session/{sid}")) == "att_session_paid"
    ok(admin.post(f"{API}/coachpay/runs/{paid['id']}/cancel", json={"reason": "wrong"}))
    ok(admin.delete(f"{API}/attendance/session/{sid}"))


def test_planned_sessions_stay_payable_when_the_weekly_time_is_deleted(admin):
    ok(admin.patch(f"{API}/club/modules", json={"coachpay": True}))
    ok(admin.patch(f"{API}/coachpay/settings", json={"period": "month"}))
    ok(admin.patch(f"{API}/fees/settings", json={"creditor_name": "TSV Muster", "creditor_iban": CLUB_IBAN}))
    g = group(admin, "U12")
    coach = member(admin, "Cleo", groups=lead(g))
    coach_rate(admin, "club", 0, "coach", "session", 1500, d(-400))
    slot = ok(admin.post(f"{API}/attendance/schedules", json={
        "group_id": g, "weekday": T.weekday(), "start_time": "17:00", "end_time": "18:30", "valid_from": "2020-01-01"}))
    token = ok(admin.post(f"{API}/coaches", json={"member_id": coach}))["path"].split("#")[1]
    ok(admin.post(f"{API}/public/coach/session/save", json={
        "token": token, "group_id": g, "day": T.isoformat(), "schedule_id": slot["id"],
        "entries": [{"member_id": coach, "status": "present"}]}))
    r = new_run(admin, T.isoformat())
    assert r["total"] == 1500
    ok(admin.delete(f"{API}/attendance/schedules/{slot['id']}"))
    after = ok(admin.post(f"{API}/coachpay/runs/{r['id']}/recompute"))
    assert after["total"] == 1500 and after["notices"] == r["notices"]


@pytest.mark.parametrize("only", ["coachpay", "workhours", "qualifications"])
def test_a_coach_link_that_opens_can_be_seen_and_blocked(admin, only):
    from app import coachlinks

    g = group(admin, "U12")
    link = ok(admin.post(f"{API}/coaches", json={"member_id": member(admin, "Cleo", groups=lead(g))}))
    ok(admin.patch(f"{API}/club/modules", json={m: m == only for m in coachlinks.MODULES}))
    start = {"token": link["path"].split("#")[1]}
    if only == "qualifications":  # the others open once there is a payment or a shift to lead
        ok(admin.post(f"{API}/public/coach/start", json=start))
    assert ok(admin.get(f"{API}/coaches"))["items"]
    ok(admin.delete(f"{API}/coaches/links/{link['id']}"))
    assert code(admin.post(f"{API}/public/coach/start", json=start)) == "link_invalid"


# --- modules ----------------------------------------------------------------------------------------------------------

def test_who_leaves_gives_up_the_shifts_after_the_last_day(admin):
    from sqlalchemy import select

    from app.models import Member
    from app.workhours import core
    from app.workhours.models import WhSignup, WhSlot, WhTask

    a, b = mem(admin, "A"), mem(admin, "B")
    with db.session(write=True) as s:
        task = WhTask(name="Party", day=T.isoformat())
        s.add(task)
        s.flush()
        slots = {}
        for days in (5, 20):
            row = WhSlot(task_id=task.id, day=(T + timedelta(days)).isoformat(), start_time="10:00", end_time="12:00",
                         needed=1, minutes=120)
            s.add(row)
            s.flush()
            slots[days] = row.id
            s.add(WhSignup(slot_id=row.id, member_id=a["id"], state="signed"))
            s.add(WhSignup(slot_id=row.id, member_id=b["id"], state="waiting"))
        s.get(Member, a["id"]).left_on = (T + timedelta(10)).isoformat()
    with db.session(write=True) as s:
        core.daily(s, 10, T)
    with db.session() as s:
        rows = {(x.slot_id, x.member_id): x.state for x in s.scalars(select(WhSignup))}
    assert rows[(slots[5], a["id"])] == "signed"  # still a member that day
    assert rows.get((slots[20], a["id"])) != "signed" and rows[(slots[20], b["id"])] == "signed"


def test_a_meeting_opened_by_mistake_can_be_moved_again(admin):
    ok(admin.patch(f"{API}/club/modules", json={"assembly": True}))
    ann = mem(admin, "Ann", birth_date="1980-01-01")
    body = ok(admin.post(f"{API}/assembly/bodies", json={"name": "Members", "kind": "general"}))["id"]
    day = (T + timedelta(60)).isoformat()
    m = ok(admin.post(f"{API}/assembly/meetings", json={
        "body_id": body, "title": "AGM", "day": day, "start_time": "19:00", "place": "Hall"}))
    url = f"{API}/assembly/meetings/{m['id']}"
    assert code(admin.post(f"{url}/unopen")) == "asm_not_open"
    ok(admin.post(f"{url}/open"))
    assert code(admin.delete(url)) == "asm_meeting_kept"
    back = ok(admin.post(f"{url}/unopen"))
    assert (back["status"], back["opened_at"], back["entitled_count"]) == ("planned", None, 0)
    # once somebody checked in it was held
    assert ok(admin.post(f"{url}/open"))["recorded"] is False
    ok(admin.post(f"{url}/checkin", json={"member_id": ann["id"], "state": "present"}))
    assert ok(admin.get(url))["recorded"] is True
    assert code(admin.post(f"{url}/unopen")) == "asm_recorded"


def test_an_exercise_with_a_discipline_can_be_saved_with_competitions_off(admin):
    ok(admin.patch(f"{API}/club/modules", json={"training": True, "competitions": True}))
    dis = ok(admin.post(f"{API}/competitions/disciplines", json={"name": "100 m"}))["id"]
    e = ok(admin.post(f"{API}/training/exercises", json={"title": "Sprints", "discipline_id": dis}))
    ok(admin.patch(f"{API}/club/modules", json={"competitions": False}))
    url = f"{API}/training/exercises"
    saved = ok(admin.post(url, json={"id": e["id"], "title": "Sprints 2", "discipline_id": dis}))
    assert saved["title"] == "Sprints 2"
    assert code(admin.post(url, json={"title": "New", "discipline_id": dis})) == "tr_unknown_discipline"
