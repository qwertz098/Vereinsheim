"""The coach payments on the coach's link (read only): the own sessions of a year with their state (waiting for the
board's confirmation, rejected, in a draft, paid, not settled yet), the own settlements and the allowance of the year.
No rates of others, no bank data beyond the masked account of the own settlements."""

import json

from pydantic import Field
from sqlalchemy import select

from .. import coachlinks
from .. import settings as club_settings
from ..attendance import plan
from ..attendance.models import AttEntry, AttSession
from ..coachlinks import CoachIn
from ..commands import Context, command
from ..dates import today
from ..models import SportGroup
from ..schemas import Out
from . import core
from .models import CpConfirmation, CpItem, CpRun


class CoachPayIn(CoachIn):
    year: int | None = Field(default=None, ge=2000, le=2100)  # left out: this year


class OwnSession(Out):
    session_id: int
    day: str
    group: str
    start_time: str
    end_time: str
    minutes: int
    role: str
    added_by_coach: bool
    state: str  # waiting | rejected | paid | draft | open
    amount: int | None  # what a run gives for it (draft or paid)


class OwnSettlement(Out):
    run_id: int
    period_start: str
    period_end: str
    status: str  # final | cancelled
    pay_on: str | None
    sessions: int
    amount: int
    account: str  # masked


class CoachPayments(Out):
    year: int
    currency: str
    sessions: list[OwnSession]
    settlements: list[OwnSettlement]
    allowance: str  # uel | ehrenamt | none
    limit: int | None
    paid: int  # final runs of the year
    remaining: int | None
    declared: bool  # the declaration of the year is recorded


@command("coach_payments", "The coach's own payments (read only): sessions of a year led as coach or helper with "
         "their state (waiting for confirmation, rejected, in a draft, paid), own settlements and the allowance of "
         "the year.", input=CoachPayIn, output=CoachPayments, method="POST", path="/public/coach/payments",
         access="link", tag="coachpay", write=False, audit=True)
def coach_payments(ctx: Context, p: CoachPayIn) -> CoachPayments:
    core.require(ctx)
    s = ctx.session
    coach = coachlinks.resolve(ctx, p.token, p.pin)
    mid = coach.member.id
    year = p.year or today().year
    rows = s.execute(select(AttEntry.role, AttSession).join(AttSession, AttEntry.session_id == AttSession.id).where(
        AttEntry.member_id == mid, AttEntry.role.in_(core.LEAD), AttEntry.status == "present",
        AttSession.cancelled.is_(False), AttSession.day >= f"{year}-01-01", AttSession.day <= f"{year}-12-31")
        .order_by(AttSession.day.desc(), AttSession.start_time.desc())).all()
    groups = {g.id: g.name for g in s.scalars(select(SportGroup))}
    decided = {c.session_id: c.state for c in s.scalars(select(CpConfirmation).where(
        CpConfirmation.session_id.in_([r[1].id for r in rows])))}
    in_runs: dict[int, tuple[str, int]] = {}  # session -> (paid | draft, amount)
    items = list(s.execute(select(CpItem, CpRun).join(CpRun).where(CpItem.member_id == mid)
                           .order_by(CpRun.period_start.desc())).all())
    for item, run in items:
        if run.status == "cancelled":
            continue
        for x in json.loads(item.lines):
            state = "paid" if run.status == "final" else "draft"
            if x["session_id"] not in in_runs or state == "paid":
                in_runs[x["session_id"]] = (state, x["amount"])
    sessions = []
    for role, rec in rows:
        added = core.needs_confirmation(rec)
        state, amount = in_runs.get(rec.id, ("open", None))
        if state == "open" and added and decided.get(rec.id) != "confirmed":
            state = "rejected" if decided.get(rec.id) == "rejected" else "waiting"
        sessions.append(OwnSession(session_id=rec.id, day=rec.day, group=groups.get(rec.group_id, ""),
                                   start_time=rec.start_time, end_time=rec.end_time,
                                   minutes=plan.minutes(rec.start_time, rec.end_time), role=role,
                                   added_by_coach=added, state=state, amount=amount))
    settlements = [OwnSettlement(run_id=run.id, period_start=run.period_start, period_end=run.period_end,
                                 status=run.status, pay_on=run.pay_on, sessions=item.sessions, amount=item.amount,
                                 account=item.iban_hint)
                   for item, run in items if run.status != "draft"]
    kind = core.allowance_of(s, [mid])[mid]
    limit = core.allowance_limit(s, year, kind)
    paid = core.used_in_year(s, [mid], year)[mid]
    ctx.audit_target = str(mid)
    return CoachPayments(year=year, currency=club_settings.currency(s), sessions=sessions, settlements=settlements,
                         allowance=kind, limit=limit, paid=paid,
                         remaining=None if limit is None else limit - paid,
                         declared=bool(core.declared(s, [mid], year)))

