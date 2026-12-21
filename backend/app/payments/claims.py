"""Further claims and the fee runs: what a run takes beyond the fee rates, and what finalizing or cancelling it does
to claims.

- A further claim (`FeeClaim`: a return debit fee, or a charge entered by hand) waits until a run charges it: the
  payer's next fee run takes it as a line (key `x:<id>`), or an extra run asks for it at once with a payment request
  (`request_now`; kind "extra": final from the start, never a SEPA debit, period = the day it was made).
- With the setting `carry_over` (off by default) a fee run also takes the open amounts of earlier claims of its payers
  (key `o:<item>`); finalizing the run settles those claims with a "carry" entry, and the new claim is then what is
  owed. Debits that came back for a reason that forbids another debit (MD06, AC04 …, `core.RETURN_REASONS`) make the
  payer a "return_stop" problem until a new mandate is given: such payers get a payment request instead.
- Cancelling a run opens carried amounts again and puts its further claims back to pending; refused once money has
  been booked on its claims by hand or from a bank statement (debits the daily job assumed collected are removed).
"""

import json
from datetime import date

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from ..commands import CommandError, Context
from ..dates import today
from ..feeruns import Line, fee_settings, payment_method, uses_sepa
from ..models import FeeItem, FeeRun, Member, MemberFee, utcnow
from . import core
from .models import FeeClaim, Payment


def _name(m: Member) -> str:
    return f"{m.first_name} {m.last_name}"


def claim_note(c: FeeClaim) -> str:
    return f"{c.kind}|{c.note}"


def run_lines(s: Session, run: FeeRun) -> list[tuple[int, Line]]:
    """What a run takes besides the fees, per payer: pending further claims and (with carry_over) open amounts of
    earlier claims. Extra runs take nothing by themselves (they are made from chosen claims)."""
    if run.kind == "extra":
        return []
    out: list[tuple[int, Line]] = []
    pending = list(s.scalars(select(FeeClaim).where(FeeClaim.run_id.is_(None), FeeClaim.member_id.is_not(None))
                             .order_by(FeeClaim.id)))
    members = {m.id: m for m in s.scalars(select(Member).where(Member.id.in_({c.member_id for c in pending})))} \
        if pending else {}
    for c in pending:
        m = members.get(c.member_id or 0)
        if m is None or m.archived_on is not None:
            continue  # archived payers are asked by hand (request_now)
        out.append((m.id, Line(key=f"x:{c.id}", member_id=m.id, name=_name(m), department_id=None, department="",
                               kind="claim", months=0, amount_cents=c.amount_cents, note=claim_note(c))))
    if core.payment_settings(s).carry_over:
        owed = [st for st in core.claims(s) if st.state in core.OWED and st.open_cents > 0
                and st.item.payer_member_id is not None and st.run.id != run.id]
        payers = {m.id: m for m in s.scalars(select(Member).where(
            Member.id.in_({st.item.payer_member_id for st in owed})))}
        for st in owed:
            m = payers.get(st.item.payer_member_id or 0)
            if m is None or m.archived_on is not None:
                continue
            out.append((m.id, Line(key=f"o:{st.item.id}", member_id=m.id, name=_name(m), department_id=None,
                                   department="", kind="carry", months=0, amount_cents=st.open_cents,
                                   note=f"{st.run.period_start}/{st.run.period_end}")))
    return out


def stopped_payers(s: Session, payers: list[Member]) -> set[int]:
    """Payers whose latest returned debit forbids another one (core.stops) on the mandate they have now: same
    mandate reference, signed before the return. A new mandate (or reference) lifts it."""
    if not payers:
        return set()
    by_id = {m.id: m for m in payers}
    latest: dict[int, tuple[str, int, str, str]] = {}
    rows = s.execute(select(FeeItem.payer_member_id, Payment.booked_on, Payment.id, Payment.reason,
                            FeeItem.mandate_ref).join(FeeItem, Payment.item_id == FeeItem.id)
                     .where(Payment.way == "return", FeeItem.payer_member_id.in_(list(by_id))))
    for pid, booked, pay_id, reason, ref in rows:
        if pid is None:
            continue
        if pid not in latest or (booked, pay_id) > latest[pid][:2]:
            latest[pid] = (booked, pay_id, reason, ref)
    out = set()
    for pid, (booked, _, reason, ref) in latest.items():
        m = by_id[pid]
        if core.stops(reason) and ref == (m.mandate_ref or "") and (m.mandate_signed_on or "") <= booked:
            out.add(pid)
    return out


def _lines(item: FeeItem) -> list[Line]:
    return [Line(**x) for x in json.loads(item.lines)]


def on_finalize(s: Session, run: FeeRun) -> None:
    """A run was made final: carried open amounts are settled by it ("carry" entries on the earlier claims), its
    further claims are charged by it."""
    for item in s.scalars(select(FeeItem).where(FeeItem.run_id == run.id)):
        if item.problem == "no_payer":
            continue
        for line in _lines(item):
            kind, _, ref = line.key.partition(":")
            if kind == "o":
                origin = s.get(FeeItem, int(ref))
                if origin is not None:
                    core.book(s, None, origin, line.amount_cents, "carry", today(), carried_to=item.id,
                              actor="system", note=f"run {run.id}")
            elif kind == "x":
                c = s.get(FeeClaim, int(ref))
                if c is not None:
                    c.run_id = run.id


def on_cancel(s: Session, run: FeeRun) -> None:
    """Before a final run is cancelled: refused once money was booked on its claims or they were carried into a later
    run (debits only assumed collected by the daily job go with it); amounts it carried open again, its further
    claims are pending again."""
    item_ids = list(s.scalars(select(FeeItem.id).where(FeeItem.run_id == run.id)))
    booked = s.scalar(select(Payment.id).where(Payment.item_id.in_(item_ids),
                                               ~((Payment.actor == "system") & (Payment.way == "sepa")))
                      .limit(1))
    if booked is not None:
        raise CommandError("run_has_payments", 409)
    s.execute(delete(Payment).where(Payment.item_id.in_(item_ids)))
    s.execute(delete(Payment).where(Payment.carried_to.in_(item_ids), Payment.way == "carry"))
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
        lines = [Line(key=f"x:{c.id}", member_id=m.id, name=_name(m), department_id=None, department="",
                      kind="claim", months=0, amount_cents=c.amount_cents, note=claim_note(c)) for c in group]
        stored = [x.model_dump(mode="json", exclude={"due_on"}) for x in lines]
        s.add(FeeItem(run_id=run.id, payer_member_id=m.id, family_id=m.family_id,
                      payer_name=m.account_holder or _name(m), amount_cents=sum(c.amount_cents for c in group),
                      problem="cash" if method == "cash" else "transfer", lines=json.dumps(stored, ensure_ascii=False)))
        for c in group:
            c.run_id = run.id
    s.flush()
    run.total_cents = sum(c.amount_cents for c in claims)
    return run
