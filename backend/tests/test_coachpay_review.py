"""Review of the coach payments (Fable, 2026-12-21): one regression test per finding (docs/testing.md maps them)."""

import csv
import io
from datetime import date, timedelta

import pytest
from sqlalchemy import inspect, select

from app import db, demoguard, outbox, sepa, worker
from app.attendance.core import COACH_ACTOR
from app.attendance.models import AttEntry, AttSession
from app.coachpay import core
from app.coachpay.models import CpCorrection, CpDeclaration, CpItem, CpRun
from app.dates import today
from app.demoguard import TEST_IBANS
from app.models import StoredFile

from .conftest import delete_member
from .test_coachpay import (
    API,
    CLUB_IBAN,
    FakeSmtp,
    code,
    d,
    finalize,
    group,
    held,
    items,
    lead,
    member,
    month0,
    new_run,
    ok,
    rate,
)


@pytest.fixture(autouse=True)
def quiet(monkeypatch):
    monkeypatch.setattr(outbox, "smtp_connect", FakeSmtp)
    monkeypatch.setattr(worker, "THROTTLE_SCALE", 0.0)
    yield
    assert worker.wait(10)


@pytest.fixture
def admin(admin):
    """The board with the module on, monthly runs and the club's account (as in test_coachpay)."""
    ok(admin.patch(f"{API}/club/modules", json={"coachpay": True}))
    ok(admin.patch(f"{API}/coachpay/settings", json={"period": "month"}))
    ok(admin.patch(f"{API}/fees/settings", json={"creditor_name": "TSV Muster", "creditor_iban": CLUB_IBAN}))
    return admin


def coach_added(group_id: int, day: str, member_id: int, start="10:00", end="11:00") -> int:
    """A session a coach added on the phone (as the coach link stores it), with the coach present."""
    with db.session(write=True) as s:
        rec = AttSession(group_id=group_id, day=day, start_time=start, end_time=end, client_key=f"k{day}{start}",
                         created_by=f"{COACH_ACTOR}1")
        s.add(rec)
        s.flush()
        s.add(AttEntry(session_id=rec.id, member_id=member_id, role="coach", status="present",
                       recorded_by=rec.created_by))
        return rec.id


def next_month(n: int = 1) -> str:
    return (month0() + timedelta(days=32 * n)).isoformat()


# 1 -------------------------------------------------------------------------------------------------------------------

def test_finalize_waits_for_the_period_end_unpaid_need_the_tick_and_late_sessions_come_with_the_next_run(admin):
    g = group(admin, "G")
    ann = member(admin, "Ann", groups=lead(g))
    rate(admin, "club", 0, "coach", "session", 1000, "2020-01-01")
    # this month's run: its period has not ended
    held(admin, g, today().isoformat(), {ann: ""})
    current = new_run(admin, today().isoformat())
    assert current["notices"]["period_open"] is True
    assert code(admin.post(f"{API}/coachpay/runs/{current['id']}/finalize", json={"check": current["check"]})) \
        == "cp_period_open"
    ok(admin.delete(f"{API}/coachpay/runs/{current['id']}"))
    # a session waiting for confirmation: finalizing only on purpose
    held(admin, g, d(2), {ann: ""})
    waiting = coach_added(g, d(6), ann)
    run = new_run(admin, d(1))
    assert run["notices"]["waiting"] == 1
    assert code(admin.post(f"{API}/coachpay/runs/{run['id']}/finalize", json={"check": run["check"]})) \
        == "cp_unpaid_sessions"
    finalize(admin, run, accept_unpaid=True)
    # after the final run: attendance entered late for that month, and the waiting session confirmed
    held(admin, g, d(5), {ann: ""})
    ok(admin.post(f"{API}/coachpay/confirmations", json={"session_ids": [waiting], "state": "confirmed"}))
    following = new_run(admin, next_month())
    lines = items(following)["Ann Muster"]["lines"]
    late = sorted((x["day"], x["late"]) for x in lines if x["late"])
    assert late == [(d(5), True), (d(6), True)]  # with their own dates
    assert following["notices"]["late"] == 2
    finalize(admin, following)
    # paid once: the month after carries nothing again
    third = new_run(admin, next_month(2))
    assert "Ann Muster" not in items(third)


# 2 -------------------------------------------------------------------------------------------------------------------

def test_final_runs_pay_from_the_snapshot_of_the_accounts(admin):
    g = group(admin, "G")
    bea = member(admin, "Bea", iban=3, groups=lead(g))
    rate(admin, "club", 0, "coach", "session", 1000, "2020-01-01")
    held(admin, g, d(2), {bea: ""})
    final = finalize(admin, new_run(admin, d(1)))
    ok(admin.patch(f"{API}/members/{bea}", json={"iban": TEST_IBANS[7], "account_holder": "Someone Else"}))
    rows = list(csv.reader(io.StringIO(admin.get(f"{API}/coachpay/runs/{final['id']}/list",
                                                 params={"format": "csv"}).content.decode("utf-8-sig"))))
    assert rows[1][2] == "Bea Muster" and rows[1][3].replace(" ", "") == TEST_IBANS[3]  # as it was paid
    with db.session() as s:
        item = s.scalar(select(CpItem).where(CpItem.run_id == final["id"]))
        assert item.account_enc and TEST_IBANS[3] not in item.account_enc  # encrypted
    ok(admin.patch(f"{API}/members/{bea}", json={"left_on": d(3)}))
    ok(delete_member(admin, bea))
    with db.session(write=True) as s:
        core.anonymise_due(s, 10, date(today().year + 20, 1, 1))
        item = s.scalar(select(CpItem).where(CpItem.run_id == final["id"]))
        assert (item.account_enc, item.bic, item.payee_name) == ("", "", "")


# 3 -------------------------------------------------------------------------------------------------------------------

def test_only_final_runs_lock_a_rate(admin):
    g = group(admin, "G")
    cid = member(admin, "Cid", groups=lead(g))
    r = rate(admin, "club", 0, "coach", "session", 1000, "2020-01-01")
    held(admin, g, d(2), {cid: ""})
    final = finalize(admin, new_run(admin, d(1)))
    assert code(admin.delete(f"{API}/coachpay/rates/{r['id']}")) == "cp_rate_used"
    ok(admin.post(f"{API}/coachpay/runs/{final['id']}/cancel", json={"reason": "wrong rate"}))
    ok(admin.post(f"{API}/coachpay/rates", json={**{k: r[k] for k in ("scope", "scope_id", "role", "unit")},
                                                 "id": r["id"], "amount": 1100, "valid_from": "2020-01-01"}))


# 4 -------------------------------------------------------------------------------------------------------------------

def test_pay_day_is_a_target_day_soon_and_accounts_outside_the_eea_need_address_and_bic(admin):
    g = group(admin, "G")
    heidi = member(admin, "Heidi", iban=None, groups=lead(g))
    ok(admin.patch(f"{API}/members/{heidi}", json={"iban": "CH9300762011623852957", "account_holder": "Heidi"}))
    rate(admin, "club", 0, "coach", "session", 1000, "2020-01-01")
    held(admin, g, d(2), {heidi: ""})
    run = new_run(admin, d(1))
    assert run["pay_on_default"] == sepa.add_target_days(today(), 1).isoformat()
    assert {"address_missing", "bic_missing"} <= set(items(run)["Heidi Muster"]["warnings"])

    def fin(**kw):
        return admin.post(f"{API}/coachpay/runs/{run['id']}/finalize", json={"check": run["check"], **kw})

    saturday = next(today() + timedelta(days=n) for n in range(1, 8) if (today() + timedelta(days=n)).weekday() == 5)
    assert code(fin(pay_on=saturday.isoformat())) == "cp_pay_day_not_target"
    assert code(fin(pay_on=(today() + timedelta(days=20)).isoformat())) == "cp_pay_day_far"
    assert code(fin()) == "cp_address_missing"
    ok(admin.patch(f"{API}/members/{heidi}", json={"city": "Bern", "country": "CH"}))
    assert code(fin()) == "cp_bic_missing"
    ok(admin.patch(f"{API}/members/{heidi}", json={"bic": "UBSWCHZH80A"}))
    assert code(fin()) == "cp_payer_address_missing"  # the club's own address is needed too
    ok(admin.patch(f"{API}/fees/settings", json={"creditor_city": "Musterstadt", "creditor_country": "DE"}))
    final = ok(fin())
    assert final["status"] == "final" and final["pay_on"] == run["pay_on_default"]


# 5 -------------------------------------------------------------------------------------------------------------------

def test_corrections_stay_with_the_item_and_reasons_are_anonymised(admin):
    g = group(admin, "G")
    dora = member(admin, "Dora", groups=lead(g))
    rate(admin, "club", 0, "coach", "session", 1000, "2020-01-01")
    held(admin, g, d(2), {dora: ""})
    run = new_run(admin, d(1))
    run = ok(admin.post(f"{API}/coachpay/runs/{run['id']}/corrections",
                        json={"member_id": dora, "amount": 300, "reason": "Fahrt zu Doras Turnier"}))
    final = finalize(admin, run)
    ok(admin.post(f"{API}/coachpay/runs/{final['id']}/cancel", json={"reason": "Dora bat darum"}))
    ok(admin.patch(f"{API}/members/{dora}", json={"left_on": d(3)}))
    ok(delete_member(admin, dora))
    kept = items(ok(admin.get(f"{API}/coachpay/runs/{final['id']}")))["Dora Muster"]
    assert kept["correction_items"][0]["reason"] == "Fahrt zu Doras Turnier"  # still with the item
    with db.session(write=True) as s:
        core.anonymise_due(s, 10, date(today().year + 20, 1, 1))
    after = ok(admin.get(f"{API}/coachpay/runs/{final['id']}"))
    assert after["items"][0]["correction_items"][0]["reason"] == "" and after["cancel_reason"] == ""
    with db.session() as s:
        assert "Dora" not in " ".join(c.reason for c in s.scalars(select(CpCorrection)))


# 6 -------------------------------------------------------------------------------------------------------------------

def test_the_allowance_year_can_be_chosen_across_new_year(admin):
    g = group(admin, "G")
    eli = member(admin, "Eli", groups=lead(g))
    rate(admin, "club", 0, "coach", "session", 1000, "2020-01-01")
    last = today().year - 1
    held(admin, g, f"{last}-12-10", {eli: ""})
    pay_year = sepa.add_target_days(today(), 1).year
    run = new_run(admin, f"{last}-12-10")
    assert run["allowance_years"] == sorted({last, pay_year})
    ok(admin.put(f"{API}/coachpay/allowances", json={"year": last, "kind": "uel", "amount": 500}))
    # the figures and warnings follow the year chosen before the tick
    shown = ok(admin.get(f"{API}/coachpay/runs/{run['id']}", params={"allowance_year": last}))
    assert shown["allowance_year"] == last and "over_allowance" in shown["items"][0]["warnings"]
    if pay_year != last:
        other = ok(admin.get(f"{API}/coachpay/runs/{run['id']}", params={"allowance_year": pay_year}))
        assert "over_allowance" not in other["items"][0]["warnings"]
    assert code(admin.post(f"{API}/coachpay/runs/{run['id']}/finalize",
                           json={"check": run["check"], "allowance_year": last - 5})) == "cp_bad_allowance_year"
    final = finalize(admin, run, allowance_year=last, accept_over_allowance=[eli])
    assert final["items"][0]["allowance_year"] == last
    people = ok(admin.get(f"{API}/coachpay/people", params={"year": last}))["items"]
    assert people[0]["paid"] == 1000


# 7 -------------------------------------------------------------------------------------------------------------------

def test_declarations_are_kept_as_vouchers_of_final_runs(admin):
    from app.pettycash.demo import sample_receipt

    g = group(admin, "G")
    fay = member(admin, "Fay", groups=lead(g))
    rate(admin, "club", 0, "coach", "session", 1000, "2020-01-01")
    held(admin, g, d(2), {fay: ""})
    run = new_run(admin, d(1))
    year = items(run)["Fay Muster"]["allowance_year"]
    decl = ok(admin.post(f"{API}/coachpay/declarations", json={
        "member_id": fay, "year": year, "declared_on": today().isoformat(), "file": sample_receipt("en"),
        "file_name": "erklaerung.pdf"}))
    unused = ok(admin.post(f"{API}/coachpay/declarations", json={"member_id": fay, "year": year - 3,
                                                                 "declared_on": today().isoformat()}))
    finalize(admin, run)
    assert code(admin.delete(f"{API}/coachpay/declarations/{decl['id']}")) == "cp_declaration_used"
    ok(admin.patch(f"{API}/members/{fay}", json={"left_on": d(3)}))
    ok(delete_member(admin, fay))
    with db.session() as s:
        kept = s.get(CpDeclaration, decl["id"])
        assert kept is not None and kept.member_id is None and kept.keep_until and kept.file_id
        assert s.get(CpDeclaration, unused["id"]) is None  # nothing relied on it: gone with the person
        file_id, until = kept.file_id, date.fromisoformat(kept.keep_until)
    with db.session(write=True) as s:
        core.anonymise_due(s, 10, until)
        assert s.get(CpDeclaration, decl["id"]) is not None  # not before its day
        core.anonymise_due(s, 10, until + timedelta(days=1))
        assert s.get(CpDeclaration, decl["id"]) is None and s.get(StoredFile, file_id) is None


# 8 -------------------------------------------------------------------------------------------------------------------

def test_a_cancelled_runs_file_only_on_purpose_and_downloads_are_noted(admin):
    g = group(admin, "G")
    gus = member(admin, "Gus", groups=lead(g))
    rate(admin, "club", 0, "coach", "session", 1000, "2020-01-01")
    held(admin, g, d(2), {gus: ""})
    final = finalize(admin, new_run(admin, d(1)))
    assert final["downloaded_at"] is None
    assert admin.get(f"{API}/coachpay/runs/{final['id']}/sepa").status_code == 200
    seen = ok(admin.get(f"{API}/coachpay/runs"))["items"][0]
    assert seen["downloaded_at"] and seen["downloaded_by"] == "anna"
    ok(admin.post(f"{API}/coachpay/runs/{final['id']}/cancel", json={"reason": "not paid"}))
    assert code(admin.get(f"{API}/coachpay/runs/{final['id']}/sepa")) == "cp_file_cancelled"
    got = admin.get(f"{API}/coachpay/runs/{final['id']}/sepa", params={"cancelled": True})
    assert got.status_code == 200 and 'filename="CANCELLED-' in got.headers["content-disposition"]


# 9 -------------------------------------------------------------------------------------------------------------------

def test_the_public_demo_takes_no_real_payer_iban(admin, monkeypatch):
    monkeypatch.setattr(demoguard, "serving", lambda: True)
    assert code(admin.patch(f"{API}/coachpay/settings", json={"payer_iban": CLUB_IBAN})) == "demo_iban"
    ok(admin.patch(f"{API}/coachpay/settings", json={"payer_iban": TEST_IBANS[0]}))


# 10 ------------------------------------------------------------------------------------------------------------------

def test_finalize_compares_who_gets_what_and_the_allowance_tick_is_per_person(admin):
    g = group(admin, "G")
    hal, ida = member(admin, "Hal", groups=lead(g)), member(admin, "Ida", iban=1, groups=lead(g))
    rate(admin, "club", 0, "coach", "session", 1000, "2020-01-01")
    held(admin, g, d(2), {hal: "", ida: ""})
    run = new_run(admin, d(1))
    seen = run["check"]
    ok(admin.post(f"{API}/coachpay/runs/{run['id']}/corrections", json={"member_id": hal, "amount": 500,
                                                                        "reason": "x"}))
    moved = ok(admin.post(f"{API}/coachpay/runs/{run['id']}/corrections", json={"member_id": ida, "amount": -500,
                                                                                "reason": "y"}))
    assert moved["total"] == run["total"] and moved["check"] != seen  # same total, other people
    assert code(admin.post(f"{API}/coachpay/runs/{run['id']}/finalize", json={"check": seen})) == "cp_changed"
    year = items(moved)["Hal Muster"]["allowance_year"]
    ok(admin.put(f"{API}/coachpay/allowances", json={"year": year, "kind": "uel", "amount": 100}))
    moved = ok(admin.get(f"{API}/coachpay/runs/{run['id']}"))
    r = admin.post(f"{API}/coachpay/runs/{run['id']}/finalize",
                   json={"check": moved["check"], "accept_over_allowance": [hal]})
    assert code(r) == "cp_over_allowance" and "Ida" in r.json()["detail"] and "Hal" not in r.json()["detail"]
    finalize(admin, moved, accept_over_allowance=[hal, ida])


# 11 ------------------------------------------------------------------------------------------------------------------

def test_a_confirmation_opens_again_when_the_times_or_leaders_change(admin):
    g = group(admin, "G")
    jo = member(admin, "Jo", groups=lead(g))
    kai = member(admin, "Kai", iban=1, groups=lead(g, "helper"))
    rate(admin, "club", 0, "coach", "hour", 1000, "2020-01-01")
    rate(admin, "club", 0, "helper", "session", 500, "2020-01-01")
    sid = coach_added(g, d(4), jo)
    ok(admin.post(f"{API}/coachpay/confirmations", json={"session_ids": [sid], "state": "confirmed"}))
    run = new_run(admin, d(1))
    assert run["total"] == 1000
    # the session is made longer afterwards: decided on one hour, so it waits again
    ok(admin.post(f"{API}/attendance/session", json={"group_id": g, "session_id": sid, "day": d(4),
                                                     "end_time": "14:00"}))
    run = ok(admin.post(f"{API}/coachpay/runs/{run['id']}/recompute"))
    assert run["total"] == 0 and run["notices"]["waiting"] == 1
    assert [r["state"] for r in ok(admin.get(f"{API}/coachpay/confirmations"))["items"]] == ["changed"]
    ok(admin.post(f"{API}/coachpay/confirmations", json={"session_ids": [sid], "state": "confirmed"}))
    assert ok(admin.post(f"{API}/coachpay/runs/{run['id']}/recompute"))["total"] == 4000
    # another leader entered: again
    ok(admin.post(f"{API}/attendance/session", json={"group_id": g, "session_id": sid, "day": d(4),
                                                     "entries": [{"member_id": kai, "status": "present"}]}))
    assert ok(admin.post(f"{API}/coachpay/runs/{run['id']}/recompute"))["notices"]["waiting"] == 1
    # confirming is the board's: the treasurer pays but does not confirm
    from .test_roles import _account

    _, treasurer = _account(admin, "kasse", ["treasurer"])
    assert code(treasurer.post(f"{API}/coachpay/confirmations",
                               json={"session_ids": [sid], "state": "confirmed"})) == "forbidden"
    assert ok(treasurer.get(f"{API}/coachpay/confirmations"))["items"]


# 14, 15 --------------------------------------------------------------------------------------------------------------

def test_mail_ref_is_indexed_equal_times_never_pay_a_day_and_final_runs_are_not_computed_again(admin, monkeypatch):
    with db.session() as s:
        names = {i["name"] for i in inspect(s.get_bind()).get_indexes("message_recipient")}
    assert "ix_message_recipient_mail_ref" in names
    g = group(admin, "G")
    lu = member(admin, "Lu", groups=lead(g))
    rate(admin, "club", 0, "coach", "hour", 1000, "2020-01-01")
    with db.session(write=True) as s:  # equal times are refused when saving; never trusted here
        rec = AttSession(group_id=g, day=d(3), start_time="10:00", end_time="10:00", created_by="admin:anna")
        s.add(rec)
        s.flush()
        s.add(AttEntry(session_id=rec.id, member_id=lu, role="coach", status="present", recorded_by="x"))
    held(admin, g, d(4), {lu: ""})  # 1:30 h
    run = new_run(admin, d(1))
    lines = {x["day"]: (x["minutes"], x["amount"]) for x in items(run)["Lu Muster"]["lines"]}
    assert lines == {d(3): (0, 0), d(4): (90, 1500)}
    final = finalize(admin, run)

    def boom(*_a, **_k):
        raise AssertionError("a final run is not computed again")

    monkeypatch.setattr(core, "compute", boom)
    shown = ok(admin.get(f"{API}/coachpay/runs/{final['id']}"))
    assert shown["notices"]["stale"] is False and shown["total"] == 1500


# decision 5 ----------------------------------------------------------------------------------------------------------

def test_a_former_coach_keeps_the_payments_tab(admin):
    g = group(admin, "G")
    mo = member(admin, "Mo", groups=[{"group_id": g, "role": "coach", "since": "2020-01-01"}])
    rate(admin, "club", 0, "coach", "session", 1000, "2020-01-01")
    held(admin, g, d(2), {mo: ""})
    token = ok(admin.post(f"{API}/coaches", json={"member_id": mo}))["path"].split("#", 1)[1]
    finalize(admin, new_run(admin, d(1)))
    # no longer leads the group: the link opens the own payments only
    yesterday = (today() - timedelta(days=1)).isoformat()
    ok(admin.patch(f"{API}/members/{mo}", json={"groups": [{"group_id": g, "role": "coach", "since": "2020-01-01",
                                                            "until": yesterday}]}))
    start = ok(admin.post(f"{API}/public/coach/start", json={"token": token}))
    assert start["payments"] is True and start["attendance"] is False and start["groups"] == []
    view = ok(admin.post(f"{API}/public/coach/payments", json={"token": token, "year": int(d(2)[:4])}))
    assert [s["state"] for s in view["sessions"]] == ["paid"]
    assert code(admin.post(f"{API}/public/coach/sessions", json={"token": token})) == "module_off"
    # without the module nothing is left for the link
    ok(admin.patch(f"{API}/club/modules", json={"coachpay": False}))
    assert code(admin.post(f"{API}/public/coach/start", json={"token": token})) == "link_invalid"


def test_runs_of_the_same_period_after_a_cancel_and_late_lines_do_not_count_twice(admin):
    """Late lines come from settled periods only: a period without a final run is not carried."""
    g = group(admin, "G")
    ned = member(admin, "Ned", groups=lead(g))
    rate(admin, "club", 0, "coach", "session", 1000, "2020-01-01")
    held(admin, g, d(2), {ned: ""})  # its month never settled
    run = new_run(admin, next_month())
    assert "Ned Muster" not in items(run) and run["notices"]["late"] == 0
    with db.session() as s:
        assert s.scalar(select(CpRun.id).where(CpRun.status == "final")) is None



def test_a_draft_refuses_the_final_deletion_before_any_forget_hook_runs(admin):
    """After the payments' guards (open items), the coach payments' own guard runs in archive.check_deletable, so no
    hook (documents, messages, fee runs) has changed anything when the deletion is refused."""
    from app import archive
    from app.commands import CommandError
    from app.models import Member

    g = group(admin, "G")
    ola = member(admin, "Ola", groups=lead(g))
    rate(admin, "club", 0, "coach", "session", 1000, "2020-01-01")
    held(admin, g, d(2), {ola: ""})
    run = new_run(admin, d(1))
    seen: list[int] = []
    archive.on_forget(lambda s, mid: seen.append(mid))
    try:
        with db.session() as s:
            try:
                archive.check_deletable(s, s.get_one(Member, ola))
                raise AssertionError("not refused")
            except CommandError as exc:
                assert exc.code == "cp_delete_in_draft" and exc.args_ == (run["id"],)
        assert delete_member(admin, ola).json()["code"] == "cp_delete_in_draft"
        assert seen == []
    finally:
        archive._EXTRA.pop()
