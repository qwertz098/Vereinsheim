"""The Sports Badge in the administration (right "badges": board and membership role): who stands where this year,
entering results, swimming and badges given, how many badges per year, and the module's setting."""

from sqlalchemy import func, or_, select

from .. import settings as club_settings
from ..archive import check_not_archived
from ..commands import CommandError, Context, NotFound, command
from ..dates import today
from ..members import group_current, member_current
from ..models import Member, MemberGroup
from ..schemas import ById, Empty, In, Out
from . import core, rules
from .models import BdgAward, BdgResult, BdgSwim

TAG = core.TAG


class SettingsOut(Out):
    coach_entries: bool


class SettingsUpdate(In):
    coach_entries: bool | None = None


@command("badge_settings", "Settings of the Sports Badge: whether coaches enter results for their groups.",
         input=Empty, output=SettingsOut, method="GET", path="/badges/settings", tag=TAG)
def badge_settings(ctx: Context, _: Empty) -> SettingsOut:
    return SettingsOut(**core.load_settings(core.require(ctx)).model_dump())


@command("badge_settings_update", "Change the settings of the Sports Badge.", input=SettingsUpdate,
         output=SettingsOut, method="PATCH", path="/badges/settings", tag=TAG)
def badge_settings_update(ctx: Context, p: SettingsUpdate) -> SettingsOut:
    s = core.require(ctx)
    club_settings.store(s, core.MODULE, core.load_settings(s).model_copy(update=p.model_dump(exclude_none=True)))
    return SettingsOut(**core.load_settings(s).model_dump())


class OverviewIn(In):
    year: core.Year | None = None
    group_id: int | None = None


class YearCount(Out):
    year: int
    bronze: int
    silver: int
    gold: int


class Overview(Out):
    year: int
    items: list[core.Standing]
    counts: list[YearCount]  # badges given per year, the newest first
    suggestions: list[core.Suggestion]


@command("badges", "The Sports Badge in a year (default: this one): everybody with a result or badge in it, or all "
         "members of a group, with points per area, what is missing and the swimming; and the badges given per year.",
         input=OverviewIn, output=Overview, method="GET", path="/badges", tag=TAG)
def badges(ctx: Context, p: OverviewIn) -> Overview:
    s = core.require(ctx)
    year, day = p.year or today().year, today().isoformat()
    query = select(Member).where(Member.archived_on.is_(None))
    if p.group_id is not None:
        query = query.where(member_current(day), Member.id.in_(
            select(MemberGroup.member_id).where(MemberGroup.group_id == p.group_id, group_current(day))))
    else:
        query = query.where(or_(
            Member.id.in_(select(BdgResult.member_id).where(BdgResult.day.between(f"{year}-01-01", f"{year}-12-31"))),
            Member.id.in_(select(BdgSwim.member_id).where(BdgSwim.day.between(f"{year}-01-01", f"{year}-12-31"))),
            Member.id.in_(select(BdgAward.member_id).where(BdgAward.year == year))))
    people = s.scalars(query.order_by(Member.last_name.collate("vh_fold"), Member.first_name.collate("vh_fold"),
                                      Member.id))
    found: dict[int, dict[str, int]] = {}
    for y, level, n in s.execute(select(BdgAward.year, BdgAward.level, func.count())
                                 .group_by(BdgAward.year, BdgAward.level)):
        found.setdefault(y, {})[level] = n
    return Overview(year=year, items=core.standings(s, people, year), suggestions=core.suggestions(s, ctx.lang),
                    counts=[YearCount(year=y, bronze=c.get("bronze", 0), silver=c.get("silver", 0),
                                      gold=c.get("gold", 0)) for y, c in sorted(found.items(), reverse=True)])


class PersonIn(In):
    member_id: int
    year: core.Year | None = None


@command("badge_person", "How a member stands with the Sports Badge in a year (default: this one).", input=PersonIn,
         output=core.Standing, method="GET", path="/badges/people/{member_id}", tag=TAG)
def badge_person(ctx: Context, p: PersonIn) -> core.Standing:
    s = core.require(ctx)
    m = core.member_or_404(s, p.member_id)
    check_not_archived(m)  # hidden here, like in the list
    return core.standing(s, m, p.year or today().year)


@command("badge_result_save", "Enter a result for the Sports Badge, or change one: area, discipline, what was "
         "achieved and the points of the official table (1 bronze, 2 silver, 3 gold, 0 not enough yet).",
         input=core.ResultIn, output=core.Standing, method="POST", path="/badges/results", tag=TAG)
def badge_result_save(ctx: Context, p: core.ResultIn) -> core.Standing:
    s = core.require(ctx)
    m = core.member_or_404(s, p.member_id)
    core.save_result(ctx, m, p)
    return core.standing(s, m, p.day.year)


@command("badge_result_delete", "Delete a result entered by mistake.", input=ById, output=core.Standing,
         method="DELETE", path="/badges/results/{id}", tag=TAG)
def badge_result_delete(ctx: Context, p: ById) -> core.Standing:
    s = core.require(ctx)
    row = s.get(BdgResult, p.id)
    if row is None:
        raise NotFound()
    m, year = core.member_or_404(s, row.member_id), int(row.day[:4])
    check_not_archived(m)
    s.delete(row)
    s.flush()
    return core.standing(s, m, year)


@command("badge_swim_save", "Enter a proof of swimming (day and how it was shown).", input=core.SwimIn,
         output=core.Standing, method="POST", path="/badges/swims", tag=TAG)
def badge_swim_save(ctx: Context, p: core.SwimIn) -> core.Standing:
    s = core.require(ctx)
    m = core.member_or_404(s, p.member_id)
    core.save_swim(ctx, m, p)
    return core.standing(s, m, p.day.year)


@command("badge_swim_delete", "Delete a proof of swimming entered by mistake.", input=ById, output=core.Standing,
         method="DELETE", path="/badges/swims/{id}", tag=TAG)
def badge_swim_delete(ctx: Context, p: ById) -> core.Standing:
    s = core.require(ctx)
    row = s.get(BdgSwim, p.id)
    if row is None:
        raise NotFound()
    m, year = core.member_or_404(s, row.member_id), int(row.day[:4])
    check_not_archived(m)
    s.delete(row)
    s.flush()
    return core.standing(s, m, year)


class AwardIn(In):
    member_id: int
    year: core.Year
    level: rules.Level


@command("badge_award_save", "Note the badge a member was given for a year (also for earlier years, or gained "
         "elsewhere); one per year, saving again changes it.", input=AwardIn, output=core.Standing, method="PUT",
         path="/badges/awards", tag=TAG)
def badge_award_save(ctx: Context, p: AwardIn) -> core.Standing:
    s = core.require(ctx)
    m = core.member_or_404(s, p.member_id)
    check_not_archived(m)
    if p.year > today().year:
        raise CommandError("bdg_year_future", 400)
    age = rules.age_in(m.birth_date, p.year)
    if age is not None and age < rules.MIN_AGE:
        raise CommandError("bdg_too_young", 400, rules.MIN_AGE)
    row = s.scalar(select(BdgAward).where(BdgAward.member_id == m.id, BdgAward.year == p.year))
    if row is None:
        row = BdgAward(member_id=m.id, year=p.year, level=p.level, created_by=ctx.actor)
        s.add(row)
    row.level = p.level
    s.flush()
    return core.standing(s, m, p.year)


@command("badge_award_delete", "Delete a badge noted by mistake.", input=ById, output=core.Standing, method="DELETE",
         path="/badges/awards/{id}", tag=TAG)
def badge_award_delete(ctx: Context, p: ById) -> core.Standing:
    s = core.require(ctx)
    row = s.get(BdgAward, p.id)
    if row is None:
        raise NotFound()
    m, year = core.member_or_404(s, row.member_id), row.year
    check_not_archived(m)
    s.delete(row)
    s.flush()
    return core.standing(s, m, year)
