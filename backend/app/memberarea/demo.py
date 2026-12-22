"""The members' area of the demo club: switched on, with one parent's access (the member with most children under 18).
In the public demo the sign-in page opens it with a button (`signin.my_demo`), since nothing is sent there and nobody
chooses a password."""

from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import modules
from ..commands import Context, run
from ..dates import today
from ..members import group_current
from ..models import MemberGroup
from . import access
from .models import MaAccount


def seed(ctx: Context, lang: str) -> None:
    s = ctx.session
    run(ctx, "club_modules_update", {"memberarea": True})
    club = access.Club(s)
    parents = [h for h in club.holders() if h.member is not None and h.me is not None and h.children]
    if parents:
        parent = max(parents, key=lambda h: len(h.children))
        access.account_for(s, club, parent)
        _something_to_see(ctx, [c.id for c in parent.children], lang)


def _something_to_see(ctx: Context, children: list[int], lang: str) -> None:
    """For the children: opened training plans, a training they will miss, and a discipline with a curve."""
    s, t = ctx.session, today()
    on = modules.enabled(s)
    groups = {member_id: list(s.scalars(select(MemberGroup.group_id).where(
        MemberGroup.member_id == member_id, group_current(t.isoformat())))) for member_id in children}
    if on.get("training"):
        from ..training.models import TrPlan

        for plan_id in s.scalars(select(TrPlan.id).where(
                TrPlan.group_id.in_({g for mine in groups.values() for g in mine}))).all():
            run(ctx, "training_plan_share", {"id": plan_id, "shared": True})
    if on.get("attendance"):
        from ..attendance import core
        from ..attendance.models import AttAbsence

        for member_id, mine in groups.items():
            coming = [x for x in core.sessions(s, mine, t + timedelta(days=8), t + timedelta(days=21))
                      if x.schedule_id is not None and not x.cancelled]
            if coming:
                s.add(AttAbsence(member_id=member_id, group_id=coming[0].group_id, schedule_id=coming[0].schedule_id,
                                 day=coming[0].day))
    if on.get("competitions"):
        from ..competitions.core import eligible

        jump = run(ctx, "competition_discipline_save", {
            "name": "Weitsprung" if lang == "de" else "Long jump", "measure": "distance", "unit": "m",
            "decimals": 2}).id
        for days, centimetres in ((150, 205), (95, 220), (50, 216), (12, 235)):
            day = (t - timedelta(days=days)).isoformat()
            event = run(ctx, "competition_save", {"name": "Vereinsmessen" if lang == "de" else "Club trials",
                                                  "kind": "friendly", "level": "club", "start_date": day}).id
            for n, member_id in enumerate(children):
                if member_id in eligible(s, day, [member_id]):
                    run(ctx, "competition_entry_save", {
                        "event_id": event, "member_id": member_id, "discipline_id": jump, "state": "started",
                        "result": f"{(centimetres + 30 * n) / 100:.2f}"})
    s.flush()


def demo_account(s: Session) -> MaAccount | None:
    """The first account that is not blocked: the one made by `seed`."""
    return s.scalar(select(MaAccount).where(MaAccount.disabled.is_(False)).order_by(MaAccount.id).limit(1))
