"""ORM classes of the training plan (tables in `schema.py`). Days as yyyy-mm-dd, times as the club's wall-clock
"HH:MM" (like the attendance lists), durations in whole minutes."""

from sqlalchemy import ForeignKey, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from ..models import Base, utcnow


class TrExercise(Base):
    """An exercise of the library. `tags` and `links` are JSON lists; `description` is Markdown, rendered by the
    website's renderer (no raw HTML, no pictures from other sites); videos only as links."""

    __tablename__ = "tr_exercise"
    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column(unique=True)
    description: Mapped[str] = mapped_column(default="")
    minutes: Mapped[int | None] = mapped_column(default=None)  # usual duration
    intensity: Mapped[str] = mapped_column(default="")  # "" | low | medium | high
    equipment: Mapped[str] = mapped_column(default="")
    min_age: Mapped[int | None] = mapped_column(default=None)
    max_age: Mapped[int | None] = mapped_column(default=None)
    category: Mapped[str] = mapped_column(default="")  # a key of the settings' list (warmup, technique …) or a name
    tags: Mapped[str] = mapped_column(default="[]")
    links: Mapped[str] = mapped_column(default="[]")
    department_id: Mapped[int | None] = mapped_column(ForeignKey("department.id", ondelete="SET NULL"), default=None)
    discipline_id: Mapped[int | None] = mapped_column(ForeignKey("comp_discipline.id", ondelete="SET NULL"),
                                                      default=None)
    picture_file_id: Mapped[int | None] = mapped_column(ForeignKey("stored_file.id", ondelete="SET NULL"),
                                                        default=None)
    active: Mapped[bool] = mapped_column(default=True)
    created_by: Mapped[str] = mapped_column(default="")
    created_at: Mapped[str] = mapped_column(default=utcnow)
    updated_at: Mapped[str] = mapped_column(default=utcnow, onupdate=utcnow)


class TrTemplate(Base):
    """A reusable plan; `schedule_id` makes it the template of one weekly slot of the attendance plan."""

    __tablename__ = "tr_template"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(unique=True)
    note: Mapped[str] = mapped_column(default="")
    department_id: Mapped[int | None] = mapped_column(ForeignKey("department.id", ondelete="SET NULL"), default=None)
    schedule_id: Mapped[int | None] = mapped_column(ForeignKey("att_schedule.id", ondelete="SET NULL"), default=None)
    created_by: Mapped[str] = mapped_column(default="")
    created_at: Mapped[str] = mapped_column(default=utcnow)
    updated_at: Mapped[str] = mapped_column(default=utcnow, onupdate=utcnow)


class TrPlan(Base):
    """The plan of one session of a group, with the coach's feedback. Linked to a weekly slot and day, to an added
    session of the attendance lists, or free (only group, day and times)."""

    __tablename__ = "tr_plan"
    __table_args__ = (UniqueConstraint("schedule_id", "day"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    group_id: Mapped[int] = mapped_column(ForeignKey("sport_group.id", ondelete="CASCADE"))
    day: Mapped[str]
    schedule_id: Mapped[int | None] = mapped_column(ForeignKey("att_schedule.id", ondelete="SET NULL"), default=None)
    session_id: Mapped[int | None] = mapped_column(ForeignKey("att_session.id", ondelete="SET NULL"), unique=True,
                                                   default=None)
    start_time: Mapped[str]
    end_time: Mapped[str]
    note: Mapped[str] = mapped_column(default="")
    coach_member_id: Mapped[int | None] = mapped_column(ForeignKey("member.id", ondelete="SET NULL"), default=None)
    coach_forgotten: Mapped[bool] = mapped_column(default=False)  # the coach was deleted for good
    rating: Mapped[int | None] = mapped_column(default=None)  # the coach's 1–5
    feedback_note: Mapped[str] = mapped_column(default="")
    feedback_worked: Mapped[str] = mapped_column(default="")
    feedback_at: Mapped[str | None] = mapped_column(default=None)  # set: the coach reported the session
    feedback_by: Mapped[str] = mapped_column(default="")  # actor
    feedback_link_id: Mapped[int | None] = mapped_column(ForeignKey("personal_link.id", ondelete="SET NULL"),
                                                         default=None)
    created_by: Mapped[str] = mapped_column(default="")
    created_at: Mapped[str] = mapped_column(default=utcnow)
    updated_at: Mapped[str] = mapped_column(default=utcnow, onupdate=utcnow)


class TrItem(Base):
    """One part of a plan or a template: an exercise (or free text) in a phase, with minutes."""

    __tablename__ = "tr_item"
    id: Mapped[int] = mapped_column(primary_key=True)
    plan_id: Mapped[int | None] = mapped_column(ForeignKey("tr_plan.id", ondelete="CASCADE"), default=None)
    template_id: Mapped[int | None] = mapped_column(ForeignKey("tr_template.id", ondelete="CASCADE"), default=None)
    sort: Mapped[int] = mapped_column(default=0)
    phase: Mapped[str] = mapped_column(default="")
    exercise_id: Mapped[int | None] = mapped_column(ForeignKey("tr_exercise.id", ondelete="SET NULL"), default=None)
    title: Mapped[str] = mapped_column(default="")
    minutes: Mapped[int] = mapped_column(default=0)
    done_minutes: Mapped[int | None] = mapped_column(default=None)  # None: as planned (once feedback is given)
    note: Mapped[str] = mapped_column(default="")


class TrCycle(Base):
    """A part of a group's season: a macro cycle, or a meso cycle inside one (`parent_id`), with its goals."""

    __tablename__ = "tr_cycle"
    id: Mapped[int] = mapped_column(primary_key=True)
    group_id: Mapped[int] = mapped_column(ForeignKey("sport_group.id", ondelete="CASCADE"))
    parent_id: Mapped[int | None] = mapped_column(ForeignKey("tr_cycle.id", ondelete="CASCADE"), default=None)
    kind: Mapped[str]  # macro | meso
    name: Mapped[str]
    first_day: Mapped[str]
    last_day: Mapped[str]
    goals: Mapped[str] = mapped_column(default="")
    created_at: Mapped[str] = mapped_column(default=utcnow)


class TrAnswer(Base):
    """An anonymous answer of a participant (or parent): no name, no address, no time of day."""

    __tablename__ = "tr_answer"
    __table_args__ = (UniqueConstraint("plan_id", "device_hash"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    plan_id: Mapped[int] = mapped_column(ForeignKey("tr_plan.id", ondelete="CASCADE"))
    device_hash: Mapped[str]
    rating: Mapped[int]
    comment: Mapped[str] = mapped_column(default="")
    created_on: Mapped[str]
