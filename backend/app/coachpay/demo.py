"""The coach payments of the demo club (`app.demo` calls `demo_seed` after the attendance lists): monthly runs, rates
for the club (coaches per hour, helpers per session), a higher rate for the volleyball group and one person, a final
run of last month, a draft of this month with a session a coach added on the phone that waits for the board's
confirmation, and a declaration. Everything but that one session goes through the usual commands."""

from datetime import timedelta

from sqlalchemy import select

from ..attendance.core import COACH_ACTOR
from ..attendance.models import AttEntry, AttSession
from ..commands import CommandError, Context, run
from ..dates import today
from ..models import MemberGroup, PersonalLink, SportGroup
from . import core


def seed(ctx: Context, lang: str) -> None:
    s = ctx.session
    t = today()
    run(ctx, "club_modules_update", {"coachpay": True})
    run(ctx, "coachpay_settings_update", {"period": "month"})
    since = (t - timedelta(days=400)).replace(day=1).isoformat()
    run(ctx, "coachpay_rate_save", {"scope": "club", "role": "coach", "unit": "hour", "amount": 1500,
                                    "valid_from": since})
    run(ctx, "coachpay_rate_save", {"scope": "club", "role": "helper", "unit": "session", "amount": 800,
                                    "valid_from": since})
    groups = list(s.scalars(select(SportGroup).order_by(SportGroup.sort, SportGroup.id)))
    if len(groups) > 1:  # the volleyball group: a licensed coach, per session
        run(ctx, "coachpay_rate_save", {"scope": "group", "scope_id": groups[1].id, "role": "coach",
                                        "unit": "session", "amount": 3500, "valid_from": since})
    # last month, final
    first_this, _ = core.period_of(t, "month")
    last_start, _ = core.period_of(first_this - timedelta(days=1), "month")
    done = run(ctx, "coachpay_run_create", {"day": last_start.isoformat()})
    try:
        run(ctx, "coachpay_run_finalize", {"id": done.id, "check": done.check, "accept_unpaid": True,
                                           "accept_over_allowance": [i.member_id for i in done.items
                                                                     if i.member_id is not None]})
    except CommandError:
        pass  # a club without its account (another currency, no IBAN): the draft stays
    # a session a coach added on the phone yesterday (or today), not confirmed yet
    link = s.scalar(select(PersonalLink).where(PersonalLink.kind == "coach", PersonalLink.revoked_at.is_(None))
                    .order_by(PersonalLink.id))
    if link is not None and link.member_id is not None:
        day = max(first_this, t - timedelta(days=1)).isoformat()
        group_id = s.scalar(select(MemberGroup.group_id).where(MemberGroup.member_id == link.member_id,
                                                               MemberGroup.role.in_(core.LEAD)))
        if group_id is not None:
            rec = AttSession(group_id=group_id, day=day, start_time="17:00", end_time="18:30",
                             place="", note="Zusatztraining" if lang == "de" else "Extra training",
                             client_key="demo-extra", created_by=f"{COACH_ACTOR}{link.id}")
            s.add(rec)
            s.flush()
            s.add(AttEntry(session_id=rec.id, member_id=link.member_id, role="coach", status="present",
                           recorded_by=rec.created_by))
            s.flush()
            run(ctx, "coachpay_declaration_save", {"member_id": link.member_id, "year": t.year,
                                                   "declared_on": first_this.isoformat()})
    run(ctx, "coachpay_run_create", {"day": t.isoformat()})
