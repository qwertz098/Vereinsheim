"""Released first (releases.py): fee runs with direct debits and messages to many wait for a release, a grace period or
both; taken back or changed meanwhile, nothing has gone out."""

from datetime import UTC, date, datetime, timedelta

import pytest
from sqlalchemy import select, text

from app import backup, db, outbox, releases, sepa, worker
from app.models import AuditLog, FeeRun, Message, MessageRecipient, ReleaseHold

from .test_assembly import club as assembly_club  # noqa: F401 (a fixture)
from .test_assembly import iso
from .test_feeruns import TODAY, setup_club
from .test_messages import FakeSmtp, club, compose, setup_mail
from .test_roles import _account

API = "/api/v1"
LATER = sepa.earliest_collection(TODAY + timedelta(days=5)).isoformat()


@pytest.fixture(autouse=True)
def quiet(monkeypatch):
    FakeSmtp.sent, FakeSmtp.refuse, FakeSmtp.logins = [], set(), []
    monkeypatch.setattr(outbox, "smtp_connect", FakeSmtp)
    monkeypatch.setattr(worker, "THROTTLE_SCALE", 0.0)
    yield
    assert worker.wait(10)


def ok(r, status: int = 200):
    assert r.status_code == status, r.text
    return r.json()


def code(r) -> str:
    assert r.status_code >= 400, r.text
    return r.json()["code"]


def way(admin, **settings):
    return ok(admin.patch(f"{API}/releases/settings", json=settings))


def ends(hold_id: int, ago: timedelta = timedelta(seconds=1)) -> int:
    """The grace period ended so long ago; what the server does then."""
    with db.session(write=True) as s:
        s.get(ReleaseHold, hold_id).due_at = (datetime.now(UTC) - ago).replace(microsecond=0).isoformat()
    n = releases.run_due()
    assert worker.wait(10)
    return n


def draft(admin):
    setup_club(admin)
    return ok(admin.post(f"{API}/fees/runs", json={"period_start": "2026-01-01"}))


def finalize(c, run, day=LATER):
    return c.post(f"{API}/fees/runs/{run['id']}/finalize", json={"collection_date": day})


def act(c, kind, thing, step, **body):
    return c.post(f"{API}/{kind}/{thing['id']}/{step}", json=body)


def approve(c, kind, thing):
    return act(c, kind, thing, "approve", release_id=thing["release"]["id"])


RUNS = "fees/runs"


# --- fee runs -------------------------------------------------------------------------------------------------------

def test_off_at_first_everything_goes_at_once(admin):
    cfg = ok(admin.get(f"{API}/releases/settings"))
    assert (cfg["runs"], cfg["messages"], cfg["other_person"]) == ("none", "none", False)
    final = ok(finalize(admin, draft(admin)))
    assert final["status"] == "final" and final["release"] is None and final["has_file"]


def test_a_run_waits_for_its_release(admin):
    way(admin, runs="approval")
    run = draft(admin)
    assert run["release_way"] == "approval"
    held = ok(finalize(admin, run))
    assert held["status"] == "draft" and not held["has_file"]
    assert held["release"]["state"] == "waiting" and held["release"]["collection_date"] == LATER
    assert held["release"]["may_approve"] and held["release"]["due_at"] is None
    # what somebody is to release stays as it is
    assert code(admin.post(f"{API}/fees/runs/{run['id']}/recalculate")) == "run_waiting"
    assert code(admin.delete(f"{API}/fees/runs/{run['id']}")) == "run_waiting"
    assert code(finalize(admin, run)) == "run_waiting"
    assert code(admin.put(f"{API}/club/currency", json={"currency": "CHF"})) == "run_waiting"
    listed = ok(admin.get(f"{API}/releases"))["items"]
    assert [(x["kind"], x["id"]) for x in listed] == [("run", run["id"])]
    final = ok(approve(admin, RUNS, held))
    assert final["status"] == "final" and final["has_file"] and final["collection_date"] == LATER
    assert code(approve(admin, RUNS, held)) == "release_not_waiting"
    assert ok(admin.get(f"{API}/releases"))["items"] == []


def test_a_run_taken_back_is_a_plain_draft_again(admin):
    way(admin, runs="delay", runs_minutes=60)
    held = ok(finalize(admin, draft(admin)))
    assert held["release"]["state"] == "counting" and held["release"]["due_at"]
    back = ok(act(admin, RUNS, held, "withdraw"))
    assert back["status"] == "draft" and back["release"]["state"] == "withdrawn"
    assert code(act(admin, RUNS, held, "withdraw")) == "release_over"
    assert ends_nothing()
    assert ok(admin.post(f"{API}/fees/runs/{held['id']}/recalculate"))["status"] == "draft"
    assert ok(finalize(admin, held))["release"]["state"] == "counting"  # planned again


def ends_nothing() -> bool:
    return releases.run_due() == 0


def test_the_grace_period_makes_the_run_final(admin):
    way(admin, runs="delay", runs_minutes=60)
    held = ok(finalize(admin, draft(admin)))
    assert ends_nothing()  # not yet
    assert ends(held["release"]["id"]) == 1
    final = ok(admin.get(f"{API}/fees/runs/{held['id']}"))
    assert final["status"] == "final" and final["has_file"]
    with db.session() as s:
        entry = s.scalar(select(AuditLog).where(AuditLog.command == "release_due"))
        assert entry.actor == "system" and entry.target == str(held["id"])
    assert ends_nothing()  # once


def test_both_release_then_grace_period(admin):
    way(admin, runs="both", runs_minutes=60)
    held = ok(finalize(admin, draft(admin)))
    assert held["release"]["state"] == "waiting"
    counting = ok(approve(admin, RUNS, held))
    assert counting["status"] == "draft" and counting["release"]["state"] == "counting"
    assert counting["release"]["approved_by"]
    ends(held["release"]["id"])
    assert ok(admin.get(f"{API}/fees/runs/{held['id']}"))["status"] == "final"


def test_the_collection_date_must_be_possible_after_the_grace_period(admin):
    way(admin, runs="delay", runs_minutes=5 * 24 * 60)
    run = draft(admin)
    r = finalize(admin, run, sepa.earliest_collection(TODAY).isoformat())
    assert code(r) == "collection_date_too_early"
    assert date.fromisoformat(r.json()["args"][0]) >= TODAY + timedelta(days=6)


def test_changed_fees_are_never_released_unseen(admin):
    way(admin, runs="delay", runs_minutes=60)
    held = ok(finalize(admin, draft(admin)))
    ok(admin.post(f"{API}/fees/rates", json={"amount_cents": 9900, "valid_from": "2026-01-01"}))
    ends(held["release"]["id"])
    run = ok(admin.get(f"{API}/fees/runs/{held['id']}"))
    assert run["status"] == "draft" and not run["has_file"]
    assert run["release"]["state"] == "failed" and "changed" in run["release"]["error"]
    assert [x["release"]["state"] for x in ok(admin.get(f"{API}/releases"))["items"]] == ["failed"]
    ok(admin.post(f"{API}/fees/runs/{held['id']}/recalculate"))
    assert ok(finalize(admin, run))["release"]["state"] == "counting"


def test_another_creditor_account_is_not_released(admin):
    way(admin, runs="approval")
    held = ok(finalize(admin, draft(admin)))
    ok(admin.patch(f"{API}/fees/settings", json={"creditor_iban": "DE89370400440532013000"}))
    assert code(approve(admin, RUNS, held)) == "run_creditor_changed"
    with db.session() as s:  # refused as a whole: it waits as before
        assert s.get(ReleaseHold, held["release"]["id"]).state == "waiting"
        assert s.get(FeeRun, held["id"]).status == "draft"


def test_runs_without_direct_debits_do_not_wait(admin):
    way(admin, runs="approval")
    ok(admin.patch(f"{API}/fees/settings", json={"direct_debit": False}))
    ok(admin.post(f"{API}/fees/rates", json={"amount_cents": 6000, "valid_from": "2020-01-01"}))
    ok(admin.post(f"{API}/members", json={"first_name": "Ida", "last_name": "Muster", "joined_on": "2020-01-01"}))
    run = ok(admin.post(f"{API}/fees/runs", json={"period_start": "2026-01-01"}))
    assert run["release_way"] == "none"
    assert ok(admin.post(f"{API}/fees/runs/{run['id']}/finalize", json={}))["status"] == "final"


def test_pre_notifications_go_with_the_release_and_do_not_wait_again(admin):
    *_, single, _ = setup_club(admin)
    ok(admin.patch(f"{API}/members/{single['id']}", json={"email": "jo@example.org"}))
    setup_mail(admin)
    ok(admin.post(f"{API}/payments/further", json={"member_id": single["id"], "amount_cents": 500, "note": "Key"}))
    way(admin, runs="approval", messages="approval", messages_from=1)
    run = ok(admin.post(f"{API}/fees/runs", json={"period_start": "2026-01-01"}))
    held = ok(finalize(admin, run))
    assert worker.wait(10) and FakeSmtp.sent == []
    ok(approve(admin, RUNS, held))
    assert worker.wait(10) and len(FakeSmtp.sent) == 1


# --- who releases ---------------------------------------------------------------------------------------------------

def test_somebody_else_releases_if_the_club_wants_it(admin):
    assert code(admin.patch(f"{API}/releases/settings", json={"runs": "approval", "other_person": True})) == \
        "release_one_account"
    _, cash = _account(admin, "kasse", ["treasurer"])
    way(admin, runs="approval", other_person=True)
    held = ok(finalize(admin, draft(admin)))
    assert held["release"]["other_person"] and not held["release"]["may_approve"]
    assert code(approve(admin, RUNS, held)) == "release_other_person"
    seen = ok(cash.get(f"{API}/fees/runs/{held['id']}"))
    assert seen["release"]["may_approve"]
    assert code(cash.patch(f"{API}/releases/settings", json={"runs": "none"})) == "forbidden"
    assert ok(approve(cash, RUNS, seen))["status"] == "final"


def test_a_program_asks_but_never_releases(admin):
    way(admin, runs="approval")
    run = draft(admin)
    token = ok(admin.post(f"{API}/api-tokens", json={"name": "assistant"}))["token"]
    from .conftest import make_client

    robot = make_client()
    robot.headers["Authorization"] = f"Bearer {token}"
    held = ok(finalize(robot, run))
    assert held["release"]["state"] == "waiting" and not held["release"]["may_approve"]
    assert code(approve(robot, RUNS, held)) == "release_by_token"
    assert ok(approve(admin, RUNS, held))["status"] == "final"


def test_the_list_shows_each_their_areas(admin):
    way(admin, runs="approval", messages="approval", messages_from=1)
    ok(finalize(admin, draft(admin)))
    setup_mail(admin)
    ok(admin.post(f"{API}/messages", json=compose("group", [club(admin)["u12"]["id"]], "email")))
    _, cash = _account(admin, "kasse", ["treasurer"])
    _, news = _account(admin, "news", ["messages"])
    _, web = _account(admin, "web", ["homepage"])
    kinds = [[x["kind"] for x in ok(c.get(f"{API}/releases"))["items"]] for c in (admin, cash, news, web)]
    assert kinds == [["run", "message"], ["run"], ["message"], []]


# --- messages -------------------------------------------------------------------------------------------------------

def send(admin, **settings):
    setup_mail(admin)
    way(admin, **{"messages": "approval", "messages_from": 2} | settings)
    c = club(admin)
    m = ok(admin.post(f"{API}/messages", json=compose("group", [c["u12"]["id"]], "email")))
    assert worker.wait(10)
    return m


def test_a_message_to_many_waits_for_its_release(admin):
    m = send(admin)
    assert FakeSmtp.sent == [] and m["job"] is None and m["counts"] == {"pending": 2}
    assert m["release"]["state"] == "waiting" and m["editable"]
    assert code(act(admin, "messages", m, "resume")) == "message_waiting"
    assert code(admin.delete(f"{API}/messages/{m['id']}")) == "message_waiting"
    ok(approve(admin, "messages", m))
    assert worker.wait(10) and len(FakeSmtp.sent) == 2


def test_few_addresses_do_not_wait(admin):
    m = send(admin, messages_from=3)
    assert m["release"] is None and len(FakeSmtp.sent) == 2
    p = ok(admin.post(f"{API}/messages/preview", json=compose("club", route="email")))
    assert p["email_count"] == 3 and p["release_way"] == "approval"


def test_a_message_taken_back_reaches_nobody(admin):
    m = send(admin, messages="delay", messages_minutes=30)
    assert m["release"]["state"] == "counting"
    back = ok(act(admin, "messages", m, "withdraw"))
    assert back["counts"] == {"skipped": 2} and {r["error"] for r in back["recipients"]} == {"withdrawn"}
    assert ends_nothing() and worker.wait(10) and FakeSmtp.sent == []
    ok(admin.delete(f"{API}/messages/{m['id']}"))


def test_a_changed_text_needs_a_new_release(admin):
    m = send(admin, messages="both", messages_minutes=30)
    counting = ok(approve(admin, "messages", m))
    assert counting["release"]["state"] == "counting" and FakeSmtp.sent == []
    changed = ok(admin.patch(f"{API}/messages/{m['id']}", json={"body": "Doch Training!"}))
    assert changed["release"]["state"] == "waiting" and changed["release"]["id"] != m["release"]["id"]
    assert code(approve(admin, "messages", m)) == "release_changed"  # released what they saw before
    assert code(admin.patch(f"{API}/messages/{m['id']}", json={"subject": ""})) == "subject_required"
    ok(approve(admin, "messages", changed))
    ends(changed["release"]["id"])
    assert len(FakeSmtp.sent) == 2
    assert "Doch Training!" in FakeSmtp.sent[0].get_body(("plain",)).get_content()
    assert code(admin.patch(f"{API}/messages/{m['id']}", json={"body": "x"})) == "message_fixed"


def test_whatsapp_by_hand_shows_nothing_to_send_before_the_release(admin):
    way(admin, messages="approval", messages_from=1)
    c = club(admin)
    m = ok(admin.post(f"{API}/messages", json=compose("group", [c["u12"]["id"]], "whatsapp")))
    assert m["counts"] == {"open": 1} and m["whatsapp_text"] == ""
    mark = f"{API}/messages/{m['id']}/recipients/{m['recipients'][0]['id']}"
    assert code(admin.post(mark, json={"status": "done"})) == "message_waiting"
    out = ok(approve(admin, "messages", m))
    assert out["whatsapp_text"] and out["job"] is None
    ok(admin.post(mark, json={"status": "done"}))


def test_what_waits_keeps_its_text_past_the_retention(admin):
    from app import messages

    m = send(admin)
    with db.session(write=True) as s:
        s.get(Message, m["id"]).created_at = "2020-01-01T00:00:00+00:00"
    messages.clear_old_texts()
    assert ok(admin.get(f"{API}/messages/{m['id']}"))["body"]


def test_a_module_switched_off_lets_nothing_go(admin):
    m = send(admin, messages="delay", messages_minutes=30)
    ok(admin.patch(f"{API}/club/modules", json={"messages": False}))
    ends(m["release"]["id"])
    assert FakeSmtp.sent == []


# --- late, and from a backup ----------------------------------------------------------------------------------------

def test_a_grace_period_that_ended_long_ago_asks_again(admin):
    m = send(admin, messages="delay", messages_minutes=30)
    ends(m["release"]["id"], timedelta(days=3))
    m = ok(admin.get(f"{API}/messages/{m['id']}"))
    assert FakeSmtp.sent == [] and m["release"]["state"] == "waiting" and m["release"]["error"]
    ok(approve(admin, "messages", m))
    assert worker.wait(10) and len(FakeSmtp.sent) == 2


def test_a_restored_backup_sends_nothing_a_second_time(admin):
    ok(admin.post(f"{API}/backup/key", json={"passphrase": "correct horse battery staple"}))
    m = send(admin, messages="delay", messages_minutes=30)
    ok(admin.post(f"{API}/backup/run", json={"push": False}))
    assert backup.wait_for_job().ok
    ends(m["release"]["id"])
    assert len(FakeSmtp.sent) == 2
    kept = ok(admin.get(f"{API}/backup"))["backups"][0]
    ok(admin.post(f"{API}/backup/files/{kept['name']}/restore", json={"confirm": kept["day"]}))
    assert backup.wait_for_job().ok
    m = ok(admin.get(f"{API}/messages/{m['id']}"))
    assert m["release"]["state"] == "waiting" and "backup" in m["release"]["error"]
    assert ends_nothing() and len(FakeSmtp.sent) == 2


def test_only_one_hold_at_a_time(admin):
    m = send(admin)
    with db.session(write=True) as s, pytest.raises(Exception, match="UNIQUE"):
        s.execute(text("INSERT INTO release_hold (message_id, way, minutes, state, created_at, created_by) "
                       "VALUES (:m, 'approval', 1, 'waiting', 'x', 'x')"), {"m": m["id"]})


# --- what modules note about their e-mails --------------------------------------------------------------------------

def test_an_invitation_counts_from_the_day_it_goes_out(assembly_club, monkeypatch):  # noqa: F811
    c = assembly_club
    a = c.a
    c.mail_on()
    ok(a.patch(f"{API}/members/{c.ben}", json={"email": "ben@example.org"}))  # no letters
    for i in range(3):
        c.member(f"M{i}", "Muster", "1990-01-01", email=f"m{i}@example.org")
    way(a, messages="approval", messages_from=1)
    m = c.meeting()
    url = f"{API}/assembly/meetings/{m['id']}"
    invited = ok(a.post(f"{url}/invite", json={}))
    assert invited["meeting"]["status"] == "invited" and worker.wait(10)
    [waiting] = ok(a.get(f"{API}/releases"))["items"]
    # taken back: nobody is invited, the meeting is a planned one
    ok(act(a, "messages", waiting, "withdraw"))
    meeting = ok(a.get(url))
    assert (meeting["status"], meeting["invited_on"], meeting["invitations"]["email"]) == ("planned", None, 0)
    # invited again, released two days later: that day counts
    ok(a.post(f"{url}/invite", json={}))
    [waiting] = ok(a.get(f"{API}/releases"))["items"]
    from app.assembly import meetings

    monkeypatch.setattr(meetings, "today", lambda: date.today() + timedelta(days=2))
    ok(approve(a, "messages", waiting))
    assert worker.wait(10)
    assert ok(a.get(url))["invited_on"] == iso(date.today() + timedelta(days=2))
    with db.session() as s:
        states = set(s.scalars(select(MessageRecipient.status).where(MessageRecipient.message_id == waiting["id"])))
    assert states == {"sent"}


def test_automatic_and_coaches_messages_go_at_once(admin):
    """Only what somebody sends from the administration waits."""
    from app.commands import Context

    with db.session() as s:
        for actor, waits in (("admin:anna", True), ("token:x@anna", True), ("system", False), ("link:coach:3", False),
                             ("member:4", False)):
            assert releases.by_person(Context(session=s, actor=actor)) is waits
