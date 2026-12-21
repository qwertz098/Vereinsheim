"""The payment status of claims: settings, the state of each claim from its entries, and booking entries.

A claim is a fee item of a final fee run (what one payer owes in it). Its history is a list of entries (`Payment`):
money received (+), a return or refund (-), a write-off or a carry-over into a later run (+, settling it without
money). The state follows from the entries, never stored:

- expected: a SEPA debit of a final run that has not been confirmed yet (until the collection date plus the days of
  the setting `assume_paid_days`, then the daily job books it as collected, unless a return came first)
- open: nothing received; part: some received; paid: settled in full; credit: more received than owed
- returned: the last entry is a return (the debit came back), money is owed again
- written_off: settled by a write-off; carried: taken into a later run (that run's claim is then what is owed)

Amounts are integers in the minor unit of the run's currency (the club's, locked once a run is final).
"""

import json
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import date
from typing import Literal

from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import sepa
from .. import settings as club_settings
from ..commands import CommandError, Context
from ..dates import today
from ..models import FeeItem, FeeRun, Setting, utcnow
from .models import Payment, PaymentReminder

State = Literal["expected", "open", "part", "paid", "credit", "returned", "written_off", "carried"]
STATES: tuple[str, ...] = ("expected", "open", "part", "paid", "credit", "returned", "written_off", "carried")
OWED = ("open", "part", "returned")  # money is owed (an "expected" debit is not owed yet)
Way = Literal["sepa", "transfer", "cash", "correction", "return", "refund", "write_off", "carry", "credit"]
MONEY_WAYS = ("sepa", "transfer", "cash", "correction", "return", "refund", "credit")

# SEPA reason codes of returned direct debits (R-transactions, EPC rulebook / DK "Rückgabegründe"). "stop": the
# payer's mandate or account cannot be debited again until a new mandate (or account) is given; the others may be
# collected again. "fault": the payer caused the return, so a fee may be passed on if the mandate said so.
RETURN_REASONS: dict[str, tuple[bool, bool]] = {  # code: (stop, fault)
    "AC01": (True, True),  # account number wrong
    "AC04": (True, True),  # account closed
    "AC06": (True, True),  # account blocked
    "AC13": (True, False),  # debtor account is a consumer account (B2B)
    "AG01": (True, False),  # transaction forbidden on this account
    "AG02": (False, False),  # wrong operation code
    "AM04": (False, True),  # insufficient funds
    "AM05": (False, False),  # duplicate collection
    "BE05": (False, False),  # creditor unknown
    "CNOR": (False, False),  # creditor bank not registered
    "DNOR": (True, False),  # debtor bank not registered
    "FF01": (False, False),  # file format wrong
    "MD01": (True, False),  # no mandate
    "MD02": (True, False),  # mandate data missing or wrong
    "MD06": (True, False),  # refund requested by the debtor (within eight weeks)
    "MD07": (True, False),  # debtor deceased
    "MS02": (True, True),  # refused by the debtor
    "MS03": (False, False),  # reason not given
    "RC01": (False, False),  # BIC wrong
    "RR01": (False, False),  # regulatory: debtor account or id missing
    "RR02": (False, False),  # regulatory: debtor name or address missing
    "RR03": (False, False),  # regulatory: creditor name or address missing
    "RR04": (False, False),  # regulatory reason
    "SL01": (True, False),  # specific service of the debtor bank (blocked creditor)
}


def stops(reason: str) -> bool:
    return RETURN_REASONS.get(reason, (False, False))[0]


def at_fault(reason: str) -> bool:
    return RETURN_REASONS.get(reason, (False, False))[1]


# --- settings --------------------------------------------------------------------------------------------------------

Cents = int


class PaymentSettings(BaseModel):
    # a SEPA debit counts as collected this many TARGET business days after its collection date, unless a return is
    # recorded first (banks return within a few days for most reasons; MD06 refunds come later and reopen it)
    assume_paid_days: int = Field(default=5, ge=0, le=60)
    # what the club's bank charges the club for one returned debit (shown when recording a return)
    return_bank_fee_cents: int = Field(default=0, ge=0, le=100_00)
    # pass the bank's fee on to the payer when the payer caused the return (AM04, AC04 …) and the mandate's text
    # said so (sign-up setting "return_fee_clause", Kristian: "Gebühren bei Kontounterdeckung")
    return_pass_on: bool = True
    return_extra_cents: int = Field(default=0, ge=0, le=100_00)  # an extra fee on top (keep it to real costs)
    # how a return fee is asked for: with the payer's next fee run, or at once with a payment request
    return_claim_by: Literal["run", "request"] = "run"
    # take open amounts of earlier runs into the next run (direct debit or payment request); off by default
    carry_over: bool = False
    reminder_after_days: int = Field(default=14, ge=0, le=365)  # after the due day before a reminder is suggested
    reminder_days: int = Field(default=14, ge=0, le=365)  # a reminder asks to pay within this many days


def payment_settings(s: Session) -> PaymentSettings:
    return club_settings.load(s, "payments", PaymentSettings)


def return_fee(cfg: PaymentSettings, reason: str, clause: bool, bank_fee: int | None = None) -> int:
    """The fee a return passes on to the payer: the bank's fee (as the statement says, else the setting) plus the
    extra fee, when the payer caused the return and the mandate allows it; else 0."""
    if not (cfg.return_pass_on and clause and at_fault(reason)):
        return 0
    return (cfg.return_bank_fee_cents if bank_fee is None else bank_fee) + cfg.return_extra_cents


# --- state -----------------------------------------------------------------------------------------------------------

@dataclass
class Entry:
    id: int
    booked_on: str
    amount_cents: int
    way: str
    reason: str
    note: str
    counterparty: str
    actor: str
    receipt_no: int | None
    carried_to: int | None
    imported: bool
    created_at: str


@dataclass
class ClaimState:
    item: FeeItem
    run: FeeRun
    entries: list[Entry] = field(default_factory=list)
    reminder_level: int = 0
    reminded_on: str | None = None
    state: str = "open"
    paid_cents: int = 0  # money received, net of returns and refunds
    open_cents: int = 0  # still owed (negative: a credit)
    due_on: date | None = None
    overdue: bool = False
    method: str = "transfer"  # sepa | transfer | cash
    return_reason: str = ""  # of the last return, if the claim is returned

    @property
    def amount_cents(self) -> int:
        return self.item.amount_cents


def method_of(item: FeeItem) -> str:
    if item.end_to_end_id:
        return "sepa"
    return "cash" if item.problem == "cash" else "transfer"


def evaluate(c: ClaimState, day: date) -> ClaimState:
    """Fill state, amounts and due day of a claim from its entries (oldest first)."""
    item, run = c.item, c.run
    c.method = method_of(item)
    settled = sum(e.amount_cents for e in c.entries)
    c.paid_cents = sum(e.amount_cents for e in c.entries if e.way in MONEY_WAYS)
    c.open_cents = item.amount_cents - settled
    ways = {e.way for e in c.entries}
    returns = [e for e in c.entries if e.way == "return"]
    expected = bool(item.end_to_end_id) and not ({"sepa", "return"} & ways)
    if c.method == "sepa":
        c.due_on = date.fromisoformat(run.collection_date) if run.collection_date else None
    else:
        c.due_on = date.fromisoformat(run.due_on) if run.due_on else None
    if c.open_cents < 0:
        c.state = "credit"
    elif c.open_cents == 0:
        c.state = "written_off" if "write_off" in ways else "carried" if "carry" in ways and c.paid_cents == 0 \
            else "paid"
    elif returns and sum(e.amount_cents for e in c.entries if e.way in ("sepa", "return")) <= 0:
        c.state, c.return_reason = "returned", returns[-1].reason
    elif expected:
        c.state = "expected"
    elif settled > 0:
        c.state = "part"
    else:
        c.state = "open"
    c.overdue = c.state in OWED and (c.state == "returned" or (c.due_on is not None and c.due_on < day))
    return c


def _entry(p: Payment) -> Entry:
    return Entry(p.id, p.booked_on, p.amount_cents, p.way, p.reason, p.note, p.counterparty, p.actor, p.receipt_no,
                 p.carried_to, p.import_id is not None, p.created_at)


def claims(s: Session, items: Iterable[FeeItem] | None = None, *, day: date | None = None,
           payer_ids: list[int] | None = None, run_ids: list[int] | None = None) -> list[ClaimState]:
    """The claims (items of final runs; cancelled and draft runs hold none) with their state, in a fixed number of
    queries. Without `items`: all of them, or those of the given payers or runs."""
    day = day or today()
    if items is None:
        query = select(FeeItem).join(FeeRun).where(FeeRun.status == "final")
        if payer_ids is not None:
            query = query.where(FeeItem.payer_member_id.in_(payer_ids))
        if run_ids is not None:
            query = query.where(FeeItem.run_id.in_(run_ids))
        items = list(s.scalars(query.order_by(FeeItem.id)))
    else:
        items = list(items)
    ids = [i.id for i in items]
    runs = {r.id: r for r in s.scalars(select(FeeRun).where(FeeRun.id.in_({i.run_id for i in items})))}
    entries: dict[int, list[Entry]] = {}
    for chunk in _chunks(ids):
        for p in s.scalars(select(Payment).where(Payment.item_id.in_(chunk))
                           .order_by(Payment.booked_on, Payment.id)):
            entries.setdefault(p.item_id, []).append(_entry(p))
    reminders: dict[int, tuple[int, str]] = {}
    for chunk in _chunks(ids):
        for r in s.scalars(select(PaymentReminder).where(PaymentReminder.item_id.in_(chunk))
                           .order_by(PaymentReminder.id)):
            level, _ = reminders.get(r.item_id, (0, ""))
            reminders[r.item_id] = (max(level, r.level), r.created_at[:10])
    out = []
    for item in items:
        run = runs.get(item.run_id)
        if run is None or run.status != "final":
            continue
        level, on = reminders.get(item.id, (0, None))
        out.append(evaluate(ClaimState(item, run, entries.get(item.id, []), level, on), day))
    return out


def claim(s: Session, item_id: int) -> ClaimState:
    item = s.get(FeeItem, item_id)
    found = claims(s, [item]) if item is not None else []
    if not found:
        from ..commands import NotFound

        raise NotFound()
    return found[0]


def _chunks(ids: list[int], size: int = 500) -> Iterable[list[int]]:
    for start in range(0, len(ids), size):
        yield ids[start:start + size]


# --- booking ---------------------------------------------------------------------------------------------------------

def next_receipt_no(s: Session) -> int:
    """The next number of a cash receipt: counted on, never handed out twice (also when an entry is deleted)."""
    row = s.get(Setting, "payments_receipt_no")
    number = int(json.loads(row.value)) + 1 if row else 1
    if row is None:
        s.add(Setting(key="payments_receipt_no", value=json.dumps(number)))
    else:
        row.value = json.dumps(number)
    return number


def book(s: Session, ctx: Context | None, item: FeeItem, amount: int, way: str, booked_on: date, *,
         reason: str = "", note: str = "", counterparty: str = "", bank_ref: str | None = None,
         import_id: int | None = None, carried_to: int | None = None, actor: str | None = None) -> Payment:
    if bank_ref is not None and s.scalar(select(Payment.id).where(Payment.bank_ref == bank_ref)) is not None:
        raise CommandError("payment_booked_before", 409)
    p = Payment(item_id=item.id, booked_on=booked_on.isoformat(), amount_cents=amount, way=way, reason=reason,
                note=note, counterparty=counterparty, actor=actor if actor is not None else (ctx.actor if ctx else ""),
                bank_ref=bank_ref, import_id=import_id, carried_to=carried_to, created_at=utcnow())
    if way == "cash" and amount > 0:
        p.receipt_no = next_receipt_no(s)
    s.add(p)
    s.flush()
    return p


def assumed_day(run: FeeRun, days: int) -> date | None:
    """From when a debit of the run counts as collected: `days` TARGET business days after its collection date."""
    if not run.collection_date:
        return None
    return sepa.add_target_days(date.fromisoformat(run.collection_date), days)


def book_assumed(s: Session, day: date | None = None) -> int:
    """The daily job: SEPA debits whose collection date lies `assume_paid_days` business days back and that have no
    entry yet are booked as collected (on the collection date, by "system"). A return recorded later reopens them.
    Returns how many were booked."""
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
        items = list(s.scalars(select(FeeItem).where(FeeItem.run_id == run.id, FeeItem.end_to_end_id != "")))
        has = set(s.scalars(select(Payment.item_id).where(
            Payment.item_id.in_([i.id for i in items]), Payment.way.in_(("sepa", "return")))))
        for item in items:
            if item.id in has:
                continue
            book(s, None, item, item.amount_cents, "sepa", date.fromisoformat(run.collection_date or ""),
                 note="assumed", actor="system")
            done += 1
    return done
