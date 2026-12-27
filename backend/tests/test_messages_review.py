"""Messages after the review of step 4b: bad recipients, consent at sending time, shared addresses, channel choice and
kind of message, unsubscribe links, the worker (round robin, housekeeping, shutdown), a real SMTP exchange."""

import json
import re
import smtplib
import socket
import socketserver
import threading

import pytest
from sqlalchemy import select

from app import config, db, messages, outbox, phones, worker
from app.models import AuditLog, Job, Member, MemberContact, Message, MessageRecipient
from tests.test_messages import SMTP_PASSWORD, WA_TOKEN, FakeSmtp, club, compose, fakes, setup_mail  # noqa: F401


def detail(admin, mid):
    return admin.get(f"/api/v1/messages/{mid}").json()


def rows(d):
    return {(x["name"], x["channel"]): x for x in d["recipients"]}


def setup_api(admin, **extra):
    r = admin.patch("/api/v1/messages/settings", json={
        "whatsapp_mode": "api", "whatsapp_phone_number_id": "1234567890", "whatsapp_token": WA_TOKEN, **extra})
    assert r.status_code == 200, r.text


# --- input checks ---------------------------------------------------------------------------------------------------

def test_control_characters_refused(admin):
    r = admin.post("/api/v1/members", json={"first_name": "Max\nBcc: x@evil.example", "last_name": "M",
                                            "joined_on": "2020-01-01"})
    assert r.status_code == 422
    r = admin.post("/api/v1/members", json={"first_name": "Max", "last_name": "M", "joined_on": "2020-01-01",
                                            "contacts": [{"kind": "guardian", "name": "Eva\tM"}]})
    assert r.status_code == 422
    c = club(admin)
    setup_mail(admin)
    r = admin.post("/api/v1/messages", json=compose("club", subject="Hi\r\nBcc: x@evil.example"))
    assert r.status_code == 422
    r = admin.patch("/api/v1/messages/settings", json={"sender_name": "TSV\nBcc: x@evil.example"})
    assert r.status_code == 422  # was a 500 on the test send
    assert c


def test_whatsapp_token_validated_and_never_in_reasons(admin, monkeypatch):
    for bad in ("abc\ndef", "abc def", 'abc"'):
        r = admin.patch("/api/v1/messages/settings", json={"whatsapp_token": bad})
        assert r.status_code == 422, bad
    assert admin.patch("/api/v1/messages/settings", json={"whatsapp_token": "EAAG.abc-1_2|x"}).status_code == 200

    def broken(url, token, payload):
        raise ValueError(f"Invalid header value {token!r}")

    monkeypatch.setattr(outbox, "http_post", broken)
    cloud = outbox.WhatsAppCloud("1", "EAAG-secret")
    with pytest.raises(outbox.SendError) as exc:
        cloud.send("491701234567", "x", "de")
    assert exc.value.reason == "ValueError" and "secret" not in exc.value.reason


def test_cleartext_login_refused_and_template_language(admin):
    r = admin.patch("/api/v1/messages/settings", json={"smtp_host": "mail.example.org", "smtp_security": "none",
                                                       "smtp_user": "verein"})
    assert r.json()["code"] == "smtp_cleartext_login"
    r = admin.patch("/api/v1/messages/settings", json={"smtp_host": "localhost", "smtp_security": "none",
                                                       "smtp_user": "verein"})
    assert r.status_code == 200
    r = admin.patch("/api/v1/messages/settings", json={"whatsapp_template": "club_news"})
    assert r.json()["code"] == "template_language_required"
    out = admin.patch("/api/v1/messages/settings", json={"whatsapp_template": "club_news",
                                                         "whatsapp_template_language": "de"}).json()
    assert out["whatsapp_api_version"] == "" and out["whatsapp_api_version_default"] == outbox.GRAPH_API_VERSION


def test_test_send_audited_and_limited(admin):
    setup_mail(admin)
    for _ in range(messages.TEST_LIMIT):
        assert admin.post("/api/v1/messages/settings/test", json={"channel": "email", "to": "me@example.org"}) \
            .json() == {"ok": True}
    r = admin.post("/api/v1/messages/settings/test", json={"channel": "email", "to": "me@example.org"})
    assert r.status_code == 429
    with db.session() as s:
        entries = s.scalars(select(AuditLog).where(AuditLog.command == "message_settings_test")).all()
    assert len(entries) == messages.TEST_LIMIT
    assert "me@example.org" not in entries[0].detail and json.loads(entries[0].detail)["fields"] == ["channel", "to"]


def test_connection_errors_are_generic(admin, monkeypatch):
    setup_mail(admin)

    def unreachable(cfg, password):
        raise OSError("220 evil.example ESMTP banner with secrets")

    monkeypatch.setattr(outbox, "smtp_connect", unreachable)
    r = admin.post("/api/v1/messages/settings/test", json={"channel": "email", "to": "me@example.org"},
                   headers={"Accept-Language": "de"})
    assert r.status_code == 502 and "banner" not in r.text and "keine Verbindung" in r.json()["detail"]


# --- bad recipients -------------------------------------------------------------------------------------------------

def test_one_bad_recipient_does_not_block_the_job(admin):
    c = club(admin)
    setup_mail(admin)
    with db.session(write=True) as s:
        tom = s.get(Member, c["tom"]["id"])
        tom.email = 'tom"@example.org'  # old data that cannot be an address
        tom.first_name = "Tom\r\nBcc: x@evil.example"
        ida = s.get(Member, c["other"]["id"])
        ida.email = "ida@bücher.example"  # IDN domain
        eva = s.scalars(select(MemberContact).where(MemberContact.name == "Eva Muster")).first()
        eva.email = "jörg@example.org"  # non-ASCII local part; the fake server has no SMTPUTF8
    sent = admin.post("/api/v1/messages", json=compose("club", route="email")).json()
    assert worker.wait(10)
    d = detail(admin, sent["id"])
    by = {x["address"]: x for x in d["recipients"]}
    assert by['tom"@example.org']["status"] == "failed" and by['tom"@example.org']["error"] == "bad_address"
    assert by["jörg@example.org"]["status"] == "failed" and by["jörg@example.org"]["error"] == "smtputf8_unsupported"
    assert by["ida@bücher.example"]["status"] == "sent"
    sent_to = [m["To"].addresses[0].addr_spec for m in FakeSmtp.sent]
    assert "ida@xn--bcher-kva.example" in sent_to and not any("jörg" in a for a in sent_to)
    assert d["job"]["status"] == "done"


class _SmtpHandler(socketserver.StreamRequestHandler):
    """Just enough SMTP for smtplib: EHLO (SMTPUTF8 if the server says so), MAIL, RCPT, DATA, RSET, QUIT."""

    def handle(self):
        server = self.server
        self.wfile.write(b"220 test ESMTP\r\n")
        while line := self.rfile.readline():
            cmd = line.decode("utf-8", "replace").strip()
            verb = cmd.split(" ", 1)[0].upper()
            if verb == "EHLO":
                ext = [b"250-test", b"250-8BITMIME"] + ([b"250-SMTPUTF8"] if server.utf8 else []) + [b"250 OK"]
                self.wfile.write(b"\r\n".join(ext) + b"\r\n")
            elif verb in ("MAIL", "RCPT"):
                server.log.append(cmd.upper().split(":", 1)[0] + ":" + cmd.split(":", 1)[1])
                self.wfile.write(b"250 OK\r\n")
            elif verb == "DATA":
                self.wfile.write(b"354 go\r\n")
                data = b""
                while (chunk := self.rfile.readline()) not in (b".\r\n", b""):
                    data += chunk
                server.data.append(data)
                self.wfile.write(b"250 2.0.0 queued\r\n")
            elif verb == "QUIT":
                self.wfile.write(b"221 bye\r\n")
                return
            else:
                self.wfile.write(b"250 OK\r\n")


@pytest.fixture
def smtp_server():
    srv = socketserver.ThreadingTCPServer(("127.0.0.1", 0), _SmtpHandler)
    srv.daemon_threads = True
    srv.utf8, srv.log, srv.data = False, [], []
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield srv
    srv.shutdown()
    srv.server_close()


class _Cfg:
    smtp_security, smtp_user = "none", ""

    def __init__(self, port):
        self.smtp_host, self.smtp_port = "127.0.0.1", port


def test_real_smtp_exchange(smtp_server, monkeypatch):
    monkeypatch.setattr(outbox, "smtp_connect", outbox._connect)
    cfg = _Cfg(smtp_server.server_address[1])
    mailer = outbox.Mailer(cfg, "")
    try:
        mailer.send(outbox.email("info@tsv.example", "TSV\nX", "ida@bücher.example", "Ida", "Hallo\r\nBcc: x",
                                 "Grüße"))
        with pytest.raises(outbox.SendError) as exc:
            mailer.send(outbox.email("info@tsv.example", "TSV", "jörg@example.org", "Jörg", "Hallo", "Grüße"))
        assert exc.value.reason == "smtputf8_unsupported" and not exc.value.fatal
    finally:
        mailer.close()
    assert "RCPT TO:<ida@xn--bcher-kva.example>" in smtp_server.log
    data = smtp_server.data[0]
    assert b"\r\nBcc:" not in data and b"Content-Transfer-Encoding: quoted-printable" in data
    assert b"Subject: Hallo Bcc: x" in data
    smtp_server.utf8 = True
    mailer = outbox.Mailer(cfg, "")
    try:
        mailer.send(outbox.email("info@tsv.example", "TSV", "jörg@example.org", "Jörg", "Hallo", "Grüße"))
    finally:
        mailer.close()
    assert any(line.startswith("MAIL") and "SMTPUTF8" in line.upper() for line in smtp_server.log)
    assert "RCPT TO:<jörg@example.org>" in smtp_server.log


def test_connect_closes_socket_on_failed_login(smtp_server, monkeypatch):
    closed = []
    real_close = smtplib.SMTP.close
    monkeypatch.setattr(smtplib.SMTP, "close", lambda self: (closed.append(1), real_close(self)))
    cfg = _Cfg(smtp_server.server_address[1])
    cfg.smtp_security = "starttls"  # the server offers no STARTTLS
    with pytest.raises(smtplib.SMTPNotSupportedError):
        outbox._connect(cfg, "")
    assert closed
    cfg.smtp_security, cfg.smtp_user, cfg.smtp_host = "none", "verein", "mail.example.org"
    with pytest.raises(outbox.SendError) as exc:
        outbox._connect(cfg, "pw")
    assert exc.value.reason == "smtp_cleartext_login"
    with socket.socket() as probe:  # still listening
        probe.connect(smtp_server.server_address)


# --- shared addresses, channel choice, kind ---------------------------------------------------------------------------

def test_shared_address_named_once_with_member_footer(admin):
    c = club(admin)
    setup_mail(admin)
    admin.patch(f"/api/v1/members/{c['max']['id']}", json={"email": "eva@example.org"})  # Max shares his mother's
    sent = admin.post("/api/v1/messages", json=compose("group", [c["u12"]["id"]], route="email")).json()
    assert worker.wait(10)
    to_eva = [m for m in FakeSmtp.sent if m["To"].addresses[0].addr_spec == "eva@example.org"]
    assert len(to_eva) == 1
    text = to_eva[0].get_body(("plain",)).get_content()
    # Eva (contact of Lisa, met first) and Max (a member) share it: the member footer, naming the others
    assert "as a member of" in text and "Also for: Lisa Muster, Max Muster" in text
    row = next(x for x in detail(admin, sent["id"])["recipients"] if x["address"] == "eva@example.org")
    assert row["name"] == "Eva Muster" and row["about"] == "Lisa Muster, Max Muster"


def test_channel_choice(admin):
    c = club(admin)
    setup_mail(admin)
    group = [c["u12"]["id"]]

    def people(route):
        r = admin.post("/api/v1/messages/preview", json=compose("group", group, route=route))
        return {x["name"]: x for x in r.json()["people"]}

    else_ = people("whatsapp_else_email")
    assert else_["Eva Muster"]["whatsapp"] and not else_["Eva Muster"]["email"]  # WhatsApp reaches her
    assert else_["Tom Groß"]["email"] and not else_["Tom Groß"]["whatsapp"]  # a landline: e-mail instead
    assert not people("email")["Eva Muster"]["whatsapp"]
    assert not people("whatsapp")["Tom Groß"]["email"]
    sent = admin.post("/api/v1/messages", json=compose("group", group, route="whatsapp_else_email")).json()
    assert sent["route"] == "whatsapp_else_email"
    assert {(x["name"], x["channel"]) for x in sent["recipients"]} == {("Eva Muster", "whatsapp"),
                                                                       ("Tom Groß", "email")}


def test_info_opt_out_and_unsubscribe_link(admin, monkeypatch):
    monkeypatch.setenv("VH_PUBLIC_URL", "https://tsv.example.org")
    config.settings.cache_clear()
    c = club(admin)
    setup_mail(admin)
    sent = admin.post("/api/v1/messages", json=compose("members", [c["other"]["id"]], route="email")).json()
    assert worker.wait(10)
    text = FakeSmtp.sent[-1].get_body(("plain",)).get_content()
    token = re.search(r"https://tsv\.example\.org/unsubscribe#([\w-]+)", text).group(1)
    page = admin.post("/api/v1/public/unsubscribe/page", json={"token": token}).json()
    assert page == {"first_name": "Ida"}
    assert admin.post("/api/v1/public/unsubscribe/confirm", json={"token": token}).json() == {"ok": True}
    assert admin.post("/api/v1/public/unsubscribe/confirm", json={"token": token}).status_code == 404  # used
    member = admin.get(f"/api/v1/members/{c['other']['id']}").json()
    assert member["info_opt_out"] is True
    info = admin.post("/api/v1/messages/preview", json=compose("members", [c["other"]["id"]])).json()
    assert info["people"][0]["missing"] == ["info_opt_out"] and not info["people"][0]["reachable"]
    duty = admin.post("/api/v1/messages/preview", json=compose("members", [c["other"]["id"]], msg_kind="duty"))
    assert duty.json()["people"][0]["reachable"]
    # an obligatory message has no unsubscribe link
    admin.post("/api/v1/messages", json=compose("members", [c["other"]["id"]], route="email", msg_kind="duty"))
    assert worker.wait(10)
    assert "/unsubscribe#" not in FakeSmtp.sent[-1].get_body(("plain",)).get_content()
    # the member form can switch it back
    admin.patch(f"/api/v1/members/{c['other']['id']}", json={"info_opt_out": False})
    assert admin.get(f"/api/v1/members/{c['other']['id']}").json()["info_opt_out"] is False
    assert sent


# --- consent at sending time ----------------------------------------------------------------------------------------

def test_consent_withdrawn_before_sending(admin, fakes, monkeypatch):  # noqa: F811
    c = club(admin)
    setup_api(admin)
    held: list[int] = []
    real_put = worker._put
    monkeypatch.setattr(worker, "_put", held.append)  # hold the job back
    sent = admin.post("/api/v1/messages", json=compose("club", route="whatsapp")).json()
    with db.session(write=True) as s:
        s.get(Member, c["other"]["id"]).whatsapp_on = None  # Ida withdraws
    monkeypatch.setattr(worker, "_put", real_put)
    for item in held:
        worker._put(item)
    assert worker.wait(10)
    d = rows(detail(admin, sent["id"]))
    assert d[("Ida Anders", "whatsapp")]["status"] == "skipped"
    assert d[("Ida Anders", "whatsapp")]["error"] == "no_whatsapp_consent"
    assert d[("Eva Muster", "whatsapp")]["status"] == "sent"
    assert [p["to"] for _, _, p in fakes] == ["491701111111"]


def test_by_hand_link_gone_after_withdrawal(admin):
    c = club(admin)
    sent = admin.post("/api/v1/messages", json=compose("group", [c["u12"]["id"]], route="whatsapp")).json()
    eva = rows(sent)[("Eva Muster", "whatsapp")]
    assert eva["status"] == "open"
    with db.session(write=True) as s:
        for contact in s.scalars(select(MemberContact).where(MemberContact.name == "Eva Muster")):
            contact.receives_messages = False
    now = rows(detail(admin, sent["id"]))[("Eva Muster", "whatsapp")]
    assert now["status"] == "skipped" and now["error"] == "not_receiving"
    r = admin.post(f"/api/v1/messages/{sent['id']}/recipients/{eva['id']}", json={"status": "opened"})
    assert r.json()["code"] == "recipient_gone"


# --- template, errors that hit everyone, cancel and delete --------------------------------------------------------

def test_template_text_too_long_blocks(admin):
    club(admin)
    setup_api(admin, whatsapp_template="club_news", whatsapp_template_language="de")
    body = compose("club", route="whatsapp", body="x" * 1000)
    p = admin.post("/api/v1/messages/preview", json=body).json()
    assert "template_text_long" in p["blocking"]
    r = admin.post("/api/v1/messages", json=body)
    assert r.status_code == 400 and r.json()["code"] == "template_text_long"


def test_server_error_stops_the_job(admin, monkeypatch):
    club(admin)
    setup_api(admin)
    monkeypatch.setattr(outbox, "http_post", lambda url, token, payload: (503, {}))
    sent = admin.post("/api/v1/messages", json=compose("club", route="whatsapp")).json()
    assert worker.wait(10)
    d = detail(admin, sent["id"])
    assert d["job"]["status"] == "failed" and d["job"]["error_code"] == "send_failed"
    assert d["counts"] == {"failed": 1, "pending": 1}


def test_switching_to_by_hand_stops_api_sends(admin, monkeypatch):
    club(admin)
    setup_api(admin)
    held: list[int] = []
    real_put = worker._put
    monkeypatch.setattr(worker, "_put", held.append)
    sent = admin.post("/api/v1/messages", json=compose("club", route="whatsapp")).json()
    admin.patch("/api/v1/messages/settings", json={"whatsapp_mode": "links"})
    monkeypatch.setattr(worker, "_put", real_put)
    for item in held:
        worker._put(item)
    assert worker.wait(10)
    d = detail(admin, sent["id"])
    assert d["job"]["status"] == "failed" and d["job"]["error_code"] == "whatsapp_not_set_up"
    assert d["counts"] == {"pending": 2}


def test_cancel_then_delete_waits_for_the_job(admin, monkeypatch):
    club(admin)
    setup_mail(admin)
    gate, inside = threading.Event(), threading.Event()

    class Slow(FakeSmtp):
        def send_message(self, msg):
            inside.set()
            assert gate.wait(10)
            super().send_message(msg)

    monkeypatch.setattr(outbox, "smtp_connect", Slow)
    sent = admin.post("/api/v1/messages", json=compose("club", route="email")).json()
    assert inside.wait(10)
    assert admin.post(f"/api/v1/messages/{sent['id']}/cancel").status_code == 200
    r = admin.delete(f"/api/v1/messages/{sent['id']}")
    assert r.json()["code"] == "message_sending"  # still at its recipient
    gate.set()
    assert worker.wait(10)
    d = detail(admin, sent["id"])
    assert d["job"]["status"] == "cancelled" and d["counts"] == {"sent": 1, "pending": 2}
    assert admin.delete(f"/api/v1/messages/{sent['id']}").json() == {"ok": True}


def test_unsure_recipients_need_a_decision(admin):
    c = club(admin)
    setup_mail(admin)
    sent = admin.post("/api/v1/messages", json=compose("members", [c["other"]["id"]], route="email")).json()
    assert worker.wait(10)
    with db.session(write=True) as s:
        s.scalars(select(MessageRecipient)).one().status = "sending"  # the server stopped right while sending
    d = detail(admin, sent["id"])
    assert d["unsure"] == 1 and d["recipients"][0]["status"] == "unsure"
    r = admin.post(f"/api/v1/messages/{sent['id']}/resume")
    assert r.json()["code"] == "message_unsure"
    before = len(FakeSmtp.sent)
    r = admin.post(f"/api/v1/messages/{sent['id']}/resume", json={"unsure": "skip"})
    assert r.status_code == 200 and r.json()["job"]["status"] == "done"  # counted as sent: no new job
    assert detail(admin, sent["id"])["counts"] == {"sent": 1} and len(FakeSmtp.sent) == before


def test_list_without_texts_and_paging(admin):
    c = club(admin)
    for _ in range(3):
        admin.post("/api/v1/messages", json=compose("group", [c["u12"]["id"]], route="whatsapp"))
    page = admin.get("/api/v1/messages", params={"limit": 2, "offset": 2}).json()
    assert page["total"] == 3 and len(page["items"]) == 1
    assert "body" not in page["items"][0] and "whatsapp_text" not in page["items"][0]


# --- the worker -----------------------------------------------------------------------------------------------------

def test_jobs_take_turns_and_stop_on_shutdown(admin, monkeypatch):
    order: list[tuple[int, int]] = []

    @worker.handler("test")
    def handler(run):
        for i in range(3):
            yield worker.Step("lane", 0.0)
            order.append((run.job_id, i))

    held: list[int] = []
    real_put = worker._put
    monkeypatch.setattr(worker, "_put", held.append)
    with db.session(write=True) as s:
        jobs = [Job(kind="test", total=3), Job(kind="test", total=3)]
        s.add_all(jobs)
        s.flush()
        ids = [j.id for j in jobs]
    monkeypatch.setattr(worker, "_put", real_put)
    # both queued before the worker takes the first step
    worker._queue.put(ids[0])
    worker._queue.put(ids[1])
    worker._put(worker._HOUSEKEEP)
    assert worker.wait(10)
    assert sorted(order) == [(i, n) for i in ids for n in range(3)]
    who = [j for j, _ in order]
    assert who not in ([ids[0]] * 3 + [ids[1]] * 3, [ids[1]] * 3 + [ids[0]] * 3)  # interleaved, not one after another

    @worker.handler("slow")
    def slow(run):
        while True:
            yield worker.Step("slow", 3600.0)

    monkeypatch.setattr(worker, "THROTTLE_SCALE", 1.0)
    with db.session(write=True) as s:
        job = Job(kind="slow", total=1)
        s.add(job)
        s.flush()
        slow_id = job.id
    worker._put(slow_id)
    for _ in range(100):
        with db.session() as s:
            if s.get(Job, slow_id).status == "running":
                break
        threading.Event().wait(0.05)
    worker.shutdown(10)
    with db.session() as s:
        assert s.get(Job, slow_id).status == "interrupted"
    worker.start()  # the worker can start again after a stop
    assert worker.wait(10)


def test_housekeeping_on_fresh_start(admin):
    with db.session(write=True) as s:
        s.add(Message(audience_kind="club", channels="email", subject="Old", body="secret text",
                      created_at="2020-01-01T00:00:00+00:00"))
    from tests.conftest import make_client

    make_client()  # a new start: housekeeping runs without any message being sent
    assert worker.wait(10)
    with db.session() as s:
        m = s.scalars(select(Message)).one()
        assert m.body == "" and m.body_cleared_at


# --- phone numbers --------------------------------------------------------------------------------------------------

@pytest.mark.parametrize(("raw", "country", "expected"), [
    ("43 664 1234567", "AT", "436641234567"),  # the calling code without + or 00
    ("49 170 1234567", "DE", "491701234567"),
    ("+49 0170 1234567", "DE", "491701234567"),  # trunk zero after the calling code
    ("0049 (0)170 1234567", "DE", "491701234567"),
    ("+49 (0)170 1234567", "DE", "491701234567"),
    ("+39 06 1234 5678", "DE", "390612345678"),  # Italy keeps its zero
    ("+49 １７０ 1234567", "DE", None),  # other digits are not read: too short then
    ("+49 170 12", "DE", None),  # implausibly short
    ("+49 170 1234567890123", "DE", None),  # too long
    ("0170 123", "DE", None),
    ("170 1234567", "DE", "491701234567"),
])
def test_phone_table(raw, country, expected):
    assert phones.international(raw, country) == expected


def test_footer_of_a_club_whose_name_ends_in_a_stop_has_one_stop():
    for as_member, about in ((True, ""), (False, "Mia Muster")):
        text = messages.footer("de", "TSV Muster e.V.", about, as_member)
        assert "e.V." in text and "e.V.." not in text
