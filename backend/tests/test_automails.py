"""E-mails that go out by themselves (automails.py): sign-up received and accepted, consent requests, cancellations;
off at first, nothing without a mail server, minors through a guardian, no token and no stranger's name kept."""

import re
from datetime import UTC, date, datetime, timedelta

import pytest
from sqlalchemy import select, update

from app import automails, config, consents, db, jobs, messages, outbox, worker
from app import settings as club_settings
from app.automails import AutoMails
from app.dates import today
from app.models import ConsentText, Job, Message, MessageRecipient, PersonalLink
from app.shared import core as shared
from tests.conftest import delete_member, make_client

from .test_cancellation import link as cancel_link
from .test_cancellation import submit as cancel_submit
from .test_messages import FakeSmtp, setup_mail
from .test_portal import IBAN, SIG, person, token_of
from .test_roles import _account

API = "/api/v1"
ALL = {"join": True, "consents": True, "cancellation": True}
CHILD = (date.today() - timedelta(days=9 * 365)).isoformat()


@pytest.fixture(autouse=True)
def quiet(monkeypatch):
    FakeSmtp.sent, FakeSmtp.refuse, FakeSmtp.logins = [], set(), []
    monkeypatch.setattr(outbox, "smtp_connect", FakeSmtp)
    monkeypatch.setattr(worker, "THROTTLE_SCALE", 0.0)
    monkeypatch.setenv("VH_PUBLIC_URL", "https://verein.example")
    config.settings.cache_clear()
    yield
    assert worker.wait(10)


def ok(r, status=200):
    assert r.status_code == status, r.text
    return r.json()


def switched_on(admin, **kinds):
    setup_mail(admin)
    return ok(admin.patch(f"{API}/messages/automatic", json=kinds or ALL))


def mails() -> list[tuple[str, str, str]]:
    """What went out so far: address, subject, text."""
    assert worker.wait(10)
    return [(m["To"].addresses[0].addr_spec, str(m["Subject"]), m.get_body(("plain",)).get_content())
            for m in FakeSmtp.sent]


def member(admin, **kw):
    return ok(admin.post(f"{API}/members", json={"first_name": "Jo", "last_name": "Alt", "joined_on": "2020-01-01",
                                                 "email": "jo@example.org", "language": "de", **kw}))


def child(admin, **kw):
    contacts = [{"kind": "emergency", "name": "Opa", "email": "opa@example.org"},
                {"kind": "guardian", "name": "Papa Alt", "email": "papa@example.org", "receives_messages": False},
                {"kind": "guardian", "name": "Mama Alt", "email": "mama@example.org", "receives_messages": True}]
    return member(admin, first_name="Kim", birth_date=CHILD, email="kim@example.org", contacts=contacts, **kw)


def sign_up(admin, lang="de", **kw):
    token = token_of(ok(admin.post(f"{API}/portal/links", json={})))
    body = {"token": token, "signature": SIG, "signed_by": "Eva Neu", "answers": {}, **kw}
    ok(make_client().post(f"{API}/public/join/submit", json=body, headers={"Accept-Language": lang}))
    return ok(admin.get(f"{API}/portal/applications"))["items"][0]["id"]


def grown_up(**kw):
    return person(first_name="Eva", birth_date="1990-01-01", email="eva@example.org", contacts=[], **kw)


def publish(admin, topic="photos", days_ago=0.0, **kw):
    """Publish a text; `days_ago` moves its time (the daily round looks at texts of earlier seconds only)."""
    t = ok(admin.post(f"{API}/consents/texts", json={
        "topic": topic, "content": {"en": {"title": topic, "body": "…"}}, **kw}))
    at = (datetime.now(UTC) - timedelta(days=days_ago, seconds=5)).replace(microsecond=0).isoformat()
    with db.session(write=True) as s:
        s.execute(update(ConsentText).where(ConsentText.id == t["id"]).values(created_at=at))
    return t


def since(days_ago: float) -> None:
    """As if the requests had been switched on earlier."""
    at = (datetime.now(UTC) - timedelta(days=days_ago)).replace(microsecond=0).isoformat()
    with db.session(write=True) as s:
        cfg = club_settings.load(s, "automails", AutoMails)
        club_settings.store(s, "automails", cfg.model_copy(update={"consents_since": at}))


def daily_round():
    with db.session(write=True) as s:
        consents.ask_about_new_texts(s, 10, today())


# --- switches ---------------------------------------------------------------------------------------------------------

def test_off_at_first_and_silent_without_a_mail_server(admin):
    state = ok(admin.get(f"{API}/messages/automatic"))
    assert not (state["join"] or state["consents"] or state["cancellation"] or state["email_ready"])
    m = member(admin)
    setup_mail(admin)
    ok(admin.post(f"{API}/members/{m['id']}/cancel", json={"notice_on": today().isoformat()}))
    assert mails() == []
    # switched on, but the server is gone: everything works, nothing is queued, the board keeps sending by hand
    switched_on(admin)
    ok(admin.patch(f"{API}/messages/settings", json={"smtp_host": ""}))
    sign_up(admin, person=grown_up())
    other = member(admin, first_name="Ben")
    assert ok(admin.get(f"{API}/members/{other['id']}/cancel-mail")) == {"name": "", "email": "", "on": False}
    ok(admin.post(f"{API}/members/{other['id']}/cancel", json={"notice_on": today().isoformat()}))
    since(1)
    publish(admin)
    daily_round()
    r = admin.post(f"{API}/consents/requests", json={"member_ids": [other["id"]]})
    assert r.json()["code"] == "consent_mail_off"
    assert not ok(admin.get(f"{API}/consents/overview"))["mail_ready"]
    with db.session() as s:
        assert s.scalars(select(Message)).all() == []


def test_requests_need_the_public_address_confirmations_do_not(admin, monkeypatch):
    monkeypatch.setenv("VH_PUBLIC_URL", "")
    config.settings.cache_clear()
    state = switched_on(admin)
    assert state["email_ready"] and not state["links_ready"]
    m = member(admin)
    assert admin.post(f"{API}/consents/requests", json={"member_ids": [m["id"]]}).json()["code"] == "consent_mail_off"
    ok(admin.post(f"{API}/members/{m['id']}/cancel", json={"notice_on": today().isoformat()}))
    assert [to for to, _, _ in mails()] == ["jo@example.org"]


# --- sign-ups ---------------------------------------------------------------------------------------------------------

def test_a_sign_up_is_confirmed_when_it_arrives_and_when_it_is_accepted(admin):
    switched_on(admin)
    admin.patch(f"{API}/fees/settings", json={"creditor_name": "TSV", "creditor_iban": "DE02120300000000202051",
                                              "creditor_id": "DE98ZZZ09999999999"})
    app = sign_up(admin, person=grown_up(), account_holder="Eva Neu", iban=IBAN, mandate_agreed=True)
    (to, subject, body), = mails()
    assert to == "eva@example.org" and "Anmeldung ist angekommen" in subject
    assert "Guten Tag Eva Neu" in body and "in einer Anmeldung bei" in body and "als Mitglied von" not in body
    done = ok(admin.post(f"{API}/portal/applications/{app}/accept", json={"joined_on": "2026-01-01"}))
    to, subject, body = mails()[1]
    m = ok(admin.get(f"{API}/members/{done['member_id']}"))
    assert to == "eva@example.org" and "bestätigt" in subject and "1.1.2026" in body.replace("01.01.", "1.1.")
    assert m["mandate_ref"] in body and "DE98ZZZ09999999999" in body and IBAN not in body
    assert not m["member_no"] or m["member_no"] in body


def test_the_guardian_who_signed_gets_a_childs_confirmation(admin):
    switched_on(admin)
    contacts = [{"kind": "guardian", "name": "Uwe Neu", "email": "uwe@example.org"},
                {"kind": "guardian", "name": "Eva Neu", "email": "eva@example.org"}]
    sign_up(admin, lang="en", person=person(birth_date=CHILD, contacts=contacts))
    (to, _, body), = mails()
    assert to == "eva@example.org" and "Hello Eva Neu" in body and "Mia Neu" in body


def test_the_log_forgets_who_never_became_a_member(admin):
    switched_on(admin)
    app = sign_up(admin, person=grown_up())
    assert len(mails()) == 1
    ok(admin.delete(f"{API}/portal/applications/{app}"))
    with db.session() as s:
        assert s.scalars(select(MessageRecipient)).all() == [] and s.scalars(select(Message)).all() == []
        assert s.scalars(select(Job).where(Job.kind == "message")).all() == []


def test_the_log_forgets_the_sign_up_of_a_deleted_member(admin):
    switched_on(admin)
    app = sign_up(admin, person=grown_up())
    done = ok(admin.post(f"{API}/portal/applications/{app}/accept", json={}))
    assert len(mails()) == 2
    delete_member(admin, done["member_id"])
    with db.session() as s:
        assert {(r.name, r.address) for r in s.scalars(select(MessageRecipient))} == {("", "")}
        assert "Eva" not in "".join(x.audience_names for x in s.scalars(select(Message)))


# --- cancellations ----------------------------------------------------------------------------------------------------

def test_a_cancellation_is_confirmed_also_the_one_sent_through_the_link(admin):
    switched_on(admin)
    m = member(admin)
    left = ok(cancel_submit(make_client(), cancel_link(admin, m["id"])))["left_on"]
    (to, subject, body), = mails()
    assert to == "jo@example.org" and "Kündigung bestätigt" in subject and "Guten Tag Jo Alt" in body
    assert "Es geht um" not in body
    assert str(int(left[:4])) in body and "wissen" in body
    # entered by the club: the guardian of a child, not the child, the grandfather or who gets no club messages
    kim = child(admin)
    assert ok(admin.get(f"{API}/members/{kim['id']}/cancel-mail")) == {
        "name": "Mama Alt", "email": "mama@example.org", "on": True}
    ok(admin.post(f"{API}/members/{kim['id']}/cancel", json={"notice_on": today().isoformat()}))
    to, _, body = mails()[1]
    assert to == "mama@example.org" and "Mama Alt" in body and "Kim Alt" in body and "als Kontakt von Kim Alt" in body
    # unticked there
    quiet = member(admin, first_name="Leise")
    ok(admin.post(f"{API}/members/{quiet['id']}/cancel", json={"notice_on": today().isoformat(), "send_mail": False}))
    assert len(mails()) == 2


def test_a_withdrawal_before_the_start_says_so(admin):
    switched_on(admin)
    m = member(admin, joined_on=(today() + timedelta(days=30)).isoformat())
    ok(admin.post(f"{API}/members/{m['id']}/cancel", json={"notice_on": today().isoformat()}))
    (_, subject, body), = mails()
    assert "Rücktritt" in subject and "nicht wirksam" in body


def test_a_cancellation_taken_back_before_sending_is_not_confirmed(admin, monkeypatch):
    switched_on(admin)
    m = member(admin)
    started: list = []
    real = worker._put
    monkeypatch.setattr(worker, "_put", started.append)
    ok(admin.post(f"{API}/members/{m['id']}/cancel", json={"notice_on": today().isoformat()}))
    ok(admin.post(f"{API}/members/{m['id']}/cancel/withdraw"))
    monkeypatch.setattr(worker, "_put", real)
    for job in started:
        real(job)
    assert mails() == []
    with db.session() as s:
        assert s.scalars(select(MessageRecipient.error)).all() == ["cancellation_taken_back"]


# --- consent requests -------------------------------------------------------------------------------------------------

def test_requests_by_hand_carry_a_working_link_that_is_kept_nowhere(admin):
    setup_mail(admin)  # by hand it needs no switch
    publish(admin)
    jo, kim, none = member(admin), child(admin), member(admin, first_name="Ohne", email="")
    old = ok(admin.post(f"{API}/consents/links", json={"member_ids": [jo["id"]]}))["items"][0]["path"].split("#")[1]
    rows = {x["member_id"]: x["mail_to"] for x in ok(admin.get(f"{API}/consents/overview"))["missing"]}
    assert rows == {jo["id"]: "jo@example.org", kim["id"]: "mama@example.org", none["id"]: ""}
    r = ok(admin.post(f"{API}/consents/requests", json={"member_ids": [jo["id"], kim["id"], none["id"]]}))
    assert r == {"sent": 2, "waiting": 0, "skipped": ["Ohne Alt"]}
    got = {to: body for to, _, body in mails()}
    assert set(got) == {"jo@example.org", "mama@example.org"}
    assert "Guten Tag Jo Alt," in got["jo@example.org"] and "Es geht um" not in got["jo@example.org"]
    assert "Guten Tag Mama Alt," in got["mama@example.org"] and "Kim Alt" in got["mama@example.org"]
    token = re.search(r"https://verein\.example/consent#(\S+)", got["mama@example.org"])[1]
    stranger = make_client()
    assert ok(stranger.post(f"{API}/public/consent/page", json={"token": token}))["first_name"] == "Kim"
    assert stranger.post(f"{API}/public/consent/page", json={"token": old}).json()["code"] == "link_invalid"
    with db.session() as s:
        assert token not in str([(m.subject, m.body) for m in s.scalars(select(Message))])
    r = admin.post(f"{API}/consents/requests", json={"member_ids": [none["id"]]})
    assert r.json()["code"] == "consent_mail_nobody"


def test_the_daily_round_asks_once_about_everything_new(admin):
    switched_on(admin)
    jo, kim = member(admin), child(admin)
    member(admin, first_name="Weg", email="weg@example.org", left_on="2024-12-31", notice_on="2024-10-01")
    publish(admin, "old", days_ago=3)
    since(2)
    daily_round()
    assert mails() == []  # published before it was switched on
    photos, _ = publish(admin, "photos"), publish(admin, "rules")
    ok(admin.post(f"{API}/members/{jo['id']}/consents", json={"answers": {str(photos["id"]): False}}))
    daily_round()
    assert sorted(to for to, _, _ in mails()) == ["jo@example.org", "mama@example.org"]
    daily_round()
    assert len(mails()) == 2
    # a correction asks nobody again; a new version asks whoever has not answered it
    since(0.5)
    with db.session(write=True) as s:  # the first round lies back
        s.execute(update(ConsentText).values(created_at="2026-01-01T00:00:00+00:00"))
        s.execute(update(PersonalLink).values(created_at="2026-01-01T03:00:00+00:00"))
    publish(admin, "photos", editorial=True)
    daily_round()
    assert len(mails()) == 2
    v3 = publish(admin, "photos")
    ok(admin.post(f"{API}/members/{jo['id']}/consents", json={"answers": {str(v3["id"]): True}}))
    daily_round()
    assert [to for to, _, _ in mails()[2:]] == ["mama@example.org"]
    assert kim["id"]


def test_the_daily_round_leaves_a_link_handed_over_alone(admin):
    switched_on(admin)
    jo = member(admin)
    since(1)
    publish(admin)
    ok(admin.post(f"{API}/consents/links", json={"member_ids": [jo["id"]]}))
    daily_round()
    assert mails() == []
    with db.session() as s:
        assert s.scalars(select(PersonalLink.revoked_at)).all() == [None]


def test_terms_of_use_ask_members_only_where_the_club_says_so(admin):
    switched_on(admin)
    member(admin)
    since(1)
    terms = {"doc": "terms", "mode": "text", "text": {"en": "…"}}
    ok(admin.post(f"{API}/club/terms", json={**terms, "ask_members": False}))
    with db.session() as s:
        assert consents._asked_since(s) == {}
    # asked for by a correction of a version that asked only new sign-ups: from the correction on
    ok(admin.post(f"{API}/club/terms", json={**terms, "ask_members": True, "editorial": True}))
    with db.session(write=True) as s:
        s.execute(update(ConsentText).where(ConsentText.version == 1).values(created_at="2020-01-01T00:00:00+00:00"))
        s.execute(update(ConsentText).where(ConsentText.version == 2).values(
            created_at=(datetime.now(UTC) - timedelta(seconds=5)).isoformat()))
    daily_round()
    assert [to for to, _, _ in mails()] == ["jo@example.org"]


def test_who_answered_meanwhile_is_not_asked(admin, monkeypatch):
    setup_mail(admin)
    t = publish(admin)
    jo = member(admin)
    started: list = []
    real = worker._put
    monkeypatch.setattr(worker, "_put", started.append)
    ok(admin.post(f"{API}/consents/requests", json={"member_ids": [jo["id"]]}))
    ok(admin.post(f"{API}/members/{jo['id']}/consents", json={"answers": {str(t["id"]): True}}))
    monkeypatch.setattr(worker, "_put", real)
    for job in started:
        real(job)
    assert mails() == []


def test_only_the_board_switches_them(admin):
    _, writer = _account(admin, "schrift", ["messages"])
    assert ok(writer.get(f"{API}/messages/automatic"))["join"] is False
    assert writer.patch(f"{API}/messages/automatic", json={"join": True}).status_code == 403


# --- findings of the review (Fable, 2026-12-22) -----------------------------------------------------------------------

@pytest.fixture
def held(monkeypatch):
    """Jobs wait until `held()` lets them go."""
    waiting: list = []
    real = worker._put
    monkeypatch.setattr(worker, "_put", waiting.append)

    def go() -> None:
        monkeypatch.setattr(worker, "_put", real)
        for job in waiting:
            real(job)
        waiting.clear()

    return go


def rows() -> list[tuple[str, str]]:
    with db.session() as s:
        return [tuple(r) for r in s.execute(
            select(MessageRecipient.status, MessageRecipient.error).order_by(MessageRecipient.id))]


def ask(admin, *ids):
    return ok(admin.post(f"{API}/consents/requests", json={"member_ids": list(ids)}))


def works(token) -> bool:
    return make_client().post(f"{API}/public/consent/page", json={"token": token}).status_code == 200


def test_1_a_refused_request_leaves_the_earlier_link_alone(admin):
    setup_mail(admin)
    publish(admin)
    jo = member(admin)
    old = ok(admin.post(f"{API}/consents/links", json={"member_ids": [jo["id"]]}))["items"][0]["path"].split("#")[1]
    FakeSmtp.refuse = {"jo@example.org"}
    ask(admin, jo["id"])
    assert mails() == [] and rows()[0][0] == "failed" and works(old)
    with db.session() as s:  # nobody has the link of the e-mail that failed
        stopped = list(s.scalars(select(PersonalLink.revoked_at).order_by(PersonalLink.id)))
        assert stopped[0] is None and stopped[1] is not None
    FakeSmtp.refuse = set()
    ask(admin, jo["id"])
    (_, _, body), = mails()
    assert works(re.search(r"consent#(\S+)", body)[1]) and not works(old)


def test_2_nobody_is_asked_twice_at_once(admin, held):
    switched_on(admin)
    since(1)
    publish(admin)
    jo = member(admin)
    assert ask(admin, jo["id"])["sent"] == 1
    assert ask(admin, jo["id"]) == {"sent": 0, "waiting": 1, "skipped": []}
    daily_round()
    held()
    assert len(mails()) == 1


def test_2_a_new_request_replaces_one_left_unsent(admin, held):
    setup_mail(admin)
    publish(admin)
    jo = member(admin)
    ask(admin, jo["id"])
    worker.recover()
    assert ask(admin, jo["id"])["sent"] == 1
    held()
    assert len(mails()) == 1 and rows() == [("skipped", "asked_again"), ("sent", "")]


def test_3_what_a_restart_left_is_sent_at_the_next_start(admin, held):
    switched_on(admin)
    m = member(admin)
    ok(admin.post(f"{API}/members/{m['id']}/cancel", json={"notice_on": today().isoformat()}))
    worker.recover()
    assert ok(admin.get(f"{API}/messages/automatic"))["waiting"] == 1
    held()
    jobs.run_daily()  # runs at every start
    assert [to for to, _, _ in mails()] == ["jo@example.org"]
    assert ok(admin.get(f"{API}/messages/automatic"))["waiting"] == 0
    jobs.run_daily()
    assert len(mails()) == 1


def test_3_a_mail_server_out_of_order_is_tried_again_a_refused_address_is_not(admin, monkeypatch):
    switched_on(admin)
    m, bad = member(admin), member(admin, first_name="Ben", email="ben@example.org")

    def down(*_a, **_k):
        raise OSError("down")

    monkeypatch.setattr(outbox, "smtp_connect", down)
    ok(admin.post(f"{API}/members/{m['id']}/cancel", json={"notice_on": today().isoformat()}))
    assert mails() == [] and rows()[0][0] == "failed"
    assert ok(admin.get(f"{API}/messages/automatic"))["waiting"] == 1
    monkeypatch.setattr(outbox, "smtp_connect", FakeSmtp)
    FakeSmtp.refuse = {"ben@example.org"}
    ok(admin.post(f"{API}/members/{bad['id']}/cancel", json={"notice_on": today().isoformat()}))
    assert mails() == []
    assert ok(admin.get(f"{API}/messages/automatic"))["waiting"] == 1
    FakeSmtp.refuse = set()
    jobs.run_daily()
    assert [to for to, _, _ in mails()] == ["jo@example.org"]


def test_what_was_cut_off_on_another_computer_is_left_to_somebody(admin, held, monkeypatch):
    switched_on(admin)
    m = member(admin)
    ok(admin.post(f"{API}/members/{m['id']}/cancel", json={"notice_on": today().isoformat()}))
    worker.recover()
    with db.session() as s:
        monkeypatch.setattr(shared.kept, "elsewhere", list(s.scalars(select(Job.id))))
    held()
    jobs.run_daily()
    assert mails() == [] and rows() == [("pending", "")]


def test_4_a_child_is_never_written_to_itself(admin):
    switched_on(admin)
    publish(admin)
    kim = member(admin, first_name="Kim", birth_date=CHILD, email="kim@example.org", contacts=[
        {"kind": "guardian", "name": "Papa Alt", "email": "papa@example.org", "receives_messages": False}])
    assert admin.post(f"{API}/consents/requests", json={"member_ids": [kim["id"]]}).json()["code"] == (
        "consent_mail_nobody")
    ok(admin.post(f"{API}/members/{kim['id']}/cancel", json={"notice_on": today().isoformat()}))
    contacts = [{"kind": "guardian", "name": "Eva Neu", "phone": "0171 1234567", "email": ""}]
    sign_up(admin, person=person(birth_date=CHILD, email="mia@example.org", contacts=contacts))
    assert mails() == []


def test_5_switching_off_stops_what_waits(admin, held):
    switched_on(admin)
    since(1)
    publish(admin)
    member(admin)
    other = member(admin, first_name="Ben", email="ben@example.org")
    daily_round()
    ok(admin.post(f"{API}/members/{other['id']}/cancel", json={"notice_on": today().isoformat()}))
    ok(admin.patch(f"{API}/messages/automatic", json={"consents": False}))
    held()
    assert [s for _, s, _ in mails()] and all("Kündigung" in s for _, s, _ in mails())
    assert ("skipped", "switched_off") in rows()


def test_5_a_request_sent_by_hand_goes_out_all_the_same(admin, held):
    switched_on(admin)
    publish(admin)
    ask(admin, member(admin)["id"])
    ok(admin.patch(f"{API}/messages/automatic", json={"consents": False}))
    held()
    assert len(mails()) == 1


def test_6_both_confirmations_go_to_the_guardian_who_signed(admin):
    switched_on(admin)
    contacts = [{"kind": "guardian", "name": "Uwe Neu", "email": "uwe@example.org"},
                {"kind": "guardian", "name": "Eva Neu", "email": "eva@example.org"}]
    app = sign_up(admin, person=person(birth_date=CHILD, contacts=contacts))
    ok(admin.post(f"{API}/portal/applications/{app}/accept", json={}))
    assert [to for to, _, _ in mails()] == ["eva@example.org"] * 2


def test_7_a_confirmed_cancellation_taken_back_is_told_too(admin):
    switched_on(admin)
    kim = child(admin)
    ok(admin.post(f"{API}/members/{kim['id']}/cancel", json={"notice_on": today().isoformat()}))
    assert len(mails()) == 1
    ok(admin.post(f"{API}/members/{kim['id']}/cancel/withdraw"))
    to, subject, body = mails()[1]
    assert to == "mama@example.org" and "zurückgenommen" in subject and "Kim Alt" in body
    # nobody was told of this one
    ok(admin.post(f"{API}/members/{kim['id']}/cancel", json={"notice_on": today().isoformat(), "send_mail": False}))
    ok(admin.post(f"{API}/members/{kim['id']}/cancel/withdraw"))
    assert len(mails()) == 2


def test_8_more_than_two_thousand_can_be_asked_at_once(admin):
    setup_mail(admin)
    r = admin.post(f"{API}/consents/requests", json={"member_ids": list(range(1, 5001))})
    assert r.json()["code"] == "unknown_member"  # not refused for their number


@pytest.mark.parametrize("name", ["Buy https://evil.example", "evil.com", "www evil", "a@evil"])
def test_10_a_sign_up_with_a_link_for_a_name_is_not_confirmed(admin, name):
    switched_on(admin)
    sign_up(admin, person=person(first_name=name, birth_date="1990-01-01", email="victim@example.org", contacts=[]))
    assert mails() == []


def test_10_names_with_a_dot_are_names(admin):
    switched_on(admin)
    sign_up(admin, person=person(first_name="Dr.Eva J.R.", birth_date="1990-01-01", email="eva@example.org",
                                 contacts=[]))
    assert len(mails()) == 1


def test_12_texts_published_without_a_mail_server_are_not_asked_about_later(admin):
    switched_on(admin)
    member(admin)
    since(1)
    publish(admin)
    ok(admin.patch(f"{API}/messages/settings", json={"smtp_host": ""}))
    daily_round()
    setup_mail(admin)
    daily_round()
    assert mails() == []


def test_13_the_notice_names_requests_sent_by_hand(admin):
    from app.privacy import facts

    setup_mail(admin)
    with db.session() as s:
        assert facts.collect(s).auto_mails == ["consents"]


def test_14_a_guardian_sees_in_the_subject_whom_it_is_about(admin):
    setup_mail(admin)
    publish(admin)
    ask(admin, member(admin)["id"], child(admin)["id"])
    subjects = {to: s for to, s, _ in mails()}
    assert "(Kim Alt)" in subjects["mama@example.org"] and "(" not in subjects["jo@example.org"]


def test_19_the_log_speaks_the_readers_language(admin):
    switched_on(admin)
    sign_up(admin, lang="en", person=grown_up())
    assert len(mails()) == 1
    for lang, said in (("de", "Eingangsbestätigung der Anmeldung"), ("en", "Sign-up received")):
        item = ok(admin.get(f"{API}/messages", headers={"Accept-Language": lang}))["items"][0]
        assert item["subject"] == said
        assert "automail" not in str(ok(admin.get(f"{API}/messages/{item['id']}", headers={"Accept-Language": lang})))


def test_20_no_job_stays_of_a_sign_up_deleted_while_its_mail_waits(admin, held):
    switched_on(admin)
    app = sign_up(admin, person=grown_up())
    ok(admin.delete(f"{API}/portal/applications/{app}"))
    held()
    assert mails() == []
    messages.clear_old_texts()
    with db.session() as s:
        assert s.scalars(select(Job).where(Job.kind == "message")).all() == []


def test_23_who_it_is_about_is_as_queued(admin, held, monkeypatch):
    setup_mail(admin)
    publish(admin)
    ask(admin, child(admin)["id"])
    monkeypatch.setattr(automails, "today", lambda: today() + timedelta(days=20 * 365))  # grown up meanwhile
    held()
    (to, _, body), = mails()
    assert to == "mama@example.org" and "Guten Tag Mama Alt" in body and "Es geht um die Mitgliedschaft von Kim" in body
