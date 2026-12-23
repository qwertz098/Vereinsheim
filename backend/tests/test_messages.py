"""Messages: recipients, consent, phone numbers, the background job with fake senders, and secrets."""

import json
import smtplib

import pytest
from sqlalchemy import select

from app import db, outbox, phones, worker
from app.models import AuditLog, Job, Setting

SMTP_PASSWORD = "smtp-secret-pw-123"
WA_TOKEN = "EAAG-wa-secret-token"


class FakeSmtp:
    sent: list = []
    refuse: set[str] = set()
    logins: list = []

    def __init__(self, cfg, password):
        FakeSmtp.logins.append((cfg.smtp_host, password))

    def send_message(self, msg):
        if not str(msg["To"].addresses[0].addr_spec).isascii():  # like a server without SMTPUTF8
            raise smtplib.SMTPNotSupportedError("no SMTPUTF8")
        if msg["To"].addresses[0].addr_spec in FakeSmtp.refuse:
            raise smtplib.SMTPRecipientsRefused({msg["To"]: (550, b"no such user")})
        FakeSmtp.sent.append(msg)

    def quit(self):
        pass


@pytest.fixture(autouse=True)
def fakes(monkeypatch):
    FakeSmtp.sent, FakeSmtp.refuse, FakeSmtp.logins = [], set(), []
    monkeypatch.setattr(outbox, "smtp_connect", FakeSmtp)
    calls: list = []

    def post(url, token, payload):
        calls.append((url, token, payload))
        if payload["to"].endswith("0000"):
            return 400, {"error": {"code": 131026, "message": "Receiver is incapable"}}
        return 200, {"messages": [{"id": f"wamid.{len(calls)}"}]}

    monkeypatch.setattr(outbox, "http_post", post)
    monkeypatch.setattr(worker, "THROTTLE_SCALE", 0.0)
    from app import messages

    messages.TEST_THROTTLE.clear()
    yield calls
    assert worker.wait(10)


def setup_mail(admin):
    r = admin.patch("/api/v1/messages/settings", json={
        "smtp_host": "mail.example.org", "smtp_user": "verein", "smtp_password": SMTP_PASSWORD,
        "sender_address": "info@tsv.example.org"})
    assert r.status_code == 200, r.text
    return r.json()


def club(admin):
    """Football (U12 group) with a child with two parents, a grown-up, and a member who left; a member outside."""
    dep = admin.post("/api/v1/departments", json={"name": "Fußball"}).json()
    u12 = admin.post("/api/v1/groups", json={"name": "U12", "department_id": dep["id"]}).json()

    def member(first, **kw):
        body = {"first_name": first, "last_name": kw.pop("last", "Muster"), "joined_on": "2020-01-01", **kw}
        r = admin.post("/api/v1/members", json=body)
        assert r.status_code == 200, r.text
        return r.json()

    parents = [
        {"kind": "guardian", "name": "Eva Muster", "email": "eva@example.org", "phone": "0170 1111111",
         "whatsapp_on": "2026-01-01"},
        {"kind": "guardian", "name": "Paul Muster", "phone": "+49 (0)171 2222222"},  # no WhatsApp consent, no mail
        {"kind": "emergency", "name": "Oma", "email": "oma@example.org", "receives_messages": False},
    ]
    in_u12 = [{"group_id": u12["id"]}]
    deps = [{"department_id": dep["id"], "joined_on": "2020-01-01"}]
    max_ = member("Max", groups=in_u12, departments=deps, contacts=parents, language="en")
    lisa = member("Lisa", groups=in_u12, departments=deps, contacts=parents[:1])  # same mother
    tom = member("Tom", last="Groß", groups=[{"group_id": u12["id"], "role": "coach"}], email="tom@example.org",
                 phone="0221 123456", whatsapp_on="2026-01-01")  # a landline: no WhatsApp
    gone = member("Ex", groups=in_u12, email="ex@example.org", left_on="2021-12-31")
    other = member("Ida", last="Anders", email="ida@example.org", phone="+43 660 1234567", whatsapp_on="2026-02-01")
    return {"dep": dep, "u12": u12, "max": max_, "lisa": lisa, "tom": tom, "gone": gone, "other": other}


def compose(kind, ids=(), route="both", **kw):
    return {"audience": {"kind": kind, "ids": list(ids)}, "route": route, "kind": kw.pop("msg_kind", "info"),
            "subject": "Training", "body": "Training fällt aus.\nBis Donnerstag!", **kw}


# --- phone numbers ------------------------------------------------------------------------------------------------

@pytest.mark.parametrize(("raw", "country", "expected"), [
    ("0170 1234567", "DE", "491701234567"),
    ("+49 (0)170 123-4567", "DE", "491701234567"),
    ("0049 170 1234567", "DE", "491701234567"),
    ("+43 660 1234567", "DE", "436601234567"),
    ("0660 1234567", "AT", "436601234567"),
    ("06 12345678", "NL", "31612345678"),
    ("0612 345678", "ZZ", None),  # unknown country: needs a +
    ("12", "DE", None),
    ("", "DE", None),
])
def test_international(raw, country, expected):
    assert phones.international(raw, country) == expected


def test_mobile():
    assert phones.is_mobile("491701234567") and not phones.is_mobile("49221123456")
    assert phones.is_mobile("436601234567")


# --- recipients -----------------------------------------------------------------------------------------------------

def test_preview_group_contacts_and_consent(admin):
    c = club(admin)
    setup_mail(admin)
    r = admin.post("/api/v1/messages/preview", json=compose("group", [c["u12"]["id"]]))
    assert r.status_code == 200, r.text
    p = r.json()
    by_name = {x["name"]: x for x in p["people"]}
    # today's members only (Ex left), contacts once (Eva is the mother of both), no contact who does not receive
    assert set(by_name) == {"Max Muster", "Lisa Muster", "Tom Groß", "Eva Muster", "Paul Muster"}
    assert by_name["Eva Muster"]["about"] == ["Lisa Muster", "Max Muster"] or \
        sorted(by_name["Eva Muster"]["about"]) == ["Lisa Muster", "Max Muster"]
    assert by_name["Eva Muster"]["whatsapp"] == "+491701111111" and by_name["Eva Muster"]["email"]
    assert by_name["Paul Muster"]["missing"] == ["no_email", "no_whatsapp_consent"]
    assert not by_name["Paul Muster"]["reachable"]
    assert "not_mobile" in by_name["Tom Groß"]["missing"] and by_name["Tom Groß"]["email"]
    assert by_name["Max Muster"]["missing"] == ["no_email", "no_whatsapp_consent"]
    assert p["email_count"] == 2 and p["whatsapp_count"] == 1
    assert p["unreachable"] == 3 and p["audience_names"] == ["U12"]
    # without contacts
    body = compose("group", [c["u12"]["id"]])
    body["audience"]["contacts"] = False
    names = {x["name"] for x in admin.post("/api/v1/messages/preview", json=body).json()["people"]}
    assert names == {"Max Muster", "Lisa Muster", "Tom Groß"}


def test_audiences(admin):
    c = club(admin)
    names = lambda r: {x["name"] for x in r.json()["people"] if not x["contact_id"]}  # noqa: E731
    dep = admin.post("/api/v1/messages/preview", json=compose("department", [c["dep"]["id"]]))
    assert names(dep) == {"Max Muster", "Lisa Muster"}
    whole = admin.post("/api/v1/messages/preview", json=compose("club"))
    assert names(whole) == {"Max Muster", "Lisa Muster", "Tom Groß", "Ida Anders"}
    chosen = admin.post("/api/v1/messages/preview", json=compose("members", [c["gone"]["id"], c["other"]["id"]]))
    assert names(chosen) == {"Ex Muster", "Ida Anders"}  # chosen by hand: taken as chosen
    assert admin.post("/api/v1/messages/preview", json=compose("group", [999])).json()["code"] == "unknown_group"
    assert admin.post("/api/v1/messages/preview", json=compose("members", [])).json()["code"] == "unknown_member"


# --- sending --------------------------------------------------------------------------------------------------------

def test_send_email_in_background_with_language(admin):
    c = club(admin)
    assert admin.post("/api/v1/messages", json=compose("group", [c["u12"]["id"]])).json()["code"] == \
        "email_not_set_up"
    setup_mail(admin)
    FakeSmtp.refuse = {"tom@example.org"}
    r = admin.post("/api/v1/messages", json=compose("group", [c["u12"]["id"]]), headers={"Accept-Language": "de"})
    assert r.status_code == 200, r.text
    sent = r.json()
    assert sent["job"]["status"] in ("queued", "running", "done") and sent["job"]["total"] == 2
    assert worker.wait(10)
    job = admin.get(f"/api/v1/jobs/{sent['job']['id']}").json()
    assert job["status"] == "done" and job["done"] == 1 and job["failed"] == 1
    detail = admin.get(f"/api/v1/messages/{sent['id']}").json()
    status = {(x["name"], x["channel"]): x for x in detail["recipients"]}
    assert status[("Eva Muster", "email")]["status"] == "sent"
    assert status[("Tom Groß", "email")]["status"] == "failed"
    assert "550" in status[("Tom Groß", "email")]["error"]
    # Eva gets one e-mail for both children; the footer in the language of her first child (Lisa: none, so the
    # sender's language, German here)
    assert len(FakeSmtp.sent) == 1
    mail = FakeSmtp.sent[0]
    assert mail["To"].addresses[0].addr_spec == "eva@example.org" and mail["Subject"] == "Training"
    text = mail.get_body(("plain",)).get_content()
    assert "Training fällt aus." in text and "als Kontakt von Lisa Muster, Max Muster" in text
    assert FakeSmtp.logins == [("mail.example.org", SMTP_PASSWORD)]
    # WhatsApp without club number: to send by hand, with a wa.me link carrying the text
    wa = status[("Eva Muster", "whatsapp")]
    assert wa["status"] == "open" and wa["address"] == "+491701111111"
    assert detail["whatsapp_text"] == "*Training*\n\nTraining fällt aus.\nBis Donnerstag!" and detail["link_text"]
    assert detail["counts"] == {"sent": 1, "failed": 1, "open": 1}
    # tick off by hand
    mark = admin.post(f"/api/v1/messages/{sent['id']}/recipients/{wa['id']}", json={"status": "done"}).json()
    assert mark["status"] == "done" and mark["sent_at"] and mark["id"] == wa["id"]
    email_row = status[("Eva Muster", "email")]
    r = admin.post(f"/api/v1/messages/{sent['id']}/recipients/{email_row['id']}", json={"status": "done"})
    assert r.json()["code"] == "not_by_hand"
    # continue: the failed one again
    FakeSmtp.refuse = set()
    again = admin.post(f"/api/v1/messages/{sent['id']}/resume").json()
    assert again["job"]["total"] == 1
    assert worker.wait(10)
    detail = admin.get(f"/api/v1/messages/{sent['id']}").json()
    assert detail["counts"] == {"sent": 2, "done": 1}
    assert admin.post(f"/api/v1/messages/{sent['id']}/resume").json()["code"] == "nothing_to_send"
    log = admin.get("/api/v1/messages").json()
    assert log["total"] == 1 and log["items"][0]["audience_names"] == ["U12"]


def test_whatsapp_over_club_number(admin, fakes):
    c = club(admin)
    admin.patch("/api/v1/members/" + str(c["other"]["id"]), json={"phone": "+43 660 0000"})  # Meta refuses it
    r = admin.post("/api/v1/messages", json=compose("club", route="whatsapp"))
    assert r.status_code == 200  # by hand needs no setup
    admin.patch("/api/v1/messages/settings", json={"whatsapp_mode": "api"})
    r = admin.post("/api/v1/messages", json=compose("club", route="whatsapp"))
    assert r.json()["code"] == "whatsapp_not_set_up"
    admin.patch("/api/v1/messages/settings", json={"whatsapp_phone_number_id": "1234567890",
                                                   "whatsapp_token": WA_TOKEN, "whatsapp_template": "club_news",
                                                   "whatsapp_template_language": "de"})
    sent = admin.post("/api/v1/messages", json=compose("club", route="whatsapp")).json()
    assert worker.wait(10)
    detail = admin.get(f"/api/v1/messages/{sent['id']}").json()
    assert detail["counts"] == {"sent": 1, "failed": 1}
    url, token, payload = fakes[0]
    assert url == f"https://graph.facebook.com/{outbox.GRAPH_API_VERSION}/1234567890/messages" and token == WA_TOKEN
    assert payload["type"] == "template" and payload["template"]["name"] == "club_news"
    param = payload["template"]["components"][0]["parameters"][0]["text"]
    assert "\n" not in param and "Training fällt aus." in param
    assert payload["template"]["language"]["code"] == "de"  # the template's language as set
    failed = next(x for x in detail["recipients"] if x["status"] == "failed")
    assert "131026" in failed["error"]


def test_fatal_error_stops_and_cancel(admin):
    club(admin)
    setup_mail(admin)

    class Refusing(FakeSmtp):
        def __init__(self, cfg, password):
            raise smtplib.SMTPAuthenticationError(535, b"bad credentials")

    import app.outbox as ob
    ob.smtp_connect = Refusing
    try:
        sent = admin.post("/api/v1/messages", json=compose("club", route="email")).json()
        assert worker.wait(10)
    finally:
        ob.smtp_connect = FakeSmtp
    job = admin.get(f"/api/v1/jobs/{sent['job']['id']}").json()
    assert job["status"] == "failed" and "535" in job["error"]
    detail = admin.get(f"/api/v1/messages/{sent['id']}").json()
    assert detail["counts"] == {"failed": 1, "pending": 2}  # the rest waits for "Continue"
    # cancelling a job that is not running changes nothing; delete works
    assert admin.post(f"/api/v1/messages/{sent['id']}/cancel").status_code == 200
    assert admin.delete(f"/api/v1/messages/{sent['id']}").json() == {"ok": True}
    with db.session() as s:
        assert s.scalars(select(Job)).all() == []


ENOUGH = (452, b"4.4.5 Maximum number of messages per session exceeded.")


@pytest.mark.parametrize("refusal", [
    smtplib.SMTPDataError(*ENOUGH),  # Stalwart 1.3.2
    smtplib.SMTPSenderRefused(*ENOUGH, "a@b.example"), smtplib.SMTPRecipientsRefused({"c@d.example": ENOUGH})])
def test_a_server_that_takes_few_messages_per_connection(admin, monkeypatch, refusal):
    """Stalwart answers "452 4.4.5" to the 11th message of a connection: a new connection takes it, once. Other
    servers may say so at another command."""
    opened: list = []
    limit = [0]

    class Limited(FakeSmtp):
        def __init__(self, cfg, password):
            opened.append(0)

        def send_message(self, msg):
            if opened[-1] == limit[0]:
                raise refusal
            opened[-1] += 1
            super().send_message(msg)

    club(admin)
    setup_mail(admin)
    monkeypatch.setattr(outbox, "smtp_connect", Limited)
    # on a fresh connection it is no question of the connection: only this recipient, or trouble for everyone
    stuck = ({"failed": 3}, [0]) if isinstance(refusal, smtplib.SMTPRecipientsRefused) else \
        ({"failed": 1, "pending": 2}, [0])
    for limit[0], (counts, connections) in ((2, ({"sent": 3}, [2, 1])), (0, stuck)):
        opened.clear()
        sent = admin.post("/api/v1/messages", json=compose("club", route="email")).json()
        assert worker.wait(10)
        assert admin.get(f"/api/v1/messages/{sent['id']}").json()["counts"] == counts
        assert opened == connections


def test_interrupted_jobs_are_marked_on_start(admin):
    c = club(admin)
    setup_mail(admin)
    with db.session(write=True) as s:
        s.add(Job(kind="message", target_id=1, status="running", total=3))
    from tests.conftest import make_client

    make_client()  # a new start
    with db.session() as s:
        assert s.scalars(select(Job.status)).all() == ["interrupted"]
    assert c


def test_texts_cleared_after_retention(admin):
    c = club(admin)
    setup_mail(admin)
    sent = admin.post("/api/v1/messages", json=compose("members", [c["other"]["id"]])).json()
    assert worker.wait(10)
    from app import messages
    from app.models import Message

    with db.session(write=True) as s:
        s.get(Message, sent["id"]).created_at = "2020-01-01T00:00:00+00:00"
    messages.clear_old_texts()
    detail = admin.get(f"/api/v1/messages/{sent['id']}").json()
    assert detail["body"] == "" and detail["body_cleared"] and detail["subject"] == "Training"
    assert all(x["address"] == "" and x["error"] in ("", "text_gone") for x in detail["recipients"])
    assert admin.post(f"/api/v1/messages/{sent['id']}/resume").json()["code"] == "message_text_gone"


# --- security and module ------------------------------------------------------------------------------------------

def test_secrets_never_answered_or_logged(admin):
    out = setup_mail(admin)
    out2 = admin.patch("/api/v1/messages/settings", json={"whatsapp_token": WA_TOKEN}).json()
    for answer in (out, out2, admin.get("/api/v1/messages/settings").json()):
        text = json.dumps(answer)
        assert SMTP_PASSWORD not in text and WA_TOKEN not in text
    assert out2["has_smtp_password"] and out2["has_whatsapp_token"]
    with db.session() as s:
        stored = s.get(Setting, "messages").value
        audit = json.dumps([(a.command, a.target, a.detail) for a in s.scalars(select(AuditLog))])
    assert SMTP_PASSWORD not in stored and WA_TOKEN not in stored
    assert SMTP_PASSWORD not in audit and WA_TOKEN not in audit
    assert "smtp_password" in audit  # the field name only
    # sending: the audit names fields, never the text
    c = club(admin)
    admin.post("/api/v1/messages", json=compose("members", [c["other"]["id"]], route="email"))
    with db.session() as s:
        entry = s.scalars(select(AuditLog).where(AuditLog.command == "message_send")).one()
    assert "fällt" not in entry.detail and json.loads(entry.detail)["fields"] == [
        "audience", "body", "kind", "route", "subject"]
    # removing the password
    assert not admin.patch("/api/v1/messages/settings", json={"smtp_password": ""}).json()["has_smtp_password"]


def test_test_message_and_module_off(admin, fakes):
    setup_mail(admin)
    r = admin.post("/api/v1/messages/settings/test", json={"channel": "email", "to": "me@example.org"})
    assert r.json() == {"ok": True} and FakeSmtp.sent[0]["To"].addresses[0].addr_spec == "me@example.org"
    FakeSmtp.refuse = {"no@example.org"}
    r = admin.post("/api/v1/messages/settings/test", json={"channel": "email", "to": "no@example.org"})
    assert r.status_code == 502 and r.json()["code"] == "send_failed"
    r = admin.post("/api/v1/messages/settings/test", json={"channel": "whatsapp", "to": "0170 1"})
    assert r.json()["code"] == "whatsapp_by_hand"
    # the test is not a write, but still needs the CSRF header
    r = admin.post("/api/v1/messages/settings/test", json={"channel": "email", "to": "me@example.org"},
                   headers={"X-Vereinsheim": ""})
    assert r.status_code == 403
    admin.patch("/api/v1/club/modules", json={"messages": False})
    assert admin.get("/api/v1/messages").json()["code"] == "module_off"
