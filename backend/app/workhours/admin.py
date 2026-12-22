"""The administration's commands of the work hours (module "workhours", right "workhours": board and membership role):
settings, tasks with their shifts and sign-ups, booked hours, exemptions, the year's balances, helper links. Closing a
year (further claims for missing hours) is the board's alone (right "workhours.charge"): `years.py`."""

from datetime import date, timedelta
from typing import Annotated, Literal

from pydantic import Field, StringConstraints
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .. import archive, links
from .. import settings as club_settings
from ..commands import CommandError, Context, NotFound, command
from ..dates import today
from ..db import fold
from ..members import member_current
from ..models import FeeCategory, Member, PersonalLink
from ..schemas import ById, Empty, In, Line, Ok, Out
from . import core
from .models import WhBooking, WhExemption, WhSignup, WhSlot, WhTask

TAG = "workhours"
Time = Annotated[str, StringConstraints(pattern=r"^([01][0-9]|2[0-3]):[0-5][0-9]$")]
Note = Annotated[str, StringConstraints(max_length=500)]
Year = Annotated[int, Field(ge=2000, le=2100)]
Minutes = Annotated[int, Field(ge=1, le=1440)]


def _member(s: Session, member_id: int) -> Member:
    m = s.get(Member, member_id)
    if m is None:
        raise CommandError("unknown_member", 400, member_id)
    return m


def current(s: Session, m: Member, day: str) -> None:
    """Members who are archived or not a member on `day` get no shifts and no hours."""
    archive.check_not_archived(m)
    if s.scalar(select(Member.id).where(Member.id == m.id, member_current(day))) is None:
        raise CommandError("wh_not_member", 409, day)


# --- settings ---------------------------------------------------------------------------------------------------------

class CategoryRef(Out):
    id: int
    name: str


class SettingsOut(Out):
    minutes: int
    age_from: int | None
    age_to: int | None
    category_minutes: dict[str, int]
    fee_exempt_free: bool
    family: bool
    family_cap: int | None
    paused_free: bool
    prorate: bool
    rate: int
    cancel_hours: int
    report_hours: bool
    link_days: int
    currency: str
    categories: list[CategoryRef]  # the fee categories, for minutes of their own
    fees: bool  # the module "fees" is on: closing a year makes further claims


def settings_out(s: Session) -> SettingsOut:
    from .. import modules

    cfg = core.load(s)
    cats = [CategoryRef(id=c.id, name=c.name) for c in s.scalars(select(FeeCategory).order_by(FeeCategory.sort,
                                                                                            FeeCategory.id))]
    return SettingsOut(**cfg.model_dump(), currency=club_settings.currency(s), categories=cats,
                       fees=bool(modules.enabled(s).get("fees")))


@command("workhours_settings", "Settings of the work hours: hours per member and year, ages, fee categories, "
         "families, proration, the rate per missing hour, cancelling and reporting through the helper link.",
         input=Empty, output=SettingsOut, method="GET", path="/workhours/settings", tag=TAG)
def workhours_settings(ctx: Context, _: Empty) -> SettingsOut:
    core.require(ctx)
    return settings_out(ctx.session)


class SettingsUpdate(In):
    minutes: int | None = Field(default=None, ge=0, le=100 * 60)
    age_from: int | None = Field(default=None, ge=0, le=120)
    age_to: int | None = Field(default=None, ge=0, le=120)
    category_minutes: dict[str, Annotated[int, Field(ge=0, le=100 * 60)]] | None = None
    fee_exempt_free: bool | None = None
    family: bool | None = None
    family_cap: int | None = Field(default=None, ge=0, le=500 * 60)
    paused_free: bool | None = None
    prorate: bool | None = None
    rate: int | None = Field(default=None, ge=0, le=1_000_000)
    cancel_hours: int | None = Field(default=None, ge=0, le=24 * 30)
    report_hours: bool | None = None
    link_days: int | None = Field(default=None, ge=1, le=5 * 365)


@command("workhours_settings_update", "Change the settings of the work hours; fields left out stay, null clears an "
         "age limit or the family cap.", input=SettingsUpdate, output=SettingsOut, method="PATCH",
         path="/workhours/settings", tag=TAG)
def workhours_settings_update(ctx: Context, p: SettingsUpdate) -> SettingsOut:
    core.require(ctx)
    s = ctx.session
    changes = {k: getattr(p, k) for k in p.model_fields_set}
    for k in ("minutes", "fee_exempt_free", "family", "paused_free", "prorate", "rate", "cancel_hours", "report_hours",
              "link_days", "category_minutes"):
        if k in changes and changes[k] is None:
            del changes[k]
    if "category_minutes" in changes:
        known = {str(c) for c in s.scalars(select(FeeCategory.id))}
        if set(changes["category_minutes"]) - known:
            raise CommandError("unknown_category", 400, min(set(changes["category_minutes"]) - known))
    after = core.load(s).model_copy(update=changes)
    if after.age_from is not None and after.age_to is not None and after.age_from > after.age_to:
        raise CommandError("wh_bad_ages", 400)
    club_settings.store(s, core.KEY, after)
    return settings_out(s)


# --- tasks and shifts -------------------------------------------------------------------------------------------------

class SignupOut(Out):
    id: int
    member_id: int
    name: str
    state: str  # signed | waiting
    outcome: str  # "" | done | absent
    via: str  # board | link
    created_at: str


class SlotOut(Out):
    id: int
    task_id: int
    label: str
    day: str
    start_time: str
    end_time: str
    needed: int
    minutes: int
    lead_member_id: int | None
    lead_name: str
    signed: int
    waiting: int
    begun: bool  # confirmed from now on, no more sign-ups through links
    signups: list[SignupOut]


class TaskOut(Out):
    id: int
    name: str
    day: str
    end_day: str | None
    place: str
    note: str
    lead_member_id: int | None
    lead_name: str
    open: bool
    needed: int  # helpers all shifts need together
    signed: int
    waiting: int
    slots: list[SlotOut]


class TaskList(Out):
    items: list[TaskOut]


def _names(s: Session, ids: set[int], archived: bool = True) -> dict[int, str]:
    """Names by member id; `archived` False leaves out archived former members (they are hidden everywhere)."""
    ids.discard(0)
    if not ids:
        return {}
    q = select(Member).where(Member.id.in_(ids))
    return {m.id: core.name(m) for m in s.scalars(q if archived else q.where(Member.archived_on.is_(None)))}


def tasks_out(s: Session, tasks: list[WhTask], with_people: bool = True) -> list[TaskOut]:
    """Tasks with their shifts; archived former members count on past shifts but are not named."""
    ids = [t.id for t in tasks]
    slots = list(s.scalars(select(WhSlot).where(WhSlot.task_id.in_(ids)).order_by(WhSlot.day, WhSlot.start_time,
                                                                                    WhSlot.id))) if ids else []
    signups = list(s.scalars(select(WhSignup).where(WhSignup.slot_id.in_([x.id for x in slots]))
                             .order_by(WhSignup.state, WhSignup.created_at, WhSignup.id))) if slots else []
    names = _names(s, {x.member_id for x in signups} | {x.lead_member_id or 0 for x in slots}
                   | {t.lead_member_id or 0 for t in tasks}, archived=False)
    by_slot: dict[int, list[WhSignup]] = {}
    for x in signups:
        by_slot.setdefault(x.slot_id, []).append(x)
    by_task: dict[int, list[SlotOut]] = {}
    for sl in slots:
        rows = by_slot.get(sl.id, [])
        by_task.setdefault(sl.task_id, []).append(SlotOut(
            id=sl.id, task_id=sl.task_id, label=sl.label, day=sl.day, start_time=sl.start_time, end_time=sl.end_time,
            needed=sl.needed, minutes=sl.minutes,
            lead_member_id=sl.lead_member_id if sl.lead_member_id in names else None,
            lead_name=names.get(sl.lead_member_id or 0, ""),
            signed=sum(1 for r in rows if r.state == "signed"), waiting=sum(1 for r in rows if r.state == "waiting"),
            begun=not core.ahead(sl.day, sl.start_time),
            signups=[SignupOut(id=r.id, member_id=r.member_id, name=names[r.member_id], state=r.state,
                               outcome=r.outcome, via=r.via, created_at=r.created_at)
                     for r in rows if r.member_id in names]
            if with_people else []))
    out = []
    for t in tasks:
        mine = by_task.get(t.id, [])
        out.append(TaskOut(id=t.id, name=t.name, day=t.day, end_day=t.end_day, place=t.place, note=t.note,
                           lead_member_id=t.lead_member_id if t.lead_member_id in names else None,
                           lead_name=names.get(t.lead_member_id or 0, ""),
                           open=t.open, needed=sum(x.needed for x in mine), signed=sum(x.signed for x in mine),
                           waiting=sum(x.waiting for x in mine), slots=mine))
    return out


class TaskFilter(In):
    year: Year | None = None  # tasks of that year; left out: from 30 days back on


@command("workhours_tasks", "Tasks and festivals with their shifts: how many helpers they need, have and wait.",
         input=TaskFilter, output=TaskList, method="GET", path="/workhours/tasks", tag=TAG)
def workhours_tasks(ctx: Context, p: TaskFilter) -> TaskList:
    core.require(ctx)
    q = select(WhTask)
    if p.year is not None:
        q = q.where(WhTask.day >= f"{p.year}-01-01", WhTask.day <= f"{p.year}-12-31")
    else:
        q = q.where(func.coalesce(WhTask.end_day, WhTask.day) >= (today() - timedelta(days=30)).isoformat())
    return TaskList(items=tasks_out(ctx.session, list(ctx.session.scalars(q.order_by(WhTask.day, WhTask.id))),
                                    with_people=False))


def _task(s: Session, task_id: int) -> WhTask:
    t = s.get(WhTask, task_id)
    if t is None:
        raise NotFound()
    return t


@command("workhours_task", "One task with its shifts and who signed up or waits.", input=ById, output=TaskOut,
         method="GET", path="/workhours/tasks/{id}", tag=TAG)
def workhours_task(ctx: Context, p: ById) -> TaskOut:
    core.require(ctx)
    return tasks_out(ctx.session, [_task(ctx.session, p.id)])[0]


class SlotIn(In):
    label: Line = ""
    day: date | None = None  # default: the task's first day
    start_time: Time
    end_time: Time
    needed: int = Field(default=1, ge=1, le=500)
    minutes: Minutes | None = None  # counted per helper; default: the length of the shift
    lead_member_id: int | None = None


class TaskIn(In):
    name: Annotated[str, StringConstraints(min_length=1, max_length=120)]
    day: date
    end_day: date | None = None
    place: Line = ""
    note: Note = ""
    lead_member_id: int | None = None
    open: bool = True
    slots: list[SlotIn] = Field(default_factory=list, max_length=200)


def _check_task_days(day: date, end_day: date | None) -> None:
    if end_day is not None and end_day < day:
        raise CommandError("wh_bad_days", 400)


def _lead(s: Session, member_id: int | None) -> int | None:
    if member_id is None:
        return None
    m = _member(s, member_id)
    archive.check_not_archived(m)
    return m.id


def _slot_fields(s: Session, t: WhTask, x: SlotIn) -> dict:
    day = x.day or date.fromisoformat(t.day)
    last = t.end_day or t.day
    if not (t.day <= day.isoformat() <= last):
        raise CommandError("wh_slot_outside", 400)
    return {"label": x.label, "day": day.isoformat(), "start_time": x.start_time, "end_time": x.end_time,
            "needed": x.needed, "minutes": x.minutes or core.slot_minutes(x.start_time, x.end_time),
            "lead_member_id": _lead(s, x.lead_member_id)}


@command("workhours_task_create", "Add a task or festival, optionally with its shifts.", input=TaskIn,
         output=TaskOut, method="POST", path="/workhours/tasks", tag=TAG)
def workhours_task_create(ctx: Context, p: TaskIn) -> TaskOut:
    core.require(ctx)
    s = ctx.session
    _check_task_days(p.day, p.end_day)
    t = WhTask(name=p.name, day=p.day.isoformat(), end_day=p.end_day.isoformat() if p.end_day else None,
               place=p.place, note=p.note, lead_member_id=_lead(s, p.lead_member_id), open=p.open,
               created_by=ctx.actor)
    s.add(t)
    s.flush()
    for x in p.slots:
        s.add(WhSlot(task_id=t.id, **_slot_fields(s, t, x)))
    s.flush()
    return tasks_out(s, [t])[0]


class TaskUpdate(In):
    id: int
    name: Annotated[str, StringConstraints(min_length=1, max_length=120)] | None = None
    day: date | None = None
    end_day: date | None = None
    place: Line | None = None
    note: Note | None = None
    lead_member_id: int | None = None
    open: bool | None = None


@command("workhours_task_update", "Change a task; fields left out stay (null takes the last day or the lead away). "
         "Its shifts must stay within its days.", input=TaskUpdate, output=TaskOut, method="PATCH",
         path="/workhours/tasks/{id}", tag=TAG)
def workhours_task_update(ctx: Context, p: TaskUpdate) -> TaskOut:
    core.require(ctx)
    s = ctx.session
    t = _task(s, p.id)
    given = p.model_fields_set
    for k in ("name", "place", "note", "open"):
        if k in given and getattr(p, k) is not None:
            setattr(t, k, getattr(p, k))
    if "day" in given and p.day is not None:
        t.day = p.day.isoformat()
    if "end_day" in given:
        t.end_day = p.end_day.isoformat() if p.end_day else None
    _check_task_days(date.fromisoformat(t.day), date.fromisoformat(t.end_day) if t.end_day else None)
    if "lead_member_id" in given:
        t.lead_member_id = _lead(s, p.lead_member_id)
    last = t.end_day or t.day
    if s.scalar(select(WhSlot.id).where(WhSlot.task_id == t.id, (WhSlot.day < t.day) | (WhSlot.day > last))
                .limit(1)) is not None:
        raise CommandError("wh_slot_outside", 400)
    s.flush()
    return tasks_out(s, [t])[0]


@command("workhours_task_delete", "Delete a task with its shifts and sign-ups. Hours booked for it stay (without "
         "the task).", input=ById, output=Ok, method="DELETE", path="/workhours/tasks/{id}", tag=TAG)
def workhours_task_delete(ctx: Context, p: ById) -> Ok:
    core.require(ctx)
    ctx.session.delete(_task(ctx.session, p.id))
    return Ok()


class SlotCreate(SlotIn):
    task_id: int


def _slot(s: Session, slot_id: int) -> WhSlot:
    sl = s.get(WhSlot, slot_id)
    if sl is None:
        raise NotFound()
    return sl


def _slot_out(s: Session, sl: WhSlot) -> SlotOut:
    t = _task(s, sl.task_id)
    return next(x for x in tasks_out(s, [t])[0].slots if x.id == sl.id)


@command("workhours_slot_create", "Add a shift to a task: day, times, how many helpers it needs and the time it "
         "counts per helper (default: its length).", input=SlotCreate, output=SlotOut, method="POST",
         path="/workhours/slots", tag=TAG)
def workhours_slot_create(ctx: Context, p: SlotCreate) -> SlotOut:
    core.require(ctx)
    s = ctx.session
    t = _task(s, p.task_id)
    sl = WhSlot(task_id=t.id, **_slot_fields(s, t, p))
    s.add(sl)
    s.flush()
    return _slot_out(s, sl)


class SlotUpdate(In):
    id: int
    label: Line | None = None
    day: date | None = None
    start_time: Time | None = None
    end_time: Time | None = None
    needed: int | None = Field(default=None, ge=1, le=500)
    minutes: Minutes | None = None  # null: the length of the shift
    lead_member_id: int | None = None


def _check_moved(s: Session, sl: WhSlot, day: str) -> None:
    """A shift somebody is confirmed for keeps its day and times (the hours are booked with them), and everybody
    signed up must be a member on a new day."""
    signups = select(WhSignup.member_id).where(WhSignup.slot_id == sl.id)
    if s.scalar(signups.where(WhSignup.outcome != "").limit(1)) is not None:
        raise CommandError("wh_slot_settled", 409)
    if day != sl.day:
        gone = s.scalar(select(Member).where(Member.id.in_(signups), Member.archived_on.is_(None),
                                             ~member_current(day)).order_by(Member.id).limit(1))
        if gone is not None:
            raise CommandError("wh_signed_not_member", 409, core.name(gone), day)


@command("workhours_slot_update", "Change a shift; more places move people up from the waiting list, fewer keep "
         "everyone signed (the shift shows it is overbooked). Its day and times change only while nobody is confirmed "
         "for it; hours confirmed already keep their time.",
         input=SlotUpdate, output=SlotOut, method="PATCH", path="/workhours/slots/{id}", tag=TAG)
def workhours_slot_update(ctx: Context, p: SlotUpdate) -> SlotOut:
    core.require(ctx)
    s = ctx.session
    sl = _slot(s, p.id)
    t = _task(s, sl.task_id)
    given = p.model_fields_set
    day = p.day.isoformat() if p.day is not None else sl.day
    times = (p.start_time or sl.start_time, p.end_time or sl.end_time)
    times_changed = times != (sl.start_time, sl.end_time)
    if not (t.day <= day <= (t.end_day or t.day)):
        raise CommandError("wh_slot_outside", 400)
    if times_changed or day != sl.day:
        _check_moved(s, sl, day)
    sl.day, (sl.start_time, sl.end_time) = day, times
    if p.minutes is not None:
        sl.minutes = p.minutes
    elif times_changed or "minutes" in given:
        sl.minutes = core.slot_minutes(*times)
    if p.label is not None:
        sl.label = p.label
    if p.needed is not None:
        sl.needed = p.needed
    if "lead_member_id" in given:
        sl.lead_member_id = _lead(s, p.lead_member_id)
    core.promote(s, sl)
    return _slot_out(s, sl)


@command("workhours_slot_delete", "Delete a shift with its sign-ups; hours booked for it stay.", input=ById,
         output=Ok, method="DELETE", path="/workhours/slots/{id}", tag=TAG)
def workhours_slot_delete(ctx: Context, p: ById) -> Ok:
    core.require(ctx)
    ctx.session.delete(_slot(ctx.session, p.id))
    return Ok()


class SignupIn(In):
    id: int  # the shift
    member_id: int
    over: bool = False  # signed even when the shift is full (else on the waiting list)


@command("workhours_signup_add", "Put a member on a shift; when it is full, on its waiting list unless over is true.",
         input=SignupIn, output=SlotOut, method="POST", path="/workhours/slots/{id}/signups", tag=TAG)
def workhours_signup_add(ctx: Context, p: SignupIn) -> SlotOut:
    core.require(ctx)
    s = ctx.session
    sl = _slot(s, p.id)
    m = _member(s, p.member_id)
    current(s, m, sl.day)
    core.sign_up(s, sl, m.id, ctx.actor, "board", over=p.over)
    return _slot_out(s, sl)


@command("workhours_signup_remove", "Take a member off a shift or its waiting list; the first one waiting moves up.",
         input=ById, output=SlotOut, method="DELETE", path="/workhours/signups/{id}", tag=TAG)
def workhours_signup_remove(ctx: Context, p: ById) -> SlotOut:
    core.require(ctx)
    s = ctx.session
    row = s.get(WhSignup, p.id)
    if row is None:
        raise NotFound()
    sl = _slot(s, row.slot_id)
    core.withdraw(s, row)
    return _slot_out(s, sl)


class ConfirmIn(In):
    id: int  # the shift
    outcomes: dict[int, Literal["done", "absent", ""]] = Field(min_length=1, max_length=500)  # sign-up -> outcome


@command("workhours_slot_confirm", "After a shift: who did it (their hours are booked with the shift's day, once) and "
         "who did not come; an empty outcome takes it back.", input=ConfirmIn, output=SlotOut, method="POST",
         path="/workhours/slots/{id}/confirm", tag=TAG)
def workhours_slot_confirm(ctx: Context, p: ConfirmIn) -> SlotOut:
    core.require(ctx)
    s = ctx.session
    sl = _slot(s, p.id)
    core.confirm(s, sl, p.outcomes, ctx.actor)
    return _slot_out(s, sl)


# --- booked hours ----------------------------------------------------------------------------------------------------

class BookingOut(Out):
    id: int
    member_id: int
    name: str
    day: str
    year: int
    minutes: int
    task_id: int | None
    task_name: str
    from_shift: bool  # booked by confirming a shift (changed there)
    note: str
    state: str  # booked | proposed
    created_by: str
    confirmed_by: str
    created_at: str


class BookingList(Out):
    items: list[BookingOut]
    total: int  # booked minutes of the list (proposed ones not counted)


def bookings_out(s: Session, rows: list[WhBooking]) -> list[BookingOut]:
    names = _names(s, {b.member_id for b in rows})
    tasks = {t.id: t.name for t in s.scalars(select(WhTask).where(WhTask.id.in_({b.task_id for b in rows
                                                                                if b.task_id})))}
    return [BookingOut(id=b.id, member_id=b.member_id, name=names.get(b.member_id, ""), day=b.day, year=b.year,
                       minutes=b.minutes, task_id=b.task_id, task_name=tasks.get(b.task_id or 0, ""),
                       from_shift=b.signup_id is not None, note=b.note, state=b.state, created_by=b.created_by,
                       confirmed_by=b.confirmed_by, created_at=b.created_at) for b in rows]


class BookingFilter(In):
    year: Year
    member_id: int | None = None
    state: Literal["booked", "proposed"] | None = None
    q: Annotated[str, StringConstraints(max_length=100)] = ""  # part of the name


@command("workhours_bookings", "Hours of a year: by member, state (booked or reported by the member) or name.",
         input=BookingFilter, output=BookingList, method="GET", path="/workhours/bookings", tag=TAG)
def workhours_bookings(ctx: Context, p: BookingFilter) -> BookingList:
    core.require(ctx)
    s = ctx.session
    q = select(WhBooking).join(Member, Member.id == WhBooking.member_id).where(
        WhBooking.year == p.year, Member.archived_on.is_(None))
    if p.member_id is not None:
        q = q.where(WhBooking.member_id == p.member_id)
    if p.state is not None:
        q = q.where(WhBooking.state == p.state)
    rows = list(s.scalars(q.order_by(WhBooking.day.desc(), WhBooking.id.desc())))
    items = bookings_out(s, rows)
    if p.q:
        needle = fold(p.q)
        items = [b for b in items if needle in fold(b.name)]
    return BookingList(items=items, total=sum(b.minutes for b in items if b.state == "booked"))


class BookingIn(In):
    member_id: int
    day: date
    minutes: Minutes
    task_id: int | None = None
    note: Note = ""


def _check_day(day: date) -> None:
    if day > today():
        raise CommandError("wh_day_ahead", 400)


@command("workhours_booking_create", "Book hours a member did (in the year of the day; refused in a closed year).",
         input=BookingIn, output=BookingOut, method="POST", path="/workhours/bookings", tag=TAG)
def workhours_booking_create(ctx: Context, p: BookingIn) -> BookingOut:
    core.require(ctx)
    s = ctx.session
    m = _member(s, p.member_id)
    _check_day(p.day)
    current(s, m, p.day.isoformat())
    if p.task_id is not None:
        _task(s, p.task_id)
    b = core.book(s, m.id, p.day.isoformat(), p.minutes, ctx.actor, task_id=p.task_id, note=p.note,
                  confirmed_by=ctx.actor)
    return bookings_out(s, [b])[0]


def _booking(s: Session, booking_id: int) -> WhBooking:
    b = s.get(WhBooking, booking_id)
    if b is None:
        raise NotFound()
    return b


class BookingUpdate(In):
    id: int
    day: date | None = None
    minutes: Minutes | None = None
    task_id: int | None = None
    note: Note | None = None


@command("workhours_booking_update", "Change booked or reported hours (not those of a confirmed shift: change the "
         "shift's outcome; not in a closed year).", input=BookingUpdate, output=BookingOut, method="PATCH",
         path="/workhours/bookings/{id}", tag=TAG)
def workhours_booking_update(ctx: Context, p: BookingUpdate) -> BookingOut:
    core.require(ctx)
    s = ctx.session
    b = _booking(s, p.id)
    if b.signup_id is not None:
        raise CommandError("wh_from_shift", 409)
    core.check_open(s, b.day)
    given = p.model_fields_set
    if p.day is not None and p.day.isoformat() != b.day:
        _check_day(p.day)
        current(s, _member(s, b.member_id), p.day.isoformat())
        b.year = core.check_open(s, p.day.isoformat())
        b.day = p.day.isoformat()
    if "minutes" in given and p.minutes is not None:
        b.minutes = p.minutes
    if "task_id" in given:
        if p.task_id is not None:
            _task(s, p.task_id)
        b.task_id = p.task_id
    if "note" in given and p.note is not None:
        b.note = p.note
    s.flush()
    return bookings_out(s, [b])[0]


@command("workhours_booking_confirm", "Confirm hours a member reported through their link: they count from now on.",
         input=ById, output=BookingOut, method="POST", path="/workhours/bookings/{id}/confirm", tag=TAG)
def workhours_booking_confirm(ctx: Context, p: ById) -> BookingOut:
    core.require(ctx)
    s = ctx.session
    b = _booking(s, p.id)
    core.check_open(s, b.day)
    if b.state != "proposed":
        raise CommandError("wh_not_proposed", 409)
    current(s, _member(s, b.member_id), b.day)
    b.state, b.confirmed_by = "booked", ctx.actor
    s.flush()
    return bookings_out(s, [b])[0]


@command("workhours_booking_delete", "Delete booked or reported hours (not in a closed year; a confirmed shift's are "
         "taken back at the shift).", input=ById, output=Ok, method="DELETE", path="/workhours/bookings/{id}",
         tag=TAG)
def workhours_booking_delete(ctx: Context, p: ById) -> Ok:
    core.require(ctx)
    s = ctx.session
    b = _booking(s, p.id)
    if b.signup_id is not None:
        raise CommandError("wh_from_shift", 409)
    core.check_open(s, b.day)
    s.delete(b)
    return Ok()


# --- exemptions ------------------------------------------------------------------------------------------------------

class ExemptionOut(Out):
    member_id: int
    name: str
    year: int
    minutes: int
    reason: str


class ExemptionList(Out):
    items: list[ExemptionOut]


class YearIn(In):
    year: Year


@command("workhours_exemptions", "Members whose hours of a year the board set by hand (0: exempt), with the reason.",
         input=YearIn, output=ExemptionList, method="GET", path="/workhours/exemptions", tag=TAG)
def workhours_exemptions(ctx: Context, p: YearIn) -> ExemptionList:
    core.require(ctx)
    s = ctx.session
    rows = list(s.scalars(select(WhExemption).join(Member, Member.id == WhExemption.member_id).where(
        WhExemption.year == p.year, Member.archived_on.is_(None))))
    names = _names(s, {e.member_id for e in rows})
    items = [ExemptionOut(member_id=e.member_id, name=names.get(e.member_id, ""), year=e.year, minutes=e.minutes,
                          reason=e.reason) for e in rows]
    return ExemptionList(items=sorted(items, key=lambda e: fold(e.name)))


class ExemptionIn(In):
    member_id: int
    year: Year
    minutes: int = Field(ge=0, le=100 * 60)  # what the member owes that year instead of the rules (0: nothing)
    reason: Annotated[str, StringConstraints(max_length=200)] = ""


@command("workhours_exemption_set", "Set what a member owes in a year instead of the rules (0: exempt), with a "
         "reason (illness, office in the club …). Not in a closed year.", input=ExemptionIn, output=ExemptionOut,
         method="PUT", path="/workhours/exemptions", tag=TAG)
def workhours_exemption_set(ctx: Context, p: ExemptionIn) -> ExemptionOut:
    core.require(ctx)
    s = ctx.session
    m = _member(s, p.member_id)
    archive.check_not_archived(m)
    core.check_open(s, f"{p.year}-01-01")
    row = s.get(WhExemption, (m.id, p.year)) or WhExemption(member_id=m.id, year=p.year, minutes=0)
    row.minutes, row.reason, row.created_by = p.minutes, p.reason, ctx.actor
    s.add(row)
    s.flush()
    return ExemptionOut(member_id=m.id, name=core.name(m), year=p.year, minutes=row.minutes, reason=row.reason)


class ExemptionKey(In):
    member_id: int
    year: Year


@command("workhours_exemption_delete", "Let the rules decide again what a member owes in a year (not in a closed "
         "year).", input=ExemptionKey, output=Ok, method="DELETE", path="/workhours/exemptions/{member_id}", tag=TAG)
def workhours_exemption_delete(ctx: Context, p: ExemptionKey) -> Ok:
    core.require(ctx)
    s = ctx.session
    row = s.get(WhExemption, (p.member_id, p.year))
    if row is None:
        raise NotFound()
    core.check_open(s, f"{p.year}-01-01")
    s.delete(row)
    return Ok()


# --- helper links ----------------------------------------------------------------------------------------------------

class LinkRow(Out):
    id: int
    member_id: int
    name: str
    state: str  # active | blocked | expired | former (the member left: the link does not work)
    created_at: str
    expires_at: str | None


class LinkRows(Out):
    items: list[LinkRow]


def _link_state(link: PersonalLink) -> str:
    if link.revoked_at is not None:
        return "blocked"
    return "active" if links.usable(link, core.LINK_KIND) else "expired"


@command("workhours_links", "Members' helper links (the newest of each member) and their state.", input=Empty,
         output=LinkRows, method="GET", path="/workhours/links", tag=TAG)
def workhours_links(ctx: Context, _: Empty) -> LinkRows:
    core.require(ctx)
    s = ctx.session
    newest: dict[int, PersonalLink] = {}
    for link in s.scalars(select(PersonalLink).where(PersonalLink.kind == core.LINK_KIND).order_by(PersonalLink.id)):
        if link.member_id is not None:
            newest[link.member_id] = link
    members = {m.id: m for m in s.scalars(select(Member).where(Member.id.in_(list(newest)),
                                                               Member.archived_on.is_(None)))}
    today_members = set(s.scalars(select(Member.id).where(Member.id.in_(list(members)),
                                                    member_current(today().isoformat()))))
    rows = [LinkRow(id=link.id, member_id=mid, name=core.name(members[mid]),
                    state=_link_state(link) if mid in today_members else "former",
                    created_at=link.created_at, expires_at=link.expires_at)
            for mid, link in newest.items() if mid in members]
    return LinkRows(items=sorted(rows, key=lambda r: fold(r.name)))


class LinksIn(In):
    member_ids: list[int] = Field(min_length=1, max_length=2000)


class LinkMade(Out):
    member_id: int
    name: str
    path: str  # the page with the token in its fragment: /helper#<token> (shown once)


class LinksMade(Out):
    items: list[LinkMade]


@command("workhours_links_create", "Make a personal helper link for each of these members (today's members): they "
         "sign up for shifts for themselves and their family, see their hours and report hours. Older links of these "
         "members stop working. Shown once.", input=LinksIn, output=LinksMade, method="POST",
         path="/workhours/links", tag=TAG)
def workhours_links_create(ctx: Context, p: LinksIn) -> LinksMade:
    core.require(ctx)
    s = ctx.session
    wanted = list(dict.fromkeys(p.member_ids))
    found = {m.id: m for m in s.scalars(select(Member).where(Member.id.in_(wanted)))}
    if missing := set(wanted) - set(found):
        raise CommandError("unknown_member", 400, min(missing))
    for m in found.values():
        current(s, m, today().isoformat())
    links.revoke_open(s, core.LINK_KIND, wanted)
    days = core.load(s).link_days
    out = []
    for mid in wanted:
        made = links.make(s, core.LINK_KIND, member_id=mid, days=days, single_use=False)
        out.append(LinkMade(member_id=mid, name=core.name(found[mid]), path=f"{core.LINK_PATH}#{made.token}"))
    return LinksMade(items=out)


@command("workhours_link_block", "Stop a helper link (a lost phone); a new link can be made any time.", input=ById,
         output=Ok, method="POST", path="/workhours/links/{id}/block", tag=TAG)
def workhours_link_block(ctx: Context, p: ById) -> Ok:
    core.require(ctx)
    link = ctx.session.get(PersonalLink, p.id)
    if link is None or link.kind != core.LINK_KIND:
        raise NotFound()
    if link.revoked_at is None:
        from ..models import utcnow

        link.revoked_at = utcnow()
    return Ok()
