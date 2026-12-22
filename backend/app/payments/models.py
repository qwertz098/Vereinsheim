"""ORM classes of the payment status (tables in `schema.py`)."""

from sqlalchemy import ForeignKey
from sqlalchemy.orm import Mapped, mapped_column

from ..models import Base, utcnow


class Payment(Base):
    """One entry in the history of a claim (a fee item): money received (+), a return or refund (-), a write-off or
    a carry-over into a later run (+, settles the claim without money). `booked_on` is the value day. Never deleted
    or changed in what it booked (triggers in schema.py): a reversal (same way, opposite amount, `reverses_id`)
    undoes it."""

    __tablename__ = "payment"
    id: Mapped[int] = mapped_column(primary_key=True)
    item_id: Mapped[int] = mapped_column(ForeignKey("fee_item.id", ondelete="RESTRICT"))
    booked_on: Mapped[str]
    amount_cents: Mapped[int]
    # sepa (the debit was collected) | transfer | cash | correction (by hand, either sign) | return (the debit came
    # back, -) | refund (paid back, -) | write_off (+, not money) | carry (+, taken into a later run: carried_to) |
    # credit (moved from an overpaid claim of the same payer: pair_id is the other half)
    way: Mapped[str]
    reason: Mapped[str] = mapped_column(default="")  # a return: the SEPA reason code (AM04, MD06 …)
    note: Mapped[str] = mapped_column(default="")
    counterparty: Mapped[str] = mapped_column(default="")  # who paid, as the bank statement names them
    actor: Mapped[str] = mapped_column(default="")
    bank_ref: Mapped[str | None] = mapped_column(unique=True, default=None)  # the bank's entry (and claim): once
    base_ref: Mapped[str | None] = mapped_column(default=None)  # indexed; the bank's entry, for all its parts
    import_id: Mapped[int | None] = mapped_column(ForeignKey("payment_import.id", ondelete="SET NULL"), default=None)
    receipt_no: Mapped[int | None] = mapped_column(unique=True, default=None)  # cash: the receipt's number
    receipt_label: Mapped[str] = mapped_column(default="")  # as the format of that day showed it; never changes
    carried_to: Mapped[int | None] = mapped_column(ForeignKey("fee_item.id", ondelete="RESTRICT"), default=None)
    pair_id: Mapped[int | None] = mapped_column(ForeignKey("payment.id", ondelete="RESTRICT"), default=None)
    reverses_id: Mapped[int | None] = mapped_column(ForeignKey("payment.id", ondelete="RESTRICT"), unique=True,
                                                    default=None)
    created_at: Mapped[str] = mapped_column(default=utcnow)


class FeeClaim(Base):
    """A further claim on a payer outside the fee rates (a return debit fee): pending until a run charges it
    (`run_id`, the next fee run or an extra run asking for it at once with a payment request)."""

    __tablename__ = "fee_claim"
    id: Mapped[int] = mapped_column(primary_key=True)
    member_id: Mapped[int | None] = mapped_column(ForeignKey("member.id", ondelete="SET NULL"), default=None)
    payer_name: Mapped[str]
    kind: Mapped[str]  # return_fee | charge (by hand)
    amount_cents: Mapped[int]
    note: Mapped[str] = mapped_column(default="")
    origin_item_id: Mapped[int | None] = mapped_column(ForeignKey("fee_item.id", ondelete="SET NULL"), default=None)
    origin_payment_id: Mapped[int | None] = mapped_column(ForeignKey("payment.id", ondelete="SET NULL"),
                                                          default=None)
    run_id: Mapped[int | None] = mapped_column(ForeignKey("fee_run.id", ondelete="SET NULL"), default=None)
    created_by: Mapped[str] = mapped_column(default="")
    created_at: Mapped[str] = mapped_column(default=utcnow)


class PaymentReminder(Base):
    """A reminder of an open claim (dunning level 1 or 2), printed or sent by e-mail or WhatsApp (`message_id`)."""

    __tablename__ = "payment_reminder"
    id: Mapped[int] = mapped_column(primary_key=True)
    item_id: Mapped[int] = mapped_column(ForeignKey("fee_item.id", ondelete="CASCADE"))
    level: Mapped[int]
    due_on: Mapped[str]
    open_cents: Mapped[int]
    way: Mapped[str]  # print | email | whatsapp
    message_id: Mapped[int | None] = mapped_column(ForeignKey("message.id", ondelete="SET NULL"), default=None)
    file_id: Mapped[int | None] = mapped_column(ForeignKey("payment_file.id", ondelete="SET NULL"), default=None)
    actor: Mapped[str] = mapped_column(default="")
    created_at: Mapped[str] = mapped_column(default=utcnow)
    sent_at: Mapped[str | None] = mapped_column(default=None)  # the message went out, or the PDF was fetched


class PaymentImport(Base):
    """A bank statement read in (CAMT.053/054, MT940): read by a background job, then checked and booked."""

    __tablename__ = "payment_import"
    id: Mapped[int] = mapped_column(primary_key=True)
    actor: Mapped[str]
    file_name: Mapped[str] = mapped_column(default="")
    format: Mapped[str] = mapped_column(default="")  # camt.053.001.08, mt940 …
    status: Mapped[str] = mapped_column(default="reading")  # reading | ready | booked | failed
    error: Mapped[str] = mapped_column(default="")  # an i18n code (failed)
    file_id: Mapped[int | None] = mapped_column(ForeignKey("stored_file.id", ondelete="SET NULL"), default=None)
    account: Mapped[str] = mapped_column(default="")  # the statement's account, masked
    entries: Mapped[int] = mapped_column(default=0)
    created_at: Mapped[str] = mapped_column(default=utcnow)
    booked_at: Mapped[str | None] = mapped_column(default=None)


class PaymentImportEntry(Base):
    """One booking of a statement with the claim it seems to belong to (a suggestion until booked)."""

    __tablename__ = "payment_import_entry"
    id: Mapped[int] = mapped_column(primary_key=True)
    import_id: Mapped[int] = mapped_column(ForeignKey("payment_import.id", ondelete="CASCADE"))
    bank_ref: Mapped[str]
    booked_on: Mapped[str]
    amount_cents: Mapped[int]  # always positive; `kind` says the direction
    currency: Mapped[str]
    kind: Mapped[str]  # credit | return | collection (the credit of a whole SEPA file) | debit (other money out)
    reason: Mapped[str] = mapped_column(default="")  # a return's reason code
    charges_cents: Mapped[int] = mapped_column(default=0)  # what the bank charged for a return
    counterparty: Mapped[str] = mapped_column(default="")
    remittance: Mapped[str] = mapped_column(default="")
    reference: Mapped[str] = mapped_column(default="")  # structured creditor reference (RF, QR reference)
    end_to_end_id: Mapped[str] = mapped_column(default="")
    match_item_id: Mapped[int | None] = mapped_column(ForeignKey("fee_item.id", ondelete="SET NULL"), default=None)
    match_run_id: Mapped[int | None] = mapped_column(ForeignKey("fee_run.id", ondelete="SET NULL"), default=None)
    match_how: Mapped[str] = mapped_column(default="")  # reference | end_to_end | mandate | file | file_amount | …
    difference_cents: Mapped[int] = mapped_column(default=0)  # a run's collection: entry less the expected debits
    problem: Mapped[str] = mapped_column(default="")  # currency | booked_before | twice | not_booked …
    payment_id: Mapped[int | None] = mapped_column(ForeignKey("payment.id", ondelete="SET NULL"), default=None)


class PaymentFile(Base):
    """A file made in the background for who asked (the reminders to print): fetched once, gone after an hour."""

    __tablename__ = "payment_file"
    id: Mapped[int] = mapped_column(primary_key=True)
    actor: Mapped[str]
    kind: Mapped[str]  # reminders | open_items
    params: Mapped[str] = mapped_column(default="{}")
    lang: Mapped[str] = mapped_column(default="en")
    file_id: Mapped[int | None] = mapped_column(ForeignKey("stored_file.id", ondelete="SET NULL"), default=None)
    created_at: Mapped[str] = mapped_column(default=utcnow)
