"""A coach link with a PIN can write in every part: the PIN check writes in a transaction of its own, so the request's
session must not already hold the write lock when a command comes to it (lifecycle test, 2026-12-22)."""

from sqlalchemy import select

from app import coachlinks, db
from app.commands import Context
from app.models import Member

from .test_training import API, Club, coach_call, coach_link, ok


def test_pin_check_after_the_command_has_read(admin):
    club = Club(admin)
    token = coach_link(club)
    link_id = next(c["link"]["id"] for c in ok(admin.get(f"{API}/coaches"))["items"] if c["member_id"] == club.coach)
    ok(admin.put(f"{API}/coaches/links/{link_id}/pin", json={"pin": "4711"}))
    with db.session(write=True) as s:
        s.scalar(select(Member.id))  # what modules.require does in every part's commands: the write lock is taken
        ctx = Context(session=s, actor="anonymous", client_ip="10.0.0.2")
        assert coachlinks.resolve(ctx, token, "4711").member.id == club.coach


def test_a_coach_with_a_pin_saves_a_training_plan(admin):
    club = Club(admin)
    token = coach_link(club)
    link_id = next(c["link"]["id"] for c in ok(admin.get(f"{API}/coaches"))["items"] if c["member_id"] == club.coach)
    ok(admin.put(f"{API}/coaches/links/{link_id}/pin", json={"pin": "4711"}))
    ok(coach_call(token)("training/plan/save", pin="4711", **club.ref(),
                         items=[{"phase": "main", "title": "Ball school", "minutes": 25}]))
