"""Sessions and who was there, shared by the administration (`admin.py`) and the coach's link (`coach.py`).

A session is known by its record (`session_id`), or, while nothing was entered for it, by its schedule and day
(`schedule_id`, `day`): planned sessions are worked out from the schedules (`plan.py`) and get a record only when
attendance is entered, the session is cancelled or changed. A session added by hand has no schedule; one added on a
coach's phone carries the phone's `client_key`, so sending it again (the offline queue) adds it once.

Who is on a session's list: the members of the group on that day (`group_current` and `member_current` of the day,
not of today), coaches and helpers first, and anyone already entered (a member who left the group later stays on the
lists of the days they were there). Members whose membership rests that day are marked and stand last in their role.
A deleted member's rows stay without a name.
"""

from collections.abc import Collection
from dataclasses import dataclass
from datetime import date
from typing import Annotated, Literal

from pydantic import Field, StringConstraints
from sqlalchemy import case, delete, func, select, update
from sqlalchemy.orm import Session

from ..archive import check_not_archived, on_forget
from ..commands import CommandError, NotFound
from ..i18n import message
from ..members import group_current, member_current, member_paused
from ..models import Member, MemberGroup, SportGroup, utcnow
from ..schemas import In, Out
from . import plan
from .models import AttAbsence, AttBreak, AttEntry, AttSchedule, AttSession

Time = Annotated[str, StringConstraints(pattern=r"^([01][0-9]|2[0-3]):[0-5][0-9]$")]
Place = Annotated[str, StringConstraints(max_length=200)]
Note = Annotated[str, StringConstraints(max_length=1000)]
Status = Literal["present", "excused", "absent"]
ROLE_ORDER = {"coach": 0, "helper": 1, "participant": 2}
COACH_ACTOR = "link:coach:"  # the actor of everything done through a coach's link (links.actor)
FROM_PLAN = "plan:"  # before the coach's actor: recorded from a weekly session that was removed from the plan since


def group_or_404(s: Session, group_id: int) -> SportGroup:
    g = s.get(SportGroup, group_id)
    if g is None:
        raise CommandError("unknown_group", 400, group_id)
    return g


# --- sessions of a period --------------------------------------------------------------------------------------------

class SessionOut(Out):
    key: str  # "s<id>" for a recorded session, "p<schedule>-<day>" for a planned one
    session_id: int | None
    schedule_id: int | None
    group_id: int
    day: str
    start_time: str
    end_time: str
    place: str
    note: str
    cancelled: bool  # cancelled by hand, or in a break
    break_label: str  # the break that takes it out ("" if none)
    board_cancelled: bool  # cancelled by the board or a break of the plan: a coach cannot hold it again
    added_by_coach: bool  # added on a coach's phone, not in the plan (to confirm before coach payments)
    recorded: int  # people entered
    present: int


def _rules(s: Session, group_ids: list[int]) -> list[AttSchedule]:
    return list(s.scalars(select(AttSchedule).where(AttSchedule.group_id.in_(group_ids))))


def _pauses(s: Session, group_ids: list[int], first: date, last: date) -> list[tuple[plan.Pause, str]]:
    rows = s.scalars(select(AttBreak).where(
        (AttBreak.group_id.is_(None)) | (AttBreak.group_id.in_(group_ids)),
        AttBreak.first_day <= last.isoformat(), AttBreak.last_day >= first.isoformat()))
    return [(plan.Pause(b.group_id, date.fromisoformat(b.first_day), date.fromisoformat(b.last_day)), b.label)
            for b in rows]


def sessions(s: Session, group_ids: list[int], first: date, last: date) -> list[SessionOut]:
    """Every session of these groups from `first` to `last`, planned or recorded, by day and time."""
    if not group_ids:
        return []
    pauses = _pauses(s, group_ids, first, last)
    recorded = list(s.scalars(select(AttSession).where(
        AttSession.group_id.in_(group_ids), AttSession.day >= first.isoformat(), AttSession.day <= last.isoformat())))
    counts: dict[int, tuple[int, int]] = {}
    if recorded:
        for sid, n, present in s.execute(
                select(AttEntry.session_id, func.count(), func.sum(case((AttEntry.status == "present", 1), else_=0)))
                .where(AttEntry.session_id.in_([r.id for r in recorded])).group_by(AttEntry.session_id)).all():
            counts[sid] = (n, int(present or 0))
    by_plan = {(r.schedule_id, r.day): r for r in recorded if r.schedule_id is not None}
    out: list[SessionOut] = []

    def label(day: date, group_id: int) -> str:
        for pause, text in pauses:
            if plan.paused(day, group_id, [pause]):
                return text or "–"
        return ""

    def from_record(r: AttSession) -> SessionOut:
        n, present = counts.get(r.id, (0, 0))
        # a planned session of a break that got a record (a note) is still taken out by the break, not by hand
        why = label(date.fromisoformat(r.day), r.group_id) if r.cancelled and not r.cancelled_by else ""
        return SessionOut(key=f"s{r.id}", session_id=r.id, schedule_id=r.schedule_id, group_id=r.group_id, day=r.day,
                          start_time=r.start_time, end_time=r.end_time, place=r.place, note=r.note,
                          cancelled=r.cancelled, break_label=why,
                          board_cancelled=r.cancelled and not r.cancelled_by.startswith(COACH_ACTOR),
                          added_by_coach=r.schedule_id is None and r.created_by.startswith(COACH_ACTOR),
                          recorded=n, present=present)

    used: set[int] = set()
    for rule in _rules(s, group_ids):
        r_plan = plan.Rule(rule.id, rule.weekday, date.fromisoformat(rule.valid_from),
                           date.fromisoformat(rule.valid_until) if rule.valid_until else None)
        for day in plan.days(r_plan, first, last):
            rec = by_plan.get((rule.id, day.isoformat()))
            if rec is not None:
                used.add(rec.id)
                out.append(from_record(rec))
                continue
            why = label(day, rule.group_id)
            out.append(SessionOut(key=f"p{rule.id}-{day.isoformat()}", session_id=None, schedule_id=rule.id,
                                  group_id=rule.group_id, day=day.isoformat(), start_time=rule.start_time,
                                  end_time=rule.end_time, place=rule.place, note="", cancelled=bool(why),
                                  break_label=why, board_cancelled=bool(why), added_by_coach=False, recorded=0,
                                  present=0))
    out.extend(from_record(r) for r in recorded if r.id not in used)
    out.sort(key=lambda x: (x.day, x.start_time, x.group_id, x.key))
    return out


# --- one session -----------------------------------------------------------------------------------------------------

class SessionRef(In):
    """Which session: its record, or a planned one by schedule and day, or (only when saving) a new one."""

    group_id: int
    session_id: int | None = None
    schedule_id: int | None = None
    day: date


@dataclass
class Found:
    session: AttSession | None
    out: SessionOut


def find(s: Session, ref: SessionRef) -> Found:
    """The session `ref` names (404 if it names none of the group's sessions on that day)."""
    group_or_404(s, ref.group_id)
    if ref.session_id is not None:
        rec = s.get(AttSession, ref.session_id)
        if rec is None or rec.group_id != ref.group_id or rec.day != ref.day.isoformat():
            raise NotFound()
        return Found(rec, next(x for x in sessions(s, [ref.group_id], ref.day, ref.day) if x.session_id == rec.id))
    if ref.schedule_id is None:
        raise NotFound()
    day = ref.day.isoformat()
    rec = s.scalar(select(AttSession).where(AttSession.schedule_id == ref.schedule_id, AttSession.day == day))
    key = f"s{rec.id}" if rec is not None else f"p{ref.schedule_id}-{day}"
    for x in sessions(s, [ref.group_id], ref.day, ref.day):
        if x.key == key:
            return Found(rec, x)
    raise NotFound()


class PersonRow(Out):
    member_id: int | None  # None: deleted member
    name: str
    role: str  # participant | coach | helper
    status: str | None  # present | excused | absent | None (nothing entered)
    in_group: bool  # in the group on that day (False: entered earlier, no longer counted as member that day)
    resting: bool = False  # the membership rests that day: listed last, not expected, marked by hand if they come
    told: bool = False  # said ahead in the members' area that they will not come


def deleted_name(lang: str) -> str:
    return message("att_deleted_person", lang)


def _roster(s: Session, group_id: int, day: str) -> tuple[dict[int, str], set[int]]:
    """Member id -> role of the group's members on `day`, and those of them whose membership rests then."""
    out: dict[int, str] = {}
    resting: set[int] = set()
    for mid, role, rests in s.execute(select(MemberGroup.member_id, MemberGroup.role, member_paused(day)).join(
            Member).where(MemberGroup.group_id == group_id, group_current(day), member_current(day))).all():
        if mid not in out or ROLE_ORDER[role] < ROLE_ORDER[out[mid]]:
            out[mid] = role
        if rests:
            resting.add(mid)
    return out, resting


def roster(s: Session, group_id: int, day: str) -> dict[int, str]:
    """Member id -> role of the group's members on `day`."""
    return _roster(s, group_id, day)[0]


SessionKey = tuple[int | None, int | None, str]  # weekly slot, or record of an added session; day


def absences(s: Session, group_ids: list[int], first: str, last: str) -> dict[SessionKey, set[int]]:
    """Who said ahead that they will not come: `session_key` -> member ids."""
    out: dict[SessionKey, set[int]] = {}
    for a in s.scalars(select(AttAbsence).where(AttAbsence.group_id.in_(group_ids), AttAbsence.day >= first,
                                                AttAbsence.day <= last)):
        out.setdefault((a.schedule_id, a.session_id, a.day), set()).add(a.member_id)
    return out


def session_key(x: SessionOut) -> SessionKey:
    """What an absence is kept by: the weekly slot and day (also once the session has a record), else the record."""
    return (x.schedule_id, None, x.day) if x.schedule_id is not None else (None, x.session_id, x.day)


def people(s: Session, group_id: int, day: str, rec: AttSession | None, lang: str,
           told: Collection[int] = ()) -> list[PersonRow]:
    members, resting = _roster(s, group_id, day)
    entries = list(s.scalars(select(AttEntry).where(AttEntry.session_id == rec.id))) if rec else []
    ids = set(members) | {e.member_id for e in entries if e.member_id is not None}
    names = {m.id: (m.last_name, m.first_name) for m in s.scalars(select(Member).where(Member.id.in_(ids)))}
    rows: dict[int | None, PersonRow] = {}
    for mid, role in members.items():
        last, first = names[mid]
        rows[mid] = PersonRow(member_id=mid, name=f"{first} {last}", role=role, status=None, in_group=True,
                              resting=mid in resting, told=mid in told)
    unnamed: list[PersonRow] = []
    for e in entries:
        if e.member_id is None:
            unnamed.append(PersonRow(member_id=None, name=deleted_name(lang), role=e.role, status=e.status,
                                     in_group=False))
        elif e.member_id in rows:
            rows[e.member_id].status = e.status
        else:
            last, first = names[e.member_id]
            rows[e.member_id] = PersonRow(member_id=e.member_id, name=f"{first} {last}", role=e.role,
                                          status=e.status, in_group=False)

    def order(r: PersonRow) -> tuple[int, bool, str, str]:
        last, first = names.get(r.member_id or 0, ("", ""))
        return ROLE_ORDER.get(r.role, 3), r.resting, last.casefold(), first.casefold()

    return sorted(rows.values(), key=order) + unnamed


# --- saving ----------------------------------------------------------------------------------------------------------

class EntryIn(In):
    member_id: int
    status: Status | None  # None: take the entry back


class SaveIn(SessionRef):
    client_key: Annotated[str, StringConstraints(min_length=8, max_length=64, pattern=r"^[A-Za-z0-9_-]+$")] | None \
        = None
    start_time: Time | None = None  # a new session needs them; a recorded one changes them
    end_time: Time | None = None
    place: Place | None = None
    note: Note | None = None
    cancelled: bool | None = None
    entries: list[EntryIn] = Field(default_factory=list, max_length=500)


def save(s: Session, p: SaveIn, actor: str, *, may_add: bool, may_edit_times: bool,
         added_per_day: int | None = None) -> AttSession:
    """Record a session: entries, cancelled, note (and times and place where `may_edit_times`). A new session
    (neither record nor schedule) needs `may_add`; `added_per_day` caps the sessions coaches added to the group on
    that day. Cancelling keeps what was entered (holding the session again brings it back); entries of archived
    members are refused (the archive is read only)."""
    group_or_404(s, p.group_id)
    rec: AttSession | None = None
    if p.session_id is not None or p.schedule_id is not None:
        found = find(s, p)
        rec = found.session
        if rec is None:  # a planned session gets its record now
            rule = s.get(AttSchedule, p.schedule_id)
            assert rule is not None  # noqa: S101 - find() returned its planned session
            rec = AttSession(group_id=p.group_id, schedule_id=rule.id, day=p.day.isoformat(),
                             start_time=rule.start_time, end_time=rule.end_time, place=rule.place,
                             cancelled=found.out.cancelled, created_by=actor)
            s.add(rec)
    else:
        if p.client_key:
            rec = s.scalar(select(AttSession).where(AttSession.group_id == p.group_id,
                                                    AttSession.client_key == p.client_key))
            if rec is not None and rec.day != p.day.isoformat():
                raise CommandError("att_key_reused", 409)
        if rec is None:
            if not may_add:
                raise CommandError("att_no_own_sessions", 403)
            if not (p.start_time and p.end_time):
                raise CommandError("att_times_required", 400)
            if added_per_day is not None:
                added = s.scalar(select(func.count()).select_from(AttSession).where(
                    AttSession.group_id == p.group_id, AttSession.day == p.day.isoformat(),
                    AttSession.schedule_id.is_(None), AttSession.created_by.startswith(COACH_ACTOR))) or 0
                if added >= added_per_day:
                    raise CommandError("att_added_limit", 409, added_per_day)
            rec = AttSession(group_id=p.group_id, day=p.day.isoformat(), start_time=p.start_time,
                             end_time=p.end_time, place=p.place or "", client_key=p.client_key, created_by=actor)
            s.add(rec)
    if may_edit_times or rec.id is None:
        for name in ("start_time", "end_time", "place"):
            if (value := getattr(p, name)) is not None:
                setattr(rec, name, value)
    if rec.start_time == rec.end_time:
        raise CommandError("att_bad_times", 400)
    if p.note is not None:
        rec.note = p.note
    if p.cancelled is not None and p.cancelled != rec.cancelled:
        rec.cancelled = p.cancelled
        rec.cancelled_by = actor if p.cancelled else ""
    s.flush()
    if p.entries:
        if rec.cancelled:
            raise CommandError("att_cancelled", 409)
        allowed = roster(s, p.group_id, rec.day)
        current = {e.member_id: e for e in s.scalars(select(AttEntry).where(AttEntry.session_id == rec.id))}
        for m in s.scalars(select(Member).where(Member.id.in_([i.member_id for i in p.entries]),
                                                Member.archived_on.is_not(None))):
            check_not_archived(m)
        for item in p.entries:
            entry = current.get(item.member_id)
            if item.member_id not in allowed and entry is None:
                raise CommandError("att_not_in_group", 400, item.member_id)
            if item.status is None:
                if entry is not None:
                    s.delete(entry)
                continue
            if entry is None:
                entry = AttEntry(session_id=rec.id, member_id=item.member_id, role=allowed[item.member_id],
                                 status=item.status, recorded_by=actor)
                s.add(entry)
                current[item.member_id] = entry
            elif entry.status != item.status:
                entry.status = item.status
                entry.recorded_by = actor
                entry.recorded_at = utcnow()
    rec.updated_at = utcnow()
    s.flush()
    return rec


class SessionDetail(Out):
    session: SessionOut
    group_name: str
    people: list[PersonRow]


def detail(s: Session, group_id: int, rec: AttSession | None, out: SessionOut | None, lang: str) -> SessionDetail:
    if rec is not None:
        day = date.fromisoformat(rec.day)
        out = next(x for x in sessions(s, [group_id], day, day) if x.session_id == rec.id)
    assert out is not None  # noqa: S101 - callers give one of both
    told = absences(s, [group_id], out.day, out.day).get(session_key(out), set())
    return SessionDetail(session=out, group_name=group_or_404(s, group_id).name,
                         people=people(s, group_id, out.day, rec, lang, told))


# --- deleting --------------------------------------------------------------------------------------------------------

@on_forget
def forget_member(s: Session, member_id: int) -> None:
    """A member is deleted for good: their attendance stays, without a name (decisions 2026-12-21), so counts and
    later coach payments keep their history."""
    s.execute(update(AttEntry).where(AttEntry.member_id == member_id).values(member_id=None))


def before_group_delete(s: Session, group_id: int) -> None:
    """A group with entered attendance is not deleted (its history would go); otherwise its plan goes with it."""
    has = s.scalar(select(AttEntry.id).join(AttSession).where(AttSession.group_id == group_id).limit(1))
    if has is not None:
        raise CommandError("att_group_has_attendance", 409)
    s.execute(delete(AttSession).where(AttSession.group_id == group_id))
