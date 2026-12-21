"""Pure rules of the training plan (tested without a database): minutes of a plan, the week before, cycles inside
their season, and the statistics (minutes per category and tag, planned against done, feedback per month,
attendance with and without a plan, the correlation of rating and attendance).

Counting rules (decisions 2026-12-21):
- A plan counts once its day has come and its session was not cancelled ("held"). Planned minutes are the sum of its
  items. Done minutes count only for plans the coach reported (feedback given): an item's done minutes, or its planned
  minutes where the coach left them as planned.
- Minutes per category and tag follow the library as it is now; an exercise with several tags counts for each tag.
  Free items (no exercise) count as "other".
- Correlation: Pearson's r of the coach's rating and the number present, over reported plans of sessions with
  attendance entered; none below `MIN_PAIRS` pairs or when one side does not vary.
"""

import math
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import date, timedelta

MIN_PAIRS = 5
OTHER = ""  # category or tag of free items and exercises without one


@dataclass(frozen=True)
class Item:
    minutes: int
    done_minutes: int | None
    category: str = OTHER
    tags: tuple[str, ...] = ()
    phase: str = ""


@dataclass
class PlanFacts:
    """What the statistics need of one plan."""

    plan_id: int
    group_id: int
    day: date
    coach: int | None  # member id; None: nobody or a deleted person
    coach_forgotten: bool
    held: bool  # its day has come and the session was not cancelled
    reported: bool  # the coach gave feedback
    rating: int | None
    items: list[Item] = field(default_factory=list)
    present: int | None = None  # people present, if attendance was entered
    answers: int = 0  # participants' answers
    answer_sum: int = 0  # sum of their ratings


def planned(items: Iterable[Item]) -> int:
    return sum(i.minutes for i in items)


def done(items: Iterable[Item]) -> int:
    """Done minutes of a reported plan: what the coach changed, otherwise as planned."""
    return sum(i.minutes if i.done_minutes is None else i.done_minutes for i in items)


def week_before(day: date) -> date:
    """The same weekday one week earlier: a calendar step, so a change of summer time between them moves nothing."""
    return day - timedelta(days=7)


def inside(first: date, last: date, outer_first: date, outer_last: date) -> bool:
    return outer_first <= first and last <= outer_last


def overlaps(a_first: date, a_last: date, b_first: date, b_last: date) -> bool:
    return a_first <= b_last and b_first <= a_last


def pearson(pairs: list[tuple[float, float]]) -> float | None:
    """Pearson's correlation coefficient, rounded to two places; None with too few pairs or no variation."""
    if len(pairs) < MIN_PAIRS:
        return None
    n = len(pairs)
    mx = sum(x for x, _ in pairs) / n
    my = sum(y for _, y in pairs) / n
    sxy = sum((x - mx) * (y - my) for x, y in pairs)
    sxx = sum((x - mx) ** 2 for x, _ in pairs)
    syy = sum((y - my) ** 2 for _, y in pairs)
    if sxx == 0 or syy == 0:
        return None
    return round(sxy / math.sqrt(sxx * syy), 2)


def average(total: float, count: int) -> float | None:
    return round(total / count, 2) if count else None


@dataclass
class Minutes:
    planned: int = 0
    done: int = 0


@dataclass
class Month:
    plans: int = 0
    reported: int = 0
    planned: int = 0
    done: int = 0
    rating_sum: int = 0
    ratings: int = 0
    answer_sum: int = 0
    answers: int = 0


@dataclass
class Coach:
    plans: int = 0
    reported: int = 0
    planned: int = 0
    done: int = 0
    rating_sum: int = 0
    ratings: int = 0


@dataclass
class Summary:
    plans: int = 0  # held plans
    not_held: int = 0  # plans of cancelled sessions (or not yet held)
    reported: int = 0
    planned: int = 0  # minutes of held plans
    planned_reported: int = 0  # minutes planned in reported plans (to compare with done)
    done: int = 0
    by_category: dict[str, Minutes] = field(default_factory=dict)
    by_tag: dict[str, Minutes] = field(default_factory=dict)
    by_phase: dict[str, Minutes] = field(default_factory=dict)
    by_month: dict[str, Month] = field(default_factory=dict)
    by_coach: dict[tuple[int | None, bool], Coach] = field(default_factory=dict)


def summarise(plans: Iterable[PlanFacts]) -> Summary:
    out = Summary()
    for p in plans:
        if not p.held:
            out.not_held += 1
            continue
        out.plans += 1
        month = out.by_month.setdefault(p.day.strftime("%Y-%m"), Month())
        coach = out.by_coach.setdefault((p.coach, p.coach_forgotten), Coach())
        minutes = planned(p.items)
        out.planned += minutes
        month.plans += 1
        month.planned += minutes
        coach.plans += 1
        coach.planned += minutes
        if p.reported:
            did = done(p.items)
            out.reported += 1
            out.planned_reported += minutes
            out.done += did
            month.reported += 1
            month.done += did
            coach.reported += 1
            coach.done += did
            if p.rating is not None:
                month.rating_sum += p.rating
                month.ratings += 1
                coach.rating_sum += p.rating
                coach.ratings += 1
        month.answers += p.answers
        month.answer_sum += p.answer_sum
        for item in p.items:
            item_done = (item.minutes if item.done_minutes is None else item.done_minutes) if p.reported else 0
            for key, table in ((item.category, out.by_category), (item.phase, out.by_phase)):
                m = table.setdefault(key, Minutes())
                m.planned += item.minutes
                m.done += item_done
            for tag in item.tags or (OTHER,):
                m = out.by_tag.setdefault(tag, Minutes())
                m.planned += item.minutes
                m.done += item_done
    return out


@dataclass
class GroupAttendance:
    sessions: int = 0  # held sessions with attendance entered
    with_plan: int = 0
    present_with: int = 0
    present_without: int = 0
    pairs: list[tuple[float, float]] = field(default_factory=list)


def attendance(sessions: Iterable[tuple[int, int, int | None]],
               plans: Iterable[PlanFacts]) -> dict[int, GroupAttendance]:
    """Per group: held sessions with attendance (group, present, plan id or None) split by having a plan, and the
    pairs (rating, present) of reported plans."""
    out: dict[int, GroupAttendance] = {}
    by_id = {p.plan_id: p for p in plans}
    for group_id, present, plan_id in sessions:
        g = out.setdefault(group_id, GroupAttendance())
        g.sessions += 1
        if plan_id is not None:
            g.with_plan += 1
            g.present_with += present
            p = by_id.get(plan_id)
            if p is not None and p.reported and p.rating is not None:
                g.pairs.append((float(p.rating), float(present)))
        else:
            g.present_without += present
    return out
