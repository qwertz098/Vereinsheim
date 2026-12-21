"""The members' side of the work hours, without an account:

- the **helper link** (kind "helper", `/helper#<token>`, made by the board for a member, works for `link_days`):
  shifts ahead of open tasks, signing up and cancelling for oneself and the family (a full shift puts them on its
  waiting list), the year's account of the family, hours reported for the board to confirm, and for a task's lead
  the shifts to confirm afterwards;
- the **coach link** (`app/coachlinks.py`): a coach who leads a task confirms its shifts there too.

Every change through a link counts against the link (`CHANGES` per 15 minutes; a stolen link cannot flood the lists),
on top of the guessing limit of every link (`links.resolve`).
"""

from datetime import date, datetime, timedelta
from typing import Annotated, Literal

from pydantic import Field, StringConstraints
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import coachlinks, links
from ..auth import THROTTLE
from ..commands import CommandError, Context, command
from ..dates import local, today
from ..members import member_current
from ..models import Member, PersonalLink, utcnow
from ..schemas import Out
from . import core
from .admin import TAG, SlotOut, bookings_out, tasks_out
from .models import WhBooking, WhSignup, WhSlot, WhTask

CHANGES = 30  # changes through one helper link per 15 minutes


def _resolve(ctx: Context, token: str) -> tuple[PersonalLink, Member]:
    core.require(ctx)
    s = ctx.session
    link = links.resolve(s, core.LINK_KIND, token, ctx.client_ip)
    m = s.get(Member, link.member_id) if link.member_id else None
    if m is None or m.archived_on is not None or s.scalar(
            select(Member.id).where(Member.id == m.id, member_current(today().isoformat()))) is None:
        raise CommandError("link_invalid", 404)
    ctx.actor = links.actor(link)
    return link, m


def _count(link: PersonalLink) -> None:
    wait = THROTTLE.attempt({f"helper:{link.id}": CHANGES})
    if wait:
        raise CommandError("too_many_attempts", 429, (wait + 59) // 60, retry_after=wait)


class Person(Out):
    id: int
    first_name: str


class MySignup(Out):
    id: int
    slot_id: int
    member_id: int
    state: str  # signed | waiting
    outcome: str
    cancellable: bool
    what: str  # the task and the shift's label
    day: str
    start_time: str


class OpenSlot(Out):
    id: int
    label: str
    day: str
    start_time: str
    end_time: str
    needed: int
    signed: int
    waiting: int
    minutes: int


class OpenTask(Out):
    id: int
    name: str
    day: str
    end_day: str | None
    place: str
    note: str
    slots: list[OpenSlot]


class MyHours(Out):
    id: int
    member_id: int
    first_name: str
    day: str
    minutes: int
    what: str
    state: str  # booked | proposed


class ShiftToConfirm(Out):
    slot: SlotOut
    task_name: str


class HelperPage(Out):
    first_name: str
    year: int
    people: list[Person]  # the member and their family (today's members)
    owed: int  # the year's account of the member, or of the family where it does its hours together
    done: int
    missing: int
    proposed: int  # reported minutes still to confirm
    tasks: list[OpenTask]
    signups: list[MySignup]
    hours: list[MyHours]
    leads: list[ShiftToConfirm]  # shifts the member confirms
    cancel_hours: int
    report_hours: bool
    expires_at: str | None


def _starts(slot: WhSlot) -> datetime:
    return datetime.fromisoformat(f"{slot.day}T{slot.start_time}")


def _cancellable(slot: WhSlot, hours: int) -> bool:
    now = local(utcnow()).replace(tzinfo=None)
    return _starts(slot) - timedelta(hours=hours) > now


def _account(s: Session, ids: list[int], year: int) -> tuple[int, int, int]:
    _, found = core.accounts(s, year)
    owed = done = missing = 0
    for a in found:
        if set(a.member_ids) & set(ids):
            owed, done, missing = owed + a.owed, done + a.done, missing + a.missing
    return owed, done, missing


def _leads(s: Session, member_id: int) -> list[ShiftToConfirm]:
    slots = core.leads(s, member_id)
    if not slots:
        return []
    tasks = {t.id: t for t in s.scalars(select(WhTask).where(WhTask.id.in_({x.task_id for x in slots})))}
    outs = {o.id: o for t in tasks.values() for o in tasks_out(s, [t])[0].slots}
    return [ShiftToConfirm(slot=outs[x.id], task_name=tasks[x.task_id].name) for x in slots if x.id in outs]


def page(s: Session, link: PersonalLink, m: Member) -> HelperPage:
    cfg = core.load(s)
    year = today().year
    family = core.family_of(s, m)
    ids = [x.id for x in family]
    first = {x.id: x.first_name for x in family}
    day = today().isoformat()
    tasks = list(s.scalars(select(WhTask).where(WhTask.open.is_(True), WhTask.id.in_(
        select(WhSlot.task_id).where(WhSlot.day >= day))).order_by(WhTask.day, WhTask.id)))
    open_tasks = []
    for t in tasks_out(s, tasks, with_people=False):
        slots = [OpenSlot(id=x.id, label=x.label, day=x.day, start_time=x.start_time, end_time=x.end_time,
                          needed=x.needed, signed=x.signed, waiting=x.waiting, minutes=x.minutes)
                 for x in t.slots if x.day >= day]
        open_tasks.append(OpenTask(id=t.id, name=t.name, day=t.day, end_day=t.end_day, place=t.place, note=t.note,
                                   slots=slots))
    mine = list(s.scalars(select(WhSignup).join(WhSlot).where(WhSignup.member_id.in_(ids), WhSlot.day >= day)))
    own = {x.id: x for x in s.scalars(select(WhSlot).where(WhSlot.id.in_({r.slot_id for r in mine})))}
    names = {t.id: t.name for t in s.scalars(select(WhTask).where(WhTask.id.in_({x.task_id for x in own.values()})))}
    signups = [MySignup(id=r.id, slot_id=r.slot_id, member_id=r.member_id, state=r.state, outcome=r.outcome,
                        cancellable=_cancellable(own[r.slot_id], cfg.cancel_hours),
                        what=" · ".join(x for x in (names.get(own[r.slot_id].task_id, ""), own[r.slot_id].label) if x),
                        day=own[r.slot_id].day, start_time=own[r.slot_id].start_time)
               for r in sorted(mine, key=lambda r: (own[r.slot_id].day, own[r.slot_id].start_time))]
    rows = list(s.scalars(select(WhBooking).where(WhBooking.member_id.in_(ids), WhBooking.year == year)
                          .order_by(WhBooking.day.desc(), WhBooking.id.desc())))
    hours = [MyHours(id=b.id, member_id=b.member_id, first_name=first.get(b.member_id, ""), day=b.day,
                     minutes=b.minutes, what=" · ".join(x for x in (b.task_name, b.note) if x), state=b.state)
             for b in bookings_out(s, rows)]
    owed, done, missing = _account(s, ids, year)
    return HelperPage(first_name=m.first_name, year=year, people=[Person(id=x.id, first_name=x.first_name)
                                                                  for x in family],
                      owed=owed, done=done, missing=missing,
                      proposed=sum(h.minutes for h in hours if h.state == "proposed"), tasks=open_tasks,
                      signups=signups, hours=hours, leads=_leads(s, m.id), cancel_hours=cfg.cancel_hours,
                      report_hours=cfg.report_hours, expires_at=link.expires_at)


@command("helper_page", "A member's helper link: shifts ahead to sign up for, their family's sign-ups and hours of the "
         "year, and shifts they confirm as a lead.", input=links.TokenIn, output=HelperPage, method="POST",
         path="/public/helper/page", access="link", tag=TAG, write=False)
def helper_page(ctx: Context, p: links.TokenIn) -> HelperPage:
    link, m = _resolve(ctx, p.token)
    return page(ctx.session, link, m)


def _family_member(s: Session, m: Member, member_id: int) -> Member:
    for x in core.family_of(s, m):
        if x.id == member_id:
            return x
    raise CommandError("wh_not_family", 403)


class SignupIn(links.TokenIn):
    slot_id: int
    member_id: int  # the link's member or one of their family


@command("helper_signup", "Sign up for a shift through a helper link (oneself or somebody of the family); a full shift "
         "puts them on its waiting list.", input=SignupIn, output=HelperPage, method="POST",
         path="/public/helper/signup", access="link", tag=TAG)
def helper_signup(ctx: Context, p: SignupIn) -> HelperPage:
    link, m = _resolve(ctx, p.token)
    s = ctx.session
    _count(link)
    who = _family_member(s, m, p.member_id)
    slot = s.get(WhSlot, p.slot_id)
    task = s.get(WhTask, slot.task_id) if slot else None
    if slot is None or task is None or not task.open:
        raise CommandError("wh_shift_closed", 409)
    if not _cancellable(slot, 0):
        raise CommandError("wh_shift_begun", 409)
    core.sign_up(s, slot, who.id, ctx.actor, "link")
    return page(s, link, m)


class CancelIn(links.TokenIn):
    signup_id: int


@command("helper_cancel", "Cancel a sign-up through a helper link, until the hours before the shift the club set; the "
         "first one waiting moves up.", input=CancelIn, output=HelperPage, method="POST",
         path="/public/helper/cancel", access="link", tag=TAG)
def helper_cancel(ctx: Context, p: CancelIn) -> HelperPage:
    link, m = _resolve(ctx, p.token)
    s = ctx.session
    _count(link)
    row = s.get(WhSignup, p.signup_id)
    if row is None:
        raise CommandError("wh_unknown_signup", 400, p.signup_id)
    _family_member(s, m, row.member_id)
    slot = s.get(WhSlot, row.slot_id)
    if slot is None or not _cancellable(slot, core.load(s).cancel_hours):
        raise CommandError("wh_cancel_late", 409, core.load(s).cancel_hours)
    core.withdraw(s, row)
    return page(s, link, m)


class ReportIn(links.TokenIn):
    member_id: int
    day: date
    minutes: Annotated[int, Field(ge=1, le=1440)]
    note: Annotated[str, StringConstraints(min_length=1, max_length=300)]  # what was done


@command("helper_report", "Report hours done through a helper link (where the club allows it): they count once the "
         "board confirms them.", input=ReportIn, output=HelperPage, method="POST", path="/public/helper/report",
         access="link", tag=TAG)
def helper_report(ctx: Context, p: ReportIn) -> HelperPage:
    link, m = _resolve(ctx, p.token)
    s = ctx.session
    _count(link)
    if not core.load(s).report_hours:
        raise CommandError("wh_report_off", 409)
    who = _family_member(s, m, p.member_id)
    if p.day > today() or p.day.year < today().year - 1:
        raise CommandError("wh_report_day", 400)
    core.book(s, who.id, p.day.isoformat(), p.minutes, ctx.actor, note=p.note, state="proposed")
    return page(s, link, m)


class LinkConfirmIn(links.TokenIn):
    slot_id: int
    outcomes: dict[int, Literal["done", "absent", ""]] = Field(min_length=1, max_length=500)


def _lead_slot(s: Session, member_id: int, slot_id: int) -> WhSlot:
    for slot in core.leads(s, member_id):
        if slot.id == slot_id:
            return slot
    raise CommandError("wh_not_lead", 403)


@command("helper_confirm", "A task's lead confirms through their helper link who did a shift (hours booked) and who "
         "did not come.", input=LinkConfirmIn, output=HelperPage, method="POST", path="/public/helper/confirm",
         access="link", tag=TAG)
def helper_confirm(ctx: Context, p: LinkConfirmIn) -> HelperPage:
    link, m = _resolve(ctx, p.token)
    s = ctx.session
    _count(link)
    core.confirm(s, _lead_slot(s, m.id, p.slot_id), p.outcomes, ctx.actor)
    return page(s, link, m)


# --- the coach link --------------------------------------------------------------------------------------------------

class CoachShifts(Out):
    leads: list[ShiftToConfirm]


class CoachConfirmIn(coachlinks.CoachIn):
    slot_id: int
    outcomes: dict[int, Literal["done", "absent", ""]] = Field(min_length=1, max_length=500)


def _coach(ctx: Context, token: str, pin: str) -> coachlinks.Coach:
    core.require(ctx)
    coach = coachlinks.resolve(ctx, token, pin)
    if not coach.workhours:
        raise CommandError("link_invalid", 404)
    return coach


@command("coach_workhours_page", "A coach's link: the shifts of tasks they lead, to confirm who helped.",
         input=coachlinks.CoachIn, output=CoachShifts, method="POST", path="/public/coach/workhours/page",
         access="link", tag=TAG, write=False)
def coach_workhours_page(ctx: Context, p: coachlinks.CoachIn) -> CoachShifts:
    coach = _coach(ctx, p.token, p.pin)
    return CoachShifts(leads=_leads(ctx.session, coach.member.id))


@command("coach_workhours_confirm", "A coach who leads a task confirms through their link who did a shift (hours "
         "booked) and who did not come.", input=CoachConfirmIn, output=CoachShifts, method="POST",
         path="/public/coach/workhours/confirm", access="link", tag=TAG)
def coach_workhours_confirm(ctx: Context, p: CoachConfirmIn) -> CoachShifts:
    coach = _coach(ctx, p.token, p.pin)
    s = ctx.session
    core.confirm(s, _lead_slot(s, coach.member.id, p.slot_id), p.outcomes, ctx.actor)
    return CoachShifts(leads=_leads(s, coach.member.id))
