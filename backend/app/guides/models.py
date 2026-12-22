"""ORM classes of the guided procedures (tables in `schema.py`)."""

from sqlalchemy import ForeignKey
from sqlalchemy.orm import Mapped, mapped_column

from ..models import Base, utcnow


class GuideRun(Base):
    """A procedure under way (`finished_on` None) or finished."""

    __tablename__ = "guide_run"
    id: Mapped[int] = mapped_column(primary_key=True)
    kind: Mapped[str]  # setup | coach_new | coach_change | board_change
    marks: Mapped[str] = mapped_column(default="{}")  # JSON: step -> {"state": done | skipped, "by": …, "on": day}
    groups: Mapped[str] = mapped_column(default="[]")  # JSON: ids of the groups taken on or handed over in this run
    created_by: Mapped[str] = mapped_column(default="")
    created_at: Mapped[str] = mapped_column(default=utcnow)
    updated_at: Mapped[str] = mapped_column(default=utcnow)
    finished_on: Mapped[str | None] = mapped_column(default=None)


class GuidePerson(Base):
    """A member a run is about; `leaving`: hands over, `joining`: takes over or is new."""

    __tablename__ = "guide_person"
    run_id: Mapped[int] = mapped_column(ForeignKey("guide_run.id", ondelete="CASCADE"), primary_key=True)
    member_id: Mapped[int] = mapped_column(ForeignKey("member.id", ondelete="CASCADE"), primary_key=True)
    side: Mapped[str]  # leaving | joining
