"""Review of the payment status (Fable, 2026-12-21): one regression test per finding (numbers as in the review), and
the decisions taken with it. Each fails without its fix."""

import io
import json
import zipfile
from datetime import date

import pytest
from sqlalchemy import event, select, text
from sqlalchemy.exc import IntegrityError

from app import db, qrpay, worker
from app.models import FeeItem, FeeRun, Member, Message, MessageRecipient
from app.payments import camt, core, imports
from app.payments.camt import StatementError
from app.payments.models import FeeClaim, PaymentImportEntry

from .conftest import delete_member
from .test_camt import entry, statement, upload
from .test_feeruns import IBAN, SIGNED, TODAY, WHEN, setup_club
from .test_messages import FakeSmtp, setup_mail
from .test_payments import API, by_payer, claims, clause, club_with_run, collected, final_run, undo


@pytest.fixture(autouse=True)
def no_mail(monkeypatch):
    from app import outbox

    FakeSmtp.sent, FakeSmtp.refuse, FakeSmtp.logins = [], set(), []
    monkeypatch.setattr(outbox, "smtp_connect", FakeSmtp)
    monkeypatch.setattr(worker, "THROTTLE_SCALE", 0.0)
    yield
    assert worker.wait(10)


def run_message(run_id: int) -> str:
    with db.session() as s:
        return s.get(FeeRun, run_id).message_id or ""


# --- 1: a run's collection only when the amounts agree ---------------------------------------------------------------

def test_1_a_collection_by_file_id_with_another_amount_is_no_sure_match(admin):
    run, *_ = club_with_run(admin)  # debits of Eva (90.00) and Jo (60.00) expected
    got = upload(admin, statement(entry(amount="149.00", ref="F1", pmtinf=f"{run_message(run['id'])}-RCUR")))
    row = got["rows"][0]
    assert row["kind"] == "collection" and row["match_how"] == "file_differs" and not row["suggested"]
    assert row["difference_cents"] == -100
    r = admin.post(f"{API}/payments/imports/{got['id']}/book",
                   json={"rows": [{"id": row["id"], "run_id": run["id"]}]}).json()
    assert r["results"][0]["code"] == "statement_run_differs"
    assert by_payer(admin)["Eva Muster"]["state"] == "expected"
    # a credit picked by hand as a run's collection: the same rule
    got = upload(admin, statement(entry(amount="10.00", ref="F2", name="Sammler")))
    r = admin.post(f"{API}/payments/imports/{got['id']}/book",
                   json={"rows": [{"id": got["rows"][0]["id"], "run_id": run["id"]}]}).json()
    assert r["results"][0]["code"] == "statement_run_differs"
    sure = upload(admin, statement(entry(amount="150.00", ref="F3", pmtinf=f"{run_message(run['id'])}-RCUR")))
    assert sure["rows"][0]["match_how"] == "file" and sure["rows"][0]["suggested"]


# --- 2: bank references -----------------------------------------------------------------------------------------------

def test_2_no_ntryref_and_no_notprovided_as_bank_reference():
    ntry = entry(ref="NOTPROVIDED").replace("<AcctSvcrRef>NOTPROVIDED</AcctSvcrRef>",
                                            "<NtryRef>1</NtryRef><AcctSvcrRef>NOTPROVIDED</AcctSvcrRef>")
    other = entry(ref="NOTPROVIDED", name="Jo Muster", amount="12.00").replace(
        "<AcctSvcrRef>NOTPROVIDED</AcctSvcrRef>", "<NtryRef>1</NtryRef><AcctSvcrRef>NOTPROVIDED</AcctSvcrRef>")
    a, b = camt.read(statement(ntry)).entries[0], camt.read(statement(other)).entries[0]
    assert a.ref != b.ref and a.ref.split(":")[1].startswith("H")  # two bookings, two references
    assert camt.read(statement(ntry)).entries[0].ref == a.ref  # the same booking again: the same one
    txs = "".join("<TxDtls><Refs><AcctSvcrRef>T</AcctSvcrRef></Refs><Amt Ccy=\"EUR\">5.00</Amt></TxDtls>"
                  for _ in range(3))
    refs = [e.ref for e in camt.read(statement(entry(amount="15.00", txs=txs))).entries]
    assert len(set(refs)) == 3  # repeated transaction references within one booking are numbered


# --- 3: MT940 references from the content -----------------------------------------------------------------------------

def mt940(*bookings: tuple[str, str, str]) -> bytes:
    lines = [":20:STARTUMS", ":25:12030000/0000202051", ":28C:0", ":60F:C260714EUR1000,00"]
    for day, amount, purpose in bookings:
        lines += [f":61:{day}{day[2:]}CR{amount}NTRFNONREF", f":86:166?00GUTSCHRIFT?20{purpose}?32Ida Muster"]
    return ("\r\n".join([*lines, ":62F:C260716EUR1000,00", "-"]) + "\r\n").encode()


def test_3_mt940_bookings_are_recognised_again_by_their_content(admin):
    first = camt.read(mt940(("260715", "60,00", "Beitrag Ida")))
    again = camt.read(mt940(("260716", "10,00", "Spende"), ("260715", "60,00", "Beitrag Ida")))
    assert first.entries[0].ref == again.entries[1].ref  # the position in the file does not count
    same_day = camt.read(mt940(("260715", "5,00", "Kaffee"), ("260715", "5,00", "Kaffee")))
    assert same_day.entries[0].ref == same_day.entries[1].ref  # the treasurer sees "twice"
    club_with_run(admin)
    got = upload(admin, mt940(("260715", "5,00", "Kaffee"), ("260715", "5,00", "Kaffee")), name="x.sta")
    assert [r["problem"] for r in got["rows"]] == ["", "twice"]
    with pytest.raises(StatementError) as caught:
        camt.read(mt940(("261340", "5,00", "x")))  # no 40 December
    assert caught.value.code == "statement_bad_mt940"


# --- 4: any stop return on the current mandate ------------------------------------------------------------------------

def test_4_a_later_am04_does_not_lift_an_md06_stop(admin):
    run, mum, kid, single, ida = club_with_run(admin)
    jo = by_payer(admin)["Jo Muster"]
    admin.post(f"{API}/payments/claims/{jo['item_id']}/return", json={"reason": "MD06"})
    extra = admin.post(f"{API}/payments/further", json={"member_id": single["id"], "amount_cents": 500,
                                                         "note": "x"}).json()
    admin.delete(f"{API}/payments/further/{extra['id']}")
    second = admin.post(f"{API}/fees/runs", json={"period_start": "2026-07-01", "unfinished_ok": True}).json()
    assert next(i for i in second["items"] if i["payer_name"] == "Jo Muster")["problem"] == "return_stop"
    # a later return for lack of money on another claim of the same mandate: still stopped
    with db.session(write=True) as s:
        item = s.get(FeeItem, jo["item_id"])
        core.book(s, None, item, 6000, "transfer", TODAY)
    admin.delete(f"{API}/fees/runs/{second['id']}")
    other = final_run(admin, "2025-07-01")
    jo2 = next(i for i in other["items"] if i["payer_name"] == "Jo Muster")
    if jo2["end_to_end_id"]:
        admin.post(f"{API}/payments/claims/{jo2['id']}/return", json={"reason": "AM04"})
    third = admin.post(f"{API}/fees/runs", json={"period_start": "2026-07-01", "unfinished_ok": True}).json()
    assert next(i for i in third["items"] if i["payer_name"] == "Jo Muster")["problem"] == "return_stop"
    with db.session() as s:
        from app.payments.claims import stopped_payers

        jo_member = s.get(Member, single["id"])
        assert stopped_payers(s, [jo_member]) == {single["id"]}


# --- 5: the bank's charges --------------------------------------------------------------------------------------------

def test_5_charges_from_a_statement_are_capped_and_high_ones_not_ticked(admin):
    run, mum, kid, single, ida = club_with_run(admin)
    clause(admin, single["id"])
    admin.patch(f"{API}/payments/settings", json={"return_bank_fee_cents": 300})
    jo = by_payer(admin)["Jo Muster"]
    got = upload(admin, statement(entry(cd="DBIT", amount="60.00", charges="250.00", reason="AM04",
                                        e2e=f"VH{run['id']}-{jo['item_id']}", ref="C1")))
    row = got["rows"][0]
    assert row["charges_cents"] == core.MAX_FEE and row["charges_high"] and not row["suggested"]
    admin.post(f"{API}/payments/imports/{got['id']}/book", json={"rows": [{"id": row["id"], "item_id": jo["item_id"]}]})
    fee = admin.get(f"{API}/payments/further").json()["items"]
    assert [f["amount_cents"] for f in fee] == [core.MAX_FEE]  # never more than by hand
    assert admin.post(f"{API}/payments/claims/{jo['item_id']}/return",
                      json={"reason": "AM04", "charge_fee": True, "fee_cents": core.MAX_FEE + 1}).status_code == 422


# --- 6: refunds and corrections ---------------------------------------------------------------------------------------

def test_6_no_refund_or_correction_below_what_was_received(admin):
    run, *_ = club_with_run(admin)
    ida = by_payer(admin)["Ida Muster"]
    url = f"{API}/payments/claims/{ida['item_id']}/payments"
    assert admin.post(url, json={"amount_cents": 100, "way": "refund"}).json()["code"] == \
        "payment_more_than_received"
    admin.post(url, json={"amount_cents": 1000})
    assert admin.post(url, json={"amount_cents": 1001, "way": "refund"}).json()["code"] == \
        "payment_more_than_received"
    assert admin.post(url, json={"amount_cents": 1001, "way": "correction", "negative": True}).json()["code"] == \
        "payment_more_than_received"
    ok = admin.post(url, json={"amount_cents": 1000, "way": "refund"}).json()
    assert ok["paid_cents"] == 0 and ok["state"] == "open"


# --- 7: amounts, any failure of the job ------------------------------------------------------------------------------

def test_7_any_failure_ends_the_import_and_deletes_the_upload(admin, monkeypatch):
    club_with_run(admin)

    def boom(*_a, **_k):
        raise RuntimeError("unexpected")

    monkeypatch.setattr(camt, "read", boom)
    got = upload(admin, statement(entry()))
    assert got["status"] == "failed" and got["error"]
    from app.models import StoredFile

    with db.session() as s:
        assert s.scalar(select(StoredFile).where(StoredFile.owner.like("payment_import:%"))) is None
    monkeypatch.undo()
    bad = upload(admin, statement(entry(amount="1.234")))
    assert bad["status"] == "failed" and "1.234" in bad["error"]


# --- 8: memory of the XML --------------------------------------------------------------------------------------------

def test_8_too_many_or_too_deep_elements_stop_early():
    many = b"<Document>" + b"<a/>" * (camt.MAX_ELEMENTS + 1) + b"</Document>"
    with pytest.raises(StatementError) as caught:
        camt.parse_xml(many)
    assert caught.value.code == "statement_too_big"
    deep = b"<a>" * 100 + b"</a>" * 100
    with pytest.raises(StatementError) as caught:
        camt.parse_xml(deep)
    assert caught.value.code == "statement_too_big"
    camt.parse_xml(b"<a>" * 40 + b"</a>" * 40)  # real statements nest far less


# --- 9: what a return is ----------------------------------------------------------------------------------------------

def _coded(cd: str, family: str, sub: str, rvsl: bool = False) -> str:
    e = entry(cd=cd, rvsl=rvsl)
    return e.replace("<AcctSvcrRef>", f"<BkTxCd><Domn><Cd>PMNT</Cd><Fmly><Cd>{family}</Cd><SubFmlyCd>{sub}"
                                      "</SubFmlyCd></Fmly></Domn></BkTxCd><AcctSvcrRef>")


def test_9_returns_are_told_by_return_codes_not_by_rddt():
    own_collection = camt.read(statement(_coded("CRDT", "RDDT", "ESDD"))).entries[0]
    assert own_collection.credit and not own_collection.returned
    debit_reversed = camt.read(statement(_coded("DBIT", "ICDT", "ESCT", rvsl=True))).entries[0]
    assert not debit_reversed.returned and debit_reversed.credit
    unpaid = camt.read(statement(_coded("DBIT", "IDDT", "UPDD"))).entries[0]
    assert unpaid.returned and not unpaid.credit
    credit_reversed = camt.read(statement(_coded("CRDT", "RCDT", "ESCT", rvsl=True))).entries[0]
    assert credit_reversed.returned
    with_info = camt.read(statement(entry(cd="DBIT", reason="AM04"))).entries[0]
    assert with_info.returned and with_info.reason == "AM04"
    rddt_debit = camt.read(statement(_coded("DBIT", "RDDT", "ESDD"))).entries[0]
    assert not rddt_debit.returned


# --- 10: entries are never deleted ------------------------------------------------------------------------------------

def test_10_undo_is_a_reversal_and_the_database_refuses_deleting(admin):
    run, *_ = club_with_run(admin)
    ida = by_payer(admin)["Ida Muster"]
    got = upload(admin, statement(entry(amount="60.00", ref="U1", creditor_ref=ida["reference"])))
    admin.post(f"{API}/payments/imports/{got['id']}/book",
               json={"rows": [{"id": got["rows"][0]["id"], "item_id": ida["item_id"]}]})
    booked = admin.get(f"{API}/payments/claims/{ida['item_id']}").json()["entries"][0]
    after = undo(admin, booked["id"]).json()
    assert [e["amount_cents"] for e in after["entries"]] == [6000, -6000] and after["state"] == "open"
    assert after["entries"][0]["reversed"] and after["entries"][1]["reverses_id"] == booked["id"]
    assert undo(admin, booked["id"]).json()["code"] == "payment_reversed_already"
    assert undo(admin, after["entries"][1]["id"]).json()["code"] == "payment_is_reversal"
    again = upload(admin, statement(entry(amount="60.00", ref="U1", creditor_ref=ida["reference"])))
    assert again["rows"][0]["problem"] == "booked_before"  # its bank reference stays booked
    assert not any(c.method == "DELETE" and "/payments/entries" in c.path for c in __import__(
        "app.commands", fromlist=["REGISTRY"]).REGISTRY.values())
    with db.session(write=True) as s, pytest.raises(IntegrityError, match="never deleted"):
        s.execute(text("DELETE FROM payment"))
    with db.session(write=True) as s, pytest.raises(IntegrityError, match="not changed"):
        s.execute(text("UPDATE payment SET amount_cents = 1"))
    with db.session(write=True) as s:
        s.execute(text("UPDATE payment SET note = 'x'"))  # what anonymisation changes still can


# --- 11: references inside longer text --------------------------------------------------------------------------------

def test_11_a_reference_with_text_glued_to_it_is_found(admin):
    run, *_ = club_with_run(admin)
    ida = by_payer(admin)["Ida Muster"]
    ref = ida["reference"]
    glue = next(a + b for a in "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789" for b in "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
                if qrpay.rf_valid(ref + a + b))
    assert imports.item_of_reference(ref + glue) is None  # the longer valid reference is not ours
    assert ref in imports.references_in(f"Beitrag {ref}{glue} danke")
    got = upload(admin, statement(entry(amount="60.00", ref="G1", text=f"{ref}{glue}")))
    assert got["rows"][0]["match_item_id"] == ida["item_id"] and got["rows"][0]["match_how"] == "reference"


# --- 13: a ZIP of statements ------------------------------------------------------------------------------------------

def _zip(files: dict[str, bytes]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for name, data in files.items():
            z.writestr(name, data)
    return buf.getvalue()


def test_13_zip_of_camt_files_and_its_limits(admin, monkeypatch):
    both = camt.read(_zip({"a.xml": statement(entry(ref="Z1")), "b.xml": statement(entry(ref="Z2"))}))
    assert len(both.entries) == 2 and both.format.startswith("zip")
    for files, code in (({"a.txt": b"x"}, "statement_zip_contents"),
                        ({"a.xml": _zip({"b.xml": statement(entry())})}, "statement_zip_contents"),
                        ({}, "statement_zip_members")):
        with pytest.raises(StatementError) as caught:
            camt.read(_zip(files) if files else b"PK\x03\x04broken")
        assert caught.value.code in (code, "statement_bad_zip")
    bomb = _zip({"a.xml": b"<Document>" + b" " * (camt.ZIP_UNPACKED + 10) + b"</Document>"})
    assert len(bomb) < 1024 * 1024  # small packed, large unpacked
    with pytest.raises(StatementError) as caught:
        camt.read(bomb)
    assert caught.value.code == "statement_zip_too_big"
    monkeypatch.setattr(camt, "ZIP_MEMBERS", 2)
    with pytest.raises(StatementError) as caught:
        camt.read(_zip({f"{i}.xml": statement(entry(ref=f"M{i}")) for i in range(3)}))
    assert caught.value.code == "statement_zip_members"
    monkeypatch.undo()
    club_with_run(admin)
    got = upload(admin, _zip({"a.xml": statement(entry(ref="Z1")), "b.xml": statement(entry(ref="Z2"))}), "auszug.zip")
    assert got["status"] == "ready" and got["entries"] == 2


# --- 14: a credit lowers the next run ---------------------------------------------------------------------------------

def test_14_a_credit_is_used_in_the_next_run(admin):
    run, mum, kid, single, ida = club_with_run(admin)
    c = by_payer(admin)["Ida Muster"]
    admin.post(f"{API}/payments/claims/{c['item_id']}/payments", json={"amount_cents": 8000})  # 20.00 too much
    nxt = admin.post(f"{API}/fees/runs", json={"period_start": "2026-07-01", "unfinished_ok": True}).json()
    item = next(i for i in nxt["items"] if i["payer_name"] == "Ida Muster")
    credit = next(x for x in item["lines"] if x["kind"] == "credit")
    assert credit["amount_cents"] == -2000 and item["amount_cents"] == 4000
    final = admin.post(f"{API}/fees/runs/{nxt['id']}/finalize", json={"collection_date": WHEN}).json()
    assert final["status"] == "final"
    old = admin.get(f"{API}/payments/claims/{c['item_id']}").json()
    assert old["state"] == "paid" and old["entries"][-1]["way"] == "credit"
    assert admin.post(f"{API}/fees/runs/{final['id']}/cancel", json={"reason": "x"}).status_code == 200
    assert admin.get(f"{API}/payments/claims/{c['item_id']}").json()["open_cents"] == -2000  # back as credit


# --- 15: see test_payments.py::test_cancelling_a_run_with_money_booked_is_refused -------------------------------------

def test_15_cancel_asks_before_reversing_collections(admin):
    run, *_ = club_with_run(admin)
    collected()
    r = admin.post(f"{API}/fees/runs/{run['id']}/cancel", json={"reason": "x"})
    assert r.status_code == 409 and r.json()["code"] == "run_cancel_collected"
    assert admin.get(f"{API}/fees/runs/{run['id']}").json()["status"] == "final"


# --- 16: a return's collection goes with it --------------------------------------------------------------------------

def test_16_undoing_a_return_before_assumed_collection_removes_its_collection(admin):
    run, *_ = club_with_run(admin)
    jo = by_payer(admin)["Jo Muster"]
    back = admin.post(f"{API}/payments/claims/{jo['item_id']}/return", json={"reason": "AM04"}).json()
    ret = next(e for e in back["entries"] if e["way"] == "return")
    after = undo(admin, ret["id"]).json()
    assert after["state"] == "expected" and after["paid_cents"] == 0
    assert all(e["reversed"] or e["reverses_id"] for e in after["entries"])


# --- 17: reminders count when they went out --------------------------------------------------------------------------

def test_17_reminders_count_only_when_sent_and_level_two_after_one(admin):
    run, mum, kid, single, ida = club_with_run(admin)
    c = by_payer(admin)["Ida Muster"]
    assert admin.post(f"{API}/payments/reminders", json={"item_ids": [c["item_id"]], "level": 2,
                                                         "way": "print"}).json()["code"] == "reminder_needs_first"
    job = admin.post(f"{API}/payments/reminders", json={"item_ids": [c["item_id"]], "way": "print"}).json()
    assert worker.wait(10)
    assert admin.get(f"{API}/payments/claims/{c['item_id']}").json()["reminder_level"] == 0  # not fetched yet
    target = admin.get(f"{API}/jobs/{job['job_id']}").json()["target_id"]
    admin.get(f"{API}/payments/files/{target}")
    assert admin.get(f"{API}/payments/claims/{c['item_id']}").json()["reminder_level"] == 1
    # by e-mail: counted when sent; the subject names the period
    admin.patch(f"{API}/members/{ida['id']}", json={"email": "ida@example.org"})
    setup_mail(admin)
    FakeSmtp.refuse = {"ida@example.org"}
    admin.post(f"{API}/payments/reminders", json={"item_ids": [c["item_id"]], "level": 2})
    assert worker.wait(10)
    assert admin.get(f"{API}/payments/claims/{c['item_id']}").json()["reminder_level"] == 1  # refused: not counted
    FakeSmtp.refuse = set()
    admin.post(f"{API}/payments/reminders", json={"item_ids": [c["item_id"]], "level": 2})
    assert worker.wait(10)
    assert admin.get(f"{API}/payments/claims/{c['item_id']}").json()["reminder_level"] == 2
    with db.session() as s:
        subjects = [m.subject for m in s.scalars(select(Message).where(Message.reminder_level == 2))]
    assert subjects and all("2026" in x and not x.rstrip().endswith(",") for x in subjects)


# --- 18: one booking over several claims ------------------------------------------------------------------------------

def test_18_one_transfer_split_over_two_claims_of_one_payer(admin):
    run, mum, kid, single, ida = club_with_run(admin)
    first = by_payer(admin)["Ida Muster"]
    extra = admin.post(f"{API}/payments/further", json={"member_id": ida["id"], "amount_cents": 2500,
                                                         "note": "Trikot"}).json()
    second_run = admin.post(f"{API}/payments/further/request", json={"ids": [extra["id"]]}).json()["run_id"]
    second = next(c for c in claims(admin)["items"] if c["run_id"] == second_run)
    jo = by_payer(admin)["Jo Muster"]
    got = upload(admin, statement(entry(amount="85.00", ref="S1", text="Beitrag und Trikot")))
    row = got["rows"][0]
    book = f"{API}/payments/imports/{got['id']}/book"
    wrong = admin.post(book, json={"rows": [{"id": row["id"], "parts": [
        {"item_id": first["item_id"], "amount_cents": 6000}, {"item_id": second["item_id"], "amount_cents": 2000}]}]})
    assert wrong.json()["results"][0]["code"] == "statement_parts_sum"
    other = admin.post(book, json={"rows": [{"id": row["id"], "parts": [
        {"item_id": first["item_id"], "amount_cents": 6000}, {"item_id": jo["item_id"], "amount_cents": 2500}]}]})
    assert other.json()["results"][0]["code"] == "payment_other_payer"
    ok = admin.post(book, json={"rows": [{"id": row["id"], "parts": [
        {"item_id": first["item_id"], "amount_cents": 6000}, {"item_id": second["item_id"], "amount_cents": 2500}]}]})
    assert ok.json()["results"][0]["ok"]
    assert {c["state"] for c in claims(admin, member_id=ida["id"])["items"]} == {"paid"}
    again = upload(admin, statement(entry(amount="85.00", ref="S1", text="Beitrag und Trikot")))
    assert again["rows"][0]["problem"] == "booked_before"
    # the preview's claim list is searched on the server (no fixed limit)
    found = admin.get(f"{API}/payments/claims", params={"state": "all", "q": "ida", "limit": 1}).json()
    assert len(found["items"]) == 1 and found["total"] == 2


# --- 19: anonymising further claims; preview rows -----------------------------------------------------------------

def test_19_further_claim_notes_and_preview_rows_of_a_deleted_member(admin):
    from app import feeforget

    run, mum, kid, single, ida = club_with_run(admin)
    c = by_payer(admin)["Ida Muster"]
    admin.post(f"{API}/payments/claims/{c['item_id']}/payments", json={"amount_cents": 6000})
    extra = admin.post(f"{API}/payments/further", json={"member_id": ida["id"], "amount_cents": 500,
                                                         "note": "Trikot für Ida Muster"}).json()
    rid = admin.post(f"{API}/payments/further/request", json={"ids": [extra["id"]]}).json()["run_id"]
    item = next(x for x in claims(admin)["items"] if x["run_id"] == rid)
    admin.post(f"{API}/payments/claims/{item['item_id']}/payments", json={"amount_cents": 500})
    got = upload(admin, statement(entry(amount="1.00", ref="P1", name="Ida Muster", text="Spende")))
    assert got["rows"][0]["match_item_id"] is None
    with db.session(write=True) as s:
        s.get(Member, ida["id"]).left_on = "2026-06-30"
    assert delete_member(admin, ida["id"]).status_code == 200
    with db.session() as s:
        assert s.get(FeeClaim, extra["id"]).note == ""
        assert s.scalar(select(PaymentImportEntry).where(PaymentImportEntry.import_id == got["id"])) is None
    with db.session(write=True) as s:
        feeforget.anonymise_due(s, 10, date(2099, 1, 1))
    with db.session() as s:
        line = json.loads(s.get(FeeItem, item["item_id"]).lines)[0]
        assert line["note"] == "charge|" and line["name"] == ""


# --- 20: whose fault --------------------------------------------------------------------------------------------------

def test_20_ms02_and_ac01_are_no_fault_by_default_but_configurable(admin):
    run, mum, kid, single, ida = club_with_run(admin)
    clause(admin, single["id"])
    clause(admin, mum["id"])
    admin.patch(f"{API}/payments/settings", json={"return_bank_fee_cents": 300})
    assert admin.get(f"{API}/payments/settings").json()["fault_codes"] == ["AC04", "AC06", "AM04"]
    jo, eva = by_payer(admin)["Jo Muster"], by_payer(admin)["Eva Muster"]
    assert admin.post(f"{API}/payments/claims/{jo['item_id']}/return", json={"reason": "MS02"}).json()["fee_cents"] == 0
    assert admin.patch(f"{API}/payments/settings", json={"fault_codes": ["XX99"]}).status_code == 422
    admin.patch(f"{API}/payments/settings", json={"fault_codes": ["AM04", "AC01"]})
    assert admin.post(f"{API}/payments/claims/{eva['item_id']}/return", json={"reason": "AC01"}).json()["fee_cents"] \
        == 300


# --- 21: lists without loading everything ---------------------------------------------------------------------------

def _count(fn) -> int:
    count = 0

    def counter(*_a):
        nonlocal count
        count += 1

    with db.session() as s:
        engine = s.get_bind()
        event.listen(engine, "before_cursor_execute", counter)
        try:
            fn(s)
        finally:
            event.remove(engine, "before_cursor_execute", counter)
    return count


def test_21_the_open_items_need_a_fixed_number_of_queries(admin):
    from app.payments.admin import ClaimFilter, filtered

    run, *_ = club_with_run(admin)
    few = _count(lambda s: filtered(s, ClaimFilter(state="all")))
    for i in range(30):
        admin.post(f"{API}/members", json={"first_name": f"P{i}", "last_name": "Viele", "joined_on": "2020-01-01"})
    final_run(admin, "2025-07-01")
    with db.session() as s:
        assert len(filtered(s, ClaimFilter(state="all"))) > 30
    assert _count(lambda s: filtered(s, ClaimFilter(state="all"))) == few
    page = admin.get(f"{API}/payments/claims", params={"state": "all", "limit": 10, "offset": 10}).json()
    assert len(page["items"]) == 10 and page["total"] > 30


# --- 22: what the database checks -------------------------------------------------------------------------------------

def test_22_checks_of_signs_ways_and_amounts(admin):
    run, *_ = club_with_run(admin)
    ida = by_payer(admin)["Ida Muster"]
    now = "2026-12-21T00:00:00+00:00"
    for way, amount in (("transfer", -1), ("return", 5), ("nonsense", 5), ("cash", 0)):
        with db.session(write=True) as s, pytest.raises(IntegrityError):
            s.execute(text("INSERT INTO payment (item_id, booked_on, amount_cents, way, created_at) "
                           "VALUES (:i, '2026-12-01', :a, :w, :c)"), {"i": ida["item_id"], "a": amount, "w": way,
                                                                     "c": now})
    with db.session(write=True) as s, pytest.raises(IntegrityError):
        s.execute(text("INSERT INTO fee_claim (payer_name, kind, amount_cents, created_at) "
                       "VALUES ('x', 'charge', 0, :c)"), {"c": now})


# --- 23: extra runs charge no period ------------------------------------------------------------------------------

def test_23_an_extra_run_does_not_block_taking_back_a_joining_again(admin):
    setup_club(admin)
    m = admin.post(f"{API}/members", json={"first_name": "Re", "last_name": "Join", "joined_on": "2026-02-01",
                                           "left_on": "2026-03-31"}).json()
    admin.post(f"{API}/members/{m['id']}/rejoin", json={"joined_on": "2026-05-01"})
    extra = admin.post(f"{API}/payments/further", json={"member_id": m["id"], "amount_cents": 500,
                                                         "note": "x"}).json()
    admin.post(f"{API}/payments/further/request", json={"ids": [extra["id"]]})
    r = admin.post(f"{API}/members/{m['id']}/rejoin/undo")
    assert r.status_code == 200, r.text


# --- the currency and the decisions taken with the review -------------------------------------------------------------

def test_currency_change_converts_fee_settings_and_waiting_claims(admin):
    mum, kid, single, ida = setup_club(admin)
    admin.patch(f"{API}/payments/settings", json={"return_bank_fee_cents": 350, "return_extra_cents": 50})
    extra = admin.post(f"{API}/payments/further", json={"member_id": ida["id"], "amount_cents": 1250,
                                                         "note": "x"}).json()
    assert admin.put(f"{API}/club/currency", json={"currency": "JPY"}).status_code == 200
    cfg = admin.get(f"{API}/payments/settings").json()
    assert (cfg["return_bank_fee_cents"], cfg["return_extra_cents"]) == (4, 1)  # 3.50 → ¥4, 0.50 → ¥1 (half up)
    with db.session() as s:
        assert s.get(FeeClaim, extra["id"]).amount_cents == 13


def test_decision_1_changed_debits_are_pre_notified(admin):
    run, mum, kid, single, ida = club_with_run(admin)
    admin.patch(f"{API}/members/{single['id']}", json={"email": "jo@example.org"})
    setup_mail(admin)
    admin.post(f"{API}/payments/further", json={"member_id": single["id"], "amount_cents": 500, "note": "Schlüssel"})
    nxt = admin.post(f"{API}/fees/runs", json={"period_start": "2026-07-01", "unfinished_ok": True}).json()
    assert nxt["changed_debits"] == 1
    final = admin.post(f"{API}/fees/runs/{nxt['id']}/finalize", json={"collection_date": WHEN}).json()
    assert final["changed_debits"] == 1
    assert worker.wait(10)
    mail = next(m for m in FakeSmtp.sent if m["To"].addresses[0].addr_spec == "jo@example.org")
    body = mail.get_body(("plain",)).get_content()
    assert "65.00" in body and "SEPA" in body
    with db.session() as s:
        msg = s.scalar(select(Message).where(Message.purpose == "prenotice"))
        assert msg is not None and msg.kind == "duty"
        assert s.scalar(select(MessageRecipient).where(MessageRecipient.message_id == msg.id)).status == "sent"
    pdf = admin.get(f"{API}/fees/runs/{final['id']}/prenotices")
    assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF")
    assert admin.get(f"{API}/fees/runs/{run['id']}/prenotices").status_code == 404  # nothing changed there


def test_decision_3_fee_only_with_the_clause_of_the_signed_mandate(admin):
    from app.portal import RETURN_FEE, _had_fee_clause

    run, mum, kid, single, ida = club_with_run(admin)
    admin.patch(f"{API}/payments/settings", json={"return_bank_fee_cents": 300})
    jo = by_payer(admin)["Jo Muster"]
    assert admin.post(f"{API}/payments/claims/{jo['item_id']}/return", json={"reason": "AM04"}).json()["fee_cents"] == 0
    assert _had_fee_clause("Ich ermächtige …" + RETURN_FEE["de"]) and not _had_fee_clause("Ich ermächtige …")
    assert admin.get(f"{API}/members/{single['id']}/fee").json()["fee_clause"] is False
    clause(admin, single["id"])
    assert admin.get(f"{API}/members/{single['id']}/fee").json()["fee_clause"] is True


def test_decision_4_the_previous_mandate_is_kept_on_a_change(admin):
    run, mum, kid, single, ida = club_with_run(admin)
    before = admin.get(f"{API}/members/{single['id']}").json()
    admin.patch(f"{API}/members/{single['id']}", json={"mandate_ref": "NEU-2", "mandate_signed_on": SIGNED})
    with db.session() as s:
        m = s.get(Member, single["id"])
        assert m.prev_mandate_ref == before["mandate_ref"] and m.prev_iban_hint and m.mandate_changed_on
    admin.patch(f"{API}/members/{single['id']}", json={"iban": IBAN})
    with db.session() as s:  # until a run delivers the details, what the bank knows stays (amendments.py)
        assert s.get(Member, single["id"]).prev_mandate_ref == before["mandate_ref"]


def test_decision_5_an_unconfirmed_debit_blocks_deleting_and_names_the_day(admin):
    run, mum, kid, single, ida = club_with_run(admin)
    with db.session(write=True) as s:
        s.get(Member, single["id"]).left_on = "2026-06-30"
    r = delete_member(admin, single["id"])
    day = core.assumed_day(_run(run["id"]), 5)
    assert r.json()["code"] == "delete_debit_unconfirmed" and r.json()["args"] == [day.isoformat()]


def _run(run_id: int) -> FeeRun:
    with db.session() as s:
        run = s.get(FeeRun, run_id)
        s.expunge(run)
        return run
