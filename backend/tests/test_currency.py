"""One currency per club; SEPA only in euros and only when switched on; payment methods; account details that are no
IBAN; claims files and payment requests (PDF, e-mail) with EPC QR code or Swiss QR-bill."""

import base64
import csv
import io
import json
from datetime import timedelta

import pytest
from openpyxl import load_workbook
from sqlalchemy import select

from app import db, demo, outbox, payrequests, pdfs, qrpay, worker
from app import settings as club_settings
from app.models import AuditLog, FeeItem, FeeRun, Member

from .test_feeruns import CREDITOR, IBAN, SIGNED, TODAY, WHEN, setup_club
from .test_portal import SIG, texts, token_of
from .test_roles import _account

CH_IBAN = "CH9300762011623852957"
CH_QR_IBAN = "CH4431999123000889012"
CH_CLUB = {"creditor_name": "FC Beispiel Zürich", "creditor_iban": CH_IBAN, "creditor_street": "Musterstrasse 12",
           "creditor_postcode": "8000", "creditor_city": "Zürich", "creditor_country": "CH"}
US_ACCOUNT = "Account 123456789, routing 021000021"


def currency(admin, code):
    return admin.put("/api/v1/club/currency", json={"currency": code})


def chf_club(admin):
    """A Swiss club: francs, its account, a base fee of CHF 120 per half year, three members."""
    assert currency(admin, "CHF").json()["sepa"] is False
    assert admin.patch("/api/v1/fees/settings", json=CH_CLUB).status_code == 200
    admin.post("/api/v1/fees/rates", json={"amount_cents": 12000, "valid_from": "2020-01-01"})

    def m(first, **kw):
        r = admin.post("/api/v1/members", json={"first_name": first, "last_name": "Muster", "joined_on": "2020-01-01",
                                                "street": "Bahnhofweg 3", "postcode": "3000", "city": "Bern",
                                                "country": "CH", **kw})
        assert r.status_code == 200, r.text
        return r.json()

    return m("Anna", email="anna@example.org", language="de"), m("Ben", iban=CH_IBAN, account_holder="Ben Muster"), \
        m("Cleo", email="cleo@example.org", account_details=US_ACCOUNT, account_holder="Cleo Muster")


def print_all(admin, run_id):
    """All payment requests as one PDF: a background job, then the file once."""
    job = admin.post(f"/api/v1/fees/runs/{run_id}/requests/print")
    assert job.status_code == 200, job.text
    assert worker.wait(20)
    target = job.json()["target_id"]
    assert admin.get(f"/api/v1/jobs/{job.json()['id']}").json()["status"] == "done"
    r = admin.get(f"/api/v1/fees/request-files/{target}")
    assert r.status_code == 200 and r.headers["content-type"] == "application/pdf"
    assert admin.get(f"/api/v1/fees/request-files/{target}").status_code == 404  # fetched once
    return r.content


def final_run(admin, **finalize):
    run = admin.post("/api/v1/fees/runs", json={"period_start": "2026-01-01"}).json()
    r = admin.post(f"/api/v1/fees/runs/{run['id']}/finalize", json=finalize)
    assert r.status_code == 200, r.text
    return r.json()


# --- the currency ----------------------------------------------------------------------------------------------------

def test_default_is_euro_and_public(client, admin):
    look = client.get("/api/v1/public/club/look").json()
    assert (look["currency"], look["minor_units"], look["sepa"]) == ("EUR", 2, True)
    s = admin.get("/api/v1/fees/settings").json()
    assert s["currency"] == "EUR" and s["sepa"] and s["direct_debit"] and s["can_change_currency"]


def test_currency_codes_checked(admin):
    assert currency(admin, "XYZ").json()["code"] == "unknown_currency"
    assert currency(admin, "EURO").status_code == 422
    assert currency(admin, "chf").json()["currency"] == "CHF"  # upper case
    look = admin.get("/api/v1/public/club/look").json()
    assert look["currency"] == "CHF" and look["sepa"] is False


def test_changing_keeps_amounts_and_converts_digits(admin):
    rate = admin.post("/api/v1/fees/rates", json={"amount_cents": 6050, "valid_from": "2020-01-01"}).json()
    out = currency(admin, "JPY").json()
    assert out["minor_units"] == 0 and out["converted_rates"] == 1
    assert admin.get("/api/v1/fees/rates").json()["items"][0]["amount_cents"] == 61  # 60.50 -> ¥61 (half up)
    currency(admin, "KWD")
    assert admin.get("/api/v1/fees/rates").json()["items"][0]["amount_cents"] == 61000  # ¥61 -> KWD 61.000
    assert currency(admin, "EUR").json()["converted_rates"] == 1
    assert admin.get("/api/v1/fees/rates").json()["items"][0]["id"] == rate["id"]
    assert admin.get("/api/v1/fees/rates").json()["items"][0]["amount_cents"] == 6100


def test_change_with_drafts_only_recomputes_them_and_final_runs_lock_it(admin):
    setup_club(admin)
    draft = admin.post("/api/v1/fees/runs", json={"period_start": "2026-01-01"}).json()
    assert draft["currency"] == "EUR" and any(not i["problem"] for i in draft["items"])
    assert currency(admin, "CHF").status_code == 200
    again = admin.get(f"/api/v1/fees/runs/{draft['id']}").json()
    assert again["currency"] == "CHF" and all(i["problem"] in ("transfer", "no_payer") for i in again["items"])
    assert again["total_cents"] == draft["total_cents"]  # same digits: same numbers
    final = admin.post(f"/api/v1/fees/runs/{draft['id']}/finalize", json={}).json()
    assert final["status"] == "final" and not final["has_file"]
    r = currency(admin, "EUR")
    assert r.status_code == 409 and r.json()["code"] == "currency_locked"
    assert admin.get("/api/v1/fees/settings").json()["can_change_currency"] is False
    assert currency(admin, "CHF").status_code == 200  # the same currency again is no change
    admin.post(f"/api/v1/fees/runs/{draft['id']}/cancel", json={"reason": "test"})
    assert currency(admin, "EUR").json()["code"] == "currency_locked"  # a cancelled run was final once


def test_only_the_board_changes_the_currency(admin):
    _, treasurer = _account(admin, "kasse", ["treasurer"])
    assert currency(treasurer, "CHF").status_code == 403
    assert treasurer.patch("/api/v1/fees/settings", json={"payment_days": 30}).status_code == 200


# --- SEPA only in euros, and only when switched on -------------------------------------------------------------------

def test_direct_debit_needs_the_euro(admin):
    currency(admin, "GBP")
    s = admin.get("/api/v1/fees/settings").json()
    assert s["direct_debit"] is False and s["sepa"] is False
    r = admin.patch("/api/v1/fees/settings", json={"direct_debit": True})
    assert r.status_code == 409 and r.json()["code"] == "sepa_needs_euro"
    currency(admin, "EUR")  # back to the euro: direct debit stays off until switched on
    assert admin.get("/api/v1/fees/settings").json()["sepa"] is False
    assert admin.patch("/api/v1/fees/settings", json={"direct_debit": True}).json()["sepa"] is True


@pytest.mark.parametrize("way", ["chf", "euro_without_debit"])
def test_sepa_is_refused_end_to_end_without_direct_debit(admin, way):
    eva, kid, jo, ida = setup_club(admin)  # mandates of Eva and Jo, made while direct debit was on
    if way == "chf":
        currency(admin, "CHF")
    else:
        admin.patch("/api/v1/fees/settings", json={"direct_debit": False})
    assert admin.get("/api/v1/public/club/look").json()["sepa"] is False
    # no new mandate, no SEPA payment method
    r = admin.patch(f"/api/v1/members/{ida['id']}", json={"mandate_signed_on": SIGNED})
    assert r.status_code == 409 and r.json()["code"] == "sepa_off"
    r = admin.patch(f"/api/v1/members/{ida['id']}/fee", json={"payment_method": "sepa"})
    assert r.json()["code"] == "sepa_off"
    assert admin.get(f"/api/v1/members/{eva['id']}/fee").json()["payment_method"] == "transfer"
    # a new IBAN gets no mandate reference
    new = admin.post("/api/v1/members", json={"first_name": "Neu", "last_name": "X", "joined_on": "2020-01-01",
                                              "iban": IBAN, "account_holder": "Neu X"}).json()
    assert new["mandate_ref"] is None
    # the run: everybody pays by transfer, no file, no collection date needed
    run = admin.post("/api/v1/fees/runs", json={"period_start": "2026-01-01"}).json()
    assert {i["problem"] for i in run["items"]} == {"transfer"} and run["collectable_cents"] == 0
    assert run["transfer"] == len(run["items"]) and run["transfer_cents"] == run["total_cents"]
    final = admin.post(f"/api/v1/fees/runs/{run['id']}/finalize", json={"collection_date": WHEN}).json()
    assert final["status"] == "final" and not final["has_file"] and final["collection_date"] is None
    assert final["due_on"] == (TODAY + timedelta(days=14)).isoformat() and final["requests"] == len(run["items"])
    assert admin.get(f"/api/v1/fees/runs/{run['id']}/file").status_code == 404
    # the sign-up asks for no mandate
    made = admin.post("/api/v1/portal/links", json={}).json()
    page = admin.post("/api/v1/public/join/page", json={"token": token_of(made)}).json()
    assert page["mandate"] is None and page["payment"] is not None and page["sepa"] is False


def test_direct_debit_switched_off_after_the_draft(admin):
    setup_club(admin)
    run = admin.post("/api/v1/fees/runs", json={"period_start": "2026-01-01"}).json()
    admin.patch("/api/v1/fees/settings", json={"direct_debit": False})
    r = admin.post(f"/api/v1/fees/runs/{run['id']}/finalize", json={"collection_date": WHEN})
    assert r.status_code == 409 and r.json()["code"] == "run_changed"


def test_payment_methods_in_a_euro_club(admin):
    eva, kid, jo, ida = setup_club(admin)
    admin.patch(f"/api/v1/members/{jo['id']}/fee", json={"payment_method": "transfer"})
    fee = admin.get(f"/api/v1/members/{jo['id']}/fee").json()
    assert fee["payment_method"] == "transfer" and fee["payment_method_set"]
    assert admin.get(f"/api/v1/members/{eva['id']}/fee").json() | {} == admin.get(
        f"/api/v1/members/{eva['id']}/fee").json()
    eva_fee = admin.get(f"/api/v1/members/{eva['id']}/fee").json()
    assert eva_fee["payment_method"] == "sepa" and not eva_fee["payment_method_set"]
    admin.patch(f"/api/v1/members/{eva['id']}/fee", json={"payment_method": None})  # back to the club's way
    run = admin.post("/api/v1/fees/runs", json={"period_start": "2026-01-01"}).json()
    problems = {i["payer_name"]: i["problem"] for i in run["items"]}
    assert problems == {"Eva Muster": "", "Jo Muster": "transfer", "Ida Muster": "no_mandate"}
    assert run["problems"] == 1 and run["transfer"] == 1
    final = admin.post(f"/api/v1/fees/runs/{run['id']}/finalize", json={"collection_date": WHEN}).json()
    assert final["has_file"] and final["file_count"] == 1
    assert final["requests"] == 2  # Jo (transfer) and Ida (no mandate) are asked to pay
    assert final["due_on"] is not None
    past = admin.post("/api/v1/fees/runs", json={"period_start": "2025-01-01"}).json()
    r = admin.post(f"/api/v1/fees/runs/{past['id']}/finalize",
                   json={"collection_date": WHEN, "due_on": (TODAY - timedelta(days=1)).isoformat()})
    assert r.json()["code"] == "due_date_past"


def test_admission_fees_of_payment_requests_count_as_charged(admin):
    setup_club(admin)
    admin.patch("/api/v1/fees/settings", json={"admission_from": "2020-01-01"})
    admin.post("/api/v1/fees/rates", json={"kind": "admission", "amount_cents": 2000, "valid_from": "2020-01-01"})
    run = admin.post("/api/v1/fees/runs", json={"period_start": "2026-01-01"}).json()
    ida = next(i for i in run["items"] if i["payer_name"] == "Ida Muster")
    assert ida["problem"] == "no_mandate" and any(x["kind"] == "admission" for x in ida["lines"])
    admin.post(f"/api/v1/fees/runs/{run['id']}/finalize", json={"collection_date": WHEN})
    assert admin.get("/api/v1/fees/admissions", params={"open": True}).json()["items"] == []


# --- account details that are no IBAN --------------------------------------------------------------------------------

def test_account_details_encrypted_masked_and_exclusive(admin):
    currency(admin, "USD")
    m = admin.post("/api/v1/members", json={"first_name": "Cleo", "last_name": "Muster", "joined_on": "2020-01-01",
                                            "account_holder": "Cleo Muster",
                                            "account_details": f"  {US_ACCOUNT}\n"}).json()
    assert m["has_account_details"] and m["account_masked"] == "•••• 0021" and not m["has_iban"]
    with db.session() as s:
        row = s.get(Member, m["id"])
        assert "123456789" not in row.account_enc and row.account_enc
    rows = admin.get("/api/v1/members", params={"status": "all"}).json()["items"]
    assert next(r for r in rows if r["id"] == m["id"])["iban_masked"] == "•••• 0021"
    bank = admin.get(f"/api/v1/members/{m['id']}/bank").json()
    assert bank["account_details"] == US_ACCOUNT and bank["iban"] == ""  # one line, trimmed
    with db.session() as s:
        audit = s.scalars(select(AuditLog).where(AuditLog.command == "member_bank_get")).all()
        assert audit and all("0021" not in (a.detail or "") for a in audit)
    r = admin.patch(f"/api/v1/members/{m['id']}", json={"iban": IBAN, "account_details": "x"})
    assert r.json()["code"] == "account_both"
    # an IBAN of any country replaces the details (no SEPA: no country list)
    us = admin.patch(f"/api/v1/members/{m['id']}", json={"iban": "BR1500000000000010932840814P2"}).json()
    assert us["has_iban"] and not us["has_account_details"] and us["account_masked"] == ""
    back = admin.patch(f"/api/v1/members/{m['id']}", json={"account_details": US_ACCOUNT}).json()
    assert back["has_account_details"] and not back["has_iban"]
    gone = admin.patch(f"/api/v1/members/{m['id']}", json={"account_details": None}).json()
    assert not gone["has_account_details"] and gone["account_masked"] == ""
    long = admin.patch(f"/api/v1/members/{m['id']}", json={"account_details": "x" * 201})
    assert long.status_code == 422


def test_sepa_clubs_still_refuse_iban_outside_sepa(admin):
    r = admin.post("/api/v1/members", json={"first_name": "A", "last_name": "B", "joined_on": "2020-01-01",
                                            "iban": "BR1500000000000010932840814P2", "account_holder": "A B"})
    assert r.json()["code"] == "bad_iban_country"


def test_account_details_need_the_bank_right(admin):
    currency(admin, "USD")
    m = admin.post("/api/v1/members", json={"first_name": "Cleo", "last_name": "Muster", "joined_on": "2020-01-01",
                                            "account_details": US_ACCOUNT}).json()
    _, messenger = _account(admin, "post", ["messages"])
    assert messenger.get(f"/api/v1/members/{m['id']}/bank").status_code == 403
    _, treasurer = _account(admin, "kasse", ["treasurer"])
    assert treasurer.get(f"/api/v1/members/{m['id']}/bank").json()["account_details"] == US_ACCOUNT
    r = treasurer.patch(f"/api/v1/members/{m['id']}", json={"account_details": "Account 987654321"})
    assert r.status_code == 200 and r.json()["account_masked"] == "•••• 4321"


# --- the sign-up without direct debit --------------------------------------------------------------------------------

def test_sign_up_without_direct_debit(admin):
    privacy, _ = texts(admin)
    currency(admin, "CHF")
    token = token_of(admin.post("/api/v1/portal/links", json={}).json())
    page = admin.post("/api/v1/public/join/page", json={"token": token},
                      headers={"Accept-Language": "de"}).json()
    assert "Überweisung" in page["payment"]["text"] and page["payment"]["currency"] == "CHF"
    adult = {"first_name": "Lea", "last_name": "Neu", "birth_date": "1990-05-01", "street": "Weg 1",
             "postcode": "8000", "city": "Zürich", "country": "CH", "email": "lea@example.org"}
    body = {"token": token, "person": adult, "signature": SIG, "signed_by": "Lea Neu",
            "answers": {str(privacy["id"]): True}, "account_details": US_ACCOUNT, "account_holder": "Lea Neu"}
    assert admin.post("/api/v1/public/join/submit", json=body).json()["code"] == "payment_consent_required"
    body["payment_agreed"] = True
    assert admin.post("/api/v1/public/join/submit", json={**body, "iban": CH_IBAN}).json()["code"] == "account_both"
    # no mandate, so no mandate rules: the holder needs no signature of their own
    assert admin.post("/api/v1/public/join/submit", json={**body, "mandate_agreed": True}).json() == {"ok": True}
    app_id = admin.get("/api/v1/portal/applications").json()["items"][0]["id"]
    detail = admin.get(f"/api/v1/portal/applications/{app_id}").json()
    assert detail["account_masked"] == "•••• 0021" and detail["payment_agreed"] and not detail["mandate_agreed"]
    member_id = admin.post(f"/api/v1/portal/applications/{app_id}/accept", json={}).json()["member_id"]
    member = admin.get(f"/api/v1/members/{member_id}").json()
    assert member["has_account_details"] and member["mandate_signed_on"] is None and member["mandate_ref"] is None
    docs = admin.get(f"/api/v1/members/{member_id}/documents").json()["items"]
    pdf = admin.get(f"/api/v1/members/{member_id}/documents/{docs[0]['id']}").content
    assert pdf.startswith(b"%PDF")


def test_sign_up_with_a_foreign_iban_without_direct_debit(admin):
    texts(admin)
    currency(admin, "USD")
    token = token_of(admin.post("/api/v1/portal/links", json={}).json())
    adult = {"first_name": "Lea", "last_name": "Neu", "birth_date": "1990-05-01", "street": "1 Main St",
             "postcode": "10001", "city": "New York", "country": "US"}
    page = admin.post("/api/v1/public/join/page", json={"token": token}).json()
    answers = {str(t["id"]): True for t in page["texts"]}
    body = {"token": token, "person": adult, "signature": SIG, "signed_by": "Lea Neu", "answers": answers,
            "payment_agreed": True, "iban": "BR1500000000000010932840814P2", "account_holder": "Other Person"}
    assert admin.post("/api/v1/public/join/submit", json=body).json() == {"ok": True}


# --- claims and payment requests -------------------------------------------------------------------------------------

def test_claims_file_csv_and_xlsx_defused(admin):
    a, b, c = chf_club(admin)
    admin.patch(f"/api/v1/members/{a['id']}", json={"first_name": "=HYPERLINK(\"http://x\")"})
    draft = admin.post("/api/v1/fees/runs", json={"period_start": "2026-01-01"}).json()
    r = admin.get(f"/api/v1/fees/runs/{draft['id']}/claims", params={"format": "csv"},
                  headers={"Accept-Language": "de"})
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/csv")
    rows = list(csv.reader(io.StringIO(r.content.decode("utf-8-sig")), delimiter=";"))
    assert rows[0][:4] == ["Lauf", "Zeitraum", "Mitgliedsnr.", "Zahler"]
    evil = next(x for x in rows[1:] if "HYPERLINK" in x[3])
    assert evil[3].startswith("'=") and evil[5].startswith("'=")  # payer and "for" defused
    assert evil[6] == "120,00" and evil[7] == "CHF" and evil[8] == "Überweisung" and evil[9] == "Entwurf"
    assert evil[10] == ""  # a draft has no reference yet
    final = admin.post(f"/api/v1/fees/runs/{draft['id']}/finalize", json={}).json()
    x = admin.get(f"/api/v1/fees/runs/{final['id']}/claims", params={"format": "xlsx"})
    assert x.headers["content-type"].startswith("application/vnd.openxmlformats")
    sheet = load_workbook(io.BytesIO(x.content)).active
    values = list(sheet.iter_rows(values_only=True))
    assert values[0][3] == "Payer"
    row = next(v for v in values[1:] if "HYPERLINK" in v[3])
    cell = next(c for c in next(sheet.iter_rows(min_row=values.index(row) + 1, max_row=values.index(row) + 1))
                if c.column == 4)
    assert cell.data_type == "s" and row[6] == 120.0 and row[7] == "CHF"
    assert qrpay.rf_valid(row[10]) and row[11] is not None  # reference and due day
    with db.session() as s:
        assert s.scalars(select(AuditLog).where(AuditLog.command == "fee_run_claims")).all()


def test_payment_requests_chf_with_swiss_qr_bill(admin):
    chf_club(admin)
    final = final_run(admin)
    assert final["requests"] == 3 and final["transfer"] == 3
    pdf = print_all(admin, final["id"])
    assert pdf.startswith(b"%PDF")
    with db.session() as s:
        run = s.get(FeeRun, final["id"])
        item = s.scalars(select(FeeItem).where(FeeItem.run_id == run.id, FeeItem.payer_name == "Anna Muster")).one()
        req = payrequests.build(s, run, item, "de")
        assert req.qr == "swiss" and req.method == "transfer" and qrpay.rf_valid(req.reference)
        lines = req.payload.split("\n")
        assert lines[3] == CH_IBAN and lines[18:20] == ["120.00", "CHF"] and lines[27] == "SCOR"
        assert lines[21] == "Anna Muster" and lines[25] == "Bern"  # the payer as debtor
        doc = payrequests.document(req)
        assert doc.swiss is not None
        text = " ".join(t for _, t in pdfs.render(doc).lines)
    assert "Zahlungsaufforderung" in text and "Empfangsschein" in text and "Zahlteil" in text
    assert "CHF\u00a0120.00" in text and "120.00" in text and qrpay.grouped_reference(req.reference) in text


def test_qr_iban_gives_qr_references(admin):
    chf_club(admin)
    admin.patch("/api/v1/fees/settings", json={"creditor_iban": CH_QR_IBAN})
    final = final_run(admin)
    with db.session() as s:
        run = s.get(FeeRun, final["id"])
        item = s.scalars(select(FeeItem).where(FeeItem.run_id == run.id)).first()
        req = payrequests.build(s, run, item, "en")
        assert qrpay.qrr_valid(req.reference) and req.payload.split("\n")[27] == "QRR"


def test_payment_requests_euro_with_epc_code(admin):
    setup_club(admin)
    admin.patch("/api/v1/fees/settings", json={"direct_debit": False, "creditor_bic": "BYLADEM1001"})
    final = final_run(admin)
    with db.session() as s:
        run = s.get(FeeRun, final["id"])
        item = s.scalars(select(FeeItem).where(FeeItem.run_id == run.id, FeeItem.payer_name == "Eva Muster")).one()
        req = payrequests.build(s, run, item, "en")
        assert req.qr == "epc"
        lines = req.payload.split("\n")
        assert lines[:7] == ["BCD", "002", "1", "SCT", "BYLADEM1001", CREDITOR["creditor_name"],
                             CREDITOR["creditor_iban"]]
        assert lines[7] == "EUR90.00" and lines[9] == req.reference
        rendered = pdfs.render(payrequests.document(req))
        text = " ".join(t for _, t in rendered.lines)
    assert "Payment request" in text and "€90.00" in text and "GiroCode" in text
    assert "Eva Muster, Ben Muster" in text  # the family fee names both


def test_payment_requests_other_currency_without_qr(admin):
    currency(admin, "USD")
    admin.patch("/api/v1/fees/settings", json={"creditor_name": "Sporting Chance Club",
                                               "account_details": US_ACCOUNT})
    admin.post("/api/v1/fees/rates", json={"amount_cents": 5000, "valid_from": "2020-01-01"})
    admin.post("/api/v1/members", json={"first_name": "Sue", "last_name": "Flay", "joined_on": "2020-01-01"})
    cash = admin.post("/api/v1/members", json={"first_name": "Paige", "last_name": "Turner",
                                               "joined_on": "2020-01-01"}).json()
    admin.patch(f"/api/v1/members/{cash['id']}/fee", json={"payment_method": "cash"})
    final = final_run(admin)
    assert final["cash"] == 1 and final["transfer"] == 1 and final["requests"] == 2
    with db.session() as s:
        run = s.get(FeeRun, final["id"])
        items = {i.payer_name: i for i in s.scalars(select(FeeItem).where(FeeItem.run_id == run.id))}
        sue = payrequests.build(s, run, items["Sue Flay"], "en")
        paige = payrequests.build(s, run, items["Paige Turner"], "en")
        assert sue.qr == "" and sue.payload == "" and paige.method == "cash" and paige.qr == ""
        sue_text = " ".join(t for _, t in pdfs.render(payrequests.document(sue)).lines)
        paige_text = " ".join(t for _, t in pdfs.render(payrequests.document(paige)).lines)
    assert "$50.00" in sue_text and "no common QR code" in sue_text and "routing 021000021" in sue_text
    assert "in cash" in paige_text and "routing" not in paige_text
    one = admin.get(f"/api/v1/fees/runs/{final['id']}/requests/{items['Sue Flay'].id}")
    assert one.status_code == 200 and one.content.startswith(b"%PDF")


def test_requests_only_for_final_runs_and_not_for_debited(admin):
    setup_club(admin)
    run = admin.post("/api/v1/fees/runs", json={"period_start": "2026-01-01"}).json()
    assert admin.post(f"/api/v1/fees/runs/{run['id']}/requests/print").json()["code"] == "requests_need_final"
    final = admin.post(f"/api/v1/fees/runs/{run['id']}/finalize", json={"collection_date": WHEN}).json()
    debited = next(i for i in final["items"] if i["end_to_end_id"])
    r = admin.get(f"/api/v1/fees/runs/{final['id']}/requests/{debited['id']}")
    assert r.status_code == 404
    _, messenger = _account(admin, "post", ["messages"])
    assert messenger.post(f"/api/v1/fees/runs/{final['id']}/requests/print").status_code == 403
    assert messenger.get(f"/api/v1/fees/runs/{final['id']}/claims").status_code == 403


class FakeSmtp:
    sent: list = []

    def __init__(self, cfg, password):
        pass

    def send_message(self, msg):
        FakeSmtp.sent.append(msg)

    def quit(self):
        pass


def test_payment_requests_by_email(admin, monkeypatch):
    FakeSmtp.sent = []
    monkeypatch.setattr(outbox, "smtp_connect", FakeSmtp)
    monkeypatch.setattr(worker, "THROTTLE_SCALE", 0.0)
    a, b, c = chf_club(admin)
    admin.patch(f"/api/v1/members/{a['id']}", json={"info_opt_out": True})  # a duty reaches them anyway
    final = final_run(admin)
    r = admin.post(f"/api/v1/fees/runs/{final['id']}/requests/send", json={})
    assert r.json()["code"] == "requests_need_messages"
    admin.patch("/api/v1/messages/settings", json={"smtp_host": "mail.example.org", "smtp_user": "verein",
                                                   "smtp_password": "pw-123456", "sender_address": "info@example.org"})
    overview = admin.get(f"/api/v1/fees/runs/{final['id']}/requests/overview").json()
    assert overview["qr"] == "swiss" and overview["email_ready"] and overview["without_email"] == 1  # Ben
    sent = admin.post(f"/api/v1/fees/runs/{final['id']}/requests/send", json={}).json()
    assert sent["emails"] == 2 and sent["without_email"] == 1
    assert worker.wait(10)
    by_to = {m["To"].addresses[0].addr_spec: m for m in FakeSmtp.sent}
    assert set(by_to) == {"anna@example.org", "cleo@example.org"}
    anna = by_to["anna@example.org"]
    assert anna["Subject"].startswith("Zahlungsaufforderung")  # in Anna's language
    body = anna.get_body(("plain",)).get_content()
    assert "CHF\u00a0120.00" in body and "CH93 0076 2011 6238 5295 7" in body and "RF" in body
    parts = {p.get_filename(): p for p in anna.iter_attachments()}
    pdf_name = next(n for n in parts if n.endswith(".pdf"))
    png_name = next(n for n in parts if n.endswith(".png"))
    assert parts[pdf_name].get_content().startswith(b"%PDF")
    assert parts[png_name].get_content_disposition() == "inline"
    assert parts[png_name].get_content().startswith(b"\x89PNG")
    # each recipient their own amount and reference
    cleo_body = by_to["cleo@example.org"].get_body(("plain",)).get_content()
    assert cleo_body != body
    again = admin.get(f"/api/v1/fees/runs/{final['id']}/requests/overview").json()
    assert sorted(x["sent"] for x in again["items"]) == [0, 1, 1]
    message = admin.get("/api/v1/messages", params={}).json()["items"][0]
    assert message["kind"] == "duty"


def test_currency_in_the_setup_file(admin):
    file = {"format": "vereinsheim-setup", "version": 1, "club": {"currency": "chf"},
            "fees": {"settings": {"account_details": US_ACCOUNT, "direct_debit": False},
                     "rates": [{"amount": "CHF 120.–", "per": "period", "valid_from": "2026-01-01"}]}}
    preview = admin.post("/api/v1/setup/preview", json={"text": json.dumps(file)}).json()
    step = next(x for x in preview["steps"] if x["path"] == "club.currency")
    assert step["action"] == "update" and step["after"] == {"currency": "CHF"}
    assert admin.get("/api/v1/public/club/look").json()["currency"] == "EUR"  # a preview changes nothing
    applied = admin.post("/api/v1/setup/apply", json={"text": json.dumps(file)}).json()
    assert applied["applied"]
    assert admin.get("/api/v1/public/club/look").json()["currency"] == "CHF"
    assert admin.get("/api/v1/fees/rates").json()["items"][0]["amount_cents"] == 12000
    assert admin.get("/api/v1/fees/settings").json()["account_details"] == US_ACCOUNT
    again = admin.post("/api/v1/setup/preview", json={"text": json.dumps(file)}).json()
    assert next(x for x in again["steps"] if x["path"] == "club.currency")["action"] == "unchanged"
    bad = {"format": "vereinsheim-setup", "version": 1, "club": {"currency": "XYZ"}}
    step = next(x for x in admin.post("/api/v1/setup/preview", json={"text": json.dumps(bad)}).json()["steps"]
                if x["path"] == "club.currency")
    assert step["action"] == "error"


def test_member_import_takes_account_details(admin):
    currency(admin, "USD")
    rows = ("Vorname;Nachname;Eintritt;IBAN;Kontoverbindung;Mandatsdatum\n"
            f"Sue;Flay;2020-01-01;;{US_ACCOUNT};\n"
            "Paige;Turner;2020-01-01;Routing 021000021 Acct 55554444;;2020-01-01\n"
            "Al;Dente;2020-01-01;BR1500000000000010932840814P2;;\n"
            f"Bo;Both;2020-01-01;{IBAN};Acct 1;\n")
    body = {"file": base64.b64encode(rows.encode()).decode()}
    p = admin.post("/api/v1/members/import/preview", json=body, headers={"Accept-Language": "en"}).json()
    fields = [c["field"] for c in p["columns"]]
    assert "account_details" in fields and "iban" in fields
    by_line = {r["line"]: r for r in p["rows"]}  # rows that are not plainly ok
    # account details, and any country's IBAN without SEPA: only the account holder is taken from the name
    assert by_line[2]["status"] == by_line[4]["status"] == "warning"
    assert any("account details" in t for t in by_line[3]["texts"])  # no IBAN: taken as account details
    assert any("Mandate data left out" in t for t in by_line[3]["texts"])
    assert by_line[5]["status"] == "problem"  # both
    assert all("55554444" not in json.dumps(x) for x in p["samples"])  # masked in the preview
    admin.post("/api/v1/members/import", json={**body, "start": 0, "count": 200, "batch": "usd-1"})
    items = admin.get("/api/v1/members", params={"status": "all"}).json()["items"]
    sue = next(m for m in items if m["first_name"] == "Sue")
    assert sue["iban_masked"] == "•••• 0021"
    paige = admin.get(f"/api/v1/members/{next(m for m in items if m['first_name'] == 'Paige')['id']}").json()
    assert paige["has_account_details"] and paige["mandate_signed_on"] is None


def test_demo_seed_of_a_swiss_club(tmp_path):
    """The demo club stays in euros; seeded in francs it runs without SEPA: payment requests with QR-bills."""
    path = tmp_path / "chf.sqlite3"
    demo.build(path, "de", kind="sample", currency="CHF")
    engine = db.make_engine(path)
    try:
        with db.session_for(engine) as s:
            assert club_settings.currency(s) == "CHF"
            run = s.scalars(select(FeeRun)).one()
            assert run.status == "final" and run.currency == "CHF" and run.file_id is None
            items = list(s.scalars(select(FeeItem).where(FeeItem.run_id == run.id)))
            assert items and {i.problem for i in items} <= {"transfer", "cash"}
            assert not s.scalars(select(Member).where(Member.mandate_signed_on.is_not(None))).all()
            transfer = next(i for i in items if i.problem == "transfer")
            req = payrequests.build(s, run, transfer, "de")
            assert req.qr == "swiss" and qrpay.rf_valid(req.reference)
            assert payrequests.document(req).swiss is not None
    finally:
        engine.dispose()
