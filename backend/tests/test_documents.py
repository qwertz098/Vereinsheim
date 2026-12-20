"""Step 4c: signature on screen, application and cancellation as PDF."""

from datetime import date

from sqlalchemy import select

from app import db
from app.models import AuditLog, StoredFile
from tests.conftest import make_client
from tests.test_portal import SIG, person, texts, token_of

IBAN = "DE89370400440532013000"
CREDITOR = {"creditor_name": "TSV", "creditor_iban": "DE02120300000000202051", "creditor_id": "DE98ZZZ09999999999"}


def accepted(admin, **body):
    privacy, _ = texts(admin)
    token = token_of(admin.post("/api/v1/portal/links", json={}).json())
    stranger = make_client()
    full = {"token": token, "person": person(), "answers": {str(privacy["id"]): True}, "signature": SIG, **body}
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
    admin.delete(f"/api/v1/members/{member_id}")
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
    done = stranger.post("/api/v1/public/cancel/submit", json={"token": token, "signature": SIG}).json()
    assert done["left_on"] == page["left_on"]
    member = admin.get(f"/api/v1/members/{m['id']}").json()
    assert member["left_on"] == page["left_on"]
    docs = admin.get(f"/api/v1/members/{m['id']}/documents").json()["items"]
    assert [d["kind"] for d in docs] == ["cancellation"]
    assert stranger.post("/api/v1/public/cancel/page", json={"token": token}).json()["code"] == "link_invalid"
