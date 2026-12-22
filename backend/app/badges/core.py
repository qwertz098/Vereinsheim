"""How a person stands with the Sports Badge in a year, shared by the administration, the coach's link and the
members' area. The club enters points it read from the official tables; nothing here replaces the examiner."""

from collections.abc import Iterable
from datetime import date
from typing import Annotated

from pydantic import BaseModel, Field, StringConstraints
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .. import modules
from .. import settings as club_settings
from ..archive import check_not_archived
from ..commands import CommandError, Context, NotFound
from ..dates import today
from ..members import member_current
from ..models import Member
from ..schemas import In, Name, Out
from . import rules
from .messages import DISCIPLINES
from .models import BdgAward, BdgResult, BdgSwim

MODULE = TAG = "badges"
Text = Annotated[str, StringConstraints(max_length=60)]
Year = Annotated[int, Field(ge=1950, le=2200)]


class BadgeSettings(BaseModel):
    coach_entries: bool = True  # coaches enter results and swimming for their groups through their link


def load_settings(s: Session) -> BadgeSettings:
    return club_settings.load(s, MODULE, BadgeSettings)


def require(ctx: Context) -> Session:
    modules.require(ctx, MODULE)
    return ctx.session


# --- how somebody stands ---------------------------------------------------------------------------------------------

class ResultOut(Out):
    id: int
    day: date
    discipline: str
    result: str
    points: int


class AreaOut(Out):
    area: str
    points: int | None  # what counts: the best try (None: nothing entered)
    results: list[ResultOut]  # the best first


class SwimOut(Out):
    id: int
    day: date
    how: str
    until: int  # the last year it counts in


class AwardOut(Out):
    id: int
    year: int
    level: str


class Standing(Out):
    member_id: int
    name: str
    year: int
    age: int | None  # reached in that year (None: no birth date)
    possible: bool  # old enough in that year
    areas: list[AreaOut]
    total: int
    level: str | None  # what the points are enough for
    next_level: str | None
    next_points: int  # missing for the next level (without a badge yet: areas without a point)
    swim: rules.Swim
    swim_until: int | None
    swims: list[SwimOut]  # the newest first
    ready: bool  # points and swimming are enough
    award: str | None  # given in that year
    awards: list[AwardOut]  # every year, the newest first
    years: list[int]  # with results or a badge, the newest first


def standings(s: Session, members: Iterable[Member], year: int) -> list[Standing]:
    people = list(members)
    ids = [m.id for m in people]
    results: dict[int, list[BdgResult]] = {i: [] for i in ids}
    years: dict[int, set[int]] = {i: set() for i in ids}
    for r in s.scalars(select(BdgResult).where(BdgResult.member_id.in_(ids))
                       .order_by(BdgResult.points.desc(), BdgResult.day.desc(), BdgResult.id.desc())):
        years[r.member_id].add(int(r.day[:4]))
        if int(r.day[:4]) == year:
            results[r.member_id].append(r)
    swims: dict[int, list[BdgSwim]] = {i: [] for i in ids}
    for w in s.scalars(select(BdgSwim).where(BdgSwim.member_id.in_(ids)).order_by(BdgSwim.day.desc())):
        swims[w.member_id].append(w)
    awards: dict[int, list[BdgAward]] = {i: [] for i in ids}
    for a in s.scalars(select(BdgAward).where(BdgAward.member_id.in_(ids)).order_by(BdgAward.year.desc())):
        awards[a.member_id].append(a)
        years[a.member_id].add(a.year)
    out = []
    for m in people:
        points = rules.best((r.area, r.points) for r in results[m.id])
        level, step = rules.level(points), rules.next_step(points)
        swim, until = rules.swim_state([w.day for w in swims[m.id]], m.birth_date, year,
                                       any(a.year < year for a in awards[m.id]))
        age = rules.age_in(m.birth_date, year)
        out.append(Standing(
            member_id=m.id, name=f"{m.first_name} {m.last_name}", year=year, age=age,
            possible=age is None or age >= rules.MIN_AGE,
            areas=[AreaOut(area=a, points=points[a], results=[
                ResultOut(id=r.id, day=date.fromisoformat(r.day), discipline=r.discipline, result=r.result,
                          points=r.points) for r in results[m.id] if r.area == a]) for a in rules.AREAS],
            total=sum(p or 0 for p in points.values()), level=level, next_level=step[0] if step else None,
            next_points=step[1] if step else 0, swim=swim, swim_until=until,
            swims=[SwimOut(id=w.id, day=date.fromisoformat(w.day), how=w.how,
                           until=rules.swim_until(w.day, m.birth_date)) for w in swims[m.id]],
            ready=level is not None and swim == "valid",
            award=next((a.level for a in awards[m.id] if a.year == year), None),
            awards=[AwardOut(id=a.id, year=a.year, level=a.level) for a in awards[m.id]],
            years=sorted(years[m.id], reverse=True)))
    return out


def standing(s: Session, m: Member, year: int) -> Standing:
    return standings(s, [m], year)[0]


def member_or_404(s: Session, member_id: int) -> Member:
    m = s.get(Member, member_id)
    if m is None:
        raise NotFound()
    return m


class Suggestion(Out):
    area: str
    names: list[str]


def suggestions(s: Session, lang: str) -> list[Suggestion]:
    """For the discipline field: the official ones, then what the club wrote itself."""
    own = s.execute(select(BdgResult.area, BdgResult.discipline).group_by(BdgResult.area, BdgResult.discipline)
                    .order_by(func.count().desc()).limit(200)).all()
    return [Suggestion(area=a, names=list(dict.fromkeys(
        [d.get(lang, d["en"]) for d in DISCIPLINES[a]] + [name for area, name in own if area == a])))
        for a in rules.AREAS]


# --- entering ---------------------------------------------------------------------------------------------------------

class ResultIn(In):
    id: int | None = None
    member_id: int
    day: date
    area: rules.Area
    discipline: Name
    result: Text = ""
    points: int = Field(ge=0, le=3)


class SwimIn(In):
    member_id: int
    day: date
    how: Annotated[str, StringConstraints(max_length=120)] = ""


def check_entry(s: Session, m: Member, day: date) -> None:
    """A result or a proof of swimming of this member on this day can be entered."""
    check_not_archived(m)
    if day > today():
        raise CommandError("bdg_day_future", 400)
    age = rules.age_in(m.birth_date, day.year)
    if age is not None and age < rules.MIN_AGE:
        raise CommandError("bdg_too_young", 400, rules.MIN_AGE)
    if s.scalar(select(Member.id).where(Member.id == m.id, member_current(today().isoformat()))) is None \
            and s.scalar(select(Member.id).where(Member.id == m.id, member_current(day.isoformat()))) is None:
        raise CommandError("bdg_not_member", 400)


def save_result(ctx: Context, m: Member, p: ResultIn) -> None:
    s = ctx.session
    check_entry(s, m, p.day)
    row = BdgResult(member_id=m.id, created_by=ctx.actor)
    if p.id is not None:
        found = s.get(BdgResult, p.id)
        if found is None or found.member_id != m.id:
            raise NotFound()
        row = found
    row.day, row.area, row.discipline = p.day.isoformat(), p.area, p.discipline
    row.result, row.points = p.result, p.points
    s.add(row)
    s.flush()


def save_swim(ctx: Context, m: Member, p: SwimIn) -> None:
    """The same day again only changes how it was shown (nobody needs two proofs of one day)."""
    s = ctx.session
    check_entry(s, m, p.day)
    row = s.scalar(select(BdgSwim).where(BdgSwim.member_id == m.id, BdgSwim.day == p.day.isoformat()))
    if row is None:
        row = BdgSwim(member_id=m.id, day=p.day.isoformat(), created_by=ctx.actor)
        s.add(row)
    row.how = p.how
    s.flush()
