"""Step 3c: admission fees, cash payers and joining again."""

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from app import db, sepa
from app.models import Member

from .conftest import delete_member

# the club's today as app.dates.today() gives it (default time zone; settings are not loaded at import)
TODAY = datetime.now(ZoneInfo("Europe/Berlin")).date()
IBAN = "DE89 3704 0044 0532 0130 00"
SIGNED = (TODAY - timedelta(days=30)).isoformat()
WHEN = sepa.earliest_collection(TODAY).isoformat()
CREDITOR = {"creditor_name": "TSV Beispiel", "creditor_iban": "DE02120300000000202051",
            "creditor_id": "DE98ZZZ09999999999"}


def member(admin, first, **kw):
    body = {"first_name": first, "last_name": "Muster", "joined_on": "2026-02-01", **kw}
    r = admin.post("/api/v1/members", json=body)
    assert r.status_code == 200, r.text
    return r.json()


def club(admin, admission_from="2026-01-01"):
    admin.patch("/api/v1/fees/settings", json={**CREDITOR, "admission_from": admission_from})
    admin.post("/api/v1/fees/rates", json={"amount_cents": 6000, "valid_from": "2020-01-01"})
    admin.post("/api/v1/fees/rates", json={"kind": "admission", "amount_cents": 2500, "valid_from": "2020-01-01"})
    dep = admin.post("/api/v1/departments", json={"name": "Tennis"}).json()
    admin.post("/api/v1/fees/rates", json={"kind": "admission", "department_id": dep["id"], "amount_cents": 1000,
                                           "valid_from": "2020-01-01"})
    return dep


def test_admission_charged_once_with_the_next_run(admin):
    dep = club(admin)
    eva = member(admin, "Eva", iban=IBAN, account_holder="Eva Muster", mandate_signed_on=SIGNED,
                 departments=[{"department_id": dep["id"], "joined_on": "2026-03-01"}])
    member(admin, "Alt", joined_on="2015-01-01")  # joined before admission fees: nothing due
    due = admin.get("/api/v1/fees/admissions", params={"open": True}).json()["items"]
    assert sorted((d["department"], d["to_pay_cents"]) for d in due) == [("", 2500), ("Tennis", 1000)]
    run = admin.post("/api/v1/fees/runs", json={"period_start": "2026-01-01"}).json()
    item = next(i for i in run["items"] if i["payer_member_id"] == eva["id"])
    kinds = sorted((x["kind"], x["amount_cents"]) for x in item["lines"])
    assert ("admission", 1000) in kinds and ("admission", 2500) in kinds
    admin.post(f"/api/v1/fees/runs/{run['id']}/finalize", json={"collection_date": WHEN})
    assert admin.get("/api/v1/fees/admissions", params={"open": True}).json()["items"] == []
    charged = admin.get("/api/v1/fees/admissions", params={"member_id": eva["id"]}).json()["items"]
    assert all(d["charged_run_id"] == run["id"] for d in charged)
    # cancelling the run makes them due again
    admin.post(f"/api/v1/fees/runs/{run['id']}/cancel", json={"reason": "refused"})
    assert len(admin.get("/api/v1/fees/admissions", params={"open": True}).json()["items"]) == 2


def test_waiver_needs_a_reason_and_can_be_taken_back(admin):
    club(admin)
    eva = member(admin, "Eva")
    body = {"member_id": eva["id"], "due_on": "2026-02-01", "waived_cents": 1000}
    assert admin.put("/api/v1/fees/admissions/waiver", json=body).json()["code"] == "invalid_input"
    r = admin.put("/api/v1/fees/admissions/waiver", json={**body, "reason": "Familie"}).json()
    assert r["to_pay_cents"] == 1500 and r["waive_reason"] == "Familie"
    r = admin.put("/api/v1/fees/admissions/waiver", json={**body, "waived_all": True, "reason": "Ehrenamt"}).json()
    assert r["to_pay_cents"] == 0
    assert admin.get("/api/v1/fees/admissions", params={"open": True}).json()["items"] == []
    r = admin.put("/api/v1/fees/admissions/waiver", json={"member_id": eva["id"], "due_on": "2026-02-01"}).json()
    assert r["to_pay_cents"] == 2500 and r["waive_reason"] == ""


def test_no_admission_without_start_day(admin):
    club(admin, admission_from=None)
    member(admin, "Eva")
    assert admin.get("/api/v1/fees/admissions").json()["items"] == []


def test_cash_payer_is_not_in_the_file(admin):
    club(admin, admission_from=None)
    eva = member(admin, "Eva", joined_on="2020-01-01", iban=IBAN, account_holder="Eva Muster",
                 mandate_signed_on=SIGNED)
    member(admin, "Jo", joined_on="2020-01-01", iban=IBAN, account_holder="Jo Muster", mandate_signed_on=SIGNED)
    admin.patch(f"/api/v1/members/{eva['id']}/fee", json={"payment_method": "cash"})
    assert admin.get(f"/api/v1/members/{eva['id']}/fee").json()["payment_method"] == "cash"
    run = admin.post("/api/v1/fees/runs", json={"period_start": "2026-01-01"}).json()
    assert {i["payer_name"]: i["problem"] for i in run["items"]} == {"Eva Muster": "cash", "Jo Muster": ""}
    final = admin.post(f"/api/v1/fees/runs/{run['id']}/finalize", json={"collection_date": WHEN}).json()
    assert final["file_count"] == 1


def test_rejoin_keeps_number_and_history(admin):
    club(admin)
    m = member(admin, "Eva", joined_on="2026-02-01", left_on="2026-03-31")
    assert admin.post(f"/api/v1/members/{m['id']}/rejoin", json={"joined_on": "2026-03-15"}).json()["code"] == \
        "joined_before_left"
    again = admin.post(f"/api/v1/members/{m['id']}/rejoin", json={"joined_on": "2026-05-01"}).json()
    assert again["member_no"] == m["member_no"] and again["left_on"] is None and again["status"] == "active"
    assert [{k: v for k, v in e.items() if k != "id"} for e in again["earlier"]] == \
        [{"joined_on": "2026-02-01", "notice_on": None, "left_on": "2026-03-31"}]
    assert admin.post(f"/api/v1/members/{m['id']}/rejoin", json={"joined_on": "2026-06-01"}).json()["code"] == \
        "not_left"
    # fees for both memberships in the period (Feb, Mar, May, Jun = 4 of 6 months), admission due twice
    run = admin.post("/api/v1/fees/runs", json={"period_start": "2026-01-01"}).json()
    lines = run["items"][0]["lines"]
    assert [x["amount_cents"] for x in lines if x["kind"] == "person"] == [4000]
    assert sorted(x["key"].rsplit(":", 1)[1] for x in lines if x["kind"] == "admission") == ["2026-02-01",
                                                                                            "2026-05-01"]


def test_department_of_an_earlier_membership_is_allowed(admin):
    dep = club(admin)
    m = member(admin, "Eva", joined_on="2026-02-01", left_on="2026-03-31",
               departments=[{"department_id": dep["id"], "joined_on": "2026-02-01"}])
    admin.post(f"/api/v1/members/{m['id']}/rejoin", json={"joined_on": "2026-05-01"})
    full = admin.get(f"/api/v1/members/{m['id']}").json()
    rows = [{"id": d["id"], "department_id": d["department_id"], "joined_on": d["joined_on"],
             "left_on": d["left_on"]} for d in full["departments"]]
    rows.append({"department_id": dep["id"], "joined_on": "2026-05-01"})
    r = admin.patch(f"/api/v1/members/{m['id']}", json={"departments": rows})
    assert r.status_code == 200, r.text
    assert [d["left_on"] for d in r.json()["departments"]] == ["2026-03-31", None]


def admissions(admin, **params):
    return admin.get("/api/v1/fees/admissions", params=params).json()["items"]


def test_charged_admission_stays_history(admin):
    club(admin)
    eva = member(admin, "Eva", iban=IBAN, account_holder="Eva Muster", mandate_signed_on=SIGNED)
    run = admin.post("/api/v1/fees/runs", json={"period_start": "2026-01-01"}).json()
    admin.post(f"/api/v1/fees/runs/{run['id']}/finalize", json={"collection_date": WHEN})
    # marked exempt and the start day moved: what was charged is still shown, nothing new is due
    admin.patch(f"/api/v1/members/{eva['id']}/fee", json={"exempt": True})
    admin.patch("/api/v1/fees/settings", json={"admission_from": "2026-06-01"})
    assert [(d["to_pay_cents"], d["charged_run_id"]) for d in admissions(admin, member_id=eva["id"])] == \
        [(2500, run["id"])]
    assert admissions(admin, open=True) == []


def test_member_deleted_after_charge(admin):
    club(admin)
    eva = member(admin, "Eva", iban=IBAN, account_holder="Eva Muster", mandate_signed_on=SIGNED)
    member(admin, "Jo", iban=IBAN, account_holder="Jo Muster", mandate_signed_on=SIGNED)
    run = admin.post("/api/v1/fees/runs", json={"period_start": "2026-01-01"}).json()
    admin.post(f"/api/v1/fees/runs/{run['id']}/finalize", json={"collection_date": WHEN})
    from datetime import date

    from app import db
    from app.payments import core

    with db.session(write=True) as s:  # the debits went through (an unconfirmed one keeps its payer: payments)
        core.book_assumed(s, date(2099, 1, 1))
    assert delete_member(admin, eva["id"]).status_code == 200
    r = admin.post(f"/api/v1/fees/runs/{run['id']}/cancel", json={"reason": "refused", "confirm": True})
    assert r.status_code == 200, r.text
    # the run keeps its lines for the record
    assert any(x["kind"] == "admission" and x["member_id"] == eva["id"]
               for i in r.json()["items"] for x in i["lines"])


def test_member_deleted_while_draft_waits(admin):
    club(admin)
    eva = member(admin, "Eva", iban=IBAN, account_holder="Eva Muster", mandate_signed_on=SIGNED)
    member(admin, "Jo", iban=IBAN, account_holder="Jo Muster", mandate_signed_on=SIGNED)
    run = admin.post("/api/v1/fees/runs", json={"period_start": "2026-01-01"}).json()
    # a draft holds her: deleting waits (archive review, finding 4) ...
    assert delete_member(admin, eva["id"]).json()["code"] == "delete_in_draft"
    # ... and should she be gone anyway, the draft no longer matches and is not made final
    with db.session(write=True) as s:
        s.delete(s.get(Member, eva["id"]))
    r = admin.post(f"/api/v1/fees/runs/{run['id']}/finalize", json={"collection_date": WHEN}).json()
    assert r["code"] == "run_changed"


def test_family_payer_in_cash_pays_the_admission(admin):
    club(admin)
    mum = member(admin, "Mum", joined_on="2020-01-01")
    kid = member(admin, "Kid")
    admin.post("/api/v1/families", json={"name": "Muster", "member_ids": [mum["id"], kid["id"]],
                                         "payer_member_id": mum["id"]})
    admin.patch(f"/api/v1/members/{mum['id']}/fee", json={"payment_method": "cash"})
    run = admin.post("/api/v1/fees/runs", json={"period_start": "2026-01-01"}).json()
    assert run["problems"] == 0 and run["cash"] == 1
    [item] = run["items"]
    assert item["problem"] == "cash" and ("admission", 2500) in [(x["kind"], x["amount_cents"]) for x in item["lines"]]
    # only cash payers: final without a SEPA file, the admission counts as charged
    admin.patch("/api/v1/fees/settings", json={"creditor_iban": ""})
    final = admin.post(f"/api/v1/fees/runs/{run['id']}/finalize", json={"collection_date": WHEN}).json()
    assert final["status"] == "final" and final["has_file"] is False and final["file_count"] == 0
    assert admissions(admin, open=True) == []


def test_department_before_start_day_and_coming_back(admin):
    dep = club(admin, admission_from="2026-03-01")
    m = member(admin, "Eva", joined_on="2025-01-01", departments=[
        {"department_id": dep["id"], "joined_on": "2025-01-01", "left_on": "2026-03-31"},
        {"department_id": dep["id"], "joined_on": "2026-05-01"}])
    # joined club and department before the start day; coming back to the department is no new admission
    assert admissions(admin, member_id=m["id"]) == []
    m2 = member(admin, "Jo", joined_on="2026-03-01", departments=[
        {"department_id": dep["id"], "joined_on": "2026-03-01", "left_on": "2026-03-31"},
        {"department_id": dep["id"], "joined_on": "2026-05-01"}])
    assert sorted((d["department"], d["due_on"]) for d in admissions(admin, member_id=m2["id"])) == \
        [("", "2026-03-01"), ("Tennis", "2026-03-01")]


def test_category_by_age_on_the_joining_day(admin):
    club(admin)
    kids = admin.post("/api/v1/fees/categories", json={"name": "Kinder", "age_from": 0, "age_to": 17}).json()
    admin.post("/api/v1/fees/rates", json={"kind": "admission", "category_id": kids["id"], "amount_cents": 500,
                                           "valid_from": "2020-01-01"})
    # 17 when joining, 18 today: the children's admission fee
    m = member(admin, "Eva", joined_on="2026-02-01", birth_date="2008-06-01")
    assert [d["amount_cents"] for d in admissions(admin, member_id=m["id"])] == [500]


def test_waiver_limits_and_date_correction(admin):
    club(admin)
    eva = member(admin, "Eva")
    body = {"member_id": eva["id"], "due_on": "2026-02-01", "waived_cents": 3000, "reason": "x"}
    assert admin.put("/api/v1/fees/admissions/waiver", json=body).json()["code"] == "waiver_too_high"
    admin.put("/api/v1/fees/admissions/waiver", json={**body, "waived_cents": 500})
    # the joining day corrected: the waiver goes along
    admin.patch(f"/api/v1/members/{eva['id']}", json={"joined_on": "2026-02-15"})
    [due] = admissions(admin, member_id=eva["id"])
    assert (due["due_on"], due["to_pay_cents"], due["waive_reason"]) == ("2026-02-15", 2000, "x")


def test_rejoin_closes_departments_and_can_be_undone(admin):
    dep = club(admin)
    m = member(admin, "Eva", joined_on="2026-02-01", departments=[{"department_id": dep["id"],
                                                                   "joined_on": "2026-02-01"}])
    left = admin.patch(f"/api/v1/members/{m['id']}", json={"left_on": "2026-03-31"}).json()
    assert left["departments"][0]["left_on"] == "2026-03-31"  # leaving closed the open department row
    again = admin.post(f"/api/v1/members/{m['id']}/rejoin", json={"joined_on": "2026-05-01"}).json()
    rows = [{"id": d["id"], "department_id": d["department_id"], "joined_on": d["joined_on"],
             "left_on": d["left_on"]} for d in again["departments"]]
    admin.patch(f"/api/v1/members/{m['id']}", json={"departments": [
        *rows, {"department_id": dep["id"], "joined_on": "2026-05-01"}]})
    admin.put("/api/v1/fees/admissions/waiver", json={"member_id": m["id"], "due_on": "2026-05-01",
                                                      "waived_all": True, "reason": "Rückkehr"})
    # current again on the list, the earlier stint not counted as "left"
    current = admin.get("/api/v1/members", params={"status": "current"}).json()["items"]
    assert [x["id"] for x in current] == [m["id"]]
    undone = admin.post(f"/api/v1/members/{m['id']}/rejoin/undo").json()
    assert (undone["joined_on"], undone["left_on"], undone["earlier"]) == ("2026-02-01", "2026-03-31", [])
    assert [d["joined_on"] for d in undone["departments"]] == ["2026-02-01"]
    assert [d["due_on"] for d in admissions(admin, member_id=m["id"])] == ["2026-02-01", "2026-02-01"]
    assert admin.post(f"/api/v1/members/{m['id']}/rejoin/undo").json()["code"] == "not_rejoined"


def test_rejoin_undo_refused_after_charge(admin):
    club(admin)
    m = member(admin, "Eva", joined_on="2025-02-01", left_on="2025-03-31", iban=IBAN, account_holder="Eva Muster",
               mandate_signed_on=SIGNED)
    admin.post(f"/api/v1/members/{m['id']}/rejoin", json={"joined_on": "2026-02-01"})
    run = admin.post("/api/v1/fees/runs", json={"period_start": "2026-01-01"}).json()
    admin.post(f"/api/v1/fees/runs/{run['id']}/finalize", json={"collection_date": WHEN})
    assert admin.post(f"/api/v1/members/{m['id']}/rejoin/undo").json()["code"] == "rejoin_charged"
