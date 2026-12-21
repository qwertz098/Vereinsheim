"""Coach payments (module "coachpay", decisions 2026-12-21): rates and their inheritance (also changing within a
period), per-hour rounding, what a period pays (held sessions, coach and helper, membership days, sessions coaches added
only once confirmed, deleted people), drafts computed again to the same result, corrections, finalizing (accounts,
allowance, the total shown) and cancelling, allowances with declarations, the SEPA credit transfer file against the
official XSD, clubs in other currencies, statements as PDF and by e-mail, the coach's own view, a person deleted for
good and anonymised after the retention, the demo, audit and texts. Rights, module switch, CSRF and "no 500" for every
command come from test_registry.py."""

import csv
import importlib.resources
import io
import re
from datetime import date, timedelta

import pytest
import xmlschema
from openpyxl import load_workbook
from pypdf import PdfReader
from sqlalchemy import select

from app import db, outbox, worker
from app.attendance.models import AttEntry, AttSession
from app.coachpay import core
from app.coachpay.messages import MESSAGES
from app.coachpay.models import CpItem, CpRun
from app.commands import REGISTRY
from app.dates import today
from app.demoguard import TEST_IBANS
from app.models import AuditLog, MessageRecipient

from .conftest import delete_member, make_client
from .test_roles import _account

API = "/api/v1"
SCHEMA = xmlschema.XMLSchema(str(importlib.resources.files("sepaxml") / "schemas" / "pain.001.001.09.xsd"))
NS = {"p": "urn:iso:std:iso:20022:tech:xsd:pain.001.001.09"}
CLUB_IBAN = "DE89370400440532013000"


def ok(r, status: int = 200) -> dict:
    assert r.status_code == status, r.text
    return r.json()


def code(r) -> str:
    assert r.status_code >= 400, r.text
    return r.json()["code"]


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


@pytest.fixture
def admin(admin):
    """The board with the module on (off by default), monthly runs and the club's account."""
    ok(admin.patch(f"{API}/club/modules", json={"coachpay": True}))
    ok(admin.patch(f"{API}/coachpay/settings", json={"period": "month"}))
    ok(admin.patch(f"{API}/fees/settings", json={"creditor_name": "TSV Muster", "creditor_iban": CLUB_IBAN}))
    return admin


def month0() -> date:
    """The first day of a month about three months back: every day of it lies in the past."""
    return core.period_of(today() - timedelta(days=100), "month")[0]


def d(offset: int) -> str:
    return (month0() + timedelta(days=offset)).isoformat()


def member(admin, first: str, last: str = "Muster", iban: int | None = 0, **kw) -> int:
    body = {"first_name": first, "last_name": last, "joined_on": "2020-01-01", **kw}
    if iban is not None:
        body |= {"iban": TEST_IBANS[iban], "account_holder": f"{first} {last}"}
    return ok(admin.post(f"{API}/members", json=body))["id"]


def group(admin, name: str, department_id: int | None = None) -> int:
    return ok(admin.post(f"{API}/groups", json={"name": name, "department_id": department_id}))["id"]


def lead(group_id: int, role: str = "coach") -> list[dict]:
    return [{"group_id": group_id, "role": role, "since": "2020-01-01"}]


def held(admin, group_id: int, day: str, entries: dict[int, str], start="17:00", end="18:30") -> dict:
    """A single session the board records (no confirmation needed), everyone given present."""
    return ok(admin.post(f"{API}/attendance/session", json={
        "group_id": group_id, "day": day, "start_time": start, "end_time": end,
        "entries": [{"member_id": mid, "status": "present"} for mid in entries]}))


def rate(admin, scope: str, scope_id: int, role: str, unit: str, amount: int, valid_from: str) -> dict:
    return ok(admin.post(f"{API}/coachpay/rates", json={"scope": scope, "scope_id": scope_id, "role": role,
                                                        "unit": unit, "amount": amount, "valid_from": valid_from}))


def new_run(admin, day: str) -> dict:
    return ok(admin.post(f"{API}/coachpay/runs", json={"day": day}))


def items(run: dict) -> dict[str, dict]:
    return {i["name"]: i for i in run["items"]}


def finalize(admin, run: dict, **kw) -> dict:
    return ok(admin.post(f"{API}/coachpay/runs/{run['id']}/finalize", json={"check": run["check"], **kw}))


def later(monkeypatch, day: date) -> None:
    """Time passes: the module's today is `day` (a period of today's has ended then)."""
    from app.coachpay import coach, rates, runs

    for module in (core, runs, rates, coach):
        monkeypatch.setattr(module, "today", lambda: day, raising=False)


# --- pure rules ------------------------------------------------------------------------------------------------------

def test_periods_labels_and_rounding_per_hour():
    assert core.period_of(date(2026, 5, 17), "month") == (date(2026, 5, 1), date(2026, 5, 31))
    assert core.period_of(date(2026, 5, 17), "quarter") == (date(2026, 4, 1), date(2026, 6, 30))
    assert core.period_of(date(2026, 12, 31), "half") == (date(2026, 7, 1), date(2026, 12, 31))
    assert core.period_of(date(2024, 2, 29), "year") == (date(2024, 1, 1), date(2024, 12, 31))
    assert core.period_label("2026-04-01", "2026-06-30") == "2026-Q2"
    assert core.period_label("2026-07-01", "2026-12-31") == "2026-H2"
    assert core.period_label("2026-05-01", "2026-05-31") == "2026-05"
    assert core.period_label("2026-01-01", "2026-12-31") == "2026"
    assert core.period_label("2026-01-05", "2026-02-04") == "2026-01-05..2026-02-04"
    # per hour: the session's length times the rate, rounded half up to the minor unit, per session
    assert core.session_amount("hour", 1250, 45) == 938  # 937.5
    assert core.session_amount("hour", 1999, 50) == 1666  # 1665.83
    assert core.session_amount("hour", 1000, 90) == 1500
    assert core.session_amount("hour", 7, 1) == 0  # 0.1166…
    assert core.session_amount("session", 2500, 240) == 2500
    # the yearly allowances shipped for euro clubs (Steueränderungsgesetz 2025 from 2026)
    assert core.default_allowance(2025, "uel", "EUR") == 300000
    assert core.default_allowance(2026, "uel", "EUR") == 330000
    assert core.default_allowance(2026, "ehrenamt", "EUR") == 96000
    assert core.default_allowance(2026, "uel", "CHF") is None


# --- rates and what a period pays ------------------------------------------------------------------------------------

def test_rates_inherit_from_club_department_group_person_and_change_mid_period(admin):
    dep = ok(admin.post(f"{API}/departments", json={"name": "Ball"}))["id"]
    football, chess = group(admin, "Football", dep), group(admin, "Chess")
    cora = member(admin, "Cora", groups=lead(football))
    hank = member(admin, "Hank", iban=1, groups=lead(football, "helper"))
    vera = member(admin, "Vera", iban=2, groups=lead(chess))
    rate(admin, "club", 0, "coach", "hour", 1200, d(-400))
    rate(admin, "club", 0, "helper", "session", 500, d(-400))
    rate(admin, "department", dep, "coach", "hour", 1600, d(-400))
    # the group's rate changes in the middle of the month: sessions before at the department's, after at the group's
    rate(admin, "group", football, "coach", "session", 3000, d(10))
    rate(admin, "member", vera, "coach", "session", 2222, d(-400))
    for day in (d(3), d(9), d(10), d(20)):
        held(admin, football, day, {cora: "", hank: ""})
    held(admin, chess, d(5), {vera: ""})
    run = new_run(admin, d(1))
    got = items(run)
    cora_lines = [(x["day"], x["unit"], x["amount"]) for x in got["Cora Muster"]["lines"]]
    assert cora_lines == [(d(3), "hour", 2400), (d(9), "hour", 2400), (d(10), "session", 3000),
                          (d(20), "session", 3000)]
    assert got["Hank Muster"]["amount"] == 4 * 500 and got["Hank Muster"]["sessions"] == 4
    assert got["Vera Muster"]["amount"] == 2222  # the person's rate wins over the club's
    assert run["total"] == 10800 + 2000 + 2222
    assert run["notices"]["no_rate"] == 0
    rates = ok(admin.get(f"{API}/coachpay/rates"))["items"]
    assert {r["scope_name"] for r in rates} == {"", "Ball", "Football", "Vera Muster"}
    # a rate on the same day twice is refused; changing one no final run used is allowed
    r = admin.post(f"{API}/coachpay/rates", json={"scope": "club", "role": "coach", "unit": "hour", "amount": 1,
                                                  "valid_from": d(-400)})
    assert code(r) == "cp_rate_exists"
    assert code(admin.post(f"{API}/coachpay/rates", json={"scope": "group", "scope_id": 999, "role": "coach",
                                                          "unit": "hour", "amount": 1, "valid_from": d(0)})) \
        == "cp_bad_scope"


def test_one_entry_per_person_and_session_role_change_mid_period_and_two_groups(admin):
    """A person is entered once per session (in the role of that day), so coach and helper of one session is paid
    once; helper until the 9th and coach from the 10th is paid at each day's rate; a helper of another group the
    same day is paid there too."""
    a, b = group(admin, "A"), group(admin, "B")
    bo = member(admin, "Bo", groups=[{"group_id": a, "role": "helper", "since": "2020-01-01", "until": d(9)},
                                     {"group_id": a, "role": "coach", "since": d(10)}, *lead(b, "helper")])
    rate(admin, "club", 0, "coach", "session", 2000, d(-400))
    rate(admin, "club", 0, "helper", "session", 700, d(-400))
    s1 = held(admin, a, d(4), {bo: ""})
    held(admin, a, d(12), {bo: ""})
    held(admin, b, d(12), {bo: ""}, start="19:00", end="20:00")  # the same day in another group, as helper
    # entering the same person twice in one session keeps one entry
    ok(admin.post(f"{API}/attendance/session", json={"group_id": a, "session_id": s1["session"]["session_id"],
                                                     "day": d(4), "entries": [{"member_id": bo,
                                                                               "status": "present"}]}))
    lines = items(new_run(admin, d(1)))["Bo Muster"]["lines"]
    assert sorted((x["day"], x["group"], x["role"], x["amount"]) for x in lines) == [
        (d(4), "A", "helper", 700), (d(12), "A", "coach", 2000), (d(12), "B", "helper", 700)]


def test_sessions_on_membership_boundaries(admin):
    g = group(admin, "G")
    leaver = member(admin, "Lea", groups=lead(g))
    rate(admin, "club", 0, "coach", "session", 1000, d(-400))
    held(admin, g, d(10), {leaver: ""})
    held(admin, g, d(12), {leaver: ""})
    # a cancelled session is not paid
    other = held(admin, g, d(11), {leaver: ""})
    ok(admin.post(f"{API}/attendance/session", json={"group_id": g, "session_id": other["session"]["session_id"],
                                                     "day": d(11), "cancelled": True}))
    # the leaving day was backdated to the 10th after the attendance was entered: the 10th (still a member) counts,
    # the 12th does not, and the draft says so
    ok(admin.patch(f"{API}/members/{leaver}", json={"left_on": d(10)}))
    run = new_run(admin, d(1))
    lea = items(run)["Lea Muster"]
    assert [x["day"] for x in lea["lines"]] == [d(10)]
    assert run["notices"]["outside"] == [{"name": "Lea Muster", "day": d(12)}]  # listed, not paid
    # joining again: the earlier membership's days count too
    ok(admin.post(f"{API}/members/{leaver}/rejoin", json={"joined_on": d(20)}))
    assert [x["day"] for x in items(ok(admin.post(f"{API}/coachpay/runs/{run['id']}/recompute")))
            ["Lea Muster"]["lines"]] == [d(10)]


def test_sessions_coaches_added_wait_for_the_boards_confirmation(admin, monkeypatch):
    g = group(admin, "U12")
    coach = member(admin, "Cleo", groups=lead(g))
    rate(admin, "club", 0, "coach", "session", 1500, d(-400))
    link = ok(admin.post(f"{API}/coaches", json={"member_id": coach}))
    token = link["path"].split("#", 1)[1]
    t = today()
    added = ok(admin.post(f"{API}/public/coach/session/save", json={
        "token": token, "group_id": g, "day": t.isoformat(), "client_key": "phone-key-1", "start_time": "10:00",
        "end_time": "11:00", "entries": [{"member_id": coach, "status": "present"}]}))
    sid = added["session"]["session_id"]
    assert added["session"]["added_by_coach"]
    run = new_run(admin, t.isoformat())
    assert run["notices"]["waiting"] == 1 and run["total"] == 0
    rows = ok(admin.get(f"{API}/coachpay/confirmations"))["items"]
    assert [(r["session_id"], r["added_by"], r["leaders"], r["state"]) for r in rows] == \
        [(sid, "Cleo Muster", ["Cleo Muster"], "open")]
    view = ok(admin.post(f"{API}/public/coach/payments", json={"token": token}))
    assert [(x["session_id"], x["state"]) for x in view["sessions"]] == [(sid, "waiting")]
    # rejected: still not paid; confirmed: paid (drafts follow at once)
    ok(admin.post(f"{API}/coachpay/confirmations", json={"session_ids": [sid], "state": "rejected", "note": "no"}))
    run = ok(admin.get(f"{API}/coachpay/runs/{run['id']}"))
    assert run["notices"]["rejected"] == 1 and run["total"] == 0
    assert ok(admin.post(f"{API}/public/coach/payments", json={"token": token}))["sessions"][0]["state"] == "rejected"
    ok(admin.post(f"{API}/coachpay/confirmations", json={"session_ids": [sid], "state": "confirmed"}))
    run = ok(admin.get(f"{API}/coachpay/runs/{run['id']}"))
    assert run["total"] == 1500 and items(run)["Cleo Muster"]["lines"][0]["added_by_coach"]
    assert ok(admin.get(f"{API}/coachpay/confirmations"))["items"] == []  # nothing open
    draft_view = ok(admin.post(f"{API}/public/coach/payments", json={"token": token}))["sessions"][0]
    assert (draft_view["state"], draft_view["amount"]) == ("draft", None)  # no amount before it is final
    later(monkeypatch, date.fromisoformat(run["period_end"]) + timedelta(days=1))
    final = finalize(admin, ok(admin.get(f"{API}/coachpay/runs/{run['id']}")))
    view = ok(admin.post(f"{API}/public/coach/payments", json={"token": token, "year": t.year}))
    assert view["sessions"][0]["state"] == "paid" and view["sessions"][0]["amount"] == 1500
    assert [(x["run_id"], x["amount"], x["status"]) for x in view["settlements"]] == [(final["id"], 1500, "final")]
    # the allowance counts in the pay day's year (here: after the month's end)
    paid_year = int(final["pay_on"][:4])
    view = ok(admin.post(f"{API}/public/coach/payments", json={"token": token, "year": paid_year}))
    assert view["paid"] == 1500 and view["remaining"] == view["limit"] - 1500
    # paid: the decision stays
    r = admin.post(f"{API}/coachpay/confirmations", json={"session_ids": [sid], "state": "rejected"})
    assert code(r) == "cp_session_paid"
    # a session the board added needs no confirmation and is not in the list; unknown ids are refused
    assert code(admin.post(f"{API}/coachpay/confirmations", json={"session_ids": [999999], "state": "confirmed"})) \
        == "not_found"
    # the coach's view is read only and refuses with the module off
    ok(admin.patch(f"{API}/club/modules", json={"coachpay": False}))
    assert code(admin.post(f"{API}/public/coach/payments", json={"token": token})) == "module_off"
    ok(admin.patch(f"{API}/club/modules", json={"coachpay": True}))
    start = ok(admin.post(f"{API}/public/coach/start", json={"token": token}))
    assert start["payments"] is True


# --- drafts, corrections, finalizing, cancelling ---------------------------------------------------------------------

def test_drafts_recompute_idempotently_corrections_finalize_and_cancel(admin):
    g = group(admin, "G")
    ann = member(admin, "Ann", groups=lead(g))
    ben = member(admin, "Ben", iban=None, groups=lead(g, "helper"))
    rate(admin, "club", 0, "coach", "hour", 2000, d(-400))
    held(admin, g, d(2), {ann: "", ben: ""})
    run = new_run(admin, d(1))
    assert code(admin.post(f"{API}/coachpay/runs", json={"day": d(20)})) == "cp_period_taken"
    assert code(admin.post(f"{API}/coachpay/runs", json={"day": (today() + timedelta(days=40)).isoformat()})) \
        == "cp_period_future"
    got = items(run)
    assert got["Ann Muster"]["amount"] == 3000 and got["Ben Muster"]["amount"] == 0  # no helper rate: 0
    assert "no_rate" in got["Ben Muster"]["warnings"] and run["notices"]["no_rate"] == 1
    # computing again gives the same items
    again = ok(admin.post(f"{API}/coachpay/runs/{run['id']}/recompute"))
    assert [(i["name"], i["amount"], i["lines"]) for i in again["items"]] == \
        [(i["name"], i["amount"], i["lines"]) for i in run["items"]]
    # corrections need a reason and an amount; they stay when computed again
    assert admin.post(f"{API}/coachpay/runs/{run['id']}/corrections",
                      json={"member_id": ann, "amount": 500, "reason": ""}).status_code == 422
    assert code(admin.post(f"{API}/coachpay/runs/{run['id']}/corrections",
                           json={"member_id": ann, "amount": 0, "reason": "x"})) == "cp_correction_zero"
    run = ok(admin.post(f"{API}/coachpay/runs/{run['id']}/corrections",
                        json={"member_id": ann, "amount": -1000, "reason": "left early"}))
    run = ok(admin.post(f"{API}/coachpay/runs/{run['id']}/recompute"))
    ann_item = items(run)["Ann Muster"]
    assert (ann_item["earned"], ann_item["corrections"], ann_item["amount"]) == (3000, -1000, 2000)
    assert ann_item["correction_items"][0]["reason"] == "left early"
    # attendance changed after the draft: the run says so until computed again
    held(admin, g, d(3), {ann: ""})
    assert ok(admin.get(f"{API}/coachpay/runs/{run['id']}"))["notices"]["stale"] is True
    # finalizing computes again and refuses a total that is not the one shown
    assert code(admin.post(f"{API}/coachpay/runs/{run['id']}/finalize", json={"check": run["check"]})) \
        == "cp_changed"
    run = ok(admin.post(f"{API}/coachpay/runs/{run['id']}/recompute"))
    assert run["notices"]["stale"] is False and run["total"] == 5000
    # a correction below zero is refused at finalizing
    neg = ok(admin.post(f"{API}/coachpay/runs/{run['id']}/corrections",
                        json={"member_id": ben, "amount": -100, "reason": "x"}))
    assert code(admin.post(f"{API}/coachpay/runs/{run['id']}/finalize", json={"check": neg["check"]})) \
        == "cp_unpaid_sessions"  # Ben's session has no rate: on purpose only
    assert code(admin.post(f"{API}/coachpay/runs/{run['id']}/finalize",
                           json={"check": neg["check"], "accept_unpaid": True})) == "cp_negative_item"
    cid = items(neg)["Ben Muster"]["correction_items"][0]["id"]
    run = ok(admin.delete(f"{API}/coachpay/corrections/{cid}"))
    assert code(admin.post(f"{API}/coachpay/runs/{run['id']}/finalize",
                           json={"check": run["check"], "accept_unpaid": True,
                                 "pay_on": (today() - timedelta(days=1)).isoformat()})) == "cp_pay_day_past"
    final = finalize(admin, run, accept_unpaid=True)
    assert final["status"] == "final" and final["has_file"] and final["pay_on"] == core.next_pay_day().isoformat()
    # locked
    assert code(admin.post(f"{API}/coachpay/runs/{run['id']}/recompute")) == "cp_run_not_draft"
    assert code(admin.post(f"{API}/coachpay/runs/{run['id']}/corrections",
                           json={"member_id": ann, "amount": 1, "reason": "x"})) == "cp_run_not_draft"
    assert code(admin.delete(f"{API}/coachpay/runs/{run['id']}")) == "cp_run_not_draft"
    used = [r for r in ok(admin.get(f"{API}/coachpay/rates"))["items"] if r["used"]]
    assert len(used) == 1 and code(admin.delete(f"{API}/coachpay/rates/{used[0]['id']}")) == "cp_rate_used"
    # attendance entered later changes nothing in the final run
    held(admin, g, d(4), {ann: ""})
    assert ok(admin.get(f"{API}/coachpay/runs/{run['id']}"))["total"] == 5000
    # cancelling needs a reason; then the period can be settled again
    assert admin.post(f"{API}/coachpay/runs/{run['id']}/cancel", json={"reason": ""}).status_code == 422
    cancelled = ok(admin.post(f"{API}/coachpay/runs/{run['id']}/cancel", json={"reason": "bank refused"}))
    assert cancelled["status"] == "cancelled" and cancelled["cancel_reason"] == "bank refused"
    assert code(admin.post(f"{API}/coachpay/runs/{run['id']}/cancel", json={"reason": "x"})) == "cp_run_not_final"
    again = new_run(admin, d(1))
    assert again["total"] == 9000  # the sessions of the 3rd and 4th now too
    ok(admin.delete(f"{API}/coachpay/runs/{again['id']}"))
    listed = ok(admin.get(f"{API}/coachpay/runs"))
    assert [r["status"] for r in listed["items"]] == ["cancelled"]


def test_finalizing_needs_accounts_and_the_clubs_account(admin):
    g = group(admin, "G")
    member(admin, "Noa", iban=None, groups=lead(g))
    nid = member(admin, "Mia", groups=lead(g))
    rate(admin, "club", 0, "coach", "session", 1000, d(-400))
    held(admin, g, d(2), {m: "" for m in (nid, nid - 1)})
    run = new_run(admin, d(1))
    assert "no_account" in items(run)["Noa Muster"]["warnings"]
    r = admin.post(f"{API}/coachpay/runs/{run['id']}/finalize", json={"check": run["check"]})
    assert code(r) == "cp_no_account" and "Noa Muster" in r.json()["detail"]
    # zero for Noa (a correction), then the club's account is needed
    run = ok(admin.post(f"{API}/coachpay/runs/{run['id']}/corrections",
                        json={"member_id": nid - 1, "amount": -1000, "reason": "paid in cash"}))
    ok(admin.patch(f"{API}/fees/settings", json={"creditor_iban": ""}))
    assert code(admin.post(f"{API}/coachpay/runs/{run['id']}/finalize", json={"check": run["check"]})) \
        == "cp_no_payer"
    # the module's own account wins over the fee settings'
    assert code(admin.patch(f"{API}/coachpay/settings", json={"payer_iban": "DE00 1234"})) == "cp_bad_iban"
    s = ok(admin.patch(f"{API}/coachpay/settings", json={"payer_iban": CLUB_IBAN, "payer_name": "TSV Übungsleiter"}))
    assert s["payer_ready"] and s["sepa"]
    assert code(admin.patch(f"{API}/coachpay/settings", json={"remittance": "{club} {who}"})) == "cp_bad_placeholder"
    final = finalize(admin, run)
    xml = admin.get(f"{API}/coachpay/runs/{final['id']}/sepa").content
    assert b"TSV Uebungsleiter" in xml and xml.count(b"<CdtTrfTxInf>") == 1  # Noa (0) is not in the file


# --- allowances and declarations -------------------------------------------------------------------------------------

def test_allowance_crossing_in_the_middle_of_a_run_and_declarations(admin):
    year = core.next_pay_day().year  # the default pay day's year: the payments count there
    g = group(admin, "G")
    ute = member(admin, "Ute", groups=lead(g))
    eva = member(admin, "Eva", iban=1, groups=lead(g, "helper"))
    rate(admin, "club", 0, "coach", "session", 3000, d(-400))
    rate(admin, "club", 0, "helper", "session", 3000, d(-400))
    ok(admin.put(f"{API}/coachpay/allowances", json={"year": year, "kind": "uel", "amount": 10000}))
    ok(admin.patch(f"{API}/coachpay/people/{eva}", json={"allowance": "none"}))
    for n in (2, 3):
        held(admin, g, d(n), {ute: "", eva: ""})
    first = finalize(admin, new_run(admin, d(1)))
    assert items(first)["Ute Muster"]["allowance_after"] == 6000
    # the next month crosses Ute's 100.00 within the run: 60.00 before, 60.00 now
    nxt = (month0() + timedelta(days=40)).isoformat()
    for n in (35, 36):
        held(admin, g, (month0() + timedelta(days=n)).isoformat(), {ute: "", eva: ""})
    run = new_run(admin, nxt)
    ute_item, eva_item = items(run)["Ute Muster"], items(run)["Eva Muster"]
    assert (ute_item["allowance_before"], ute_item["allowance_after"], ute_item["allowance_limit"]) == \
        (6000, 12000, 10000)
    assert {"over_allowance", "no_declaration"} <= set(ute_item["warnings"])
    assert eva_item["warnings"] == []  # no allowance chosen: nothing to warn about
    r = admin.post(f"{API}/coachpay/runs/{run['id']}/finalize", json={"check": run["check"]})
    assert code(r) == "cp_over_allowance" and "Ute Muster" in r.json()["detail"] and "Eva" not in r.json()["detail"]
    people = {p["name"]: p for p in ok(admin.get(f"{API}/coachpay/people", params={"year": year}))["items"]}
    assert (people["Ute Muster"]["paid"], people["Ute Muster"]["planned"], people["Ute Muster"]["remaining"],
            people["Ute Muster"]["percent"]) == (6000, 6000, 4000, 120)
    # near the allowance (at the warning share) but not over: a warning of its own
    ok(admin.put(f"{API}/coachpay/allowances", json={"year": year, "kind": "uel", "amount": 12500}))
    assert "near_allowance" in items(ok(admin.get(f"{API}/coachpay/runs/{run['id']}")))["Ute Muster"]["warnings"]
    ok(admin.put(f"{API}/coachpay/allowances", json={"year": year, "kind": "uel", "amount": 10000}))
    # the declaration of the year: a date, and a signed paper (photo or PDF, checked, encrypted)
    assert code(admin.post(f"{API}/coachpay/declarations", json={
        "member_id": ute, "year": year, "declared_on": today().isoformat(), "file": "data:text/html;base64,PGh0bWw+",
        "file_name": "x.html"})) == "cp_bad_file"
    assert code(admin.post(f"{API}/coachpay/declarations", json={
        "member_id": ute, "year": year, "declared_on": (today() + timedelta(days=1)).isoformat()})) == "cp_future"
    from app.pettycash.demo import sample_receipt

    decl = ok(admin.post(f"{API}/coachpay/declarations", json={
        "member_id": ute, "year": year, "declared_on": today().isoformat(), "note": "signed at training",
        "file": sample_receipt("en"), "file_name": "declaration.pdf"}))
    assert decl["file_name"] == "declaration.pdf"
    paper = admin.get(f"{API}/coachpay/declarations/{decl['id']}/file")
    assert paper.status_code == 200 and paper.content.startswith(b"%PDF")
    run = ok(admin.get(f"{API}/coachpay/runs/{run['id']}"))
    assert "no_declaration" not in items(run)["Ute Muster"]["warnings"]
    final = finalize(admin, run, accept_over_allowance=[ute])
    assert items(final)["Ute Muster"]["allowance_after"] == 12000
    people = {p["name"]: p for p in ok(admin.get(f"{API}/coachpay/people", params={"year": year}))["items"]}
    assert people["Ute Muster"]["remaining"] == -2000 and people["Ute Muster"]["declaration"]["note"]
    # Ehrenamtspauschale: the default of the year, entered amounts win, null goes back to the default
    ok(admin.patch(f"{API}/coachpay/people/{ute}", json={"allowance": "ehrenamt"}))
    table = {a["year"]: a for a in ok(admin.get(f"{API}/coachpay/allowances"))["items"]}
    assert table[year]["uel"] == 10000 and not table[year]["uel_default"]
    assert table[year]["ehrenamt"] == core.default_allowance(year, "ehrenamt", "EUR")
    ok(admin.put(f"{API}/coachpay/allowances", json={"year": year, "kind": "uel", "amount": None}))
    table = {a["year"]: a for a in ok(admin.get(f"{API}/coachpay/allowances"))["items"]}
    assert table[year]["uel_default"]
    # a final run paid under it: the declaration is that run's voucher and stays
    assert code(admin.delete(f"{API}/coachpay/declarations/{decl['id']}")) == "cp_declaration_used"
    other = ok(admin.post(f"{API}/coachpay/declarations", json={"member_id": eva, "year": year,
                                                                "declared_on": today().isoformat()}))
    ok(admin.delete(f"{API}/coachpay/declarations/{other['id']}"))  # Eva has no allowance: nothing relied on it


# --- files -----------------------------------------------------------------------------------------------------------

def test_sepa_credit_transfer_file_is_valid_pain_001_001_09(admin):
    g = group(admin, "G")
    jo = member(admin, "Jörg", "Müller-Lüdenscheidt", groups=lead(g))
    swiss = member(admin, "Heidi", "Alp", iban=None, groups=lead(g), street="Bahnhofstrasse 1", postcode="3000",
                   city="Bern", country="CH")
    ok(admin.patch(f"{API}/members/{swiss}", json={"iban": "CH9300762011623852957", "account_holder": "Heidi Alp",
                                                   "bic": "UBSWCHZH80A"}))
    ok(admin.patch(f"{API}/fees/settings", json={"creditor_city": "Musterstadt", "creditor_country": "DE"}))
    rate(admin, "club", 0, "coach", "hour", 1250, d(-400))
    held(admin, g, d(2), {jo: "", swiss: ""}, start="17:00", end="17:45")  # 45 minutes: 9.375 → 9.38
    run = new_run(admin, d(1))
    assert run["total"] == 2 * 938
    final = finalize(admin, run)
    got = admin.get(f"{API}/coachpay/runs/{final['id']}/sepa")
    assert got.status_code == 200 and "attachment" in got.headers["content-disposition"]
    SCHEMA.validate(got.content)
    from xml.etree import ElementTree as ET

    doc = ET.fromstring(got.content)  # noqa: S314 - our own file
    assert doc.find(".//p:GrpHdr/p:CtrlSum", NS).text == "18.76"
    assert doc.find(".//p:PmtInf/p:PmtMtd", NS).text == "TRF"
    assert doc.find(".//p:ReqdExctnDt/p:Dt", NS).text == final["pay_on"]
    txs = {tx.find("p:Cdtr/p:Nm", NS).text: tx for tx in doc.findall(".//p:CdtTrfTxInf", NS)}
    assert set(txs) == {"Joerg Mueller-Luedenscheidt", "Heidi Alp"}
    assert txs["Heidi Alp"].find("p:Cdtr/p:PstlAdr/p:Ctry", NS).text == "CH"  # outside the EEA: the address
    assert doc.find(".//p:Dbtr/p:Nm", NS).text == "TSV Muster"
    assert txs["Heidi Alp"].find("p:Amt/p:InstdAmt", NS).attrib["Ccy"] == "EUR"
    ids = {tx.find("p:PmtId/p:EndToEndId", NS).text for tx in txs.values()}
    assert all(i.startswith(f"VHCP{final['id']}-") for i in ids)
    # the item keeps the masked account, not the IBAN
    assert {i["account"] for i in final["items"]} == {"DE82 •••• 0011", "CH93 •••• 2957"}
    # a draft has no file
    assert admin.get(f"{API}/coachpay/runs/999999/sepa").status_code == 404


def test_club_in_another_currency_gets_a_list_and_rates_follow_the_currency(admin):
    g = group(admin, "G")
    yu = member(admin, "Yu", groups=lead(g))
    rate(admin, "club", 0, "coach", "session", 1500, d(-400))
    rate(admin, "club", 0, "helper", "hour", 1250, d(-400))
    # before anything is final the currency may change: rates move to the new minor unit (JPY has none)
    assert ok(admin.put(f"{API}/club/currency", json={"currency": "JPY"}))
    amounts = {r["role"]: r["amount"] for r in ok(admin.get(f"{API}/coachpay/rates"))["items"]}
    assert amounts == {"coach": 15, "helper": 13}
    held(admin, g, d(2), {yu: ""})
    run = new_run(admin, d(1))
    assert run["currency"] == "JPY" and run["total"] == 15 and not run["sepa"]
    assert items(run)["Yu Muster"]["allowance_limit"] is None  # German allowances are euros
    final = finalize(admin, run)
    assert not final["has_file"]
    assert admin.get(f"{API}/coachpay/runs/{final['id']}/sepa").status_code == 404
    text = admin.get(f"{API}/coachpay/runs/{final['id']}/list", params={"format": "csv"}).content.decode("utf-8-sig")
    rows = list(csv.reader(io.StringIO(text)))
    assert rows[1][0] == "Yu Muster" and rows[1][3] == "DE82 0000 0000 1000 0000 11" and rows[1][5] == "15"
    assert rows[1][6] == "JPY"
    # paid in yen: the currency is fixed now
    assert code(admin.put(f"{API}/club/currency", json={"currency": "EUR"})) == "cp_currency_locked"


def test_statements_list_and_sending_by_email(admin):
    g = group(admin, "G")
    zoe = member(admin, "Zoë", "Zahl", groups=lead(g), email="zoe@example.org", language="de")
    max_ = member(admin, "Max", "Mail", iban=1, groups=lead(g, "helper"))
    rate(admin, "club", 0, "coach", "hour", 2000, d(-400))
    rate(admin, "club", 0, "helper", "session", 500, d(-400))
    held(admin, g, d(2), {zoe: "", max_: ""})
    run = new_run(admin, d(1))
    ok(admin.post(f"{API}/coachpay/runs/{run['id']}/corrections",
                  json={"member_id": zoe, "amount": 250, "reason": "Fahrtkosten Turnier"}))
    run = ok(admin.get(f"{API}/coachpay/runs/{run['id']}"))
    zoe_item = items(run)["Zoë Zahl"]
    pdf = admin.get(f"{API}/coachpay/runs/{run['id']}/statements/{zoe_item['id']}",
                    headers={"Accept-Language": "de"})
    assert pdf.status_code == 200
    page = "\n".join(p.extract_text() for p in PdfReader(io.BytesIO(pdf.content)).pages)
    for word in ("Zoë Zahl", "Entwurf", "Fahrtkosten Turnier", "32,50", "Übungsleiterpauschale"):
        assert word in page, word
    every = admin.get(f"{API}/coachpay/runs/{run['id']}/statements")
    assert len(PdfReader(io.BytesIO(every.content)).pages) == 2
    book = load_workbook(io.BytesIO(admin.get(f"{API}/coachpay/runs/{run['id']}/list").content))
    sheet = book.active
    assert [c.value for c in sheet[1]][:2] == ["Name", "Member no."]
    assert {r[0].value: r[5].value for r in sheet.iter_rows(min_row=2)} == {"Max Mail": 5.0, "Zoë Zahl": 32.5}
    # sending: only final runs, the messages module with a mail server, and the right to send messages
    assert code(admin.post(f"{API}/coachpay/runs/{run['id']}/send", json={})) == "cp_run_not_final"
    final = finalize(admin, run)
    assert code(admin.post(f"{API}/coachpay/runs/{final['id']}/send", json={})) == "cp_need_messages"
    ok(admin.patch(f"{API}/messages/settings", json={"smtp_host": "mail.example.org", "smtp_user": "verein",
                                                     "smtp_password": "pw-123456",
                                                     "sender_address": "info@example.org"}))
    _, treasurer = _account(admin, "kasse", ["treasurer"])
    assert code(treasurer.post(f"{API}/coachpay/runs/{final['id']}/send", json={})) == "forbidden"
    assert ok(treasurer.get(f"{API}/coachpay/runs/{final['id']}"))["may_send"] is False
    sent = ok(admin.post(f"{API}/coachpay/runs/{final['id']}/send", json={}))
    assert (sent["emails"], sent["without_email"]) == (1, 1)  # Max has no e-mail
    assert worker.wait(10)
    assert len(FakeSmtp.sent) == 1
    mail = FakeSmtp.sent[0]
    assert mail["To"].addresses[0].addr_spec == "zoe@example.org" and "Übungsleiter-Abrechnung" in mail["Subject"]
    body = mail.get_body(("plain",)).get_content()
    assert "Guten Tag Zoë" in body and "32,50" not in body  # in Zoë's language; the amount only in the PDF
    files = [p for p in mail.iter_attachments()]
    assert len(files) == 1 and files[0].get_content().startswith(b"%PDF")
    assert items(ok(admin.get(f"{API}/coachpay/runs/{final['id']}")))["Zoë Zahl"]["sent"] == 1
    assert code(admin.post(f"{API}/coachpay/runs/{final['id']}/send", json={})) == "cp_all_sent"
    # cancelled: statements still waiting do not go out
    with db.session(write=True) as s:
        s.add(MessageRecipient(message_id=1, name="x", channel="email", address="x@example.org", status="pending",
                               mail_ref=f"coachpay:{zoe_item['id'] + 1000}"))
    ok(admin.post(f"{API}/coachpay/runs/{final['id']}/send", json={"again": True}))
    ok(admin.post(f"{API}/coachpay/runs/{final['id']}/cancel", json={"reason": "wrong rates"}))
    assert worker.wait(10)
    with db.session() as s:
        states = {r.status for r in s.scalars(select(MessageRecipient).where(
            MessageRecipient.mail_ref == f"coachpay:{zoe_item['id']}"))}
    assert states <= {"sent", "skipped"}


# --- deleted people, retention ---------------------------------------------------------------------------------------

def test_deleted_coach_is_kept_in_final_runs_and_anonymised_after_the_retention(admin):
    g = group(admin, "G")
    del_id = member(admin, "Dora", "Delete", groups=lead(g))
    stay = member(admin, "Stan", iban=1, groups=lead(g))
    rate(admin, "club", 0, "coach", "session", 1000, d(-400))
    rate(admin, "member", del_id, "coach", "session", 1200, d(-400))
    held(admin, g, d(2), {del_id: "", stay: ""})
    run = new_run(admin, d(1))
    # a draft holds Dora: the final deletion is refused
    ok(admin.patch(f"{API}/members/{del_id}", json={"left_on": d(3)}))
    r = delete_member(admin, del_id)
    assert r.status_code == 409 and r.json()["code"] == "cp_delete_in_draft"
    final = finalize(admin, run)
    ok(delete_member(admin, del_id))
    kept = ok(admin.get(f"{API}/coachpay/runs/{final['id']}"))
    dora = items(kept)["Dora Delete"]
    assert dora["member_id"] is None and dora["amount"] == 1200
    assert all(r["scope"] != "member" for r in ok(admin.get(f"{API}/coachpay/rates"))["items"])  # their rate goes
    # a later draft of the same days (after cancelling) does not pay the deleted person and says so
    ok(admin.post(f"{API}/coachpay/runs/{final['id']}/cancel", json={"reason": "test"}))
    later = new_run(admin, d(1))
    assert later["notices"]["deleted"] == 1 and set(items(later)) == {"Stan Muster"}
    ok(admin.delete(f"{API}/coachpay/runs/{later['id']}"))
    # within the retention nothing changes; after it the name, payee and account hint go, the file stays valid
    from app.archive import load

    with db.session(write=True) as s:
        years = load(s).retention_years
        assert core.anonymise_due(s, years, today()) == 0
        assert core.anonymise_due(s, years, date(today().year + years + 1, 1, 1)) == 1
    after = ok(admin.get(f"{API}/coachpay/runs/{final['id']}"))
    anon = next(i for i in after["items"] if i["member_id"] is None)
    assert anon["name"] == "" and anon["account"] == "" and anon["amount"] == 1200
    xml = admin.get(f"{API}/coachpay/runs/{final['id']}/sepa", params={"cancelled": True}).content
    SCHEMA.validate(xml)
    assert b"Dora" not in xml and b"Delete" not in xml and b"DE82000000001000000011" not in xml
    assert b"Stan Muster" in xml


# --- the demo, audit, texts ------------------------------------------------------------------------------------------

def test_demo_has_rates_a_final_run_and_a_draft_waiting_for_a_confirmation(monkeypatch):
    from app import config, demoguard

    monkeypatch.setenv("VH_DEMO", "1")
    monkeypatch.delenv("VH_ADMIN_LOGIN", raising=False)
    config.settings.cache_clear()
    try:
        c = make_client()  # the demo server seeds its empty database at start
        c.headers["X-Vereinsheim"] = "1"
        runs = c.get(f"{API}/coachpay/runs").json()["items"]
        assert [r["status"] for r in runs] == ["draft", "final"]
        final = c.get(f"{API}/coachpay/runs/{runs[1]['id']}").json()
        assert final["total"] > 0 and final["has_file"]
        SCHEMA.validate(c.get(f"{API}/coachpay/runs/{final['id']}/sepa").content)
        draft = c.get(f"{API}/coachpay/runs/{runs[0]['id']}").json()
        assert draft["notices"]["waiting"] == 1
        open_ = c.get(f"{API}/coachpay/confirmations").json()["items"]
        assert len(open_) == 1 and open_[0]["state"] == "open" and open_[0]["leaders"]
        assert len(c.get(f"{API}/coachpay/rates").json()["items"]) >= 3
        with db.session() as s:
            added = s.scalar(select(AttSession).where(AttSession.client_key == "demo-extra"))
            assert added is not None and core.needs_confirmation(added)
            assert s.scalar(select(AttEntry.id).where(AttEntry.session_id == added.id)) is not None
            assert s.scalar(select(CpItem.id).join(CpRun).where(CpRun.status == "final")) is not None
    finally:
        demoguard._enforce = False


def test_audit_holds_no_amounts_reasons_or_accounts(admin):
    g = group(admin, "G")
    m = member(admin, "Audrey", groups=lead(g))
    rate(admin, "club", 0, "coach", "session", 4321, d(-400))
    held(admin, g, d(2), {m: ""})
    run = new_run(admin, d(1))
    run = ok(admin.post(f"{API}/coachpay/runs/{run['id']}/corrections",
                        json={"member_id": m, "amount": 1234, "reason": "Geheimer Grund"}))
    final = finalize(admin, run)
    admin.get(f"{API}/coachpay/runs/{final['id']}/sepa")
    admin.get(f"{API}/coachpay/runs/{final['id']}/list")
    ok(admin.patch(f"{API}/coachpay/settings", json={"payer_iban": CLUB_IBAN}))
    with db.session() as s:
        rows = [r for r in s.scalars(select(AuditLog)) if r.command.startswith("coachpay")]
    assert {"coachpay_rate_save", "coachpay_correction_add", "coachpay_run_finalize", "coachpay_transfer_file",
            "coachpay_list", "coachpay_settings_update"} <= {r.command for r in rows}
    for r in rows:
        blob = f"{r.target} {r.detail}"
        for secret in ("4321", "1234", "Geheimer", CLUB_IBAN, TEST_IBANS[0], "Audrey"):
            assert secret not in blob, (r.command, secret)


def test_every_text_has_every_language_and_every_code_a_text():
    from app import i18n

    for key, texts in MESSAGES.items():
        assert texts.get("en") and texts.get("de"), key
    from pathlib import Path

    src = "\n".join(p.read_text(encoding="utf-8") for p in
                    (Path(__file__).parents[1] / "app" / "coachpay").glob("*.py"))
    src += (Path(__file__).parents[1] / "app" / "sepa_transfer.py").read_text(encoding="utf-8")
    codes = set(re.findall(r'CommandError\(\s*"([a-z0-9_]+)"', src)) | set(re.findall(r'message\(\s*"([a-z0-9_]+)"',
                                                                                         src))
    codes |= {f"cp_state_{x}" for x in ("draft", "final", "cancelled")}
    for c in codes:
        assert c in i18n.MESSAGES and all(i18n.MESSAGES[c].get(lang) for lang in i18n.LANGUAGES), c
    assert all(REGISTRY[n].summary for n in REGISTRY if n.startswith("coachpay"))
