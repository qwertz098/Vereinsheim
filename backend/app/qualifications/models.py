"""ORM classes of qualifications (tables in `schema.py`). Days as yyyy-mm-dd; "valid until" is inclusive."""

from sqlalchemy import ForeignKey, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from ..models import Base, utcnow


class QualType(Base):
    """A kind of qualification: `kind` groups it (licence, youth_leader, first_aid, lifeguard, referee, other),
    `validity_years` (None: unlimited) gives the default valid-until day, `renewal_hours` the further training a
    renewal asks for; `coaching` marks a coaching licence (shown with the coach payments)."""

    __tablename__ = "qual_type"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(unique=True)
    kind: Mapped[str] = mapped_column(default="other")
    validity_years: Mapped[int | None] = mapped_column(default=None)
    renewal_hours: Mapped[int | None] = mapped_column(default=None)
    department_id: Mapped[int | None] = mapped_column(ForeignKey("department.id", ondelete="SET NULL"), default=None)
    coaching: Mapped[bool] = mapped_column(default=False)
    active: Mapped[bool] = mapped_column(default=True)
    sort: Mapped[int] = mapped_column(default=0)
    created_at: Mapped[str] = mapped_column(default=utcnow)


class QualRecord(Base):
    """One person's qualification; a renewal is a new row with `renews_id` (the history stays)."""

    __tablename__ = "qual_record"
    id: Mapped[int] = mapped_column(primary_key=True)
    member_id: Mapped[int] = mapped_column(ForeignKey("member.id", ondelete="CASCADE"))
    type_id: Mapped[int] = mapped_column(ForeignKey("qual_type.id", ondelete="RESTRICT"))
    obtained_on: Mapped[str]
    valid_until: Mapped[str | None] = mapped_column(default=None)  # inclusive; None: unlimited
    number: Mapped[str] = mapped_column(default="")
    issuer: Mapped[str] = mapped_column(default="")
    hours: Mapped[int | None] = mapped_column(default=None)  # further training done for the next renewal
    note: Mapped[str] = mapped_column(default="")
    scan_file_id: Mapped[int | None] = mapped_column(ForeignKey("stored_file.id", ondelete="SET NULL"), default=None)
    renews_id: Mapped[int | None] = mapped_column(ForeignKey("qual_record.id", ondelete="SET NULL"), unique=True,
                                                  default=None)
    created_by: Mapped[str] = mapped_column(default="")
    created_at: Mapped[str] = mapped_column(default=utcnow)
    updated_at: Mapped[str] = mapped_column(default=utcnow, onupdate=utcnow)


class QualCertificate(Base):
    """An extended police certificate seen (§ 72a (5) SGB VIII: only that it was seen, its date, and whether it had
    relevant entries), or a self-declaration (`kind` "declaration", no date of issue)."""

    __tablename__ = "qual_certificate"
    id: Mapped[int] = mapped_column(primary_key=True)
    member_id: Mapped[int] = mapped_column(ForeignKey("member.id", ondelete="CASCADE"))
    kind: Mapped[str] = mapped_column(default="certificate")  # certificate | declaration
    issued_on: Mapped[str | None] = mapped_column(default=None)  # the certificate's date of issue
    seen_on: Mapped[str]  # seen (a declaration: signed)
    seen_by: Mapped[str] = mapped_column(default="")
    clear: Mapped[bool] = mapped_column(default=True)  # no relevant entries
    created_by: Mapped[str] = mapped_column(default="")
    created_at: Mapped[str] = mapped_column(default=utcnow)


class QualPerson(Base):
    """What one person needs (`requirement` auto: from the groups they lead) and the day of the last invitation."""

    __tablename__ = "qual_person"
    member_id: Mapped[int] = mapped_column(ForeignKey("member.id", ondelete="CASCADE"), primary_key=True)
    requirement: Mapped[str] = mapped_column(default="auto")  # auto | none | declaration | certificate
    invited_on: Mapped[str | None] = mapped_column(default=None)


class QualReminder(Base):
    """A reminder that went out: once per item (`subject` record: the record's id; certificate: the member's id),
    due day, stage (due, expired, missing) and audience (the person, the board's digest)."""

    __tablename__ = "qual_reminder"
    __table_args__ = (UniqueConstraint("subject", "ref_id", "due_on", "stage", "audience"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    subject: Mapped[str]
    ref_id: Mapped[int]
    member_id: Mapped[int | None] = mapped_column(ForeignKey("member.id", ondelete="CASCADE"), default=None)
    due_on: Mapped[str] = mapped_column(default="")
    stage: Mapped[str]
    audience: Mapped[str]
    sent_on: Mapped[str]
