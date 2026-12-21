"""Competitions, their entries and teams: what the administration and the coach's link share (reading, checking and
saving), and what happens when a member is deleted or the club's currency changes.

Who may start: a member of the club on the competition's first day who is not archived (an entry made earlier keeps
its person when they are archived later); through a coach's link only members of the competition's group on that day
(`group_current`, like the attendance lists). The age class follows the birth date on the first day (rules.py)
unless it was set by hand; teams have one only by hand.
"""

from collections import defaultdict
from collections.abc import Collection, Iterable
from datetime import date
from typing import Annotated

from pydantic import Field, StringConstraints, model_validator
from sqlalchemy import delete, func, select, update
from sqlalchemy.orm import Session

from .. import money
from .. import settings as club_settings
from ..archive import on_forget
from ..commands import CommandError, NotFound
from ..dates import today
from ..db import fold
from ..members import BIRTH_DATE_HOOKS, group_current, member_current
from ..models import Department, Member, MemberGroup, SportGroup, utcnow
from ..schemas import In, Line, Name, Out
from . import rules
from .models import CompDiscipline, CompEntry, CompEvent, CompTeam, CompTeamMember
from .settings import CompetitionSettings, classes
from .settings import load as load_settings

Note = Annotated[str, StringConstraints(max_length=1000)]
ResultText = Annotated[str, StringConstraints(max_length=30)]
MAX_FEE = 10**9


# --- outputs ---------------------------------------------------------------------------------------------------------

class PersonRef(Out):
    member_id: int
    name: str


class TeamOut(Out):
    id: int
    name: str
    group_id: int | None
    members: list[PersonRef]


class EntryBase(Out):
    """An entry as coaches see it: no entry fee, no note of the board (review of competitions, finding 1)."""

    id: int
    event_id: int
    member_id: int | None
    team_id: int | None
    name: str  # the member's or the team's; "" for a deleted person (forgotten)
    forgotten: bool
    archived: bool
    discipline_id: int | None
    discipline_name: str
    measure: str  # of the discipline ("" without one)
    unit: str
    better: str
    category: str
    age_class: str
    age_class_by_hand: bool
    state: str
    place: int | None
    value: int | None  # thousandths of the unit
    result: str  # the value as typed back, in the reader's language
    medal: int  # 1, 2, 3 or 0
    pb: bool  # a personal best when it happened
    updated_at: str


class EntryOut(EntryBase):
    fee: int | None
    note: str


class EventBase(Out):
    """A competition as coaches see it: no entry fees, no note of the board."""

    id: int
    name: str
    start_date: str
    end_date: str | None
    place: str
    kind: str
    level: str
    department_id: int | None
    department_name: str
    group_id: int | None
    group_name: str
    hp_event_id: int | None
    results_public: bool
    entries: int  # starts (entries of members and teams)
    medals: list[int]  # gold, silver, bronze
    updated_at: str


class EventOut(EventBase):
    note: str
    fees: int  # entry fees together (informational)


class Suggestions(Out):
    categories: list[str]  # used so far (one spelling each, case and accents do not count)
    age_classes: list[str]  # of the settings


class EventDetail(EventOut, Suggestions):
    items: list[EntryOut]
    teams: list[TeamOut]


class CoachDetail(EventBase, Suggestions):
    items: list[EntryBase]
    teams: list[TeamOut]


def suggestions(s: Session) -> Suggestions:
    seen: dict[str, str] = {}
    for c in s.scalars(select(CompEntry.category).where(CompEntry.category != "").distinct()):
        seen.setdefault(fold(c), c)
    return Suggestions(categories=sorted(seen.values(), key=fold),
                       age_classes=[c.name for c in load_settings(s).age_classes])


def name_of(m: Member) -> str:
    return f"{m.first_name} {m.last_name}"


def last_day(e: CompEvent) -> str:
    return e.end_date or e.start_date


def event_outs(s: Session, events: list[CompEvent]) -> list[EventOut]:
    """Outputs of many competitions with a fixed number of queries."""
    if not events:
        return []
    ids = [e.id for e in events]
    departments = dict(s.execute(select(Department.id, Department.name)).all())
    groups = dict(s.execute(select(SportGroup.id, SportGroup.name)).all())
    counts: dict[int, int] = defaultdict(int)
    medals: dict[int, list[int]] = defaultdict(lambda: [0, 0, 0])
    fees: dict[int, int] = defaultdict(int)
    for eid, state, place, fee in s.execute(select(CompEntry.event_id, CompEntry.state, CompEntry.place, CompEntry.fee)
                                            .where(CompEntry.event_id.in_(ids))):
        counts[eid] += 1
        fees[eid] += fee or 0
        if m := rules.medal(state, place):
            medals[eid][m - 1] += 1
    return [EventOut(
        id=e.id, name=e.name, start_date=e.start_date, end_date=e.end_date, place=e.place, kind=e.kind,
        level=e.level, department_id=e.department_id,
        department_name=departments.get(e.department_id, "") if e.department_id else "",
        group_id=e.group_id, group_name=groups.get(e.group_id, "") if e.group_id else "", hp_event_id=e.hp_event_id,
        results_public=e.results_public, note=e.note, entries=counts[e.id], medals=medals[e.id], fees=fees[e.id],
        updated_at=e.updated_at) for e in events]


def personal_bests(s: Session, pairs: Iterable[tuple[int, int]], until: str | None = None) -> set[int]:
    """Entry ids that were a personal best when they happened, for these (member, discipline) pairs: only started
    entries of members with a measured value count (teams have none; rules.personal_bests)."""
    wanted = set(pairs)
    if not wanted:
        return set()
    query = (select(CompEntry.id, CompEntry.member_id, CompEntry.discipline_id, CompEntry.value, CompEvent.start_date,
                    CompDiscipline.better)
             .join(CompEvent, CompEvent.id == CompEntry.event_id)
             .join(CompDiscipline, CompDiscipline.id == CompEntry.discipline_id)
             .where(CompEntry.member_id.in_({m for m, _ in wanted}), CompEntry.state == "started",
                    CompEntry.value.is_not(None), CompDiscipline.measure != "place"))
    if until is not None:
        query = query.where(CompEvent.start_date <= until)
    found: dict[tuple[int, int], list[rules.Result]] = defaultdict(list)
    better: dict[int, str] = {}
    for eid, mid, did, value, day, way in s.execute(query):
        if mid is not None and did is not None and value is not None and (mid, did) in wanted:
            found[(mid, did)].append(rules.Result(eid, day, value))
            better[did] = way
    out: set[int] = set()
    for (_, did), results in found.items():
        out |= rules.personal_bests(results, better[did])
    return out


def entry_outs(s: Session, entries: list[CompEntry], lang: str, pbs: set[int] | None = None) -> list[EntryOut]:
    """Outputs of entries; `pbs`: the personal bests worked out already (a file of a whole season)."""
    if not entries:
        return []
    members = {m.id: m for m in s.scalars(select(Member).where(
        Member.id.in_({e.member_id for e in entries if e.member_id})))}
    teams = {t.id: t.name for t in s.scalars(select(CompTeam).where(
        CompTeam.id.in_({e.team_id for e in entries if e.team_id})))}
    disciplines = {d.id: d for d in s.scalars(select(CompDiscipline).where(
        CompDiscipline.id.in_({e.discipline_id for e in entries if e.discipline_id})))}
    if pbs is None:
        pbs = personal_bests(s, {(e.member_id, e.discipline_id) for e in entries if e.member_id and e.discipline_id})
    out = []
    for e in entries:
        m = members.get(e.member_id) if e.member_id else None
        d = disciplines.get(e.discipline_id) if e.discipline_id else None
        out.append(EntryOut(
            id=e.id, event_id=e.event_id, member_id=e.member_id, team_id=e.team_id,
            name=name_of(m) if m else teams.get(e.team_id, "") if e.team_id else "", forgotten=e.forgotten,
            archived=bool(m and m.archived_on), discipline_id=e.discipline_id, discipline_name=d.name if d else "",
            measure=d.measure if d else "", unit=d.unit if d else "", better=d.better if d else "lower",
            category=e.category, age_class=e.age_class, age_class_by_hand=e.age_class_by_hand, state=e.state,
            place=e.place, value=e.value,
            result=rules.format_value(e.value, d.measure, d.decimals, lang) if d else "", fee=e.fee, note=e.note,
            medal=rules.medal(e.state, e.place), pb=e.id in pbs, updated_at=e.updated_at))
    return out


def sorted_entries(s: Session, event_id: int) -> list[CompEntry]:
    """An event's entries as a result list: by discipline and category, then by result (rules.result_key); the age
    class is a column (the official places are usually of the whole field, not of the club's starters)."""
    entries = list(s.scalars(select(CompEntry).where(CompEntry.event_id == event_id)))
    disciplines = {d.id: d for d in s.scalars(select(CompDiscipline))}

    def key(e: CompEntry) -> tuple[object, ...]:
        d = disciplines.get(e.discipline_id) if e.discipline_id else None
        return ((d.sort, fold(d.name)) if d else (-1, ""), fold(e.category),
                rules.result_key(e.state, e.place, e.value, d.better if d else "lower"), e.id)

    return sorted(entries, key=key)


def team_outs(s: Session, event_id: int) -> list[TeamOut]:
    teams = list(s.scalars(select(CompTeam).where(CompTeam.event_id == event_id).order_by(CompTeam.name, CompTeam.id)))
    people: dict[int, list[PersonRef]] = defaultdict(list)
    if teams:
        for tid, m in s.execute(select(CompTeamMember.team_id, Member)
                                .join(Member, Member.id == CompTeamMember.member_id)
                                .where(CompTeamMember.team_id.in_([t.id for t in teams]))
                                .order_by(Member.last_name.collate("vh_fold"), Member.first_name.collate("vh_fold"))
                                ):
            people[tid].append(PersonRef(member_id=m.id, name=name_of(m)))
    return [TeamOut(id=t.id, name=t.name, group_id=t.group_id, members=people[t.id]) for t in teams]


def detail(s: Session, event: CompEvent, lang: str) -> EventDetail:
    head = event_outs(s, [event])[0]
    return EventDetail(**head.model_dump(), **suggestions(s).model_dump(),
                       items=entry_outs(s, sorted_entries(s, event.id), lang), teams=team_outs(s, event.id))


def event_for(s: Session, event_id: int) -> CompEvent:
    event = s.get(CompEvent, event_id)
    if event is None:
        raise NotFound()
    return event


# --- competitions ----------------------------------------------------------------------------------------------------

class EventInBase(In):
    """The fields of a competition a coach may send (no note: that is the board's)."""

    name: Name
    start_date: date
    end_date: date | None = None  # the last day; none: one day
    place: Line = ""
    kind: Line = ""
    level: Line = ""
    department_id: int | None = None
    group_id: int | None = None  # the group whose coaches look after it (their link); its department by default

    @model_validator(mode="after")
    def _order(self) -> "EventInBase":
        if self.end_date is not None and self.end_date < self.start_date:
            raise CommandError("comp_bad_dates", 400)
        return self


class EventFields(EventInBase):
    note: Note = ""


def _in_list(value: str, allowed: list[str], old: str) -> None:
    if value and value != old and value.casefold() not in {a.casefold() for a in allowed}:
        raise CommandError("comp_unknown_choice", 400, value)


def apply_event(s: Session, e: CompEvent, p: EventInBase) -> None:
    cfg = load_settings(s)
    _in_list(p.kind, cfg.kinds, e.kind if e.id else "")
    _in_list(p.level, cfg.levels, e.level if e.id else "")
    department = p.department_id
    if p.group_id is not None:
        group = s.get(SportGroup, p.group_id)
        if group is None:
            raise CommandError("comp_unknown_group", 400)
        if department is None:
            department = group.department_id
    if department is not None and s.get(Department, department) is None:
        raise CommandError("comp_unknown_department", 400)
    moved = e.id is not None and e.start_date != p.start_date.isoformat()
    e.name, e.start_date = p.name, p.start_date.isoformat()
    e.end_date = p.end_date.isoformat() if p.end_date and p.end_date != p.start_date else None
    e.place, e.kind, e.level = p.place, p.kind, p.level
    if isinstance(p, EventFields):
        e.note = p.note
    e.department_id, e.group_id = department, p.group_id
    if e.id is None:
        s.add(e)
    s.flush()
    if moved:
        refresh_age_classes(s, e, cfg)


def refresh_age_classes(s: Session, e: CompEvent, cfg: CompetitionSettings | None = None) -> None:
    """Age classes of the event's member entries after its day changed (those set by hand stay)."""
    cfg = cfg or load_settings(s)
    day = date.fromisoformat(e.start_date)
    for entry, birth in s.execute(select(CompEntry, Member.birth_date).join(Member, Member.id == CompEntry.member_id)
                                  .where(CompEntry.event_id == e.id, CompEntry.age_class_by_hand.is_(False))):
        entry.age_class = rules.age_class(classes(cfg), birth, day, cfg.age_basis)


# --- who may start ---------------------------------------------------------------------------------------------------

def eligible(s: Session, day: str, member_ids: Collection[int], group_id: int | None = None) -> set[int]:
    """Of `member_ids`, members of the club on `day` who are not archived (with `group_id`: in that group that day)."""
    if not member_ids:
        return set()
    query = select(Member.id).where(Member.id.in_(set(member_ids)), member_current(day), Member.archived_on.is_(None))
    if group_id is not None:
        query = query.where(Member.id.in_(select(MemberGroup.member_id).where(
            MemberGroup.group_id == group_id, group_current(day))))
    return set(s.scalars(query))


def roster(s: Session, group_id: int, day: str) -> list[PersonRef]:
    """The group's members on `day` (every role), not archived, by name."""
    rows = s.scalars(select(Member).where(
        member_current(day), Member.archived_on.is_(None),
        Member.id.in_(select(MemberGroup.member_id).where(MemberGroup.group_id == group_id, group_current(day))))
        .order_by(Member.last_name.collate("vh_fold"), Member.first_name.collate("vh_fold")))
    return [PersonRef(member_id=m.id, name=name_of(m)) for m in rows]


def _check_people(s: Session, e: CompEvent, ids: Collection[int], old: Collection[int], group_only: bool) -> None:
    """New people of an entry or team must be allowed to start (old ones stay, even archived since)."""
    new = set(ids) - set(old)
    if new and eligible(s, e.start_date, new, e.group_id if group_only else None) != new:
        raise CommandError("comp_not_eligible" if not group_only else "comp_not_in_group", 400)


# --- teams -----------------------------------------------------------------------------------------------------------

class TeamFields(In):
    name: Name
    group_id: int | None = None
    member_ids: list[int] = Field(default_factory=list, max_length=200)
    from_group: bool = False  # take the group's participants on the competition's day (with member_ids, both)


def save_team(s: Session, e: CompEvent, team: CompTeam | None, p: TeamFields, *, group_only: bool) -> CompTeam:
    group_id = p.group_id if p.group_id is not None else (e.group_id if p.from_group else None)
    if group_id is not None and s.get(SportGroup, group_id) is None:
        raise CommandError("comp_unknown_group", 400)
    if group_only and group_id is not None and group_id != e.group_id:
        raise CommandError("comp_not_in_group", 400)
    ids = set(p.member_ids)
    if p.from_group and group_id is not None:
        ids |= set(s.scalars(select(MemberGroup.member_id).where(
            MemberGroup.group_id == group_id, MemberGroup.role == "participant", group_current(e.start_date))))
        ids &= eligible(s, e.start_date, ids) | set(p.member_ids)
    old = set(s.scalars(select(CompTeamMember.member_id).where(CompTeamMember.team_id == team.id))) if team else set()
    _check_people(s, e, ids, old, group_only)
    if team is None:
        team = CompTeam(event_id=e.id, name=p.name, group_id=group_id)
        s.add(team)
        s.flush()
    team.name, team.group_id = p.name, group_id
    s.execute(delete(CompTeamMember).where(CompTeamMember.team_id == team.id, CompTeamMember.member_id.not_in(ids)))
    for mid in ids - old:
        s.add(CompTeamMember(team_id=team.id, member_id=mid))
    s.flush()
    return team


def team_for(s: Session, e: CompEvent, team_id: int) -> CompTeam:
    team = s.get(CompTeam, team_id)
    if team is None or team.event_id != e.id:
        raise NotFound()
    return team


# --- entries ---------------------------------------------------------------------------------------------------------

class EntryInBase(In):
    """The fields of an entry a coach may send (no fee and no note: the board's)."""

    member_id: int | None = None
    team_id: int | None = None
    discipline_id: int | None = None
    category: Line = ""
    age_class: Annotated[str, StringConstraints(max_length=40)] | None = None  # set: by hand; none: from birth date
    state: rules.State = "planned"
    place: int | None = Field(default=None, ge=1, le=100000)
    result: ResultText = ""  # as typed ("1:02,35", "5.43"); "": none


class EntryFields(EntryInBase):
    fee: int | None = Field(default=None, ge=0)  # at most MAX_FEE, unless it is the one stored (currency change)
    note: Note = ""


def save_entry(s: Session, e: CompEvent, entry: CompEntry | None, p: EntryInBase, actor: str, lang: str, *,
               group_only: bool) -> CompEntry:
    """Add or change an entry after every check; `group_only`: the person must be in the event's group that day.
    An entry of a deleted person keeps having nobody: its state, place and result can still be corrected."""
    forgotten = entry is not None and entry.forgotten
    if forgotten:
        if p.member_id is not None or p.team_id is not None:
            raise CommandError("comp_forgotten_fixed", 409)
    elif (p.member_id is None) == (p.team_id is None):
        raise CommandError("comp_one_entrant", 400)
    if p.team_id is not None:
        team_for(s, e, p.team_id)
    old_member = [entry.member_id] if entry and entry.member_id else []
    if p.member_id is not None:
        _check_people(s, e, [p.member_id], old_member, group_only)
    d = s.get(CompDiscipline, p.discipline_id) if p.discipline_id is not None else None
    if p.discipline_id is not None and (d is None or (not d.active and (entry is None
                                                                       or entry.discipline_id != d.id))):
        raise CommandError("comp_unknown_discipline", 400)
    if d is not None and d.team != (p.team_id is not None):
        raise CommandError("comp_team_discipline" if d.team else "comp_single_discipline", 400, d.name)
    value: int | None = None
    if p.result:
        if d is None or d.measure == "place":
            raise CommandError("comp_no_value", 400)
        try:
            value = rules.parse(p.result, d.measure, d.decimals, lang, d.allow_negative)  # type: ignore[arg-type]
        except ValueError as exc:
            if str(exc) == "decimals":
                raise CommandError("comp_too_many_decimals", 400, d.decimals) from exc
            if str(exc) == "ambiguous":
                raise CommandError("comp_ambiguous_result", 400, p.result) from exc
            if str(exc) == "zero":
                raise CommandError("comp_zero_time", 400) from exc
            raise CommandError("comp_bad_result", 400, p.result) from exc
    if (p.place is not None or value is not None) and p.state != "started":
        raise CommandError("comp_result_needs_start", 400)
    if not forgotten:
        same = select(CompEntry.id).where(
            CompEntry.event_id == e.id, func.vh_fold(CompEntry.category) == fold(p.category),
            CompEntry.member_id == p.member_id if p.member_id is not None else CompEntry.team_id == p.team_id,
            CompEntry.discipline_id.is_(None) if p.discipline_id is None
            else CompEntry.discipline_id == p.discipline_id)
        if entry is not None:
            same = same.where(CompEntry.id != entry.id)
        if s.scalar(same.limit(1)) is not None:
            raise CommandError("comp_entry_duplicate", 409)
    if isinstance(p, EntryFields) and p.fee is not None and p.fee > MAX_FEE and (entry is None or p.fee != entry.fee):
        raise CommandError("comp_fee_too_high", 400)  # a fee grown by a currency change may be saved unchanged
    if entry is None:
        entry = CompEntry(event_id=e.id, created_by=actor)
        s.add(entry)
    if not forgotten:
        entry.member_id, entry.team_id = p.member_id, p.team_id
    entry.discipline_id = p.discipline_id
    entry.category = _spelling(s, p.category)
    entry.state, entry.place, entry.value = p.state, p.place, value
    if isinstance(p, EntryFields):  # a coach's save keeps the board's fee and note
        entry.fee, entry.note = p.fee, p.note
    if p.age_class is not None:
        entry.age_class, entry.age_class_by_hand = _class_spelling(s, p.age_class), True
    elif forgotten:
        entry.age_class_by_hand = False  # the class worked out before stays; there is no birth date any more
    else:
        entry.age_class_by_hand = False
        entry.age_class = ""
        if p.member_id is not None:
            cfg = load_settings(s)
            birth = s.scalar(select(Member.birth_date).where(Member.id == p.member_id))
            entry.age_class = rules.age_class(classes(cfg), birth, date.fromisoformat(e.start_date), cfg.age_basis)
    entry.updated_at = utcnow()
    s.flush()
    return entry


def _spelling(s: Session, category: str) -> str:
    """The spelling used before for the same category (case and accents do not count), so "Women" and "women" are
    one (review of competitions, finding 9)."""
    if not category:
        return ""
    found = s.scalar(select(CompEntry.category).where(func.vh_fold(CompEntry.category) == fold(category)).limit(1))
    return found or category


def _class_spelling(s: Session, name: str) -> str:
    """An age class typed by hand in the settings' spelling when it is one of them."""
    return next((c.name for c in load_settings(s).age_classes if fold(c.name) == fold(name)), name)


def refresh_from(s: Session, day: str, member_id: int | None = None) -> None:
    """Age classes worked out from birth dates, of competitions from `day` on (those set by hand stay): after the
    class list or how the age is counted changed, or a member's birth date (review of competitions, finding 7).
    Earlier competitions keep the classes they were held in."""
    cfg = load_settings(s)
    query = (select(CompEntry, Member.birth_date, CompEvent.start_date).join(Member, Member.id == CompEntry.member_id)
             .join(CompEvent, CompEvent.id == CompEntry.event_id)
             .where(CompEvent.start_date >= day, CompEntry.age_class_by_hand.is_(False)))
    if member_id is not None:
        query = query.where(CompEntry.member_id == member_id)
    for entry, birth, first in s.execute(query):
        entry.age_class = rules.age_class(classes(cfg), birth, date.fromisoformat(first), cfg.age_basis)


def entry_for(s: Session, e: CompEvent, entry_id: int) -> CompEntry:
    entry = s.get(CompEntry, entry_id)
    if entry is None or entry.event_id != e.id:
        raise NotFound()
    return entry


# --- deleted members, currency ---------------------------------------------------------------------------------------

def birth_date_changed(s: Session, member_id: int) -> None:
    """A corrected birth date changes the age classes of the member's coming competitions."""
    refresh_from(s, today().isoformat(), member_id)


BIRTH_DATE_HOOKS.append(birth_date_changed)


@on_forget
def forget_member(s: Session, member_id: int) -> None:
    """A member is deleted for good: their results stay without the person ("(deleted person)"), so result lists,
    medal counts and club records keep their history (decisions 2026-12-21); they leave every team."""
    s.execute(update(CompEntry).where(CompEntry.member_id == member_id).values(member_id=None, forgotten=True,
                                                                                 note=""))
    s.execute(delete(CompTeamMember).where(CompTeamMember.member_id == member_id))


@club_settings.on_currency_change
def currency_changing(s: Session, old: str, new: str) -> None:
    """Entry fees are informational: they keep their value in the new currency's minor unit."""
    if money.minor_units(old) != money.minor_units(new):
        for entry in s.scalars(select(CompEntry).where(CompEntry.fee.is_not(None))):
            entry.fee = money.convert(entry.fee or 0, old, new)


def count_used(s: Session) -> dict[int, int]:
    return {did: n for did, n in s.execute(select(CompEntry.discipline_id, func.count()).where(
        CompEntry.discipline_id.is_not(None)).group_by(CompEntry.discipline_id)) if did is not None}
