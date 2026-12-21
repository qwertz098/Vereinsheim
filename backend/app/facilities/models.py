"""ORM classes of halls and inventory (tables in `schema.py`). Days as yyyy-mm-dd, times as the club's wall-clock
"HH:MM" (summer time changes nothing), amounts in minor units of the club's currency."""

from sqlalchemy import ForeignKey
from sqlalchemy.orm import Mapped, mapped_column

from ..models import Base, utcnow


class FacFacility(Base):
    """A hall, pitch, room or lane; a part of one (`parent_id`, e.g. a third of a hall). `covers`: JSON ids of the
    sibling parts a part spans (two thirds); `hours`: JSON {"0": [["08:00", "22:00"]], …} per weekday (0 Monday),
    empty for always open (a part follows its parent's hours and closures)."""

    __tablename__ = "fac_facility"
    id: Mapped[int] = mapped_column(primary_key=True)
    parent_id: Mapped[int | None] = mapped_column(ForeignKey("fac_facility.id", ondelete="RESTRICT"), default=None)
    name: Mapped[str]
    kind: Mapped[str] = mapped_column(default="hall")  # hall | pitch | room | lane | part | other
    owner: Mapped[str] = mapped_column(default="own")  # own | municipal | other
    capacity: Mapped[int | None] = mapped_column(default=None)
    address: Mapped[str] = mapped_column(default="")
    covers: Mapped[str] = mapped_column(default="[]")
    hours: Mapped[str] = mapped_column(default="{}")
    holiday_closed: Mapped[bool] = mapped_column(default=False)  # closed in the school holidays of the club's state
    public: Mapped[bool] = mapped_column(default=False)  # its occupancy on the website ("occupied", no names)
    note: Mapped[str] = mapped_column(default="")
    sort: Mapped[int] = mapped_column(default=0)
    active: Mapped[bool] = mapped_column(default=True)
    feed_hash: Mapped[str | None] = mapped_column(default=None)  # SHA-256 of the calendar link's token
    created_at: Mapped[str] = mapped_column(default=utcnow)
    updated_at: Mapped[str] = mapped_column(default=utcnow, onupdate=utcnow)


class FacClosure(Base):
    """Days closed: one facility (with its parts) or all (`facility_id` None); kind "holiday": school holidays of the
    federal state `state`, closing the facilities marked `holiday_closed` when it is the club's state."""

    __tablename__ = "fac_closure"
    id: Mapped[int] = mapped_column(primary_key=True)
    facility_id: Mapped[int | None] = mapped_column(ForeignKey("fac_facility.id", ondelete="CASCADE"), default=None)
    kind: Mapped[str] = mapped_column(default="closure")  # closure | holiday
    state: Mapped[str] = mapped_column(default="")
    first_day: Mapped[str]
    last_day: Mapped[str]
    label: Mapped[str] = mapped_column(default="")


class FacScheduleLink(Base):
    """The facility of a group's weekly training (attendance schedule)."""

    __tablename__ = "fac_schedule_link"
    schedule_id: Mapped[int] = mapped_column(ForeignKey("att_schedule.id", ondelete="CASCADE"), primary_key=True)
    facility_id: Mapped[int] = mapped_column(ForeignKey("fac_facility.id", ondelete="CASCADE"))


class FacBooking(Base):
    """A booking of a facility from `first_day` to `last_day`: once (`repeat` none: every day of the span, usually
    one) or every week / every other week on the weekday of `first_day`. `status` requested (a coach's request
    through the link), approved, declined, cancelled."""

    __tablename__ = "fac_booking"
    id: Mapped[int] = mapped_column(primary_key=True)
    facility_id: Mapped[int] = mapped_column(ForeignKey("fac_facility.id", ondelete="RESTRICT"))
    title: Mapped[str]
    kind: Mapped[str] = mapped_column(default="event")  # match | event | rental | training | other
    group_id: Mapped[int | None] = mapped_column(ForeignKey("sport_group.id", ondelete="SET NULL"), default=None)
    renter: Mapped[str] = mapped_column(default="")  # an external renter (club, school, company)
    contact: Mapped[str] = mapped_column(default="")
    first_day: Mapped[str]
    last_day: Mapped[str]
    start_time: Mapped[str]
    end_time: Mapped[str]
    repeat: Mapped[str] = mapped_column(default="none")  # none | weekly | biweekly
    skip_closed: Mapped[bool] = mapped_column(default=True)  # a recurring booking leaves out closed days
    status: Mapped[str] = mapped_column(default="approved")
    member_id: Mapped[int | None] = mapped_column(ForeignKey("member.id", ondelete="SET NULL"), default=None)
    requested_by: Mapped[str] = mapped_column(default="")
    decided_by: Mapped[str] = mapped_column(default="")
    decided_at: Mapped[str | None] = mapped_column(default=None)
    reason: Mapped[str] = mapped_column(default="")  # why a request was declined
    note: Mapped[str] = mapped_column(default="")
    created_by: Mapped[str]
    created_at: Mapped[str] = mapped_column(default=utcnow)
    updated_at: Mapped[str] = mapped_column(default=utcnow, onupdate=utcnow)


class FacBookingSkip(Base):
    """A day taken out of a recurring booking."""

    __tablename__ = "fac_booking_skip"
    booking_id: Mapped[int] = mapped_column(ForeignKey("fac_booking.id", ondelete="CASCADE"), primary_key=True)
    day: Mapped[str] = mapped_column(primary_key=True)


class FacItem(Base):
    """An item of the inventory: a single piece (`stock` False, quantity 1) or stock (balls, bibs) with a quantity."""

    __tablename__ = "fac_item"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str]
    category: Mapped[str] = mapped_column(default="")
    number: Mapped[str] = mapped_column(default="")  # inventory number, unique when given
    facility_id: Mapped[int | None] = mapped_column(ForeignKey("fac_facility.id", ondelete="SET NULL"), default=None)
    location: Mapped[str] = mapped_column(default="")  # shelf, cupboard, container
    department_id: Mapped[int | None] = mapped_column(ForeignKey("department.id", ondelete="SET NULL"), default=None)
    value: Mapped[int | None] = mapped_column(default=None)  # per piece, minor units
    purchase_date: Mapped[str | None] = mapped_column(default=None)
    condition: Mapped[str] = mapped_column(default="good")  # new | good | worn | damaged | lost | retired
    stock: Mapped[bool] = mapped_column(default=False)
    quantity: Mapped[int] = mapped_column(default=1)
    note: Mapped[str] = mapped_column(default="")
    created_at: Mapped[str] = mapped_column(default=utcnow)
    updated_at: Mapped[str] = mapped_column(default=utcnow, onupdate=utcnow)


class FacLending(Base):
    """Pieces of an item lent to a member or a group until `due_on`; `missing`: pieces not given back on return."""

    __tablename__ = "fac_lending"
    id: Mapped[int] = mapped_column(primary_key=True)
    item_id: Mapped[int] = mapped_column(ForeignKey("fac_item.id", ondelete="CASCADE"))
    quantity: Mapped[int] = mapped_column(default=1)
    member_id: Mapped[int | None] = mapped_column(ForeignKey("member.id", ondelete="SET NULL"), default=None)
    group_id: Mapped[int | None] = mapped_column(ForeignKey("sport_group.id", ondelete="SET NULL"), default=None)
    forgotten: Mapped[bool] = mapped_column(default=False)  # the member was deleted for good
    lent_on: Mapped[str]
    due_on: Mapped[str | None] = mapped_column(default=None)
    returned_on: Mapped[str | None] = mapped_column(default=None)
    missing: Mapped[int] = mapped_column(default=0)
    lent_by: Mapped[str]
    returned_by: Mapped[str] = mapped_column(default="")
    note: Mapped[str] = mapped_column(default="")
    reminded_on: Mapped[str | None] = mapped_column(default=None)
    reminders: Mapped[int] = mapped_column(default=0)
    created_at: Mapped[str] = mapped_column(default=utcnow)


class FacItemNote(Base):
    """Damage, loss, repair or a note about an item (a loss of stock lowers its quantity)."""

    __tablename__ = "fac_item_note"
    id: Mapped[int] = mapped_column(primary_key=True)
    item_id: Mapped[int] = mapped_column(ForeignKey("fac_item.id", ondelete="CASCADE"))
    lending_id: Mapped[int | None] = mapped_column(ForeignKey("fac_lending.id", ondelete="SET NULL"), default=None)
    kind: Mapped[str]  # damage | loss | repair | note
    quantity: Mapped[int] = mapped_column(default=0)
    day: Mapped[str]
    text: Mapped[str] = mapped_column(default="")
    created_by: Mapped[str]
    created_at: Mapped[str] = mapped_column(default=utcnow)


class FacKey(Base):
    """A key with its number and the doors it opens; `state` active, lost or retired (issued is an open issue)."""

    __tablename__ = "fac_key"
    id: Mapped[int] = mapped_column(primary_key=True)
    number: Mapped[str] = mapped_column(unique=True)
    doors: Mapped[str] = mapped_column(default="")
    facility_id: Mapped[int | None] = mapped_column(ForeignKey("fac_facility.id", ondelete="SET NULL"), default=None)
    deposit: Mapped[int | None] = mapped_column(default=None)  # the usual deposit (information only)
    state: Mapped[str] = mapped_column(default="active")
    note: Mapped[str] = mapped_column(default="")
    created_at: Mapped[str] = mapped_column(default=utcnow)
    updated_at: Mapped[str] = mapped_column(default=utcnow, onupdate=utcnow)


class FacKeyIssue(Base):
    """A key handed to a member (signature as strokes, JSON of documents.SignatureIn), returned or lost."""

    __tablename__ = "fac_key_issue"
    id: Mapped[int] = mapped_column(primary_key=True)
    key_id: Mapped[int] = mapped_column(ForeignKey("fac_key.id", ondelete="CASCADE"))
    member_id: Mapped[int | None] = mapped_column(ForeignKey("member.id", ondelete="SET NULL"), default=None)
    forgotten: Mapped[bool] = mapped_column(default=False)
    issued_on: Mapped[str]
    issued_by: Mapped[str]
    issue_signature: Mapped[str] = mapped_column(default="")
    deposit: Mapped[int | None] = mapped_column(default=None)
    deposit_paid: Mapped[bool] = mapped_column(default=False)
    returned_on: Mapped[str | None] = mapped_column(default=None)
    returned_by: Mapped[str] = mapped_column(default="")
    return_signature: Mapped[str] = mapped_column(default="")
    deposit_back: Mapped[bool] = mapped_column(default=False)
    lost_on: Mapped[str | None] = mapped_column(default=None)
    note: Mapped[str] = mapped_column(default="")
    reminded_on: Mapped[str | None] = mapped_column(default=None)
    created_at: Mapped[str] = mapped_column(default=utcnow)


class FacDownload(Base):
    """A file of the inventory asked for (list as Excel/CSV or PDF), made in the background and fetched once."""

    __tablename__ = "fac_download"
    id: Mapped[int] = mapped_column(primary_key=True)
    actor: Mapped[str]
    lang: Mapped[str] = mapped_column(default="en")
    params: Mapped[str] = mapped_column(default="{}")
    file_id: Mapped[int | None] = mapped_column(ForeignKey("stored_file.id", ondelete="SET NULL"), default=None)
    created_at: Mapped[str] = mapped_column(default=utcnow)
