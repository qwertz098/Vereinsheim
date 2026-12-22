"""Payment requests and reminders by WhatsApp as a text (Kristian, 2026-12-21: "Ja, als Text"): from one's own phone
with a link per recipient, or over the club's number."""

import json

import pytest

from app import db, messages, worker
from app.models import MessageRecipient

from .test_currency import CH_CLUB, chf_club, final_run
from .test_messages import WA_TOKEN, FakeSmtp, fakes, setup_mail  # noqa: F401
from .test_payments import by_payer
from .test_roles import _account

API = "/api/v1"
CONSENT = "2026-01-01"


@pytest.fixture
def run(admin):
    """Anna (German) and Cleo (English) agreed to WhatsApp, Ben did not; Anna's e-mail address and Cleo's exist."""
    a, b, c = chf_club(admin)
    for m, phone, on in ((a, "+41 79 111 11 11", CONSENT), (b, "+41 79 222 22 22", None),
                         (c, "+41 79 333 33 33", CONSENT)):
        r = admin.patch(f"{API}/members/{m['id']}", json={"phone": phone, **({"whatsapp_on": on} if on else {})})
        assert r.status_code == 200, r.text
    return final_run(admin)


def send(admin, run, **body):
    return admin.post(f"{API}/fees/runs/{run['id']}/requests/send", json={"way": "whatsapp", **body})


def overview(admin, run):
    return admin.get(f"{API}/fees/runs/{run['id']}/requests/overview").json()


def detail(who, message_id):
    r = who.get(f"{API}/messages/{message_id}")
    assert r.status_code == 200, r.text
    return r.json()


def rows(d):
    return {r["name"]: r for r in d["recipients"]}


def tick(admin, message_id, recipient, status="done"):
    return admin.post(f"{API}/messages/{message_id}/recipients/{recipient['id']}", json={"status": status})


def setup_api(admin, **extra):
    r = admin.patch(f"{API}/messages/settings", json={
        "whatsapp_mode": "api", "whatsapp_phone_number_id": "1234567890", "whatsapp_token": WA_TOKEN, **extra})
    assert r.status_code == 200, r.text


# --- requests --------------------------------------------------------------------------------------------------------

def test_requests_from_ones_own_phone(admin, run, fakes):  # noqa: F811
    before = overview(admin, run)
    assert before["whatsapp_ready"] and before["whatsapp_mode"] == "links"
    assert (before["whatsapp_not_sent"], before["without_whatsapp"]) == (2, 1)
    sent = send(admin, run).json()
    assert (sent["whatsapp"], sent["without_whatsapp"], sent["emails"], sent["without_email"]) == (2, 1, 0, 0)
    d = detail(admin, sent["message_id"])
    assert d["kind"] == "duty" and d["whatsapp_mode"] == "links" and d["job"] is None
    assert d["own_texts"] and d["whatsapp_text"] == ""  # no text for everyone that could be sent by mistake
    got = rows(d)
    anna, cleo = got["Anna Muster"], got["Cleo Muster"]
    assert anna["text"].startswith("*Zahlungsaufforderung") and cleo["text"].startswith("*Payment request")
    for part in ("CHF\u00a0120.00", "CH93 0076 2011 6238 5295 7", CH_CLUB["creditor_name"], "Referenz: RF"):
        assert part in anna["text"]
    assert "PDF" not in anna["text"] and "QR" not in anna["text"] and anna["link_text"]
    assert anna["text"].split("RF")[-1] != cleo["text"].split("RF")[-1]  # each their own reference
    assert not fakes  # nothing goes to Meta
    after = overview(admin, run)
    assert after["whatsapp_not_sent"] == 0 and after["not_sent"] == 0
    assert {x["payer_name"]: (x["sent"], x["by_hand"]) for x in after["items"]} == {
        "Anna Muster": (1, 1), "Ben Muster": (0, 0), "Cleo Muster": (1, 1)}
    # the page takes over the answer: the text must still be there after opening, and again after a wrong tick
    assert tick(admin, sent["message_id"], anna, "opened").json()["text"] == anna["text"]
    assert tick(admin, sent["message_id"], anna).json()["status"] == "done"
    assert tick(admin, sent["message_id"], anna, "open").json()["text"] == anna["text"]
    tick(admin, sent["message_id"], anna)
    assert {x["by_hand"] for x in overview(admin, run)["items"] if x["payer_name"] == "Anna Muster"} == {0}
    assert send(admin, run).json()["code"] == "requests_all_sent"
    assert send(admin, run, again=True).json()["whatsapp"] == 2


def test_cash_payers_are_asked_without_account_data(admin):
    a, _, _ = chf_club(admin)
    admin.patch(f"{API}/members/{a['id']}", json={"phone": "+41 79 111 11 11", "whatsapp_on": CONSENT})
    assert admin.patch(f"{API}/members/{a['id']}/fee", json={"payment_method": "cash"}).status_code == 200
    sent = send(admin, final_run(admin)).json()
    text = rows(detail(admin, sent["message_id"]))["Anna Muster"]["text"]
    assert " bar " in text and "Referenz: RF" in text and "IBAN" not in text


def test_requests_over_the_club_number(admin, run, fakes):  # noqa: F811
    admin.patch(f"{API}/messages/settings", json={"whatsapp_mode": "api"})
    assert not overview(admin, run)["whatsapp_ready"]
    assert send(admin, run).json()["code"] == "whatsapp_not_set_up"
    setup_api(admin)
    sent = send(admin, run).json()
    assert worker.wait(10)
    texts = {payload["to"]: payload["text"]["body"] for _, _, payload in fakes}
    assert set(texts) == {"41791111111", "41793333333"}
    assert "CH93 0076 2011 6238 5295 7" in texts["41791111111"] and "*Payment request" in texts["41793333333"]
    d = detail(admin, sent["message_id"])
    assert d["counts"] == {"sent": 2} and all(r["text"] == "" for r in d["recipients"])


def test_a_text_too_long_for_the_template_fails_alone(admin, run, fakes, monkeypatch):  # noqa: F811
    setup_api(admin, whatsapp_template="club_news", whatsapp_template_language="de")
    monkeypatch.setattr(messages, "TEMPLATE_TEXT_LIMIT", 10)
    sent = send(admin, run).json()
    assert worker.wait(10)
    d = detail(admin, sent["message_id"])
    assert d["counts"] == {"failed": 2} and {r["error"] for r in d["recipients"]} == {"template_text_long"}
    assert not fakes


def test_a_text_too_long_for_a_link(admin, run, monkeypatch):
    monkeypatch.setattr(messages, "LINK_TEXT_LIMIT", 10)
    got = detail(admin, send(admin, run).json()["message_id"])["recipients"]
    assert all(r["text"] and not r["link_text"] for r in got)


def test_module_and_rights(admin, run):
    _, treasurer = _account(admin, "kasse", ["treasurer"])
    assert send(treasurer, run).status_code == 403  # sending needs the right to send messages too
    sent = send(admin, run).json()
    _, messenger = _account(admin, "post", ["messages"])
    seen = detail(messenger, sent["message_id"])
    assert seen["own_texts"] and all(r["text"] == "" for r in seen["recipients"])  # what is owed is for "fees"
    _, both = _account(admin, "beide", ["messages", "treasurer"])
    assert all(r["text"] for r in detail(both, sent["message_id"])["recipients"])
    admin.patch(f"{API}/club/modules", json={"messages": False})
    assert not overview(admin, run)["whatsapp_ready"]
    assert send(admin, run, again=True).status_code >= 400


def test_not_offered_any_more_once_settled_withdrawn_or_cancelled(admin, run):
    sent = send(admin, run).json()
    mid = sent["message_id"]
    got = rows(detail(admin, mid))
    claim = by_payer(admin)["Anna Muster"]
    r = admin.post(f"{API}/payments/claims/{claim['item_id']}/payments", json={"amount_cents": claim["open_cents"]})
    assert r.status_code == 200, r.text
    anna = rows(detail(admin, mid))["Anna Muster"]
    assert (anna["status"], anna["error"], anna["text"]) == ("skipped", "paid_meanwhile", "")
    assert tick(admin, mid, got["Anna Muster"]).json()["code"] == "recipient_gone"
    cleo = got["Cleo Muster"]
    r = admin.patch(f"{API}/members/{cleo['member_id']}", json={"whatsapp_on": None})
    assert r.status_code == 200, r.text
    assert rows(detail(admin, mid))["Cleo Muster"]["error"] == "no_whatsapp_consent"
    assert {x["payer_name"]: x["sent"] for x in overview(admin, run)["items"]}["Cleo Muster"] == 0  # e-mail may follow


def test_a_cancelled_run_takes_its_list_back(admin, run):
    sent = send(admin, run).json()
    r = admin.post(f"{API}/fees/runs/{run['id']}/cancel", json={"reason": "wrong rates"})
    assert r.status_code == 200, r.text
    d = detail(admin, sent["message_id"])
    assert {(r["status"], r["error"], r["text"]) for r in d["recipients"]} == {("skipped", "run_cancelled", "")}


def test_whatsapp_and_email_do_not_ask_twice(admin, run):
    setup_mail(admin)
    send(admin, run)
    r = admin.post(f"{API}/fees/runs/{run['id']}/requests/send", json={})
    assert r.json()["code"] == "requests_all_sent" and not FakeSmtp.sent


# --- reminders -------------------------------------------------------------------------------------------------------

def remind(admin, item_id, level=1):
    return admin.post(f"{API}/payments/reminders", json={"item_ids": [item_id], "level": level, "way": "whatsapp"})


def level_of(admin, item_id):
    return admin.get(f"{API}/payments/claims/{item_id}").json()["reminder_level"]


def test_a_reminder_by_hand_counts_once_ticked_off(admin, run):
    claim = by_payer(admin)["Anna Muster"]
    item = claim["item_id"]
    admin.post(f"{API}/payments/claims/{item}/payments", json={"amount_cents": 2000})
    out = remind(admin, item).json()
    assert out["reminded"] == 1 and out["without_whatsapp"] == 0
    anna = rows(detail(admin, out["message_id"]))["Anna Muster"]
    assert anna["text"].startswith("*Zahlungserinnerung") and "CHF\u00a0100.00" in anna["text"]
    assert level_of(admin, item) == 0
    tick(admin, out["message_id"], anna, "opened")
    assert level_of(admin, item) == 0
    tick(admin, out["message_id"], anna)
    assert level_of(admin, item) == 1
    assert admin.get(f"{API}/payments/claims/{item}").json()["reminders"][0]["way"] == "whatsapp"
    tick(admin, out["message_id"], anna, "open")  # ticked by mistake
    assert level_of(admin, item) == 0
    assert remind(admin, item, 2).json()["code"] == "reminder_needs_first"


def test_a_reminder_over_the_club_number_counts_when_sent(admin, run, fakes):  # noqa: F811
    setup_api(admin)
    item = by_payer(admin)["Anna Muster"]["item_id"]
    out = remind(admin, item).json()
    assert worker.wait(10)
    assert len(fakes) == 1 and fakes[0][2]["text"]["body"].startswith("*Zahlungserinnerung")
    assert level_of(admin, item) == 1 and detail(admin, out["message_id"])["counts"] == {"sent": 1}


def test_a_reminder_nobody_can_get(admin, run):
    ben = by_payer(admin)["Ben Muster"]["item_id"]
    assert remind(admin, ben).json()["code"] == "no_recipients"


# --- own texts, deleting ---------------------------------------------------------------------------------------------

def test_the_clubs_own_text_is_used(admin, run):
    r = admin.patch(f"{API}/club/texts", json={"texts": {
        "pr_mail_fees": {"de": "wir bitten um {amount} für {names}."}}})
    assert r.status_code == 200, r.text
    text = rows(detail(admin, send(admin, run).json()["message_id"]))["Anna Muster"]["text"]
    assert "wir bitten um CHF\u00a0120.00 für Anna Muster." in text


def test_a_deleted_member_leaves_no_text(admin, run):
    sent = send(admin, run).json()
    with db.session(write=True) as s:
        row = s.query(MessageRecipient).filter_by(message_id=sent["message_id"], name="Anna Muster").one()
        messages.forget_member(s, row.member_id)
    d = detail(admin, sent["message_id"])
    assert "Anna" not in json.dumps(d) and sum(1 for r in d["recipients"] if r["text"]) == 1
