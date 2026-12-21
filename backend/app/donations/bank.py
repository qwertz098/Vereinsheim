"""Donations from a read bank statement (the payments' import, module "fees"): an incoming transfer that is no fee
payment is booked as a donation instead. The donation keeps the bank's reference (`bank_ref`, unique), so the same
booking is never a donation twice nor, through `payments.core.on_booked_elsewhere`, also a fee payment; the row of
the preview shows "donation". Membership fees of a sports club are no donations (§ 10b Abs. 1 Satz 8 EStG): a row
matched to a fee claim by its reference is refused, one that only looks like a fee (name and amount of an open claim,
or words such as "Beitrag" in the text) needs an explicit confirmation."""

import re
from typing import TYPE_CHECKING

from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import modules
from .. import settings as club_settings
from ..commands import CommandError, Context, NotFound
from ..db import fold
from ..payments import core as payments
from ..payments.imports import SURE
from ..payments.models import PaymentImportEntry
from .models import DonDonation

if TYPE_CHECKING:
    from .admin import DonationIn

PROBLEM = "donation"
FEE_PARTS = ("beitrag", "membership", "aufnahmegebuhr")  # also within a word ("Jahresbeitrag")
FEE_WORDS = {"fee", "fees"}  # only as a word of its own (not "Kaffeekasse")


def name_words(text: str) -> set[str]:
    """The words of a name or a remittance, folded; hyphens, commas and dots separate them."""
    return set(re.findall(r"\w+", fold(text)))


def fits(name: str, sender: set[str]) -> bool:
    """Whether every word of `name` is a word of the sender ("Jo Li" is not in "Jolanda Lindner")."""
    words = name_words(name)
    return bool(words) and words <= sender


@payments.on_booked_elsewhere
def booked_as_donation(s: Session, refs: list[str]) -> dict[str, str]:
    if not refs:
        return {}
    taken = s.scalars(select(DonDonation.bank_ref).where(DonDonation.bank_ref.in_(refs)))
    return {ref: PROBLEM for ref in taken if ref}


def inspect_row(ctx: Context, entry_id: int) -> tuple[PaymentImportEntry, str, bool]:
    """The row, why it cannot become a donation (an i18n code or ""), and whether it looks like a membership fee."""
    s = ctx.session
    if not modules.enabled(s).get("fees"):
        raise CommandError("module_off", 409, "fees")
    e = s.get(PaymentImportEntry, entry_id)
    if e is None:
        raise NotFound()
    problem = ""
    if e.kind != "credit" or e.payment_id is not None or e.currency != club_settings.currency(s) \
            or (e.problem and e.problem != PROBLEM):
        problem = "don_row_not_bookable"
    elif e.problem == PROBLEM or s.scalar(select(DonDonation.id).where(DonDonation.bank_ref == e.bank_ref)):
        problem = "don_booked_before"
    elif payments.booked_before(s, e.bank_ref) is not None:
        problem = "don_row_not_bookable"
    elif e.match_item_id is not None and e.match_how in SURE:
        problem = "don_fee_payment"
    text = fold(e.remittance)
    maybe_fee = (e.match_item_id is not None or any(w in text for w in FEE_PARTS)
                 or bool(FEE_WORDS & name_words(text)))
    return e, problem, maybe_fee


def bookable_row(ctx: Context, p: "DonationIn") -> PaymentImportEntry:
    """The bank row `p.import_entry_id`, refused when it cannot become a donation."""
    e, problem, maybe_fee = inspect_row(ctx, p.import_entry_id or 0)
    if problem:
        raise CommandError(problem, 409)
    if maybe_fee and not p.confirm_not_fee:
        raise CommandError("don_maybe_fee", 409)
    return e


def take_row(d: DonDonation, e: PaymentImportEntry) -> None:
    """The donation `d` is the bank row `e`: the row is offered no more."""
    d.bank_ref, d.import_entry_id = e.bank_ref, e.id
    e.problem = PROBLEM


def release_row(s: Session, d: DonDonation) -> None:
    """A donation from a bank row is removed: the row (while the preview keeps it) is offered again."""
    for e in s.scalars(select(PaymentImportEntry).where(PaymentImportEntry.bank_ref == d.bank_ref,
                                                         PaymentImportEntry.problem == PROBLEM)):
        e.problem = ""
