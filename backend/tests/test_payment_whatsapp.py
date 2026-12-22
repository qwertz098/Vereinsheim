"""Payment requests and reminders by WhatsApp as a text (Kristian, 2026-12-21: "Ja, als Text"): from one's own phone
with a link per recipient, or over the club's number."""

import json

import pytest

from app import db, demoguard, messages, worker
from app.models import Message, MessageRecipient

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
    assert tick(admin, mid, got["Anna Muster"]).json()["code"] == "request_settled"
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


# --- findings of the review (Fable, 2026-12-22) -----------------------------------------------------------------------

def pay(admin, item_id, cents):
    r = admin.post(f"{API}/payments/claims/{item_id}/payments", json={"amount_cents": cents})
    assert r.status_code == 200, r.text


def held(monkeypatch):
    """Jobs made now wait until the returned function is called."""
    items: list[int] = []
    real = worker._put
    monkeypatch.setattr(worker, "_put", items.append)

    def go():
        monkeypatch.setattr(worker, "_put", real)
        for i in items:
            worker._put(i)
        assert worker.wait(10)

    return go


def test_2_switched_to_by_hand_the_rest_is_listed(admin, run, monkeypatch, fakes):  # noqa: F811
    setup_api(admin)
    go = held(monkeypatch)
    sent = send(admin, run).json()
    admin.patch(f"{API}/messages/settings", json={"whatsapp_mode": "links"})
    go()
    r = admin.post(f"{API}/messages/{sent['message_id']}/resume", json={})
    assert r.status_code == 200, r.text
    assert r.json()["whatsapp_mode"] == "links" and r.json()["counts"] == {"open": 2}
    assert all(x["text"] for x in r.json()["recipients"]) and not fakes


def test_3_an_archived_payer_blocks_nobody(admin, run):
    mid = send(admin, run).json()["message_id"]
    anna = rows(detail(admin, mid))["Anna Muster"]
    with db.session(write=True) as s:
        from app.models import Member

        s.get_one(Member, anna["member_id"]).archived_on = "2026-12-01"
    assert rows(detail(admin, mid))["Anna Muster"]["error"] == "archived"
    seen = overview(admin, run)
    assert seen["without_whatsapp"] == 2 and seen["by_whatsapp"] == 1
    assert send(admin, run, again=True).json()["whatsapp"] == 1
    item = by_payer(admin)["Anna Muster"]["item_id"]
    assert remind(admin, item).json()["code"] == "no_recipients"


def test_4_who_cannot_read_the_text_cannot_tick_it_off(admin, run):
    item = by_payer(admin)["Anna Muster"]["item_id"]
    mid = remind(admin, item).json()["message_id"]
    _, messenger = _account(admin, "post", ["messages"])
    assert tick(messenger, mid, rows(detail(messenger, mid))["Anna Muster"]).status_code == 403
    assert level_of(admin, item) == 0


def test_5_a_tick_stays_once_something_followed(admin, run):
    item = by_payer(admin)["Anna Muster"]["item_id"]
    first = remind(admin, item).json()["message_id"]
    one = rows(detail(admin, first))["Anna Muster"]
    tick(admin, first, one)
    second = remind(admin, item, 2).json()["message_id"]
    two = rows(detail(admin, second))["Anna Muster"]
    tick(admin, second, two)
    assert tick(admin, first, one, "open").json()["code"] == "tick_stays"
    pay(admin, item, 12000)
    assert tick(admin, second, two, "open").json()["code"] == "tick_stays"
    assert len(admin.get(f"{API}/payments/claims/{item}").json()["reminders"]) == 2


def test_5_a_deleted_further_reminder_frees_the_tick(admin, run):
    item = by_payer(admin)["Anna Muster"]["item_id"]
    first = remind(admin, item).json()["message_id"]
    one = rows(detail(admin, first))["Anna Muster"]
    tick(admin, first, one)
    second = remind(admin, item, 2).json()["message_id"]
    assert tick(admin, first, one, "open").json()["code"] == "tick_stays"
    admin.delete(f"{API}/messages/{second}")
    assert tick(admin, first, one, "open").status_code == 200 and level_of(admin, item) == 0


def test_6_one_reminder_of_a_level_waits_at_a_time(admin, run):
    claims = by_payer(admin)
    anna, cleo = claims["Anna Muster"]["item_id"], claims["Cleo Muster"]["item_id"]
    mid = remind(admin, anna).json()["message_id"]
    assert remind(admin, anna).json()["code"] == "reminder_waiting"
    setup_mail(admin)
    r = admin.post(f"{API}/payments/reminders", json={"item_ids": [anna], "way": "email"})
    assert r.json()["code"] == "reminder_waiting"
    both = admin.post(f"{API}/payments/reminders", json={"item_ids": [anna, cleo], "way": "whatsapp"}).json()
    assert both["reminded"] == 1 and both["skipped_waiting"] == 1
    admin.delete(f"{API}/messages/{mid}")
    assert remind(admin, anna).status_code == 200


def test_7_a_part_payment_is_taken_off(admin, run):
    mid = send(admin, run).json()["message_id"]
    pay(admin, by_payer(admin)["Anna Muster"]["item_id"], 5000)
    text = rows(detail(admin, mid))["Anna Muster"]["text"]
    assert "Bisher bezahlt: CHF\u00a050.00" in text and "Betrag: CHF\u00a070.00" in text
    assert "überweisen Sie CHF\u00a070.00" in text and "betragen CHF\u00a0120.00" in text


def test_9_each_reminder_names_its_own_day(admin, run):
    item = by_payer(admin)["Anna Muster"]["item_id"]
    made = []
    for day in ("2099-01-10", "2099-03-01"):
        body = {"item_ids": [item], "way": "whatsapp", "due_on": day}
        out = admin.post(f"{API}/payments/reminders", json=body).json()
        row = rows(detail(admin, out["message_id"]))["Anna Muster"]
        made.append((out["message_id"], row))
        tick(admin, out["message_id"], row)
    mid, row = made[0]
    assert "10.01.2099" in tick(admin, mid, row, "open").json()["text"]


def test_10_who_has_paid_is_left_out(admin, run):
    pay(admin, by_payer(admin)["Anna Muster"]["item_id"], 12000)
    seen = overview(admin, run)
    assert (seen["whatsapp_not_sent"], seen["not_sent"]) == (1, 1)
    assert {x["payer_name"] for x in seen["items"] if x["settled"]} == {"Anna Muster"}
    assert send(admin, run).json()["whatsapp"] == 1
    pay(admin, by_payer(admin)["Cleo Muster"]["item_id"], 12000)
    pay(admin, by_payer(admin)["Ben Muster"]["item_id"], 12000)
    assert send(admin, run).json()["code"] == "payment_nothing_open"


def test_11_a_reminder_is_no_request(admin, run):
    remind(admin, by_payer(admin)["Anna Muster"]["item_id"])
    assert overview(admin, run)["whatsapp_not_sent"] == 2


def test_15_skipped_as_sent_counts_the_reminder(admin, run, monkeypatch):
    setup_api(admin)
    item = by_payer(admin)["Anna Muster"]["item_id"]
    go = held(monkeypatch)
    mid = remind(admin, item).json()["message_id"]
    with db.session(write=True) as s:  # the server stopped while sending
        s.query(MessageRecipient).filter_by(message_id=mid).update({"status": "sending"})
    go()
    assert level_of(admin, item) == 0
    assert admin.post(f"{API}/messages/{mid}/resume", json={"unsure": "skip"}).status_code == 200
    assert level_of(admin, item) == 1


def test_16_a_shared_number_is_named_once(admin, run):
    anna = rows(detail(admin, send(admin, run).json()["message_id"]))["Anna Muster"]["member_id"]
    r = admin.patch(f"{API}/members/{anna}", json={"contacts": [
        {"name": "Mia Muster", "kind": "guardian", "phone": "+41 79 111 11 11", "whatsapp_on": CONSENT,
         "receives_messages": True},
        {"name": "Udo Muster", "kind": "guardian", "phone": "+41 79 444 44 44", "whatsapp_on": CONSENT,
         "receives_messages": True}]})
    assert r.status_code == 200, r.text
    row = next(x for x in overview(admin, run)["items"] if x["payer_name"] == "Anna Muster")
    assert row["whatsapp"] == ["+41791111111", "+41794444444"]
    got = rows(detail(admin, send(admin, run, again=True).json()["message_id"]))
    assert set(got) == {"Anna Muster", "Udo Muster", "Cleo Muster"}
    assert "Guten Tag Udo Muster," in got["Udo Muster"]["text"]


def test_17_nothing_stays_open_after_the_retention(admin, run):
    mid = send(admin, run).json()["message_id"]
    with db.session(write=True) as s:
        s.get_one(Message, mid).created_at = "2020-01-01T00:00:00+00:00"
    messages.clear_old_texts()
    d = detail(admin, mid)
    assert d["counts"] == {"skipped": 2} and {r["error"] for r in d["recipients"]} == {"text_gone"}


def test_18_a_reminder_of_the_demo_counts(admin, run, monkeypatch, fakes):  # noqa: F811
    setup_api(admin)
    monkeypatch.setattr(demoguard, "active", lambda: True)
    item = by_payer(admin)["Anna Muster"]["item_id"]
    remind(admin, item)
    assert level_of(admin, item) == 1 and not fakes


def test_the_informal_address_and_the_flat_template(admin, run, fakes):  # noqa: F811
    admin.patch(f"{API}/club/texts", json={"address": "du"})
    text = rows(detail(admin, send(admin, run).json()["message_id"]))["Anna Muster"]["text"]
    assert "Hallo Anna Muster," in text and "überweise CHF" in text
    setup_api(admin, whatsapp_template="club_news", whatsapp_template_language="de")
    send(admin, run, again=True)
    assert worker.wait(10)
    template = next(p for _, _, p in fakes if p["to"] == "41791111111")["template"]
    param = template["components"][0]["parameters"][0]["text"]
    assert "\n" not in param and "überweise CHF" in param and " · IBAN: CH93" in param
