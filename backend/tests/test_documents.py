"""Step 4c: signature on screen, application and cancellation as PDF."""

import base64
import io
from datetime import date

from PIL import Image
from sqlalchemy import select

from app import db, pdfs
from app.models import AuditLog, StoredFile
from tests.conftest import make_client
from tests.test_cancellation import member, rendered, text_of  # noqa: F401 - rendered is a fixture
from tests.test_portal import SIG, person, texts, token_of

from .conftest import delete_member

IBAN = "DE89370400440532013000"
CREDITOR = {"creditor_name": "TSV", "creditor_iban": "DE02120300000000202051", "creditor_id": "DE98ZZZ09999999999"}


def accepted(admin, **body):
    privacy, _ = texts(admin)
    token = token_of(admin.post("/api/v1/portal/links", json={}).json())
    stranger = make_client()
    full = {"token": token, "person": person(), "answers": {str(privacy["id"]): True}, "signature": SIG,
            "signed_by": "Eva Neu", **body}
    r = stranger.post("/api/v1/public/join/submit", json=full)
    assert r.status_code == 200, r.text
    a = admin.get("/api/v1/portal/applications").json()["items"][0]
    return admin.post(f"/api/v1/portal/applications/{a['id']}/accept", json={}).json()["member_id"]


def test_signature_is_required(admin):
    texts(admin)
    token = token_of(admin.post("/api/v1/portal/links", json={}).json())
    r = make_client().post("/api/v1/public/join/submit", json={"token": token, "person": person(), "answers": {}})
    assert r.json()["code"] == "signature_required"
    r = make_client().post("/api/v1/public/join/submit", json={
        "token": token, "person": person(), "signature": {"strokes": [[[0.1, 0.1]]], "ratio": 3}})
    assert r.status_code == 422


def test_mandate_mentions_return_fees_unless_switched_off(admin):
    admin.patch("/api/v1/fees/settings", json=CREDITOR)
    token = token_of(admin.post("/api/v1/portal/links", json={}).json())
    page = make_client().post("/api/v1/public/join/page", json={"token": token},
                              headers={"Accept-Language": "de"}).json()
    assert "Bankgebühren" in page["mandate"]["mandate_text"]
    admin.patch("/api/v1/portal/settings", json={"return_fee_clause": False})
    page = make_client().post("/api/v1/public/join/page", json={"token": token}).json()
    assert "fees" not in page["mandate"]["mandate_text"]


def test_application_pdf_and_whatsapp_consent(admin):
    admin.patch("/api/v1/fees/settings", json=CREDITOR)
    member_id = accepted(admin, iban=IBAN, account_holder="Eva Neu", mandate_agreed=True, whatsapp=True,
                         person=person(contacts=[{"kind": "guardian", "name": "Eva Neu", "phone": "0171 1234567"}]))
    member = admin.get(f"/api/v1/members/{member_id}").json()
    assert member["whatsapp_on"] is None and member["contacts"][0]["whatsapp_on"]  # a child: the parent's phone
    docs = admin.get(f"/api/v1/members/{member_id}/documents").json()["items"]
    assert [d["kind"] for d in docs] == ["application"]
    r = admin.get(f"/api/v1/members/{member_id}/documents/{docs[0]['id']}")
    assert r.status_code == 200 and r.content.startswith(b"%PDF") and "attachment" in r.headers["content-disposition"]
    with db.session() as s:
        assert s.scalar(select(AuditLog).where(AuditLog.command == "member_document_file")) is not None
        row = s.scalars(select(StoredFile).where(StoredFile.owner == f"member:{member_id}")).one()
    from app.config import settings

    raw = (settings().data_dir / "files" / row.location).read_bytes()
    assert not raw.startswith(b"%PDF")  # encrypted at rest
    # deleting the member deletes the document and its file
    delete_member(admin, member_id)
    assert not (settings().data_dir / "files" / row.location).exists()


def test_adult_whatsapp_consent(admin):
    member_id = accepted(admin, whatsapp=True, person=person(birth_date="1990-01-01", phone="0171 7654321",
                                                             contacts=[]))
    assert admin.get(f"/api/v1/members/{member_id}").json()["whatsapp_on"]


def test_cancellation_entered_by_the_club(admin):
    m = admin.post("/api/v1/members", json={"first_name": "Jo", "last_name": "A", "joined_on": "2020-01-01"}).json()
    r = admin.post(f"/api/v1/members/{m['id']}/cancel", json={"notice_on": "2026-05-19", "via": "letter"})
    assert r.status_code == 200 and r.json()["kind"] == "cancellation"
    member = admin.get(f"/api/v1/members/{m['id']}").json()
    assert member["notice_on"] == "2026-05-19" and member["left_on"] == "2026-06-30"  # fee rules: 6 weeks
    again = admin.post(f"/api/v1/members/{m['id']}/cancel", json={"notice_on": "2026-06-01"})
    assert again.json()["code"] == "already_leaving"


def test_cancellation_by_link(admin):
    m = admin.post("/api/v1/members", json={"first_name": "Jo", "last_name": "A", "joined_on": "2020-01-01"}).json()
    made = admin.post(f"/api/v1/members/{m['id']}/cancel-link").json()
    token = made["path"].split("#", 1)[1]
    stranger = make_client()
    page = stranger.post("/api/v1/public/cancel/page", json={"token": token}).json()
    assert page["first_name"] == "Jo" and page["left_on"] >= date.today().isoformat()
    assert stranger.post("/api/v1/public/cancel/submit", json={"token": token}).status_code == 422
    done = stranger.post("/api/v1/public/cancel/submit", json={"token": token, "signature": SIG,
                                                               "signed_by": "Jo A"}).json()
    assert done["left_on"] == page["left_on"]
    member = admin.get(f"/api/v1/members/{m['id']}").json()
    assert member["left_on"] == page["left_on"]
    docs = admin.get(f"/api/v1/members/{m['id']}/documents").json()["items"]
    assert [d["kind"] for d in docs] == ["cancellation"]
    assert stranger.post("/api/v1/public/cancel/page", json={"token": token}).json()["code"] == "link_invalid"


# --- review of step 4c -----------------------------------------------------------------------------------------------


ADDRESS = {"creditor_street": "Sportweg 1", "creditor_postcode": "50667", "creditor_city": "Köln"}


def png(color="red") -> str:
    buf = io.BytesIO()
    Image.new("RGB", (64, 64), color).save(buf, "PNG")
    return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode()


def test_application_pdf_says_what_was_declared(admin, rendered):  # noqa: F811
    admin.patch("/api/v1/fees/settings", json={**CREDITOR, **ADDRESS})
    member_id = accepted(admin, iban=IBAN, account_holder="Eva Neu", mandate_agreed=True, whatsapp=True,
                         place="Bonn", person=person(contacts=[{"kind": "guardian", "name": "Eva Neu",
                                                                "phone": "0171 1234567"}]))
    text = text_of(rendered[-1])
    for wanted in ("Membership application", "As parent or guardian I apply for membership of Mia Neu",
                   "Creditor", "TSV", "Sportweg 1, 50667 Köln, DE", "DE98ZZZ09999999999", "Recurring payment",
                   "M-", "Date and place of signing", ", Bonn", "I authorise TSV",
                   "sends me club messages about my child by WhatsApp", "0171 1234567",
                   "as account holder, the SEPA direct debit mandate", "for Mia Neu",
                   "signed on screen through a personal link", "Privacy (version 1)"):
        assert wanted in text, wanted
    member = admin.get(f"/api/v1/members/{member_id}").json()
    assert member["contacts"][0]["whatsapp_on"]
    with db.session() as s:
        row = s.scalar(select(AuditLog).where(AuditLog.command == "join_submit"))
        assert row is not None and row.target.isdigit()


def test_pdf_in_the_signers_language(admin, rendered):  # noqa: F811
    texts(admin)
    token = token_of(admin.post("/api/v1/portal/links", json={}).json())
    privacy = admin.get("/api/v1/consents/texts").json()["items"][0]
    body = {"token": token, "person": person(), "answers": {str(privacy["id"]): True}, "signature": SIG,
            "signed_by": "Eva Neu"}
    assert make_client().post("/api/v1/public/join/submit", json=body,
                              headers={"Accept-Language": "de"}).status_code == 200
    a = admin.get("/api/v1/portal/applications").json()["items"][0]
    admin.post(f"/api/v1/portal/applications/{a['id']}/accept", json={"joined_on": "2026-01-01"})
    text = text_of(rendered[-1])
    assert "Aufnahmeantrag" in text and "01.01.2026" in text and "Datenschutz (Fassung 1)" in text


def test_account_holder_signs_too(admin, rendered):  # noqa: F811
    admin.patch("/api/v1/fees/settings", json=CREDITOR)
    privacy, _ = texts(admin)
    token = token_of(admin.post("/api/v1/portal/links", json={}).json())
    base = {"token": token, "person": person(), "answers": {str(privacy["id"]): True}, "signature": SIG,
            "signed_by": "Eva Neu", "iban": IBAN, "account_holder": "Oma Neu", "mandate_agreed": True}
    c = make_client()
    r = c.post("/api/v1/public/join/submit", json=base).json()
    assert r["code"] == "account_holder_not_signer" and r["paths"] == ["account_holder"]
    r = c.post("/api/v1/public/join/submit", json={**base, "holder_is_signer": False}).json()
    assert r["code"] == "holder_signature_required"
    r = c.post("/api/v1/public/join/submit", json={**base, "holder_is_signer": False, "holder_signature": SIG})
    assert r.status_code == 200, r.text
    a = admin.get("/api/v1/portal/applications").json()["items"][0]
    admin.post(f"/api/v1/portal/applications/{a['id']}/accept", json={})
    text = text_of(rendered[-1])
    assert "Signature of the account holder" in text and "Oma Neu · " in text
    assert "The account holder signed the SEPA direct debit mandate above" in text


def test_whatsapp_only_for_the_signer_and_only_with_a_phone(admin):
    # a minor signed by someone who is not a listed guardian with a phone: refused, the box names the problem
    texts(admin)
    token = token_of(admin.post("/api/v1/portal/links", json={}).json())
    privacy = admin.get("/api/v1/consents/texts").json()["items"][0]
    body = {"token": token, "person": person(contacts=[{"kind": "guardian", "name": "Eva Neu"}]),
            "answers": {str(privacy["id"]): True}, "signature": SIG, "signed_by": "Eva Neu", "whatsapp": True}
    r = make_client().post("/api/v1/public/join/submit", json=body).json()
    assert r["code"] == "whatsapp_no_phone" and r["paths"] == ["whatsapp"]
    # two guardians, the second signs: only the second gets the consent
    member_id = accepted(admin, whatsapp=True, signed_by="Tom Neu", person=person(contacts=[
        {"kind": "guardian", "name": "Eva Neu", "phone": "0171 1"}, {"kind": "guardian", "name": "Tom Neu",
                                                                     "phone": "0171 2"}]))
    contacts = admin.get(f"/api/v1/members/{member_id}").json()["contacts"]
    assert [bool(c["whatsapp_on"]) for c in contacts] == [False, True]


def test_whatsapp_box_only_with_messages(admin):
    token = token_of(admin.post("/api/v1/portal/links", json={}).json())
    page = make_client().post("/api/v1/public/join/page", json={"token": token}).json()
    assert "WhatsApp" in page["whatsapp"]["adult"]
    admin.patch("/api/v1/club/modules", json={"messages": False})
    assert make_client().post("/api/v1/public/join/page", json={"token": token}).json()["whatsapp"] is None


def test_signature_rules():
    from pydantic import ValidationError

    from app.documents import SignatureIn

    def bad(**kw):
        try:
            SignatureIn.model_validate(kw)
        except ValidationError as exc:
            return exc.errors()[0]["type"]
        return None

    assert bad(strokes=[[[0.5, 0.5], [0.5, 0.5]]]) == "vh_signature_empty"
    assert bad(strokes=[[[0.5, 0.5], [0.52, 0.51], [0.53, 0.5]]]) == "vh_signature_small"
    assert bad(strokes=[[[0.1, 0.5], [0.3, 0.5]]]) is None  # a fifth of the width
    assert bad(strokes=[[[x / 2000, 0.5] for x in range(2000)]] * 3) == "vh_signature_long"
    assert bad(typed="Eva Neu") == "vh_signature_unconfirmed"
    assert bad(typed="Eva Neu", typed_confirmed=True, strokes=SIG["strokes"]) == "vh_signature_both"
    assert bad(typed="Eva Neu", typed_confirmed=True) is None
    assert bad(strokes=SIG["strokes"], ratio=0.5) == "greater_than_equal"
    rounded = SignatureIn.model_validate({"strokes": [[[0.123456, 0.5], [0.5, 0.654321]]]})
    assert rounded.strokes == [[(0.123, 0.5), (0.5, 0.654)]]


def test_typed_signature_is_printed_as_such(admin, rendered):  # noqa: F811
    m = member(admin)
    made = admin.post(f"/api/v1/members/{m['id']}/cancel-link").json()
    token = made["path"].split("#", 1)[1]
    r = make_client().post("/api/v1/public/cancel/submit", json={
        "token": token, "signed_by": "Jo A", "signature": {"typed": "Jo A", "typed_confirmed": True}})
    assert r.status_code == 200, r.text
    assert "Name typed instead of a drawn signature" in text_of(rendered[-1])


def test_other_scripts_are_transliterated(admin, rendered):  # noqa: F811
    assert pdfs.printable("王小明") == ("[Wang Xiao Ming]", True)
    assert pdfs.printable("Ελένη Łukasz") == ("Ελένη Łukasz", False)
    assert pdfs.printable("Anna 😀")[1] and pdfs.printable("محمد")[0] == "[mhmd]"
    m = member(admin, first_name="小明", last_name="王")
    admin.post(f"/api/v1/members/{m['id']}/cancel", json={"notice_on": "2026-05-19"})
    assert rendered[-1].transliterated and "[Xiao Ming] [Wang]" in text_of(rendered[-1])
    assert "transliteration" in text_of(rendered[-1])
    assert admin.get(f"/api/v1/members/{m['id']}/documents").json()["items"][0]["transliterated"] is True


def test_long_words_and_labels_wrap():
    from reportlab.pdfbase.pdfmetrics import stringWidth

    word = "Donaudampfschifffahrtsgesellschaftskapitän" * 5
    lines = pdfs.wrap(f"kurz {word} Ende", pdfs.REGULAR, 10, 200)
    assert len(lines) > 3 and "".join(lines).replace("kurz", "").replace(" Ende", "") == word
    assert all(stringWidth(x, pdfs.REGULAR, 10) <= 200 for x in lines)
    doc = pdfs.Document("T", "Club", sections=[pdfs.Section("S", [("A very long label " * 6, word)])])
    out = pdfs.render(doc)
    assert out.data.startswith(b"%PDF") and sum(1 for _, x in out.lines if "label" in x) > 1


def test_signature_stays_with_its_section():
    sig = pdfs.Signature(strokes=SIG["strokes"], ratio=3, signed_by="Eva Neu", signed_at="today")
    filler = pdfs.Section("Rows", [(f"Row {i}", "value") for i in range(46)])
    last = pdfs.Section("Declaration", [("", "I apply.")], [sig], keep_together=True)
    out = pdfs.render(pdfs.Document("T", "Club", sections=[filler, last]))
    pages = {text: page for page, text in out.lines}
    assert pages["Declaration"] == pages["Eva Neu · today"] == 2
    assert pages["Row 0"] == 1


def test_signature_box_follows_the_ratio():
    def height(ratio):
        w = pdfs._Writer(pdfs.Document("T", "C"))
        sig = pdfs.Signature(strokes=SIG["strokes"], ratio=ratio, signed_by="x", signed_at="y")
        return w.measure(pdfs.Section("S", [], [sig]))

    assert height(2) > height(3) > height(6)  # 80 mm wide at most, 40 mm high at most
    assert height(1) == height(2)


def test_logo_svg_uses_the_icon(admin, rendered):  # noqa: F811
    from app import documents

    svg = "data:image/svg+xml;base64," + base64.b64encode(b"<svg xmlns='http://www.w3.org/2000/svg'/>").decode()
    admin.patch("/api/v1/club/look", json={"logo": svg})
    with db.session() as s:
        assert documents.letterhead_logo(s) is None
    m = member(admin)
    assert admin.post(f"/api/v1/members/{m['id']}/cancel", json={"notice_on": "2026-05-19"}).status_code == 200
    admin.patch("/api/v1/club/look", json={"logo": svg, "icon": png()})
    with db.session() as s:
        icon = documents.letterhead_logo(s)
        assert icon is not None and icon.startswith(b"\x89PNG")


def test_document_download_audit_target(admin):
    m = member(admin)
    doc = admin.post(f"/api/v1/members/{m['id']}/cancel", json={"notice_on": "2026-05-19"}).json()
    assert admin.get(f"/api/v1/members/{m['id']}/documents/{doc['id']}").status_code == 200
    with db.session() as s:
        assert s.scalar(select(AuditLog.target).where(AuditLog.command == "member_document_file")) == \
            f"{m['id']}/{doc['id']}"
