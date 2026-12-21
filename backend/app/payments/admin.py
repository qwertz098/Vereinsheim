"""Commands of the payment status (tag "payments", module "fees", right "fees": board and treasurer).

Open items overall and per member, recording payments, returns (with the return fee) and write-offs by hand, undoing
an entry, moving a credit, the settings, and the export of the list. Bank statements: `imports.py`; further claims,
reminders and receipts: `further.py`, `papers.py`.
"""

import json
from datetime import date, timedelta
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, Field, StringConstraints, model_validator
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from .. import consents, modules, money, sheets, worker
from .. import letterhead as club_letterhead
from .. import settings as club_settings
from ..commands import CommandError, Context, NotFound, command
from ..dates import today
from ..db import fold
from ..feeruns import MODULE, Line, fee_settings
from ..i18n import message as text_of
from ..models import FeeItem, FeeRun, Member, MemberFee
from ..payrequests import club_account, reference
from ..schemas import ById, Empty, In, Ok, Out
from . import core
from .claims import request_now
from .models import FeeClaim, Payment

TAG = "payments"
Amount = Annotated[int, Field(ge=1, le=100_000_00)]
Note = Annotated[str, StringConstraints(max_length=500)]
StateFilter = Literal["owed", "overdue", "expected", "open", "part", "paid", "credit", "returned", "written_off",
                      "carried", "all"]


# --- settings --------------------------------------------------------------------------------------------------------

class PaymentSettingsOut(Out, core.PaymentSettings):
    return_fee_clause: bool  # the sign-up's mandate wording holds the clause on return fees (portal setting)
    reason_codes: list[str]  # every SEPA reason code known
    currency: str


class PaymentSettingsUpdate(In):
    assume_paid_days: int | None = Field(default=None, ge=0, le=60)
    return_bank_fee_cents: int | None = Field(default=None, ge=0, le=100_00)
    return_pass_on: bool | None = None
    return_extra_cents: int | None = Field(default=None, ge=0, le=100_00)
    return_claim_by: Literal["run", "request"] | None = None
    carry_over: bool | None = None
    reminder_after_days: int | None = Field(default=None, ge=0, le=365)
    reminder_days: int | None = Field(default=None, ge=0, le=365)
    fault_codes: Annotated[list[str], AfterValidator(core._codes)] | None = None  # the payer caused it: fee


def _settings_out(s: Session) -> PaymentSettingsOut:
    return PaymentSettingsOut(**core.payment_settings(s).model_dump(),
                              return_fee_clause=consents.portal_settings(s).return_fee_clause,
                              reason_codes=sorted(core.REASON_CODES),
                              currency=club_settings.currency(s))


@command("payment_settings", "Settings of the payment status: when a SEPA debit counts as collected, the return "
         "debit fee, carrying open amounts into the next run, reminders.", input=Empty, output=PaymentSettingsOut,
         method="GET", path="/payments/settings", tag=TAG)
def payment_settings_get(ctx: Context, _: Empty) -> PaymentSettingsOut:
    modules.require(ctx, MODULE)
    return _settings_out(ctx.session)


@command("payment_settings_update", "Change settings of the payment status. Fields left out stay.",
         input=PaymentSettingsUpdate, output=PaymentSettingsOut, method="PATCH", path="/payments/settings", tag=TAG)
def payment_settings_update(ctx: Context, p: PaymentSettingsUpdate) -> PaymentSettingsOut:
    modules.require(ctx, MODULE)
    s = ctx.session
    club_settings.store(s, "payments", core.payment_settings(s).model_copy(update=p.model_dump(exclude_none=True)))
    return _settings_out(s)


# --- claims ----------------------------------------------------------------------------------------------------------

class EntryOut(Out):
    id: int
    booked_on: date
    amount_cents: int  # + received, - returned or paid back
    way: core.Way
    reason: str  # a return's reason code
    note: str
    counterparty: str
    actor: str
    receipt_no: int | None  # a cash payment's receipt
    receipt_label: str  # its number as the club shows it (letterhead.ReceiptSettings), "" without
    carried_to_run: int | None  # carry: the run that took the amount over
    imported: bool  # booked from a bank statement
    assumed: bool  # booked by the daily job (a SEPA debit taken as collected)
    reverses_id: int | None  # this entry undoes that one
    reversed: bool  # undone by a reversal entry (a cash receipt is then cancelled, its number kept)
    reversible: bool  # may be undone by the caller now


class ClaimOut(Out):
    item_id: int
    run_id: int
    run_kind: str  # main | supplement | extra (further claims)
    period_start: date
    period_end: date
    payer_member_id: int | None
    family_id: int | None
    payer_name: str  # "" once anonymised (a member deleted for good)
    names: str  # for whom
    amount_cents: int
    paid_cents: int
    open_cents: int  # negative: a credit
    state: core.State
    overdue: bool
    due_on: date | None
    method: Literal["sepa", "transfer", "cash"]
    return_reason: str
    reminder_level: int  # 0, 1 or 2
    reminded_on: date | None
    reminder_due: bool  # overdue long enough for the next reminder (settings)
    currency: str
    reference: str


class Totals(Out):
    count: int
    amount_cents: int
    paid_cents: int
    open_cents: int  # owed (not counting credits)
    credit_cents: int
    overdue: int


class ClaimPage(Out):
    items: list[ClaimOut]
    total: int  # claims that fit the filter (items holds `limit` of them from `offset`)
    totals: Totals
    pending: int  # further claims waiting for a run


class ClaimFilter(In):
    state: StateFilter = "owed"  # owed: open, part paid or returned; overdue: owed and past the due day
    member_id: int | None = None  # claims this member pays
    family_id: int | None = None
    run_id: int | None = None
    q: Annotated[str, StringConstraints(max_length=100)] = ""
    period_from: date | None = None  # runs whose period ends on or after this day
    period_to: date | None = None  # runs whose period starts on or before this day
    limit: int = Field(default=200, ge=1, le=1000)
    offset: int = Field(default=0, ge=0)


def _names(item: FeeItem) -> str:
    return ", ".join(dict.fromkeys(x.get("name") or "" for x in json.loads(item.lines) if x.get("name")))


def _reminder_due(c: core.ClaimState, cfg: core.PaymentSettings, day: date) -> bool:
    if not c.overdue or c.reminder_level >= 2:
        return False
    since = date.fromisoformat(c.reminded_on) if c.reminded_on else c.due_on
    return since is None or since + timedelta(days=cfg.reminder_after_days) <= day


def claim_out(s: Session, c: core.ClaimState, cfg: core.PaymentSettings, account, day: date) -> ClaimOut:
    item, run = c.item, c.run
    return ClaimOut(item_id=item.id, run_id=run.id, run_kind=run.kind,
                    period_start=date.fromisoformat(run.period_start), period_end=date.fromisoformat(run.period_end),
                    payer_member_id=item.payer_member_id, family_id=item.family_id, payer_name=item.payer_name,
                    names=_names(item),
                    amount_cents=item.amount_cents, paid_cents=c.paid_cents, open_cents=c.open_cents,
                    state=c.state, overdue=c.overdue, due_on=c.due_on, method=c.method,
                    return_reason=c.return_reason, reminder_level=c.reminder_level,
                    reminded_on=date.fromisoformat(c.reminded_on) if c.reminded_on else None,
                    reminder_due=_reminder_due(c, cfg, day), currency=run.currency,
                    reference=reference(run, item, account) if item.problem != "no_payer" else "")


def _wanted(c: core.ClaimState, state: str) -> bool:
    if state == "all":
        return True
    if state == "owed":
        return c.state in core.OWED
    if state == "overdue":
        return c.overdue
    return c.state == state


def filtered(s: Session, p: ClaimFilter) -> list[core.ClaimState]:
    """The claims that fit the filter, sorted by payer and period: payer, family, run, period and name are SQL
    conditions; the state comes from the grouped sums of the items found (core.claims)."""
    query = core.claims_query()
    if p.member_id is not None:
        query = query.where(FeeItem.payer_member_id == p.member_id)
    if p.family_id is not None:
        in_family = select(Member.id).where(Member.family_id == p.family_id)
        query = query.where(or_(FeeItem.family_id == p.family_id, FeeItem.payer_member_id.in_(in_family)))
    if p.run_id is not None:
        query = query.where(FeeItem.run_id == p.run_id)
    if p.period_from is not None:
        query = query.where(FeeRun.period_end >= p.period_from.isoformat())
    if p.period_to is not None:
        query = query.where(FeeRun.period_start <= p.period_to.isoformat())
    for word in fold(p.q).split():
        query = query.where(func.instr(func.vh_fold(FeeItem.payer_name + " " + FeeItem.lines), word) > 0)
    found = [c for c in core.claims(s, s.scalars(query)) if _wanted(c, p.state)]
    found.sort(key=lambda c: (fold(c.item.payer_name), c.run.period_start, c.item.id))
    return found


def totals(found: list[core.ClaimState]) -> Totals:
    return Totals(count=len(found), amount_cents=sum(c.amount_cents for c in found),
                  paid_cents=sum(c.paid_cents for c in found),
                  open_cents=sum(c.open_cents for c in found if c.open_cents > 0 and c.state != "expected"),
                  credit_cents=-sum(c.open_cents for c in found if c.open_cents < 0),
                  overdue=sum(1 for c in found if c.overdue))


@command("payment_claim_list", "Claims of final fee runs with their payment state (expected, open, part paid, "
         "paid, credit, returned, written off, carried over), filtered by state, payer, family, run, period and name; "
         "with totals.", input=ClaimFilter, output=ClaimPage, method="GET", path="/payments/claims", tag=TAG)
def payment_claim_list(ctx: Context, p: ClaimFilter) -> ClaimPage:
    modules.require(ctx, MODULE)
    s, day = ctx.session, today()
    found = filtered(s, p)
    cfg, account = core.payment_settings(s), club_account(s, fee_settings(s))
    pending = s.scalar(select(func.count()).select_from(FeeClaim).where(FeeClaim.run_id.is_(None))) or 0
    page = found[p.offset:p.offset + p.limit]
    return ClaimPage(items=[claim_out(s, c, cfg, account, day) for c in page], total=len(found),
                     totals=totals(found), pending=pending)


class ReminderOut(Out):
    level: int
    due_on: date
    open_cents: int
    way: str
    message_id: int | None
    actor: str
    created_at: str


class ClaimDetail(ClaimOut):
    lines: list[Line]
    entries: list[EntryOut]
    reminders: list[ReminderOut]
    payer_stopped: bool  # a return of the payer forbids another direct debit until a new mandate
    fee_suggestion_cents: int  # what a return the payer caused would charge now (settings, the payer's mandate)
    fee_clause: bool  # the payer's signed mandate allows passing on a return fee


def fee_clause(s: Session, member_id: int | None) -> bool:
    """Whether the payer's signed mandate allows passing on a return fee (member_fee.fee_clause)."""
    row = s.get(MemberFee, member_id) if member_id else None
    return bool(row and row.fee_clause)


def _entry_out(s: Session, p: Payment, reversed_ids: set[int], charged: set[int]) -> EntryOut:
    run_id = None
    if p.carried_to is not None:
        target = s.get(FeeItem, p.carried_to)
        run_id = target.run_id if target else None
    assumed = p.actor == "system" and p.way == "sepa"
    undone = p.id in reversed_ids
    reversible = p.reverses_id is None and not undone and p.carried_to is None and not assumed and \
        p.id not in charged and p.way not in ("carry",)
    return EntryOut(id=p.id, booked_on=date.fromisoformat(p.booked_on), amount_cents=p.amount_cents,
                    way=p.way, reason=p.reason, note=p.note, counterparty=p.counterparty,
                    actor=p.actor, receipt_no=p.receipt_no,
                    receipt_label=club_letterhead.cash_receipt_no(s, p.receipt_no, p.booked_on), carried_to_run=run_id,
                    imported=p.import_id is not None,
                    assumed=assumed, reverses_id=p.reverses_id, reversed=undone, reversible=reversible)


def detail(s: Session, item_id: int) -> ClaimDetail:
    from .claims import stopped_payers
    from .models import PaymentReminder

    c = core.claim(s, item_id)
    cfg, day = core.payment_settings(s), today()
    base = claim_out(s, c, cfg, club_account(s, fee_settings(s)), day)
    rows = core.entries(s, item_id)
    reversed_ids = {p.reverses_id for p in rows if p.reverses_id is not None}
    charged = {f.origin_payment_id for f in s.scalars(select(FeeClaim).where(
        FeeClaim.origin_payment_id.in_([p.id for p in rows]), FeeClaim.run_id.is_not(None)))
        if f.origin_payment_id is not None}
    payer = s.get(Member, c.item.payer_member_id) if c.item.payer_member_id else None
    reminders = [ReminderOut(level=r.level, due_on=date.fromisoformat(r.due_on), open_cents=r.open_cents, way=r.way,
                             message_id=r.message_id, actor=r.actor, created_at=r.sent_at or r.created_at)
                 for r in s.scalars(select(PaymentReminder).where(PaymentReminder.item_id == item_id,
                                                                  PaymentReminder.sent_at.is_not(None))
                                    .order_by(PaymentReminder.id))]
    return ClaimDetail(**base.model_dump(), lines=[Line(**x) for x in json.loads(c.item.lines)],
                       entries=[_entry_out(s, p, reversed_ids, charged) for p in rows], reminders=reminders,
                       payer_stopped=bool(payer and payer.id in stopped_payers(s, [payer])),
                       fee_suggestion_cents=core.return_fee(cfg, cfg.fault_codes[0] if cfg.fault_codes else "AM04",
                                                            fee_clause(s, c.item.payer_member_id)),
                       fee_clause=fee_clause(s, c.item.payer_member_id))


@command("payment_claim_get", "One claim with its lines, its history of payments and its reminders.", input=ById,
         output=ClaimDetail, method="GET", path="/payments/claims/{id}", tag=TAG)
def payment_claim_get(ctx: Context, p: ById) -> ClaimDetail:
    modules.require(ctx, MODULE)
    return detail(ctx.session, p.id)


# --- recording by hand -----------------------------------------------------------------------------------------------

class RecordIn(In):
    id: int  # the claim (fee item)
    amount_cents: Amount  # always positive; a refund pays back, a correction may lower (negative: True)
    way: Literal["transfer", "cash", "sepa", "correction", "refund"] = "transfer"
    negative: bool = False  # a correction that lowers what was received
    booked_on: date | None = None  # default today
    note: Note = ""
    counterparty: Annotated[str, StringConstraints(max_length=140)] = ""


def _day(value: date | None) -> date:
    day = value or today()
    if day > today():
        raise CommandError("payment_date_future", 400)
    return day


def _owed_claim(s: Session, item_id: int) -> core.ClaimState:
    return core.claim(s, item_id)  # NotFound for drafts and cancelled runs: no claims


@command("payment_record", "Record a payment of a claim by hand: a transfer, cash (with a receipt), a SEPA debit, a "
         "correction or a refund. More than owed leaves a credit; less leaves it part paid.", input=RecordIn,
         output=ClaimDetail, method="POST", path="/payments/claims/{id}/payments", tag=TAG)
def payment_record(ctx: Context, p: RecordIn) -> ClaimDetail:
    modules.require(ctx, MODULE)
    s = ctx.session
    c = _owed_claim(s, p.id)
    if p.negative and p.way != "correction":
        raise CommandError("payment_negative_way", 400)
    amount = -p.amount_cents if p.negative or p.way == "refund" else p.amount_cents
    if amount < 0 and p.amount_cents > c.paid_cents:
        # money goes back only out of what was received: a refund or a correction never takes it below nothing
        raise CommandError("payment_more_than_received", 409)
    if p.way == "sepa" and not c.item.end_to_end_id:
        raise CommandError("payment_not_debit", 409)
    core.book(s, ctx, c.item, amount, p.way, _day(p.booked_on), note=p.note, counterparty=p.counterparty)
    return detail(s, p.id)


class WriteOffIn(In):
    id: int
    note: Annotated[str, StringConstraints(min_length=1, max_length=500)]  # why
    booked_on: date | None = None


@command("payment_write_off", "Write off what is still open of a claim (with the reason); undo by deleting the "
         "entry.", input=WriteOffIn, output=ClaimDetail, method="POST", path="/payments/claims/{id}/write-off",
         tag=TAG)
def payment_write_off(ctx: Context, p: WriteOffIn) -> ClaimDetail:
    modules.require(ctx, MODULE)
    s = ctx.session
    c = _owed_claim(s, p.id)
    if c.open_cents <= 0 or c.state == "expected":
        raise CommandError("payment_nothing_open", 409)
    core.book(s, ctx, c.item, c.open_cents, "write_off", _day(p.booked_on), note=p.note)
    return detail(s, p.id)


class ReturnIn(In):
    id: int  # the claim collected by SEPA direct debit
    reason: Annotated[str, StringConstraints(pattern=r"^[A-Z0-9]{4}$")] = "MS03"  # SEPA reason code
    booked_on: date | None = None
    note: Note = ""
    # the return fee: null follows the settings (pass on the bank's fee when the payer caused it and the mandate said
    # so); true charges fee_cents (or the settings' amount), false charges nothing
    charge_fee: bool | None = None
    fee_cents: int | None = Field(default=None, ge=0, le=core.MAX_FEE)
    claim_by: Literal["run", "request"] | None = None  # null: as the settings say


class ReturnOut(ClaimDetail):
    fee_claim_id: int | None  # the return fee as a further claim
    fee_cents: int
    fee_run_id: int | None  # asked for at once: the extra run with its payment request


def record_return(s: Session, ctx: Context, item: FeeItem, booked_on: date, reason: str, *, note: str = "",
                  charge_fee: bool | None = None, fee_cents: int | None = None, bank_fee: int | None = None,
                  claim_by: str | None = None, bank_ref: str | None = None, import_id: int | None = None,
                  counterparty: str = "") -> tuple[Payment, FeeClaim | None, FeeRun | None]:
    """A SEPA debit came back: if it was not booked as collected yet, it is now (it was collected, then returned;
    the two belong together, `pair_id`, and are undone together), then the return takes the collected amount back;
    the return fee becomes a further claim (settings, the payer's mandate)."""
    if not item.end_to_end_id:
        raise CommandError("payment_not_debit", 409)
    c = core.claim(s, item.id)
    run = c.run
    collected = c.sums.total("sepa", "return")
    first: Payment | None = None
    if not c.sums.has("sepa"):
        day = date.fromisoformat(run.collection_date) if run.collection_date else booked_on
        first = core.book(s, ctx, item, item.amount_cents, "sepa", min(day, booked_on))
        collected += item.amount_cents
    if collected <= 0:
        raise CommandError("payment_already_returned", 409)
    collected_on = max(p.booked_on for p in core.entries(s, item.id) if p.way == "sepa" and p.reverses_id is None)
    booked_on = max(booked_on, date.fromisoformat(collected_on))  # it comes back after it was collected
    pay = core.book(s, ctx, item, -collected, "return", booked_on, reason=reason, note=note, bank_ref=bank_ref,
                    import_id=import_id, counterparty=counterparty)
    if first is not None:
        pay.pair_id = first.id
    cfg = core.payment_settings(s)
    clause = fee_clause(s, item.payer_member_id)
    if charge_fee is None:
        amount = core.return_fee(cfg, reason, clause, bank_fee)
    elif charge_fee:
        amount = fee_cents if fee_cents is not None else min(
            (cfg.return_bank_fee_cents if bank_fee is None else min(bank_fee, core.MAX_FEE)) + cfg.return_extra_cents,
            core.MAX_FEE)
    else:
        amount = 0
    if amount <= 0 or item.payer_member_id is None or s.get(Member, item.payer_member_id) is None:
        return pay, None, None
    fee = FeeClaim(member_id=item.payer_member_id, payer_name=item.payer_name, kind="return_fee", amount_cents=amount,
                   note=reason, origin_item_id=item.id, origin_payment_id=pay.id, created_by=ctx.actor)
    s.add(fee)
    s.flush()
    extra = None
    if (claim_by or cfg.return_claim_by) == "request":
        extra = request_now(s, ctx, [fee], today() + timedelta(days=fee_settings(s).payment_days))
    return pay, fee, extra


@command("payment_return", "Record a returned SEPA debit (reason code AM04, MD06, AC04 …): the claim is open again. "
         "A return fee per the settings becomes a further claim, charged with the payer's next fee run or asked "
         "for at once with a payment request. Reasons like MD06, AC04 or MS02 stop further debits of the payer "
         "until a new mandate.", input=ReturnIn, output=ReturnOut, method="POST",
         path="/payments/claims/{id}/return", tag=TAG)
def payment_return(ctx: Context, p: ReturnIn) -> ReturnOut:
    modules.require(ctx, MODULE)
    s = ctx.session
    c = _owed_claim(s, p.id)
    _, fee, extra = record_return(s, ctx, c.item, _day(p.booked_on), p.reason, note=p.note, charge_fee=p.charge_fee,
                                  fee_cents=p.fee_cents, claim_by=p.claim_by)
    return ReturnOut(**detail(s, p.id).model_dump(), fee_claim_id=fee.id if fee else None,
                     fee_cents=fee.amount_cents if fee else 0, fee_run_id=extra.id if extra else None)


class EntryRef(In):
    id: int


class ReverseIn(In):
    id: int  # the entry
    note: Note = ""  # why


def reverse_entry(s: Session, ctx: Context, pay: Payment, note: str = "") -> None:
    """Undo an entry by a reversal (the ledger keeps both). Its partner goes with it: the other half of a moved
    credit, the collection booked together with a return (finding 16); a return's fee still waiting goes."""
    if pay.reverses_id is not None:
        raise CommandError("payment_is_reversal", 409)
    if pay.way in ("carry", "credit") and pay.carried_to is not None:
        raise CommandError("payment_entry_carry", 409)
    if pay.way == "sepa" and pay.actor == "system":
        raise CommandError("payment_entry_assumed", 409)
    for fee in s.scalars(select(FeeClaim).where(FeeClaim.origin_payment_id == pay.id)):
        if fee.run_id is not None:
            raise CommandError("payment_fee_charged", 409, fee.run_id)
        s.delete(fee)
    core.reverse(s, ctx, pay, note=note)
    partners = [s.get(Payment, pay.pair_id)] if pay.pair_id is not None else []
    partners += list(s.scalars(select(Payment).where(Payment.pair_id == pay.id)))
    for other in partners:
        if other is not None and other.reverses_id is None and not core.is_reversed(s, other):
            core.reverse(s, ctx, other, note=note)


@command("payment_reverse", "Undo an entry of a claim's history by a reversal entry (the history keeps both; a cash "
         "receipt is then cancelled, its number kept; a bank booking stays booked once). Not for carry-overs and used "
         "credits (cancel the later run) nor debits the daily job took as collected (record a return instead); a "
         "return whose fee a run has charged stays.", input=ReverseIn, output=ClaimDetail, method="POST",
         path="/payments/entries/{id}/reverse", tag=TAG)
def payment_reverse(ctx: Context, p: ReverseIn) -> ClaimDetail:
    modules.require(ctx, MODULE)
    s = ctx.session
    pay = s.get(Payment, p.id)
    if pay is None:
        raise NotFound()
    core.claim(s, pay.item_id)  # a claim of a final run
    reverse_entry(s, ctx, pay, p.note)
    return detail(s, pay.item_id)


class CreditIn(In):
    id: int  # the claim with the credit
    to_item_id: int  # an owed claim of the same payer
    amount_cents: Amount | None = None  # default: as much as both allow


@command("payment_credit_apply", "Move a credit (paid more than owed) to an owed claim of the same payer. To pay a "
         "credit back, record a refund.", input=CreditIn, output=ClaimDetail, method="POST",
         path="/payments/claims/{id}/credit", tag=TAG)
def payment_credit_apply(ctx: Context, p: CreditIn) -> ClaimDetail:
    modules.require(ctx, MODULE)
    s = ctx.session
    source, target = core.claim(s, p.id), core.claim(s, p.to_item_id)
    if source.open_cents >= 0:
        raise CommandError("payment_no_credit", 409)
    if target.state not in core.OWED or target.open_cents <= 0:
        raise CommandError("payment_nothing_open", 409)
    if source.item.payer_member_id is None or source.item.payer_member_id != target.item.payer_member_id:
        raise CommandError("payment_other_payer", 409)
    amount = min(-source.open_cents, target.open_cents, p.amount_cents or target.open_cents)
    out = core.book(s, ctx, source.item, -amount, "credit", today(), note=f"→ {target.item.id}")
    into = core.book(s, ctx, target.item, amount, "credit", today(), note=f"← {source.item.id}")
    into.pair_id = out.id
    s.flush()
    return detail(s, p.id)


# --- a member's account ----------------------------------------------------------------------------------------------

class PendingOut(Out):
    id: int
    kind: str  # return_fee | charge
    amount_cents: int
    note: str
    created_at: str


class AccountOut(Out):
    member_id: int
    claims: list[ClaimOut]  # claims the member pays (as payer)
    covered: list[ClaimOut]  # claims of another payer (the family's) that include the member
    pending: list[PendingOut]  # further claims waiting for the next run
    owed_cents: int
    credit_cents: int
    currency: str


@command("member_account", "A member's account: the claims they pay with their state and payments, claims of the "
         "family's payer that include them, further claims waiting for a run, and the balance.", input=ById,
         output=AccountOut, method="GET", path="/members/{id}/account", tag=TAG)
def member_account(ctx: Context, p: ById) -> AccountOut:
    modules.require(ctx, MODULE)
    s, day = ctx.session, today()
    m = s.get(Member, p.id)
    if m is None:
        raise NotFound()
    cfg, account = core.payment_settings(s), club_account(s, fee_settings(s))
    own = core.claims(s, payer_ids=[m.id])
    others = []
    if m.family_id is not None:
        others = [c for c in core.claims(s, payer_ids=list(s.scalars(select(Member.id).where(
            Member.family_id == m.family_id, Member.id != m.id))))
            if any(x.get("member_id") == m.id for x in json.loads(c.item.lines))]
    own.sort(key=lambda c: (c.run.period_start, c.item.id), reverse=True)
    others.sort(key=lambda c: (c.run.period_start, c.item.id), reverse=True)
    pending = [PendingOut(id=f.id, kind=f.kind, amount_cents=f.amount_cents, note=f.note, created_at=f.created_at)
               for f in s.scalars(select(FeeClaim).where(FeeClaim.member_id == m.id, FeeClaim.run_id.is_(None))
                                  .order_by(FeeClaim.id))]
    return AccountOut(member_id=m.id, claims=[claim_out(s, c, cfg, account, day) for c in own],
                      covered=[claim_out(s, c, cfg, account, day) for c in others], pending=pending,
                      owed_cents=sum(c.open_cents for c in own if c.state in core.OWED) +
                      sum(x.amount_cents for x in pending),
                      credit_cents=-sum(c.open_cents for c in own if c.open_cents < 0),
                      currency=club_settings.currency(s))


# --- export ----------------------------------------------------------------------------------------------------------

class ExportIn(ClaimFilter):
    format: Literal["csv", "xlsx"] = "xlsx"
    encoding: sheets.Encoding = "utf-8"
    delimiter: sheets.Delimiter = ";"


def export_file(s: Session, p: ExportIn, lang: str) -> tuple[str, str, bytes]:
    """The open items as filtered, as (file name, media type, bytes): made by the background job (papers.py)."""
    day = today()
    found = filtered(s, p)
    cfg, account = core.payment_settings(s), club_account(s, fee_settings(s))
    payers = {m.id: m for m in s.scalars(select(Member).where(Member.id.in_(
        {c.item.payer_member_id for c in found if c.item.payer_member_id})))}
    cols = ("run", "period", "member_no", "payer", "for", "amount", "paid", "open", "currency", "method", "state",
            "due_on", "overdue", "reminder", "reference")
    head = [text_of(f"open_col_{c}", lang) for c in cols]
    currency = club_settings.currency(s)

    def num(cents: int) -> object:
        if p.format == "xlsx":
            return float(money.to_decimal(cents, currency))
        text = money.plain(cents, currency)
        return text.replace(".", ",") if lang == "de" and p.delimiter != "," else text

    rows = []
    for c in found:
        out = claim_out(s, c, cfg, account, day)
        payer = payers.get(c.item.payer_member_id or 0)
        period = out.period_start.isoformat() if c.run.kind == "extra" else \
            f"{out.period_start.isoformat()} – {out.period_end.isoformat()}"
        rows.append([out.run_id, period, payer.member_no if payer else "",
                     out.payer_name or text_of("deleted_person", lang), out.names, num(out.amount_cents),
                     num(out.paid_cents), num(out.open_cents), out.currency, text_of(f"method_{out.method}", lang),
                     text_of(f"pay_state_{out.state}", lang), out.due_on,
                     text_of("pay_yes", lang) if out.overdue else "", out.reminder_level or "", out.reference])
    t = totals(found)
    rows.append(["", text_of("open_total", lang), "", "", "", num(t.amount_cents), num(t.paid_cents),
                 num(t.open_cents), currency, "", "", None, t.overdue or "", "", ""])
    name = f"{text_of('open_sheet', lang).lower().replace(' ', '-')}-{day.isoformat()}.{p.format}"
    if p.format == "csv":
        csv = sheets.CsvWriter(p.encoding, p.delimiter)
        csv.row(head)
        for r in rows:
            csv.row(r)
        return name, "text/csv; charset=" + ("utf-8" if p.encoding == "utf-8" else "windows-1252"), csv.bytes()
    book = sheets.XlsxWriter(lang)
    book.add_sheet(text_of("open_sheet", lang), head, [6, 24, 12, 26, 30, 11, 11, 11, 8, 14, 16, 12, 9, 9, 30])
    for r in rows:
        book.row(r)
    return name, sheets.XLSX_MEDIA, book.bytes()


@command("payment_claims_export", "The claims as filtered (open items) as CSV or XLSX with their payment state and "
         "a totals row, made in the background; follow the job (job_get), then fetch the file once within an hour "
         "(payment_file_get). Written to the audit log.", input=ExportIn, output=worker.JobOut, method="POST",
         path="/payments/claims/export", tag=TAG)
def payment_claims_export(ctx: Context, p: ExportIn) -> BaseModel:
    modules.require(ctx, MODULE)
    from .models import PaymentFile

    row = PaymentFile(actor=ctx.actor, kind="open_items", lang=ctx.lang, params=p.model_dump_json())
    ctx.session.add(row)
    ctx.session.flush()
    return worker.job_out(worker.create(ctx, "payment_open_items", row.id, 1), ctx.lang)


# --- further claims --------------------------------------------------------------------------------------------------

class FurtherOut(Out):
    id: int
    member_id: int | None
    payer_name: str
    kind: str
    amount_cents: int
    note: str
    origin_item_id: int | None
    run_id: int | None  # charged by this run (None: pending)
    created_at: str


class FurtherList(Out):
    items: list[FurtherOut]


class FurtherFilter(In):
    pending: bool = True  # only those waiting for a run


def _further_out(f: FeeClaim) -> FurtherOut:
    return FurtherOut(id=f.id, member_id=f.member_id, payer_name=f.payer_name, kind=f.kind,
                      amount_cents=f.amount_cents, note=f.note, origin_item_id=f.origin_item_id, run_id=f.run_id,
                      created_at=f.created_at)


@command("fee_claim_list", "Further claims (return debit fees, charges entered by hand): those waiting for a run, or "
         "all.", input=FurtherFilter, output=FurtherList, method="GET", path="/payments/further", tag=TAG)
def fee_claim_list(ctx: Context, p: FurtherFilter) -> FurtherList:
    modules.require(ctx, MODULE)
    query = select(FeeClaim).order_by(FeeClaim.id.desc())
    if p.pending:
        query = query.where(FeeClaim.run_id.is_(None))
    return FurtherList(items=[_further_out(f) for f in ctx.session.scalars(query)])


class FurtherIn(In):
    member_id: int  # who pays it
    amount_cents: Amount
    note: Annotated[str, StringConstraints(min_length=1, max_length=140)]  # what for (printed on the request)


@command("fee_claim_create", "Add a further claim on a payer (charged with their next fee run, or asked for at once "
         "with fee_claim_request).", input=FurtherIn, output=FurtherOut, method="POST", path="/payments/further",
         tag=TAG)
def fee_claim_create(ctx: Context, p: FurtherIn) -> FurtherOut:
    modules.require(ctx, MODULE)
    s = ctx.session
    m = s.get(Member, p.member_id)
    if m is None:
        raise NotFound()
    f = FeeClaim(member_id=m.id, payer_name=m.account_holder or f"{m.first_name} {m.last_name}", kind="charge",
                 amount_cents=p.amount_cents, note=p.note, created_by=ctx.actor)
    s.add(f)
    s.flush()
    return _further_out(f)


@command("fee_claim_delete", "Delete a further claim that no run has charged yet.", input=ById, output=Ok,
         method="DELETE", path="/payments/further/{id}", tag=TAG)
def fee_claim_delete(ctx: Context, p: ById) -> Ok:
    modules.require(ctx, MODULE)
    f = ctx.session.get(FeeClaim, p.id)
    if f is None:
        raise NotFound()
    if f.run_id is not None:
        raise CommandError("claims_not_pending", 409)
    ctx.session.delete(f)
    return Ok()


class FurtherRequestIn(In):
    ids: Annotated[list[int], Field(min_length=1, max_length=500)]
    due_on: date | None = None  # default: today + payment_days of the fee settings

    @model_validator(mode="after")
    def _unique(self) -> "FurtherRequestIn":
        self.ids = list(dict.fromkeys(self.ids))
        return self


class FurtherRequestOut(Out):
    run_id: int  # the extra run: print or send its payment requests there


@command("fee_claim_request", "Ask for pending further claims at once: an extra run (final at once, no direct debit) "
         "with one payment request per payer; print or send them like a fee run's.", input=FurtherRequestIn,
         output=FurtherRequestOut, method="POST", path="/payments/further/request", tag=TAG)
def fee_claim_request(ctx: Context, p: FurtherRequestIn) -> FurtherRequestOut:
    modules.require(ctx, MODULE)
    s = ctx.session
    found = list(s.scalars(select(FeeClaim).where(FeeClaim.id.in_(p.ids))))
    if len(found) != len(p.ids):
        raise NotFound()
    due_on = p.due_on or today() + timedelta(days=fee_settings(s).payment_days)
    if due_on < today():
        raise CommandError("due_date_past", 400, today().isoformat())
    return FurtherRequestOut(run_id=request_now(s, ctx, found, due_on).id)
