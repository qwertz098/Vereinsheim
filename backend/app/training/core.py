"""Exercises, templates, plans, feedback and the season, shared by the administration (`admin.py`) and the coach's
link (`coach.py`).

A plan belongs to one session of a group. Sessions are those of the attendance lists (`attendance.core.sessions`):
a planned one by its weekly slot and day (`schedule_id`, `day`), an added one by its record (`session_id`). A plan is
kept by slot and day even when the session gets a record later, so it never needs moving. Without the attendance
lists (or for a time that is not in them) a plan is free: group, day and times only. Every plan copies its session's
times when it is made, so it keeps them when its slot is deleted.

A cancelled session takes no new plan and no feedback; a plan made before the cancellation stays (and counts as "not
held" in the statistics). Times are the club's wall-clock times (summer time moves nothing), and "the week before" is
a calendar step of seven days (`rules.week_before`).
"""

import json
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Annotated
from urllib.parse import urlsplit

from pydantic import AfterValidator, Field, StringConstraints
from sqlalchemy import delete, func, select, update
from sqlalchemy.orm import InstrumentedAttribute, Session, defer

from .. import links, modules
from ..archive import on_forget
from ..attendance import core as att
from ..attendance.models import AttSchedule
from ..commands import CommandError, NotFound
from ..dates import end_of_day, local, today
from ..db import fold
from ..homepage.markdown import render
from ..i18n import message
from ..models import Department, Member, MemberGroup, PersonalLink, SportGroup, utcnow
from ..schemas import In, Line, Out
from . import rules
from .models import TrAnswer, TrCycle, TrExercise, TrItem, TrPlan, TrTemplate
from .settings import CATEGORIES, TrainingSettings
from .settings import load as load_settings

FEEDBACK_KIND = "feedback"  # personal links of the participants' feedback
FEEDBACK_PATH = "/feedback"
MAX_ITEMS = 60
Time = att.Time
# a day calendar steps can be taken from (a date near year 1 or 9999 would overflow)
Day = Annotated[date, Field(ge=date(1900, 1, 1), le=date(2200, 12, 31))]
Note = Annotated[str, StringConstraints(max_length=2000)]


def deleted_name(lang: str) -> str:
    return message("tr_deleted_person", lang)


def group_or_400(s: Session, group_id: int) -> SportGroup:
    g = s.get(SportGroup, group_id)
    if g is None:
        raise CommandError("tr_unknown_group", 400)
    return g


def check_name(s: Session, column: InstrumentedAttribute[str], name: str, own_id: int | None, code: str) -> None:
    """Refuse a name another row of the table has; case and accents do not count (as everywhere, `db.fold`)."""
    row_id = column.class_.id
    if s.scalar(select(row_id).where(func.vh_fold(column) == fold(name), row_id != (own_id or 0)).limit(1)) is not None:
        raise CommandError(code, 409, name)


# --- exercises -------------------------------------------------------------------------------------------------------

def _url(value: str) -> str:
    value = value.strip()
    parts = urlsplit(value)
    if parts.scheme not in ("http", "https") or not parts.netloc or any(c.isspace() for c in value):
        raise CommandError("tr_bad_link", 400, value[:80])
    return value


Url = Annotated[str, StringConstraints(max_length=500), AfterValidator(_url)]
Tag = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=40)]


class ExerciseFields(In):
    title: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
    description: Annotated[str, StringConstraints(max_length=10000)] = ""
    minutes: int | None = Field(default=None, ge=1, le=600)
    intensity: str = Field(default="", pattern=r"^(|low|medium|high)$")
    equipment: Line = ""
    min_age: int | None = Field(default=None, ge=0, le=120)
    max_age: int | None = Field(default=None, ge=0, le=120)
    category: Line = ""
    tags: list[Tag] = Field(default_factory=list, max_length=12)
    links: list[Url] = Field(default_factory=list, max_length=5)
    department_id: int | None = None
    discipline_id: int | None = None
    active: bool = True


class ExerciseOut(Out):
    id: int
    title: str
    description: str
    description_html: str
    minutes: int | None
    intensity: str
    equipment: str
    min_age: int | None
    max_age: int | None
    category: str
    tags: list[str]
    links: list[str]
    department_id: int | None
    department_name: str
    discipline_id: int | None
    discipline_name: str
    picture: bool
    picture_version: int  # changes with the picture (cache key of its address)
    active: bool
    used: int  # items of plans and templates that use it


class ExerciseRow(Out):
    """An exercise in a list: enough to find and pick it; the rest comes with the one that is opened."""

    id: int
    title: str
    category: str
    tags: list[str]
    minutes: int | None
    intensity: str
    department_name: str
    active: bool


def exercise_rows(s: Session, rows: list[TrExercise]) -> list[ExerciseRow]:
    deps = {d.id: d.name for d in s.scalars(select(Department))}
    return [ExerciseRow(id=e.id, title=e.title, category=e.category, tags=json.loads(e.tags), minutes=e.minutes,
                        intensity=e.intensity, department_name=deps.get(e.department_id or 0, ""), active=e.active)
            for e in rows]


def used_counts(s: Session, ids: list[int] | None = None) -> dict[int, int]:
    q = select(TrItem.exercise_id, func.count()).where(TrItem.exercise_id.is_not(None)).group_by(TrItem.exercise_id)
    if ids is not None:
        q = q.where(TrItem.exercise_id.in_(ids))
    return {int(k): int(n) for k, n in s.execute(q).all() if k is not None}


def exercise_outs(s: Session, rows: list[TrExercise]) -> list[ExerciseOut]:
    from ..competitions.models import CompDiscipline

    used = used_counts(s, [e.id for e in rows])
    deps = {d.id: d.name for d in s.scalars(select(Department))}
    discs = {d.id: d.name for d in s.scalars(select(CompDiscipline))}
    return [ExerciseOut(
        id=e.id, title=e.title, description=e.description, description_html=render(e.description),
        minutes=e.minutes, intensity=e.intensity, equipment=e.equipment, min_age=e.min_age, max_age=e.max_age,
        category=e.category, tags=json.loads(e.tags), links=json.loads(e.links), department_id=e.department_id,
        department_name=deps.get(e.department_id or 0, ""), discipline_id=e.discipline_id,
        discipline_name=discs.get(e.discipline_id or 0, ""), picture=e.picture_file_id is not None,
        picture_version=e.picture_file_id or 0, active=e.active, used=used.get(e.id, 0)) for e in rows]


def exercise_or_404(s: Session, exercise_id: int) -> TrExercise:
    e = s.get(TrExercise, exercise_id)
    if e is None:
        raise NotFound()
    return e


def category_words(category: str, lang: str) -> str:
    """What a search finds of a category: a shipped one by its name in the reader's language (as the web app shows
    it), the club's own by its name."""
    return f"{category} {message(f'tr_category_{category}', lang)}" if category in CATEGORIES else category


def search_exercises(s: Session, *, q: str = "", category: str = "", tag: str = "", age: int | None = None,
                     department_id: int | None = None, active_only: bool = True, limit: int | None = None,
                     lang: str = "en") -> list[TrExercise]:
    query = select(TrExercise).options(defer(TrExercise.description)).order_by(TrExercise.title.collate("vh_fold"))
    if active_only:
        query = query.where(TrExercise.active.is_(True))
    if category:
        query = query.where(func.vh_fold(TrExercise.category) == fold(category))
    if department_id is not None:
        query = query.where((TrExercise.department_id == department_id) | TrExercise.department_id.is_(None))
    if age is not None:
        query = query.where((TrExercise.min_age.is_(None)) | (TrExercise.min_age <= age),
                            (TrExercise.max_age.is_(None)) | (TrExercise.max_age >= age))
    rows = list(s.scalars(query))
    words = fold(q).split()
    if words:
        texts = {e.id: fold(f"{e.title} {e.equipment} {e.tags} {category_words(e.category, lang)}") for e in rows}
        rows = [e for e in rows if all(w in texts[e.id] for w in words)]
    if tag:
        rows = [e for e in rows if fold(tag) in (fold(t) for t in json.loads(e.tags))]
    return rows[:limit]


def apply_exercise(s: Session, e: TrExercise, p: ExerciseFields) -> None:
    if p.min_age is not None and p.max_age is not None and p.min_age > p.max_age:
        raise CommandError("tr_bad_ages", 400)
    check_name(s, TrExercise.title, p.title, e.id, "tr_exercise_exists")
    if p.department_id is not None and s.get(Department, p.department_id) is None:
        raise CommandError("tr_unknown_department", 400)
    # an exercise keeps its discipline while competitions are switched off (the form sends it back unseen)
    if p.discipline_id is not None and p.discipline_id != e.discipline_id:
        from ..competitions.models import CompDiscipline

        if not modules.enabled(s).get("competitions") or s.get(CompDiscipline, p.discipline_id) is None:
            raise CommandError("tr_unknown_discipline", 400)
    tags: list[str] = []
    for t in p.tags:
        if fold(t) not in (fold(x) for x in tags):
            tags.append(t)
    e.title, e.description, e.minutes, e.intensity = p.title, p.description, p.minutes, p.intensity
    e.equipment, e.min_age, e.max_age, e.category = p.equipment, p.min_age, p.max_age, p.category.strip()
    e.tags, e.links = json.dumps(tags, ensure_ascii=False), json.dumps(p.links, ensure_ascii=False)
    e.department_id, e.discipline_id, e.active = p.department_id, p.discipline_id, p.active


# --- items of plans and templates ------------------------------------------------------------------------------------

class ItemIn(In):
    id: int | None = None  # an item kept from before (keeps its done minutes)
    phase: Line = ""
    exercise_id: int | None = None
    title: Line = ""
    minutes: int = Field(default=0, ge=0, le=600)
    note: Annotated[str, StringConstraints(max_length=1000)] = ""


class ItemOut(Out):
    id: int
    phase: str
    exercise_id: int | None
    title: str
    minutes: int
    done_minutes: int | None
    note: str
    category: str
    intensity: str
    exercise_active: bool


def item_outs(s: Session, items: list[TrItem]) -> list[ItemOut]:
    ex = {e.id: e for e in s.scalars(select(TrExercise).where(
        TrExercise.id.in_([i.exercise_id for i in items if i.exercise_id is not None])))}
    out = []
    for i in items:
        e = ex.get(i.exercise_id or 0)
        out.append(ItemOut(id=i.id, phase=i.phase, exercise_id=i.exercise_id, title=i.title, minutes=i.minutes,
                           done_minutes=i.done_minutes, note=i.note, category=e.category if e else "",
                           intensity=e.intensity if e else "", exercise_active=e.active if e else True))
    return out


def items_of(s: Session, *, plan_id: int | None = None, template_id: int | None = None) -> list[TrItem]:
    q = select(TrItem).order_by(TrItem.sort, TrItem.id)
    q = q.where(TrItem.plan_id == plan_id) if plan_id is not None else q.where(TrItem.template_id == template_id)
    return list(s.scalars(q))


def set_items(s: Session, cfg: TrainingSettings, given: list[ItemIn], *, plan_id: int | None = None,
              template_id: int | None = None) -> None:
    """Replace the items of a plan or template. Phases come from the settings (or stay as they were in it); an
    exercise must be in use (or already in it); an item without exercise needs a title; a kept item keeps its done
    minutes."""
    if len(given) > MAX_ITEMS:
        raise CommandError("tr_too_many_items", 400, MAX_ITEMS)
    before = {i.id: i for i in items_of(s, plan_id=plan_id, template_id=template_id)}
    phases = {p.casefold() for p in cfg.phases} | {i.phase.casefold() for i in before.values()} | {""}
    old_exercises = {i.exercise_id for i in before.values()}
    ids = [g.exercise_id for g in given if g.exercise_id is not None]
    exercises = {e.id: e for e in s.scalars(select(TrExercise).where(TrExercise.id.in_(ids)))}
    rows = []
    for n, g in enumerate(given):
        if g.phase.casefold() not in phases:
            raise CommandError("tr_unknown_phase", 400, g.phase)
        title = g.title
        if g.exercise_id is not None:
            e = exercises.get(g.exercise_id)
            if e is None or (not e.active and g.exercise_id not in old_exercises):
                raise CommandError("tr_unknown_exercise", 400)
            title = title or e.title
        if not title:
            raise CommandError("tr_item_needs_title", 400)
        kept = before.get(g.id or 0)
        rows.append(TrItem(plan_id=plan_id, template_id=template_id, sort=n, phase=g.phase, exercise_id=g.exercise_id,
                           title=title, minutes=g.minutes, note=g.note,
                           done_minutes=kept.done_minutes if kept and kept.exercise_id == g.exercise_id else None))
    for old in before.values():
        s.delete(old)
    s.flush()
    s.add_all(rows)
    s.flush()


def copy_items(s: Session, source: list[TrItem], *, plan_id: int | None = None,
               template_id: int | None = None) -> None:
    """A deep copy: the copy and its source are independent afterwards; done minutes are not copied."""
    for old in items_of(s, plan_id=plan_id, template_id=template_id):
        s.delete(old)
    s.flush()
    s.add_all(TrItem(plan_id=plan_id, template_id=template_id, sort=n, phase=i.phase, exercise_id=i.exercise_id,
                     title=i.title, minutes=i.minutes, note=i.note) for n, i in enumerate(source))
    s.flush()


# --- sessions --------------------------------------------------------------------------------------------------------

class SessionRef(In):
    """Which session: a weekly slot and day, an added session of the attendance lists, or (neither) a free time."""

    group_id: int
    day: Day
    schedule_id: int | None = None
    session_id: int | None = None


@dataclass
class Slot:
    schedule_id: int | None  # the weekly slot (also of a session that has a record)
    session_id: int | None  # an added session (no slot)
    start_time: str
    end_time: str
    place: str
    cancelled: bool
    present: int | None  # people present, if attendance was entered


def locate(s: Session, ref: SessionRef) -> Slot | None:
    """The session `ref` names (404 if it names none of the group's sessions that day); None for a free time."""
    group_or_400(s, ref.group_id)
    if ref.session_id is None and ref.schedule_id is None:
        return None
    found = att.find(s, att.SessionRef(group_id=ref.group_id, session_id=ref.session_id,
                                       schedule_id=ref.schedule_id, day=ref.day))
    out = found.out
    rec = found.session
    schedule_id = out.schedule_id
    session_id = rec.id if rec is not None and rec.schedule_id is None else None
    return Slot(schedule_id, session_id, out.start_time, out.end_time, out.place, out.cancelled,
                out.present if out.recorded else None)


def plan_at(s: Session, ref: SessionRef, slot: Slot | None) -> TrPlan | None:
    if slot is None:
        return None
    if slot.schedule_id is not None:
        return s.scalar(select(TrPlan).where(TrPlan.schedule_id == slot.schedule_id,
                                             TrPlan.day == ref.day.isoformat()))
    return s.scalar(select(TrPlan).where(TrPlan.session_id == slot.session_id))


def slot_of(s: Session, plan: TrPlan) -> Slot | None:
    """The session a plan belongs to now (None: a free plan, or its slot or session is gone)."""
    if plan.schedule_id is None and plan.session_id is None:
        return None
    try:
        return locate(s, SessionRef(group_id=plan.group_id, day=date.fromisoformat(plan.day),
                                    schedule_id=plan.schedule_id, session_id=plan.session_id))
    except CommandError:
        return None  # the slot no longer has a session that day (its dates were changed)


def cancelled(s: Session, plan: TrPlan) -> bool:
    slot = slot_of(s, plan)
    return slot is not None and slot.cancelled


class PlanSummary(Out):
    id: int
    items: int
    minutes: int
    reported: bool
    rating: int | None
    coach_name: str


class SessionRow(Out):
    key: str
    group_id: int
    group_name: str
    day: str
    start_time: str
    end_time: str
    place: str
    cancelled: bool
    schedule_id: int | None  # with `session_id`: how to name the session; neither: a plan opened by its id
    session_id: int | None
    session_minutes: int
    plan: PlanSummary | None
    slot_template_id: int | None  # the template of this weekly slot, if there is one


def _coach_names(s: Session, plans: list[TrPlan], lang: str) -> dict[int, str]:
    ids = {p.coach_member_id for p in plans if p.coach_member_id is not None}
    names = {m.id: f"{m.first_name} {m.last_name}" for m in s.scalars(select(Member).where(Member.id.in_(ids)))}
    return {p.id: (deleted_name(lang) if p.coach_forgotten else names.get(p.coach_member_id or 0, "")) for p in plans}


def summaries(s: Session, plans: list[TrPlan], lang: str) -> dict[int, PlanSummary]:
    if not plans:
        return {}
    minutes: dict[int, tuple[int, int]] = {
        pid: (int(n), int(m or 0)) for pid, n, m in s.execute(
            select(TrItem.plan_id, func.count(), func.sum(TrItem.minutes))
            .where(TrItem.plan_id.in_([p.id for p in plans])).group_by(TrItem.plan_id)).all() if pid is not None}
    names = _coach_names(s, plans, lang)
    return {p.id: PlanSummary(id=p.id, items=minutes.get(p.id, (0, 0))[0], minutes=minutes.get(p.id, (0, 0))[1],
                              reported=p.feedback_at is not None, rating=p.rating, coach_name=names[p.id])
            for p in plans}


def session_rows(s: Session, group_ids: list[int], first: date, last: date, lang: str) -> list[SessionRow]:
    """The sessions of these groups from `first` to `last` (from the attendance lists while that module is on), each
    with its plan, and the plans no session is found for: those of free times, and those whose weekly time was moved
    away from their day (opened by the plan's id)."""
    if not group_ids:
        return []
    groups = {g.id: g.name for g in s.scalars(select(SportGroup).where(SportGroup.id.in_(group_ids)))}
    plans = list(s.scalars(select(TrPlan).where(TrPlan.group_id.in_(group_ids), TrPlan.day >= first.isoformat(),
                                                TrPlan.day <= last.isoformat())))
    sums = summaries(s, plans, lang)
    by_slot = {(p.schedule_id, p.day): p for p in plans if p.schedule_id is not None}
    by_session = {p.session_id: p for p in plans if p.session_id is not None}
    templates = {sid: tid for tid, sid in s.execute(select(TrTemplate.id, TrTemplate.schedule_id)
                                                    .where(TrTemplate.schedule_id.is_not(None))).all()}
    used: set[int] = set()
    out: list[SessionRow] = []
    if modules.enabled(s).get("attendance"):
        for x in att.sessions(s, group_ids, first, last):
            adhoc = x.session_id if x.schedule_id is None else None
            plan = by_slot.get((x.schedule_id, x.day)) if x.schedule_id is not None else by_session.get(adhoc or 0)
            if plan is not None:
                used.add(plan.id)
            out.append(SessionRow(
                key=x.key, group_id=x.group_id, group_name=groups.get(x.group_id, ""), day=x.day,
                start_time=x.start_time, end_time=x.end_time, place=x.place, cancelled=x.cancelled,
                schedule_id=x.schedule_id, session_id=adhoc,
                session_minutes=att.plan.minutes(x.start_time, x.end_time),
                plan=sums.get(plan.id) if plan else None,
                slot_template_id=templates.get(x.schedule_id) if x.schedule_id is not None else None))
    for p in plans:
        if p.id in used:
            continue
        out.append(SessionRow(key=f"t{p.id}", group_id=p.group_id, group_name=groups.get(p.group_id, ""), day=p.day,
                              start_time=p.start_time, end_time=p.end_time, place="", cancelled=False,
                              schedule_id=None, session_id=None,
                              session_minutes=att.plan.minutes(p.start_time, p.end_time), plan=sums[p.id],
                              slot_template_id=None))
    out.sort(key=lambda r: (r.day, r.start_time, r.group_name.casefold(), r.key))
    return out


# --- plans -----------------------------------------------------------------------------------------------------------

class CycleOut(Out):
    id: int
    group_id: int
    parent_id: int | None
    kind: str
    name: str
    first_day: str
    last_day: str
    goals: str


def cycle_out(c: TrCycle) -> CycleOut:
    return CycleOut(id=c.id, group_id=c.group_id, parent_id=c.parent_id, kind=c.kind, name=c.name,
                    first_day=c.first_day, last_day=c.last_day, goals=c.goals)


def cycles_on(s: Session, group_id: int, day: str) -> list[CycleOut]:
    rows = s.scalars(select(TrCycle).where(TrCycle.group_id == group_id, TrCycle.first_day <= day,
                                           TrCycle.last_day >= day))
    return [cycle_out(c) for c in sorted(rows, key=lambda c: (c.kind != "macro", c.first_day))]


class Answers(Out):
    count: int
    needed: int  # `min_answers`
    shown: bool  # at least `min_answers`: average and comments are shown
    average: float | None
    comments: list[str]


def answers(s: Session, plan_id: int, cfg: TrainingSettings) -> Answers:
    rows = list(s.scalars(select(TrAnswer).where(TrAnswer.plan_id == plan_id)))
    shown = len(rows) >= cfg.min_answers
    return Answers(count=len(rows), needed=cfg.min_answers, shown=shown,
                   average=rules.average(sum(r.rating for r in rows), len(rows)) if shown else None,
                   # sorted by their text, not by when they came: the order tells nothing about who wrote what
                   comments=sorted((r.comment for r in rows if r.comment), key=str.casefold) if shown else [])


class FeedbackLink(Out):
    open: bool
    until: str | None  # its last day (yyyy-mm-dd, the club's calendar)


class Leader(Out):
    member_id: int
    name: str


def leaders(s: Session, group_id: int, day: str) -> list[Leader]:
    """Coaches and helpers of the group on that day (who may lead the plan), coaches first."""
    from ..coachlinks import COACH_ROLES
    from ..members import group_current

    rows = s.execute(select(Member.id, Member.first_name, Member.last_name, MemberGroup.role).join(
        MemberGroup, MemberGroup.member_id == Member.id).where(
        MemberGroup.group_id == group_id, MemberGroup.role.in_(COACH_ROLES), group_current(day))).all()
    best: dict[int, tuple[int, str]] = {}
    for mid, first, last, role in rows:
        rank = 0 if role == "coach" else 1
        if mid not in best or rank < best[mid][0]:
            best[mid] = (rank, f"{first} {last}")
    return [Leader(member_id=mid, name=name) for mid, (_, name) in
            sorted(best.items(), key=lambda x: (x[1][0], x[1][1].casefold()))]


class PlanOut(Out):
    id: int | None  # None: no plan yet (the session's facts and an empty plan)
    group_id: int
    group_name: str
    day: str
    schedule_id: int | None
    session_id: int | None
    start_time: str
    end_time: str
    place: str
    session_minutes: int
    cancelled: bool
    linked: bool  # belongs to a session of the attendance lists
    note: str
    coach_member_id: int | None
    coach_name: str
    leaders: list[Leader]  # who may lead it (coaches and helpers of the group that day)
    items: list[ItemOut]
    minutes: int
    reported: bool
    rating: int | None
    feedback_note: str
    feedback_worked: str
    feedback_at: str | None
    feedback_link: FeedbackLink | None
    shared: bool  # the participants see its parts in the members' area
    can_share: bool  # the members' area has a training page (modules memberarea and attendance on)
    answers: Answers | None
    cycles: list[CycleOut]
    slot_template_id: int | None


def plan_out(s: Session, plan: TrPlan | None, *, ref: SessionRef | None = None, slot: Slot | None = None,
             lang: str = "en") -> PlanOut:
    cfg = load_settings(s)
    if plan is not None:
        slot = slot_of(s, plan)
        group_id, day = plan.group_id, plan.day
    else:
        assert ref is not None  # noqa: S101 - a plan or a session is given
        group_id, day = ref.group_id, ref.day.isoformat()
    g = group_or_400(s, group_id)
    start = slot.start_time if slot else (plan.start_time if plan else "")
    end = slot.end_time if slot else (plan.end_time if plan else "")
    items = items_of(s, plan_id=plan.id) if plan else []
    outs = item_outs(s, items)
    on = modules.enabled(s)
    link = None
    if plan is not None and plan.feedback_link_id is not None:
        row = s.get(PersonalLink, plan.feedback_link_id)
        if row is not None:
            link = FeedbackLink(open=links.usable(row, FEEDBACK_KIND),
                                until=local(row.expires_at).date().isoformat() if row.expires_at else None)
    schedule_id = slot.schedule_id if slot else (plan.schedule_id if plan else None)
    template = s.scalar(select(TrTemplate.id).where(TrTemplate.schedule_id == schedule_id)) if schedule_id else None
    return PlanOut(
        id=plan.id if plan else None, group_id=group_id, group_name=g.name, day=day, schedule_id=schedule_id,
        session_id=slot.session_id if slot else (plan.session_id if plan else None), start_time=start, end_time=end,
        place=slot.place if slot else "", session_minutes=att.plan.minutes(start, end) if start and end else 0,
        cancelled=bool(slot and slot.cancelled), linked=slot is not None, note=plan.note if plan else "",
        coach_member_id=plan.coach_member_id if plan else None,
        coach_name=_coach_names(s, [plan], lang)[plan.id] if plan else "", leaders=leaders(s, group_id, day),
        items=outs,
        minutes=sum(i.minutes for i in outs), reported=bool(plan and plan.feedback_at),
        rating=plan.rating if plan else None, feedback_note=plan.feedback_note if plan else "",
        feedback_worked=plan.feedback_worked if plan else "", feedback_at=plan.feedback_at if plan else None,
        feedback_link=link, shared=bool(plan and plan.shared),
        can_share=on["memberarea"] and on["attendance"], answers=answers(s, plan.id, cfg) if plan else None,
        cycles=cycles_on(s, group_id, day), slot_template_id=template)


def plan_or_404(s: Session, plan_id: int) -> TrPlan:
    p = s.get(TrPlan, plan_id)
    if p is None:
        raise NotFound()
    return p


class PlanSaveBase(SessionRef):
    start_time: Time | None = None  # a free plan needs them
    end_time: Time | None = None
    note: Note = ""
    items: list[ItemIn] = Field(default_factory=list, max_length=MAX_ITEMS)


def open_plan(s: Session, ref: SessionRef, plan_id: int | None, actor: str, start: str | None = None,
              end: str | None = None) -> TrPlan:
    """The plan to save: an existing one (by id, or the session's), or a new one for the session or free time
    (refused for a cancelled session). Without an id the caller saw an empty session: a plan somebody made there in
    the meantime is not replaced."""
    if plan_id is not None:
        plan = plan_or_404(s, plan_id)
        if plan.group_id != ref.group_id or plan.day != ref.day.isoformat():
            raise CommandError("tr_plan_moved", 409)
        if plan.schedule_id is None and plan.session_id is None:
            if start:
                plan.start_time = start
            if end:
                plan.end_time = end
            if plan.start_time == plan.end_time:
                raise CommandError("tr_bad_times", 400)
        return plan
    slot = locate(s, ref)
    if plan_at(s, ref, slot) is not None:
        raise CommandError("tr_plan_exists", 409)
    if slot is not None and slot.cancelled:
        raise CommandError("tr_session_cancelled", 409)
    if slot is None:
        if not (start and end):
            raise CommandError("tr_times_required", 400)
        if start == end:
            raise CommandError("tr_bad_times", 400)
        start_time, end_time = start, end
    else:
        start_time, end_time = slot.start_time, slot.end_time
    plan = TrPlan(group_id=ref.group_id, day=ref.day.isoformat(), schedule_id=slot.schedule_id if slot else None,
                  session_id=slot.session_id if slot else None, start_time=start_time, end_time=end_time,
                  created_by=actor)
    s.add(plan)
    s.flush()
    return plan


def check_coach(s: Session, member_id: int, group_id: int, day: str) -> None:
    from ..coachlinks import led_groups

    if group_id not in led_groups(s, member_id, day):
        raise CommandError("tr_not_a_coach", 400)


class CopyIn(SessionRef):
    source: str = Field(pattern=r"^(last_week|template|plan)$")
    template_id: int | None = None
    plan_id: int | None = None  # source "plan": that plan
    target_id: int | None = None  # the plan to fill, if it is there already (a free plan is found only by its id)
    start_time: Time | None = None  # a new free plan needs them
    end_time: Time | None = None
    replace: bool = False  # the target has items: replace them


def copy_into(s: Session, p: CopyIn, actor: str) -> TrPlan:
    """Fill the session's plan from a template, the plan one week before (same weekly slot, else the group's plan of
    that day), or another plan. A plan with items is only replaced with `replace`."""
    if p.target_id is not None:
        target: TrPlan | None = open_plan(s, p, p.target_id, actor, p.start_time, p.end_time)
        schedule_id = target.schedule_id if target else None
    else:
        slot = locate(s, p)
        target = plan_at(s, p, slot)
        schedule_id = slot.schedule_id if slot else None
    if target is not None and items_of(s, plan_id=target.id) and not p.replace:
        raise CommandError("tr_plan_not_empty", 409)
    if p.source == "template":
        if p.template_id is None or s.get(TrTemplate, p.template_id) is None:
            raise CommandError("tr_unknown_template", 400)
        source = items_of(s, template_id=p.template_id)
        note = None
    else:
        if p.source == "plan":
            src = s.get(TrPlan, p.plan_id or 0)
            if src is None or src.group_id != p.group_id:
                raise CommandError("tr_no_source", 404)
        else:
            before = rules.week_before(p.day).isoformat()
            src = None
            if schedule_id is not None:
                src = s.scalar(select(TrPlan).where(TrPlan.schedule_id == schedule_id, TrPlan.day == before))
            if src is None:
                src = s.scalar(select(TrPlan).where(TrPlan.group_id == p.group_id, TrPlan.day == before)
                               .order_by(TrPlan.start_time, TrPlan.id))
            if src is None:
                raise CommandError("tr_no_source", 404)
        source = items_of(s, plan_id=src.id)
        note = src.note
    if target is None:
        target = open_plan(s, p, None, actor, p.start_time, p.end_time)
    copy_items(s, source, plan_id=target.id)
    if note is not None and not target.note:
        target.note = note
    target.updated_at = utcnow()
    return target


class FeedbackIn(In):
    rating: int | None = Field(default=None, ge=1, le=5)
    note: Note = ""
    worked: Note = ""
    done: list["DoneIn"] = Field(default_factory=list, max_length=MAX_ITEMS)
    clear: bool = False  # take the report back


class DoneIn(In):
    item_id: int
    done_minutes: int | None = Field(default=None, ge=0, le=600)  # None: as planned


FeedbackIn.model_rebuild()


def save_feedback(s: Session, plan: TrPlan, p: FeedbackIn, actor: str) -> None:
    if p.clear:
        plan.rating, plan.feedback_note, plan.feedback_worked, plan.feedback_at, plan.feedback_by = (
            None, "", "", None, "")
        s.execute(update(TrItem).where(TrItem.plan_id == plan.id).values(done_minutes=None))
        return
    if plan.day > today().isoformat():
        raise CommandError("tr_feedback_early", 409)
    if cancelled(s, plan):
        raise CommandError("tr_session_cancelled", 409)
    items = {i.id: i for i in items_of(s, plan_id=plan.id)}
    for d in p.done:
        if d.item_id not in items:
            raise CommandError("tr_unknown_item", 400)
        items[d.item_id].done_minutes = d.done_minutes
    plan.rating, plan.feedback_note, plan.feedback_worked = p.rating, p.note, p.worked
    plan.feedback_at, plan.feedback_by = utcnow(), actor


def open_feedback_link(s: Session, plan: TrPlan, cfg: TrainingSettings) -> str:
    """A new participants' link for the plan's session (an earlier one stops), from the session's day on; open until
    the end of the day `feedback_days` after it. Returns its path, shown once."""
    if not cfg.participant_feedback:
        raise CommandError("tr_feedback_off", 409)
    if plan.day > today().isoformat():
        raise CommandError("tr_feedback_early", 409)
    if cancelled(s, plan):
        raise CommandError("tr_session_cancelled", 409)
    last = date.fromisoformat(plan.day) + timedelta(days=cfg.feedback_days)
    if last < today():
        raise CommandError("tr_feedback_closed", 409)
    close_feedback_link(s, plan)
    made = links.make(s, FEEDBACK_KIND, group_id=plan.group_id, label=str(plan.id), expires_at=end_of_day(last),
                      single_use=False)
    plan.feedback_link_id = made.link.id
    return f"{FEEDBACK_PATH}#{made.token}"


def close_feedback_link(s: Session, plan: TrPlan) -> None:
    if plan.feedback_link_id is not None:
        row = s.get(PersonalLink, plan.feedback_link_id)
        if row is not None and row.revoked_at is None:
            links.revoke(row)


# --- deleting --------------------------------------------------------------------------------------------------------

@on_forget
def forget_member(s: Session, member_id: int) -> None:
    """A coach deleted for good: their plans stay, led by "(deleted person)" (decisions 2026-12-21)."""
    s.execute(update(TrPlan).where(TrPlan.coach_member_id == member_id)
              .values(coach_member_id=None, coach_forgotten=True))


def delete_plan(s: Session, plan: TrPlan) -> None:
    close_feedback_link(s, plan)
    s.execute(delete(TrAnswer).where(TrAnswer.plan_id == plan.id))
    s.delete(plan)


def schedule_group(s: Session, schedule_id: int) -> int | None:
    rule = s.get(AttSchedule, schedule_id)
    return rule.group_id if rule else None
