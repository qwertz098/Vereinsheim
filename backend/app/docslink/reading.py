"""Reading a receipt before it is booked: Docs recognises the date and the amount on it (`file.inspect`, open to every
app), Vereinsheim only suggests them in the booking form. Nothing is stored in Docs by this, and nothing here either."""

import threading
from datetime import date
from decimal import Decimal, InvalidOperation
from typing import Annotated

from pydantic import StringConstraints
from sqlalchemy.orm import Session

from .. import demoguard, money, roles
from .. import settings as club_settings
from ..commands import CommandError, Context, command
from ..pettycash import core as pettycash
from ..pettycash.entries import HIGHEST_AMOUNT, DataUrl
from ..pettycash.models import PcBox
from ..schemas import In, Out
from . import core
from .client import DocsError, Refused
from .kinds import KINDS, allowed

KIND = "receipt"  # receipts are read only where the board lets them go to Docs
AT_ONCE = threading.BoundedSemaphore(2)  # each holds a database connection while Docs reads
WITHIN = 60.0  # seconds; text recognition of a photo on a small server


class ReadIn(In):
    box_id: int
    receipt: DataUrl  # a photo or PDF as data URL, as for a booking
    receipt_name: Annotated[str, StringConstraints(max_length=200)] = ""


class ReadOut(Out):
    """What stands on the receipt as far as Docs could read it, to be checked by the person who books."""

    day: str | None  # only a day the box can be booked on
    amount: int | None  # minor units of the club's currency


def on(ctx: Context) -> bool:
    cfg = core.load(ctx.session)
    return not demoguard.active() and cfg.active and cfg.on(KIND) and allowed(ctx, KINDS[KIND])


def rights(ctx: Context) -> list[str]:
    """For /me: the booking form asks only where there is an answer."""
    return [roles.RECEIPT_READ] if on(ctx) else []


def _amount(found: dict[str, object], club: str) -> int | None:
    currency = found.get("currency")
    if currency is not None and currency != club:
        return None  # the box holds the club's currency; what it cost there is not on the receipt
    try:
        minor = money.from_decimal(Decimal(str(found.get("amount"))), club)
    except (InvalidOperation, ValueError, OverflowError):
        return None
    return minor if 1 <= minor <= HIGHEST_AMOUNT else None


def _day(s: Session, box: PcBox, found: dict[str, object]) -> str | None:
    try:
        day = date.fromisoformat(str(found.get("doc_date") or ""))
        pettycash.check_day(s, box, day)
    except (ValueError, CommandError):
        return None
    return day.isoformat()


@command("pettycash_receipt_read", "Read a receipt before booking it: the date and amount on it as Docs recognises "
         "them, to be checked, null where nothing fits (a day the box cannot be booked on, another currency). The file "
         "is stored nowhere. Only while the club is connected to Docs and receipts go there.", input=ReadIn,
         output=ReadOut, method="POST", path="/pettycash/receipts/read", write=False, audit=True, tag="pettycash")
def pettycash_receipt_read(ctx: Context, p: ReadIn) -> ReadOut:
    pettycash.require(ctx)
    s = ctx.session
    box = pettycash.box_for(ctx, p.box_id, open_only=True)
    ctx.audit_target = str(box.id)
    if not on(ctx):
        raise CommandError("docs_read_off", 409)
    receipt = pettycash.parse_receipt(p.receipt, p.receipt_name)  # what would be stored: a photo without its metadata
    if not AT_ONCE.acquire(timeout=5):
        raise CommandError("docs_read_busy", 503)
    try:
        found = core.client(core.load(s)).read(receipt.name, receipt.media_type, receipt.data, WITHIN)
    except DocsError as exc:
        raise CommandError(exc.code, 502 if exc.code == "docs_unreachable" else 409, exc.detail) from exc
    except Refused as exc:
        raise CommandError("docs_refused", 409, exc.reason or f"HTTP {exc.status}") from exc
    finally:
        AT_ONCE.release()
    return ReadOut(day=_day(s, box, found), amount=_amount(found, club_settings.currency(s)))
