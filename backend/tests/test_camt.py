"""Bank statements: reading CAMT (versions 02 to 13, 052/053/054) and MT940 safely, and the import with its matching,
booking once only, other currencies, large files and the sample statement of the demo."""

import base64
import re
from datetime import date

import pytest
from sqlalchemy import select

from app import db, worker
from app.models import FeeRun
from app.payments import camt, imports
from app.payments.camt import StatementError

from .test_feeruns import WHEN
from .test_payments import API, by_payer, club_with_run, collected

NS = "urn:iso:std:iso:20022:tech:xsd:camt.{kind}.001.{v:02d}"


def entry(amount="60.00", ccy="EUR", cd="CRDT", ref="A1", day="2026-07-15", name="Ida Muster", text="Beitrag",
          creditor_ref="", e2e="NOTPROVIDED", reason="", charges="", v=8, status="BOOK", rvsl=False,
          dt="", txs=None, pmtinf=""):
    """One <Ntry> in the shape of version `v` (names nested in Pty from 08 on, status as Sts/Cd from 08 on)."""
    party = f"<Pty><Nm>{name}</Nm></Pty>" if v >= 8 else f"<Nm>{name}</Nm>"
    role = "Dbtr" if cd == "CRDT" or reason else "Cdtr"
    sts = f"<Sts><Cd>{status}</Cd></Sts>" if v >= 8 else f"<Sts>{status}</Sts>"
    when = f"<DtTm>{dt}</DtTm>" if dt else f"<Dt>{day}</Dt>"
    strd = (f"<Strd><CdtrRefInf><Tp><CdOrPrtry><Cd>SCOR</Cd></CdOrPrtry></Tp><Ref>{creditor_ref}</Ref></CdtrRefInf>"
            f"</Strd>") if creditor_ref else ""
    rtr = f"<RtrInf><Rsn><Cd>{reason}</Cd></Rsn></RtrInf>" if reason else ""
    chrgs = f"<Chrgs><TtlChrgsAndTaxAmt Ccy=\"{ccy}\">{charges}</TtlChrgsAndTaxAmt></Chrgs>" if charges else ""
    instd = f"<AmtDtls><InstdAmt><Amt Ccy=\"{ccy}\">{amount}</Amt></InstdAmt></AmtDtls>" if reason else ""
    pmt = f"<PmtInfId>{pmtinf}</PmtInfId>" if pmtinf else ""
    tx = txs if txs is not None else (
        f"<TxDtls><Refs>{pmt}<EndToEndId>{e2e}</EndToEndId></Refs>{instd}{chrgs}<RltdPties><{role}>{party}</{role}>"
        f"</RltdPties><RmtInf><Ustrd>{text}</Ustrd>{strd}</RmtInf>{rtr}</TxDtls>")
    gross = amount if not charges else f"{float(amount) + float(charges):.2f}"
    return (f"<Ntry><Amt Ccy=\"{ccy}\">{gross}</Amt><CdtDbtInd>{cd}</CdtDbtInd>"
            f"{'<RvslInd>true</RvslInd>' if rvsl else ''}{sts}<BookgDt>{when}</BookgDt><ValDt>{when}</ValDt>"
            f"<AcctSvcrRef>{ref}</AcctSvcrRef><NtryDtls>{tx}</NtryDtls></Ntry>")


def statement(*entries: str, kind="053", v=8, iban="DE02120300000000202051", prolog="") -> bytes:
    body = {"053": "BkToCstmrStmt", "054": "BkToCstmrDbtCdtNtfctn", "052": "BkToCstmrAcctRpt"}[kind]
    report = {"053": "Stmt", "054": "Ntfctn", "052": "Rpt"}[kind]
    return (f'<?xml version="1.0" encoding="UTF-8"?>{prolog}<Document xmlns="{NS.format(kind=kind, v=v)}"><{body}>'
            f"<GrpHdr><MsgId>M1</MsgId></GrpHdr><{report}><Id>S1</Id><Acct><Id><IBAN>{iban}</IBAN></Id>"
            f"<Ccy>EUR</Ccy></Acct>{''.join(entries)}</{report}></{body}></Document>").encode()


# --- reading ---------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("v", [2, 4, 8, 13])
def test_versions_02_to_13(v):
    st = camt.read(statement(entry(v=v, creditor_ref="RF18539007547034"), v=v))
    assert st.format == f"camt.053.001.{v:02d}" and st.account == "DE02120300000000202051"
    e = st.entries[0]
    assert (e.amount_minor, e.currency, e.credit, e.counterparty) == (6000, "EUR", True, "Ida Muster")
    assert e.reference == "RF18539007547034" and e.remittance == "Beitrag" and e.ref == "DE02120300000000202051:A1"


@pytest.mark.parametrize("v", [1, 14])
def test_other_versions_are_refused(v):
    with pytest.raises(StatementError) as caught:
        camt.read(statement(entry(), v=v))
    assert caught.value.code == "statement_version"


@pytest.mark.parametrize("kind", ["052", "054"])
def test_reports_and_notifications(kind):
    assert len(camt.read(statement(entry(), kind=kind)).entries) == 1


def test_no_dtd_no_entities_no_xxe():
    xxe = '<!DOCTYPE Document [<!ENTITY xxe SYSTEM "file:///etc/passwd">]>'
    data = statement(entry(name="&xxe;"), prolog=xxe)
    with pytest.raises(StatementError) as caught:
        camt.read(data)
    assert caught.value.code == "statement_dtd"
    laughs = '<!DOCTYPE lolz [<!ENTITY lol "lol"><!ENTITY lol2 "&lol;&lol;&lol;&lol;&lol;&lol;&lol;&lol;">]>'
    with pytest.raises(StatementError):
        camt.read(statement(entry(name="&lol2;"), prolog=laughs))
    with pytest.raises(StatementError) as caught:
        camt.read(b"<Document><unclosed></Document>")
    assert caught.value.code == "statement_bad_xml"
    with pytest.raises(StatementError) as caught:
        camt.read(b'<Document xmlns="urn:iso:std:iso:20022:tech:xsd:pain.008.001.08"/>')
    assert caught.value.code == "statement_unknown"


def test_days_in_the_clubs_time_zone_across_summer_time():
    late = camt.read(statement(entry(dt="2026-03-28T23:30:00Z")), "Europe/Berlin").entries[0]
    assert late.booked_on == date(2026, 3, 29)  # 00:30 in Berlin (winter time, UTC+1)
    autumn = camt.read(statement(entry(dt="2026-10-24T22:30:00Z")), "Europe/Berlin").entries[0]
    assert autumn.booked_on == date(2026, 10, 25)  # 00:30 summer time (UTC+2)
    local = camt.read(statement(entry(dt="2026-10-25T02:30:00+01:00")), "Europe/Berlin").entries[0]
    assert local.booked_on == date(2026, 10, 25)
    assert camt.read(statement(entry(dt="2026-12-31T23:59:59Z")), "UTC").entries[0].booked_on == date(2026, 12, 31)


def test_amounts_in_minor_units_never_rounded():
    assert camt.read(statement(entry(amount="12.5"))).entries[0].amount_minor == 1250
    assert camt.read(statement(entry(amount="1250", ccy="JPY"))).entries[0].amount_minor == 1250
    assert camt.read(statement(entry(amount="1.250", ccy="KWD"))).entries[0].amount_minor == 1250
    # more digits than the currency has, signs, exponents, other forms: the file is refused (review finding 7)
    for bad, ccy in (("12.505", "EUR"), ("12.5", "JPY"), ("-5.00", "EUR"), ("1e3", "EUR"), ("+5", "EUR"),
                     ("1 000.00", "EUR"), ("12,50", "EUR"), ("1234567890123456", "EUR"), ("5.00", "XXQ")):
        with pytest.raises(StatementError) as caught:
            camt.read(statement(entry(amount=bad, ccy=ccy)))
        assert caught.value.code == "statement_bad_amount", bad


def test_batch_split_into_its_transactions_and_returns():
    txs = "".join(f"<TxDtls><Refs><EndToEndId>VH1-{i}</EndToEndId></Refs><Amt Ccy=\"EUR\">{i}0.00</Amt></TxDtls>"
                  for i in (1, 2))
    st = camt.read(statement(entry(amount="30.00", txs=txs)))
    assert [(e.amount_minor, e.end_to_end_id, e.ref.split(":")[1]) for e in st.entries] == [
        (1000, "VH1-1", "A1/1"), (2000, "VH1-2", "A1/2")]
    back = camt.read(statement(entry(cd="DBIT", e2e="VH1-2", reason="AM04", amount="20.00", charges="3.00",
                                     name="Jo Muster"))).entries[0]
    assert back.returned and not back.credit and back.reason == "AM04"
    assert back.amount_minor == 2000 and back.charges_minor == 300 and back.counterparty == "Jo Muster"
    pending = camt.read(statement(entry(status="PDNG"))).entries[0]
    assert not pending.booked


def test_mt940():
    data = ("\r\n".join([
        ":20:STARTUMS", ":25:12030000/0000202051", ":28C:0", ":60F:C260714EUR1000,00",
        ":61:2607150715CR60,00NTRFNONREF//BANK-1", ":86:166?00GUTSCHRIFT?20EREF+NOTPROVIDED?21SVWZ+RF18 5390 0754 70",
        "?2234?32Ida Muster",
        ":61:2607160716DR20,00NDDTNONREF//BANK-2", ":86:109?00RUECKLASTSCHRIFT?20EREF+VH1-2?21SVWZ+AM04 Rueckgabe",
        "?32Jo Muster", ":62F:C260716EUR1040,00", "-"]) + "\r\n").encode("cp1252")
    st = camt.read(data)
    assert st.format == "mt940" and st.currency == "EUR" and len(st.entries) == 2
    credit, back = st.entries
    assert credit.credit and credit.amount_minor == 6000 and credit.counterparty == "Ida Muster"
    assert "RF18 5390 0754 7034" in credit.remittance and credit.booked_on == date(2026, 7, 15)
    assert imports.references_in(credit.remittance) == ["RF18539007547034"]
    assert back.returned and back.end_to_end_id == "VH1-2" and back.reason == "AM04"


def test_references_in_text():
    assert imports.references_in("Beitrag rf18 5390 0754 7034 Danke") == ["RF18539007547034"]
    assert imports.references_in("RF18539007547034ABC") == ["RF18539007547034"]
    assert imports.references_in("RF19539007547034") == []  # wrong check digits
    from app import qrpay

    rf = qrpay.item_reference(7, 42)
    assert imports.item_of_reference(rf) == (7, 42)
    qrr = qrpay.item_reference(7, 42, True, "123456")
    assert imports.item_of_reference(qrr) == (7, 42)
    assert imports.references_in(f"Zahlung {qrpay.grouped_reference(qrr)}") == [qrr]


# --- the import over HTTP --------------------------------------------------------------------------------------------

def upload(admin, data: bytes, name="auszug.xml"):
    r = admin.post(f"{API}/payments/imports", json={"file_name": name, "data": base64.b64encode(data).decode()})
    assert r.status_code == 200, r.text
    assert worker.wait(20)
    return admin.get(f"{API}/payments/imports/{r.json()['id']}").json()


def test_import_matches_books_once_and_refuses_other_currencies(admin):
    run, mum, kid, single, ida = club_with_run(admin)
    c = by_payer(admin)
    ida_c, jo_c = c["Ida Muster"], c["Jo Muster"]
    with db.session() as s:
        message_id = s.get(FeeRun, run["id"]).message_id
    data = statement(
        entry(amount="25.00", ref="R1", creditor_ref=ida_c["reference"]),  # part payment by reference
        entry(amount="150.00", ref="R2", name="Eva Muster", pmtinf=f"{message_id}-RCUR", text="SEPA collection"),
        entry(cd="DBIT", amount="60.00", ref="R3", e2e=f"VH{run['id']}-{jo_c['item_id']}", reason="AM04",
              charges="3.00", name="Jo Muster"),
        entry(amount="35.00", ref="R4", name="Muster, Ida", text=f"Rest {ida_c['reference']}"),  # ref in text
        entry(amount="12.00", ref="R5", name="Unbekannt", text="Spende"),
        entry(amount="10.00", ccy="CHF", ref="R6", creditor_ref=ida_c["reference"]),
        entry(cd="DBIT", amount="100.00", ref="R7", name="Hallenverwaltung", text="Miete"),
        entry(amount="25.00", ref="R1", creditor_ref=ida_c["reference"]),  # the same booking again
    )
    admin.patch(f"{API}/payments/settings", json={"return_bank_fee_cents": 250})
    admin.patch(f"{API}/members/{single['id']}/fee", json={"fee_clause": True})
    got = upload(admin, data)
    assert got["status"] == "ready" and got["format"] == "camt.053.001.08" and got["entries"] == 8
    # the bank's charge (3.00) is above the fee of the settings (2.50): shown, not ticked (review finding 5)
    assert got["rows"][2]["charges_high"] and not got["rows"][2]["suggested"]
    admin.patch(f"{API}/payments/settings", json={"return_bank_fee_cents": 300})
    got = admin.get(f"{API}/payments/imports/{got['id']}").json()
    rows = got["rows"]
    assert rows[0]["match_item_id"] == ida_c["item_id"] and rows[0]["match_how"] == "reference"
    assert rows[0]["suggested"]
    assert rows[1]["kind"] == "collection" and rows[1]["match_run_id"] == run["id"] and rows[1]["suggested"]
    assert rows[2]["kind"] == "return" and rows[2]["match_item_id"] == jo_c["item_id"]
    assert rows[2]["charges_cents"] == 300
    assert rows[3]["match_how"] == "reference" and rows[3]["match_item_id"] == ida_c["item_id"]
    assert rows[4]["match_item_id"] is None and not rows[4]["suggested"]
    assert rows[5]["problem"] == "currency" and not rows[5]["suggested"]
    assert rows[6]["kind"] == "debit" and not rows[6]["suggested"]
    assert rows[7]["problem"] == "twice"
    # nothing booked before the confirmation
    assert by_payer(admin)["Ida Muster"]["state"] == "open"
    want = [{"id": r["id"], "item_id": r["match_item_id"], "run_id": r["match_run_id"]} for r in rows if r["suggested"]]
    want.append({"id": rows[5]["id"], "item_id": ida_c["item_id"]})  # the francs: refused
    booked = admin.post(f"{API}/payments/imports/{got['id']}/book", json={"rows": want}).json()
    results = {r["entry_id"]: r for r in booked["results"]}
    assert results[rows[5]["id"]]["code"] == "statement_currency"
    assert all(results[r["id"]]["ok"] for r in rows if r["suggested"])
    c = by_payer(admin)
    assert c["Ida Muster"]["state"] == "paid" and c["Ida Muster"]["paid_cents"] == 6000
    assert c["Eva Muster"]["state"] == "paid"  # confirmed by the collection, no longer "expected"
    assert c["Jo Muster"]["state"] == "returned"
    fee = admin.get(f"{API}/payments/further").json()["items"]
    assert [(f["amount_cents"], f["note"]) for f in fee] == [(300, "AM04")]  # the bank's charges of the statement
    entries = admin.get(f"{API}/payments/claims/{c['Ida Muster']['item_id']}").json()["entries"]
    assert all(e["imported"] for e in entries) and entries[0]["counterparty"] == "Ida Muster"
    # the same statement again books nothing twice
    again = upload(admin, data)
    assert {r["problem"] for r in again["rows"][:4]} == {"booked_before"}
    retry = admin.post(f"{API}/payments/imports/{again['id']}/book",
                       json={"rows": [{"id": again["rows"][0]["id"], "item_id": ida_c["item_id"]}]}).json()
    assert retry["results"][0]["code"] == "payment_booked_before"
    assert by_payer(admin)["Ida Muster"]["paid_cents"] == 6000
    # the statement's file is gone once read; the list shows both
    listed = admin.get(f"{API}/payments/imports").json()["items"]
    assert [x["booked"] for x in listed] == [0, 4] and listed[1]["account"].startswith("DE02")
    from app.models import StoredFile

    with db.session() as s:
        assert s.scalar(select(StoredFile).where(StoredFile.owner.like("payment_import:%"))) is None
    assert admin.delete(f"{API}/payments/imports/{again['id']}").status_code == 200
    assert by_payer(admin)["Ida Muster"]["paid_cents"] == 6000  # bookings stay


def test_heuristic_suggestion_by_name_and_amount_is_not_preselected(admin):
    run, *_ = club_with_run(admin)
    got = upload(admin, statement(entry(amount="60.00", ref="N1", name="Herr Ida MUSTER", text="Beitrag 2026")))
    row = got["rows"][0]
    assert row["match_how"] == "name_amount" and not row["suggested"]
    assert row["match_label"].startswith("Ida Muster")
    german = admin.get(f"{API}/payments/imports/{got['id']}", headers={"Accept-Language": "de"}).json()
    assert re.search(r"\d\d\.\d\d\.\d{4} – \d\d\.\d\d\.\d{4}$", german["rows"][0]["match_label"])


def test_a_collection_arriving_after_the_debits_count_as_collected(admin):
    run, *_ = club_with_run(admin)
    collected()
    with db.session() as s:
        message_id = s.get(FeeRun, run["id"]).message_id
    total = sum(c["paid_cents"] for c in by_payer(admin).values())
    euros = f"{total // 100}.{total % 100:02d}"
    got = upload(admin, statement(entry(amount=euros, ref="C1", pmtinf=f"{message_id}-RCUR", text="SEPA collection"),
                                  entry(amount=euros, ref="C2", e2e="", day=WHEN, text="SEPA collection")))
    assert [(r["problem"], r["suggested"]) for r in got["rows"]] == [("collected_before", False)] * 2
    booked = admin.post(f"{API}/payments/imports/{got['id']}/book",
                        json={"rows": [{"id": got["rows"][0]["id"], "run_id": run["id"]}]}).json()
    assert booked["results"][0]["code"] == "statement_collected_before"


def test_a_return_after_the_debit_was_assumed_collected(admin):
    run, *_ = club_with_run(admin)
    collected()
    jo = by_payer(admin)["Jo Muster"]
    got = upload(admin, statement(entry(cd="DBIT", e2e=f"VH{run['id']}-{jo['item_id']}", reason="MD06",
                                        name="Jo Muster", ref="Z1")))
    admin.post(f"{API}/payments/imports/{got['id']}/book",
               json={"rows": [{"id": got["rows"][0]["id"], "item_id": jo["item_id"]}]})
    jo = by_payer(admin)["Jo Muster"]
    assert jo["state"] == "returned" and jo["return_reason"] == "MD06"
    assert admin.get(f"{API}/payments/further").json()["items"] == []  # MD06: no fee


def test_bad_and_large_files(admin, monkeypatch):
    club_with_run(admin)
    bad = upload(admin, b"<Document")
    assert bad["status"] == "failed" and bad["error"]
    xxe = upload(admin, statement(entry(), prolog='<!DOCTYPE x [<!ENTITY e SYSTEM "file:///etc/passwd">]>'))
    assert xxe["status"] == "failed" and "DTD" in xxe["error"]
    huge = base64.b64encode(b" " * (imports.MAX_BYTES + 1)).decode()
    r = admin.post(f"{API}/payments/imports", json={"file_name": "big.xml", "data": huge})
    assert r.status_code in (413, 422)
    monkeypatch.setattr(camt, "MAX_ENTRIES", 3)
    many = upload(admin, statement(*[entry(ref=f"M{i}") for i in range(4)]))
    assert many["status"] == "failed" and "3" in many["error"]
    assert admin.post(f"{API}/payments/imports", json={"data": "not base64!"}).json()["code"] == \
        "statement_bad_file"


def test_many_bookings_are_read_in_the_background(admin):
    club_with_run(admin)
    got = upload(admin, statement(*[entry(ref=f"B{i}", amount="1.00", name=f"Person {i}") for i in range(1200)]))
    assert got["status"] == "ready" and got["entries"] == 1200 and len(got["rows"]) == 1200
    job = admin.get(f"{API}/jobs/{got['job_id']}").json()
    assert job["status"] == "done" and job["done"] == 1200 and job["total"] == 1200


def test_sample_statement_only_in_a_demo_or_sample_club(admin):
    club_with_run(admin)
    assert admin.get(f"{API}/payments/imports/sample").status_code == 404


def test_collection_matched_by_amount_near_its_date(admin):
    run, *_ = club_with_run(admin)
    got = upload(admin, statement(entry(amount="150.00", ref="C1", name="Sammler", text="SAMMLER", day=WHEN)))
    row = got["rows"][0]
    assert row["match_run_id"] == run["id"] and row["match_how"] == "file_amount" and not row["suggested"]
