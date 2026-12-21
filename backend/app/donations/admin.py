"""Commands of the donations: settings with the club's tax status, donors, donations (money, in kind, expense
waivers), donations from a bank statement's row. Right "donations" (board and treasurer)."""

from datetime import date
from typing import Annotated, Literal

from pydantic import AfterValidator, Field, StringConstraints
from sqlalchemy import case, exists, func, select

from .. import settings as club_settings
from ..commands import CommandError, Context, NotFound, command
from ..dates import today
from ..db import fold
from ..documents import Coord, signature_problem
from ..members import Day
from ..models import Member
from ..schemas import ById, Empty, In, Ok, Out, one_line
from . import core
from .core import TAG, DonationSettings
from .models import DonDonation, DonDonor, DonReceipt, DonReceiptLine

Text = Annotated[str, StringConstraints(max_length=200), AfterValidator(one_line)]
LongText = Annotated[str, StringConstraints(max_length=1000)]
Amount = Annotated[int, Field(ge=1, le=10_000_000_000)]
Kind = Literal["money", "in_kind", "expense"]
Way = Literal["", "transfer", "cash", "debit", "other"]


# --- settings --------------------------------------------------------------------------------------------------------

class FacsimileIn(In):
    strokes: list[Annotated[list[tuple[Coord, Coord]], Field(min_length=1, max_length=2000)]] = Field(max_length=300)
    ratio: float = Field(default=3, ge=1, le=6)


class SettingsIn(In):
    issuer_name: Text | None = None
    issuer_street: Text | None = None
    issuer_postcode: Annotated[str, StringConstraints(max_length=20)] | None = None
    issuer_city: Text | None = None
    tax_office: Text | None = None
    tax_number: Annotated[str, StringConstraints(max_length=40)] | None = None
    notice_kind: core.NoticeKind | None = None
    notice_date: Day | None = None
    notice_period: Annotated[str, StringConstraints(max_length=60)] | None = None
    purposes: Annotated[str, StringConstraints(max_length=500), AfterValidator(one_line)] | None = None
    purposes_60a: Annotated[str, StringConstraints(max_length=500), AfterValidator(one_line)] | None = None
    fees_not_deductible: bool | None = None
    place: Text | None = None
    signer_name: Text | None = None
    signer_role: Text | None = None
    machine: bool | None = None
    machine_notified_on: Day | None = None
    facsimile: FacsimileIn | None = None
    clear_facsimile: bool = False
    warn_days: int | None = Field(default=None, ge=0, le=730)


class SettingsOut(Out):
    issuer_name: str
    issuer_name_shown: str  # the club's name when none is set
    issuer_street: str
    issuer_postcode: str
    issuer_city: str
    tax_office: str
    tax_number: str
    notice_kind: str
    notice_date: str | None
    notice_period: str
    purposes: str
    purposes_60a: str
    fees_not_deductible: bool
    place: str
    signer_name: str
    signer_role: str
    machine: bool
    machine_notified_on: str | None
    has_facsimile: bool
    facsimile: dict | None  # strokes and ratio, to show the drawn signature
    warn_days: int
    # the state
    currency: str
    euro: bool  # receipts only in euros
    missing: list[str]  # field keys still needed
    valid_until: str | None  # receipts may be issued until this day (§ 63 Abs. 5 AO)
    days_left: int | None
    can_issue: bool  # today
    warn: bool  # within warn_days of the end, or over
    machine_ready: bool


def settings_out(ctx: Context, cfg: DonationSettings) -> SettingsOut:
    s = ctx.session
    until = core.valid_until(cfg)
    cur = club_settings.currency(s)
    gaps = core.missing(s, cfg)
    left = (until - today()).days if until else None
    return SettingsOut(
        **cfg.model_dump(exclude={"facsimile"}), issuer_name_shown=core.issuer_name(s, cfg),
        has_facsimile=bool(cfg.facsimile and cfg.facsimile.strokes),
        facsimile=cfg.facsimile.model_dump() if cfg.facsimile else None, currency=cur, euro=cur == "EUR",
        missing=gaps, valid_until=until.isoformat() if until else None, days_left=left,
        can_issue=cur == "EUR" and not gaps and left is not None and left >= 0,
        warn=left is not None and left <= cfg.warn_days, machine_ready=core.machine_ready(cfg))


@command("donation_settings", "The club's tax data for donation receipts (tax office, tax number, the latest "
         "exemption notice or § 60a AO notice, purposes), signer, machine-made receipts, and whether receipts may be "
         "issued today and until when.", input=Empty, output=SettingsOut, method="GET", path="/donations/settings",
         tag=TAG)
def donation_settings(ctx: Context, _: Empty) -> SettingsOut:
    core.require(ctx)
    return settings_out(ctx, core.load_settings(ctx.session))


@command("donation_settings_update", "Change the tax data for donation receipts. A notice cannot be dated in the "
         "future; null empties a date; machine-made receipts need the day the tax office was told and a signature "
         "drawn once.", input=SettingsIn, output=SettingsOut, method="PATCH", path="/donations/settings", tag=TAG)
def donation_settings_update(ctx: Context, p: SettingsIn) -> SettingsOut:
    core.require(ctx)
    s = ctx.session
    cfg = core.load_settings(s)
    data = p.model_dump(exclude_none=True, exclude={"facsimile", "clear_facsimile"})
    for key, future in (("notice_date", "don_notice_future"), ("machine_notified_on", "don_notified_future")):
        if key in data:
            if data[key] > today():
                raise CommandError(future, 400)
            data[key] = data[key].isoformat()
        elif key in p.model_fields_set:
            data[key] = None
    new = cfg.model_copy(update=data)
    if p.clear_facsimile:
        new.facsimile = None
    if p.facsimile is not None:
        strokes = [[(round(x, 3), round(y, 3)) for x, y in st] for st in p.facsimile.strokes]
        if problem := signature_problem(strokes, p.facsimile.ratio):
            raise CommandError(problem, 400)
        new.facsimile = core.Facsimile(strokes=strokes, ratio=p.facsimile.ratio)
    if new.machine and not core.machine_ready(new):
        raise CommandError("don_machine_needs_signature", 400)
    new = DonationSettings.model_validate(new.model_dump())
    club_settings.store(s, core.KEY, new)
    return settings_out(ctx, new)


# --- donors ----------------------------------------------------------------------------------------------------------

class DonorOut(Out):
    id: int
    member_id: int | None
    member_no: str
    name: str
    address: list[str]
    street: str
    postcode: str
    city: str
    country: str
    note: str
    external: bool  # not a member (or a member deleted for good)
    forgotten: bool  # a member deleted for good: name and address of then, kept as a record
    anonymised: bool
    archived: bool  # a former member in the archive
    donations: int
    total: int  # all donations
    open: int  # donations of money and expense waivers without a receipt


class DonorList(Out):
    items: list[DonorOut]


def donors_out(ctx: Context, ids: list[int] | None = None) -> list[DonorOut]:
    """Donors (default: all) as answered; the number of queries does not grow with them."""
    s = ctx.session
    certified = exists().where(DonReceiptLine.donation_id == DonDonation.id, DonReceipt.id == DonReceiptLine.receipt_id,
                               DonReceipt.status == "issued")
    is_open = case(((DonDonation.kind != "in_kind") & ~certified, 1), else_=0)
    q = select(DonDonation.donor_id, func.count(), func.sum(DonDonation.amount), func.sum(is_open)) \
        .group_by(DonDonation.donor_id)
    if ids is not None:
        q = q.where(DonDonation.donor_id.in_(ids))
    sums = {donor_id: (int(n), int(total), int(open_)) for donor_id, n, total, open_ in s.execute(q)}
    return [_donor_out(ctx, d, m, *sums.get(d.id, (0, 0, 0))) for d, m in core.donors(s, ids).values()]


def donor_out(ctx: Context, d: DonDonor) -> DonorOut:
    return donors_out(ctx, [d.id])[0]


def _donor_out(ctx: Context, d: DonDonor, m: Member | None, donations: int, total: int, open_: int) -> DonorOut:
    s = ctx.session
    return DonorOut(id=d.id, member_id=d.member_id, member_no=m.member_no if m else "",
                    name=core.donor_name(s, d, ctx.lang), address=core.donor_address(s, d), street=d.street,
                    postcode=d.postcode, city=d.city, country=d.country, note=d.note, external=d.member_id is None,
                    forgotten=d.forgotten_on is not None, anonymised=d.anonymised_on is not None,
                    archived=bool(m and m.archived_on), donations=donations, total=total, open=open_)


@command("donation_donors", "Donors: members who gave and external donors, with their number of donations, total and "
         "donations without a receipt.", input=Empty, output=DonorList, method="GET", path="/donations/donors", tag=TAG)
def donation_donors(ctx: Context, _: Empty) -> DonorList:
    core.require(ctx)
    return DonorList(items=sorted(donors_out(ctx), key=lambda x: (x.anonymised, fold(x.name))))


class DonorIn(In):
    name: Annotated[str, StringConstraints(min_length=1, max_length=200), AfterValidator(one_line)]
    street: Text = ""
    postcode: Annotated[str, StringConstraints(max_length=20)] = ""
    city: Text = ""
    country: Annotated[str, StringConstraints(max_length=60)] = ""
    note: Annotated[str, StringConstraints(max_length=500)] = ""


class DonorUpdate(DonorIn):
    id: int


@command("donation_donor_create", "Add an external donor (a person or company that is no member): name and address, "
         "the least a receipt needs.", input=DonorIn, output=DonorOut, method="POST", path="/donations/donors",
         tag=TAG)
def donation_donor_create(ctx: Context, p: DonorIn) -> DonorOut:
    core.require(ctx)
    d = DonDonor(**p.model_dump())
    ctx.session.add(d)
    ctx.session.flush()
    return donor_out(ctx, d)


def _external(ctx: Context, donor_id: int) -> DonDonor:
    d = ctx.session.get(DonDonor, donor_id)
    if d is None or d.anonymised_on:  # after the retention nothing personal comes back
        raise NotFound()
    if d.member_id is not None:
        raise CommandError("don_donor_is_member", 409)
    return d


@command("donation_donor_update", "Change an external donor's name, address or note (a member's are changed in the "
         "member list). Issued receipts keep what they printed.", input=DonorUpdate, output=DonorOut,
         method="PATCH", path="/donations/donors/{id}", tag=TAG)
def donation_donor_update(ctx: Context, p: DonorUpdate) -> DonorOut:
    core.require(ctx)
    d = _external(ctx, p.id)
    for key, value in p.model_dump(exclude={"id"}).items():
        setattr(d, key, value)
    return donor_out(ctx, d)


@command("donation_donor_delete", "Remove a donor without donations or receipts (those are kept as records).",
         input=ById, output=Ok, method="DELETE", path="/donations/donors/{id}", tag=TAG)
def donation_donor_delete(ctx: Context, p: ById) -> Ok:
    core.require(ctx)
    s = ctx.session
    d = s.get(DonDonor, p.id)
    if d is None:
        raise NotFound()
    if s.scalar(select(DonDonation.id).where(DonDonation.donor_id == d.id).limit(1)) is not None or \
            s.scalar(select(DonReceipt.id).where(DonReceipt.donor_id == d.id).limit(1)) is not None:
        raise CommandError("don_donor_has_donations", 409)
    s.delete(d)
    return Ok()


# --- donations -------------------------------------------------------------------------------------------------------

class DonationIn(In):
    donor_id: int | None = None  # an existing donor …
    member_id: int | None = None  # … or a member (becomes a donor)
    kind: Kind = "money"
    received_on: Day  # expense waiver: the day of the waiver
    amount: Amount  # in kind: the value
    way: Way = ""
    description: LongText = ""
    origin: Literal["", "business", "private", "unknown"] = ""
    valuation: LongText = ""
    valuation_documents: bool = False
    claim_basis: Literal["", "statute", "contract"] = ""
    claim_granted_on: Day | None = None
    claim_due_on: Day | None = None
    claim_regular: bool = False
    claim_earnest: bool = False  # expense: confirmed granted in earnest, not on condition of the waiver
    club_able: bool = False  # expense: confirmed the club could have paid
    note: Annotated[str, StringConstraints(max_length=500)] = ""
    import_entry_id: int | None = None  # booked from this row of a bank statement
    confirm_not_fee: bool = False  # the bank row looks like a membership fee and is a donation all the same


class DonationUpdate(DonationIn):
    id: int


class DonationOut(Out):
    id: int
    donor_id: int
    donor_name: str
    member_id: int | None
    kind: str
    received_on: str
    amount: int
    currency: str
    way: str
    waiver: bool
    description: str
    origin: str
    valuation: str
    valuation_documents: bool
    claim_basis: str
    claim_granted_on: str | None
    claim_due_on: str | None
    claim_regular: bool
    note: str
    from_bank: bool
    receipt_id: int | None  # the issued receipt that certifies it
    receipt_number: str
    small: bool  # up to 300 euros through a bank: the simplified proof is enough (§ 50 Abs. 4 EStDV)
    created_at: str


class DonationList(Out):
    items: list[DonationOut]
    total: int
    years: list[int]
    currency: str


def donation_out(ctx: Context, d: DonDonation, receipts: dict[int, DonReceipt] | None = None,
                 donors: dict[int, tuple[DonDonor, Member | None]] | None = None) -> DonationOut:
    s = ctx.session
    r = (receipts if receipts is not None else core.certified_by(s, [d.id])).get(d.id)
    donor = donors[d.donor_id][0] if donors and d.donor_id in donors else s.get(DonDonor, d.donor_id)
    return DonationOut(
        id=d.id, donor_id=d.donor_id, donor_name=core.donor_name(s, donor, ctx.lang) if donor else "",
        member_id=donor.member_id if donor else None, kind=d.kind, received_on=d.received_on, amount=d.amount,
        currency=d.currency, way=d.way, waiver=d.waiver, description=d.description, origin=d.origin,
        valuation=d.valuation, valuation_documents=d.valuation_documents, claim_basis=d.claim_basis,
        claim_granted_on=d.claim_granted_on, claim_due_on=d.claim_due_on, claim_regular=d.claim_regular,
        note=d.note, from_bank=d.bank_ref is not None, receipt_id=r.id if r else None,
        receipt_number=r.number if r else "",
        small=d.kind == "money" and d.way in core.BANK_WAYS and d.currency == "EUR"
        and d.amount <= core.SMALL_DONATION, created_at=d.created_at)


class DonationQuery(In):
    year: int | None = Field(default=None, ge=1900, le=2100)
    donor_id: int | None = None
    open: bool = False  # only donations without a receipt


@command("donations_list", "Donations of a year (default: all), of one donor, or only those without a receipt; with "
         "the receipt that certifies each.", input=DonationQuery, output=DonationList, method="GET",
         path="/donations", tag=TAG)
def donations_list(ctx: Context, p: DonationQuery) -> DonationList:
    core.require(ctx)
    s = ctx.session
    q = select(DonDonation).order_by(DonDonation.received_on.desc(), DonDonation.id.desc())
    if p.year is not None:
        q = q.where(DonDonation.received_on.between(f"{p.year}-01-01", f"{p.year}-12-31"))
    if p.donor_id is not None:
        q = q.where(DonDonation.donor_id == p.donor_id)
    rows = list(s.scalars(q))
    receipts = core.certified_by(s, [d.id for d in rows])
    if p.open:
        rows = [d for d in rows if d.id not in receipts]
    donors = core.donors(s, {x.donor_id for x in rows})
    years = sorted({int(y) for (y,) in s.execute(select(func.substr(DonDonation.received_on, 1, 4)).distinct())},
                   reverse=True)
    return DonationList(items=[donation_out(ctx, d, receipts, donors) for d in rows],
                        total=sum(d.amount for d in rows), years=years, currency=club_settings.currency(s))


@command("donation_get", "One donation.", input=ById, output=DonationOut, method="GET", path="/donations/{id}",
         tag=TAG)
def donation_get(ctx: Context, p: ById) -> DonationOut:
    core.require(ctx)
    d = ctx.session.get(DonDonation, p.id)
    if d is None:
        raise NotFound()
    return donation_out(ctx, d)


def add_months(d: date, months: int) -> date:
    y, m = divmod(d.month - 1 + months, 12)
    year, month = d.year + y, m + 1
    for day in (d.day, 30, 29, 28):
        try:
            return date(year, month, day)
        except ValueError:
            continue
    raise ValueError(d)


def _check(ctx: Context, p: DonationIn) -> None:
    """The rules of a donation before it is stored: not in the future; in kind with description and origin; an
    expense waiver with its prerequisites (BMF-Schreiben vom 24. August 2016): a claim granted by the statute or a
    contract before it fell due, in earnest and not on condition of the waiver, a club able to pay, and a waiver soon
    after it fell due (three months; one year for claims of a regular activity)."""
    if p.received_on > today():
        raise CommandError("don_future", 400)
    if p.kind == "in_kind" and (not p.description.strip() or not p.origin):
        raise CommandError("don_in_kind_fields", 400)
    if p.kind == "expense":
        if not p.claim_basis or p.claim_granted_on is None or p.claim_due_on is None:
            raise CommandError("don_expense_fields", 400)
        if p.claim_granted_on > p.claim_due_on:
            raise CommandError("don_claim_after_due", 400, p.claim_granted_on.isoformat(), p.claim_due_on.isoformat())
        if not p.claim_earnest:
            raise CommandError("don_claim_conditional", 400)
        if not p.club_able:
            raise CommandError("don_claim_unable", 400)
        if p.received_on < p.claim_due_on:
            raise CommandError("don_waiver_before_due", 400, p.claim_due_on.isoformat())
        deadline = add_months(p.claim_due_on, 12 if p.claim_regular else 3)
        if p.received_on > deadline:
            raise CommandError("don_waiver_late", 400, deadline.isoformat())


def _donor(ctx: Context, p: DonationIn) -> DonDonor:
    s = ctx.session
    if p.donor_id is not None:
        d = s.get(DonDonor, p.donor_id)
        if d is None or d.anonymised_on:
            raise NotFound()
        return d
    if p.member_id is not None:
        return core.donor_for_member(s, p.member_id)
    raise CommandError("don_donor_needed", 400)


def _apply(d: DonDonation, p: DonationIn, donor: DonDonor) -> None:
    d.donor_id, d.kind, d.received_on, d.amount = donor.id, p.kind, p.received_on.isoformat(), p.amount
    money_like = p.kind == "money"
    d.way = p.way if money_like else ""
    d.waiver = p.kind == "expense"
    d.description = p.description if p.kind != "money" else ""
    d.origin = p.origin if p.kind == "in_kind" else ""
    d.valuation = p.valuation if p.kind == "in_kind" else ""
    d.valuation_documents = p.valuation_documents if p.kind == "in_kind" else False
    expense = p.kind == "expense"
    d.claim_basis = p.claim_basis if expense else ""
    d.claim_granted_on = p.claim_granted_on.isoformat() if expense and p.claim_granted_on else None
    d.claim_due_on = p.claim_due_on.isoformat() if expense and p.claim_due_on else None
    d.claim_regular = p.claim_regular if expense else False
    d.note = p.note


def _as_booked(p: DonationIn, amount: int, day: str) -> DonationIn:
    """The input of a donation from a bank statement: whatever was sent, it is the money the bank booked."""
    return p.model_copy(update={"kind": "money", "way": "transfer", "amount": amount,
                                "received_on": date.fromisoformat(day)})


@command("donation_create", "Record a donation: money (with the way it came), in kind (description, value, origin "
         "and how it was valued) or an expense waiver (Aufwandsspende, with its prerequisites). From a bank "
         "statement's row (`import_entry_id`) the row is taken as a donation once and no longer offered as a fee "
         "payment; a row that belongs to a membership fee is refused.", input=DonationIn, output=DonationOut,
         method="POST", path="/donations", tag=TAG)
def donation_create(ctx: Context, p: DonationIn) -> DonationOut:
    core.require(ctx)
    s = ctx.session
    from . import bank

    row = bank.bookable_row(ctx, p) if p.import_entry_id is not None else None
    if row is not None:
        p = _as_booked(p, row.amount_cents, row.booked_on)
    _check(ctx, p)
    donor = _donor(ctx, p)
    d = DonDonation(currency=club_settings.currency(s), created_by=ctx.actor)
    _apply(d, p, donor)
    if row is not None:
        bank.take_row(d, row)
    s.add(d)
    s.flush()
    return donation_out(ctx, d)


@command("donation_update", "Correct a donation that no issued receipt certifies (cancel the receipt first).",
         input=DonationUpdate, output=DonationOut, method="PUT", path="/donations/{id}", tag=TAG)
def donation_update(ctx: Context, p: DonationUpdate) -> DonationOut:
    core.require(ctx)
    s = ctx.session
    d = s.get(DonDonation, p.id)
    if d is None:
        raise NotFound()
    core.check_not_certified(s, d)
    booked = _as_booked(p, d.amount, d.received_on) if d.bank_ref is not None else p
    _check(ctx, booked)
    donor = _donor(ctx, booked)
    _apply(d, booked, donor)
    s.flush()
    return donation_out(ctx, d)


@command("donation_delete", "Remove a donation that no issued receipt certifies (receipts that were cancelled keep "
         "their copy of it). A row of a bank statement it came from is offered again.", input=ById, output=Ok,
         method="DELETE", path="/donations/{id}", tag=TAG)
def donation_delete(ctx: Context, p: ById) -> Ok:
    core.require(ctx)
    s = ctx.session
    d = s.get(DonDonation, p.id)
    if d is None:
        raise NotFound()
    core.check_not_certified(s, d)
    if d.bank_ref is not None:
        from . import bank

        bank.release_row(s, d)
    s.delete(d)
    return Ok()


# --- what is open for receipts ---------------------------------------------------------------------------------------

class OpenDonor(Out):
    donor_id: int
    name: str
    address_ok: bool
    count: int
    total: int
    in_kind: int  # donations in kind without receipt (each gets its own)
    in_kind_total: int  # their value


class OpenList(Out):
    year: int
    items: list[OpenDonor]


class OpenQuery(In):
    year: int = Field(ge=1900, le=2100)


@command("donations_open", "Donors with donations of a year that no receipt certifies yet: money and expense waivers "
         "for a collective receipt, donations in kind for one each.", input=OpenQuery, output=OpenList,
         method="GET", path="/donations/open", tag=TAG)
def donations_open(ctx: Context, p: OpenQuery) -> OpenList:
    core.require(ctx)
    s = ctx.session
    rows = list(s.scalars(select(DonDonation).where(
        DonDonation.received_on.between(f"{p.year}-01-01", f"{p.year}-12-31"))))
    certified = core.certified_by(s, [d.id for d in rows])
    by_donor: dict[int, list[DonDonation]] = {}
    for d in rows:
        if d.id not in certified:
            by_donor.setdefault(d.donor_id, []).append(d)
    items = []
    for donor_id, (donor, _) in core.donors(s, by_donor).items():
        ds = by_donor[donor_id]
        cash = [d for d in ds if d.kind != "in_kind"]
        items.append(OpenDonor(donor_id=donor_id, name=core.donor_name(s, donor, ctx.lang),
                               address_ok=len(core.donor_address(s, donor)) >= 2, count=len(cash),
                               total=sum(d.amount for d in cash), in_kind=len(ds) - len(cash),
                               in_kind_total=sum(d.amount for d in ds if d.kind == "in_kind")))
    items.sort(key=lambda x: fold(x.name))
    return OpenList(year=p.year, items=items)


# --- reading a bank row ----------------------------------------------------------------------------------------------

class BankRowOut(Out):
    id: int
    booked_on: str
    amount: int
    currency: str
    counterparty: str
    remittance: str
    bookable: bool
    problem: str  # why not: an i18n code, or ""
    maybe_fee: bool  # amount and name or words look like a membership fee: ask before booking
    donors: list[DonorOut]  # donors whose name is in the counterparty
    members: list[dict]  # members whose name is in the counterparty: id, name, member_no


@command("donation_bank_row", "A row of a read bank statement as the start of a donation: amount, day, who sent it, "
         "whether it can become a donation, and donors or members whose name fits.", input=ById, output=BankRowOut,
         method="GET", path="/donations/bank-rows/{id}", tag=TAG)
def donation_bank_row(ctx: Context, p: ById) -> BankRowOut:
    core.require(ctx)
    from . import bank

    s = ctx.session
    e, problem, maybe_fee = bank.inspect_row(ctx, p.id)
    sender = bank.name_words(e.counterparty)
    known = core.donors(s)
    hits = [d.id for d, _ in known.values() if not d.anonymised_on and bank.fits(core.donor_name(s, d), sender)][:10]
    donors = donors_out(ctx, hits)
    is_donor = {m.id for _, m in known.values() if m is not None}
    members = [{"id": id_, "name": f"{first} {last}", "member_no": no} for id_, first, last, no in s.execute(
        select(Member.id, Member.first_name, Member.last_name, Member.member_no)
        .where(Member.archived_on.is_(None)).order_by(Member.id))
        if id_ not in is_donor and bank.fits(f"{first} {last}", sender)]
    return BankRowOut(id=e.id, booked_on=e.booked_on, amount=e.amount_cents, currency=e.currency,
                      counterparty=e.counterparty, remittance=e.remittance, bookable=not problem, problem=problem,
                      maybe_fee=maybe_fee, donors=donors, members=members[:10])
