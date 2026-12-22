"""The confirmation of a membership on request (app/membership_letter.py): what it says for each kind of member, who may
make it, by e-mail to the member or a guardian, and fetched by members themselves for nobody but their own people."""

import io
import zipfile
from datetime import UTC, datetime, timedelta

import pytest
from pypdf import PdfReader
from sqlalchemy import select, update

from app import backup, db, demoguard, messages, outbox, worker
from app.dates import shown, today
from app.models import AuditLog, Message, MessageRecipient, MessageSignature, StoredFile

from .conftest import delete_member
from .test_memberarea import API, MY, Club, FakeSmtp, born, browser, code, ok, quiet  # noqa: F401 - quiet: a fixture
from .test_registry import account


def text(r) -> str:
    assert r.status_code == 200, r.text
    assert r.headers["content-type"] == "application/pdf" and r.headers["cache-control"] == "no-store"
    return read(r.content)


def read(data: bytes) -> str:
    return " ".join(" ".join(p.extract_text() for p in PdfReader(io.BytesIO(data)).pages).split())


def day(offset: int) -> str:
    return (today() + timedelta(days=offset)).isoformat()


def add(a, **kw) -> int:
    return ok(a.post(f"{API}/members", json={"first_name": "Jo", "last_name": "Alt", "birth_date": "1990-05-04",
                                             "joined_on": "2015-02-01", "language": "de", **kw}))["id"]


def proof(a, member_id: int):
    return a.get(f"{API}/members/{member_id}/proof")


def mail_on(a) -> None:
    ok(a.patch(f"{API}/messages/settings", json={
        "smtp_host": "mail.example.org", "smtp_user": "verein", "smtp_password": "pw-123456",
        "sender_address": "verein@example.org"}))


def down(cfg, password):
    raise OSError("down")


def sent() -> list[tuple[str, str, str, str]]:
    """(to, subject, body, the text of the attached PDF)"""
    assert worker.wait(10)
    out = []
    for m in FakeSmtp.sent:
        files = list(m.iter_attachments())
        assert [f.get_content_type() for f in files] == ["application/pdf"]
        out.append((str(m["To"]), str(m["Subject"]), m.get_body(("plain",)).get_content(),
                    read(files[0].get_content())))
    return out


@pytest.fixture
def club_name(admin) -> str:
    ok(admin.patch(f"{API}/club/look", json={"name": "TSV Muster e.V."}))
    return "TSV Muster e.V."


# --- what it says ----------------------------------------------------------------------------------------------------

def test_a_member_of_today(admin, club_name):
    dep = ok(admin.post(f"{API}/departments", json={"name": "Turnen"}))["id"]
    old = ok(admin.post(f"{API}/departments", json={"name": "Boxen"}))["id"]
    m = add(admin, notes="zahlt schlecht", departments=[
        {"department_id": dep, "joined_on": "2016-03-01"},
        {"department_id": old, "joined_on": "2015-02-01", "left_on": "2016-02-28"}])
    r = proof(admin, m)
    pdf = text(r)
    assert f"{club_name} bestätigt, dass Jo Alt am {shown(today().isoformat(), 'de')} Mitglied des Vereins ist." in pdf
    assert "Mitglied seit 01.02.2015" in pdf or f"Mitglied seit {shown('2015-02-01', 'de')}" in pdf
    assert shown("1990-05-04", "de") in pdf and f"Turnen (seit {shown('2016-03-01', 'de')})" in pdf
    assert "Unterschrift" in pdf and "Maschinell" not in pdf
    for never in ("Boxen", "schlecht", "ruht", "Mitglied bis", "Frühere"):
        assert never not in pdf
    assert "mitgliedschaft-" in r.headers["content-disposition"]
    with db.session() as s:  # nothing is kept but the entry in the log
        assert s.scalars(select(StoredFile)).all() == []
        assert s.scalars(select(AuditLog.target).where(AuditLog.command == "member_proof")).all() == [str(m)]


def test_the_members_language_wins_over_the_callers(admin):
    admin.headers["Accept-Language"] = "de"
    assert "Confirmation of membership" in text(proof(admin, add(admin, language="en")))
    assert "Mitgliedschaftsbestätigung" in text(proof(admin, add(admin, language="")))


def test_a_resting_and_an_ending_membership_are_named(admin):
    """Who reads it would else take somebody for active who is not, or for a member of next year."""
    until = add(admin, pauses=[{"first_day": day(-40), "last_day": day(40)}, {"first_day": day(100), "last_day": None}])
    span = f"vom {shown(day(-40), 'de')} bis zum {shown(day(40), 'de')}"
    assert f"Mitgliedschaft ruht {span}" in text(proof(admin, until))
    open_end = add(admin, pauses=[{"first_day": day(-3), "last_day": None}])
    assert f"Mitgliedschaft ruht seit {shown(day(-3), 'de')}" in text(proof(admin, open_end))
    over = add(admin, pauses=[{"first_day": day(-40), "last_day": day(-1)}])
    assert "ruht" not in text(proof(admin, over))
    leaving = add(admin, left_on=day(30))
    pdf = text(proof(admin, leaving))
    assert "Mitglied des Vereins ist" in pdf and f"Mitglied bis {shown(day(30), 'de')}" in pdf


def test_former_members_and_earlier_memberships(admin):
    m = add(admin, left_on="2019-12-31")
    pdf = text(proof(admin, m))
    assert f"vom {shown('2015-02-01', 'de')} bis zum {shown('2019-12-31', 'de')} Mitglied des Vereins war" in pdf
    ok(admin.post(f"{API}/members/{m}/rejoin", json={"joined_on": "2022-01-01"}))
    pdf = text(proof(admin, m))
    assert "Mitglied des Vereins ist" in pdf and f"Mitglied seit {shown('2022-01-01', 'de')}" in pdf
    assert f"Frühere Mitgliedschaft {shown('2015-02-01', 'de')} – {shown('2019-12-31', 'de')}" in pdf


def test_nothing_to_confirm_before_the_start(admin):
    m = add(admin, joined_on=day(10))
    assert code(proof(admin, m)) == "proof_no_member"
    ok(admin.post(f"{API}/members/{m}/cancel", json={"notice_on": today().isoformat()}))  # withdrawn
    assert code(proof(admin, m)) == "proof_no_member"
    assert proof(admin, 999).status_code == 404


def test_the_address_stands_in_the_window_only(admin):
    m = add(admin, street="Am Weg 7", postcode="80331", city="München")
    assert "Am Weg 7" not in text(proof(admin, m))
    ok(admin.patch(f"{API}/club/letterhead", json={"window": "b"}))
    assert "Am Weg 7" in text(proof(admin, m))


def test_only_who_looks_after_members(admin):
    m = add(admin)
    for role, status in (("members", 200), ("treasurer", 403), ("messages", 403)):
        assert proof(account(admin, f"p-{role}", [role]), m).status_code == status


# --- by e-mail -------------------------------------------------------------------------------------------------------

def test_by_mail_to_the_member_or_a_guardian(admin):
    grown = add(admin, email="jo@example.org")
    guardian = {"kind": "guardian", "name": "Mama Alt", "email": "mama@example.org", "receives_messages": True}
    child = add(admin, first_name="Kim", birth_date=born(9), joined_on="2024-01-01", email="kim@example.org",
                contacts=[guardian])
    nobody = {"name": "", "email": ""}
    assert ok(admin.get(f"{API}/members/{grown}/proof/mail")) == nobody  # no mail server
    assert code(admin.post(f"{API}/members/{grown}/proof/mail")) == "proof_nobody"
    mail_on(admin)
    ok(admin.patch(f"{API}/club/texts", json={"texts": {"proof_mail": {"de": "anbei das Gewünschte von {club}."}}}))
    assert ok(admin.get(f"{API}/members/{child}/proof/mail")) == {"name": "Mama Alt", "email": "mama@example.org"}
    ok(admin.post(f"{API}/members/{grown}/proof/mail"))
    ok(admin.post(f"{API}/members/{child}/proof/mail"))
    (to, subject, body, pdf), (to2, _, body2, pdf2) = sorted(sent())
    assert "jo@example.org" in to and "mama@example.org" in to2
    assert "Mitgliedschaftsbestätigung" in subject and "anbei das Gewünschte" in body
    assert "Jo Alt" in pdf and "ohne Unterschrift gültig" in pdf and "Ort, Datum" not in pdf
    assert "Mama Alt" in body2 and "Kim Alt" in body2 and "Kim Alt" in pdf2
    logged = ok(admin.get(f"{API}/messages", headers={"Accept-Language": "de"}))["items"]
    assert {x["subject"] for x in logged} == {"Mitgliedschaftsbestätigung"}


def test_the_attachments_name_is_a_files_name(admin):
    """Walk through the whole app (Fable, 2026-12-22): a member number with "/" made the attachment "…-A/7.pdf"."""
    mail_on(admin)
    m = add(admin, email="jo@example.org", member_no="A/7.b")
    ok(admin.post(f"{API}/members/{m}/proof/mail"))
    assert worker.wait(10)
    assert [f.get_filename() for f in FakeSmtp.sent[0].iter_attachments()] == ["mitgliedschaft-A_7.b.pdf"]
    assert "mitgliedschaft-A_7.b.pdf" in proof(admin, m).headers["content-disposition"]


def test_no_mail_without_an_address_or_a_membership(admin):
    mail_on(admin)
    for m in (add(admin), add(admin, email="ex@example.org", left_on="2019-12-31"),
              add(admin, email="neu@example.org", joined_on=day(5)),
              add(admin, first_name="Kim", birth_date=born(9), joined_on="2024-01-01", email="kim@example.org")):
        assert ok(admin.get(f"{API}/members/{m}/proof/mail"))["email"] == ""
        assert code(admin.post(f"{API}/members/{m}/proof/mail")) == "proof_nobody"
    assert sent() == []


def test_sent_again_from_the_log_after_the_member_left(admin, monkeypatch):
    """What failed is not sent once the person is no member any more."""
    mail_on(admin)
    m = add(admin, email="jo@example.org")

    monkeypatch.setattr(outbox, "smtp_connect", down)
    ok(admin.post(f"{API}/members/{m}/proof/mail"))
    assert worker.wait(10)
    monkeypatch.setattr(outbox, "smtp_connect", FakeSmtp)
    ok(admin.patch(f"{API}/members/{m}", json={"left_on": day(-1)}))
    message_id = ok(admin.get(f"{API}/messages"))["items"][0]["id"]
    ok(admin.post(f"{API}/messages/{message_id}/resume", json={}))
    assert sent() == []


# --- signed on screen ------------------------------------------------------------------------------------------------

SIGNED = {"signature": {"strokes": [[[0.1, 0.5], [0.5, 0.2], [0.9, 0.7]]], "ratio": 3}, "signed_by": "Vera Vorstand"}
TYPED = {"signature": {"typed": "Vera Vorstand", "typed_confirmed": True}, "signed_by": "Vera Vorstand"}


def kept() -> list[str]:
    with db.session() as s:
        return list(s.scalars(select(MessageSignature.signature_enc)))


def test_signed_on_screen_as_pdf(admin):
    m = add(admin)
    pdf = text(admin.post(f"{API}/members/{m}/proof", json=SIGNED))
    assert f"Vera Vorstand · {shown(today().isoformat(), 'de')}" in pdf
    assert "Ort, Datum" not in pdf and "Maschinell" not in pdf
    assert "Vera Vorstand" in text(admin.post(f"{API}/members/{m}/proof", json=TYPED))
    for bad in ({}, {**SIGNED, "signed_by": ""}, {**SIGNED, "signature": {"strokes": [[[0.1, 0.1]]]}}):
        assert admin.post(f"{API}/members/{m}/proof", json=bad).status_code == 422
    office = account(admin, "p-money", ["treasurer"])
    assert office.post(f"{API}/members/{m}/proof", json=SIGNED).status_code == 403
    with db.session() as s:
        assert s.scalars(select(AuditLog.target).where(
            AuditLog.command == "member_proof_signed")).all()[:2] == [str(m)] * 2


def test_signed_by_mail_and_the_signature_gone_once_sent(admin):
    mail_on(admin)
    m = add(admin, email="jo@example.org")
    assert code(admin.post(f"{API}/members/{m}/proof/mail", json={"signature": SIGNED["signature"]})) \
        == "signer_required"
    ok(admin.post(f"{API}/members/{m}/proof/mail", json=SIGNED))
    ((_, _, _, pdf),) = sent()
    assert "Vera Vorstand" in pdf and "ohne Unterschrift" not in pdf
    assert kept() == []
    # the next one without a signature does not take over the last one's
    ok(admin.post(f"{API}/members/{m}/proof/mail"))
    assert "ohne Unterschrift gültig" in sent()[1][3] and "Vera" not in sent()[1][3]


def test_a_signature_waits_encrypted_for_the_mail_server(admin, monkeypatch):
    mail_on(admin)
    m = add(admin, email="jo@example.org")

    monkeypatch.setattr(outbox, "smtp_connect", down)
    ok(admin.post(f"{API}/members/{m}/proof/mail", json=SIGNED))
    assert worker.wait(10)
    (secret,) = kept()
    assert secret and "Vera" not in secret and "0.5" not in secret
    monkeypatch.setattr(outbox, "smtp_connect", FakeSmtp)
    message_id = ok(admin.get(f"{API}/messages"))["items"][0]["id"]
    ok(admin.post(f"{API}/messages/{message_id}/resume", json={}))
    assert "Vera Vorstand" in sent()[0][3] and kept() == []


def signed_as(a, member_id: int, name: str) -> int:
    """Sent with that signature; the message's id."""
    ok(a.post(f"{API}/members/{member_id}/proof/mail", json={**SIGNED, "signed_by": name}))
    assert worker.wait(10)
    return ok(a.get(f"{API}/messages"))["items"][0]["id"]


def rows() -> list[tuple[str, str]]:
    with db.session() as s:
        return [tuple(r) for r in s.execute(select(MessageRecipient.status, MessageRecipient.error).order_by(
            MessageRecipient.id))]


def cut_off(message_id: int) -> None:
    """As a stop of the program leaves an e-mail handed to the server."""
    with db.session(write=True) as s:
        s.execute(update(MessageRecipient).where(MessageRecipient.message_id == message_id).values(status="sending"))


def test_each_mail_goes_out_with_its_own_signature(admin, monkeypatch):
    """Two e-mails of one member at once (only a stop at a bad moment leaves that): the first one's is not the
    second one's."""
    mail_on(admin)
    m = add(admin, email="jo@example.org")
    monkeypatch.setattr(outbox, "smtp_connect", down)
    first = signed_as(admin, m, "Vera Erste")
    with db.session() as s:
        (secret,) = s.scalars(select(MessageSignature.signature_enc))
    second = signed_as(admin, m, "Hans Zweiter")
    cut_off(second)
    with db.session(write=True) as s:  # the first one waits still
        r = s.scalars(select(MessageRecipient).where(MessageRecipient.message_id == first)).one()
        r.status, r.error = "failed", "connection_failed"
        s.add(MessageSignature(recipient_id=r.id, signature_enc=secret))
    monkeypatch.setattr(outbox, "smtp_connect", FakeSmtp)
    ok(admin.post(f"{API}/messages/{first}/resume", json={}))
    pdf = sent()[0][3]
    assert "Vera Erste" in pdf and "Hans" not in pdf
    assert len(kept()) == 1  # the other one's


@pytest.mark.parametrize("state", ["failed", "sending"])
def test_a_new_one_replaces_a_signed_one_that_failed_or_was_cut_off(admin, monkeypatch, state):
    mail_on(admin)
    m = add(admin, email="jo@example.org")
    monkeypatch.setattr(outbox, "smtp_connect", down)
    first = signed_as(admin, m, "Vera Erste")
    if state == "sending":
        cut_off(first)
    monkeypatch.setattr(outbox, "smtp_connect", FakeSmtp)
    ok(admin.post(f"{API}/members/{m}/proof/mail"))
    assert "Vera" not in sent()[0][3]
    assert kept() == [] and rows() == [("skipped", "asked_again"), ("sent", "")]


def test_a_signature_is_gone_when_its_mail_will_not_go_out(admin, monkeypatch):
    mail_on(admin)
    monkeypatch.setattr(outbox, "smtp_connect", down)
    m = add(admin, email="jo@example.org")
    first = signed_as(admin, m, "Vera Erste")
    cut_off(first)
    ok(admin.post(f"{API}/messages/{first}/resume", json={"unsure": "skip"}))
    assert kept() == [] and rows() == [("sent", "unsure")]
    second = signed_as(admin, m, "Vera Erste")
    assert len(kept()) == 1
    ok(admin.patch(f"{API}/members/{m}", json={"left_on": day(-1)}))
    ok(admin.post(f"{API}/messages/{second}/resume", json={}))
    assert worker.wait(10)
    assert kept() == [] and rows()[1] == ("skipped", "removed")


def test_a_signature_counts_for_a_day(admin, monkeypatch):
    """Later what was signed may not be true any more: sign again, never sent without or with the old one."""
    mail_on(admin)
    monkeypatch.setattr(outbox, "smtp_connect", down)
    m, n = add(admin, email="jo@example.org"), add(admin, email="ab@example.org")
    first = signed_as(admin, m, "Vera Erste")
    signed_as(admin, n, "Vera Erste")
    messages.drop_old_signatures()
    assert len(kept()) == 2
    with db.session(write=True) as s:
        s.execute(update(Message).values(created_at=(datetime.now(UTC) - timedelta(hours=25)).isoformat()))
    monkeypatch.setattr(outbox, "smtp_connect", FakeSmtp)
    ok(admin.post(f"{API}/messages/{first}/resume", json={}))
    assert worker.wait(10)
    assert sent() == [] and ("skipped", "sign_again") in rows()
    messages.drop_old_signatures()
    assert kept() == [] and rows() == [("skipped", "sign_again")] * 2


def test_a_stopped_mail_keeps_its_signature_and_a_guardian_gets_it(admin, monkeypatch):
    mail_on(admin)
    kid = add(admin, email="kid@example.org", birth_date=born(9), joined_on="2024-01-01",
              contacts=[{"kind": "guardian", "name": "Mara Neu", "email": "mara@example.org",
                         "receives_messages": True}])
    monkeypatch.setattr(outbox, "smtp_connect", down)
    mid = signed_as(admin, kid, "Vera Erste")
    ok(admin.post(f"{API}/messages/{mid}/cancel"))
    assert len(kept()) == 1
    monkeypatch.setattr(outbox, "smtp_connect", FakeSmtp)
    ok(admin.post(f"{API}/messages/{mid}/resume", json={}))
    ((to, *_, pdf),) = sent()
    assert "mara@example.org" in to and "Vera Erste" in pdf


def test_a_waiting_signature_is_not_in_the_readable_export_nor_in_the_demo(admin, monkeypatch, tmp_path):
    mail_on(admin)
    m = add(admin, email="jo@example.org")
    monkeypatch.setattr(outbox, "smtp_connect", down)
    signed_as(admin, m, "Vera Erste")
    backup.write_export(tmp_path / "export.zip", "de")
    with zipfile.ZipFile(tmp_path / "export.zip") as z:
        assert "message_recipient.csv" in z.namelist() and "message_signature.csv" not in z.namelist()
        assert not any(b"Vera Erste" in z.read(n) for n in z.namelist())
    n = add(admin, email="ab@example.org")
    before = len(kept())
    monkeypatch.setattr(demoguard, "active", lambda: True)
    ok(admin.post(f"{API}/members/{n}/proof/mail", json=SIGNED))
    assert len(kept()) == before


def test_a_typed_signature_and_the_name_under_it_are_the_same(admin):
    pdf = text(admin.post(f"{API}/members/{add(admin)}/proof", json={**TYPED, "signed_by": "Hans Zweiter"}))
    assert "Vera Vorstand" in pdf and "Hans" not in pdf


def test_a_waiting_signature_goes_with_the_member_and_with_the_log(admin, monkeypatch):
    mail_on(admin)

    monkeypatch.setattr(outbox, "smtp_connect", down)
    gone, logged, old = (add(admin, last_name=n, email=f"{n}@example.org") for n in ("Ab", "Bc", "Cd"))
    for m in (gone, logged, old):
        ok(admin.post(f"{API}/members/{m}/proof/mail", json=SIGNED))
        assert worker.wait(10)
    assert len(kept()) == 3
    delete_member(admin, gone)
    assert len(kept()) == 2
    message_id = next(x["id"] for x in ok(admin.get(f"{API}/messages"))["items"] if x["audience_names"] == ["Jo Bc"])
    ok(admin.delete(f"{API}/messages/{message_id}"))
    assert len(kept()) == 1
    with db.session(write=True) as s:
        s.execute(update(Message).values(created_at="2020-01-01T00:00:00+00:00"))
    messages.drop_old_signatures()
    assert kept() == []


# --- in the members' area --------------------------------------------------------------------------------------------

def test_members_fetch_their_own_and_their_childrens(admin):
    club = Club(admin)
    mum = club.member("Mara", "Neu", born(40), "mara@example.org")
    kid = club.member("Kim", "Neu", born(9), contacts=[{"name": "Mara Neu", "email": "mara@example.org"}])
    other = club.member("Ute", "Fremd", born(50), "ute@example.org")
    path = ok(admin.post(f"{API}/memberarea/link", json={"key": f"m{mum}"}))["path"]
    c = browser()
    ok(c.post(f"{MY}/open", json={"token": path.partition("#")[2]}))
    c.headers["Accept-Language"] = "de"
    pdf = text(c.get(f"{MY}/people/{mum}/proof"))
    assert "Mara Neu" in pdf and "ohne Unterschrift gültig" in pdf
    assert "Kim Neu" in text(c.get(f"{MY}/people/{kid}/proof"))
    assert c.get(f"{MY}/people/{other}/proof").status_code == 404
    assert browser().get(f"{MY}/people/{mum}/proof").status_code == 401
    with db.session() as s:
        rows = s.execute(select(AuditLog.actor, AuditLog.target).where(AuditLog.command == "my_proof")).all()
    assert [t for _, t in rows] == [str(mum), str(kid)] and all(a.startswith("member:") for a, _ in rows)
    # switched off by the club
    assert ok(c.get(f"{MY}/people/{mum}"))["proof"] is True
    assert club.settings(proof=False)["proof"] is False
    assert ok(c.get(f"{MY}/people/{mum}"))["proof"] is False
    assert c.get(f"{MY}/people/{mum}/proof").status_code == 404
