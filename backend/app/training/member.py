"""Plans in the members' area: only those a coach or the board opened (`TrPlan.shared`), only for sessions of groups
the person was in on that day, and of them only the parts and their exercises: no notes, no feedback, no ratings.
They are reached from the training page (`attendance/member.py`)."""

from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import modules
from ..commands import Context, FileResult, NotFound, command
from ..memberarea import access
from ..models import SportGroup
from ..schemas import In, Out
from . import core
from .admin import picture_file
from .models import TrExercise, TrPlan

TAG = "training"


def shared_plans(s: Session, group_ids: list[int], first: str, last: str) -> list[TrPlan]:
    return list(s.scalars(select(TrPlan).where(TrPlan.shared.is_(True), TrPlan.group_id.in_(group_ids),
                                               TrPlan.day >= first, TrPlan.day <= last)))


class MyPlanIn(In):
    member_id: int
    plan_id: int


class MyPart(Out):
    phase: str
    title: str
    minutes: int
    exercise_id: int | None
    description_html: str
    equipment: str
    links: list[str]
    picture_version: int  # 0: no picture


class MyPlan(Out):
    id: int
    group_name: str
    day: str
    start_time: str
    end_time: str
    minutes: int
    parts: list[MyPart]


def _plan(ctx: Context, member_id: int, plan_id: int) -> TrPlan:
    from ..attendance.member import groups_between, in_group

    modules.require(ctx, "training")
    m = access.viewer(ctx).person(member_id)
    plan = ctx.session.get(TrPlan, plan_id)
    if plan is None or not plan.shared:
        raise NotFound()
    day = date.fromisoformat(plan.day)
    if not in_group(groups_between(ctx.session, m, day, day), plan.group_id, plan.day):
        raise NotFound()
    return plan


@command("my_training_plan", "A plan opened for the participants: its parts with their exercises.", input=MyPlanIn,
         output=MyPlan, method="GET", path="/public/my/training/{member_id}/plans/{plan_id}", access="member",
         tag=TAG)
def my_training_plan(ctx: Context, p: MyPlanIn) -> MyPlan:
    plan = _plan(ctx, p.member_id, p.plan_id)
    s = ctx.session
    items = core.items_of(s, plan_id=plan.id)
    exercises = {e.id: e for e in core.exercise_outs(s, list(s.scalars(select(TrExercise).where(
        TrExercise.id.in_([i.exercise_id for i in items if i.exercise_id is not None])))))}
    slot = core.slot_of(s, plan)
    group = s.get(SportGroup, plan.group_id)
    parts = []
    for i in items:
        e = exercises.get(i.exercise_id or 0)
        parts.append(MyPart(phase=i.phase, title=i.title, minutes=i.minutes, exercise_id=i.exercise_id,
                            description_html=e.description_html if e else "", equipment=e.equipment if e else "",
                            links=e.links if e else [], picture_version=e.picture_version if e else 0))
    return MyPlan(id=plan.id, group_name=group.name if group else "", day=plan.day,
                  start_time=slot.start_time if slot else plan.start_time,
                  end_time=slot.end_time if slot else plan.end_time, minutes=sum(i.minutes for i in items),
                  parts=parts)


class MyPictureIn(MyPlanIn):
    exercise_id: int
    v: str = ""  # the version in the address (changes with the picture)


@command("my_training_picture", "The picture of an exercise in a plan opened for the participants.", input=MyPictureIn,
         output=None, method="GET", path="/public/my/training/{member_id}/plans/{plan_id}/pictures/{exercise_id}",
         access="member", tag=TAG)
def my_training_picture(ctx: Context, p: MyPictureIn) -> FileResult:
    plan = _plan(ctx, p.member_id, p.plan_id)
    s = ctx.session
    if p.exercise_id not in {i.exercise_id for i in core.items_of(s, plan_id=plan.id)}:
        raise NotFound()
    return picture_file(s, core.exercise_or_404(s, p.exercise_id))
