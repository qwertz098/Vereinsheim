"""ORM classes of the work hours (tables in `schema.py`). Days as yyyy-mm-dd, times as hh:mm, hours as whole minutes,
amounts in minor units of the club's currency."""

from sqlalchemy import ForeignKey, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from ..models import Base, utcnow


class WhTask(Base):
    """A festival, a working day or any job members help with (`day` to `end_day`)."""

    __tablename__ = "wh_task"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str]
    day: Mapped[str]
    end_day: Mapped[str | None] = mapped_column(default=None)
    place: Mapped[str] = mapped_column(default="")
    note: Mapped[str] = mapped_column(default="")
    # confirms the helpers' hours of every shift without a lead of its own, through their helper or coach link
    lead_member_id: Mapped[int | None] = mapped_column(ForeignKey("member.id", ondelete="SET NULL"), default=None)
    open: Mapped[bool] = mapped_column(default=True)  # members sign up through their helper link
    created_by: Mapped[str] = mapped_column(default="")
    created_at: Mapped[str] = mapped_column(default=utcnow)
    updated_at: Mapped[str] = mapped_column(default=utcnow, onupdate=utcnow)


class WhSlot(Base):
    """A shift: `needed` helpers on `day` from `start_time` to `end_time`; each one done counts `minutes`."""

    __tablename__ = "wh_slot"
    id: Mapped[int] = mapped_column(primary_key=True)
    task_id: Mapped[int] = mapped_column(ForeignKey("wh_task.id", ondelete="CASCADE"))
    label: Mapped[str] = mapped_column(default="")
    day: Mapped[str]
    start_time: Mapped[str]
    end_time: Mapped[str]
    needed: Mapped[int]
    minutes: Mapped[int]
    lead_member_id: Mapped[int | None] = mapped_column(ForeignKey("member.id", ondelete="SET NULL"), default=None)
    created_at: Mapped[str] = mapped_column(default=utcnow)


class WhSignup(Base):
    """A member on a shift (`signed`) or on its waiting list (`waiting`, in the order they came)."""

    __tablename__ = "wh_signup"
    __table_args__ = (UniqueConstraint("slot_id", "member_id"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    slot_id: Mapped[int] = mapped_column(ForeignKey("wh_slot.id", ondelete="CASCADE"))
    member_id: Mapped[int] = mapped_column(ForeignKey("member.id", ondelete="CASCADE"))
    state: Mapped[str] = mapped_column(default="signed")  # signed | waiting
    outcome: Mapped[str] = mapped_column(default="")  # "" | done (hours booked) | absent
    via: Mapped[str] = mapped_column(default="board")  # board | link
    created_by: Mapped[str] = mapped_column(default="")
    created_at: Mapped[str] = mapped_column(default=utcnow)


class WhBooking(Base):
    """Hours a member did, counted in the year of `day`."""

    __tablename__ = "wh_booking"
    id: Mapped[int] = mapped_column(primary_key=True)
    member_id: Mapped[int] = mapped_column(ForeignKey("member.id", ondelete="CASCADE"))
    day: Mapped[str]
    year: Mapped[int]
    minutes: Mapped[int]
    task_id: Mapped[int | None] = mapped_column(ForeignKey("wh_task.id", ondelete="SET NULL"), default=None)
    signup_id: Mapped[int | None] = mapped_column(ForeignKey("wh_signup.id", ondelete="SET NULL"), unique=True,
                                                  default=None)
    note: Mapped[str] = mapped_column(default="")
    state: Mapped[str] = mapped_column(default="booked")  # booked | proposed (reported by the member)
    created_by: Mapped[str] = mapped_column(default="")
    created_at: Mapped[str] = mapped_column(default=utcnow)
    confirmed_by: Mapped[str] = mapped_column(default="")


class WhExemption(Base):
    """What a member owes in `year`, set by the board instead of the rules (0: exempt)."""

    __tablename__ = "wh_exemption"
    member_id: Mapped[int] = mapped_column(ForeignKey("member.id", ondelete="CASCADE"), primary_key=True)
    year: Mapped[int] = mapped_column(primary_key=True)
    minutes: Mapped[int]
    reason: Mapped[str] = mapped_column(default="")
    created_by: Mapped[str] = mapped_column(default="")
    created_at: Mapped[str] = mapped_column(default=utcnow)


class WhClose(Base):
    """A closed year: the rate per missing hour and the total charged."""

    __tablename__ = "wh_close"
    year: Mapped[int] = mapped_column(primary_key=True)
    rate: Mapped[int]
    currency: Mapped[str]
    total: Mapped[int] = mapped_column(default=0)
    closed_by: Mapped[str] = mapped_column(default="")
    closed_at: Mapped[str] = mapped_column(default=utcnow)


class WhCharge(Base):
    """One account of a closed year: owed, done and missing minutes, the amount and its further claim."""

    __tablename__ = "wh_charge"
    id: Mapped[int] = mapped_column(primary_key=True)
    year: Mapped[int] = mapped_column(ForeignKey("wh_close.year", ondelete="CASCADE"))
    member_id: Mapped[int | None] = mapped_column(ForeignKey("member.id", ondelete="SET NULL"), default=None)
    family_id: Mapped[int | None] = mapped_column(ForeignKey("family.id", ondelete="SET NULL"), default=None)
    name: Mapped[str] = mapped_column(default="")
    owed: Mapped[int]
    done: Mapped[int]
    missing: Mapped[int]
    amount: Mapped[int]
    capped: Mapped[bool] = mapped_column(default=False)  # the family's sum was above the cap
    claim_id: Mapped[int | None] = mapped_column(ForeignKey("fee_claim.id", ondelete="SET NULL"), default=None)


class WhChargePerson(Base):
    """A person of a closed account as they stood at the close (without the name once they are deleted for good)."""

    __tablename__ = "wh_charge_person"
    id: Mapped[int] = mapped_column(primary_key=True)
    charge_id: Mapped[int] = mapped_column(ForeignKey("wh_charge.id", ondelete="CASCADE"))
    member_id: Mapped[int | None] = mapped_column(ForeignKey("member.id", ondelete="SET NULL"), default=None)
    name: Mapped[str] = mapped_column(default="")
    owed: Mapped[int]
    why: Mapped[str]
    months: Mapped[int]
    done: Mapped[int]
    no_birth_date: Mapped[bool] = mapped_column(default=False)
