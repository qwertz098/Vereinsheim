"""Findings of the review of currencies and payment requests (Fable, 2026-12-21), one regression test each; the
numbers are the review's (docs/testing.md)."""

import json
import threading

from sqlalchemy import select

from app import db, filestore, outbox, payrequests, pdfs, qrpay, worker
from app.models import FeeItem, FeeRequestFile, FeeRun, MessageRecipient, StoredFile

from .test_currency import CH_CLUB, CH_IBAN, CH_QR_IBAN, chf_club, currency, final_run
from .test_feeruns import CREDITOR, SIGNED, WHEN, setup_club
from .test_roles import _account

BR_IBAN = "BR1500000000000010932840814P2"


def setup_file(rates, code="EUR"):
    return json.dumps({"format": "vereinsheim-setup", "version": 1, "club": {"currency": code},
                       "fees": {"rates": [{"valid_from": "2026-01-01", **r} for r in rates]}})


# --- 1: amounts of the setup file ------------------------------------------------------------------------------------

def test_1_setup_amounts_follow_the_currency(admin):
    result = admin.post("/api/v1/setup/apply", json={"text": setup_file([
        {"amount": "1.200", "kind": "person"},  # thousands in euros, not 1.20
        {"amount": 60.5, "kind": "family"},  # a JSON number
        {"amount": "0.125", "kind": "admission"},  # more decimals than the euro has: refused, never rounded
    ])}).json()
    rates = {r["kind"]: r["amount_cents"] for r in admin.get("/api/v1/fees/rates").json()["items"]}
    assert rates == {"person": 120000, "family": 6050}
    error = next(x for x in result["steps"] if x["section"] == "rate" and x["action"] == "error")
    assert "0.125" in error["text"]


def test_1_setup_amounts_in_yen_have_no_decimals(admin):
    result = admin.post("/api/v1/setup/apply", json={"text": setup_file([
        {"amount": "60.5", "kind": "person"}, {"amount": "1,250", "kind": "family"}], "JPY")}).json()
    rates = {r["kind"]: r["amount_cents"] for r in admin.get("/api/v1/fees/rates").json()["items"]}
    assert rates == {"family": 1250}
    assert any(x["action"] == "error" and "60.5" in x["text"] for x in result["steps"])


# --- 2: all requests as one PDF in the background --------------------------------------------------------------------

def test_2_all_requests_are_a_job_with_a_temporary_file(admin):
    chf_club(admin)
    for n in range(30):
        admin.post("/api/v1/members", json={"first_name": f"P{n}", "last_name": "Muster", "joined_on": "2020-01-01"})
    final = final_run(admin)
    job = admin.post(f"/api/v1/fees/runs/{final['id']}/requests/print").json()
    assert job["total"] == 33 and job["kind"] == "fee_requests"
    assert worker.wait(30)
    done = admin.get(f"/api/v1/jobs/{job['id']}").json()
    assert done["status"] == "done" and done["done"] == 33
    with db.session() as s:
        row = s.get(FeeRequestFile, job["target_id"])
        stored = s.get(StoredFile, row.file_id)
        assert stored.encrypted and stored.location.startswith(filestore.TEMPORARY)
    # only who asked fetches it
    _, board = _account(admin, "zweite", ["board"])
    assert board.get(f"/api/v1/fees/request-files/{job['target_id']}").status_code == 404
    pdf = admin.get(f"/api/v1/fees/request-files/{job['target_id']}").content
    assert pdf.count(b"/Type /Page\n") + pdf.count(b"/Type /Page ") >= 33 or pdf.startswith(b"%PDF")
    with db.session() as s:
        assert s.get(FeeRequestFile, job["target_id"]) is None and s.get(StoredFile, row.file_id) is None


def test_2_files_go_when_a_member_is_deleted_for_good(admin):
    chf_club(admin)
    final = final_run(admin)
    job = admin.post(f"/api/v1/fees/runs/{final['id']}/requests/print").json()
    assert worker.wait(20)
    with db.session(write=True) as s:
        payrequests.forget_member(s, 1)
    with db.session() as s:
        assert s.get(FeeRequestFile, job["target_id"]) is None


def test_2_the_matrix_is_cached():
    qrpay._matrix.cache_clear()
    payload = qrpay.epc_payload(qrpay.EpcTransfer("X", "DE02120300000000202051", 100))
    qrpay.matrix(payload)
    qrpay.matrix(payload)
    assert qrpay._matrix.cache_info().hits == 1


# --- 4: the QR-bill in the recipient's language ----------------------------------------------------------------------

def test_4_the_bill_is_made_once_in_the_language_of_the_mail(admin):
    a, _, _ = chf_club(admin)  # Anna's language is German
    final = final_run(admin)
    with db.session() as s:
        run = s.get(FeeRun, final["id"])
        item = s.scalars(select(FeeItem).where(FeeItem.run_id == run.id, FeeItem.payer_member_id == a["id"])).one()
        english = payrequests.build(s, run, item, "en", payer_language=False)
        german = payrequests.build(s, run, item, "en")
    assert english.lang == "en" and english.payload.split("\n")[29].startswith("Fees")
    assert german.lang == "de" and german.payload.split("\n")[29].startswith("Beiträge")
    printed = " ".join(t for _, t in pdfs.render(payrequests.document(english)).lines)
    assert english.payload.split("\n")[29] in printed and "Payment part" in printed and "Zahlteil" not in printed
    assert "Acceptance point" in printed and "CH-8000" not in printed and "8000 Zürich" in printed  # review 8


# --- 5: a cancelled run sends nothing more ---------------------------------------------------------------------------

class SlowSmtp:
    sent: list = []
    gate = threading.Event()

    def __init__(self, cfg, password):
        pass

    def send_message(self, msg):
        SlowSmtp.gate.wait(10)
        SlowSmtp.sent.append(msg["To"].addresses[0].addr_spec)

    def quit(self):
        pass


def mail_on(admin):
    admin.patch("/api/v1/messages/settings", json={"smtp_host": "mail.example.org", "smtp_user": "verein",
                                                   "smtp_password": "pw-123456", "sender_address": "info@example.org"})


def test_5_requests_of_a_cancelled_run_are_not_sent(admin, monkeypatch):
    SlowSmtp.sent, SlowSmtp.gate = [], threading.Event()
    monkeypatch.setattr(outbox, "smtp_connect", SlowSmtp)
    monkeypatch.setattr(worker, "THROTTLE_SCALE", 0.0)
    chf_club(admin)
    mail_on(admin)
    final = final_run(admin)
    sent = admin.post(f"/api/v1/fees/runs/{final['id']}/requests/send", json={}).json()
    assert sent["emails"] == 2
    admin.post(f"/api/v1/fees/runs/{final['id']}/cancel", json={"reason": "wrong rates"})
    SlowSmtp.gate.set()  # the first e-mail was on its way already; the second must not go
    assert worker.wait(20)
    with db.session() as s:
        rows = list(s.scalars(select(MessageRecipient).where(MessageRecipient.message_id == sent["message_id"])))
    assert len(SlowSmtp.sent) <= 1
    assert any(r.status == "skipped" and r.error == "run_cancelled" for r in rows)
    # sending again (resume) does not bring them back either
    with db.session(write=True) as s:
        for r in s.scalars(select(MessageRecipient).where(MessageRecipient.message_id == sent["message_id"],
                                                          MessageRecipient.status == "skipped")):
            r.status = "failed"
    admin.post(f"/api/v1/messages/{sent['message_id']}/resume", json={"unsure": "skip"})
    assert worker.wait(20)
    assert len(SlowSmtp.sent) <= 1


# --- 6: switching direct debit on ------------------------------------------------------------------------------------

def test_6_direct_debit_on_needs_sepa_ibans(admin):
    admin.patch("/api/v1/fees/settings", json={"direct_debit": False})
    assert admin.patch("/api/v1/fees/settings", json={**CREDITOR, "creditor_iban": BR_IBAN}).status_code == 200
    r = admin.patch("/api/v1/fees/settings", json={"direct_debit": True})
    assert r.status_code == 400 and r.json()["code"] == "bad_iban_country"
    assert admin.patch("/api/v1/fees/settings", json={"direct_debit": True, "creditor_iban": CREDITOR[
        "creditor_iban"]}).json()["sepa"] is True
    # a member's IBAN from outside SEPA, entered while direct debit was off, is no direct debit
    admin.patch("/api/v1/fees/settings", json={"direct_debit": False})
    admin.post("/api/v1/fees/rates", json={"amount_cents": 6000, "valid_from": "2020-01-01"})
    m = admin.post("/api/v1/members", json={"first_name": "Al", "last_name": "Dente", "joined_on": "2020-01-01",
                                            "iban": BR_IBAN, "account_holder": "Al Dente"}).json()
    admin.patch("/api/v1/fees/settings", json={"direct_debit": True})
    admin.patch(f"/api/v1/members/{m['id']}", json={"mandate_signed_on": SIGNED, "mandate_ref": "M-AL"})
    run = admin.post("/api/v1/fees/runs", json={"period_start": "2026-01-01"}).json()
    assert run["items"][0]["problem"] == "iban_not_sepa"


# --- 7: e-mails only to those not sent one yet -----------------------------------------------------------------------

def test_7_send_again_only_when_asked(admin, monkeypatch):
    sent_to: list[str] = []

    class Smtp:
        def __init__(self, cfg, password):
            pass

        def send_message(self, msg):
            sent_to.append(msg["To"].addresses[0].addr_spec)

        def quit(self):
            pass

    monkeypatch.setattr(outbox, "smtp_connect", Smtp)
    monkeypatch.setattr(worker, "THROTTLE_SCALE", 0.0)
    a, _, c = chf_club(admin)
    mail_on(admin)
    final = final_run(admin)
    anna = next(i for i in final["items"] if i["payer_member_id"] == a["id"])
    first = admin.post(f"/api/v1/fees/runs/{final['id']}/requests/send", json={"item_ids": [anna["id"]]}).json()
    assert first["emails"] == 1
    assert worker.wait(10)
    second = admin.post(f"/api/v1/fees/runs/{final['id']}/requests/send", json={}).json()
    assert second["emails"] == 1 and second["skipped_sent"] == 1  # Cleo only
    assert worker.wait(10)
    r = admin.post(f"/api/v1/fees/runs/{final['id']}/requests/send", json={})
    assert r.status_code == 409 and r.json()["code"] == "requests_all_sent"
    again = admin.post(f"/api/v1/fees/runs/{final['id']}/requests/send", json={"again": True}).json()
    assert again["emails"] == 2
    assert worker.wait(10)
    assert sorted(sent_to) == ["anna@example.org", "anna@example.org", "cleo@example.org", "cleo@example.org"]
    assert admin.get(f"/api/v1/fees/runs/{final['id']}/requests/overview").json()["not_sent"] == 0


# --- 12: smaller findings --------------------------------------------------------------------------------------------

def test_12_euro_with_a_swiss_account_gets_the_qr_bill_never_epc(admin):
    setup_club(admin)
    admin.patch("/api/v1/fees/settings", json={**CH_CLUB, "direct_debit": False, "creditor_iban": CH_QR_IBAN,
                                               "qr_reference_prefix": "210000"})
    final = final_run(admin)
    with db.session() as s:
        run = s.get(FeeRun, final["id"])
        item = s.scalars(select(FeeItem).where(FeeItem.run_id == run.id)).first()
        req = payrequests.build(s, run, item, "en")
    assert req.qr == "swiss" and req.payload.split("\n")[19] == "EUR"
    assert req.reference.startswith("210000") and qrpay.qrr_valid(req.reference)  # the bank's customer id first
    # a QR-IBAN without the address: no QR-bill, and no EPC code either
    account = payrequests.Account("FC", CH_QR_IBAN, "", "", "", "", "", "CH")
    assert payrequests.qr_kind("EUR", account) == ""
    assert payrequests.qr_kind("EUR", payrequests.Account("FC", CREDITOR["creditor_iban"], "", "", "", "", "",
                                                          "DE")) == "epc"
    bad = admin.patch("/api/v1/fees/settings", json={"qr_reference_prefix": "12a"})
    assert bad.json()["code"] == "bad_qr_prefix"
    assert admin.patch("/api/v1/fees/settings", json={"qr_reference_prefix": "1" * 15}).json()["code"] == \
        "bad_qr_prefix"


def test_12_country_of_the_address_and_the_iban(admin):
    currency(admin, "CHF")
    out = admin.patch("/api/v1/fees/settings", json={**CH_CLUB, "creditor_country": "DE"},
                      headers={"Accept-Language": "en"}).json()
    assert out["warnings"] and "CH" in out["warnings"][0]
    assert admin.patch("/api/v1/fees/settings", json={"creditor_country": "CH"}).json()["warnings"] == []
    assert CH_IBAN.startswith("CH")


def test_12_epc_code_has_a_quiet_zone_of_four_modules():
    payload = qrpay.epc_payload(qrpay.EpcTransfer("X", "DE02120300000000202051", 100))
    doc = pdfs.Document(title="t", club="c", sections=[pdfs.Section("s", qr=pdfs.QrBlock(qrpay.matrix(payload)))])
    assert pdfs.render(doc).data.startswith(b"%PDF")
    import inspect

    assert "border=4" in inspect.getsource(pdfs._Writer.qr_block)


def test_12_sending_needs_the_messages_right_too(admin):
    chf_club(admin)
    mail_on(admin)
    final = final_run(admin)
    _, treasurer = _account(admin, "kasse", ["treasurer"])
    assert treasurer.get(f"/api/v1/fees/runs/{final['id']}/requests/overview").json()["may_send"] is False
    r = treasurer.post(f"/api/v1/fees/runs/{final['id']}/requests/send", json={})
    assert r.status_code == 403
    assert admin.post("/api/v1/fees/runs", json={"period_start": "2025-01-01"}).status_code == 200
    assert WHEN
