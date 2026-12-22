"""ORM classes of the attendance lists (tables in `schema.py`)."""

from sqlalchemy import ForeignKey, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from ..models import Base, utcnow


class AttSchedule(Base):
    """A group's recurring training: every week on `weekday` (0 Monday … 6 Sunday) from `start_time` to `end_time`
    (local wall-clock times "HH:MM", so summer time changes nothing), from `valid_from` until `valid_until`."""

    __tablename__ = "att_schedule"
    id: Mapped[int] = mapped_column(primary_key=True)
    group_id: Mapped[int] = mapped_column(ForeignKey("sport_group.id", ondelete="CASCADE"))
    weekday: Mapped[int]
    start_time: Mapped[str]
    end_time: Mapped[str]
    place: Mapped[str] = mapped_column(default="")
    valid_from: Mapped[str]
    valid_until: Mapped[str | None] = mapped_column(default=None)
    created_at: Mapped[str] = mapped_column(default=utcnow)


class AttBreak(Base):
    """Days without scheduled training (holidays, the hall closed): for one group, or for all (`group_id` None)."""

    __tablename__ = "att_break"
    id: Mapped[int] = mapped_column(primary_key=True)
    group_id: Mapped[int | None] = mapped_column(ForeignKey("sport_group.id", ondelete="CASCADE"), default=None)
    first_day: Mapped[str]
    last_day: Mapped[str]
    label: Mapped[str] = mapped_column(default="")


class AttSession(Base):
    """A training session that has a record: attendance was entered, it was cancelled or changed, or it was added
    by hand (`schedule_id` None). Planned sessions of a schedule without any of that exist only virtually
    (`plan.py`)."""

    __tablename__ = "att_session"
    __table_args__ = (UniqueConstraint("schedule_id", "day"), UniqueConstraint("group_id", "client_key"))
    id: Mapped[int] = mapped_column(primary_key=True)
    group_id: Mapped[int] = mapped_column(ForeignKey("sport_group.id", ondelete="RESTRICT"))
    schedule_id: Mapped[int | None] = mapped_column(ForeignKey("att_schedule.id", ondelete="SET NULL"),
                                                    default=None)
    day: Mapped[str]
    start_time: Mapped[str]
    end_time: Mapped[str]
    place: Mapped[str] = mapped_column(default="")
    cancelled: Mapped[bool] = mapped_column(default=False)
    # who cancelled it (actor; "" for a break of the plan): a coach cannot hold a session the board cancelled
    cancelled_by: Mapped[str] = mapped_column(default="")
    note: Mapped[str] = mapped_column(default="")
    # a key the coach's phone chose for a session it added (offline queue): sending it twice adds it once
    client_key: Mapped[str | None] = mapped_column(default=None)
    created_by: Mapped[str]
    created_at: Mapped[str] = mapped_column(default=utcnow)
    updated_at: Mapped[str] = mapped_column(default=utcnow, onupdate=utcnow)


class AttEntry(Base):
    """One person at one session: present, excused or absent, as participant, coach or helper. `member_id` None:
    the member was deleted; the row stays, nameless, so counts (and later coach payments) keep their history."""

    __tablename__ = "att_entry"
    __table_args__ = (UniqueConstraint("session_id", "member_id"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    session_id: Mapped[int] = mapped_column(ForeignKey("att_session.id", ondelete="CASCADE"))
    member_id: Mapped[int | None] = mapped_column(ForeignKey("member.id", ondelete="SET NULL"), default=None)
    role: Mapped[str]  # participant | coach | helper
    status: Mapped[str]  # present | excused | absent
    recorded_by: Mapped[str]
    recorded_at: Mapped[str] = mapped_column(default=utcnow)


class AttAbsence(Base):
    """Told ahead in the members' area: this member will not come to this session (a weekly slot on a day, or an added
    session). No reason is asked. It is no attendance: the coach sees it on the list and enters who was there."""

    __tablename__ = "att_absence"
    __table_args__ = (UniqueConstraint("member_id", "schedule_id", "day"), UniqueConstraint("member_id", "session_id"))
    id: Mapped[int] = mapped_column(primary_key=True)
    member_id: Mapped[int] = mapped_column(ForeignKey("member.id", ondelete="CASCADE"))
    group_id: Mapped[int] = mapped_column(ForeignKey("sport_group.id", ondelete="CASCADE"))
    schedule_id: Mapped[int | None] = mapped_column(ForeignKey("att_schedule.id", ondelete="CASCADE"), default=None)
    session_id: Mapped[int | None] = mapped_column(ForeignKey("att_session.id", ondelete="CASCADE"), default=None)
    day: Mapped[str]
    created_at: Mapped[str] = mapped_column(default=utcnow)
