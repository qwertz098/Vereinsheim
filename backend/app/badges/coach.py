"""The Sports Badge on the coach's link: results and swimming of the people in the groups led today, for this and the
last calendar year. Badges given are the club's to note."""

from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import coachlinks
from ..coachlinks import CoachIn
from ..commands import CommandError, Context, NotFound, command
from ..dates import today
from ..members import group_current, member_current
from ..models import Member, MemberGroup
from ..schemas import Out
from . import core
from .models import BdgResult, BdgSwim

TAG = core.TAG


def _coach(ctx: Context, p: CoachIn) -> tuple[Session, coachlinks.Coach]:
    s = core.require(ctx)
    coach = coachlinks.resolve(ctx, p.token, p.pin)
    if not coach.badge_groups:
        raise CommandError("link_invalid", 404)
    return s, coach


def _member(s: Session, coach: coachlinks.Coach, member_id: int) -> Member:
    day = today().isoformat()
    m = s.scalar(select(Member).where(
        Member.id == member_id, member_current(day), Member.archived_on.is_(None), Member.id.in_(
            select(MemberGroup.member_id).where(MemberGroup.group_id.in_(list(coach.badge_groups)),
                                                group_current(day)))))
    if m is None:
        raise CommandError("bdg_not_own_group", 403)
    return m


def _check_year(year: int) -> int:
    if not today().year - 1 <= year <= today().year:
        raise CommandError("bdg_day_link", 400)
    return year


class CoachBadgesIn(CoachIn):
    group_id: int
    year: core.Year | None = None


class CoachBadges(Out):
    year: int
    today: date
    items: list[core.Standing]
    suggestions: list[core.Suggestion]


@command("coach_badges", "The people of a group the coach leads today with their Sports Badge in this or the last "
         "year: points per area, what is missing, the swimming.", input=CoachBadgesIn, output=CoachBadges,
         method="POST", path="/public/coach/badges", access="link", tag=TAG, write=False, audit=True)
def coach_badges(ctx: Context, p: CoachBadgesIn) -> CoachBadges:
    s, coach = _coach(ctx, p)
    if p.group_id not in coach.badge_groups:
        raise CommandError("bdg_not_own_group", 403)
    year, day = _check_year(p.year or today().year), today().isoformat()
    people = s.scalars(select(Member).where(member_current(day), Member.archived_on.is_(None), Member.id.in_(
        select(MemberGroup.member_id).where(MemberGroup.group_id == p.group_id, group_current(day))))
        .order_by(Member.last_name.collate("vh_fold"), Member.first_name.collate("vh_fold"), Member.id))
    return CoachBadges(year=year, today=today(), items=core.standings(s, people, year),
                       suggestions=core.suggestions(s, ctx.lang))


class CoachResultIn(CoachIn, core.ResultIn):
    pass


@command("coach_badge_result", "Enter or change a result for the Sports Badge of somebody in the own groups.",
         input=CoachResultIn, output=core.Standing, method="POST", path="/public/coach/badges/result", access="link",
         tag=TAG)
def coach_badge_result(ctx: Context, p: CoachResultIn) -> core.Standing:
    s, coach = _coach(ctx, p)
    m = _member(s, coach, p.member_id)
    _check_year(p.day.year)
    if p.id is not None:
        _own(s, coach, BdgResult, p.id)
    core.save_result(ctx, m, p)
    return core.standing(s, m, p.day.year)


class CoachSwimIn(CoachIn, core.SwimIn):
    pass


@command("coach_badge_swim", "Enter a proof of swimming of somebody in the own groups.", input=CoachSwimIn,
         output=core.Standing, method="POST", path="/public/coach/badges/swim", access="link", tag=TAG)
def coach_badge_swim(ctx: Context, p: CoachSwimIn) -> core.Standing:
    s, coach = _coach(ctx, p)
    m = _member(s, coach, p.member_id)
    _check_year(p.day.year)
    core.save_swim(ctx, m, p)
    return core.standing(s, m, p.day.year)


def _own[T: (BdgResult, BdgSwim)](s: Session, coach: coachlinks.Coach, model: type[T], row_id: int) -> tuple[T, Member]:
    """An entry of somebody in the own groups, from this or the last year."""
    row = s.get(model, row_id)
    if row is None:
        raise NotFound()
    m = _member(s, coach, row.member_id)
    _check_year(int(row.day[:4]))
    return row, m


class CoachEntryId(CoachIn):
    id: int


@command("coach_badge_result_delete", "Delete a result of somebody in the own groups, entered by mistake.",
         input=CoachEntryId, output=core.Standing, method="POST", path="/public/coach/badges/result/delete",
         access="link", tag=TAG)
def coach_badge_result_delete(ctx: Context, p: CoachEntryId) -> core.Standing:
    s, coach = _coach(ctx, p)
    row, m = _own(s, coach, BdgResult, p.id)
    s.delete(row)
    s.flush()
    return core.standing(s, m, int(row.day[:4]))


@command("coach_badge_swim_delete", "Delete a proof of swimming of somebody in the own groups, entered by mistake.",
         input=CoachEntryId, output=core.Standing, method="POST", path="/public/coach/badges/swim/delete",
         access="link", tag=TAG)
def coach_badge_swim_delete(ctx: Context, p: CoachEntryId) -> core.Standing:
    s, coach = _coach(ctx, p)
    row, m = _own(s, coach, BdgSwim, p.id)
    s.delete(row)
    s.flush()
    return core.standing(s, m, int(row.day[:4]))
