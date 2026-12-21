"""Counting attendance: hours of coaches and helpers (sessions they led: entered as present in the role coach or
helper, session not cancelled), attendance per member and group, and the board's yearly overview.

Hours are the sessions' wall-clock lengths (`plan.minutes`); the coach payments of a later step build on the same
count."""

from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import Member, SportGroup
from ..schemas import Out
from . import core, plan
from .models import AttEntry, AttSession

LEAD = ("coach", "helper")


class MonthHours(Out):
    month: str  # YYYY-MM
    sessions: int
    minutes: int


class Hours(Out):
    months: list[MonthHours]  # all twelve
    sessions: int
    minutes: int


def hours(s: Session, member_ids: list[int] | None, year: int) -> dict[int | None, Hours]:
    """Per member (all leaders when `member_ids` is None, then also the hours of deleted leaders together under
    None): sessions led and minutes per month of `year`."""
    query = (select(AttEntry.member_id, AttSession.day, AttSession.start_time, AttSession.end_time)
             .join(AttSession).where(AttEntry.role.in_(LEAD), AttEntry.status == "present",
                                     AttSession.cancelled.is_(False),
                                     AttSession.day >= f"{year}-01-01", AttSession.day <= f"{year}-12-31"))
    if member_ids is not None:
        query = query.where(AttEntry.member_id.in_(member_ids))
    raw: dict[int | None, list[list[int]]] = {mid: [[0, 0] for _ in range(12)] for mid in member_ids or []}
    for mid, day, start, end in s.execute(query).all():
        cell = raw.setdefault(mid, [[0, 0] for _ in range(12)])[int(day[5:7]) - 1]
        cell[0] += 1
        cell[1] += plan.minutes(start, end)
    return {mid: Hours(months=[MonthHours(month=f"{year}-{i + 1:02d}", sessions=c[0], minutes=c[1])
                               for i, c in enumerate(cells)],
                       sessions=sum(c[0] for c in cells), minutes=sum(c[1] for c in cells))
            for mid, cells in raw.items()}


class MemberCount(Out):
    member_id: int | None
    name: str
    role: str
    present: int
    excused: int
    absent: int
    rate: int  # present of entered, percent


class GroupCount(Out):
    group_id: int
    name: str
    held: int  # sessions with attendance entered
    cancelled: int
    average_present: float  # participants present per held session
    members: list[MemberCount]


def per_group(s: Session, group_ids: list[int], first: date, last: date, lang: str, *,
              since: dict[int, date] | None = None, only: dict[int, set[int]] | None = None) -> list[GroupCount]:
    """Attendance per group and member from `first` to `last`. For a coach: `since` starts each group on the day
    they began to lead it, `only` keeps the members on its list today (nobody who left, no deleted person)."""
    if not group_ids:
        return []
    out = []
    groups = {g.id: g for g in s.scalars(select(SportGroup).where(SportGroup.id.in_(group_ids)))}
    listed = core.sessions(s, group_ids, first, last)
    rows = s.execute(select(AttSession.group_id, AttEntry.member_id, AttEntry.role, AttEntry.status, AttSession.day)
                     .join(AttEntry).where(AttSession.group_id.in_(group_ids), AttSession.cancelled.is_(False),
                                           AttSession.day >= first.isoformat(),
                                           AttSession.day <= last.isoformat())).all()
    ids = {r[1] for r in rows if r[1] is not None}
    names = {m.id: (m.last_name, m.first_name) for m in s.scalars(select(Member).where(Member.id.in_(ids)))}
    for gid in sorted(group_ids, key=lambda g: (groups[g].sort, groups[g].name) if g in groups else (0, "")):
        if gid not in groups:
            continue
        counts: dict[tuple[int | None, str], list[int]] = {}
        participants_present = 0
        start = max(first, since[gid]).isoformat() if since and gid in since else first.isoformat()
        for g, mid, role, status, day in rows:
            if g != gid or day < start:
                continue
            key = (mid, role if mid is not None else "deleted")
            c = counts.setdefault(key, [0, 0, 0])
            c[("present", "excused", "absent").index(status)] += 1
            if status == "present" and role == "participant":
                participants_present += 1
        mine = [x for x in listed if x.group_id == gid and x.day >= start]
        held = sum(1 for x in mine if x.recorded and not x.cancelled)
        members = []
        for (mid, role), (present, excused, absent) in counts.items():
            if only is not None and mid not in only.get(gid, set()):
                continue
            last_name, first_name = names.get(mid or 0, ("", ""))
            members.append(MemberCount(
                member_id=mid, name=f"{first_name} {last_name}" if mid else core.deleted_name(lang),
                role=role if mid else "participant", present=present, excused=excused, absent=absent,
                rate=round(100 * present / (present + excused + absent)) if present + excused + absent else 0))
        members.sort(key=lambda m: (core.ROLE_ORDER.get(m.role, 3), m.member_id is None, m.name.casefold()))
        out.append(GroupCount(group_id=gid, name=groups[gid].name, held=held,
                              # a break is the plan, not a cancellation
                              cancelled=sum(1 for x in mine if x.cancelled and not x.break_label),
                              average_present=round(participants_present / held, 1) if held else 0.0,
                              members=members))
    return out
