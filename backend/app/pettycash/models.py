"""ORM classes for the petty cash tables (`schema.py`). Amounts in minor units of the club's currency (cents), days
as yyyy-mm-dd, times as in `app.models`: ISO 8601 strings."""

from sqlalchemy import ForeignKey
from sqlalchemy.orm import Mapped, mapped_column

from ..models import Base, utcnow


class PcBox(Base):
    """A cash box (Handkasse): the main cash, a department's, the kiosk's, an event's. Kept by one or more people."""

    __tablename__ = "pc_box"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(unique=True)
    department_id: Mapped[int | None] = mapped_column(ForeignKey("department.id", ondelete="SET NULL"), default=None)
    opening_balance: Mapped[int] = mapped_column(default=0)
    opening_on: Mapped[str]
    allow_negative: Mapped[bool] = mapped_column(default=False)
    closed_on: Mapped[str | None] = mapped_column(default=None)
    note: Mapped[str] = mapped_column(default="")
    next_number: Mapped[int] = mapped_column(default=1)
    created_at: Mapped[str] = mapped_column(default=utcnow)


class PcKeeper(Base):
    """Who keeps a box: an administrator account (books in the app; with the role "pettycash" only in its own boxes)
    or a member without an account (named as responsible, books through someone with an account)."""

    __tablename__ = "pc_keeper"
    id: Mapped[int] = mapped_column(primary_key=True)
    box_id: Mapped[int] = mapped_column(ForeignKey("pc_box.id", ondelete="CASCADE"))
    admin_user_id: Mapped[int | None] = mapped_column(ForeignKey("admin_user.id", ondelete="CASCADE"), default=None)
    member_id: Mapped[int | None] = mapped_column(ForeignKey("member.id", ondelete="CASCADE"), default=None)
    created_at: Mapped[str] = mapped_column(default=utcnow)


class PcCategory(Base):
    """A category of entries (configurable list): for income, for expenses or both."""

    __tablename__ = "pc_category"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(unique=True)
    kind: Mapped[str] = mapped_column(default="both")  # income | expense | both
    active: Mapped[bool] = mapped_column(default=True)
    sort: Mapped[int] = mapped_column(default=0)
    created_at: Mapped[str] = mapped_column(default=utcnow)


class PcEntry(Base):
    """One line of a cash book. Never deleted; what it booked never changes (database triggers); corrected by a
    reversal entry. `kind`: booking, bank (cash from or to the bank account), transfer (between two boxes, the other
    leg in `peer_id`), difference (of a cash count), reversal (of `reverses_id`)."""

    __tablename__ = "pc_entry"
    id: Mapped[int] = mapped_column(primary_key=True)
    box_id: Mapped[int] = mapped_column(ForeignKey("pc_box.id", ondelete="RESTRICT"))
    number: Mapped[int]
    label: Mapped[str] = mapped_column(default="")  # the number as vouchers and lists show it, made when it was given
    day: Mapped[str]
    direction: Mapped[str]  # in | out
    amount: Mapped[int]
    kind: Mapped[str] = mapped_column(default="booking")
    text: Mapped[str] = mapped_column(default="")
    category_id: Mapped[int | None] = mapped_column(ForeignKey("pc_category.id", ondelete="RESTRICT"), default=None)
    receipt_file_id: Mapped[int | None] = mapped_column(ForeignKey("stored_file.id", ondelete="RESTRICT"),
                                                        default=None)
    reverses_id: Mapped[int | None] = mapped_column(ForeignKey("pc_entry.id", ondelete="RESTRICT"), unique=True,
                                                    default=None)
    peer_id: Mapped[int | None] = mapped_column(ForeignKey("pc_entry.id", ondelete="SET NULL"), default=None)
    created_by: Mapped[str] = mapped_column(default="")
    created_by_user_id: Mapped[int | None] = mapped_column(ForeignKey("admin_user.id", ondelete="SET NULL"),
                                                           default=None)
    created_at: Mapped[str] = mapped_column(default=utcnow)
    # until when text, category and receipt may change: set at booking from the lock days of then (raising them later
    # opens no old entry); fixed by a trigger like what the entry booked
    editable_until: Mapped[str] = mapped_column(default="")

    @property
    def signed(self) -> int:
        return self.amount if self.direction == "in" else -self.amount


class PcEntryChange(Base):
    """What a change of an entry's text, category or receipt replaced (never changed or deleted: triggers)."""

    __tablename__ = "pc_entry_change"
    id: Mapped[int] = mapped_column(primary_key=True)
    entry_id: Mapped[int] = mapped_column(ForeignKey("pc_entry.id", ondelete="RESTRICT"))
    field: Mapped[str]  # text | category | receipt
    old_value: Mapped[str] = mapped_column(default="")
    new_value: Mapped[str] = mapped_column(default="")
    changed_by: Mapped[str] = mapped_column(default="")
    changed_at: Mapped[str] = mapped_column(default=utcnow)


class PcCount(Base):
    """A cash count (Kassensturz): what was in the box, what the book said, and the difference entry if any. Every
    entry up to `upto_number` is fixed from then on."""

    __tablename__ = "pc_count"
    id: Mapped[int] = mapped_column(primary_key=True)
    box_id: Mapped[int] = mapped_column(ForeignKey("pc_box.id", ondelete="RESTRICT"))
    day: Mapped[str]
    counted: Mapped[int]
    book: Mapped[int]
    difference: Mapped[int] = mapped_column(default=0)
    entry_id: Mapped[int | None] = mapped_column(ForeignKey("pc_entry.id", ondelete="SET NULL"), default=None)
    upto_number: Mapped[int] = mapped_column(default=0)
    counted_by: Mapped[str] = mapped_column(default="")
    note: Mapped[str] = mapped_column(default="")
    created_by: Mapped[str] = mapped_column(default="")
    created_at: Mapped[str] = mapped_column(default=utcnow)


class PcDownload(Base):
    """A file asked for (cash book as Excel, CSV or PDF, receipts as ZIP), made by a background job and fetched once
    by who asked; the file is temporary (deleted when fetched, at the latest after an hour)."""

    __tablename__ = "pc_download"
    id: Mapped[int] = mapped_column(primary_key=True)
    actor: Mapped[str]
    kind: Mapped[str]  # xlsx | csv | pdf | zip
    lang: Mapped[str] = mapped_column(default="en")
    params: Mapped[str] = mapped_column(default="{}")  # JSON: year, month, box ids (decided when asked)
    file_id: Mapped[int | None] = mapped_column(ForeignKey("stored_file.id", ondelete="SET NULL"), default=None)
    created_at: Mapped[str] = mapped_column(default=utcnow)
