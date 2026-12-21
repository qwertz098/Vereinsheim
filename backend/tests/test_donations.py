"""Donations and receipts (module "donations", decisions 2026-12-21): the club's tax status and how long a notice
allows receipts (§ 63 Abs. 5 AO, to the day), money, in kind and expense waivers with their prerequisites, single and
collective receipts across the year boundary, numbering, duplicates and cancellations, nothing certified twice,
membership fees refused as donations, bank rows booked as donations, other currencies, deletion and retention. The
registry tests (rights, module off, audit, texts) cover every command as well."""

import io
import json
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest
from pypdf import PdfReader
from sqlalchemy import event, select, text
from sqlalchemy.exc import IntegrityError

from app import archive, db, pdfs, worker
from app.donations import core, forms, words
from app.donations.messages import FORM
from app.donations.models import DonDonor, DonReceipt
from app.models import AuditLog, StoredFile

from .conftest import delete_member

API = "/api/v1"
T = datetime.now(ZoneInfo("Europe/Berlin")).date()  # the club's time zone in the tests (config default)
LAST = T.year - 1


def iso(d: date) -> str:
    return d.isoformat()


def ago(days: int) -> str:
    return iso(T - timedelta(days=days))


def ok(r) -> dict:
    assert r.status_code == 200, r.text
    return r.json()


def code(r) -> str:
    assert r.status_code >= 400, r.text
    return r.json()["code"]


TAX = {"issuer_street": "Sportweg 1", "issuer_postcode": "12345", "issuer_city": "Musterstadt",
       "tax_office": "Musterstadt", "tax_number": "12/345/67890", "notice_kind": "exemption",
       "notice_date": iso(core.add_years(T, -2)), "notice_period": "2021 bis 2023",
       "purposes": "des Sports (§ 52 Abs. 2 Satz 1 Nr. 21 AO)", "signer_name": "Erika Kasse",
       "signer_role": "Kassenwartin"}


@pytest.fixture
def admin(admin):
    """The board with the module on (off by default) and the club's tax data."""
    ok(admin.patch(f"{API}/club/modules", json={"donations": True}))
    ok(admin.patch(f"{API}/donations/settings", json=TAX))
    return admin


def member(admin, first="Mia", last="Muster", **extra) -> dict:
    return ok(admin.post(f"{API}/members", json={"first_name": first, "last_name": last, "joined_on": "2015-01-01",
                                                  "street": "Lindenweg 3", "postcode": "12345", "city": "Musterstadt",
                                                  **extra}))


def give(admin, member_id=None, amount=5000, when=None, kind="money", **extra):
    body = {"kind": kind, "amount": amount, "received_on": when or ago(5), **extra}
    if member_id is not None:
        body["member_id"] = member_id
    return admin.post(f"{API}/donations", json=body)


def issue(admin, **body):
    return admin.post(f"{API}/donations/receipts", json=body)


def pdf_text(data: bytes) -> list[str]:
    return [p.extract_text() or "" for p in PdfReader(io.BytesIO(data)).pages]


def stored_pdf(admin, receipt_id: int) -> bytes:
    r = admin.get(f"{API}/donations/receipts/{receipt_id}/file")
    assert r.status_code == 200, r.text
    return r.content


def flat(texts: list[str]) -> str:
    return " ".join(" ".join(texts).split())


# --- pure rules ------------------------------------------------------------------------------------------------------

def test_amounts_in_german_words():
    assert words.number(1) == "eins" and words.number(21) == "einundzwanzig" and words.number(100) == "einhundert"
    assert words.number(1250) == "eintausendzweihundertfünfzig"
    assert words.number(1_200_000) == "eine Million zweihunderttausend"
    assert words.number(3_000_017) == "drei Millionen siebzehn"
    assert words.euros(15000) == "einhundertfünfzig Euro"
    assert words.euros(1250) == "zwölf Euro und fünfzig Cent"
    assert words.euros(101) == "ein Euro und ein Cent"


def test_notice_allows_receipts_five_or_three_years_to_the_day():
    cfg = core.DonationSettings(notice_kind="exemption", notice_date="2021-03-15")
    assert core.valid_until(cfg) == date(2026, 3, 15)
    cfg.notice_kind = "60a"
    assert core.valid_until(cfg) == date(2024, 3, 15)
    assert core.add_years(date(2024, 2, 29), 5) == date(2029, 2, 28)


# --- the club's tax status -------------------------------------------------------------------------------------------

def test_settings_report_what_is_missing_and_until_when(client):
    c = client
    assert c.post("/api/v1/auth/login", json={"login": "anna", "password": "correct horse battery"}).status_code == 200
    c.headers["X-Vereinsheim"] = "1"
    ok(c.patch(f"{API}/club/modules", json={"donations": True}))
    s = ok(c.get(f"{API}/donations/settings"))
    assert not s["can_issue"] and {"tax_office", "tax_number", "notice_date", "purposes", "issuer_address",
                                   "notice_period"} <= set(s["missing"])
    m = member(c)
    d = ok(give(c, m["id"]))
    assert code(issue(c, donation_id=d["id"])) == "don_settings_incomplete"
    assert code(c.patch(f"{API}/donations/settings", json={"notice_date": iso(T + timedelta(days=1))})) == \
        "don_notice_future"
    s = ok(c.patch(f"{API}/donations/settings", json=TAX))
    assert s["can_issue"] and s["valid_until"] == iso(core.add_years(T, 3)) and not s["warn"]
    assert s["issuer_name_shown"]  # the club's name when none is given


def test_receipt_only_while_the_notice_allows_it(admin):
    m = member(admin)
    d1, d2 = ok(give(admin, m["id"], when=ago(30))), ok(give(admin, m["id"], when=ago(20)))
    # an exemption notice exactly five years old still allows receipts today; one day older does not
    ok(admin.patch(f"{API}/donations/settings", json={"notice_date": iso(core.add_years(T, -5))}))
    ok(issue(admin, donation_id=d1["id"]))
    ok(admin.patch(f"{API}/donations/settings", json={"notice_date": iso(core.add_years(T, -5) - timedelta(days=1))}))
    s = ok(admin.get(f"{API}/donations/settings"))
    assert not s["can_issue"] and s["warn"] and s["days_left"] == -1
    r = issue(admin, donation_id=d2["id"])
    assert code(r) == "don_notice_expired" and "(§ 63 Abs. 5 AO)" in r.json()["detail"]
    # issued on a day when the notice still held (yesterday) it is fine; never in the future, never before the gift
    ok(issue(admin, donation_id=d2["id"], issued_on=ago(1)))
    d3 = ok(give(admin, m["id"], when=ago(3)))
    assert code(issue(admin, donation_id=d3["id"], issued_on=ago(4))) == "don_issue_before_donation"
    ok(admin.patch(f"{API}/donations/settings", json={"notice_date": ago(10)}))
    assert code(issue(admin, donation_id=d3["id"], issued_on=iso(T + timedelta(days=1)))) == "don_issue_future"
    # a § 60a AO notice: three years
    ok(admin.patch(f"{API}/donations/settings", json={"notice_kind": "60a",
                                                        "purposes_60a": "den Sport (§ 52 Abs. 2 Satz 1 Nr. 21 AO)",
                                                        "notice_date": iso(core.add_years(T, -3) - timedelta(days=1))}))
    assert code(issue(admin, donation_id=d3["id"])) == "don_notice_expired"
    ok(admin.patch(f"{API}/donations/settings", json={"notice_date": iso(core.add_years(T, -3))}))
    rec = ok(issue(admin, donation_id=d3["id"]))
    text_ = flat(pdf_text(stored_pdf(admin, rec["id"])))
    assert "nach § 60a AO gesondert festgestellt" in text_ and "Freistellungsbescheid bzw." not in text_


def test_other_currencies_get_no_german_receipts(admin):
    m = member(admin)
    r = admin.put(f"{API}/club/currency", json={"currency": "CHF"})
    assert r.status_code == 200, r.text
    d = ok(give(admin, m["id"]))
    assert d["currency"] == "CHF" and not d["small"]
    assert code(issue(admin, donation_id=d["id"])) == "don_currency"
    s = ok(admin.get(f"{API}/donations/settings"))
    assert not s["euro"] and not s["can_issue"]
    # once donations are recorded the currency stays
    assert code(admin.put(f"{API}/club/currency", json={"currency": "EUR"})) == "don_currency_locked"


# --- donations -------------------------------------------------------------------------------------------------------

def test_in_kind_donation_needs_description_and_origin_and_ticks_its_documents(admin):
    sponsor = ok(admin.post(f"{API}/donations/donors", json={"name": "Autohaus Muster GmbH", "street": "Ring 7",
                                                             "postcode": "12345", "city": "Musterstadt"}))
    assert code(give(admin, kind="in_kind", donor_id=sponsor["id"], amount=45000)) == "don_in_kind_fields"
    assert code(give(admin, kind="in_kind", donor_id=sponsor["id"], amount=45000, description="Trikots")) == \
        "don_in_kind_fields"
    d = ok(give(admin, kind="in_kind", donor_id=sponsor["id"], amount=45000, origin="business",
                description="15 Trikots, neu, Kaufpreis 450,00 € laut Rechnung", valuation="Rechnung",
                valuation_documents=True, way="cash"))
    assert d["way"] == "" and d["valuation_documents"] and not d["small"]
    # in kind never goes into a collective receipt
    assert code(issue(admin, donor_id=sponsor["id"], year=T.year)) == "don_nothing_open"
    rec = ok(issue(admin, donation_id=d["id"]))
    assert rec["kind"] == "in_kind" and rec["total"] == 45000 and not rec["machine"]
    pages = pdf_text(stored_pdf(admin, rec["id"]))
    body = flat(pages)
    assert len(pages) == 1
    for part in (FORM["title_in_kind"], "450,00 €", "vierhundertfünfzig Euro", "15 Trikots, neu",
                 "aus dem Betriebsvermögen", "Geeignete Unterlagen", "Autohaus Muster GmbH"):
        assert part in body, part
    assert "Verzicht auf Erstattung" not in body and "Mitgliedsbeitrag handelt" not in body


def test_expense_waiver_with_its_prerequisites(admin):
    m = member(admin, "Theo", "Trainer")
    base = {"kind": "expense", "member_id": m["id"], "amount": 12000, "claim_basis": "statute",
            "claim_granted_on": ago(400), "claim_due_on": ago(40), "received_on": ago(10), "claim_earnest": True,
            "club_able": True, "description": "Fahrtkosten Turnier"}

    def try_(**change):
        return admin.post(f"{API}/donations", json={**base, **change})

    assert code(try_(claim_basis="")) == "don_expense_fields"
    assert code(try_(claim_granted_on=ago(30))) == "don_claim_after_due"
    assert code(try_(claim_earnest=False)) == "don_claim_conditional"
    assert code(try_(club_able=False)) == "don_claim_unable"
    assert code(try_(received_on=ago(41))) == "don_waiver_before_due"
    # waived too late: three months for a single claim, a year for a regular activity
    late = {"claim_due_on": ago(200), "received_on": ago(5)}
    assert code(try_(**late)) == "don_waiver_late"
    ok(try_(**late, claim_regular=True))
    d = ok(try_())
    assert d["waiver"] and d["kind"] == "expense"
    rec = ok(issue(admin, donation_id=d["id"]))
    body = flat(pdf_text(stored_pdf(admin, rec["id"])))
    assert f"Aufwendungen: Ja {FORM['ticked']} Nein {FORM['unticked']}" in body
    assert "einhundertzwanzig Euro" in body


def test_money_receipt_follows_the_sample_on_one_page(admin):
    m = member(admin, "Maximiliane-Josephine", "von Hohenzollern-Sigmaringen-Musterstein",
               street="Lange Straße der Deutschen Einheit 123a, Hinterhaus, 3. Obergeschoss links")
    d = ok(give(admin, m["id"], amount=15000, way="transfer"))
    assert d["small"]  # up to 300 euros the bank statement is proof enough
    rec = ok(issue(admin, donation_id=d["id"]))
    assert rec["number"] == f"{T.year}-0001" and rec["kind"] == "money"
    pages = pdf_text(stored_pdf(admin, rec["id"]))
    assert len(pages) == 1  # one A4 page (BMF letter of 2013)
    body = flat(pages)
    order = [FORM["title_money"], "im Sinne des § 10b", "Name und Anschrift des Zuwendenden", "150,00 €",
             "einhundertfünfzig Euro", "Tag der Zuwendung", f"Aufwendungen: Ja {FORM['unticked']} Nein "
             f"{FORM['ticked']}", "Wir sind wegen Förderung des Sports", "StNr. 12/345/67890",
             "für den letzten Veranlagungszeitraum 2021 bis 2023", "Es wird bestätigt, dass die Zuwendung nur zur "
             "Förderung des Sports", "nicht um einen Mitgliedsbeitrag handelt", "(Ort, Datum und Unterschrift",
             "Hinweis:", "haftet für die entgangene Steuer", "(§ 63 Abs. 5 AO)"]
    at = -1
    for part in order:
        found = body.find(part)
        assert found > at, part
        at = found
    assert "maschinell" not in body and "Musterstadt, " in body


def test_collective_receipt_keeps_to_its_calendar_year(admin):
    m = member(admin)
    dec31 = ok(give(admin, m["id"], amount=2000, when=f"{LAST}-12-31"))
    ok(give(admin, m["id"], amount=1000, when=f"{LAST}-03-01"))
    exp = ok(admin.post(f"{API}/donations", json={
        "kind": "expense", "member_id": m["id"], "amount": 3000, "claim_basis": "contract",
        "claim_granted_on": f"{LAST}-01-02", "claim_due_on": f"{LAST}-11-30", "received_on": f"{LAST}-12-15",
        "claim_earnest": True, "club_able": True}))
    if T > date(T.year, 1, 1):
        jan1 = ok(give(admin, m["id"], amount=500, when=f"{T.year}-01-01"))
    else:
        jan1 = None
    rec = ok(issue(admin, donor_id=dec31["donor_id"], year=LAST))
    assert rec["kind"] == "collective" and rec["total"] == 6000
    assert (rec["period_start"], rec["period_end"]) == (f"{LAST}-01-01", f"{LAST}-12-31")
    assert rec["number"].startswith(f"{T.year}-")  # numbered in the year of issue
    assert [x["received_on"] for x in rec["lines"]] == [f"{LAST}-03-01", f"{LAST}-12-15", f"{LAST}-12-31"]
    assert [x["waiver"] for x in rec["lines"]] == [False, True, False]
    pages = pdf_text(stored_pdf(admin, rec["id"]))
    assert len(pages) == 2  # the receipt on one page, the annex on the next
    assert FORM["title_collective"] in flat(pages[:1]) and "sechzig Euro" in flat(pages[:1])
    annex = flat(pages[1:])
    assert FORM["annex_title"] in annex and f"31.12.{LAST}" in annex and "Gesamtsumme" in annex
    assert f"01.01.{T.year}" not in annex
    # the year is certified: nothing left for a second one; next year's donation stays open
    assert code(issue(admin, donor_id=dec31["donor_id"], year=LAST)) == "don_nothing_open"
    assert exp["id"] in [x["donation_id"] for x in rec["lines"]]
    if jan1:
        assert ok(admin.get(f"{API}/donations", params={"open": True}))["items"][0]["id"] == jan1["id"]
    open_ = ok(admin.get(f"{API}/donations/open", params={"year": LAST}))
    assert open_["items"] == []


def test_collective_receipt_has_the_wording_and_order_of_the_sample(admin):
    """BMF-Schreiben vom 7. November 2013, Anlage 14: compared with a published copy on 2026-12-21."""
    m = member(admin)
    d = ok(give(admin, m["id"], when=f"{LAST}-03-01"))
    rec = ok(issue(admin, donor_id=d["donor_id"], year=LAST))
    body = flat(pdf_text(stored_pdf(admin, rec["id"]))[:1])
    at = -1
    for part in ("Gesamtbetrag der Zuwendung", "Zeitraum der Sammelbestätigung", "verwendet wird.",
                 "Nur für steuerbegünstigte Einrichtungen",
                 "dass es sich nicht um einen Mitgliedsbeitrag handelt, dessen Abzug nach § 10b Abs. 1",
                 "weder formelle Zuwendungsbestätigungen noch Beitragsquittungen oder Ähnliches ausgestellt wurden und "
                 "werden.", "ist der Anlage zur Sammelbestätigung zu entnehmen.", "(Ort, Datum und Unterschrift"):
        assert (found := body.find(part)) > at, part
        at = found


# --- the letterhead --------------------------------------------------------------------------------------------------

FULL_HEAD = {"sender": "\n".join(f"Zeile {i} der Anschrift" for i in range(1, 9)), "window": "b",
             "footer": ["\n".join(f"Spalte {c} Zeile {i} mit einem langen Text zum Umbrechen" for i in range(1, 5))
                        for c in "ABC"]}
LONG_NAME = {"first": "Maximiliane-Josephine", "last": "von Hohenzollern-Sigmaringen-Musterstein",
             "street": "Lange Straße der Deutschen Einheit 123a, Hinterhaus, 3. Obergeschoss links"}


def test_receipt_on_the_clubs_letterhead_keeps_to_one_page(admin):
    """The footer columns are the letterhead's; above the title stands the issuer of the tax data, never cut; the
    club's own footer line (it may thank or advertise) stays off the official form."""
    ok(admin.patch(f"{API}/club/letterhead", json=FULL_HEAD))
    ok(admin.patch(f"{API}/club/texts", json={"texts": {"doc_footer": {"de": "Danke! {club}"}}}))
    issuer = "Turn- und Sportverein von 1862 Musterstadt mit allen seinen Abteilungen und Förderkreisen " * 2
    ok(admin.patch(f"{API}/donations/settings", json={
        "issuer_name": issuer.strip(), "purposes": "des Sports und der Jugendhilfe " * 10}))
    m = member(admin, **LONG_NAME)
    d = ok(give(admin, m["id"], when=f"{LAST}-03-01"))
    for rec in (ok(issue(admin, donation_id=d["id"])),
                ok(issue(admin, donor_id=ok(give(admin, m["id"], when=f"{LAST}-04-01"))["donor_id"], year=LAST))):
        pages = pdf_text(stored_pdf(admin, rec["id"]))
        assert len(pages) == (2 if rec["kind"] == "collective" else 1)
        first = flat(pages[:1])
        assert f"Aussteller: {issuer.strip()} Sportweg 1, 12345 Musterstadt" in first
        assert first.index("Aussteller:") < first.index("Bestätigung über Geld" if rec["kind"] == "money" else
                                                         "Sammelbestätigung über Geld")
        assert "Zeile 8 der Anschrift" not in first and "Danke!" not in first and "(§ 63 Abs. 5 AO)" in first
        assert f"Zuwendungsbestätigung Nr. {rec['number']}" in first and "Seite 1 von" in first


def test_letterhead_footer_columns_on_a_receipt(admin):
    ok(admin.patch(f"{API}/club/letterhead", json={"footer": ["Vorstand: Erika Muster", "", "VR 4711"]}))
    rec = ok(issue(admin, donation_id=ok(give(admin, member(admin)["id"]))["id"]))
    body = flat(pdf_text(stored_pdf(admin, rec["id"])))
    assert "Vorstand: Erika Muster" in body and "VR 4711" in body


def test_receipt_that_cannot_fit_one_page_is_refused(admin):
    m = member(admin)
    d = ok(give(admin, m["id"], kind="in_kind", origin="private", description="Fußball, neu\n" * 70))
    assert code(issue(admin, donation_id=d["id"])) == "don_page_full"
    # nothing was numbered or stored
    assert ok(admin.get(f"{API}/donations/receipts"))["items"] == []


def test_numbering_cancellation_reissue_and_nothing_certified_twice(admin):
    m = member(admin)
    a, b = ok(give(admin, m["id"], amount=1000)), ok(give(admin, m["id"], amount=2000))
    r1, r2 = ok(issue(admin, donation_id=a["id"])), ok(issue(admin, donation_id=b["id"]))
    assert (r1["number"], r2["number"]) == (f"{T.year}-0001", f"{T.year}-0002")
    assert code(issue(admin, donation_id=a["id"])) == "don_certified"
    # a certified donation is neither changed nor deleted
    change = {"member_id": m["id"], "kind": "money", "amount": 1500, "received_on": ago(5)}
    assert code(admin.put(f"{API}/donations/{a['id']}", json=change)) == "don_certified"
    assert code(admin.delete(f"{API}/donations/{a['id']}")) == "don_certified"
    # cancel: the receipt stays with its number, the donation is free again and gets the next number
    c = ok(admin.post(f"{API}/donations/receipts/{r1['id']}/cancel", json={"reason": "Betrag falsch"}))
    assert c["status"] == "cancelled" and c["cancel_reason"] == "Betrag falsch"
    assert code(admin.post(f"{API}/donations/receipts/{r1['id']}/cancel", json={"reason": "x"})) == \
        "don_receipt_cancelled"
    ok(admin.put(f"{API}/donations/{a['id']}", json={"member_id": m["id"], "kind": "money", "amount": 1500,
                                                     "received_on": ago(5)}))
    r3 = ok(issue(admin, donation_id=a["id"]))
    assert r3["number"] == f"{T.year}-0003" and r3["total"] == 1500
    assert ok(admin.get(f"{API}/donations/receipts/{r1['id']}"))["lines"][0]["amount"] == 1000  # snapshot kept
    stored_pdf(admin, r1["id"])  # the cancelled receipt's copy stays
    listed = ok(admin.get(f"{API}/donations/receipts"))
    assert [x["number"] for x in listed["items"]] == [r3["number"], r2["number"], r1["number"]]
    # the database guards it too
    with db.session(write=True) as s, pytest.raises(IntegrityError):
        s.execute(text("INSERT INTO don_receipt_line (receipt_id, donation_id, received_on, kind, amount) "
                       "VALUES (:r, :d, '2026-01-01', 'money', 1)"), {"r": r2["id"], "d": a["id"]})
    for sql in ("DELETE FROM don_receipt WHERE id = :r", "UPDATE don_receipt SET total = 1 WHERE id = :r",
                "UPDATE don_receipt SET status = 'issued' WHERE id = :r", "DELETE FROM don_receipt_line"):
        with db.session(write=True) as s, pytest.raises(IntegrityError):
            s.execute(text(sql), {"r": r1["id"]})


def test_duplicate_is_the_stored_copy_marked(admin):
    m = member(admin)
    d = ok(give(admin, m["id"]))
    rec = ok(issue(admin, donation_id=d["id"]))
    original = stored_pdf(admin, rec["id"])
    r = admin.get(f"{API}/donations/receipts/{rec['id']}/duplicate")
    assert r.status_code == 200 and "duplicate" in r.headers["content-disposition"]
    pages = pdf_text(r.content)
    assert all("DUPLIKAT der Bestätigung Nr." in p for p in pages)
    assert pdf_text(original)[0] in pages[0] or all(x in pages[0] for x in pdf_text(original)[0].split()[:20])
    assert stored_pdf(admin, rec["id"]) == original  # the club's copy is never changed
    again = ok(admin.get(f"{API}/donations/receipts/{rec['id']}"))
    assert again["duplicates"] == 1 and again["last_duplicate_on"] == iso(T)
    ok(admin.post(f"{API}/donations/receipts/{rec['id']}/cancel", json={"reason": "falscher Spender"}))
    assert code(admin.get(f"{API}/donations/receipts/{rec['id']}/duplicate")) == "don_receipt_cancelled"


def test_machine_made_receipts_only_for_money(admin):
    assert code(admin.patch(f"{API}/donations/settings", json={"machine": True})) == "don_machine_needs_signature"
    strokes = [[[0.1, 0.5], [0.3, 0.2], [0.5, 0.8], [0.9, 0.4]]]
    s = ok(admin.patch(f"{API}/donations/settings", json={
        "machine": True, "machine_notified_on": ago(100), "facsimile": {"strokes": strokes, "ratio": 3}}))
    assert s["machine_ready"] and s["has_facsimile"]
    m = member(admin)
    money_ = ok(issue(admin, donation_id=ok(give(admin, m["id"]))["id"]))
    assert money_["machine"]
    body = flat(pdf_text(stored_pdf(admin, money_["id"])))
    assert "maschinell erstellt" in body and "ohne eigenhändige Unterschrift" in body
    waiver = ok(admin.post(f"{API}/donations", json={
        "kind": "expense", "member_id": m["id"], "amount": 3000, "claim_basis": "contract",
        "claim_granted_on": ago(60), "claim_due_on": ago(20), "received_on": ago(5), "claim_earnest": True,
        "club_able": True}))
    rec = ok(issue(admin, donation_id=waiver["id"]))
    assert not rec["machine"] and "maschinell" not in flat(pdf_text(stored_pdf(admin, rec["id"])))
    ok(admin.patch(f"{API}/donations/settings", json={"machine": False, "clear_facsimile": True}))


# --- membership fees and the bank statement --------------------------------------------------------------------------

def test_membership_fees_are_no_donations_and_bank_rows_become_donations_once(admin):
    from .test_camt import entry, statement, upload
    from .test_payments import by_payer, club_with_run

    club_with_run(admin)
    ida = by_payer(admin)["Ida Muster"]
    data = statement(
        entry(amount="60.00", ref="F1", creditor_ref=ida["reference"]),  # the fee, by its reference
        entry(amount="50.00", ref="F2", name="Ida Muster", text="Mitgliedsbeitrag 2026"),  # looks like a fee
        entry(amount="100.00", ref="D1", name="Paul Gönner", text="Spende Hallenboden"),
        entry(amount="10.00", ref="X1", cd="DBIT", name="Bank", text="Gebühren"),
    )
    imp = upload(admin, data)
    rows = {r["reference"] or r["remittance"]: r for r in imp["rows"]}
    fee, maybe, gift, debit = (rows[ida["reference"]], rows["Mitgliedsbeitrag 2026"], rows["Spende Hallenboden"],
                               rows["Gebühren"])
    r = ok(admin.get(f"{API}/donations/bank-rows/{fee['id']}"))
    assert not r["bookable"] and r["problem"] == "don_fee_payment"
    ida_donor = ok(admin.post(f"{API}/donations/donors", json={"name": "Ida Muster"}))
    assert code(admin.post(f"{API}/donations", json={"kind": "money", "amount": 6000, "received_on": ago(1),
                                                      "import_entry_id": fee["id"], "donor_id": ida_donor["id"]})) \
        == "don_fee_payment"
    assert ok(admin.get(f"{API}/donations/bank-rows/{debit['id']}"))["problem"] == "don_row_not_bookable"
    donor = ok(admin.post(f"{API}/donations/donors", json={"name": "Paul Gönner", "street": "Weg 1",
                                                           "postcode": "12345", "city": "Musterstadt"}))
    info = ok(admin.get(f"{API}/donations/bank-rows/{maybe['id']}"))
    assert info["bookable"] and info["maybe_fee"]
    body = {"kind": "money", "amount": 1, "received_on": ago(1), "donor_id": donor["id"]}
    assert code(admin.post(f"{API}/donations", json={**body, "import_entry_id": maybe["id"]})) == "don_maybe_fee"
    info = ok(admin.get(f"{API}/donations/bank-rows/{gift['id']}"))
    assert info["bookable"] and not info["maybe_fee"] and [d["id"] for d in info["donors"]] == [donor["id"]]
    d = ok(admin.post(f"{API}/donations", json={**body, "import_entry_id": gift["id"]}))
    assert (d["amount"], d["way"], d["received_on"], d["from_bank"]) == (10000, "transfer", gift["booked_on"], True)
    assert code(admin.post(f"{API}/donations", json={**body, "import_entry_id": gift["id"]})) == "don_booked_before"
    # the preview shows it as a donation; the payments refuse to book it as a fee payment
    rows = {r["id"]: r for r in ok(admin.get(f"{API}/payments/imports/{imp['id']}"))["rows"]}
    assert rows[gift["id"]]["problem"] == "donation" and not rows[gift["id"]]["suggested"]
    res = ok(admin.post(f"{API}/payments/imports/{imp['id']}/book",
                        json={"rows": [{"id": gift["id"], "item_id": ida["item_id"]}]}))
    assert res["results"][0]["code"] == "payment_booked_before"
    # read again: the booking is known as a donation
    again = upload(admin, data, name="again.xml")
    assert {r["remittance"]: r["problem"] for r in again["rows"]}["Spende Hallenboden"] == "donation"
    # the bank's amount stays when the donation is corrected; deleting offers the row again
    ok(admin.put(f"{API}/donations/{d['id']}", json={**body, "amount": 5, "note": "Hallenboden"}))
    kept = ok(admin.get(f"{API}/donations/{d['id']}"))
    assert (kept["amount"], kept["received_on"], kept["way"]) == (10000, gift["booked_on"], "transfer")
    ok(admin.delete(f"{API}/donations/{d['id']}"))
    rows = {r["id"]: r for r in ok(admin.get(f"{API}/payments/imports/{imp['id']}"))["rows"]}
    assert rows[gift["id"]]["problem"] == ""
    # a member's yearly fee typed in by hand cannot be a donation either: there is no such kind
    assert code(admin.post(f"{API}/donations", json={**body, "kind": "membership_fee"})) == "invalid_input"
    assert worker.wait(10)


# --- donors, deletion and retention ----------------------------------------------------------------------------------

def test_external_donors_minimal_and_kept_while_they_have_donations(admin):
    x = ok(admin.post(f"{API}/donations/donors", json={"name": "Erika Extern"}))
    d = ok(give(admin, donor_id=x["id"]))
    assert code(issue(admin, donation_id=d["id"])) == "don_donor_address"
    ok(admin.patch(f"{API}/donations/donors/{x['id']}", json={"name": "Erika Extern", "street": "Weg 2",
                                                               "postcode": "54321", "city": "Anderswo"}))
    ok(issue(admin, donation_id=d["id"]))
    assert code(admin.delete(f"{API}/donations/donors/{x['id']}")) == "don_donor_has_donations"
    m = member(admin)
    ok(give(admin, m["id"]))
    mine = [y for y in ok(admin.get(f"{API}/donations/donors"))["items"] if y["member_id"] == m["id"]][0]
    assert code(admin.patch(f"{API}/donations/donors/{mine['id']}", json={"name": "X"})) == "don_donor_is_member"
    empty = ok(admin.post(f"{API}/donations/donors", json={"name": "Niemand"}))
    ok(admin.delete(f"{API}/donations/donors/{empty['id']}"))
    assert [y["name"] for y in ok(admin.get(f"{API}/donations/donors"))["items"]] == ["Erika Extern", "Mia Muster"]


def test_deleted_member_keeps_receipts_until_the_retention_then_anonymised(admin):
    m = member(admin, "Greta", "Geberin")
    d = ok(give(admin, m["id"]))
    rec = ok(issue(admin, donation_id=d["id"]))
    other = member(admin, "Otto", "Ohnespende")
    ok(admin.post(f"{API}/donations/donors", json={"name": "x"}))
    with db.session(write=True) as s:
        core.donor_for_member(s, other["id"])
    assert delete_member(admin, m["id"]).status_code == 200
    assert delete_member(admin, other["id"]).status_code == 200
    with db.session() as s:
        donors = list(s.scalars(select(DonDonor)))
        assert all(x.member_id is None for x in donors)
        kept = [x for x in donors if x.name == "Greta Geberin"]
        assert len(kept) == 1 and kept[0].forgotten_on and kept[0].street == "Lindenweg 3"
        assert not any(x.name == "Otto Ohnespende" for x in donors)  # no donations: gone
    assert ok(admin.get(f"{API}/donations/receipts/{rec['id']}"))["donor_name"] == "Greta Geberin"
    years = 10  # the archive's default
    with db.session(write=True) as s:
        assert core.anonymise_due(s, years, date(T.year + years, 12, 31)) == 0  # still kept
    with db.session(write=True) as s:
        assert core.anonymise_due(s, years, date(T.year + years + 1, 1, 1)) >= 2
    with db.session() as s:
        r = s.get(DonReceipt, rec["id"])
        assert r.donor_name == "" and r.file_id is None and r.anonymised_on and r.total == d["amount"]
        assert s.scalar(select(StoredFile).where(StoredFile.owner == f"don_receipt:{rec['id']}")) is None
        g = s.scalar(select(DonDonor).where(DonDonor.forgotten_on.is_not(None)))
        assert g.name == "" and g.street == "" and g.anonymised_on
    assert code(admin.get(f"{API}/donations/receipts/{rec['id']}/file")) == "don_receipt_gone"


def test_audit_holds_no_names_or_amounts(admin):
    m = member(admin, "Siegfried", "Spender")
    d = ok(give(admin, m["id"], amount=123456, note="Geheimnotiz"))
    rec = ok(issue(admin, donation_id=d["id"]))
    admin.get(f"{API}/donations/receipts/{rec['id']}/file")
    ok(admin.post(f"{API}/donations/receipts/{rec['id']}/cancel", json={"reason": "Vertipper Spender"}))
    with db.session() as s:
        rows = list(s.scalars(select(AuditLog).where(AuditLog.command.like("donation%"))))
    assert {"donation_create", "donation_receipt_issue", "donation_receipt_file", "donation_receipt_cancel"} <= \
        {r.command for r in rows}
    for r in rows:
        blob = f"{r.target} {r.detail}"
        for secret in ("123456", "Geheimnotiz", "Spender", "Vertipper"):
            assert secret not in blob
    assert json.loads(rows[0].detail)["fields"]


def test_module_off_refuses_and_snapshot_renders_again(admin):
    ok(admin.patch(f"{API}/club/modules", json={"donations": False}))
    assert code(admin.get(f"{API}/donations")) == "module_off"
    snap = forms.Snapshot(number="2026-0009", kind="money", issued_on="2026-12-21", period_start="2026-12-01",
                          period_end="2026-12-01", total=100, donor_name="A B", donor_address=["Weg 1", "1 Ort"],
                          tax={"issuer_name": "TSV", "issuer_address": "Weg, 1 Ort", "office": "Ort", "number": "1",
                               "notice_kind": "exemption", "notice_date": "2025-01-01", "notice_period": "2024",
                               "purposes": "des Sports", "fees_not_deductible": False, "place": "Ort",
                               "signer": ""},
                          lines=[forms.Line("2026-12-01", "money", 100, False)], machine=False)
    out = forms.render(snap, lambda title: pdfs.Document(title=title, club="TSV"), None)
    shown = " ".join(t for _, t in out.lines)
    assert "Mitgliedsbeitrag handelt" not in shown and "ein Euro" in shown


# --- review (Fable, 2026-12-21; numbers of the findings) ------------------------------------------------------------

def donor(admin, name="Erika Extern", **extra) -> dict:
    return ok(admin.post(f"{API}/donations/donors", json={"name": name, "street": "Weg 2", "postcode": "54321",
                                                          "city": "Anderswo", **extra}))


def bank_rows(admin, *rows: tuple[str, str]) -> list[dict]:
    """Read a statement of incoming transfers (sender, remittance); the answers of `donation_bank_row`."""
    from .test_camt import entry, statement, upload

    imp = upload(admin, statement(*(entry(amount="20.00", ref=f"R{i}", name=name, text=remittance)
                                    for i, (name, remittance) in enumerate(rows))))
    ids = {r["remittance"]: r["id"] for r in imp["rows"]}
    return [ok(admin.get(f"{API}/donations/bank-rows/{ids[remittance]}")) for _, remittance in rows]


def queries(admin, path: str) -> int:
    count = 0

    def counter(*_a):
        nonlocal count
        count += 1

    with db.session() as s:
        engine = s.get_bind()
    event.listen(engine, "before_cursor_execute", counter)
    try:
        ok(admin.get(f"{API}{path}"))
    finally:
        event.remove(engine, "before_cursor_execute", counter)
    return count


def test_review_1_the_60a_sentence_has_its_own_wording(admin):
    s = ok(admin.patch(f"{API}/donations/settings", json={"notice_kind": "60a"}))
    assert s["missing"] == ["purposes_60a"] and not s["can_issue"]
    d = ok(give(admin, member(admin)["id"]))
    r = issue(admin, donation_id=d["id"])
    assert code(r) == "don_settings_incomplete" and "§ 60a AO" in r.json()["detail"]
    ok(admin.patch(f"{API}/donations/settings", json={"purposes_60a": "den Sport (§ 52 Abs. 2 Satz 1 Nr. 21 AO)"}))
    body = flat(pdf_text(stored_pdf(admin, ok(issue(admin, donation_id=d["id"]))["id"])))
    assert "Wir fördern nach unserer Satzung den Sport (§ 52" in body
    assert "nur zur Förderung des Sports (§ 52" in body


def test_review_2_a_collective_receipt_within_the_year_ends_on_the_day_of_issue(admin):
    d = ok(give(admin, member(admin)["id"], when=f"{LAST}-02-01"))
    rec = ok(issue(admin, donor_id=d["donor_id"], year=LAST, issued_on=f"{LAST}-06-15"))
    assert (rec["period_start"], rec["period_end"]) == (f"{LAST}-01-01", f"{LAST}-06-15")
    assert f"01.01.{LAST} – 15.06.{LAST}" in flat(pdf_text(stored_pdf(admin, rec["id"])))
    # a later one of the same year starts on 1 January again: it may hold a donation recorded late
    ok(give(admin, d["member_id"], when=f"{LAST}-03-01"))
    rec = ok(issue(admin, donor_id=d["donor_id"], year=LAST))
    assert (rec["period_start"], rec["period_end"]) == (f"{LAST}-01-01", f"{LAST}-12-31")


def test_review_3_the_simplified_proof_is_only_for_payments_through_a_bank(admin):
    m = member(admin)
    assert {way: ok(give(admin, m["id"], way=way))["small"] for way in ("transfer", "debit", "cash", "other", "")} == \
        {"transfer": True, "debit": True, "cash": False, "other": False, "": False}
    assert not ok(give(admin, m["id"], way="transfer", amount=30001))["small"]


def test_review_4_no_receipt_dated_before_its_notice(admin):
    d = ok(give(admin, member(admin)["id"], when=ago(40)))
    ok(admin.patch(f"{API}/donations/settings", json={"notice_date": ago(2)}))
    assert code(issue(admin, donation_id=d["id"], issued_on=ago(3))) == "don_issue_before_notice"
    ok(issue(admin, donation_id=d["id"], issued_on=ago(2)))


def test_review_5_a_bank_row_is_money_whatever_else_is_sent(admin):
    row, other = bank_rows(admin, ("Paul Gönner", "Spende A"), ("Paul Gönner", "Spende B"))
    p = donor(admin, "Paul Gönner")
    extra = {"donor_id": p["id"], "amount": 1, "received_on": iso(T + timedelta(days=9)), "description": "Trikots",
             "origin": "business", "valuation": "Rechnung", "valuation_documents": True, "claim_basis": "statute",
             "claim_granted_on": ago(90), "claim_due_on": ago(20), "claim_regular": True}
    ids = []
    for r, kind in ((row, "in_kind"), (other, "expense")):
        d = ok(admin.post(f"{API}/donations", json={**extra, "kind": kind, "import_entry_id": r["id"]}))
        ids.append(d["id"])
        assert (d["kind"], d["way"], d["amount"], d["received_on"], d["waiver"]) == \
            ("money", "transfer", 2000, r["booked_on"], False)
        assert (d["description"], d["origin"], d["valuation"], d["valuation_documents"]) == ("", "", "", False)
        assert [d[k] for k in ("claim_basis", "claim_granted_on", "claim_due_on", "claim_regular")] == \
            ["", None, None, False]
    # a correction is not refused for a day or kind that the bank's data replace
    d = ok(admin.put(f"{API}/donations/{ids[0]}", json={"donor_id": p["id"], "kind": "in_kind", "amount": 5,
                                                         "received_on": iso(T + timedelta(days=9)), "note": "neu"}))
    assert (d["kind"], d["amount"], d["received_on"], d["note"]) == ("money", 2000, row["booked_on"], "neu")


def test_review_6_7_nothing_personal_comes_back_or_stays_after_the_retention(admin):
    x = donor(admin)
    d = ok(give(admin, donor_id=x["id"]))
    rec = ok(issue(admin, donation_id=d["id"]))
    ok(admin.post(f"{API}/donations/receipts/{rec['id']}/cancel", json={"reason": "falscher Spender: Otto Anders"}))
    with db.session(write=True) as s:
        core.anonymise_due(s, 10, date(T.year + 11, 1, 1))
    assert ok(admin.get(f"{API}/donations/receipts/{rec['id']}"))["cancel_reason"] == ""
    r = admin.patch(f"{API}/donations/donors/{x['id']}", json={"name": "Erika", "street": "Weg 2"})
    assert r.status_code == 404
    with db.session() as s:
        gone = s.get(DonDonor, x["id"])
        assert gone.anonymised_on and gone.name == gone.street == ""


def test_review_10_16_lists_need_a_fixed_number_of_queries(admin):
    row = bank_rows(admin, ("Erika Extern", "Spende"))[0]
    paths = ["/donations/donors", "/donations", f"/donations/open?year={LAST}", "/donations/receipts",
             f"/donations/bank-rows/{row['id']}"]

    def fill(n: int) -> None:
        for i in range(n):
            m = member(admin, f"Vorname{i}", f"Viele{n}")
            for amount in (100, 200):
                d = ok(give(admin, m["id"], amount=amount, when=f"{LAST}-05-01"))
            ok(issue(admin, donation_id=d["id"]))
            donor(admin, f"Extern {n} {i}")

    fill(2)
    few = [queries(admin, p) for p in paths]
    fill(12)
    assert [queries(admin, p) for p in paths] == few
    mine = [x for x in ok(admin.get(f"{API}/donations/donors"))["items"] if x["name"] == "Vorname3 Viele12"][0]
    assert (mine["donations"], mine["total"], mine["open"]) == (2, 300, 1)
    receipts = ok(admin.get(f"{API}/donations/receipts"))["items"]
    assert len(receipts) == 14 and all([x["amount"] for x in r["lines"]] == [200] for r in receipts)


def test_review_11_the_day_the_tax_office_was_told(admin):
    r = admin.patch(f"{API}/donations/settings", json={"machine_notified_on": iso(T + timedelta(days=1))})
    assert code(r) == "don_notified_future"
    ok(admin.patch(f"{API}/donations/settings", json={
        "machine": True, "machine_notified_on": ago(9), "facsimile": {"strokes": [[[0.1, 0.5], [0.9, 0.4]]]}}))
    # emptied by null, but not while receipts are made by machine; a field not sent stays
    assert code(admin.patch(f"{API}/donations/settings", json={"machine_notified_on": None})) == \
        "don_machine_needs_signature"
    s = ok(admin.patch(f"{API}/donations/settings", json={"machine": False, "machine_notified_on": None}))
    assert s["machine_notified_on"] is None and s["notice_date"] == TAX["notice_date"]
    s = ok(admin.patch(f"{API}/donations/settings", json={"notice_date": None}))
    assert s["missing"] == ["notice_date"] and not s["can_issue"]


def test_review_12_20_names_are_compared_by_whole_words(admin):
    li, berg = donor(admin, "Jo Li"), donor(admin, "Ute von Berg")
    m = member(admin, "Anna", "Müller-Lüdenscheidt")
    a, b, c = bank_rows(admin, ("Jolanda Lindner", "Spende 1"), ("VON BERG, UTE", "Spende 2"),
                        ("Anna Mueller Müller Lüdenscheidt", "Spende 3"))
    assert a["donors"] == [] and a["members"] == []
    assert [x["id"] for x in b["donors"]] == [berg["id"]]
    assert [x["id"] for x in c["members"]] == [m["id"]] and c["donors"] == []
    assert [x["id"] for x in bank_rows(admin, ("Li Jo", "Spende 4"))[0]["donors"]] == [li["id"]]


def test_review_13_open_donations_in_kind_show_their_value(admin):
    x = donor(admin)
    ok(give(admin, kind="in_kind", donor_id=x["id"], amount=45000, origin="private", description="Tor, neu",
            when=f"{LAST}-05-01"))
    item = ok(admin.get(f"{API}/donations/open", params={"year": LAST}))["items"][0]
    assert (item["count"], item["total"], item["in_kind"], item["in_kind_total"]) == (0, 0, 1, 45000)


def test_review_14_the_daily_job_anonymises(admin, monkeypatch):
    d = ok(give(admin, donor_id=donor(admin)["id"]))
    rec = ok(issue(admin, donation_id=d["id"]))
    for day, name in ((date(T.year + 10, 12, 31), "Erika Extern"), (date(T.year + 11, 1, 1), "")):
        monkeypatch.setattr(archive, "today", lambda day=day: day)
        with db.session(write=True) as s:
            archive.run_daily(s)
        assert ok(admin.get(f"{API}/donations/receipts/{rec['id']}"))["donor_name"] == name


def test_review_15_the_receipt_keeps_only_what_it_prints(admin):
    d = ok(give(admin, kind="in_kind", donor_id=donor(admin)["id"], origin="private", description="Tor, neu",
                valuation="Schätzung des Platzwarts"))
    rec = ok(issue(admin, donation_id=d["id"]))
    with db.session() as s:
        assert "valuation" not in json.loads(s.get(DonReceipt, rec["id"]).tax)
    assert "Platzwarts" not in flat(pdf_text(stored_pdf(admin, rec["id"])))
    assert ok(admin.get(f"{API}/donations/{d['id']}"))["valuation"] == "Schätzung des Platzwarts"


def test_review_19_fee_is_a_word_of_its_own(admin):
    coffee, fee, dues = bank_rows(admin, ("A B", "Spende Kaffeekasse"), ("A B", "club fee 2026"),
                                  ("A B", "Jahresbeitrag"))
    assert (coffee["maybe_fee"], fee["maybe_fee"], dues["maybe_fee"]) == (False, True, True)
