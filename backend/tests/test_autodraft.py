"""The automatic draft fee run after a period has ended: chosen by the admin (Kristian, 2026-12-20: "Lasse den Admin
entscheiden automatische oder manuelle zahlläufe"), only from a start period on ("Erst ab Start-Zeitraum")."""

from datetime import date, datetime

import pytest
from sqlalchemy import select

from app import db, feeruns, jobs
from app.models import AuditLog

DAY = date(2026, 7, 2)  # the half-year January to June has ended


@pytest.fixture
def fixed_day(monkeypatch):
    monkeypatch.setattr(feeruns, "today", lambda: DAY)


def setup_club(admin, runs_from="2026-01-01"):
    admin.post("/api/v1/fees/rates", json={"amount_cents": 6000, "valid_from": "2020-01-01"})
    r = admin.post("/api/v1/members", json={"first_name": "Eva", "last_name": "Muster", "joined_on": "2020-01-01"})
    assert r.status_code == 200, r.text
    admin.patch("/api/v1/fees/settings", json={"auto_draft": True, "runs_from": runs_from})


def auto() -> list[int]:
    with db.session(write=True) as s:
        return feeruns.auto_draft(s)


def periods(admin):
    return [(r["period_start"], r["status"], r["auto"]) for r in admin.get("/api/v1/fees/runs").json()["items"]]


def test_by_hand_until_the_admin_chooses(admin, fixed_day):
    admin.post("/api/v1/fees/rates", json={"amount_cents": 6000, "valid_from": "2020-01-01"})
    admin.post("/api/v1/members", json={"first_name": "Eva", "last_name": "Muster", "joined_on": "2020-01-01"})
    settings = admin.get("/api/v1/fees/settings").json()
    assert (settings["auto_draft"], settings["runs_from"]) == (False, None)
    assert auto() == []
    admin.patch("/api/v1/fees/settings", json={"auto_draft": True})
    assert auto() == []  # automatic, but no start period yet
    assert periods(admin) == []


def test_draft_made_once_and_marked(admin, fixed_day):
    setup_club(admin)
    jobs.run_daily()
    runs = admin.get("/api/v1/fees/runs").json()["items"]
    assert [(r["period_start"], r["period_end"], r["status"], r["auto"]) for r in runs] == \
        [("2026-01-01", "2026-06-30", "draft", True)]
    assert admin.get("/api/v1/fees/notices").json() == {"drafts": 1, "auto_drafts": 1, "draft_ids": [runs[0]["id"]]}
    with db.session() as s:
        assert s.scalar(select(AuditLog.actor).where(AuditLog.command == "fee_run_create")) == "system"
    # the next day nothing new; a draft the board deleted is not made again
    assert auto() == []
    admin.delete(f"/api/v1/fees/runs/{runs[0]['id']}")
    assert auto() == []
    assert admin.get("/api/v1/fees/notices").json() == {"drafts": 0, "auto_drafts": 0, "draft_ids": []}


def test_never_before_the_start_period(admin, fixed_day):
    setup_club(admin, runs_from="2026-07-01")
    assert auto() == []  # the half-year that ended starts before runs_from: the club ran it outside
    assert periods(admin) == []


def test_walks_forward_over_missed_periods(admin, fixed_day):
    setup_club(admin, runs_from="2025-01-01")
    assert len(auto()) == 3  # 2025 H1, 2025 H2, 2026 H1: after a pause every ended period since runs_from
    assert sorted(p for p, *_ in periods(admin)) == ["2025-01-01", "2025-07-01", "2026-01-01"]


def test_walk_is_capped(admin, fixed_day):
    setup_club(admin, runs_from="2020-01-01")
    assert len(auto()) == feeruns.AUTO_MAX_PERIODS  # the newest ones


def test_empty_period_is_looked_at_again(admin, fixed_day):
    admin.post("/api/v1/fees/rates", json={"amount_cents": 6000, "valid_from": "2020-01-01"})
    admin.patch("/api/v1/fees/settings", json={"auto_draft": True, "runs_from": "2026-01-01"})
    assert auto() == []  # nobody owes anything: no run, and nothing marked as done
    with db.session() as s:
        from app import settings as club_settings

        assert club_settings.load(s, "fees_auto", feeruns.AutoDraftState).done_until is None
        assert s.scalar(select(AuditLog.id).where(AuditLog.command == "fee_run_create")) is None
    admin.post("/api/v1/members", json={"first_name": "Eva", "last_name": "Muster", "joined_on": "2020-01-01"})
    assert len(auto()) == 1


def test_no_draft_when_the_board_ran_the_period(admin, fixed_day):
    setup_club(admin)
    admin.post("/api/v1/fees/runs", json={"period_start": "2026-01-01"})
    assert auto() == []
    assert len(admin.get("/api/v1/fees/runs").json()["items"]) == 1


def test_switched_off(admin, fixed_day):
    setup_club(admin)
    admin.patch("/api/v1/fees/settings", json={"auto_draft": False})
    assert auto() == []
    admin.patch("/api/v1/fees/settings", json={"auto_draft": True})
    admin.patch("/api/v1/club/modules", json={"fees": False})
    assert auto() == []
    admin.patch("/api/v1/club/modules", json={"fees": True})
    assert auto() != []  # nothing was marked as done while it was off


def test_no_rates(admin, fixed_day):
    admin.post("/api/v1/members", json={"first_name": "Eva", "last_name": "Muster", "joined_on": "2020-01-01"})
    admin.patch("/api/v1/fees/settings", json={"auto_draft": True, "runs_from": "2026-01-01"})
    assert auto() == []  # no rates yet
    admin.post("/api/v1/fees/rates", json={"amount_cents": 6000, "valid_from": "2026-07-01"})
    assert auto() == []  # rates only from the next period: nobody owes anything
    assert admin.get("/api/v1/fees/runs").json()["items"] == []


def test_notices_count_only_ended_periods(admin, fixed_day):
    setup_club(admin)
    admin.post("/api/v1/fees/runs", json={"period_start": "2026-07-01", "unfinished_ok": True})
    assert admin.get("/api/v1/fees/notices").json()["drafts"] == 0


def test_job_timing():
    at = datetime(2026, 12, 20, 2, 0)
    assert jobs.due(None, at)
    assert not jobs.due(at, datetime(2026, 12, 20, 2, 59))
    assert jobs.due(at, datetime(2026, 12, 20, 3, 5))  # the night run
    assert not jobs.due(datetime(2026, 12, 20, 3, 5), datetime(2026, 12, 20, 3, 50))
    assert jobs.due(datetime(2026, 12, 20, 23, 30), datetime(2026, 12, 21, 0, 30))  # the date changed
    assert jobs.seconds_until_next_wake(datetime(2026, 12, 20, 2, 30)) == 1800
    assert jobs.seconds_until_next_wake(datetime(2026, 12, 20, 2, 59, 30)) == 60
