"""The training page of the members' area (module "memberarea", part "attendance"): for oneself or one's child the
sessions of the own groups in the coming weeks, saying ahead that one will not come, the own attendance and, with the
module "training", the plans coaches opened for the participants.

Nothing about other people is here, and nothing the coach or board noted about a session. An absence told ahead has no
reason (it would often be about health) and is no attendance: the coach sees it on the list and enters who was there.
It goes `KEEP_DAYS` after its day, when attendance can no longer be entered through the coach's link."""

from datetime import date, datetime, timedelta

from sqlalchemy import ColumnElement, delete, func, select
from sqlalchemy.orm import Session

from .. import archive, modules
from ..commands import CommandError, Context, NotFound, command
from ..dates import today, wall_clock
from ..memberarea import access
from ..models import Member, MemberGroup, SportGroup
from ..schemas import In, Out
from . import core
from .models import AttAbsence, AttEntry, AttSession
from .settings import load as load_settings

MODULE = TAG = "attendance"
AHEAD_DAYS = 28
BACK_DAYS = 28
KEEP_DAYS = 90


@access.part(MODULE)
def _has_training(s: Session, m: Member) -> bool:
    day = today().isoformat()
    ahead = (today() + timedelta(days=AHEAD_DAYS)).isoformat()  # also a group that begins soon
    return s.scalar(select(MemberGroup.id).where(MemberGroup.member_id == m.id, _since_until(day, ahead)).limit(1)) \
        is not None or s.scalar(select(AttEntry.id).where(AttEntry.member_id == m.id).limit(1)) is not None


def _since_until(first: str, last: str) -> ColumnElement[bool]:
    """Group memberships that touch these days."""
    return (MemberGroup.since <= last) & (MemberGroup.until.is_(None) | (MemberGroup.until >= first))


def groups_between(s: Session, m: Member, first: date, last: date) -> list[tuple[int, str, str]]:
    """The member's group memberships touching these days, cut to the club membership: group, first day, last day."""
    end = min(last.isoformat(), m.left_on or last.isoformat())
    return [(g, max(since, m.joined_on), min(until or end, end)) for g, since, until in s.execute(
        select(MemberGroup.group_id, MemberGroup.since, MemberGroup.until).where(
            MemberGroup.member_id == m.id, _since_until(first.isoformat(), last.isoformat()))).all()]


def in_group(rows: list[tuple[int, str, str]], group_id: int, day: str) -> bool:
    return any(g == group_id and first <= day <= last for g, first, last in rows)


class PersonIn(In):
    member_id: int


class MySession(Out):
    key: str
    group_id: int
    group_name: str
    schedule_id: int | None  # with `session_id`: how to name the session
    session_id: int | None
    day: str
    start_time: str
    end_time: str
    place: str
    cancelled: bool
    break_label: str  # the break that takes it out ("" if none)
    absent: bool  # told ahead: will not come
    may_tell: bool  # an absence can be told or taken back now
    status: str | None  # what was entered: present | excused | absent
    plan_id: int | None  # the plan a coach opened for the participants


class YearCount(Out):
    year: int
    group_id: int
    group_name: str
    present: int
    excused: int
    absent: int


class MyTraining(Out):
    member_id: int
    can_tell: bool  # the club takes absences here
    coming: list[MySession]
    past: list[MySession]  # the last weeks, the newest first
    counts: list[YearCount]  # this year and the last


def _open(x: core.SessionOut, now: datetime) -> bool:
    return not x.cancelled and f"{x.day} {x.start_time}" > f"{now:%Y-%m-%d %H:%M}"


def _training(s: Session, m: Member) -> MyTraining:
    now, day = wall_clock(), today()
    first, last = day - timedelta(days=BACK_DAYS), day + timedelta(days=AHEAD_DAYS)
    mine = groups_between(s, m, first, last)
    ids = sorted({g for g, _, _ in mine})
    names = {g.id: g.name for g in s.scalars(select(SportGroup).where(SportGroup.id.in_(ids)))}
    can_tell = load_settings(s).member_absence
    told = {(a.schedule_id, a.session_id, a.day) for a in s.scalars(select(AttAbsence).where(
        AttAbsence.member_id == m.id, AttAbsence.day >= first.isoformat()))}
    entered = dict(s.execute(select(AttEntry.session_id, AttEntry.status).join(AttSession).where(
        AttEntry.member_id == m.id, AttSession.day >= first.isoformat())).all())
    plans: dict[core.SessionKey, int] = {}
    free: list[MySession] = []
    if modules.enabled(s).get("training"):
        from ..training import member as training

        for p in training.shared_plans(s, ids, first.isoformat(), last.isoformat()):
            if p.schedule_id is not None or p.session_id is not None:
                plans[(p.schedule_id, p.session_id, p.day)] = p.id
            elif in_group(mine, p.group_id, p.day):
                free.append(MySession(key=f"t{p.id}", group_id=p.group_id, group_name=names[p.group_id],
                                      schedule_id=None, session_id=None, day=p.day, start_time=p.start_time,
                                      end_time=p.end_time, place="", cancelled=False, break_label="", absent=False,
                                      may_tell=False, status=None, plan_id=p.id))
    rows = [MySession(
        key=x.key, group_id=x.group_id, group_name=names[x.group_id], schedule_id=x.schedule_id,
        session_id=x.session_id if x.schedule_id is None else None, day=x.day, start_time=x.start_time,
        end_time=x.end_time, place=x.place, cancelled=x.cancelled, break_label=x.break_label,
        absent=core.session_key(x) in told, may_tell=can_tell and _open(x, now) and x.session_id not in entered,
        status=entered.get(x.session_id) if x.session_id is not None else None,
        plan_id=None if x.cancelled else plans.get(core.session_key(x)))
        for x in core.sessions(s, ids, first, last) if in_group(mine, x.group_id, x.day)]
    rows = sorted([*rows, *free], key=lambda r: (r.day, r.start_time, r.group_name.casefold(), r.key))

    def over(r: MySession) -> bool:
        until = r.day if r.end_time > r.start_time else (date.fromisoformat(r.day) + timedelta(days=1)).isoformat()
        return f"{until} {r.end_time}" <= f"{now:%Y-%m-%d %H:%M}"

    return MyTraining(
        member_id=m.id, can_tell=can_tell, coming=[r for r in rows if not over(r)],
        past=[r for r in reversed(rows) if over(r) and not r.cancelled], counts=_counts(s, m.id, day.year))


def _counts(s: Session, member_id: int, year: int) -> list[YearCount]:
    of_year = func.substr(AttSession.day, 1, 4)
    found: dict[tuple[int, str, int], dict[str, int]] = {}  # two departments may have a group of the same name
    for y, group_id, name, status, n in s.execute(
            select(of_year, SportGroup.id, SportGroup.name, AttEntry.status, func.count())
            .select_from(AttEntry).join(AttSession).join(SportGroup, SportGroup.id == AttSession.group_id)
            .where(AttEntry.member_id == member_id, AttSession.cancelled.is_(False), of_year >= str(year - 1))
            .group_by(of_year, SportGroup.id, AttEntry.status)).all():
        found.setdefault((int(y), name, group_id), {})[status] = n
    return [YearCount(year=y, group_id=group_id, group_name=name, present=c.get("present", 0),
                      excused=c.get("excused", 0), absent=c.get("absent", 0))
            for (y, name, group_id), c in sorted(found.items(), key=lambda x: (-x[0][0], x[0][1].casefold(), x[0][2]))]


@command("my_training", "The trainings of a person the signed-in one may see (themselves, or their child under 18): "
         "the coming four weeks and the last four, what they told ahead, their own attendance, and plans opened for "
         "the participants.", input=PersonIn, output=MyTraining, method="GET",
         path="/public/my/attendance/{member_id}", access="member", tag=TAG)
def my_training(ctx: Context, p: PersonIn) -> MyTraining:
    modules.require(ctx, MODULE)
    return _training(ctx.session, access.viewer(ctx).person(p.member_id))


class AbsenceIn(PersonIn, core.SessionRef):
    absent: bool  # False: will come after all


@command("my_absence", "Say that a person will not come to a coming training of their groups, or take it back, until "
         "it begins. No reason is asked.", input=AbsenceIn, output=MyTraining, method="POST",
         path="/public/my/attendance/{member_id}/absence", access="member", tag=TAG,
         audit=False)  # the log stays for good, an absence goes after KEEP_DAYS
def my_absence(ctx: Context, p: AbsenceIn) -> MyTraining:
    modules.require(ctx, MODULE)
    s = ctx.session
    m = access.viewer(ctx).person(p.member_id)
    if not load_settings(s).member_absence:
        raise CommandError("att_absence_off", 409)
    day = today()
    if not day <= p.day <= day + timedelta(days=AHEAD_DAYS):
        raise CommandError("att_absence_late", 409)
    if not in_group(groups_between(s, m, p.day, p.day), p.group_id, p.day.isoformat()):
        raise NotFound()
    found = core.find(s, p)
    x = found.out
    if x.session_id is not None and s.scalar(select(AttEntry.id).where(
            AttEntry.session_id == x.session_id, AttEntry.member_id == m.id)) is not None:
        raise CommandError("att_absence_entered", 409)
    if not _open(x, wall_clock()):
        raise CommandError("att_absence_late", 409)
    schedule_id, session_id, on = core.session_key(x)
    mine = select(AttAbsence).where(AttAbsence.member_id == m.id, AttAbsence.day == on,
                                    AttAbsence.schedule_id == schedule_id if schedule_id is not None
                                    else AttAbsence.session_id == session_id)
    row = s.scalar(mine)
    if p.absent and row is None:
        s.add(AttAbsence(member_id=m.id, group_id=p.group_id, schedule_id=schedule_id, session_id=session_id, day=on))
    elif not p.absent and row is not None:
        s.delete(row)
    s.flush()
    return _training(s, m)


@archive.on_daily
def tidy(s: Session, _years: int, day: date) -> None:
    s.execute(delete(AttAbsence).where(AttAbsence.day < (day - timedelta(days=KEEP_DAYS)).isoformat()))
