"""The administration's commands of the training plan (right "training": board and membership role): the exercise
library with pictures, templates, plans of sessions with the coach's feedback and the participants' link, and the
season plan (macro and meso cycles) of a group."""

import json
from collections.abc import Iterable
from datetime import date
from typing import Annotated, Literal

from pydantic import Field, StringConstraints
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from .. import filestore, modules
from ..attendance.models import AttSchedule
from ..commands import CommandError, Context, FileResult, NotFound, command
from ..dates import today
from ..db import fold
from ..homepage import images
from ..models import SportGroup, StoredFile, utcnow
from ..schemas import ById, Empty, In, Line, Ok, Out
from . import core, rules
from .models import TrCycle, TrExercise, TrTemplate
from .settings import load as load_settings

TAG = "training"
PICTURE_SIDE = 1200  # pixels of an exercise's picture (a drawing or a photo of the set-up)
MAX_DAYS = 62  # sessions listed at once


def _require(ctx: Context) -> Session:
    modules.require(ctx, "training")
    return ctx.session


# --- exercises -------------------------------------------------------------------------------------------------------

class ExerciseQuery(In):
    q: Annotated[str, StringConstraints(max_length=100)] = ""
    category: Line = ""
    tag: Line = ""
    age: int | None = Field(default=None, ge=0, le=120)
    department_id: int | None = None
    inactive: bool = False  # also exercises switched off
    limit: int | None = Field(default=None, ge=1, le=200)  # only the first ones (a picker)


class Exercises(Out):
    items: list[core.ExerciseRow]
    tags: list[str]  # every tag in use (for the filter and suggestions)
    categories: list[str]  # every category in use, also those no longer in the settings


def _once(names: Iterable[str]) -> list[str]:
    """Each name once (case and accents do not count), in the first spelling, sorted."""
    found: dict[str, str] = {}
    for name in names:
        found.setdefault(fold(name), name)
    return [found[key] for key in sorted(found) if key]


@command("training_exercises", "The exercise library, searched by words, category, tag, age and department (short "
         "rows; one exercise has the rest).",
         input=ExerciseQuery, output=Exercises, method="GET", path="/training/exercises", tag=TAG)
def training_exercises(ctx: Context, p: ExerciseQuery) -> Exercises:
    s = _require(ctx)
    rows = core.search_exercises(s, q=p.q, category=p.category, tag=p.tag, age=p.age, department_id=p.department_id,
                                 active_only=not p.inactive, limit=p.limit, lang=ctx.lang)
    tags = s.scalars(select(TrExercise.tags).order_by(TrExercise.id))
    return Exercises(items=core.exercise_rows(s, rows), tags=_once(t for raw in tags for t in json.loads(raw)),
                     categories=_once(s.scalars(select(TrExercise.category).order_by(TrExercise.id))))


class ExerciseSave(core.ExerciseFields):
    id: int | None = None
    picture: Annotated[str, StringConstraints(max_length=9_000_000)] | None = None  # a data: URL; made anew
    remove_picture: bool = False


def set_picture(s: Session, e: TrExercise, data_url: str | None, remove: bool) -> None:
    if data_url is None and not remove:
        return
    old = s.get(StoredFile, e.picture_file_id) if e.picture_file_id else None
    e.picture_file_id = None
    if old is not None:
        filestore.delete(s, old)
    if data_url:
        pic = images.picture(images.raw_from_data_url(data_url), PICTURE_SIDE)
        s.flush()
        row = filestore.store().save(s, f"exercise-{e.id}.jpg", pic.media_type, pic.data, False,
                                     f"tr_exercise:{e.id}")
        e.picture_file_id = row.id


@command("training_exercise_save", "Add an exercise to the library or change one: title, description (Markdown), "
         "usual minutes, intensity, equipment, ages, category, tags, department, discipline (with competitions), "
         "links (videos are linked, never embedded) and a picture (made anew on the server).", input=ExerciseSave,
         output=core.ExerciseOut, method="POST", path="/training/exercises", tag=TAG)
def training_exercise_save(ctx: Context, p: ExerciseSave) -> core.ExerciseOut:
    s = _require(ctx)
    e = core.exercise_or_404(s, p.id) if p.id is not None else TrExercise(created_by=ctx.actor)
    core.apply_exercise(s, e, p)
    if e.id is None:
        s.add(e)
    s.flush()
    set_picture(s, e, p.picture, p.remove_picture)
    s.flush()
    return core.exercise_outs(s, [e])[0]


@command("training_exercise", "One exercise of the library.", input=ById, output=core.ExerciseOut, method="GET",
         path="/training/exercises/{id}", tag=TAG)
def training_exercise(ctx: Context, p: ById) -> core.ExerciseOut:
    s = _require(ctx)
    return core.exercise_outs(s, [core.exercise_or_404(s, p.id)])[0]


@command("training_exercise_delete", "Delete an exercise that no plan or template uses (a used one is switched off "
         "instead, so the plans keep it).", input=ById, output=Ok, method="DELETE", path="/training/exercises/{id}",
         tag=TAG)
def training_exercise_delete(ctx: Context, p: ById) -> Ok:
    s = _require(ctx)
    e = core.exercise_or_404(s, p.id)
    if core.used_counts(s, [e.id]).get(e.id):
        raise CommandError("tr_exercise_used", 409)
    set_picture(s, e, None, True)
    s.delete(e)
    return Ok()


class PictureQuery(In):
    id: int
    v: str = ""  # the version in the address (changes with the picture)


def picture_file(s: Session, e: TrExercise) -> FileResult:
    row = s.get(StoredFile, e.picture_file_id) if e.picture_file_id else None
    if row is None:
        raise NotFound()
    return FileResult(content=b"", load=lambda: filestore.read(row), media_type=row.media_type, etag=row.sha256,
                      cache_seconds=3600)


@command("training_exercise_picture", "The picture of an exercise (JPEG).", input=PictureQuery, output=None,
         method="GET", path="/training/exercises/{id}/picture", tag=TAG)
def training_exercise_picture(ctx: Context, p: PictureQuery) -> FileResult:
    s = _require(ctx)
    return picture_file(s, core.exercise_or_404(s, p.id))


# --- templates -------------------------------------------------------------------------------------------------------

class TemplateOut(Out):
    id: int
    name: str
    note: str
    schedule_id: int | None
    items: list[core.ItemOut]
    minutes: int


class Templates(Out):
    items: list[TemplateOut]
    slots: list["SlotChoice"]


class SlotChoice(Out):
    schedule_id: int
    group_id: int
    group_name: str
    weekday: int
    start_time: str
    end_time: str


Templates.model_rebuild()


def _slots(s: Session) -> list[SlotChoice]:
    t = today().isoformat()
    rows = s.execute(select(AttSchedule, SportGroup.name).join(SportGroup, SportGroup.id == AttSchedule.group_id)
                     .where((AttSchedule.valid_until.is_(None)) | (AttSchedule.valid_until >= t))
                     .order_by(SportGroup.sort, SportGroup.name, AttSchedule.weekday, AttSchedule.start_time)).all()
    return [SlotChoice(schedule_id=r.id, group_id=r.group_id, group_name=name, weekday=r.weekday,
                       start_time=r.start_time, end_time=r.end_time) for r, name in rows]


def template_out(s: Session, t: TrTemplate) -> TemplateOut:
    items = core.item_outs(s, core.items_of(s, template_id=t.id))
    return TemplateOut(id=t.id, name=t.name, note=t.note, schedule_id=t.schedule_id,
                       items=items, minutes=sum(i.minutes for i in items))


@command("training_templates", "Plan templates (for any group, or the template of one weekly slot) and the slots "
         "to choose from.", input=Empty, output=Templates, method="GET", path="/training/templates", tag=TAG)
def training_templates(ctx: Context, _: Empty) -> Templates:
    s = _require(ctx)
    rows = s.scalars(select(TrTemplate).order_by(TrTemplate.name.collate("vh_fold")))
    return Templates(items=[template_out(s, t) for t in rows], slots=_slots(s))


class TemplateSave(In):
    id: int | None = None
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
    note: core.Note = ""
    schedule_id: int | None = None
    items: list[core.ItemIn] = Field(default_factory=list, max_length=core.MAX_ITEMS)


@command("training_template_save", "Add or change a plan template; a template given a weekly slot is offered for "
         "that slot's sessions (one template per slot).", input=TemplateSave, output=TemplateOut, method="POST",
         path="/training/templates", tag=TAG)
def training_template_save(ctx: Context, p: TemplateSave) -> TemplateOut:
    s = _require(ctx)
    t = s.get(TrTemplate, p.id) if p.id is not None else TrTemplate(created_by=ctx.actor)
    if t is None:
        raise NotFound()
    core.check_name(s, TrTemplate.name, p.name, t.id, "tr_template_exists")
    if p.schedule_id is not None:
        if core.schedule_group(s, p.schedule_id) is None:
            raise CommandError("tr_unknown_slot", 400)
        other = s.scalar(select(TrTemplate.id).where(TrTemplate.schedule_id == p.schedule_id,
                                                     TrTemplate.id != (t.id or 0)))
        if other is not None:
            raise CommandError("tr_slot_has_template", 409)
    t.name, t.note, t.schedule_id = p.name, p.note, p.schedule_id
    if t.id is None:
        s.add(t)
    s.flush()
    core.set_items(s, load_settings(s), p.items, template_id=t.id)
    return template_out(s, t)


@command("training_template_delete", "Delete a template; plans made from it keep their copy.", input=ById,
         output=Ok, method="DELETE", path="/training/templates/{id}", tag=TAG)
def training_template_delete(ctx: Context, p: ById) -> Ok:
    s = _require(ctx)
    t = s.get(TrTemplate, p.id)
    if t is None:
        raise NotFound()
    s.delete(t)
    return Ok()


class TemplateFromPlan(In):
    plan_id: int
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]


@command("training_template_from_plan", "Keep a plan as a new template (a copy; the plan stays as it is).",
         input=TemplateFromPlan, output=TemplateOut, method="POST", path="/training/templates/from-plan", tag=TAG)
def training_template_from_plan(ctx: Context, p: TemplateFromPlan) -> TemplateOut:
    s = _require(ctx)
    plan = core.plan_or_404(s, p.plan_id)
    core.check_name(s, TrTemplate.name, p.name, None, "tr_template_exists")
    t = TrTemplate(name=p.name, note=plan.note, created_by=ctx.actor)
    s.add(t)
    s.flush()
    core.copy_items(s, core.items_of(s, plan_id=plan.id), template_id=t.id)
    return template_out(s, t)


# --- sessions and plans ----------------------------------------------------------------------------------------------

class SessionQuery(In):
    first: core.Day
    last: core.Day
    group_id: int | None = None  # None: every group


class SessionRows(Out):
    items: list[core.SessionRow]


@command("training_sessions", "The sessions of a period (from the attendance lists while they are on) with their "
         "plans, and the plans of free times; at most two months at once.", input=SessionQuery, output=SessionRows,
         method="GET", path="/training/sessions", tag=TAG)
def training_sessions(ctx: Context, p: SessionQuery) -> SessionRows:
    s = _require(ctx)
    if p.last < p.first or (p.last - p.first).days > MAX_DAYS:
        raise CommandError("tr_bad_period", 400, MAX_DAYS)
    groups = [p.group_id] if p.group_id is not None else list(s.scalars(select(SportGroup.id)))
    return SessionRows(items=core.session_rows(s, groups, p.first, p.last, ctx.lang))


class PlanQuery(core.SessionRef):
    pass


@command("training_plan", "The plan of a session (or the session's facts and an empty plan), with the coach's "
         "feedback, the participants' answers (from the set number on) and the season's goals of that day.",
         input=PlanQuery, output=core.PlanOut, method="GET", path="/training/plan", tag=TAG)
def training_plan(ctx: Context, p: PlanQuery) -> core.PlanOut:
    s = _require(ctx)
    slot = core.locate(s, p)
    plan = core.plan_at(s, p, slot)
    return core.plan_out(s, plan, ref=p, slot=slot, lang=ctx.lang)


@command("training_plan_get", "One plan by its id.", input=ById, output=core.PlanOut, method="GET",
         path="/training/plans/{id}", tag=TAG)
def training_plan_get(ctx: Context, p: ById) -> core.PlanOut:
    s = _require(ctx)
    return core.plan_out(s, core.plan_or_404(s, p.id), lang=ctx.lang)


class PlanSave(core.PlanSaveBase):
    id: int | None = None
    coach_member_id: int | None = None  # who leads it (a coach or helper of the group that day)


@command("training_plan_save", "Plan a session: its parts (phases with exercises or free text, minutes, notes) and "
         "who leads it. A session of the attendance lists by its slot and day or its record; without them a free "
         "time (times required). A cancelled session takes no new plan, and a session planned meanwhile needs the "
         "plan's id.", input=PlanSave, output=core.PlanOut,
         method="POST", path="/training/plans", tag=TAG)
def training_plan_save(ctx: Context, p: PlanSave) -> core.PlanOut:
    s = _require(ctx)
    plan = core.open_plan(s, p, p.id, ctx.actor, p.start_time, p.end_time)
    if "coach_member_id" in p.model_fields_set:
        if p.coach_member_id is not None and p.coach_member_id != plan.coach_member_id:
            core.check_coach(s, p.coach_member_id, plan.group_id, plan.day)
        plan.coach_member_id = p.coach_member_id
        plan.coach_forgotten = False if p.coach_member_id is not None else plan.coach_forgotten
    plan.note = p.note
    core.set_items(s, load_settings(s), p.items, plan_id=plan.id)
    plan.updated_at = utcnow()
    ctx.audit_target = str(plan.id)
    return core.plan_out(s, plan, lang=ctx.lang)


@command("training_plan_copy", "Fill a session's plan from a template, the plan one week before (the same weekly "
         "slot, else the group's plan of that day) or another plan of the group; a plan with parts is replaced only "
         "when asked.", input=core.CopyIn, output=core.PlanOut, method="POST", path="/training/plans/copy", tag=TAG)
def training_plan_copy(ctx: Context, p: core.CopyIn) -> core.PlanOut:
    s = _require(ctx)
    plan = core.copy_into(s, p, ctx.actor)
    ctx.audit_target = str(plan.id)
    return core.plan_out(s, plan, lang=ctx.lang)


@command("training_plan_delete", "Delete a plan with its feedback and the participants' answers.", input=ById,
         output=Ok, method="DELETE", path="/training/plans/{id}", tag=TAG)
def training_plan_delete(ctx: Context, p: ById) -> Ok:
    s = _require(ctx)
    core.delete_plan(s, core.plan_or_404(s, p.id))
    return Ok()


class PlanShare(In):
    id: int
    shared: bool


@command("training_plan_share", "Open a plan for the participants in the members' area (its parts and exercises, "
         "never notes or feedback), or close it again.", input=PlanShare, output=core.PlanOut, method="PUT",
         path="/training/plans/{id}/shared", tag=TAG)
def training_plan_share(ctx: Context, p: PlanShare) -> core.PlanOut:
    s = _require(ctx)
    plan = core.plan_or_404(s, p.id)
    plan.shared = p.shared
    return core.plan_out(s, plan, lang=ctx.lang)


class FeedbackSave(core.FeedbackIn):
    id: int


@command("training_feedback_save", "The coach's feedback on a held session: rating 1–5, notes, what worked, the "
         "minutes done per part (empty: as planned); `clear` takes the report back.", input=FeedbackSave,
         output=core.PlanOut, method="POST", path="/training/plans/{id}/feedback", tag=TAG)
def training_feedback_save(ctx: Context, p: FeedbackSave) -> core.PlanOut:
    s = _require(ctx)
    plan = core.plan_or_404(s, p.id)
    core.save_feedback(s, plan, p, ctx.actor)
    return core.plan_out(s, plan, lang=ctx.lang)


class LinkMade(Out):
    path: str  # /feedback#<token>: shown once
    plan: core.PlanOut


@command("training_feedback_link", "Open the participants' anonymous feedback for a session: a new short link (an "
         "earlier one stops), from the session's day on until the set days after it. Needs the setting.", input=ById,
         output=LinkMade, method="POST", path="/training/plans/{id}/feedback-link", tag=TAG)
def training_feedback_link(ctx: Context, p: ById) -> LinkMade:
    s = _require(ctx)
    plan = core.plan_or_404(s, p.id)
    path = core.open_feedback_link(s, plan, load_settings(s))
    return LinkMade(path=path, plan=core.plan_out(s, plan, lang=ctx.lang))


@command("training_feedback_link_close", "Close the participants' link of a session; answers given stay.",
         input=ById, output=core.PlanOut, method="DELETE", path="/training/plans/{id}/feedback-link", tag=TAG)
def training_feedback_link_close(ctx: Context, p: ById) -> core.PlanOut:
    s = _require(ctx)
    plan = core.plan_or_404(s, p.id)
    core.close_feedback_link(s, plan)
    return core.plan_out(s, plan, lang=ctx.lang)


# --- the season ------------------------------------------------------------------------------------------------------

class CycleQuery(In):
    group_id: int | None = None


class Cycles(Out):
    items: list[core.CycleOut]


@command("training_cycles", "The season plan: macro cycles of a group (or of all) with the meso cycles inside and "
         "their goals.", input=CycleQuery, output=Cycles, method="GET", path="/training/cycles", tag=TAG)
def training_cycles(ctx: Context, p: CycleQuery) -> Cycles:
    s = _require(ctx)
    q = select(TrCycle).order_by(TrCycle.group_id, TrCycle.first_day, TrCycle.kind != "macro", TrCycle.id)
    if p.group_id is not None:
        q = q.where(TrCycle.group_id == p.group_id)
    return Cycles(items=[core.cycle_out(c) for c in s.scalars(q)])


class CycleSave(In):
    id: int | None = None
    group_id: int
    parent_id: int | None = None  # a meso cycle's macro cycle
    kind: Literal["macro", "meso"]
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
    first_day: core.Day
    last_day: core.Day
    goals: core.Note = ""


def check_cycle(s: Session, p: CycleSave) -> None:
    core.group_or_400(s, p.group_id)
    if p.last_day < p.first_day:
        raise CommandError("tr_bad_cycle", 400)
    if (p.kind == "meso") != (p.parent_id is not None):
        raise CommandError("tr_cycle_parent", 400)
    if p.parent_id is not None:
        parent = s.get(TrCycle, p.parent_id)
        if parent is None or parent.kind != "macro" or parent.group_id != p.group_id or not rules.inside(
                p.first_day, p.last_day, date.fromisoformat(parent.first_day), date.fromisoformat(parent.last_day)):
            raise CommandError("tr_cycle_parent", 400)
    siblings = s.scalars(select(TrCycle).where(TrCycle.group_id == p.group_id, TrCycle.kind == p.kind,
                                               TrCycle.id != (p.id or 0)))
    for c in siblings:
        if c.parent_id == p.parent_id and rules.overlaps(p.first_day, p.last_day, date.fromisoformat(c.first_day),
                                                         date.fromisoformat(c.last_day)):
            raise CommandError("tr_cycle_overlap", 409, c.name)
    if p.kind == "macro" and p.id is not None:
        for child in s.scalars(select(TrCycle).where(TrCycle.parent_id == p.id)):
            if not rules.inside(date.fromisoformat(child.first_day), date.fromisoformat(child.last_day),
                                p.first_day, p.last_day):
                raise CommandError("tr_cycle_children", 409, child.name)


@command("training_cycle_save", "Add or change a cycle of a group's season: a macro cycle (that cycles of the same "
         "group do not overlap) or a meso cycle inside one, with goals.", input=CycleSave, output=core.CycleOut,
         method="POST", path="/training/cycles", tag=TAG)
def training_cycle_save(ctx: Context, p: CycleSave) -> core.CycleOut:
    s = _require(ctx)
    c = s.get(TrCycle, p.id) if p.id is not None else TrCycle()
    if c is None:
        raise NotFound()
    if c.id is not None and (c.group_id != p.group_id or c.kind != p.kind):
        raise CommandError("tr_cycle_parent", 400)
    check_cycle(s, p)
    c.group_id, c.parent_id, c.kind, c.name = p.group_id, p.parent_id, p.kind, p.name
    c.first_day, c.last_day, c.goals = p.first_day.isoformat(), p.last_day.isoformat(), p.goals
    if c.id is None:
        s.add(c)
    s.flush()
    return core.cycle_out(c)


@command("training_cycle_delete", "Delete a cycle (a macro cycle with its meso cycles).", input=ById, output=Ok,
         method="DELETE", path="/training/cycles/{id}", tag=TAG)
def training_cycle_delete(ctx: Context, p: ById) -> Ok:
    s = _require(ctx)
    c = s.get(TrCycle, p.id)
    if c is None:
        raise NotFound()
    s.execute(delete(TrCycle).where(TrCycle.parent_id == c.id))
    s.delete(c)
    return Ok()

