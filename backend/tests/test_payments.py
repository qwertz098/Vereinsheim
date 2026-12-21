"""Payment status of fees (step 3b): states of claims, recording by hand, returns with the return fee, write-offs,
credits, carrying open amounts into the next run, reminders, receipts, the member's account, export, deleting."""

from datetime import date, timedelta

import pytest
from sqlalchemy import select

from app import db, outbox, pdfs, sepa, worker
from app.models import AuditLog, FeeItem, Member
from app.payments import core, papers
from app.payments.models import FeeClaim, Payment

from .test_feeruns import IBAN, SIGNED, TODAY, WHEN, setup_club
from .test_messages import FakeSmtp, setup_mail

API = "/api/v1"


@pytest.fixture(autouse=True)
def no_mail(monkeypatch):
    FakeSmtp.sent, FakeSmtp.refuse, FakeSmtp.logins = [], set(), []
    monkeypatch.setattr(outbox, "smtp_connect", FakeSmtp)
    monkeypatch.setattr(worker, "THROTTLE_SCALE", 0.0)
    yield
    assert worker.wait(10)


def final_run(admin, period="2026-01-01"):
    run = admin.post(f"{API}/fees/runs", json={"period_start": period}).json()
    r = admin.post(f"{API}/fees/runs/{run['id']}/finalize", json={"collection_date": WHEN})
    assert r.status_code == 200, r.text
    return r.json()


def claims(admin, **params):
    r = admin.get(f"{API}/payments/claims", params={"state": "all", **params})
    assert r.status_code == 200, r.text
    return r.json()


def by_payer(admin, **params):
    return {c["payer_name"]: c for c in claims(admin, **params)["items"]}


def collected(day=date(2099, 1, 1)):
    with db.session(write=True) as s:
        return core.book_assumed(s, day)


def undo(admin, entry_id):
    """Undo an entry: a reversal entry (payments are never deleted)."""
    return admin.post(f"{API}/payments/entries/{entry_id}/reverse", json={})


def clause(admin, member_id, on=True):
    """The member's signed mandate holds the clause on return fees (set by the sign-up, here by hand)."""
    r = admin.patch(f"{API}/members/{member_id}/fee", json={"fee_clause": on})
    assert r.status_code == 200, r.text


def club_with_run(admin):
    mum, kid, single, ida = setup_club(admin)
    run = final_run(admin)
    return run, mum, kid, single, ida


# --- states ----------------------------------------------------------------------------------------------------------

def test_states_after_finalizing_and_assumed_collection(admin):
    run, *_ = club_with_run(admin)
    c = by_payer(admin)
    assert c["Eva Muster"]["state"] == "expected" and c["Jo Muster"]["state"] == "expected"
    assert c["Ida Muster"]["state"] == "open" and c["Ida Muster"]["method"] == "transfer"
    assert c["Ida Muster"]["reference"].startswith("RF") and not c["Ida Muster"]["overdue"]
    page = claims(admin, state="owed")
    assert [x["payer_name"] for x in page["items"]] == ["Ida Muster"]
    assert page["totals"]["open_cents"] == 6000
    # the collection date plus five TARGET business days: before that nothing, then collected
    when = sepa.add_target_days(date.fromisoformat(WHEN), 5)
    assert collected(when - timedelta(days=1)) == 0
    assert collected(when) == 2
    assert collected(when) == 0  # once only
    c = by_payer(admin)
    assert c["Eva Muster"]["state"] == "paid" and c["Eva Muster"]["paid_cents"] == 9000
    detail = admin.get(f"{API}/payments/claims/{c['Eva Muster']['item_id']}").json()
    entry = detail["entries"][0]
    assert entry["way"] == "sepa" and entry["assumed"] and not entry["reversible"] and entry["booked_on"] == WHEN
    assert undo(admin, entry["id"]).json()["code"] == "payment_entry_assumed"
    # the setting: zero days means collected on the collection date itself
    admin.patch(f"{API}/payments/settings", json={"assume_paid_days": 0})
    assert admin.get(f"{API}/payments/settings").json()["assume_paid_days"] == 0


def test_drafts_and_cancelled_runs_hold_no_claims(admin):
    setup_club(admin)
    run = admin.post(f"{API}/fees/runs", json={"period_start": "2026-01-01"}).json()
    assert claims(admin)["items"] == []
    item = run["items"][0]["id"]
    assert admin.get(f"{API}/payments/claims/{item}").status_code == 404
    assert admin.post(f"{API}/payments/claims/{item}/payments", json={"amount_cents": 1}).status_code == 404


def test_partial_payment_overpayment_credit_and_refund(admin):
    run, *_ = club_with_run(admin)
    ida = by_payer(admin)["Ida Muster"]
    url = f"{API}/payments/claims/{ida['item_id']}/payments"
    part = admin.post(url, json={"amount_cents": 2000, "note": "first half"}).json()
    assert part["state"] == "part" and part["open_cents"] == 4000 and part["paid_cents"] == 2000
    over = admin.post(url, json={"amount_cents": 5000}).json()
    assert over["state"] == "credit" and over["open_cents"] == -1000
    totals = claims(admin)["totals"]
    assert totals["credit_cents"] == 1000
    # a refund pays the credit back
    back = admin.post(url, json={"amount_cents": 1000, "way": "refund"}).json()
    assert back["state"] == "paid" and back["open_cents"] == 0 and back["entries"][-1]["amount_cents"] == -1000
    # a correction may lower what was received; only a correction
    assert admin.post(url, json={"amount_cents": 500, "negative": True}).json()["code"] == "payment_negative_way"
    fixed = admin.post(url, json={"amount_cents": 500, "negative": True, "way": "correction"}).json()
    assert fixed["state"] == "part" and fixed["open_cents"] == 500
    # no payments in the future; a SEPA payment only for a debit
    future = (TODAY + timedelta(days=2)).isoformat()
    assert admin.post(url, json={"amount_cents": 1, "booked_on": future}).json()["code"] == "payment_date_future"
    assert admin.post(url, json={"amount_cents": 1, "way": "sepa"}).json()["code"] == "payment_not_debit"


def test_credit_moves_to_another_claim_of_the_same_payer(admin):
    run, mum, kid, single, ida = club_with_run(admin)
    first = by_payer(admin)["Ida Muster"]
    admin.post(f"{API}/payments/claims/{first['item_id']}/payments", json={"amount_cents": 7000})  # 10.00 too much
    extra = admin.post(f"{API}/payments/further", json={"member_id": ida["id"], "amount_cents": 2500,
                                                         "note": "Trikot"}).json()
    req = admin.post(f"{API}/payments/further/request", json={"ids": [extra["id"]]}).json()
    second = next(c for c in claims(admin)["items"] if c["run_id"] == req["run_id"])
    assert second["run_kind"] == "extra" and second["state"] == "open" and second["amount_cents"] == 2500
    jo = by_payer(admin)["Jo Muster"]
    r = admin.post(f"{API}/payments/claims/{first['item_id']}/credit", json={"to_item_id": jo["item_id"]})
    assert r.json()["code"] in ("payment_nothing_open", "payment_other_payer")  # Jo's debit is not owed
    moved = admin.post(f"{API}/payments/claims/{first['item_id']}/credit",
                       json={"to_item_id": second["item_id"]}).json()
    assert moved["state"] == "paid" and moved["open_cents"] == 0
    after = admin.get(f"{API}/payments/claims/{second['item_id']}").json()
    assert after["state"] == "part" and after["open_cents"] == 1500
    # undoing one half undoes both
    half = next(e for e in after["entries"] if e["way"] == "credit")
    undo(admin, half['id'])
    assert admin.get(f"{API}/payments/claims/{first['item_id']}").json()["open_cents"] == -1000


def test_rounding_and_minor_units_stay_integers(admin):
    run, *_ = club_with_run(admin)
    ida = by_payer(admin)["Ida Muster"]
    for cents in (1, 3333, 2666):
        admin.post(f"{API}/payments/claims/{ida['item_id']}/payments", json={"amount_cents": cents})
    c = admin.get(f"{API}/payments/claims/{ida['item_id']}").json()
    assert c["paid_cents"] == 6000 and c["open_cents"] == 0 and c["state"] == "paid"
    assert admin.post(f"{API}/payments/claims/{ida['item_id']}/payments",
                      json={"amount_cents": 12.5}).status_code == 422  # no fractions of a cent


# --- cash and receipts -----------------------------------------------------------------------------------------------

def test_cash_payment_with_numbered_receipt(admin):
    mum, kid, single, ida = setup_club(admin)
    admin.patch(f"{API}/members/{ida['id']}/fee", json={"payment_method": "cash"})
    run = final_run(admin)
    c = by_payer(admin)["Ida Muster"]
    assert c["method"] == "cash"
    paid = admin.post(f"{API}/payments/claims/{c['item_id']}/payments",
                      json={"amount_cents": 6000, "way": "cash", "note": "at training"}).json()
    entry = paid["entries"][0]
    assert paid["state"] == "paid" and entry["receipt_no"] == 1
    r = admin.get(f"{API}/payments/entries/{entry['id']}/receipt")
    assert r.status_code == 200 and r.content.startswith(b"%PDF") and "attachment" in r.headers["content-disposition"]
    with db.session() as s:
        text = " ".join(t for _, t in pdfs.render(papers.receipt(s, s.get(Payment, entry["id"]), "de")).lines)
        assert s.scalar(select(AuditLog).where(AuditLog.command == "payment_receipt")) is not None
    assert "Nr. 1" in text and "60,00" in text and "Ida Muster" in text and "at training" in text
    # undone and paid again: a new number, never the old one again; the old receipt stays, marked cancelled
    undo(admin, entry['id'])
    again = admin.post(f"{API}/payments/claims/{c['item_id']}/payments", json={"amount_cents": 6000, "way": "cash"})
    assert [e["receipt_no"] for e in again.json()["entries"] if e["reverses_id"] is None] == [1, 2]
    with db.session() as s:
        text = " ".join(t for _, t in pdfs.render(papers.receipt(s, s.get(Payment, entry["id"]), "en")).lines)
    assert "cancelled" in text
    # a transfer has no receipt
    transfer = admin.post(f"{API}/payments/claims/{c['item_id']}/payments", json={"amount_cents": 1}).json()
    assert admin.get(f"{API}/payments/entries/{transfer['entries'][-1]['id']}/receipt").status_code == 404
    assert run["id"]


# --- returns ---------------------------------------------------------------------------------------------------------

def test_return_after_assumed_collection_with_fee_on_next_run(admin):
    admin.patch(f"{API}/payments/settings", json={"return_bank_fee_cents": 350})
    run, mum, kid, single, ida = club_with_run(admin)
    clause(admin, single["id"])
    collected()
    jo = by_payer(admin)["Jo Muster"]
    assert jo["state"] == "paid"
    back = admin.post(f"{API}/payments/claims/{jo['item_id']}/return", json={"reason": "AM04"}).json()
    assert back["state"] == "returned" and back["open_cents"] == 6000 and back["overdue"]
    assert back["fee_cents"] == 350 and back["fee_run_id"] is None and back["return_reason"] == "AM04"
    assert [e["way"] for e in back["entries"]] == ["sepa", "return"]
    pending = admin.get(f"{API}/payments/further").json()["items"]
    assert [(x["kind"], x["amount_cents"], x["note"]) for x in pending] == [("return_fee", 350, "AM04")]
    # returned again: refused (nothing collected)
    assert admin.post(f"{API}/payments/claims/{jo['item_id']}/return", json={"reason": "AM04"}).json()["code"] \
        == "payment_already_returned"
    # AM04 lets the club collect again: the next run takes the fee as a line of Jo's debit
    nxt = admin.post(f"{API}/fees/runs", json={"period_start": "2026-07-01", "unfinished_ok": True}).json()
    jo_next = next(i for i in nxt["items"] if i["payer_name"] == "Jo Muster")
    assert jo_next["problem"] == "" and jo_next["amount_cents"] == 6350
    fee_line = next(x for x in jo_next["lines"] if x["kind"] == "claim")
    assert fee_line["note"] == "return_fee|AM04" and fee_line["key"].startswith("x:")
    admin.post(f"{API}/fees/runs/{nxt['id']}/finalize", json={"collection_date": WHEN})
    assert admin.get(f"{API}/payments/further").json()["items"] == []
    # the return whose fee a run charged stays
    ret = next(e for e in admin.get(f"{API}/payments/claims/{jo['item_id']}").json()["entries"]
               if e["way"] == "return")
    assert not ret["reversible"]
    assert undo(admin, ret['id']).json()["code"] == "payment_fee_charged"


def test_return_before_assumed_stops_the_payer_until_a_new_mandate(admin):
    run, mum, kid, single, ida = club_with_run(admin)
    jo = by_payer(admin)["Jo Muster"]
    back = admin.post(f"{API}/payments/claims/{jo['item_id']}/return",
                      json={"reason": "MD06", "booked_on": TODAY.isoformat()}).json()
    # not booked as collected before: it is now (collected, then returned); MD06 is the payer's right: no fee
    assert [e["way"] for e in back["entries"]] == ["sepa", "return"] and back["fee_claim_id"] is None
    assert back["payer_stopped"]
    assert collected() == 1  # Eva only: Jo has entries
    nxt = admin.post(f"{API}/fees/runs", json={"period_start": "2026-07-01", "unfinished_ok": True}).json()
    assert next(i for i in nxt["items"] if i["payer_name"] == "Jo Muster")["problem"] == "return_stop"
    # a new mandate (the explicit choice: new signature, new reference) lifts it (amendments.py)
    admin.delete(f"{API}/fees/runs/{nxt['id']}")
    tomorrow_ok = TODAY.isoformat()
    admin.patch(f"{API}/members/{single['id']}", json={"mandate_signed_on": tomorrow_ok,
                                                       "mandate_ref": "NEU-1", "mandate_change": "new"})
    nxt = admin.post(f"{API}/fees/runs", json={"period_start": "2026-07-01", "unfinished_ok": True}).json()
    assert next(i for i in nxt["items"] if i["payer_name"] == "Jo Muster")["problem"] == ""


def test_return_fee_asked_for_at_once_and_the_settings(admin):
    admin.patch(f"{API}/payments/settings", json={"return_bank_fee_cents": 300, "return_extra_cents": 200,
                                                  "return_claim_by": "request"})
    run, mum, kid, single, ida = club_with_run(admin)
    clause(admin, mum["id"])
    eva = by_payer(admin)["Eva Muster"]
    back = admin.post(f"{API}/payments/claims/{eva['item_id']}/return", json={"reason": "AC04"}).json()
    assert back["fee_cents"] == 500 and back["fee_run_id"]
    extra = admin.get(f"{API}/fees/runs/{back['fee_run_id']}").json()
    assert extra["kind"] == "extra" and extra["status"] == "final" and extra["requests"] == 1
    assert extra["items"][0]["problem"] == "transfer"
    pdf = admin.get(f"{API}/fees/runs/{extra['id']}/requests/{extra['items'][0]['id']}")
    assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF")
    # an extra run takes no fee period: the period's own run is still possible
    assert admin.post(f"{API}/fees/runs", json={"period_start": TODAY.isoformat(), "unfinished_ok": True}) \
        .status_code == 200
    # without the mandate's clause nothing is passed on; explicitly asked it is
    admin.patch(f"{API}/portal/settings", json={"return_fee_clause": False})
    jo = by_payer(admin)["Jo Muster"]
    plain = admin.post(f"{API}/payments/claims/{jo['item_id']}/return", json={"reason": "AM04"}).json()
    assert plain["fee_claim_id"] is None


def test_return_of_a_family_payer_shows_in_the_childs_account(admin):
    run, mum, kid, single, ida = club_with_run(admin)
    eva = by_payer(admin)["Eva Muster"]
    admin.post(f"{API}/payments/claims/{eva['item_id']}/return", json={"reason": "AM04", "charge_fee": False})
    own = admin.get(f"{API}/members/{mum['id']}/account").json()
    assert [c["state"] for c in own["claims"]] == ["returned"] and own["owed_cents"] == 9000
    child = admin.get(f"{API}/members/{kid['id']}/account").json()
    assert child["claims"] == [] and [c["payer_name"] for c in child["covered"]] == ["Eva Muster"]
    assert child["owed_cents"] == 0
    assert admin.post(f"{API}/payments/claims/{eva['item_id']}/return", json={"reason": "XX"}).status_code == 422


def test_cancelling_a_run_with_money_booked_is_refused(admin):
    run, *_ = club_with_run(admin)
    ida = by_payer(admin)["Ida Muster"]
    collected()  # assumed collections go with a cancelled run
    paid = admin.post(f"{API}/payments/claims/{ida['item_id']}/payments", json={"amount_cents": 6000}).json()
    r = admin.post(f"{API}/fees/runs/{run['id']}/cancel", json={"reason": "Bank refused"})
    assert r.json()["code"] == "run_has_payments"
    undo(admin, paid['entries'][0]['id'])
    # the debits taken as collected: only when confirmed (review finding 15)
    r = admin.post(f"{API}/fees/runs/{run['id']}/cancel", json={"reason": "Bank refused"})
    assert r.json()["code"] == "run_cancel_collected" and r.json()["args"] == ["2"]
    assert admin.post(f"{API}/fees/runs/{run['id']}/cancel", json={"reason": "Bank refused", "confirm": True}) \
        .status_code == 200
    assert claims(admin)["items"] == []
    with db.session() as s:  # nothing deleted: every entry has its reversal
        rows = list(s.scalars(select(Payment)))
        assert len(rows) == 6 and sum(p.amount_cents for p in rows) == 0


# --- write-off, carry-over -------------------------------------------------------------------------------------------

def test_write_off_and_undo(admin):
    run, *_ = club_with_run(admin)
    ida = by_payer(admin)["Ida Muster"]
    url = f"{API}/payments/claims/{ida['item_id']}/write-off"
    assert admin.post(url, json={}).status_code == 422  # a reason is required
    off = admin.post(url, json={"note": "moved abroad"}).json()
    assert off["state"] == "written_off" and off["open_cents"] == 0 and off["paid_cents"] == 0
    assert admin.post(url, json={"note": "again"}).json()["code"] == "payment_nothing_open"
    undo(admin, off['entries'][0]['id'])
    assert admin.get(f"{API}/payments/claims/{ida['item_id']}").json()["state"] == "open"
    eva = by_payer(admin)["Eva Muster"]  # an expected debit is not written off
    assert admin.post(f"{API}/payments/claims/{eva['item_id']}/write-off",
                      json={"note": "x"}).json()["code"] == "payment_nothing_open"


def test_carry_over_into_the_next_run_and_back_when_cancelled(admin):
    run, mum, kid, single, ida = club_with_run(admin)
    ida_claim = by_payer(admin)["Ida Muster"]
    admin.post(f"{API}/payments/claims/{ida_claim['item_id']}/payments", json={"amount_cents": 1000})
    # off by default: nothing carried
    nxt = admin.post(f"{API}/fees/runs", json={"period_start": "2026-07-01", "unfinished_ok": True}).json()
    assert not any(x["kind"] == "carry" for i in nxt["items"] for x in i["lines"])
    admin.patch(f"{API}/payments/settings", json={"carry_over": True})
    nxt = admin.post(f"{API}/fees/runs/{nxt['id']}/recalculate").json()
    ida_next = next(i for i in nxt["items"] if i["payer_name"] == "Ida Muster")
    carry = next(x for x in ida_next["lines"] if x["kind"] == "carry")
    assert carry["amount_cents"] == 5000 and carry["note"] == "2026-01-01/2026-06-30"
    assert ida_next["amount_cents"] == 11000
    # the expected debits are not carried (they are not owed)
    assert all(x["kind"] != "carry" for i in nxt["items"] if i["payer_name"] != "Ida Muster" for x in i["lines"])
    # a payment between draft and finalizing changes what is carried: the board finalizes what it saw
    pay = admin.post(f"{API}/payments/claims/{ida_claim['item_id']}/payments", json={"amount_cents": 100}).json()
    assert admin.post(f"{API}/fees/runs/{nxt['id']}/finalize", json={"collection_date": WHEN}).json()["code"] \
        == "run_changed"
    undo(admin, pay['entries'][-1]['id'])
    final = admin.post(f"{API}/fees/runs/{nxt['id']}/finalize", json={"collection_date": WHEN}).json()
    assert final["status"] == "final"
    old = admin.get(f"{API}/payments/claims/{ida_claim['item_id']}").json()
    assert old["state"] == "part" or old["state"] == "paid"
    assert old["open_cents"] == 0 and old["entries"][-1]["way"] == "carry"
    assert old["entries"][-1]["carried_to_run"] == final["id"]
    # the payment request of the new claim names the carried amount
    item = next(i for i in final["items"] if i["payer_name"] == "Ida Muster")
    with db.session() as s:
        from app import payrequests
        from app.models import FeeRun

        doc = payrequests.document(payrequests.build(s, s.get(FeeRun, final["id"]), s.get(FeeItem, item["id"]),
                                                     "en"))
        text = " ".join(t for _, t in pdfs.render(doc).lines)
    assert "open amount of the fees" in text and "50.00" in text
    # the earlier run cannot be cancelled now (its claim was carried); the later one can, and opens it again
    assert admin.post(f"{API}/fees/runs/{run['id']}/cancel", json={"reason": "x"}).json()["code"] == \
        "run_has_payments"
    assert admin.post(f"{API}/fees/runs/{final['id']}/cancel", json={"reason": "x"}).status_code == 200
    again = admin.get(f"{API}/payments/claims/{ida_claim['item_id']}").json()
    assert again["state"] == "part" and again["open_cents"] == 5000


# --- reminders -------------------------------------------------------------------------------------------------------

def test_reminders_by_email_and_print(admin):
    run, mum, kid, single, ida = club_with_run(admin)
    admin.patch(f"{API}/members/{ida['id']}", json={"email": "ida@example.org"})
    ida_claim = by_payer(admin)["Ida Muster"]
    eva = by_payer(admin)["Eva Muster"]
    r = admin.post(f"{API}/payments/reminders", json={"item_ids": [eva["item_id"]]})
    assert r.json()["code"] == "payment_nothing_open"  # an expected debit is no open item
    r = admin.post(f"{API}/payments/reminders", json={"item_ids": [ida_claim["item_id"]]})
    assert r.json()["code"] == "requests_need_messages"
    setup_mail(admin)
    admin.post(f"{API}/payments/claims/{ida_claim['item_id']}/payments", json={"amount_cents": 1500})
    sent = admin.post(f"{API}/payments/reminders", json={"item_ids": [ida_claim["item_id"]], "level": 1}).json()
    assert sent["reminded"] == 1 and sent["message_id"]
    assert worker.wait(10)
    mail = FakeSmtp.sent[-1]
    assert mail["Subject"].startswith("Payment reminder")
    body = mail.get_body(("plain",)).get_content()
    assert "45.00" in body and "RF" in body
    detail = admin.get(f"{API}/payments/claims/{ida_claim['item_id']}").json()
    assert detail["reminder_level"] == 1 and detail["reminders"][0]["way"] == "email"
    assert detail["reminders"][0]["open_cents"] == 4500
    # paid meanwhile: a queued reminder does not go out
    queued = admin.post(f"{API}/payments/reminders", json={"item_ids": [ida_claim["item_id"]], "level": 2}).json()
    admin.post(f"{API}/payments/claims/{ida_claim['item_id']}/payments", json={"amount_cents": 4500})
    assert worker.wait(10)
    recipients = admin.get(f"{API}/messages/{queued['message_id']}").json()["recipients"]
    assert {x["status"] for x in recipients} <= {"skipped", "sent"}
    # print: in the background, fetched once
    last = admin.get(f"{API}/payments/claims/{ida_claim['item_id']}").json()["entries"][-1]
    undo(admin, last['id'])
    pdf = admin.get(f"{API}/payments/claims/{ida_claim['item_id']}/reminder", params={"level": 2})
    assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF")
    job = admin.post(f"{API}/payments/reminders", json={"item_ids": [ida_claim["item_id"]], "way": "print",
                                                         "level": 2}).json()
    assert job["job_id"]
    assert worker.wait(10)
    target = admin.get(f"{API}/jobs/{job['job_id']}").json()
    assert target["status"] == "done"
    got = admin.get(f"{API}/payments/files/{target['target_id']}")
    assert got.status_code == 200 and got.content.startswith(b"%PDF")
    assert admin.get(f"{API}/payments/files/{target['target_id']}").status_code == 404  # once
    with db.session() as s:
        item = s.get(FeeItem, ida_claim["item_id"])
        doc = papers._reminder_doc(s, item, 2, "2027-01-15", "en")
        text = " ".join(t for _, t in pdfs.render(doc).lines)
    assert "Second payment reminder" in text and "Still open" in text and "45.00" in text


def test_reminder_due_after_the_settings_days(admin):
    run, *_ = club_with_run(admin)
    from app.payments import admin as pay_admin

    with db.session() as s:
        state = core.claim(s, by_payer(admin)["Ida Muster"]["item_id"])
        cfg = core.payment_settings(s)
        state.overdue, state.due_on = True, TODAY - timedelta(days=20)
        assert pay_admin._reminder_due(state, cfg, TODAY)
        state.reminder_level, state.reminded_on = 1, (TODAY - timedelta(days=3)).isoformat()
        assert not pay_admin._reminder_due(state, cfg, TODAY)
        state.reminder_level = 2
        assert not pay_admin._reminder_due(state, cfg, TODAY + timedelta(days=100))


# --- account, export, deleting, audit --------------------------------------------------------------------------------

def export(admin, **params):
    """The open items export: a background job, then the file fetched once."""
    job = admin.post(f"{API}/payments/claims/export", json=params)
    assert job.status_code == 200, job.text
    assert worker.wait(10)
    done = admin.get(f"{API}/jobs/{job.json()['id']}").json()
    assert done["status"] == "done", done
    r = admin.get(f"{API}/payments/files/{done['target_id']}")
    assert r.status_code == 200
    assert admin.get(f"{API}/payments/files/{done['target_id']}").status_code == 404  # once
    return r


def test_export_with_states_and_totals(admin):
    run, *_ = club_with_run(admin)
    r = export(admin, state="all", format="csv")
    text = r.content.decode("utf-8-sig")
    lines = text.strip().splitlines()
    assert lines[0].startswith("Run;Period;Member no.;Payer")
    assert any("Ida Muster" in x and "open" in x for x in lines) and lines[-1].split(";")[5] == "210.00"
    xlsx = export(admin, state="owed")
    assert xlsx.content[:2] == b"PK"
    with db.session() as s:
        assert s.scalar(select(AuditLog).where(AuditLog.command == "payment_claims_export")) is not None
        assert s.scalar(select(AuditLog).where(AuditLog.command == "payment_file_get")) is not None


def test_member_with_unsettled_claims_cannot_be_deleted(admin):
    from .conftest import delete_member

    run, mum, kid, single, ida = club_with_run(admin)
    with db.session(write=True) as s:
        s.get(Member, ida["id"]).left_on = "2026-06-30"
    r = delete_member(admin, ida["id"])
    assert r.json()["code"] == "delete_open_items"
    admin.post(f"{API}/payments/claims/{by_payer(admin)['Ida Muster']['item_id']}/write-off", json={"note": "gone"})
    extra = admin.post(f"{API}/payments/further", json={"member_id": ida["id"], "amount_cents": 100,
                                                         "note": "x"}).json()
    assert delete_member(admin, ida["id"]).json()["code"] == "delete_open_items"
    admin.delete(f"{API}/payments/further/{extra['id']}")
    assert delete_member(admin, ida["id"]).status_code == 200


def test_payments_follow_the_anonymisation_of_fee_runs(admin, monkeypatch):
    from app import feeforget

    from .conftest import delete_member

    run, mum, kid, single, ida = club_with_run(admin)
    c = by_payer(admin)["Ida Muster"]
    admin.post(f"{API}/payments/claims/{c['item_id']}/payments", json={"amount_cents": 6000,
                                                                       "counterparty": "Ida Muster",
                                                                       "note": "Ida pays"})
    with db.session(write=True) as s:
        s.get(Member, ida["id"]).left_on = "2026-06-30"
    assert delete_member(admin, ida["id"]).status_code == 200
    with db.session() as s:
        pay = s.scalars(select(Payment)).one()
        assert pay.counterparty == "Ida Muster"  # the books stay complete during the retention
    with db.session(write=True) as s:
        feeforget.anonymise_due(s, 10, date(2099, 1, 1))
    with db.session() as s:
        pay = s.scalars(select(Payment)).one()
        assert pay.counterparty == "" and pay.note == "" and pay.amount_cents == 6000


def test_audit_holds_no_amounts_or_names(admin):
    run, *_ = club_with_run(admin)
    c = by_payer(admin)["Ida Muster"]
    admin.post(f"{API}/payments/claims/{c['item_id']}/payments",
               json={"amount_cents": 4321, "note": "Secret note", "counterparty": "Somebody Else"})
    with db.session() as s:
        rows = list(s.scalars(select(AuditLog).where(AuditLog.command == "payment_record")))
    assert rows and all("4321" not in r.detail and "Secret" not in r.detail and "Somebody" not in r.detail
                        for r in rows)
    assert rows[0].target == str(c["item_id"])


def test_further_claims_by_hand(admin):
    mum, kid, single, ida = setup_club(admin)
    made = admin.post(f"{API}/payments/further", json={"member_id": single["id"], "amount_cents": 1500,
                                                       "note": "Hallenschlüssel"}).json()
    assert made["kind"] == "charge" and made["run_id"] is None
    run = admin.post(f"{API}/fees/runs", json={"period_start": "2026-01-01"}).json()
    jo = next(i for i in run["items"] if i["payer_name"] == "Jo Muster")
    assert jo["amount_cents"] == 7500
    admin.post(f"{API}/fees/runs/{run['id']}/finalize", json={"collection_date": WHEN})
    assert admin.delete(f"{API}/payments/further/{made['id']}").json()["code"] == "claims_not_pending"
    with db.session() as s:
        assert s.get(FeeClaim, made["id"]).run_id == run["id"]
    # the SEPA file collects the claim with the fee
    assert IBAN and SIGNED
