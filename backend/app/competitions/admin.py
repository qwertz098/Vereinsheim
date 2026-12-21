"""Competitions in the administration (right "competitions": board and membership role; decisions 2026-12-21):
disciplines, competitions with their entries and teams, people to choose, and the link to a date of the website's
calendar (module "homepage": an existing date, or a new draft the website's editors publish; never a second date for
the same competition)."""

from datetime import date
from typing import Annotated

from pydantic import Field, StringConstraints
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from .. import modules
from ..commands import CommandError, Context, NotFound, command
from ..dates import today
from ..members import member_current
from ..models import Department, Member, MemberGroup, SportGroup
from ..schemas import ById, Empty, In, Name, Ok, Out
from . import core, rules
from .models import CompDiscipline, CompEvent
from .settings import load as load_settings

TAG = "competitions"


def _require(ctx: Context) -> Session:
    modules.require(ctx, "competitions")
    return ctx.session


# --- disciplines -----------------------------------------------------------------------------------------------------

class DisciplineOut(Out):
    id: int
    name: str
    measure: str
    unit: str
    decimals: int
    better: str
    allow_negative: bool
    team: bool
    department_id: int | None
    active: bool
    sort: int
    used: int  # entries in it (a used discipline is deactivated, not deleted)


class Disciplines(Out):
    items: list[DisciplineOut]


def discipline_outs(s: Session, active_only: bool = False) -> list[DisciplineOut]:
    used = core.count_used(s)
    query = select(CompDiscipline).order_by(CompDiscipline.sort, CompDiscipline.name.collate("vh_fold"))
    if active_only:
        query = query.where(CompDiscipline.active.is_(True))
    return [DisciplineOut(id=d.id, name=d.name, measure=d.measure, unit=d.unit, decimals=d.decimals, better=d.better,
                          allow_negative=d.allow_negative, team=d.team, department_id=d.department_id,
                          active=d.active, sort=d.sort, used=used.get(d.id, 0)) for d in s.scalars(query)]


@command("competition_disciplines", "The disciplines: what is measured (time, distance, points, a number or only the "
         "place), its unit and decimals, which way is better, team or single.", input=Empty, output=Disciplines,
         method="GET", path="/competitions/disciplines", tag=TAG)
def competition_disciplines(ctx: Context, _: Empty) -> Disciplines:
    return Disciplines(items=discipline_outs(_require(ctx)))


class DisciplineIn(In):
    id: int | None = None
    name: Name
    measure: rules.Measure = "time"
    unit: Annotated[str, StringConstraints(max_length=20)] = ""
    decimals: int = Field(default=2, ge=0, le=3)
    better: rules.Better | None = None  # none: lower for times, higher for everything else
    allow_negative: bool = False  # points below zero (penalties); only for points and numbers
    team: bool = False
    department_id: int | None = None
    active: bool = True
    sort: int = Field(default=0, ge=-10000, le=10000)


@command("competition_discipline_save", "Add or change a discipline. How a used discipline measures (measure, "
         "decimals, which way is better, values below zero, team) stays: its results were entered that way.",
         input=DisciplineIn,
         output=DisciplineOut, method="POST", path="/competitions/disciplines", tag=TAG)
def competition_discipline_save(ctx: Context, p: DisciplineIn) -> DisciplineOut:
    s = _require(ctx)
    d = s.get(CompDiscipline, p.id) if p.id is not None else CompDiscipline()
    if d is None:
        raise NotFound()
    better = p.better or ("lower" if p.measure == "time" else "higher")
    negative = p.allow_negative and p.measure in ("points", "number")
    if p.id is not None and core.count_used(s).get(d.id) and (
            d.measure, d.decimals, d.better, d.team, d.allow_negative) != (p.measure, p.decimals, better, p.team,
                                                                         negative):
        raise CommandError("comp_discipline_used", 409)
    if p.department_id is not None and s.get(Department, p.department_id) is None:
        raise CommandError("comp_unknown_department", 400)
    clash = s.scalar(select(CompDiscipline.id).where(func.lower(CompDiscipline.name) == p.name.lower(),
                                                   CompDiscipline.id != (d.id or 0)))
    if clash is not None:
        raise CommandError("comp_discipline_exists", 409, p.name)
    d.name, d.measure, d.decimals, d.better, d.team = p.name, p.measure, p.decimals, better, p.team
    d.allow_negative = negative
    d.unit = "" if p.measure in ("time", "place") else p.unit
    d.department_id, d.active, d.sort = p.department_id, p.active, p.sort
    if p.id is None:
        s.add(d)
    s.flush()
    return next(x for x in discipline_outs(s) if x.id == d.id)


@command("competition_discipline_delete", "Delete a discipline without entries (a used one is deactivated instead).",
         input=ById, output=Ok, method="DELETE", path="/competitions/disciplines/{id}", tag=TAG)
def competition_discipline_delete(ctx: Context, p: ById) -> Ok:
    s = _require(ctx)
    d = s.get(CompDiscipline, p.id)
    if d is None:
        raise NotFound()
    if core.count_used(s).get(d.id):
        raise CommandError("comp_discipline_used", 409)
    s.delete(d)
    return Ok()


# --- competitions ----------------------------------------------------------------------------------------------------

class EventQuery(In):
    season: int | None = Field(default=None, ge=1900, le=2200)  # the season that begins in this year (default now)
    department_id: int | None = None
    group_id: int | None = None
    q: Annotated[str, StringConstraints(max_length=100)] = ""


class EventList(Out):
    season: int
    season_name: str
    first: str
    last: str
    items: list[core.EventOut]


def season_bounds(s: Session, season: int | None) -> tuple[int, date, date, str]:
    start = load_settings(s).season_start
    year = season if season is not None else rules.season_of(today(), start)
    first, last, label = rules.season(year, start)
    return year, first, last, label


@command("competition_list", "Competitions of a season (the latest first), optionally of a department or group or "
         "by name or place.", input=EventQuery, output=EventList, method="GET", path="/competitions/events", tag=TAG)
def competition_list(ctx: Context, p: EventQuery) -> EventList:
    s = _require(ctx)
    year, first, last, label = season_bounds(s, p.season)
    query = select(CompEvent).where(CompEvent.start_date >= first.isoformat(), CompEvent.start_date <= last.isoformat())
    if p.department_id is not None:
        query = query.where(or_(CompEvent.department_id == p.department_id, CompEvent.group_id.in_(
            select(SportGroup.id).where(SportGroup.department_id == p.department_id))))
    if p.group_id is not None:
        query = query.where(CompEvent.group_id == p.group_id)
    for word in p.q.split():
        pattern = func.vh_fold(f"%{word.replace('%', '').replace('_', '')}%")
        query = query.where(or_(func.vh_fold(CompEvent.name).like(pattern),
                                func.vh_fold(CompEvent.place).like(pattern)))
    rows = list(s.scalars(query.order_by(CompEvent.start_date.desc(), CompEvent.id.desc()).limit(1000)))
    return EventList(season=year, season_name=label, first=first.isoformat(), last=last.isoformat(),
                     items=core.event_outs(s, rows))


class CalendarRef(Out):
    id: int
    title: str
    start_date: str
    status: str
    path: str | None


class EventFull(core.EventDetail):
    roster: list[core.PersonRef]  # the group's members on the first day (to add quickly)
    calendar: CalendarRef | None  # the linked date of the website (module homepage on)


def _calendar(s: Session, e: CompEvent) -> CalendarRef | None:
    if e.hp_event_id is None or not modules.enabled(s).get("homepage"):
        return None
    from ..homepage import paths
    from ..homepage.models import HpEvent

    hp = s.get(HpEvent, e.hp_event_id)
    if hp is None:
        return None
    return CalendarRef(id=hp.id, title=hp.title, start_date=hp.start_date, status=hp.status,
                       path=paths.Index(s).event_path(hp))


def full(s: Session, e: CompEvent, lang: str) -> EventFull:
    d = core.detail(s, e, lang)
    return EventFull(**d.model_dump(), roster=core.roster(s, e.group_id, e.start_date) if e.group_id else [],
                     calendar=_calendar(s, e))


@command("competition_get", "One competition with its result list (entries of members and teams, with personal "
         "bests and medals), its teams, the group's members that day and the linked date of the website.", input=ById,
         output=EventFull, method="GET", path="/competitions/events/{id}", tag=TAG)
def competition_get(ctx: Context, p: ById) -> EventFull:
    s = _require(ctx)
    return full(s, core.event_for(s, p.id), ctx.lang)


class EventIn(core.EventFields):
    id: int | None = None
    results_public: bool = False  # the website shows the results with the linked date (named by consent)


@command("competition_save", "Add or change a competition. When its first day moves, the age classes worked out from "
         "birth dates follow.", input=EventIn, output=EventFull, method="POST", path="/competitions/events", tag=TAG)
def competition_save(ctx: Context, p: EventIn) -> EventFull:
    s = _require(ctx)
    e = s.get(CompEvent, p.id) if p.id is not None else CompEvent(created_by=ctx.actor)
    if e is None:
        raise NotFound()
    core.apply_event(s, e, p)
    e.results_public = p.results_public
    return full(s, e, ctx.lang)


@command("competition_delete", "Delete a competition with its entries and teams (a linked date of the website "
         "stays).", input=ById, output=Ok, method="DELETE", path="/competitions/events/{id}", tag=TAG)
def competition_delete(ctx: Context, p: ById) -> Ok:
    s = _require(ctx)
    s.delete(core.event_for(s, p.id))
    return Ok()


# --- entries and teams -----------------------------------------------------------------------------------------------

class EntryIn(core.EntryFields):
    event_id: int
    id: int | None = None


@command("competition_entry_save", "Enter a member or a team for a competition, or change the entry: discipline, "
         "category, age class (worked out from the birth date unless given), state, place, result as typed, entry "
         "fee (informational), note.", input=EntryIn, output=EventFull, method="POST", path="/competitions/entries",
         tag=TAG)
def competition_entry_save(ctx: Context, p: EntryIn) -> EventFull:
    s = _require(ctx)
    e = core.event_for(s, p.event_id)
    entry = core.entry_for(s, e, p.id) if p.id is not None else None
    entry = core.save_entry(s, e, entry, p, ctx.actor, ctx.lang, group_only=False)
    ctx.audit_target = str(entry.id)
    return full(s, e, ctx.lang)


class EntryRef(In):
    event_id: int
    id: int


@command("competition_entry_delete", "Take an entry off a competition.", input=EntryRef, output=EventFull,
         method="POST", path="/competitions/entries/delete", tag=TAG)
def competition_entry_delete(ctx: Context, p: EntryRef) -> EventFull:
    s = _require(ctx)
    e = core.event_for(s, p.event_id)
    s.delete(core.entry_for(s, e, p.id))
    s.flush()
    return full(s, e, ctx.lang)


class TeamIn(core.TeamFields):
    event_id: int
    id: int | None = None


@command("competition_team_save", "Add or change a team of a competition: a group's participants of that day, "
         "people chosen one by one, or both.", input=TeamIn, output=EventFull, method="POST",
         path="/competitions/teams", tag=TAG)
def competition_team_save(ctx: Context, p: TeamIn) -> EventFull:
    s = _require(ctx)
    e = core.event_for(s, p.event_id)
    team = core.team_for(s, e, p.id) if p.id is not None else None
    team = core.save_team(s, e, team, p, group_only=False)
    ctx.audit_target = str(team.id)
    return full(s, e, ctx.lang)


@command("competition_team_delete", "Delete a team with its entries.", input=EntryRef, output=EventFull,
         method="POST", path="/competitions/teams/delete", tag=TAG)
def competition_team_delete(ctx: Context, p: EntryRef) -> EventFull:
    s = _require(ctx)
    e = core.event_for(s, p.event_id)
    s.delete(core.team_for(s, e, p.id))
    s.flush()
    return full(s, e, ctx.lang)


class PeopleQuery(In):
    event_id: int
    q: Annotated[str, StringConstraints(max_length=100)] = ""


class Person(Out):
    member_id: int
    name: str
    groups: list[str]


class People(Out):
    items: list[Person]


@command("competition_people", "Search as you type for members who may start at a competition: members of the club "
         "on its first day, not archived (name and their groups on that day).", input=PeopleQuery, output=People,
         method="GET", path="/competitions/people", tag=TAG)
def competition_people(ctx: Context, p: PeopleQuery) -> People:
    s = _require(ctx)
    e = core.event_for(s, p.event_id)
    words = [w for w in p.q.replace(",", " ").split() if w]
    if not words:
        return People(items=[])
    query = select(Member).where(member_current(e.start_date), Member.archived_on.is_(None))
    for w in words:
        pattern = func.vh_fold(f"%{w.replace('%', '').replace('_', '')}%")
        query = query.where(or_(func.vh_fold(Member.first_name).like(pattern),
                                func.vh_fold(Member.last_name).like(pattern), Member.member_no == w))
    hits = list(s.scalars(query.order_by(Member.last_name.collate("vh_fold"), Member.first_name.collate("vh_fold"))
                          .limit(20)))
    groups: dict[int, list[str]] = {}
    if hits:
        from ..members import group_current

        for mid, name in s.execute(select(MemberGroup.member_id, SportGroup.name).join(SportGroup).where(
                MemberGroup.member_id.in_([m.id for m in hits]), group_current(e.start_date))
                .order_by(SportGroup.name)):
            groups.setdefault(mid, []).append(name)
    return People(items=[Person(member_id=m.id, name=core.name_of(m), groups=groups.get(m.id, [])) for m in hits])


# --- the website's calendar ------------------------------------------------------------------------------------------

class CalendarIn(In):
    id: int
    hp_event_id: int | None = None  # link this date
    create: bool = False  # or make a date from the competition (a draft), or link the one that is already there
    unlink: bool = False  # takes "results on the website" back too
    anyway: bool = False  # create although dates overlap the competition's days, or link a date far from them


FAR_DAYS = 7  # a date further from the competition's days is linked only when confirmed


class CalendarChoice(Out):
    id: int
    title: str
    start_date: str
    status: str
    taken: bool  # linked to another competition


class CalendarChoices(Out):
    items: list[CalendarChoice]


def _homepage(ctx: Context) -> None:
    if not modules.enabled(ctx.session).get("homepage"):
        raise CommandError("module_off", 409, "homepage")


@command("competition_calendar_choices", "Dates of the website's calendar around a competition's days, to link one "
         "(module website on).", input=ById, output=CalendarChoices, method="GET",
         path="/competitions/events/{id}/calendar", tag=TAG)
def competition_calendar_choices(ctx: Context, p: ById) -> CalendarChoices:
    s = _require(ctx)
    e = core.event_for(s, p.id)
    _homepage(ctx)
    from datetime import timedelta

    from ..homepage.models import HpEvent

    first = date.fromisoformat(e.start_date) - timedelta(days=7)
    last = date.fromisoformat(core.last_day(e)) + timedelta(days=7)
    taken = set(s.scalars(select(CompEvent.hp_event_id).where(CompEvent.hp_event_id.is_not(None),
                                                              CompEvent.id != e.id)))
    rows = s.scalars(select(HpEvent).where(HpEvent.start_date <= last.isoformat(), func.coalesce(
        HpEvent.end_date, HpEvent.start_date) >= first.isoformat()).order_by(HpEvent.start_date, HpEvent.id)
        .limit(100))
    return CalendarChoices(items=[CalendarChoice(id=h.id, title=h.title, start_date=h.start_date, status=h.status,
                                                 taken=h.id in taken) for h in rows])


@command("competition_calendar", "Link a competition to a date of the website's calendar, make one from it (a draft "
         "for the website's editors; a date with the same title on the same day is linked instead), or unlink it. "
         "One date belongs to one competition.", input=CalendarIn, output=EventFull, method="POST",
         path="/competitions/events/{id}/calendar", tag=TAG)
def competition_calendar(ctx: Context, p: CalendarIn) -> EventFull:
    s = _require(ctx)
    e = core.event_for(s, p.id)
    if p.unlink:
        e.hp_event_id = None
        e.results_public = False  # a date linked later shows nothing until ticked again (review, finding 10)
        s.flush()
        return full(s, e, ctx.lang)
    _homepage(ctx)
    from ..homepage import content
    from ..homepage.content import EventFields as HpEventFields
    from ..homepage.models import HpEvent

    if p.hp_event_id is not None:
        target = s.get(HpEvent, p.hp_event_id)
        if target is None:
            raise NotFound()
        first, last = date.fromisoformat(e.start_date), date.fromisoformat(core.last_day(e))
        t_first = date.fromisoformat(target.start_date)
        t_last = date.fromisoformat(target.end_date or target.start_date)
        gap = max((t_first - last).days, (first - t_last).days, 0)
        if gap > FAR_DAYS and not p.anyway:  # a date of another weekend is most likely the wrong one
            raise CommandError("comp_calendar_far", 409, gap)
    elif p.create:
        if e.hp_event_id is not None and s.get(HpEvent, e.hp_event_id) is not None:
            raise CommandError("comp_calendar_linked", 409)
        target = s.scalar(select(HpEvent).where(HpEvent.start_date == e.start_date,
                                                func.vh_fold(HpEvent.title) == func.vh_fold(e.name)).limit(1))
        if target is None and not p.anyway:
            # dates on the same days may be this competition under another title: offer them before making one
            overlap = s.scalar(select(HpEvent.id).where(
                HpEvent.start_date <= core.last_day(e),
                func.coalesce(HpEvent.end_date, HpEvent.start_date) >= e.start_date).limit(1))
            if overlap is not None:
                raise CommandError("comp_calendar_overlap", 409)
        if target is None:
            target = HpEvent(author=ctx.actor, slug="", code="")
            content.apply_event(s, target, HpEventFields(
                title=e.name[:200], start_date=date.fromisoformat(e.start_date),
                end_date=date.fromisoformat(e.end_date) if e.end_date else None, place=e.place,
                department_id=e.department_id))
            s.flush()
    else:
        raise CommandError("invalid_input", 422, "hp_event_id")
    other = s.scalar(select(CompEvent.id).where(CompEvent.hp_event_id == target.id, CompEvent.id != e.id))
    if other is not None:
        raise CommandError("comp_calendar_taken", 409)
    e.hp_event_id = target.id
    s.flush()
    return full(s, e, ctx.lang)


class SeasonsOut(Out):
    seasons: list[int]  # seasons with competitions, the latest first, and the current one
    current: int
    season_start: int


@command("competition_seasons", "The seasons that have competitions (for choosing one).", input=Empty,
         output=SeasonsOut, method="GET", path="/competitions/seasons", tag=TAG)
def competition_seasons(ctx: Context, _: Empty) -> SeasonsOut:
    s = _require(ctx)
    start = load_settings(s).season_start
    current = rules.season_of(today(), start)
    found = {rules.season_of(date.fromisoformat(d), start) for d in s.scalars(select(CompEvent.start_date))}
    return SeasonsOut(seasons=sorted(found | {current}, reverse=True), current=current, season_start=start)

