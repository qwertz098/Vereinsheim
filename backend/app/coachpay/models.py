"""ORM classes of the coach payments (tables in `schema.py`). Amounts in minor units of the club's currency, days as
yyyy-mm-dd."""

from sqlalchemy import ForeignKey, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from ..models import Base, utcnow


class CpRate(Base):
    """A rate for coaches or helpers, per session or per hour, valid from a day on (a later row of the same scope and
    role replaces it from its own day). Scope: the club (scope_id 0), a department, a group or one person; the most
    specific scope that has a rate for the day wins (like contact persons: empty means inherited from above)."""

    __tablename__ = "cp_rate"
    __table_args__ = (UniqueConstraint("scope", "scope_id", "role", "valid_from"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    scope: Mapped[str]  # club | department | group | member
    scope_id: Mapped[int] = mapped_column(default=0)
    role: Mapped[str]  # coach | helper
    unit: Mapped[str]  # session | hour
    amount: Mapped[int]
    valid_from: Mapped[str]
    created_by: Mapped[str]
    created_at: Mapped[str] = mapped_column(default=utcnow)


class CpRun(Base):
    """A settlement of one period: a draft computed from the attendance lists, then final (locked, with its transfer
    file) or cancelled."""

    __tablename__ = "cp_run"
    id: Mapped[int] = mapped_column(primary_key=True)
    period_start: Mapped[str]
    period_end: Mapped[str]
    status: Mapped[str] = mapped_column(default="draft")  # draft | final | cancelled
    currency: Mapped[str]
    total: Mapped[int] = mapped_column(default=0)
    computed_at: Mapped[str | None] = mapped_column(default=None)
    created_by: Mapped[str]
    created_at: Mapped[str] = mapped_column(default=utcnow)
    finalized_at: Mapped[str | None] = mapped_column(default=None)
    finalized_by: Mapped[str] = mapped_column(default="")
    pay_on: Mapped[str | None] = mapped_column(default=None)  # the transfers' execution day (allowance year)
    message_id: Mapped[str] = mapped_column(default="")  # of the pain.001 file
    file_id: Mapped[int | None] = mapped_column(ForeignKey("stored_file.id", ondelete="RESTRICT"), default=None)
    cancelled_at: Mapped[str | None] = mapped_column(default=None)
    cancelled_by: Mapped[str] = mapped_column(default="")
    cancel_reason: Mapped[str] = mapped_column(default="")
    # the last download of the transfer file (shown on the run: was it taken to the bank?)
    downloaded_at: Mapped[str | None] = mapped_column(default=None)
    downloaded_by: Mapped[str] = mapped_column(default="")


class CpItem(Base):
    """What one person gets in a run: the sessions (`lines`, JSON), corrections, the allowance as it stood."""

    __tablename__ = "cp_item"
    __table_args__ = (UniqueConstraint("run_id", "member_id"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    run_id: Mapped[int] = mapped_column(ForeignKey("cp_run.id", ondelete="CASCADE"))
    member_id: Mapped[int | None] = mapped_column(ForeignKey("member.id", ondelete="SET NULL"), default=None)
    name: Mapped[str]
    sessions: Mapped[int] = mapped_column(default=0)
    minutes: Mapped[int] = mapped_column(default=0)
    earned: Mapped[int] = mapped_column(default=0)
    corrections: Mapped[int] = mapped_column(default=0)
    amount: Mapped[int] = mapped_column(default=0)
    allowance: Mapped[str] = mapped_column(default="")  # uel | ehrenamt | none
    allowance_year: Mapped[int | None] = mapped_column(default=None)
    allowance_limit: Mapped[int | None] = mapped_column(default=None)
    allowance_before: Mapped[int] = mapped_column(default=0)  # used in that year by other final runs
    lines: Mapped[str] = mapped_column(default="[]")
    fixes: Mapped[str] = mapped_column(default="[]")  # the corrections as computed: [{id, amount, reason, created_at}]
    payee_name: Mapped[str] = mapped_column(default="")
    # snapshot at finalizing: the account paid to (IBAN or other details, encrypted) and the BIC; lists and files of
    # a final run use only these
    account_enc: Mapped[str] = mapped_column(default="")
    bic: Mapped[str] = mapped_column(default="")
    iban_hint: Mapped[str] = mapped_column(default="")
    end_to_end_id: Mapped[str] = mapped_column(default="")
    # {"member": true} while the item holds a person deleted for good; anonymised after the run's retention
    forgotten: Mapped[str] = mapped_column(default="{}")


class CpCorrection(Base):
    """A correction by hand (plus or minus) with its reason, in a draft run."""

    __tablename__ = "cp_correction"
    id: Mapped[int] = mapped_column(primary_key=True)
    run_id: Mapped[int] = mapped_column(ForeignKey("cp_run.id", ondelete="CASCADE"))
    member_id: Mapped[int | None] = mapped_column(ForeignKey("member.id", ondelete="SET NULL"), default=None)
    amount: Mapped[int]
    reason: Mapped[str]
    created_by: Mapped[str]
    created_at: Mapped[str] = mapped_column(default=utcnow)


class CpConfirmation(Base):
    """The board's decision on a session a coach added on the phone (not in the plan): only confirmed ones are paid."""

    __tablename__ = "cp_confirmation"
    session_id: Mapped[int] = mapped_column(ForeignKey("att_session.id", ondelete="CASCADE"), primary_key=True)
    state: Mapped[str]  # confirmed | rejected
    # what was decided on: the session's length and who led it (member ids, JSON); a change makes it open again
    minutes: Mapped[int] = mapped_column(default=0)
    leaders: Mapped[str] = mapped_column(default="[]")
    note: Mapped[str] = mapped_column(default="")
    decided_by: Mapped[str]
    decided_at: Mapped[str] = mapped_column(default=utcnow)


class CpAllowance(Base):
    """The yearly tax-free amount of an allowance (§ 3 Nr. 26 / 26a EStG), as the club entered it."""

    __tablename__ = "cp_allowance"
    year: Mapped[int] = mapped_column(primary_key=True)
    kind: Mapped[str] = mapped_column(primary_key=True)  # uel | ehrenamt
    amount: Mapped[int]


class CpPerson(Base):
    """Which allowance applies to a person's payments (none: the club handles taxes otherwise)."""

    __tablename__ = "cp_person"
    member_id: Mapped[int] = mapped_column(ForeignKey("member.id", ondelete="CASCADE"), primary_key=True)
    allowance: Mapped[str] = mapped_column(default="uel")


class CpDeclaration(Base):
    """The person's declaration for a year that they do not claim the allowance elsewhere: the day it was given, and
    the signed paper if uploaded."""

    __tablename__ = "cp_declaration"
    __table_args__ = (UniqueConstraint("member_id", "year"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    # None once the person was deleted for good: kept as a voucher until `keep_until` (final runs relied on it)
    member_id: Mapped[int | None] = mapped_column(ForeignKey("member.id", ondelete="SET NULL"), default=None)
    year: Mapped[int]
    declared_on: Mapped[str]
    file_id: Mapped[int | None] = mapped_column(ForeignKey("stored_file.id", ondelete="SET NULL"), default=None)
    note: Mapped[str] = mapped_column(default="")
    recorded_by: Mapped[str]
    recorded_at: Mapped[str] = mapped_column(default=utcnow)
    keep_until: Mapped[str | None] = mapped_column(default=None)
