"""ORM classes for the donation tables (`schema.py`). Amounts in minor units of the club's currency (cents), days as
yyyy-mm-dd, times as in `app.models`: ISO 8601 strings."""

from sqlalchemy import ForeignKey, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from ..models import Base, utcnow


class DonDonor(Base):
    """Who gives: a member (name and address come from the member record while it exists) or an external person or
    company with the least data a receipt needs (name and address). A member deleted for good leaves the name and
    address of then here (`forgotten_on`) until the receipts' retention is over; then they are cleared
    (`anonymised_on`)."""

    __tablename__ = "don_donor"
    id: Mapped[int] = mapped_column(primary_key=True)
    member_id: Mapped[int | None] = mapped_column(ForeignKey("member.id", ondelete="SET NULL"), unique=True,
                                                  default=None)
    name: Mapped[str] = mapped_column(default="")
    street: Mapped[str] = mapped_column(default="")
    postcode: Mapped[str] = mapped_column(default="")
    city: Mapped[str] = mapped_column(default="")
    country: Mapped[str] = mapped_column(default="")
    note: Mapped[str] = mapped_column(default="")
    forgotten_on: Mapped[str | None] = mapped_column(default=None)
    anonymised_on: Mapped[str | None] = mapped_column(default=None)
    created_at: Mapped[str] = mapped_column(default=utcnow)


class DonDonation(Base):
    """One donation (Zuwendung): money (`way`), in kind (description, value as `amount`, origin and valuation) or an
    expense waiver (Aufwandsspende: a claim for reimbursement granted by the statute or a contract and waived; the
    receipt is one for money with "Verzicht auf Erstattung von Aufwendungen: Ja")."""

    __tablename__ = "don_donation"
    id: Mapped[int] = mapped_column(primary_key=True)
    donor_id: Mapped[int] = mapped_column(ForeignKey("don_donor.id", ondelete="RESTRICT"))
    kind: Mapped[str]  # money | in_kind | expense
    received_on: Mapped[str]  # the day of the donation (of an expense waiver: the day of the waiver)
    amount: Mapped[int]  # money: the amount; in kind: the value; expense: the waived claim
    currency: Mapped[str]
    way: Mapped[str] = mapped_column(default="")  # money: transfer | cash | debit | other
    waiver: Mapped[bool] = mapped_column(default=False)  # kind == expense
    description: Mapped[str] = mapped_column(default="")  # in kind: what, age, condition, purchase price; expense: what
    origin: Mapped[str] = mapped_column(default="")  # in kind: business | private | unknown
    valuation: Mapped[str] = mapped_column(default="")  # in kind: how the value was found (invoice, appraisal …)
    valuation_documents: Mapped[bool] = mapped_column(default=False)  # in kind: documents of the value are kept
    claim_basis: Mapped[str] = mapped_column(default="")  # expense: statute | contract
    claim_granted_on: Mapped[str | None] = mapped_column(default=None)  # expense: when the claim was granted
    claim_due_on: Mapped[str | None] = mapped_column(default=None)  # expense: when the claim fell due
    claim_regular: Mapped[bool] = mapped_column(default=False)  # expense: from a regular activity (one year to waive)
    note: Mapped[str] = mapped_column(default="")
    bank_ref: Mapped[str | None] = mapped_column(unique=True, default=None)  # booked from a bank statement
    import_entry_id: Mapped[int | None] = mapped_column(ForeignKey("payment_import_entry.id", ondelete="SET NULL"),
                                                        default=None)
    created_by: Mapped[str] = mapped_column(default="")
    created_at: Mapped[str] = mapped_column(default=utcnow)


class DonReceipt(Base):
    """An issued receipt (Zuwendungsbestätigung): for one donation of money (`money`), one in kind (`in_kind`) or a
    collective receipt over the money donations and expense waivers of a donor in one calendar year (`collective`).
    Numbered per year without gaps; never deleted, cancelled instead (triggers)."""

    __tablename__ = "don_receipt"
    __table_args__ = (UniqueConstraint("year", "seq"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    number: Mapped[str] = mapped_column(unique=True)  # "2026-0001"
    year: Mapped[int]
    seq: Mapped[int]
    kind: Mapped[str]  # money | in_kind | collective
    donor_id: Mapped[int] = mapped_column(ForeignKey("don_donor.id", ondelete="RESTRICT"))
    donor_name: Mapped[str] = mapped_column(default="")  # as printed (cleared after the retention)
    donor_address: Mapped[str] = mapped_column(default="")
    issued_on: Mapped[str]
    period_start: Mapped[str]
    period_end: Mapped[str]
    total: Mapped[int]
    currency: Mapped[str]
    machine: Mapped[bool] = mapped_column(default=False)  # made by machine without a handwritten signature
    tax: Mapped[str] = mapped_column(default="{}")  # JSON: the club's tax data as printed
    file_id: Mapped[int | None] = mapped_column(ForeignKey("stored_file.id", ondelete="SET NULL"), default=None)
    status: Mapped[str] = mapped_column(default="issued")  # issued | cancelled
    issued_by: Mapped[str] = mapped_column(default="")
    created_at: Mapped[str] = mapped_column(default=utcnow)
    cancelled_on: Mapped[str | None] = mapped_column(default=None)
    cancelled_by: Mapped[str] = mapped_column(default="")
    cancel_reason: Mapped[str] = mapped_column(default="")
    duplicates: Mapped[int] = mapped_column(default=0)  # copies marked "Duplikat" handed out later
    last_duplicate_on: Mapped[str | None] = mapped_column(default=None)
    anonymised_on: Mapped[str | None] = mapped_column(default=None)


class DonReceiptLine(Base):
    """A donation as a receipt certified it (a snapshot: the donation may later go, the line stays)."""

    __tablename__ = "don_receipt_line"
    id: Mapped[int] = mapped_column(primary_key=True)
    receipt_id: Mapped[int] = mapped_column(ForeignKey("don_receipt.id", ondelete="RESTRICT"))
    donation_id: Mapped[int | None] = mapped_column(ForeignKey("don_donation.id", ondelete="SET NULL"), default=None)
    received_on: Mapped[str]
    kind: Mapped[str]
    amount: Mapped[int]
    waiver: Mapped[bool] = mapped_column(default=False)
