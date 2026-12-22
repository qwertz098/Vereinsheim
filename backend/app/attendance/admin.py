"""The attendance lists in the administration (right "attendance": board and membership role): the groups'
training plans and breaks, sessions per group and month with corrections on any day, the monthly table with its
export (CSV/XLSX), and the board's statistics."""

import hashlib
from datetime import date
from typing import Literal

from pydantic import Field
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from .. import modules
from ..commands import CommandError, Context, FileResult, NotFound, command
from ..dates import today
from ..i18n import message
from ..models import Member, SportGroup
from ..schemas import ById, Empty, In, Ok, Out, ShortText
from ..sheets import XLSX_MEDIA, CsvWriter, XlsxWriter
from . import core, plan, stats
from .models import AttBreak, AttSchedule, AttSession

TAG = "attendance"
Month = Field(pattern=r"^[0-9]{4}-(0[1-9]|1[0-2])$")


def _require(ctx: Context) -> None:
    modules.require(ctx, "attendance")


# --- training plan ---------------------------------------------------------------------------------------------------

class ScheduleOut(Out):
    id: int
    group_id: int
    weekday: int
    start_time: str
    end_time: str
    place: str
    valid_from: date
    valid_until: date | None


class Schedules(Out):
    items: list[ScheduleOut]


def _schedule_out(r: AttSchedule) -> ScheduleOut:
    return ScheduleOut(id=r.id, group_id=r.group_id, weekday=r.weekday, start_time=r.start_time,
                       end_time=r.end_time, place=r.place, valid_from=date.fromisoformat(r.valid_from),
                       valid_until=date.fromisoformat(r.valid_until) if r.valid_until else None)


class GroupFilter(In):
    group_id: int | None = None


@command("attendance_schedules", "The training plan: weekly sessions per group (all groups, or one).",
         input=GroupFilter, output=Schedules, method="GET", path="/attendance/schedules", tag=TAG)
def attendance_schedules(ctx: Context, p: GroupFilter) -> Schedules:
    _require(ctx)
    query = select(AttSchedule).order_by(AttSchedule.group_id, AttSchedule.weekday, AttSchedule.start_time)
    if p.group_id is not None:
        query = query.where(AttSchedule.group_id == p.group_id)
    return Schedules(items=[_schedule_out(r) for r in ctx.session.scalars(query)])


class ScheduleIn(In):
    id: int | None = None
    group_id: int
    weekday: int = Field(ge=0, le=6)  # 0 Monday … 6 Sunday
    start_time: core.Time
    end_time: core.Time
    place: core.Place = ""
    valid_from: date | None = None  # None: today
    valid_until: date | None = None


@command("attendance_schedule_save", "Add a weekly session to a group's plan, or change one (sessions already "
         "recorded keep their times).", input=ScheduleIn, output=ScheduleOut, method="POST",
         path="/attendance/schedules", tag=TAG)
def attendance_schedule_save(ctx: Context, p: ScheduleIn) -> ScheduleOut:
    _require(ctx)
    s = ctx.session
    core.group_or_404(s, p.group_id)
    start = p.valid_from or today()
    if p.valid_until is not None and p.valid_until < start:
        raise CommandError("att_bad_dates", 400)
    if p.start_time == p.end_time:
        raise CommandError("att_bad_times", 400)
    if p.id is None:
        row = AttSchedule(group_id=p.group_id, weekday=p.weekday, start_time=p.start_time, end_time=p.end_time,
                          place=p.place, valid_from=start.isoformat(),
                          valid_until=p.valid_until.isoformat() if p.valid_until else None)
        s.add(row)
    else:
        found = s.get(AttSchedule, p.id)
        if found is None or found.group_id != p.group_id:
            raise NotFound()
        row = found
        row.weekday, row.start_time, row.end_time, row.place = p.weekday, p.start_time, p.end_time, p.place
        row.valid_from = start.isoformat()
        row.valid_until = p.valid_until.isoformat() if p.valid_until else None
    s.flush()
    return _schedule_out(row)


@command("attendance_schedule_delete", "Remove a weekly session from the plan. Sessions already recorded stay "
         "(as single sessions); planned ones without a record go.", input=ById, output=Ok, method="DELETE",
         path="/attendance/schedules/{id}", tag=TAG)
def attendance_schedule_delete(ctx: Context, p: ById) -> Ok:
    _require(ctx)
    row = ctx.session.get(AttSchedule, p.id)
    if row is None:
        raise NotFound()
    # what a coach recorded of the plan stays from the plan: no session a coach added, which the board has to confirm
    ctx.session.execute(update(AttSession).where(
        AttSession.schedule_id == row.id, AttSession.created_by.startswith(core.COACH_ACTOR))
        .values(created_by=core.FROM_PLAN + AttSession.created_by))
    ctx.session.delete(row)
    return Ok()


class BreakOut(Out):
    id: int
    group_id: int | None
    first_day: date
    last_day: date
    label: str


class Breaks(Out):
    items: list[BreakOut]


@command("attendance_breaks", "Breaks (holidays, hall closed): days without scheduled sessions, for one group or "
         "all.", input=Empty, output=Breaks, method="GET", path="/attendance/breaks", tag=TAG)
def attendance_breaks(ctx: Context, _: Empty) -> Breaks:
    _require(ctx)
    rows = ctx.session.scalars(select(AttBreak).order_by(AttBreak.first_day.desc()))
    return Breaks(items=[BreakOut(id=b.id, group_id=b.group_id, first_day=date.fromisoformat(b.first_day),
                                  last_day=date.fromisoformat(b.last_day), label=b.label) for b in rows])


class BreakIn(In):
    id: int | None = None
    group_id: int | None = None  # None: all groups
    first_day: date
    last_day: date
    label: ShortText = ""


@command("attendance_break_save", "Add or change a break. Sessions already recorded in it stay.", input=BreakIn,
         output=BreakOut, method="POST", path="/attendance/breaks", tag=TAG)
def attendance_break_save(ctx: Context, p: BreakIn) -> BreakOut:
    _require(ctx)
    s = ctx.session
    if p.group_id is not None:
        core.group_or_404(s, p.group_id)
    if p.last_day < p.first_day:
        raise CommandError("att_bad_dates", 400)
    if p.id is None:
        row = AttBreak()
        s.add(row)
    else:
        found = s.get(AttBreak, p.id)
        if found is None:
            raise NotFound()
        row = found
    row.group_id, row.first_day, row.last_day, row.label = (p.group_id, p.first_day.isoformat(),
                                                            p.last_day.isoformat(), p.label)
    s.flush()
    return BreakOut(id=row.id, group_id=row.group_id, first_day=p.first_day, last_day=p.last_day, label=row.label)


@command("attendance_break_delete", "Remove a break.", input=ById, output=Ok, method="DELETE",
         path="/attendance/breaks/{id}", tag=TAG)
def attendance_break_delete(ctx: Context, p: ById) -> Ok:
    _require(ctx)
    row = ctx.session.get(AttBreak, p.id)
    if row is None:
        raise NotFound()
    ctx.session.delete(row)
    return Ok()


# --- sessions --------------------------------------------------------------------------------------------------------

class MonthIn(In):
    group_id: int
    month: str = Month


class SessionList(Out):
    items: list[core.SessionOut]


@command("attendance_sessions", "A group's sessions in a month, planned and recorded, with how many were there.",
         input=MonthIn, output=SessionList, method="GET", path="/attendance/sessions", tag=TAG)
def attendance_sessions(ctx: Context, p: MonthIn) -> SessionList:
    _require(ctx)
    core.group_or_404(ctx.session, p.group_id)
    first, last = plan.month_bounds(p.month)
    return SessionList(items=core.sessions(ctx.session, [p.group_id], first, last))


@command("attendance_session", "One session with the people on its list (members of the group on that day) and "
         "what was entered.", input=core.SessionRef, output=core.SessionDetail, method="GET",
         path="/attendance/session", tag=TAG)
def attendance_session(ctx: Context, p: core.SessionRef) -> core.SessionDetail:
    _require(ctx)
    found = core.find(ctx.session, p)
    return core.detail(ctx.session, p.group_id, found.session, found.out, ctx.lang)


@command("attendance_session_save", "Record or correct a session on any day: attendance, cancelled, note, times "
         "and place; without session and schedule a new single session.", input=core.SaveIn,
         output=core.SessionDetail, method="POST", path="/attendance/session", tag=TAG)
def attendance_session_save(ctx: Context, p: core.SaveIn) -> core.SessionDetail:
    _require(ctx)
    if p.entries and p.day > today():
        raise CommandError("att_future", 400)
    rec = core.save(ctx.session, p, ctx.actor, may_add=True, may_edit_times=True)
    ctx.audit_target = str(rec.id)
    return core.detail(ctx.session, p.group_id, rec, None, ctx.lang)


@command("attendance_session_delete", "Delete a recorded session with its attendance (a planned one comes back as "
         "planned; to skip it, cancel it). Refused once a final coach payment run paid it.",
         input=ById, output=Ok, method="DELETE", path="/attendance/session/{id}", tag=TAG)
def attendance_session_delete(ctx: Context, p: ById) -> Ok:
    _require(ctx)
    rec = ctx.session.get(AttSession, p.id)
    if rec is None:
        raise NotFound()
    from ..coachpay.core import paid_session_ids

    if paid_session_ids(ctx.session, [rec.id]):  # recorded again it would be another session, and paid again
        raise CommandError("att_session_paid", 409)
    ctx.session.delete(rec)
    return Ok()


# --- the month as a table --------------------------------------------------------------------------------------------

class MonthRow(Out):
    member_id: int | None
    name: str
    role: str
    cells: list[str]  # per session: present | excused | absent | "" (nothing entered) | "-" (not in the
    # group, or the membership rested and nothing was entered)
    present: int
    excused: int
    absent: int


class MonthTable(Out):
    group_name: str
    sessions: list[core.SessionOut]  # the sessions held or planned (not cancelled)
    rows: list[MonthRow]


def month_table(s: Session, group_id: int, month: str, lang: str) -> MonthTable:
    group = core.group_or_404(s, group_id)
    first, last = plan.month_bounds(month)
    shown = [x for x in core.sessions(s, [group_id], first, last) if not x.cancelled]
    rows: dict[tuple[int | None, int], MonthRow] = {}
    unnamed = 0
    for i, x in enumerate(shown):
        rec = s.get(AttSession, x.session_id) if x.session_id else None
        for person in core.people(s, group_id, x.day, rec, lang):
            if person.member_id is None:
                unnamed += 1
                key: tuple[int | None, int] = (None, unnamed)
            else:
                key = (person.member_id, 0)
            row = rows.get(key)
            if row is None:
                row = MonthRow(member_id=person.member_id, name=person.name, role=person.role,
                               cells=["-"] * len(shown), present=0, excused=0, absent=0)
                rows[key] = row
            if core.ROLE_ORDER[person.role] < core.ROLE_ORDER[row.role]:
                row.role = person.role
            row.cells[i] = person.status or ("-" if person.resting else "")
            if person.status:
                setattr(row, person.status, getattr(row, person.status) + 1)
    ordered = sorted(rows.values(), key=lambda r: (core.ROLE_ORDER[r.role], r.member_id is None,
                                                   r.name.split(" ")[-1].casefold(), r.name.casefold()))
    return MonthTable(group_name=group.name, sessions=shown, rows=ordered)


@command("attendance_month", "A group's month as a table: people by sessions, with sums.", input=MonthIn,
         output=MonthTable, method="GET", path="/attendance/month", tag=TAG)
def attendance_month(ctx: Context, p: MonthIn) -> MonthTable:
    _require(ctx)
    return month_table(ctx.session, p.group_id, p.month, ctx.lang)


class ExportIn(MonthIn):
    format: Literal["csv", "xlsx"] = "xlsx"


LETTER = {"present": "x", "excused": "e", "absent": "-", "": "", "-": ""}


@command("attendance_export", "A group's month as a file (CSV or Excel): people by sessions (x present, e excused, "
         "- absent), with sums.", input=ExportIn, output=None, method="GET", path="/attendance/export", tag=TAG,
         audit=True)
def attendance_export(ctx: Context, p: ExportIn) -> FileResult:
    _require(ctx)
    table = month_table(ctx.session, p.group_id, p.month, ctx.lang)
    lang = ctx.lang
    head = [message("att_col_name", lang), message("att_col_role", lang),
            *[f"{x.day} {x.start_time}" for x in table.sessions],
            message("att_present", lang), message("att_excused", lang), message("att_absent", lang)]
    body = [[r.name, message(f"att_role_{r.role}", lang), *[LETTER[c] for c in r.cells], r.present, r.excused,
             r.absent] for r in table.rows]
    if p.format == "xlsx":
        x = XlsxWriter(lang)
        x.add_sheet(f"{table.group_name} {p.month}", head)
        for row in body:
            x.row(row)
        content, media = x.bytes(), XLSX_MEDIA
    else:
        w = CsvWriter()
        w.row(head)
        for row in body:
            w.row(row)
        content, media = w.bytes(), "text/csv; charset=utf-8"
    safe = "".join(ch if ch.isalnum() else "-" for ch in table.group_name).strip("-") or "group"
    return FileResult(content, media, hashlib.sha256(content).hexdigest()[:16],
                      filename=f"attendance-{safe}-{p.month}.{p.format}")


# --- the board's statistics ------------------------------------------------------------------------------------------

class YearIn(In):
    year: int = Field(ge=2000, le=2100)


class LeaderHours(Out):
    member_id: int | None  # None: deleted coaches and helpers, together ("(deleted person)")
    name: str
    hours: stats.Hours


class Statistics(Out):
    year: int
    groups: list[stats.GroupCount]
    leaders: list[LeaderHours]


@command("attendance_statistics", "A year of attendance: per group sessions held and cancelled, average present, "
         "attendance per member; hours per coach and helper by month.", input=YearIn, output=Statistics,
         method="GET", path="/attendance/statistics", tag=TAG)
def attendance_statistics(ctx: Context, p: YearIn) -> Statistics:
    _require(ctx)
    s = ctx.session
    first = date(p.year, 1, 1)
    last = min(date(p.year, 12, 31), max(today(), first))
    group_ids = list(s.scalars(select(SportGroup.id)))
    per = stats.hours(s, None, p.year)
    names = {m.id: f"{m.first_name} {m.last_name}" for m in s.scalars(select(Member).where(
        Member.id.in_([mid for mid in per if mid is not None])))}
    # the hours of deleted coaches stay (they were led and may have been paid), under "(deleted person)"
    leaders = sorted((LeaderHours(member_id=mid, name=names.get(mid, "") if mid is not None
                                  else core.deleted_name(ctx.lang), hours=h) for mid, h in per.items()),
                     key=lambda x: (x.member_id is None, x.name.casefold()))
    return Statistics(year=p.year, groups=stats.per_group(s, group_ids, first, last, ctx.lang),
                      leaders=leaders)
