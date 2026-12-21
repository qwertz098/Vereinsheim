"""Commands of the receipts (Zuwendungsbestätigungen): issue one for a donation or a collective receipt for a
donor's year, list them, fetch the stored copy, hand out a duplicate, cancel.

Issuing checks the club's data and the notice on the day of issue (§ 63 Abs. 5 AO), refuses other currencies than
the euro, numbers the receipt per year without gaps, draws the PDF from a snapshot and stores it (encrypted, it holds
names and addresses) as the club's copy (§ 50 Abs. 7 EStDV). A donation is certified once: the database refuses a
second receipt while one is issued (`don_line_once`). Cancelling keeps the receipt and its copy and frees the
donations for a new one; a duplicate is the stored copy marked "DUPLIKAT" on every page."""

import json
from typing import Annotated

from pydantic import Field, StringConstraints
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import filestore, letterhead
from ..commands import CommandError, Context, FileResult, NotFound, command
from ..dates import shown, today
from ..i18n import message
from ..members import Day
from ..models import StoredFile
from ..schemas import ById, In, Out
from . import core, forms
from .core import TAG
from .messages import FORM
from .models import DonDonation, DonDonor, DonReceipt, DonReceiptLine


class IssueIn(In):
    donation_id: int | None = None  # a receipt for this donation …
    donor_id: int | None = None  # … or a collective receipt over this donor's year
    year: int | None = Field(default=None, ge=1900, le=2100)
    issued_on: Day | None = None  # default today


class LineOut(Out):
    donation_id: int | None
    received_on: str
    kind: str
    amount: int
    waiver: bool


class ReceiptOut(Out):
    id: int
    number: str
    year: int
    kind: str
    donor_id: int
    donor_name: str
    donor_address: str
    issued_on: str
    period_start: str
    period_end: str
    total: int
    currency: str
    machine: bool
    status: str
    issued_by: str
    cancelled_on: str | None
    cancelled_by: str
    cancel_reason: str
    duplicates: int
    last_duplicate_on: str | None
    has_file: bool
    anonymised: bool
    lines: list[LineOut]


class ReceiptList(Out):
    items: list[ReceiptOut]
    years: list[int]


def receipts_out(s: Session, receipts: list[DonReceipt]) -> list[ReceiptOut]:
    """The receipts with their lines, in one query for all of them."""
    lines: dict[int, list[DonReceiptLine]] = {}
    for x in s.scalars(select(DonReceiptLine).where(DonReceiptLine.receipt_id.in_([r.id for r in receipts]))
                       .order_by(DonReceiptLine.received_on, DonReceiptLine.id)):
        lines.setdefault(x.receipt_id, []).append(x)
    return [_out(r, lines.get(r.id, [])) for r in receipts]


def receipt_out(s: Session, r: DonReceipt) -> ReceiptOut:
    return receipts_out(s, [r])[0]


def _out(r: DonReceipt, lines: list[DonReceiptLine]) -> ReceiptOut:
    return ReceiptOut(
        id=r.id, number=r.number, year=r.year, kind=r.kind, donor_id=r.donor_id, donor_name=r.donor_name,
        donor_address=r.donor_address, issued_on=r.issued_on, period_start=r.period_start, period_end=r.period_end,
        total=r.total, currency=r.currency, machine=r.machine, status=r.status, issued_by=r.issued_by,
        cancelled_on=r.cancelled_on, cancelled_by=r.cancelled_by, cancel_reason=r.cancel_reason,
        duplicates=r.duplicates, last_duplicate_on=r.last_duplicate_on, has_file=r.file_id is not None,
        anonymised=r.anonymised_on is not None,
        lines=[LineOut(donation_id=x.donation_id, received_on=x.received_on, kind=x.kind, amount=x.amount,
                       waiver=x.waiver) for x in lines])


def _issue(ctx: Context, donor: DonDonor, kind: str, donations: list[DonDonation], issued_on_: str,
           extra: dict) -> DonReceipt:
    s = ctx.session
    cfg = core.load_settings(s)
    name = core.donor_name(s, donor, "de")
    address = core.donor_address(s, donor)
    if not name or len(address) < 2:
        raise CommandError("don_donor_address", 409)
    issuer_address = f"{cfg.issuer_street}, {cfg.issuer_postcode} {cfg.issuer_city}"
    tax = forms.tax_snapshot(core.issuer_name(s, cfg), issuer_address, cfg, core.place(cfg), extra)
    # by machine only for money (R 10b.1 Abs. 4 EStR: not for donations in kind or expense waivers)
    machine = core.machine_ready(cfg) and all(d.kind == "money" for d in donations)
    year = int(issued_on_[:4])
    seq, number = core.next_number(s, year)
    days = sorted(d.received_on for d in donations)
    start, end = days[0], days[-1]
    if kind == "collective":
        # the calendar year; issued within it, up to the day of issue (nothing is certified that is still to come)
        start, end = f"{days[0][:4]}-01-01", min(f"{days[0][:4]}-12-31", issued_on_)
    r = DonReceipt(number=number, year=year, seq=seq, kind=kind, donor_id=donor.id, donor_name=name,
                   donor_address="\n".join(address), issued_on=issued_on_, period_start=start, period_end=end,
                   total=sum(d.amount for d in donations), currency="EUR", machine=machine,
                   tax=json.dumps(tax, ensure_ascii=False), issued_by=ctx.actor)
    s.add(r)
    s.flush()
    lines = [forms.Line(d.received_on, d.kind, d.amount, d.waiver) for d in sorted(donations,
                                                                                    key=lambda x: x.received_on)]
    for d in donations:
        s.add(DonReceiptLine(receipt_id=r.id, donation_id=d.id, received_on=d.received_on, kind=d.kind,
                             amount=d.amount, waiver=d.waiver))
    s.flush()
    snap = forms.Snapshot(number=number, kind=kind, issued_on=issued_on_, period_start=start, period_end=end,
                          total=r.total, donor_name=name, donor_address=address, tax=tax, lines=lines,
                          machine=machine)
    facsimile = (cfg.facsimile.strokes, cfg.facsimile.ratio) if machine and cfg.facsimile else None
    data = forms.render(snap, lambda title: letterhead.document(s, "de", title, made_on=issued_on_), facsimile).data
    stored = filestore.store().save(s, f"Zuwendungsbestaetigung-{number}.pdf", "application/pdf", data, True,
                                    f"don_receipt:{r.id}")
    r.file_id = stored.id
    return r


@command("donation_receipt_issue", "Issue a receipt (Zuwendungsbestätigung after the official sample, German): for "
         "one donation (`donation_id`), or a collective receipt over a donor's money donations and expense waivers "
         "of one calendar year (`donor_id`, `year`; issued within that year, its period ends on the day of issue). "
         "Checks the club's tax data and that the notice still allows "
         "receipts on the day of issue, euros only, each donation certified once; numbered per year; the PDF is "
         "stored as the club's copy.", input=IssueIn, output=ReceiptOut, method="POST",
         path="/donations/receipts", tag=TAG)
def donation_receipt_issue(ctx: Context, p: IssueIn) -> ReceiptOut:
    core.require(ctx)
    s = ctx.session
    day = p.issued_on or today()
    cfg = core.load_settings(s)
    core.check_can_issue(s, cfg, day, ctx.lang)
    if p.donation_id is not None:
        d = s.get(DonDonation, p.donation_id)
        if d is None:
            raise NotFound()
        core.check_not_certified(s, d)
        found = s.get(DonDonor, d.donor_id)
        if found is None:
            raise NotFound()
        donor = found
        donations = [d]
        kind = "in_kind" if d.kind == "in_kind" else "money"
        extra = {"description": d.description, "origin": d.origin,
                 "valuation_documents": d.valuation_documents} if d.kind == "in_kind" else {}
    elif p.donor_id is not None and p.year is not None:
        found = s.get(DonDonor, p.donor_id)
        if found is None:
            raise NotFound()
        donor = found
        rows = list(s.scalars(select(DonDonation).where(
            DonDonation.donor_id == donor.id, DonDonation.kind != "in_kind",
            DonDonation.received_on.between(f"{p.year}-01-01", f"{p.year}-12-31"),
            DonDonation.received_on <= day.isoformat())))
        certified = core.certified_by(s, [x.id for x in rows])
        donations = [x for x in rows if x.id not in certified]
        if not donations:
            raise CommandError("don_nothing_open", 409, str(p.year))
        kind, extra = "collective", {}
    else:
        raise CommandError("don_donor_needed", 400)
    if any(x.currency != "EUR" for x in donations):
        raise CommandError("don_currency", 409, donations[0].currency)
    latest = max(x.received_on for x in donations)
    if day.isoformat() < latest:
        raise CommandError("don_issue_before_donation", 400, latest)
    r = _issue(ctx, donor, kind, donations, day.isoformat(), extra)
    return receipt_out(s, r)


class ReceiptQuery(In):
    year: int | None = Field(default=None, ge=1900, le=2100)
    donor_id: int | None = None


@command("donation_receipts", "Issued and cancelled receipts of a year (default: all) or of one donor, newest first.",
         input=ReceiptQuery, output=ReceiptList, method="GET", path="/donations/receipts", tag=TAG)
def donation_receipts(ctx: Context, p: ReceiptQuery) -> ReceiptList:
    core.require(ctx)
    s = ctx.session
    q = select(DonReceipt).order_by(DonReceipt.year.desc(), DonReceipt.seq.desc())
    if p.year is not None:
        q = q.where(DonReceipt.year == p.year)
    if p.donor_id is not None:
        q = q.where(DonReceipt.donor_id == p.donor_id)
    years = sorted(set(s.scalars(select(DonReceipt.year).distinct())), reverse=True)
    return ReceiptList(items=receipts_out(s, list(s.scalars(q))), years=years)


@command("donation_receipt", "One receipt with the donations it certified.", input=ById, output=ReceiptOut,
         method="GET", path="/donations/receipts/{id}", tag=TAG)
def donation_receipt(ctx: Context, p: ById) -> ReceiptOut:
    core.require(ctx)
    r = ctx.session.get(DonReceipt, p.id)
    if r is None:
        raise NotFound()
    return receipt_out(ctx.session, r)


def _stored(ctx: Context, receipt_id: int) -> tuple[DonReceipt, bytes]:
    s = ctx.session
    r = s.get(DonReceipt, receipt_id)
    if r is None:
        raise NotFound()
    f = s.get(StoredFile, r.file_id) if r.file_id else None
    if f is None:
        raise CommandError("don_receipt_gone", 410)
    return r, filestore.read(f)


@command("donation_receipt_file", "The stored copy of a receipt as issued (PDF). Written to the audit log.",
         input=ById, output=None, method="GET", path="/donations/receipts/{id}/file", tag=TAG, audit=True,
         write=True)
def donation_receipt_file(ctx: Context, p: ById) -> FileResult:
    core.require(ctx)
    r, data = _stored(ctx, p.id)
    return FileResult(data, "application/pdf", "", filename=f"{message('don_file_receipt', ctx.lang)}-{r.number}.pdf")


@command("donation_receipt_duplicate", "A duplicate of an issued receipt for the donor (the original was lost): the "
         "stored copy marked „DUPLIKAT“ with today's date on every page; counted on the receipt. Written to the "
         "audit log.", input=ById, output=None, method="GET", path="/donations/receipts/{id}/duplicate", tag=TAG,
         audit=True, write=True)
def donation_receipt_duplicate(ctx: Context, p: ById) -> FileResult:
    core.require(ctx)
    r, data = _stored(ctx, p.id)
    if r.status == "cancelled":
        raise CommandError("don_receipt_cancelled", 409)
    day = today().isoformat()
    marked = forms.stamp(data, FORM["duplicate"].format(r.number, shown(r.issued_on, "de"), shown(day, "de")))
    r.duplicates += 1
    r.last_duplicate_on = day
    return FileResult(marked, "application/pdf", "",
                      filename=f"{message('don_file_duplicate', ctx.lang)}-{r.number}.pdf")


class CancelIn(In):
    id: int
    reason: Annotated[str, StringConstraints(min_length=1, max_length=500)]


@command("donation_receipt_cancel", "Cancel an issued receipt (wrong amount or donor, issued twice): it stays with "
         "its number and copy, marked cancelled with the reason; its donations can be corrected and certified "
         "again. Ask the donor to return the original.", input=CancelIn, output=ReceiptOut, method="POST",
         path="/donations/receipts/{id}/cancel", tag=TAG)
def donation_receipt_cancel(ctx: Context, p: CancelIn) -> ReceiptOut:
    core.require(ctx)
    s = ctx.session
    r = s.get(DonReceipt, p.id)
    if r is None:
        raise NotFound()
    if r.status == "cancelled":
        raise CommandError("don_receipt_cancelled", 409)
    r.status, r.cancelled_on, r.cancelled_by, r.cancel_reason = "cancelled", today().isoformat(), ctx.actor, p.reason
    s.flush()
    return receipt_out(s, r)

