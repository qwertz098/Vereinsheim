"""The payment status of claims: settings, the state of each claim from its entries, and booking entries.

A claim is a fee item of a final fee run (what one payer owes in it). Its history is a list of entries (`Payment`):
money received (+), a return or refund (-), a write-off or a carry-over into a later run (+, settling it without
money), a credit used in a later run (-). Entries are never deleted or changed (triggers): a mistake is undone by a
reversal entry with the same way and the opposite amount, so sums per way stay right. The state follows from the
entries, never stored:

- expected: a SEPA debit of a final run that has not been confirmed yet (until the collection date plus the days of
  the setting `assume_paid_days`, then the daily job books it as collected, unless a return came first)
- open: nothing received; part: some received; paid: settled in full; credit: more received than owed
- returned: a return stands (not reversed) and the debit's net is nothing, money is owed again
- written_off: settled by a write-off; carried: taken into a later run (that run's claim is then what is owed)

States are computed from sums per claim and way in SQL (one grouped query), not from every entry.
"""

import json
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from datetime import date
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, Field
from sqlalchemy import Select, case, func, select
from sqlalchemy.orm import Session

from .. import money, sepa
from .. import settings as club_settings
from ..commands import CommandError, Context, NotFound
from ..dates import today
from ..letterhead import cash_receipt_no
from ..models import FeeItem, FeeRun, Setting, utcnow
from .models import FeeClaim, Payment, PaymentReminder

State = Literal["expected", "open", "part", "paid", "credit", "returned", "written_off", "carried"]
STATES: tuple[str, ...] = ("expected", "open", "part", "paid", "credit", "returned", "written_off", "carried")
OWED = ("open", "part", "returned")  # money is owed (an "expected" debit is not owed yet)
Way = Literal["sepa", "transfer", "cash", "correction", "return", "refund", "write_off", "carry", "credit"]
WAYS: tuple[str, ...] = ("sepa", "transfer", "cash", "correction", "return", "refund", "write_off", "carry", "credit")
MONEY_WAYS = ("sepa", "transfer", "cash", "correction", "return", "refund", "credit")
MAX_FEE = 100_00  # the highest return fee, by hand or from a statement

# SEPA reason codes of returned direct debits (R-transactions, EPC rulebook / DK "Rückgabegründe"). Codes listed here
# stop further debits of the payer's mandate (until a new mandate or account); the others may be collected again.
STOP_CODES = frozenset({"AC01", "AC04", "AC06", "AC13", "AG01", "DNOR", "MD01", "MD02", "MD06", "MD07", "MS02",
                        "SL01"})
REASON_CODES = frozenset(STOP_CODES | {"AG02", "AM04", "AM05", "BE05", "CNOR", "FF01", "MS03", "RC01", "RR01", "RR02",
                                       "RR03", "RR04"})
# whom a return is laid at the payer's door by default (a fee may then be passed on): no money, closed or blocked
# account. MS02 (the payer refused) and AC01 (a wrong number, often the club's typo) are not (Fable's review, 20).
FAULT_DEFAULT = ("AM04", "AC04", "AC06")


def stops(reason: str) -> bool:
    return reason in STOP_CODES


# --- settings --------------------------------------------------------------------------------------------------------

def _codes(value: list[str]) -> list[str]:
    out = sorted({c.strip().upper() for c in value if c.strip()})
    unknown = [c for c in out if c not in REASON_CODES]
    if unknown:
        raise ValueError(f"unknown reason codes: {', '.join(unknown)}")
    return out


class PaymentSettings(BaseModel):
    # a SEPA debit counts as collected this many TARGET business days after its collection date, unless a return is
    # recorded first (banks return within a few days for most reasons; MD06 refunds come later and reopen it)
    assume_paid_days: int = Field(default=5, ge=0, le=60)
    # what the club's bank charges the club for one returned debit (the default of the fee passed on)
    return_bank_fee_cents: int = Field(default=0, ge=0, le=MAX_FEE)
    # pass the bank's fee on to the payer when the payer caused the return (`fault_codes`) and the payer's signed
    # mandate said so (member_fee.fee_clause; Kristian: "Gebühren bei Kontounterdeckung")
    return_pass_on: bool = True
    return_extra_cents: int = Field(default=0, ge=0, le=MAX_FEE)  # an extra fee on top (real costs only)
    fault_codes: Annotated[list[str], AfterValidator(_codes)] = Field(default_factory=lambda: list(FAULT_DEFAULT))
    # how a return fee is asked for: with the payer's next fee run, or at once with a payment request
    return_claim_by: Literal["run", "request"] = "run"
    # take open amounts of earlier runs into the next run (direct debit or payment request); off by default
    carry_over: bool = False
    reminder_after_days: int = Field(default=14, ge=0, le=365)  # after the due day before a reminder is suggested
    reminder_days: int = Field(default=14, ge=0, le=365)  # a reminder asks to pay within this many days


def payment_settings(s: Session) -> PaymentSettings:
    return club_settings.load(s, "payments", PaymentSettings)


def return_fee(cfg: PaymentSettings, reason: str, clause: bool, bank_fee: int | None = None) -> int:
    """The fee a return passes on to the payer: the bank's fee (as the statement says, else the setting; never above
    MAX_FEE) plus the extra fee, when the payer caused the return and their mandate allows it; else 0."""
    if not (cfg.return_pass_on and clause and reason in cfg.fault_codes):
        return 0
    fee = cfg.return_bank_fee_cents if bank_fee is None else min(bank_fee, MAX_FEE)
    return min(fee + cfg.return_extra_cents, MAX_FEE)


@club_settings.on_currency_change
def currency_changing(s: Session, old: str, new: str) -> None:
    """The club's currency changes (only before the first final run, so no payment exists): the fee amounts of the
    settings and further claims still waiting move to the new minor unit, like the rates."""
    if money.minor_units(old) == money.minor_units(new):
        return
    cfg = payment_settings(s)
    club_settings.store(s, "payments", cfg.model_copy(update={
        "return_bank_fee_cents": min(money.convert(cfg.return_bank_fee_cents, old, new), MAX_FEE),
        "return_extra_cents": min(money.convert(cfg.return_extra_cents, old, new), MAX_FEE)}))
    for c in s.scalars(select(FeeClaim).where(FeeClaim.run_id.is_(None))):
        c.amount_cents = max(1, money.convert(c.amount_cents, old, new))


# --- state -----------------------------------------------------------------------------------------------------------

@dataclass
class Sums:
    """What a claim's entries add up to, per way: the amount (reversals included) and the number of entries that
    stand (not reversed)."""

    amount: dict[str, int] = field(default_factory=dict)
    standing: dict[str, int] = field(default_factory=dict)

    def total(self, *ways: str) -> int:
        return sum(self.amount.get(w, 0) for w in (ways or WAYS))

    def has(self, way: str) -> bool:
        return self.standing.get(way, 0) > 0


@dataclass
class ClaimState:
    item: FeeItem
    run: FeeRun
    sums: Sums = field(default_factory=Sums)
    reminder_level: int = 0
    reminded_on: str | None = None
    return_reason: str = ""  # of the last standing return
    state: str = "open"
    paid_cents: int = 0  # money received, net of returns and refunds
    open_cents: int = 0  # still owed (negative: a credit)
    due_on: date | None = None
    overdue: bool = False
    method: str = "transfer"  # sepa | transfer | cash

    @property
    def amount_cents(self) -> int:
        return self.item.amount_cents


def method_of(item: FeeItem) -> str:
    if item.end_to_end_id:
        return "sepa"
    return "cash" if item.problem == "cash" else "transfer"


def evaluate(c: ClaimState, day: date) -> ClaimState:
    """Fill state, amounts and due day of a claim from its sums."""
    item, run, sums = c.item, c.run, c.sums
    c.method = method_of(item)
    settled = sums.total()
    c.paid_cents = sums.total(*MONEY_WAYS)
    c.open_cents = item.amount_cents - settled
    expected = bool(item.end_to_end_id) and not (sums.has("sepa") or sums.has("return"))
    if c.method == "sepa":
        c.due_on = date.fromisoformat(run.collection_date) if run.collection_date else None
    else:
        c.due_on = date.fromisoformat(run.due_on) if run.due_on else None
    if c.open_cents < 0:
        c.state = "credit"
    elif c.open_cents == 0:
        c.state = "written_off" if sums.has("write_off") else "carried" if sums.has("carry") and c.paid_cents == 0 \
            else "paid"
    elif sums.has("return") and sums.total("sepa", "return") <= 0:
        c.state = "returned"
    elif expected:
        c.state = "expected"
    elif settled > 0:
        c.state = "part"
    else:
        c.state = "open"
    if c.state != "returned":
        c.return_reason = ""
    c.overdue = c.state in OWED and (c.state == "returned" or (c.due_on is not None and c.due_on < day))
    return c


def _chunks(ids: list[int], size: int = 500) -> Iterable[list[int]]:
    for start in range(0, len(ids), size):
        yield ids[start:start + size]


def claims_query() -> Select[FeeItem]:
    """Items of final runs (cancelled and draft runs hold no claims), to be filtered further in SQL."""
    return select(FeeItem).join(FeeRun, FeeItem.run_id == FeeRun.id).where(FeeRun.status == "final")


def claims(s: Session, items: Iterable[FeeItem] | None = None, *, day: date | None = None,
           payer_ids: list[int] | None = None, run_ids: list[int] | None = None) -> list[ClaimState]:
    """The claims with their state, in a fixed number of queries. Without `items`: all of them, or those of the
    given payers or runs."""
    day = day or today()
    if items is None:
        query = claims_query()
        if payer_ids is not None:
            query = query.where(FeeItem.payer_member_id.in_(payer_ids))
        if run_ids is not None:
            query = query.where(FeeItem.run_id.in_(run_ids))
        items = list(s.scalars(query.order_by(FeeItem.id)))
    else:
        items = list(items)
    ids = [i.id for i in items]
    runs = {r.id: r for r in s.scalars(select(FeeRun).where(FeeRun.id.in_({i.run_id for i in items})))}
    sums: dict[int, Sums] = {}
    reasons: dict[int, str] = {}
    reversed_ids = select(Payment.reverses_id).where(Payment.reverses_id.is_not(None))
    for chunk in _chunks(ids):
        rows = s.execute(select(Payment.item_id, Payment.way, func.sum(Payment.amount_cents),
                                func.sum(case((Payment.reverses_id.is_(None), 1), else_=-1)))
                         .where(Payment.item_id.in_(chunk)).group_by(Payment.item_id, Payment.way))
        for item_id, way, amount, standing in rows:
            x = sums.setdefault(item_id, Sums())
            x.amount[way], x.standing[way] = int(amount or 0), int(standing or 0)
        returned = [i for i in chunk if sums.get(i, Sums()).has("return")]
        if returned:
            for item_id, reason in s.execute(
                    select(Payment.item_id, Payment.reason).where(
                        Payment.item_id.in_(returned), Payment.way == "return", Payment.reverses_id.is_(None),
                        Payment.id.not_in(reversed_ids)).order_by(Payment.booked_on, Payment.id)):
                reasons[item_id] = reason
    reminders: dict[int, tuple[int, str]] = {}
    for chunk in _chunks(ids):
        for r in s.scalars(select(PaymentReminder).where(PaymentReminder.item_id.in_(chunk),
                                                         PaymentReminder.sent_at.is_not(None))
                           .order_by(PaymentReminder.id)):
            level, _ = reminders.get(r.item_id, (0, ""))
            reminders[r.item_id] = (max(level, r.level), (r.sent_at or "")[:10])
    out = []
    for item in items:
        run = runs.get(item.run_id)
        if run is None or run.status != "final":
            continue
        level, on = reminders.get(item.id, (0, None))
        out.append(evaluate(ClaimState(item, run, sums.get(item.id, Sums()), level, on or None,
                                       reasons.get(item.id, "")), day))
    return out


def claim(s: Session, item_id: int) -> ClaimState:
    item = s.get(FeeItem, item_id)
    found = claims(s, [item]) if item is not None else []
    if not found:
        raise NotFound()
    return found[0]


def entries(s: Session, item_id: int) -> list[Payment]:
    return list(s.scalars(select(Payment).where(Payment.item_id == item_id).order_by(Payment.booked_on, Payment.id)))


# --- booking ---------------------------------------------------------------------------------------------------------

def next_receipt_no(s: Session) -> int:
    """The next number of a cash receipt: counted on, never handed out twice (also when an entry is reversed)."""
    row = s.get(Setting, "payments_receipt_no")
    number = int(json.loads(row.value)) + 1 if row else 1
    if row is None:
        s.add(Setting(key="payments_receipt_no", value=json.dumps(number)))
    else:
        row.value = json.dumps(number)
    return number


def booked_before(s: Session, base_ref: str) -> int | None:
    """The claim a bank booking was booked to, if it was (by the bank's reference, indexed)."""
    return s.scalar(select(Payment.item_id).where(Payment.base_ref == base_ref).limit(1))


# Bank bookings another module took instead of a fee payment (a donation: app/donations/bank.py). Each hook gets the
# bank references of a statement and answers those it booked, with the reason shown on the row ("donation"); such a
# row is neither suggested nor booked as a fee payment.
ElsewhereHook = Callable[[Session, list[str]], dict[str, str]]
_ELSEWHERE: list[ElsewhereHook] = []


def on_booked_elsewhere(hook: ElsewhereHook) -> ElsewhereHook:
    _ELSEWHERE.append(hook)
    return hook


def booked_elsewhere(s: Session, refs: list[str]) -> dict[str, str]:
    out: dict[str, str] = {}
    for hook in _ELSEWHERE:
        out.update(hook(s, refs))
    return out


def book(s: Session, ctx: Context | None, item: FeeItem, amount: int, way: str, booked_on: date, *,
         reason: str = "", note: str = "", counterparty: str = "", bank_ref: str | None = None,
         base_ref: str | None = None, import_id: int | None = None, carried_to: int | None = None,
         actor: str | None = None) -> Payment:
    if bank_ref is not None and s.scalar(select(Payment.id).where(Payment.bank_ref == bank_ref)) is not None:
        raise CommandError("payment_booked_before", 409)
    p = Payment(item_id=item.id, booked_on=booked_on.isoformat(), amount_cents=amount, way=way, reason=reason,
                note=note, counterparty=counterparty, actor=actor if actor is not None else (ctx.actor if ctx else ""),
                bank_ref=bank_ref, base_ref=base_ref or bank_ref, import_id=import_id, carried_to=carried_to,
                created_at=utcnow())
    if way == "cash" and amount > 0:
        p.receipt_no = next_receipt_no(s)
        p.receipt_label = cash_receipt_no(s, p.receipt_no, p.booked_on)
    s.add(p)
    s.flush()
    return p


def is_reversed(s: Session, p: Payment) -> bool:
    return s.scalar(select(Payment.id).where(Payment.reverses_id == p.id)) is not None


def reverse(s: Session, ctx: Context | None, p: Payment, *, actor: str | None = None, note: str = "") -> Payment:
    """Undo an entry: a reversal with the same way and the opposite amount, on today (or the entry's day, if that is
    later). Its bank reference stays with the entry, so reading the statement again books nothing twice."""
    if p.reverses_id is not None:
        raise CommandError("payment_is_reversal", 409)
    if is_reversed(s, p):
        raise CommandError("payment_reversed_already", 409)
    day = max(today(), date.fromisoformat(p.booked_on))
    r = Payment(item_id=p.item_id, booked_on=day.isoformat(), amount_cents=-p.amount_cents, way=p.way,
                reason=p.reason, note=note, actor=actor if actor is not None else (ctx.actor if ctx else ""),
                carried_to=p.carried_to, reverses_id=p.id, created_at=utcnow())
    s.add(r)
    s.flush()
    return r


def assumed_day(run: FeeRun, days: int) -> date | None:
    """From when a debit of the run counts as collected: `days` TARGET business days after its collection date."""
    if not run.collection_date:
        return None
    return sepa.add_target_days(date.fromisoformat(run.collection_date), days)


def book_assumed(s: Session, day: date | None = None) -> int:
    """The daily job: SEPA debits whose collection date lies `assume_paid_days` business days back and that have no
    standing entry yet are booked as collected (on the collection date, by "system"). A return recorded later
    reopens them. Returns how many were booked."""
    from .. import modules

    if not modules.enabled(s).get("fees", False):
        return 0
    day = day or today()
    cfg = payment_settings(s)
    done = 0
    runs = list(s.scalars(select(FeeRun).where(FeeRun.status == "final", FeeRun.collection_date.is_not(None))))
    for run in runs:
        when = assumed_day(run, cfg.assume_paid_days)
        if when is None or when > day:
            continue
        for c in claims(s, run_ids=[run.id], day=day):
            if c.item.end_to_end_id and not (c.sums.has("sepa") or c.sums.has("return")):
                book(s, None, c.item, c.item.amount_cents, "sepa", date.fromisoformat(run.collection_date or ""),
                     actor="system")
                done += 1
    return done
