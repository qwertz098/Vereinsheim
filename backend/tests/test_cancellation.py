"""Review of step 4c: cancelling, withdrawing before the start, cancellation links, taking a cancellation back."""

from datetime import date, timedelta

import pytest
from sqlalchemy import select

from app import db, pdfs
from app.dates import today
from app.models import AuditLog
from tests.conftest import make_client
from tests.test_portal import SIG

TODAY = date.today()


@pytest.fixture
def rendered(monkeypatch):
    """Every PDF made during the test, with its lines of text."""
    made: list[pdfs.Rendered] = []
    original = pdfs.render

    def keep(doc):
        r = original(doc)
        made.append(r)
        return r

    monkeypatch.setattr(pdfs, "render", keep)
    return made


def text_of(r: pdfs.Rendered) -> str:
    return "\n".join(line for _, line in r.lines)


def member(admin, **kw):
    body = {"first_name": "Jo", "last_name": "A", "joined_on": "2020-01-01", **kw}
    r = admin.post("/api/v1/members", json=body)
    assert r.status_code == 200, r.text
    return r.json()


def link(admin, member_id):
    made = admin.post(f"/api/v1/members/{member_id}/cancel-link").json()
    return made["path"].split("#", 1)[1]


def submit(client, token, **kw):
    return client.post("/api/v1/public/cancel/submit", json={"token": token, "signature": SIG, "signed_by": "Jo A",
                                                             **kw})


def test_upcoming_member_withdraws(admin, rendered):
    start = (today() + timedelta(days=40)).isoformat()
    deps = admin.post("/api/v1/departments", json={"name": "Tennis"}).json()
    m = member(admin, joined_on=start, departments=[{"department_id": deps["id"], "joined_on": start}])
    token = link(admin, m["id"])
    stranger = make_client()
    page = stranger.post("/api/v1/public/cancel/page", json={"token": token}).json()
    assert page["outcome"] == "withdraw" and page["left_on"] is None and page["joined_on"] == start
    done = submit(stranger, token).json()
    assert done["outcome"] == "withdraw"
    got = admin.get(f"/api/v1/members/{m['id']}").json()
    assert got["status"] == "withdrawn" and got["withdrawn_on"] == today().isoformat() and got["left_on"] is None
    assert got["cancellation_id"] is not None
    for status in ("current", "upcoming"):
        ids = [x["id"] for x in admin.get("/api/v1/members", params={"status": status}).json()["items"]]
        assert m["id"] not in ids
    assert [x["id"] for x in admin.get("/api/v1/members", params={"status": "withdrawn"}).json()["items"]] == [m["id"]]
    docs = admin.get(f"/api/v1/members/{m['id']}/documents").json()["items"]
    assert [d["kind"] for d in docs] == ["withdrawal"]
    assert "does not take effect" in text_of(rendered[-1])
    # entered by the club for an upcoming member: also a withdrawal, a last day is refused
    other = member(admin, joined_on=start, first_name="Ben")
    r = admin.post(f"/api/v1/members/{other['id']}/cancel", json={"notice_on": today().isoformat(),
                                                                   "left_on": start})
    assert r.json()["code"] == "withdrawal_no_last_day"
    r = admin.post(f"/api/v1/members/{other['id']}/cancel", json={"notice_on": today().isoformat()})
    assert r.json()["kind"] == "withdrawal"


def test_withdrawn_member_pays_nothing(admin):
    from tests.test_feeruns import CREDITOR

    admin.patch("/api/v1/fees/settings", json={**CREDITOR, "admission_from": "2020-01-01"})
    admin.post("/api/v1/fees/rates", json={"amount_cents": 6000, "valid_from": "2020-01-01"})
    admin.post("/api/v1/fees/rates", json={"kind": "admission", "amount_cents": 2000, "valid_from": "2020-01-01"})
    start = (today() + timedelta(days=10)).isoformat()
    m = member(admin, joined_on=start)
    assert admin.get("/api/v1/fees/admissions", params={"member_id": m["id"]}).json()["items"]
    admin.post(f"/api/v1/members/{m['id']}/cancel", json={"notice_on": today().isoformat()})
    assert admin.get("/api/v1/fees/admissions", params={"member_id": m["id"]}).json()["items"] == []
    from app.feeruns import _facts
    from app.fees import charges, period_of

    with db.session() as s:
        period = period_of(date.fromisoformat(start), 6, 1)
        facts, _ = _facts(s, period)
        assert charges(facts, [], [], {}, period, "month") == []
        mine = next(f for f in facts if f.id == m["id"])
        assert mine.left_on is not None and mine.left_on < mine.joined_on


def test_link_after_club_cancellation_and_revoking(admin):
    m = member(admin)
    token = link(admin, m["id"])
    assert admin.get(f"/api/v1/members/{m['id']}/cancel-link").json()["open"] is True
    admin.post(f"/api/v1/members/{m['id']}/cancel", json={"notice_on": today().isoformat()})
    stranger = make_client()
    assert stranger.post("/api/v1/public/cancel/page", json={"token": token}).json()["code"] == "link_invalid"
    assert admin.get(f"/api/v1/members/{m['id']}/cancel-link").json()["open"] is False
    # a link stops when the last day is set in the form, and can be stopped by hand
    other = member(admin, first_name="Ben")
    token = link(admin, other["id"])
    admin.post(f"/api/v1/members/{other['id']}/cancel-link/revoke")
    assert stranger.post("/api/v1/public/cancel/page", json={"token": token}).json()["code"] == "link_invalid"
    token = link(admin, other["id"])
    admin.patch(f"/api/v1/members/{other['id']}", json={"left_on": "2030-12-31"})
    assert stranger.post("/api/v1/public/cancel/page", json={"token": token}).json()["code"] == "link_invalid"


def test_repeated_send_gets_the_same_answer(admin):
    m = member(admin)
    token = link(admin, m["id"])
    stranger = make_client()
    first = submit(stranger, token, reason="Umzug").json()
    again = submit(stranger, token, reason="Umzug").json()
    assert again == first and first["outcome"] == "leave"
    assert submit(stranger, token, reason="anders").json()["code"] == "link_invalid"
    assert len(admin.get(f"/api/v1/members/{m['id']}/documents").json()["items"]) == 1
    with db.session() as s:
        rows = list(s.scalars(select(AuditLog).where(AuditLog.command == "cancel_submit")))
    assert [r.target for r in rows] == [str(m["id"]), str(m["id"])]


def test_minor_cancels_by_link(admin, rendered):
    m = member(admin, first_name="Mia", birth_date=(TODAY - timedelta(days=365 * 10)).isoformat())
    token = link(admin, m["id"])
    stranger = make_client()
    assert stranger.post("/api/v1/public/cancel/page", json={"token": token}).json()["minor"] is True
    assert submit(stranger, token, signed_by="Eva A").status_code == 200
    text = text_of(rendered[-1])
    assert "As parent or guardian I cancel the membership of Mia A" in text
    assert "Eva A · " in text and "for Mia A" in text
    assert "signed on screen through a personal link" in text and "(Europe/Berlin)" in text


def test_future_notice_and_early_last_day(admin):
    m = member(admin)
    tomorrow = (today() + timedelta(days=1)).isoformat()
    assert admin.post(f"/api/v1/members/{m['id']}/cancel", json={"notice_on": tomorrow}).json()["code"] == \
        "notice_future"
    early = admin.post(f"/api/v1/members/{m['id']}/cancel", json={"notice_on": "2026-05-19", "left_on": "2026-05-31"})
    assert early.status_code == 409 and early.json()["code"] == "cancel_early"
    assert early.json()["earliest"] == "2026-06-30"
    before = admin.post(f"/api/v1/members/{m['id']}/cancel", json={"notice_on": "2026-05-19", "left_on": "2026-05-01"})
    assert before.json()["code"] == "cancel_early"
    ok = admin.post(f"/api/v1/members/{m['id']}/cancel", json={"notice_on": "2026-05-19", "left_on": "2026-05-31",
                                                                "confirm": True})
    assert ok.status_code == 200
    assert admin.get(f"/api/v1/members/{m['id']}").json()["left_on"] == "2026-05-31"


def test_taking_a_cancellation_back(admin, rendered):
    deps = admin.post("/api/v1/departments", json={"name": "Tennis"}).json()
    m = member(admin, departments=[{"department_id": deps["id"], "joined_on": "2020-01-01"}])
    notice = today().isoformat()
    doc = admin.post(f"/api/v1/members/{m['id']}/cancel", json={"notice_on": notice}).json()
    got = admin.get(f"/api/v1/members/{m['id']}").json()
    assert got["cancellation_id"] == doc["id"] and got["departments"][0]["left_on"] == got["left_on"]
    # the form cannot change what the signed cancellation set
    r = admin.patch(f"/api/v1/members/{m['id']}", json={"left_on": None})
    assert r.json()["code"] == "cancellation_on_file"
    taken = admin.post(f"/api/v1/members/{m['id']}/cancel/withdraw").json()
    assert taken["withdrawn_at"] and taken["withdrawn_by"] == "anna"
    got = admin.get(f"/api/v1/members/{m['id']}").json()
    assert got["left_on"] is None and got["notice_on"] is None and got["cancellation_id"] is None
    assert got["departments"][0]["left_on"] is None and got["status"] == "active"
    assert admin.post(f"/api/v1/members/{m['id']}/cancel/withdraw").json()["code"] == "no_cancellation"
    with db.session() as s:
        assert s.scalar(select(AuditLog.target).where(AuditLog.command == "member_cancel_withdraw")) == str(m["id"])
    # now the form may set leaving data again
    assert admin.patch(f"/api/v1/members/{m['id']}", json={"notice_on": notice}).status_code == 200


def test_fees_off_and_portal_off(admin):
    admin.patch("/api/v1/club/modules", json={"fees": False})
    m = member(admin)
    token = link(admin, m["id"])
    page = make_client().post("/api/v1/public/cancel/page", json={"token": token}).json()
    end = (today().replace(day=1) + timedelta(days=32)).replace(day=1) - timedelta(days=1)
    assert page["left_on"] == end.isoformat()
    admin.patch("/api/v1/club/modules", json={"portal": False})
    assert make_client().post("/api/v1/public/cancel/page", json={"token": token}).json()["code"] == "link_invalid"
    assert admin.post(f"/api/v1/members/{m['id']}/cancel-link").json()["code"] == "module_off"
    r = admin.post(f"/api/v1/members/{m['id']}/cancel", json={"notice_on": today().isoformat()})
    assert r.status_code == 200 and admin.get(f"/api/v1/members/{m['id']}").json()["left_on"] == end.isoformat()
