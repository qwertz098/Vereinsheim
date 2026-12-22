"""The training part of the coach's link (app/coachlinks.py): the sessions of the groups the member leads today, from
`coach_days_back` days ago to `coach_days_ahead` days ahead, with their plans; planning them (exercises of the
library, free parts, a template, the week before), the feedback after a session and, where the club allows it, the
participants' anonymous link.

Online only (decisions 2026-12-21): plans are written at home or in the hall before training; the attendance's queue
for unsent entries is not used here. A plan saved without network fails visibly and stays on the screen.
Scope as in the attendance lists: groups led today (`coachlinks.Coach.training_groups`); a coach becomes the leader of
the plans they make. Coaches see the library, never the statistics of other coaches.
"""

import base64
from datetime import date, timedelta

from pydantic import Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .. import coachlinks, filestore, modules
from ..coachlinks import CoachIn
from ..commands import CommandError, Context, command
from ..dates import today
from ..models import StoredFile, utcnow
from ..schemas import Out
from . import core
from .admin import ExerciseQuery
from .models import TrItem, TrTemplate
from .settings import TrainingSettings
from .settings import load as load_settings

TAG = "training"


def _coach(ctx: Context, p: CoachIn) -> tuple[coachlinks.Coach, TrainingSettings]:
    modules.require(ctx, "training")
    coach = coachlinks.resolve(ctx, p.token, p.pin)
    if not coach.training_groups:
        raise CommandError("module_off", 409, "training")
    cfg = load_settings(ctx.session)
    if not cfg.coach_access:
        raise CommandError("tr_coach_off", 403)
    return coach, cfg


def _own(coach: coachlinks.Coach, group_id: int) -> None:
    if group_id not in coach.training_groups:
        raise CommandError("tr_not_own_group", 403)


def _window(cfg: TrainingSettings, day: date) -> None:
    t = today()
    if day < t - timedelta(days=cfg.coach_days_back) or day > t + timedelta(days=cfg.coach_days_ahead):
        raise CommandError("tr_coach_window", 403, cfg.coach_days_back, cfg.coach_days_ahead)


class TemplateChoice(Out):
    id: int
    name: str
    minutes: int


def template_choices(s: Session) -> list[TemplateChoice]:
    minutes = dict(s.execute(select(TrItem.template_id, func.sum(TrItem.minutes))
                             .where(TrItem.template_id.is_not(None)).group_by(TrItem.template_id)).all())
    return [TemplateChoice(id=t.id, name=t.name, minutes=int(minutes.get(t.id) or 0))
            for t in s.scalars(select(TrTemplate).order_by(TrTemplate.name.collate("vh_fold")))]


class CoachTraining(Out):
    items: list[core.SessionRow]
    templates: list[TemplateChoice]
    phases: list[str]
    days_back: int
    days_ahead: int
    participant_feedback: bool
    feedback_who: str
    feedback_min_age: int


@command("coach_training", "The sessions of the coach's groups (the set days back and ahead) with their plans, and "
         "the lists for planning.", input=CoachIn, output=CoachTraining, method="POST", path="/public/coach/training",
         access="link", tag=TAG, write=False, audit=True)
def coach_training(ctx: Context, p: CoachIn) -> CoachTraining:
    s = ctx.session
    coach, cfg = _coach(ctx, p)
    t = today()
    rows = core.session_rows(s, list(coach.training_groups), t - timedelta(days=cfg.coach_days_back),
                             t + timedelta(days=cfg.coach_days_ahead), ctx.lang)
    return CoachTraining(items=rows, templates=template_choices(s), phases=cfg.phases,
                         days_back=cfg.coach_days_back, days_ahead=cfg.coach_days_ahead,
                         participant_feedback=cfg.participant_feedback, feedback_who=cfg.feedback_who,
                         feedback_min_age=cfg.feedback_min_age)


class CoachPlanIn(CoachIn, core.SessionRef):
    plan_id: int | None = None  # a free plan (no session of the attendance lists)


def _plan_for(s: Session, coach: coachlinks.Coach, cfg: TrainingSettings, p: CoachPlanIn
              ) -> tuple[core.TrPlan | None, core.Slot | None]:
    _own(coach, p.group_id)
    _window(cfg, p.day)
    if p.plan_id is not None:
        plan = core.plan_or_404(s, p.plan_id)
        if plan.group_id != p.group_id or plan.day != p.day.isoformat():
            raise CommandError("tr_plan_moved", 409)
        return plan, core.slot_of(s, plan)
    slot = core.locate(s, p)
    return core.plan_at(s, p, slot), slot


@command("coach_training_plan", "The plan of a session of the coach's groups (or an empty one), with the season's "
         "goals and the participants' answers.", input=CoachPlanIn, output=core.PlanOut, method="POST",
         path="/public/coach/training/plan", access="link", tag=TAG, write=False, audit=True)
def coach_training_plan(ctx: Context, p: CoachPlanIn) -> core.PlanOut:
    s = ctx.session
    coach, cfg = _coach(ctx, p)
    plan, slot = _plan_for(s, coach, cfg, p)
    return core.plan_out(s, plan, ref=p, slot=slot, lang=ctx.lang)


class CoachPlanSave(CoachIn, core.PlanSaveBase):
    plan_id: int | None = None


@command("coach_training_plan_save", "Plan a session of the coach's groups (within the set days); the coach becomes "
         "its leader if it has none.", input=CoachPlanSave, output=core.PlanOut, method="POST",
         path="/public/coach/training/plan/save", access="link", tag=TAG)
def coach_training_plan_save(ctx: Context, p: CoachPlanSave) -> core.PlanOut:
    s = ctx.session
    coach, cfg = _coach(ctx, p)
    _own(coach, p.group_id)
    _window(cfg, p.day)
    plan = core.open_plan(s, p, p.plan_id, ctx.actor, p.start_time, p.end_time)
    if plan.coach_member_id is None and not plan.coach_forgotten:
        plan.coach_member_id = coach.member.id
    plan.note = p.note
    core.set_items(s, cfg, p.items, plan_id=plan.id)
    plan.updated_at = utcnow()
    ctx.audit_target = str(plan.id)
    return core.plan_out(s, plan, lang=ctx.lang)


class CoachCopyIn(CoachIn, core.CopyIn):
    pass


@command("coach_training_plan_copy", "Fill a session's plan of the coach's groups from a template, the week before "
         "or another plan of the group.", input=CoachCopyIn, output=core.PlanOut, method="POST",
         path="/public/coach/training/plan/copy", access="link", tag=TAG)
def coach_training_plan_copy(ctx: Context, p: CoachCopyIn) -> core.PlanOut:
    s = ctx.session
    coach, cfg = _coach(ctx, p)
    _own(coach, p.group_id)
    _window(cfg, p.day)
    plan = core.copy_into(s, p, ctx.actor)
    if plan.coach_member_id is None and not plan.coach_forgotten:
        plan.coach_member_id = coach.member.id
    ctx.audit_target = str(plan.id)
    return core.plan_out(s, plan, lang=ctx.lang)


class CoachShareIn(CoachIn):
    plan_id: int
    shared: bool


@command("coach_training_plan_share", "Open a plan of the own groups for the participants in the members' area (its "
         "parts and exercises, never notes or feedback), or close it again.", input=CoachShareIn, output=core.PlanOut,
         method="POST", path="/public/coach/training/plan/share", access="link", tag=TAG)
def coach_training_plan_share(ctx: Context, p: CoachShareIn) -> core.PlanOut:
    s = ctx.session
    coach, cfg = _coach(ctx, p)
    plan = _own_plan(s, coach, cfg, p.plan_id)
    plan.shared = p.shared
    ctx.audit_target = str(plan.id)
    return core.plan_out(s, plan, lang=ctx.lang)


class CoachFeedbackIn(CoachIn, core.FeedbackIn):
    plan_id: int


def _own_plan(s: Session, coach: coachlinks.Coach, cfg: TrainingSettings, plan_id: int) -> core.TrPlan:
    plan = core.plan_or_404(s, plan_id)
    _own(coach, plan.group_id)
    _window(cfg, date.fromisoformat(plan.day))
    return plan


@command("coach_training_feedback", "The coach's feedback on a held session of the own groups: rating, notes, what "
         "worked, minutes done per part.", input=CoachFeedbackIn, output=core.PlanOut, method="POST",
         path="/public/coach/training/feedback", access="link", tag=TAG)
def coach_training_feedback(ctx: Context, p: CoachFeedbackIn) -> core.PlanOut:
    s = ctx.session
    coach, cfg = _coach(ctx, p)
    plan = _own_plan(s, coach, cfg, p.plan_id)
    core.save_feedback(s, plan, p, ctx.actor)
    ctx.audit_target = str(plan.id)
    return core.plan_out(s, plan, lang=ctx.lang)


class CoachLinkIn(CoachIn):
    plan_id: int
    close: bool = False


class CoachLinkOut(Out):
    path: str  # "" when closed
    plan: core.PlanOut


@command("coach_training_feedback_link", "Open (a new link; the earlier one stops) or close the participants' "
         "anonymous feedback of a session of the own groups, if the club allows it.", input=CoachLinkIn,
         output=CoachLinkOut, method="POST", path="/public/coach/training/feedback-link", access="link", tag=TAG)
def coach_training_feedback_link(ctx: Context, p: CoachLinkIn) -> CoachLinkOut:
    s = ctx.session
    coach, cfg = _coach(ctx, p)
    plan = _own_plan(s, coach, cfg, p.plan_id)
    path = ""
    if p.close:
        core.close_feedback_link(s, plan)
    else:
        path = core.open_feedback_link(s, plan, cfg)
    ctx.audit_target = str(plan.id)
    return CoachLinkOut(path=path, plan=core.plan_out(s, plan, lang=ctx.lang))


class CoachExerciseQuery(CoachIn, ExerciseQuery):
    pass


class CoachExercises(Out):
    items: list[core.ExerciseRow]


@command("coach_training_exercises", "The exercise library (exercises in use), searched like in the "
         "administration.", input=CoachExerciseQuery, output=CoachExercises, method="POST",
         path="/public/coach/training/exercises", access="link", tag=TAG, write=False, audit=True)
def coach_training_exercises(ctx: Context, p: CoachExerciseQuery) -> CoachExercises:
    s = ctx.session
    _coach(ctx, p)
    rows = core.search_exercises(s, q=p.q, category=p.category, tag=p.tag, age=p.age, department_id=p.department_id,
                                 limit=p.limit, lang=ctx.lang)
    return CoachExercises(items=core.exercise_rows(s, rows))


class CoachExerciseIn(CoachIn):
    id: int


class CoachExercise(core.ExerciseOut):
    picture_data: str = Field(default="")  # data: URL of the picture (a POST cannot be an <img> address)


@command("coach_training_exercise", "One exercise of the library with its picture.", input=CoachExerciseIn,
         output=CoachExercise, method="POST", path="/public/coach/training/exercise", access="link", tag=TAG,
         write=False, audit=True)
def coach_training_exercise(ctx: Context, p: CoachExerciseIn) -> CoachExercise:
    s = ctx.session
    _coach(ctx, p)
    e = core.exercise_or_404(s, p.id)
    data = ""
    row = s.get(StoredFile, e.picture_file_id) if e.picture_file_id else None
    if row is not None:
        data = f"data:{row.media_type};base64,{base64.b64encode(filestore.read(row)).decode()}"
    return CoachExercise(**core.exercise_outs(s, [e])[0].model_dump(), picture_data=data)
