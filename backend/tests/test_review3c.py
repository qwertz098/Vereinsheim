"""Review of step 3c: admission fees settled per membership, gross and charged amounts, cash-only runs, problem
payers, taking back a joining again, corrections of earlier memberships, the audit target and the query count."""

from sqlalchemy import event, select

from app import db, feeruns
from app.models import AuditLog
from tests.test_admission import CREDITOR, IBAN, SIGNED, WHEN, admissions, club, member


def finalize(admin, period="2026-01-01", **body):
    run = admin.post("/api/v1/fees/runs", json={"period_start": period}).json()
    r = admin.post(f"/api/v1/fees/runs/{run['id']}/finalize", json={"collection_date": WHEN, **body})
    assert r.status_code == 200, r.text
    return r.json()


def payer(admin, first, **kw):
    return member(admin, first, iban=IBAN, account_holder=f"{first} Muster", mandate_signed_on=SIGNED, **kw)


def rows(m):
    return [{"id": d["id"], "department_id": d["department_id"], "joined_on": d["joined_on"],
             "left_on": d["left_on"]} for d in m["departments"]]


def tennis_open(admin, member_id):
    return [d for d in admissions(admin, member_id=member_id) if d["department"] and d["charged_run_id"] is None]


# --- finding 1: a department's admission once per membership ----------------------------------------------------------

def test_earlier_stint_added_after_the_charge(admin):
    dep = club(admin)
    eva = payer(admin, "Eva", departments=[{"department_id": dep["id"], "joined_on": "2026-05-01"}])
    finalize(admin)
    full = admin.get(f"/api/v1/members/{eva['id']}").json()
    r = admin.patch(f"/api/v1/members/{eva['id']}", json={"departments": [
        {"department_id": dep["id"], "joined_on": "2026-02-01", "left_on": "2026-03-31"}, *rows(full)]})
    assert r.status_code == 200, r.text
    assert tennis_open(admin, eva["id"]) == []
    assert admissions(admin, open=True) == []


def test_row_sent_again_without_id_and_another_day(admin):
    dep = club(admin)
    eva = payer(admin, "Eva", departments=[{"department_id": dep["id"], "joined_on": "2026-03-01"}])
    finalize(admin)
    admin.patch(f"/api/v1/members/{eva['id']}", json={"departments": [
        {"department_id": dep["id"], "joined_on": "2026-03-15"}]})
    assert tennis_open(admin, eva["id"]) == []
    assert admissions(admin, open=True) == []


def test_first_of_two_stints_deleted(admin):
    dep = club(admin)
    eva = payer(admin, "Eva", departments=[
        {"department_id": dep["id"], "joined_on": "2026-02-01", "left_on": "2026-02-28"},
        {"department_id": dep["id"], "joined_on": "2026-05-01"}])
    finalize(admin)
    full = admin.get(f"/api/v1/members/{eva['id']}").json()
    admin.patch(f"/api/v1/members/{eva['id']}", json={"departments": rows(full)[1:]})
    assert tennis_open(admin, eva["id"]) == []
    charged = [d for d in admissions(admin, member_id=eva["id"]) if d["department"]]
    assert [(d["due_on"], d["to_pay_cents"]) for d in charged] == [("2026-02-01", 1000)]


def test_new_membership_owes_the_department_again(admin):
    dep = club(admin)
    eva = payer(admin, "Eva", joined_on="2026-02-01", left_on="2026-03-31",
                departments=[{"department_id": dep["id"], "joined_on": "2026-02-01"}])
    finalize(admin)
    again = admin.post(f"/api/v1/members/{eva['id']}/rejoin", json={"joined_on": "2026-08-01"}).json()
    admin.patch(f"/api/v1/members/{eva['id']}", json={"departments": [
        *rows(again), {"department_id": dep["id"], "joined_on": "2026-08-01"}]})
    assert [(d["department"], d["due_on"]) for d in tennis_open(admin, eva["id"])] == [("Tennis", "2026-08-01")]


# --- finding 2: partial waiver, then charged --------------------------------------------------------------------------

def test_partial_waiver_keeps_gross_and_charged(admin):
    club(admin)
    eva = payer(admin, "Eva")
    admin.put("/api/v1/fees/admissions/waiver", json={"member_id": eva["id"], "due_on": "2026-02-01",
                                                      "waived_cents": 1000, "reason": "Familie"})
    run = finalize(admin)
    line = next(x for i in run["items"] for x in i["lines"] if x["kind"] == "admission")
    assert (line["amount_cents"], line["due_on"]) == (1500, "2026-02-01")
    [due] = admissions(admin, member_id=eva["id"])
    assert (due["amount_cents"], due["waived_cents"], due["to_pay_cents"], due["charged_run_id"]) == \
        (2500, 1000, 1500, run["id"])


# --- findings 3 and 4: a run of cash payers only ----------------------------------------------------------------------

def test_cash_only_run_needs_no_collection_date(admin):
    club(admin, admission_from=None)
    eva = member(admin, "Eva", joined_on="2020-01-01")
    admin.patch(f"/api/v1/members/{eva['id']}/fee", json={"payment_method": "cash"})
    admin.patch("/api/v1/fees/settings", json={"creditor_iban": ""})
    run = admin.post("/api/v1/fees/runs", json={"period_start": "2026-01-01"}).json()
    assert (run["cash"], run["cash_cents"], run["collectable_cents"]) == (1, 6000, 0)
    final = admin.post(f"/api/v1/fees/runs/{run['id']}/finalize", json={}).json()
    assert (final["status"], final["collection_date"], final["has_file"]) == ("final", None, False)
    listed = admin.get("/api/v1/fees/runs").json()["items"][0]
    assert (listed["total_cents"], listed["cash_cents"], listed["file_cents"]) == (6000, 6000, 0)


def test_mixed_run_shows_both_parts(admin):
    club(admin, admission_from=None)
    eva = payer(admin, "Eva", joined_on="2020-01-01")
    payer(admin, "Jo", joined_on="2020-01-01")
    admin.patch(f"/api/v1/members/{eva['id']}/fee", json={"payment_method": "cash"})
    final = finalize(admin)
    assert (final["total_cents"], final["cash_cents"], final["file_cents"]) == (12000, 6000, 6000)
    assert final["collection_date"] == WHEN


# --- finding 9, changed 2026-12-21: a payer with a problem gets a payment request for everything --------------------

def test_admission_of_a_problem_payer_is_requested_not_charged_again(admin):
    club(admin)
    payer(admin, "Jo", joined_on="2020-01-01")
    ida = member(admin, "Ida")  # no mandate
    run = finalize(admin)
    item = next(i for i in run["items"] if i["problem"] == "no_mandate")
    assert item["payer_member_id"] == ida["id"] and run["requests"] == 1
    assert admissions(admin, open=True) == []  # the payment request asks for it
    nxt = admin.post("/api/v1/fees/runs", json={"period_start": "2026-07-01", "unfinished_ok": True}).json()
    later = next(i for i in nxt["items"] if i["payer_member_id"] == ida["id"])
    assert "admission" not in [x["kind"] for x in later["lines"]]


# --- findings 5 and 6: joining again and taking it back ---------------------------------------------------------------

def test_rejoin_undo_refused_when_fees_of_it_were_charged(admin):
    club(admin, admission_from=None)
    m = payer(admin, "Eva", joined_on="2024-01-01", left_on="2024-12-31")
    admin.post(f"/api/v1/members/{m['id']}/rejoin", json={"joined_on": "2026-02-01"})
    run = finalize(admin)  # no admission fees: only the person fee of the new membership
    r = admin.post(f"/api/v1/members/{m['id']}/rejoin/undo").json()
    assert (r["code"], str(run["id"]) in r["detail"]) == ("rejoin_charged", True)
    admin.post(f"/api/v1/fees/runs/{run['id']}/cancel", json={"reason": "Fehler"})
    assert admin.post(f"/api/v1/members/{m['id']}/rejoin/undo").status_code == 200


def test_rejoin_only_after_the_leaving_day(admin):
    club(admin)
    m = member(admin, "Eva", joined_on="2026-02-01", left_on="2099-12-31")
    assert admin.post(f"/api/v1/members/{m['id']}/rejoin", json={"joined_on": "2100-01-01"}).json()["code"] == \
        "not_left"


# --- finding 7: audit target of a waiver ------------------------------------------------------------------------------

def test_waiver_audit_names_the_member(admin):
    club(admin)
    eva = member(admin, "Eva")
    admin.put("/api/v1/fees/admissions/waiver", json={"member_id": eva["id"], "due_on": "2026-02-01",
                                                      "waived_all": True, "reason": "Ehrenamt"})
    with db.session() as s:
        assert s.scalar(select(AuditLog.target).where(AuditLog.command == "admission_waive")) == str(eva["id"])


# --- finding 13: earlier memberships can be corrected -----------------------------------------------------------------

def test_correct_an_earlier_membership(admin):
    club(admin)
    m = member(admin, "Eva", joined_on="2026-02-01", left_on="2026-03-31")
    admin.put("/api/v1/fees/admissions/waiver", json={"member_id": m["id"], "due_on": "2026-02-01",
                                                      "waived_all": True, "reason": "Ehrenamt"})
    again = admin.post(f"/api/v1/members/{m['id']}/rejoin", json={"joined_on": "2026-06-01"}).json()
    [old] = again["earlier"]
    r = admin.patch(f"/api/v1/members/{m['id']}", json={"earlier": [
        {"id": old["id"], "joined_on": "2026-02-15", "left_on": "2026-04-30"}]}).json()
    assert r["earlier"][0]["joined_on"] == "2026-02-15" and r["earlier"][0]["left_on"] == "2026-04-30"
    first = next(d for d in admissions(admin, member_id=m["id"]) if d["due_on"] < "2026-06-01")
    assert (first["due_on"], first["waive_reason"]) == ("2026-02-15", "Ehrenamt")  # the waiver went along
    bad = {"id": old["id"], "joined_on": "2026-02-15", "left_on": "2026-06-15"}
    assert admin.patch(f"/api/v1/members/{m['id']}", json={"earlier": [bad]}).json()["code"] == "joined_before_left"
    bad = {"id": old["id"], "joined_on": "2026-05-01", "left_on": "2026-04-30"}
    assert admin.patch(f"/api/v1/members/{m['id']}", json={"earlier": [bad]}).json()["code"] == "earlier_overlap"
    bad = {"id": 9999, "joined_on": "2026-02-15", "left_on": "2026-04-30"}
    assert admin.patch(f"/api/v1/members/{m['id']}", json={"earlier": [bad]}).json()["code"] == "earlier_unknown"


# --- finding 17: a department with charged admission fees stays -------------------------------------------------------

def test_department_with_charged_admission_cannot_be_deleted(admin):
    dep = club(admin)
    eva = payer(admin, "Eva", departments=[{"department_id": dep["id"], "joined_on": "2026-03-01"}])
    finalize(admin)
    admin.patch(f"/api/v1/members/{eva['id']}", json={"departments": []})
    r = admin.delete(f"/api/v1/departments/{dep['id']}").json()
    assert r["code"] in ("department_has_admissions", "department_in_use")
    # rates of the department hold it too: without its rates the charged admission still keeps it
    for rate in admin.get("/api/v1/fees/rates").json()["items"]:
        if rate["department_id"] == dep["id"]:
            admin.delete(f"/api/v1/fees/rates/{rate['id']}")
    assert admin.delete(f"/api/v1/departments/{dep['id']}").json()["code"] == "department_has_admissions"
    assert any(d["department"] == "Tennis" for d in admissions(admin, member_id=eva["id"]))


# --- finding 8: a fixed number of queries for a run -------------------------------------------------------------------

def _statements() -> int:
    from app.models import FeeRun

    count = 0

    def counter(*_args):
        nonlocal count
        count += 1

    with db.session() as s:
        engine = s.get_bind()
        event.listen(engine, "before_cursor_execute", counter)
        try:
            feeruns._compute(s, FeeRun(period_start="2026-01-01", period_end="2026-06-30", kind="main"),
                             feeruns.fee_settings(s))
        finally:
            event.remove(engine, "before_cursor_execute", counter)
    return count


def test_run_computation_query_count(admin):
    dep = club(admin)
    admin.patch("/api/v1/fees/settings", json=CREDITOR)
    for i in range(40):
        kw = {"departments": [{"department_id": dep["id"], "joined_on": "2026-03-01"}]} if i % 2 else {}
        if i % 3:
            payer(admin, f"P{i}", **kw)
        else:
            member(admin, f"P{i}", **kw)
    # the same for 6 members; before, one or more per member and payer (lazy loads); +5 since the payment status
    # (pending further claims, the claims with their sums for credits, the payments settings, stopped payers); +1 for
    # the family cap (the latest earlier period with final runs; its family fees take two more when there is one);
    # +1 for the times a membership rests; +1 for other final runs of the period (a supplementary run that stands)
    assert _statements() <= 28
