"""The competitions part of the coach's link (app/coachlinks.py): competitions of the groups the member leads today,
entering who starts and their results, teams, and statistics of the own groups (decisions 2026-12-21).

Scope as in the attendance lists: the groups the coach leads today; who may be entered are the members of the
competition's group on its first day (`group_current`). Coaches see names, age classes and results, never birth
dates or contact data, nor entry fees and the board's notes (review of competitions, finding 1: coaches neither send
nor get them, and their saves keep what is stored). They may change entries until `coach_days` after the
competition's last day (settings) and add competitions for their groups if the club allows it; the days of a
competition stay once its first day has passed; a department only of their groups. Publishing results on the website
and linking the calendar stay with the board and the membership role.
"""

from datetime import date, timedelta

from pydantic import Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import coachlinks, modules
from ..coachlinks import CoachIn
from ..commands import CommandError, Context, command
from ..dates import today
from ..schemas import Out
from . import core, evaluations, rules
from .admin import DisciplineOut, discipline_outs
from .models import CompEvent
from .settings import CompetitionSettings
from .settings import load as load_settings

TAG = "competitions"
LOOK_BACK_DAYS = 400  # the list shows the competitions of about the last season and all ahead


def _coach(ctx: Context, p: CoachIn) -> coachlinks.Coach:
    modules.require(ctx, "competitions")
    coach = coachlinks.resolve(ctx, p.token, p.pin)
    if not coach.competition_groups:
        raise CommandError("module_off", 409, "competitions")
    if not load_settings(ctx.session).coach_entries:
        raise CommandError("comp_coach_off", 403)
    return coach


def editable(e: CompEvent, cfg: CompetitionSettings) -> bool:
    return date.fromisoformat(core.last_day(e)) + timedelta(days=cfg.coach_days) >= today()


def _own_event(s: Session, coach: coachlinks.Coach, event_id: int, *, change: bool) -> CompEvent:
    e = core.event_for(s, event_id)
    if e.group_id not in coach.competition_groups:
        raise CommandError("comp_not_own_group", 403)
    if change and not editable(e, load_settings(s)):
        raise CommandError("comp_coach_too_old", 403, load_settings(s).coach_days)
    return e


class CoachEvent(core.EventBase):
    editable: bool


class CoachEvents(Out):
    items: list[CoachEvent]
    may_add: bool  # the club lets coaches add competitions
    kinds: list[str]
    levels: list[str]
    days: int  # entries can be changed this many days after a competition


@command("coach_competitions", "The competitions of the coach's groups (about the last season and everything ahead), "
         "the latest first.", input=CoachIn, output=CoachEvents, method="POST", path="/public/coach/competitions",
         access="link", tag=TAG, write=False, audit=True)
def coach_competitions(ctx: Context, p: CoachIn) -> CoachEvents:
    s = ctx.session
    coach = _coach(ctx, p)
    cfg = load_settings(s)
    since = (today() - timedelta(days=LOOK_BACK_DAYS)).isoformat()
    rows = list(s.scalars(select(CompEvent).where(CompEvent.group_id.in_(list(coach.competition_groups)),
                                                CompEvent.start_date >= since)
                          .order_by(CompEvent.start_date.desc(), CompEvent.id.desc())))
    return CoachEvents(items=[CoachEvent(**o.model_dump(), editable=editable(e, cfg))
                              for o, e in zip(core.event_outs(s, rows), rows, strict=True)],
                       may_add=cfg.coach_events, kinds=cfg.kinds, levels=cfg.levels, days=cfg.coach_days)


class CoachEventIn(CoachIn):
    event_id: int


class CoachEventDetail(core.CoachDetail):
    editable: bool
    roster: list[core.PersonRef]  # the group's members on the first day
    disciplines: list[DisciplineOut]  # active ones


def _detail(s: Session, e: CompEvent, lang: str) -> CoachEventDetail:
    d = core.detail(s, e, lang)
    return CoachEventDetail(**d.model_dump(), editable=editable(e, load_settings(s)),
                            roster=core.roster(s, e.group_id, e.start_date) if e.group_id else [],
                            disciplines=discipline_outs(s, active_only=True))


@command("coach_competition", "One competition of the coach's groups with its result list, teams, the group's "
         "members that day and the disciplines.", input=CoachEventIn, output=CoachEventDetail, method="POST",
         path="/public/coach/competition", access="link", tag=TAG, write=False, audit=True)
def coach_competition(ctx: Context, p: CoachEventIn) -> CoachEventDetail:
    s = ctx.session
    coach = _coach(ctx, p)
    return _detail(s, _own_event(s, coach, p.event_id, change=False), ctx.lang)


class CoachEventSave(CoachIn, core.EventInBase):
    event_id: int | None = None


@command("coach_competition_save", "Add a competition for one of the coach's groups (if the club allows it) or change "
         "one (until the days after it run out).", input=CoachEventSave, output=CoachEventDetail, method="POST",
         path="/public/coach/competition/save", access="link", tag=TAG)
def coach_competition_save(ctx: Context, p: CoachEventSave) -> CoachEventDetail:
    s = ctx.session
    coach = _coach(ctx, p)
    if p.group_id not in coach.competition_groups:
        raise CommandError("comp_not_own_group", 403)
    days = load_settings(s).coach_days
    if p.department_id is not None and p.department_id not in _own_departments(s, coach):
        raise CommandError("comp_not_own_group", 403)
    if p.event_id is None:
        if not load_settings(s).coach_events:
            raise CommandError("comp_coach_no_events", 403)
        if (p.end_date or p.start_date) + timedelta(days=days) < today():  # the last day counts, as for changes
            raise CommandError("comp_coach_too_old", 403, days)
        e = CompEvent(created_by=ctx.actor)
    else:
        e = _own_event(s, coach, p.event_id, change=True)
        begun = date.fromisoformat(e.start_date) < today()
        if begun and (p.start_date.isoformat(), (p.end_date or p.start_date).isoformat()) != (e.start_date,
                                                                                             core.last_day(e)):
            raise CommandError("comp_coach_dates_fixed", 403)  # results were held on those days
        if p.department_id is None:
            p = p.model_copy(update={"department_id": e.department_id if p.group_id == e.group_id else None})
    core.apply_event(s, e, p)
    ctx.audit_target = str(e.id)
    return _detail(s, e, ctx.lang)


def _own_departments(s: Session, coach: coachlinks.Coach) -> set[int]:
    from ..models import SportGroup

    return {d for d in s.scalars(select(SportGroup.department_id).where(
        SportGroup.id.in_(list(coach.competition_groups)))) if d is not None}


class CoachEntryIn(CoachIn, core.EntryInBase):
    event_id: int
    id: int | None = None


@command("coach_competition_entry_save", "Enter a member of the competition's group (or a team) or change the entry: "
         "discipline, state, place, result.", input=CoachEntryIn, output=CoachEventDetail, method="POST",
         path="/public/coach/competition/entry", access="link", tag=TAG)
def coach_competition_entry_save(ctx: Context, p: CoachEntryIn) -> CoachEventDetail:
    s = ctx.session
    coach = _coach(ctx, p)
    e = _own_event(s, coach, p.event_id, change=True)
    entry = core.entry_for(s, e, p.id) if p.id is not None else None
    entry = core.save_entry(s, e, entry, p, ctx.actor, ctx.lang, group_only=True)
    ctx.audit_target = str(entry.id)
    return _detail(s, e, ctx.lang)


class CoachRefIn(CoachIn):
    event_id: int
    id: int


@command("coach_competition_entry_delete", "Take an entry off a competition of the coach's groups.", input=CoachRefIn,
         output=CoachEventDetail, method="POST", path="/public/coach/competition/entry/delete", access="link",
         tag=TAG)
def coach_competition_entry_delete(ctx: Context, p: CoachRefIn) -> CoachEventDetail:
    s = ctx.session
    coach = _coach(ctx, p)
    e = _own_event(s, coach, p.event_id, change=True)
    s.delete(core.entry_for(s, e, p.id))
    s.flush()
    return _detail(s, e, ctx.lang)


class CoachTeamIn(CoachIn, core.TeamFields):
    event_id: int
    id: int | None = None


@command("coach_competition_team_save", "Add or change a team of members of the competition's group.",
         input=CoachTeamIn, output=CoachEventDetail, method="POST", path="/public/coach/competition/team",
         access="link", tag=TAG)
def coach_competition_team_save(ctx: Context, p: CoachTeamIn) -> CoachEventDetail:
    s = ctx.session
    coach = _coach(ctx, p)
    e = _own_event(s, coach, p.event_id, change=True)
    team = core.team_for(s, e, p.id) if p.id is not None else None
    team = core.save_team(s, e, team, p, group_only=True)
    ctx.audit_target = str(team.id)
    return _detail(s, e, ctx.lang)


@command("coach_competition_team_delete", "Delete a team (with its entries) of a competition of the coach's groups.",
         input=CoachRefIn, output=CoachEventDetail, method="POST", path="/public/coach/competition/team/delete",
         access="link", tag=TAG)
def coach_competition_team_delete(ctx: Context, p: CoachRefIn) -> CoachEventDetail:
    s = ctx.session
    coach = _coach(ctx, p)
    e = _own_event(s, coach, p.event_id, change=True)
    s.delete(core.team_for(s, e, p.id))
    s.flush()
    return _detail(s, e, ctx.lang)


class CoachStatsIn(CoachIn):
    season: int | None = Field(default=None, ge=1900, le=2200)


class GroupStats(Out):
    group_id: int
    name: str
    competitions: int
    starts: int
    medals: list[int]
    pbs: int
    ranking: list[evaluations.Ranked]  # today's members of the group


class CoachCompetitionStats(Out):
    season: int
    season_name: str
    season_start: int  # the month a season begins (names "2026/27" when not January)
    seasons: list[int]
    groups: list[GroupStats]


@command("coach_competition_statistics", "Competitions of the coach's groups in a season: starts, medals, personal "
         "bests and the ranking of the group's members of today.", input=CoachStatsIn,
         output=CoachCompetitionStats, method="POST", path="/public/coach/competition/statistics", access="link",
         tag=TAG, write=False, audit=True)
def coach_competition_statistics(ctx: Context, p: CoachStatsIn) -> CoachCompetitionStats:
    s = ctx.session
    coach = _coach(ctx, p)
    start = load_settings(s).season_start
    current = rules.season_of(today(), start)
    year = p.season if p.season is not None else current
    first, last, label = rules.season(year, start)
    day = today().isoformat()
    out = []
    for g in coachlinks.group_refs(s, coach.competition_groups):
        members = evaluations.group_members_today(s, [g.id], day)
        events, ranking, medals, starts, _, pbs = evaluations.evaluate(s, first, last, group_ids=[g.id],
                                                                       member_ids=members)
        out.append(GroupStats(group_id=g.id, name=g.name, competitions=len(events), starts=starts, medals=medals,
                              pbs=pbs, ranking=ranking))
    return CoachCompetitionStats(season=year, season_name=label, season_start=start,
                                 seasons=[current - i for i in range(3)], groups=out)
