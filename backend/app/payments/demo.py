"""The payments part of the demo club: the previous half-year's run was collected in the summer (its dates are moved
back to then), most debits went through, one came back for lack of funds with the bank's fee passed on, a cash payer
paid in cash (with a receipt), a transfer payer paid in part (and a second one in full); the rest is open and
overdue, ready for a reminder or the sample statement (payment_import_sample)."""

from datetime import date, timedelta

from sqlalchemy import select

from .. import sepa
from ..commands import Context, run
from ..dates import today
from ..models import FeeItem, FeeRun
from . import core


def seed(ctx: Context, lang: str) -> None:
    del lang
    s = ctx.session
    found = s.scalar(select(FeeRun).where(FeeRun.status == "final", FeeRun.kind == "main").order_by(FeeRun.id))
    if found is None:
        return
    end = date.fromisoformat(found.period_end)
    collected = sepa.add_target_days(end, 10)
    if collected > today() - timedelta(days=20):
        return  # the period ended too recently for a history (the seed runs any day of the year)
    if found.collection_date:
        found.collection_date = collected.isoformat()
    found.due_on = (collected + timedelta(days=14)).isoformat()
    found.finalized_at = f"{(collected - timedelta(days=5)).isoformat()}T10:00:00+00:00"
    s.flush()
    run(ctx, "payment_settings_update", {"return_bank_fee_cents": 300})
    core.book_assumed(s)
    items = list(s.scalars(select(FeeItem).where(FeeItem.run_id == found.id).order_by(FeeItem.id)))
    debits = [i for i in items if i.end_to_end_id]
    if debits:
        returned = debits[len(debits) // 2]
        run(ctx, "payment_return", {"id": returned.id, "reason": "AM04", "booked_on": (collected + timedelta(days=3))
                                    .isoformat(), "charge_fee": True, "fee_cents": 300})
    cash = [i for i in items if i.problem == "cash"]
    for i in cash[:1]:
        run(ctx, "payment_record", {"id": i.id, "amount_cents": i.amount_cents, "way": "cash",
                                    "booked_on": (collected + timedelta(days=6)).isoformat()})
    transfer = [i for i in items if not i.end_to_end_id and i.problem not in ("cash", "no_payer")]
    if transfer and transfer[0].amount_cents > 1:  # one in part, the next in full
        run(ctx, "payment_record", {"id": transfer[0].id, "amount_cents": transfer[0].amount_cents // 2,
                                    "way": "transfer", "counterparty": transfer[0].payer_name,
                                    "booked_on": (collected + timedelta(days=8)).isoformat()})
    if len(transfer) > 1:
        run(ctx, "payment_record", {"id": transfer[1].id, "amount_cents": transfer[1].amount_cents,
                                    "way": "transfer", "counterparty": transfer[1].payer_name,
                                    "booked_on": (collected + timedelta(days=9)).isoformat()})
