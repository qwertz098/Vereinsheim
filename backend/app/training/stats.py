"""Statistics of the training plan (rules in `rules.py`): minutes per category, tag and phase, planned against done,
feedback of coaches and participants per month, attendance with and without a plan (while the attendance lists are
on) with the correlation of the coach's rating and the number present, and per coach."""

import json
from datetime import date, timedelta

from pydantic import Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .. import modules
from ..attendance import core as att
from ..commands import CommandError, Context, command
from ..dates import today
from ..db import fold
from ..models import Member, SportGroup
from ..schemas import In, Out
from . import core, rules
from .models import TrAnswer, TrExercise, TrItem, TrPlan
from .settings import load as load_settings

TAG = "training"
MAX_DAYS = 3 * 366


class MinutesRow(Out):
    key: str  # a category, tag or phase ("" for none)
    planned: int
    done: int


class MonthRow(Out):
    month: str
    plans: int
    reported: int
    planned: int
    done: int
    rating: float | None  # the coaches' average
    ratings: int
    participants: float | None  # the participants' average, of the plans with enough answers (`min_answers`)
    answers: int  # how many answers it is made of


class GroupRow(Out):
    group_id: int
    name: str
    plans: int
    sessions: int  # held sessions with attendance entered
    with_plan: int
    present_with_plan: float | None
    present_without_plan: float | None
    correlation: float | None  # coach's rating and number present
    pairs: int


class CoachRow(Out):
    member_id: int | None
    name: str
    plans: int
    reported: int
    planned: int
    done: int
    rating: float | None


class Statistics(Out):
    first: str
    last: str
    plans: int
    not_held: int
    reported: int
    planned: int
    planned_reported: int
    done: int
    attendance: bool  # the attendance lists are on: the group rows have attendance
    categories: list[MinutesRow]
    tags: list[MinutesRow]
    phases: list[MinutesRow]
    months: list[MonthRow]
    groups: list[GroupRow]
    coaches: list[CoachRow]


def facts(s: Session, group_ids: list[int], first: date, last: date,
          coach_member_id: int | None = None
          ) -> tuple[list[rules.PlanFacts], dict[str, att.SessionOut], dict[str, int]]:
    """What the rules need of the plans of these groups and days, the attendance sessions by key, and which plan
    each session has (session key -> plan id). Answers count only from the plans that show theirs (`min_answers`):
    one participant's rating is not told by the statistics either."""
    t = today()
    cfg = load_settings(s)
    plans = list(s.scalars(select(TrPlan).where(TrPlan.group_id.in_(group_ids), TrPlan.day >= first.isoformat(),
                                                TrPlan.day <= last.isoformat())))
    if coach_member_id is not None:
        plans = [p for p in plans if p.coach_member_id == coach_member_id]
    sessions = {x.key: x for x in att.sessions(s, group_ids, first, min(last, t))}
    by_slot = {(x.schedule_id, x.day): x for x in sessions.values() if x.schedule_id is not None}
    by_record = {x.session_id: x for x in sessions.values() if x.session_id is not None and x.schedule_id is None}
    items: dict[int, list[TrItem]] = {}
    for i in s.scalars(select(TrItem).where(TrItem.plan_id.in_([p.id for p in plans]))):
        items.setdefault(i.plan_id or 0, []).append(i)
    # each category and tag under its first spelling (case and accents do not count)
    spelling = {fold(c): c for c in cfg.categories}
    tag_spelling: dict[str, str] = {}
    exercises: dict[int, tuple[str, tuple[str, ...]]] = {}
    for eid, own, tags in s.execute(select(TrExercise.id, TrExercise.category, TrExercise.tags)
                                         .order_by(TrExercise.id)):
        exercises[eid] = (spelling.setdefault(fold(own), own),
                          tuple(dict.fromkeys(tag_spelling.setdefault(fold(t), t) for t in json.loads(tags))))
    answers = {pid: (int(n), int(total or 0)) for pid, n, total in s.execute(
        select(TrAnswer.plan_id, func.count(), func.sum(TrAnswer.rating))
        .where(TrAnswer.plan_id.in_([p.id for p in plans])).group_by(TrAnswer.plan_id)
        .having(func.count() >= cfg.min_answers)).all()}
    out = []
    planned_sessions: dict[str, int] = {}
    for p in plans:
        day = date.fromisoformat(p.day)
        session = by_slot.get((p.schedule_id, p.day)) if p.schedule_id is not None else by_record.get(p.session_id or 0)
        if session is not None:
            planned_sessions[session.key] = p.id
        cancelled = session.cancelled if session is not None else False
        rows = []
        for i in items.get(p.id, []):
            category, item_tags = exercises.get(i.exercise_id or 0, (rules.OTHER, ()))
            rows.append(rules.Item(i.minutes, i.done_minutes, category, item_tags, i.phase))
        n, total = answers.get(p.id, (0, 0))
        out.append(rules.PlanFacts(
            plan_id=p.id, group_id=p.group_id, day=day, coach=p.coach_member_id, coach_forgotten=p.coach_forgotten,
            held=day <= t and not cancelled, reported=p.feedback_at is not None, rating=p.rating, items=rows,
            present=session.present if session is not None and session.recorded else None, answers=n,
            answer_sum=total))
    return out, sessions, planned_sessions


def _rows(table: dict[str, rules.Minutes]) -> list[MinutesRow]:
    return sorted((MinutesRow(key=k, planned=v.planned, done=v.done) for k, v in table.items()),
                  key=lambda r: (-r.planned, r.key))


def statistics(s: Session, group_ids: list[int], first: date, last: date, lang: str,
               coach_member_id: int | None = None) -> Statistics:
    plans, sessions, plan_of_session = facts(s, group_ids, first, last, coach_member_id)
    summary = rules.summarise(plans)
    with_attendance = bool(modules.enabled(s).get("attendance"))
    held = [(x.group_id, x.present, plan_of_session.get(key)) for key, x in sessions.items()
            if x.recorded and not x.cancelled and (coach_member_id is None or key in plan_of_session)]
    by_group = rules.attendance(held, plans) if with_attendance else {}
    names = {g.id: g.name for g in s.scalars(select(SportGroup).where(SportGroup.id.in_(group_ids)))}
    plans_per_group: dict[int, int] = {}
    for p in plans:
        if p.held:
            plans_per_group[p.group_id] = plans_per_group.get(p.group_id, 0) + 1
    groups = []
    for gid in sorted(set(plans_per_group) | set(by_group), key=lambda g: names.get(g, "").casefold()):
        a = by_group.get(gid, rules.GroupAttendance())
        groups.append(GroupRow(
            group_id=gid, name=names.get(gid, ""), plans=plans_per_group.get(gid, 0), sessions=a.sessions,
            with_plan=a.with_plan, present_with_plan=rules.average(a.present_with, a.with_plan),
            present_without_plan=rules.average(a.present_without, a.sessions - a.with_plan),
            correlation=rules.pearson(a.pairs), pairs=len(a.pairs)))
    members = {m.id: f"{m.first_name} {m.last_name}" for m in s.scalars(select(Member).where(
        Member.id.in_([k[0] for k in summary.by_coach if k[0] is not None])))}
    coaches = sorted((CoachRow(member_id=mid, name=core.deleted_name(lang) if forgotten else members.get(mid or 0, ""),
                               plans=c.plans, reported=c.reported, planned=c.planned, done=c.done,
                               rating=rules.average(c.rating_sum, c.ratings))
                      for (mid, forgotten), c in summary.by_coach.items()),
                     key=lambda r: (r.name == "", r.name.casefold()))
    months = [MonthRow(month=k, plans=m.plans, reported=m.reported, planned=m.planned, done=m.done,
                       rating=rules.average(m.rating_sum, m.ratings), ratings=m.ratings,
                       participants=rules.average(m.answer_sum, m.answers), answers=m.answers)
              for k, m in sorted(summary.by_month.items())]
    return Statistics(first=first.isoformat(), last=last.isoformat(), plans=summary.plans, not_held=summary.not_held,
                      reported=summary.reported, planned=summary.planned, planned_reported=summary.planned_reported,
                      done=summary.done, attendance=with_attendance, categories=_rows(summary.by_category),
                      tags=_rows(summary.by_tag), phases=_rows(summary.by_phase), months=months, groups=groups,
                      coaches=coaches)


class StatsQuery(In):
    first: core.Day | None = None  # default: 90 days back
    last: core.Day | None = None  # default: today
    group_id: int | None = None
    coach_member_id: int | None = None
    department_id: int | None = Field(default=None)


@command("training_statistics", "Statistics of a period (at most three years): minutes per category, tag and "
         "phase, planned against done, feedback of coaches and participants per month, attendance with and without "
         "a plan and its correlation with the coach's rating, per group and per coach.", input=StatsQuery,
         output=Statistics, method="GET", path="/training/statistics", tag=TAG)
def training_statistics(ctx: Context, p: StatsQuery) -> Statistics:
    modules.require(ctx, "training")
    s = ctx.session
    last = p.last or today()
    first = p.first or last - timedelta(days=90)
    if last < first or (last - first).days > MAX_DAYS:
        raise CommandError("tr_bad_period", 400, MAX_DAYS)
    q = select(SportGroup.id)
    if p.group_id is not None:
        q = q.where(SportGroup.id == p.group_id)
    if p.department_id is not None:
        q = q.where(SportGroup.department_id == p.department_id)
    return statistics(s, list(s.scalars(q)), first, last, ctx.lang, p.coach_member_id)
