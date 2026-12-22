"""Further claims and the fee runs: what a run takes beyond the fee rates, and what finalizing or cancelling it does
to claims.

- A further claim (`FeeClaim`: a return debit fee, or a charge entered by hand) waits until a run charges it: the
  payer's next fee run takes it as a line (key `x:<id>`), or an extra run asks for it at once with a payment request
  (`request_now`; kind "extra": final from the start, never a SEPA debit, period = the day it was made).
- A payer's credit (paid more than owed) is used against their next run (key `c:<item>`, a negative line, never more
  than the run asks of them); finalizing books it off the earlier claim.
- With the setting `carry_over` (off by default) a fee run also takes the open amounts of earlier claims of its payers
  (key `o:<item>`); finalizing the run settles those claims with a "carry" entry, and the new claim is then what is
  owed. A debit whose amount changes so is pre-notified (papers.prenotify).
- A payer with a return for a reason that rules out another debit (MD06, AC04 …, `core.STOP_CODES`) on the mandate
  they have now is a "return_stop" problem until a new mandate is given: such payers get a payment request instead.
- A family without payer is asked nothing: once it has one, a supplementary run of the period asks for its fees and
  settles the claim of the first run with a "carry" entry too (`unasked`, `_take_over_unasked`).
- Cancelling a run puts carried amounts, used credits and its further claims back; refused once money has been
  booked on its claims by hand or from a bank statement, and debits the daily job took as collected are reversed
  only when confirmed.
"""

import json
from datetime import date

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..amendments import aliases
from ..commands import CommandError, Context
from ..dates import today
from ..feeruns import Line, changes_debit, fee_settings, payment_method, uses_sepa
from ..models import FeeItem, FeeRun, Member, MemberFee, utcnow
from . import core
from .models import FeeClaim, Payment


def _name(m: Member) -> str:
    return f"{m.first_name} {m.last_name}"


def claim_note(c: FeeClaim) -> str:
    return f"{c.kind}|{c.note}"


def _line(m: Member, key: str, kind: str, amount: int, note: str) -> Line:
    return Line(key=key, member_id=m.id, name=_name(m), department_id=None, department="", kind=kind,
                months=0, amount_cents=amount, note=note)


def run_lines(s: Session, run: FeeRun, totals: dict[int, int]) -> list[tuple[int, Line]]:
    """What a run takes besides the fees, per payer: pending further claims, (with carry_over) open amounts of
    earlier claims, and credits, which never take a payer's item below zero (`totals`: what the run asks of each
    payer so far). Extra runs take nothing by themselves (they are made from chosen claims)."""
    if run.kind == "extra":
        return []
    out: list[tuple[int, Line]] = []
    pending = list(s.scalars(select(FeeClaim).where(FeeClaim.run_id.is_(None), FeeClaim.member_id.is_not(None))
                             .order_by(FeeClaim.id)))
    states = [st for st in core.claims(s) if st.item.payer_member_id is not None and st.run.id != run.id
              and (st.open_cents < 0 or st.state in core.OWED)]
    ids = {c.member_id for c in pending} | {st.item.payer_member_id for st in states}
    members = {m.id: m for m in s.scalars(select(Member).where(Member.id.in_(ids)))} if ids else {}
    asked = dict(totals)
    for c in pending:
        m = members.get(c.member_id or 0)
        if m is None or m.archived_on is not None:
            continue  # archived payers are asked by hand (request_now)
        out.append((m.id, _line(m, f"x:{c.id}", "claim", c.amount_cents, claim_note(c))))
        asked[m.id] = asked.get(m.id, 0) + c.amount_cents
    if core.payment_settings(s).carry_over:
        for st in states:
            m = members.get(st.item.payer_member_id or 0)
            if m is None or m.archived_on is not None or st.open_cents <= 0:
                continue
            out.append((m.id, _line(m, f"o:{st.item.id}", "carry", st.open_cents,
                                    f"{st.run.period_start}/{st.run.period_end}")))
            asked[m.id] = asked.get(m.id, 0) + st.open_cents
    for st in states:
        m = members.get(st.item.payer_member_id or 0)
        if m is None or m.archived_on is not None or st.open_cents >= 0 or asked.get(m.id, 0) <= 0:
            continue
        used = min(-st.open_cents, asked[m.id])
        out.append((m.id, _line(m, f"c:{st.item.id}", "credit", -used, f"{st.run.period_start}/{st.run.period_end}")))
        asked[m.id] -= used
    return out


def stopped_payers(s: Session, payers: list[Member]) -> set[int]:
    """Payers who are not debited on the mandate they have now (`stop_days`)."""
    return set(stop_days(s, [m for m in payers if m.mandate_ref]))


def stop_days(s: Session, payers: list[Member]) -> dict[int, str]:
    """Per payer with a standing return for a stop reason (core.STOP_CODES) on the mandate they have now: its reference
    or an earlier reference of the same mandate (changed as an amendment, amendments.py). Any such return counts, not
    only the latest; only a new mandate (the member's explicit choice: new signature, new reference) lifts it.
    The value is the day of the latest one."""
    by_id = {m.id: m for m in payers}
    if not by_id:
        return {}
    reversed_ids = select(Payment.reverses_id).where(Payment.reverses_id.is_not(None))
    rows = s.execute(select(FeeItem.payer_member_id, Payment.booked_on, FeeItem.mandate_ref)
                     .join(FeeItem, Payment.item_id == FeeItem.id)
                     .where(Payment.way == "return", Payment.reverses_id.is_(None), Payment.id.not_in(reversed_ids),
                            Payment.reason.in_(sorted(core.STOP_CODES)), FeeItem.payer_member_id.in_(list(by_id))))
    out: dict[int, str] = {}
    for pid, booked, ref in rows:
        m = by_id.get(pid or 0)
        if m is not None and (ref or "").lower() in {r.lower() for r in [m.mandate_ref or "", *aliases(m)] if r}:
            out[m.id] = max(booked, out.get(m.id, ""))
    return out


def _lines(item: FeeItem) -> list[Line]:
    return [Line(**x) for x in json.loads(item.lines)]


def changed_debits(s: Session, run: FeeRun) -> list[FeeItem]:
    """Debits of a run whose amount differs from the fees alone (carried amounts, credits, further claims) or from
    the previous period's because of the family cap: their payers get a pre-notification."""
    return [i for i in s.scalars(select(FeeItem).where(FeeItem.run_id == run.id, FeeItem.end_to_end_id != "")
                                 .order_by(FeeItem.id))
            if any(changes_debit(x) for x in json.loads(i.lines))]


def unasked(s: Session, items: list[FeeItem]) -> set[int]:
    """Items of families without payer that nobody was asked to pay and nothing was booked on (what a later run took
    over does not count: it says so itself)."""
    ids = [i.id for i in items if i.problem == "no_payer"]
    if not ids:
        return set()
    booked = select(Payment.item_id).where(Payment.item_id.in_(ids), Payment.way != "carry").group_by(
        Payment.item_id).having(func.sum(Payment.amount_cents) != 0)
    return set(ids) - set(s.scalars(booked))


def _take_over_unasked(s: Session, run: FeeRun) -> None:
    """A family without payer has one now, and this run asks for the fees of a period that an earlier final run could
    ask nobody for: the earlier claim is settled as carried into the new one. Admission fees wait for the next run of
    any period; that part of the claim goes with them."""
    earlier = list(s.scalars(select(FeeItem).join(FeeRun).where(
        FeeRun.status == "final", FeeRun.id != run.id, FeeRun.kind != "extra", FeeItem.problem == "no_payer")))
    left = unasked(s, earlier)
    if not left:
        return
    fees_of: dict[int, int] = {}  # member -> the new item with their fees of the period
    admissions: dict[str, int] = {}  # an admission fee's key -> the new item with it
    for item in s.scalars(select(FeeItem).where(FeeItem.run_id == run.id, FeeItem.problem != "no_payer")):
        for line in _lines(item):
            if line.kind in ("person", "family"):
                fees_of.setdefault(line.member_id, item.id)
            elif line.kind == "admission":
                admissions[line.key] = item.id
    for st in core.claims(s, [i for i in earlier if i.id in left]):
        lines = _lines(st.item)
        amount, into = 0, None
        if (st.run.period_start, st.run.period_end) == (run.period_start, run.period_end):
            into = next((fees_of[x.member_id] for x in lines if x.kind != "admission" and x.member_id in fees_of), None)
            amount = st.open_cents if into is not None else 0
        if into is None and (waiting := [x for x in lines if x.key in admissions]):
            into = admissions[waiting[0].key]
            amount = min(st.open_cents, sum(x.amount_cents for x in waiting))
        if into is not None and amount > 0:
            core.book(s, None, st.item, amount, "carry", today(), carried_to=into, actor="system")


def on_finalize(s: Session, run: FeeRun) -> None:
    """A run was made final: carried open amounts and used credits are settled by it (entries on the earlier
    claims), its further claims are charged by it."""
    _take_over_unasked(s, run)
    for item in s.scalars(select(FeeItem).where(FeeItem.run_id == run.id)):
        if item.problem == "no_payer":
            continue
        for line in _lines(item):
            kind, _, ref = line.key.partition(":")
            if kind in ("o", "c"):
                origin = s.get(FeeItem, int(ref))
                if origin is not None:
                    core.book(s, None, origin, line.amount_cents, "carry" if kind == "o" else "credit", today(),
                              carried_to=item.id, actor="system")
            elif kind == "x":
                c = s.get(FeeClaim, int(ref))
                if c is not None:
                    c.run_id = run.id


def on_cancel(s: Session, run: FeeRun, confirm: bool) -> None:
    """Before a final run is cancelled: refused once money was booked on its claims (by hand or from a statement) or
    they were carried into a later run; debits the daily job took as collected are reversed only when confirmed
    (the bank may well have collected them). Carried amounts and used credits open again, further claims wait."""
    item_ids = list(s.scalars(select(FeeItem.id).where(FeeItem.run_id == run.id)))
    standing = [p for p in s.scalars(select(Payment).where(Payment.item_id.in_(item_ids)))
                if p.reverses_id is None and not core.is_reversed(s, p)]
    if any(not (p.actor == "system" and p.way == "sepa") for p in standing):
        raise CommandError("run_has_payments", 409)
    assumed = [p for p in standing if p.actor == "system" and p.way == "sepa"]
    if assumed and not confirm:
        raise CommandError("run_cancel_collected", 409, len(assumed), count=len(assumed))
    for p in assumed:
        core.reverse(s, None, p, actor="system", note="run cancelled")
    for p in s.scalars(select(Payment).where(Payment.carried_to.in_(item_ids), Payment.reverses_id.is_(None))):
        if not core.is_reversed(s, p):
            core.reverse(s, None, p, actor="system", note="run cancelled")
    for c in s.scalars(select(FeeClaim).where(FeeClaim.run_id == run.id)):
        c.run_id = None


def request_now(s: Session, ctx: Context, claims: list[FeeClaim], due_on: date) -> FeeRun:
    """An extra run, final at once, that asks for the given pending claims with payment requests (one item per
    payer; never a direct debit)."""
    if not claims or any(c.run_id is not None for c in claims):
        raise CommandError("claims_not_pending", 409)
    from .. import settings as club_settings

    day = today()
    run = FeeRun(period_start=day.isoformat(), period_end=day.isoformat(), kind="extra", status="final",
                 currency=club_settings.currency(s), due_on=due_on.isoformat(), finalized_at=utcnow())
    s.add(run)
    s.flush()
    sepa_on = uses_sepa(s, fee_settings(s))
    grouped: dict[int, list[FeeClaim]] = {}
    for c in claims:
        if c.member_id is None:
            raise CommandError("claim_without_payer", 409)
        grouped.setdefault(c.member_id, []).append(c)
    for member_id, group in grouped.items():
        m = s.get(Member, member_id)
        if m is None:
            raise CommandError("claim_without_payer", 409)
        fee = s.get(MemberFee, m.id)
        method = payment_method(fee.payment_method if fee else "", sepa_on)
        lines = [_line(m, f"x:{c.id}", "claim", c.amount_cents, claim_note(c)) for c in group]
        stored = [x.model_dump(mode="json", exclude={"due_on"}) for x in lines]
        s.add(FeeItem(run_id=run.id, payer_member_id=m.id, family_id=m.family_id,
                      payer_name=m.account_holder or _name(m), amount_cents=sum(c.amount_cents for c in group),
                      problem="cash" if method == "cash" else "transfer", lines=json.dumps(stored, ensure_ascii=False)))
        for c in group:
            c.run_id = run.id
    s.flush()
    run.total_cents = sum(c.amount_cents for c in claims)
    return run
