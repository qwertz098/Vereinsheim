"""Rules of the petty cash, shared by the commands: who may see a box, balances, what is fixed, receipts, money.

Kristian (2026-12-21): "Handkassen kann es mehrere geben, richtig? Diese sind dann einer oder mehreren Personen
zugeordnet." Every box has keepers; an account with the role "pettycash" sees and books only the boxes it keeps,
the board and the treasurer see all (right "pettycash.all").

Bookkeeping rules (GoBD-like, decisions 2026-12-21):
- What an entry booked (day, amount, direction, box, number) never changes and no entry is ever deleted; a mistake is
  corrected by a reversal entry (and a new, right one). The database enforces it as well (triggers in `schema.py`).
- Text, category and receipt can be changed for `lock_days` after booking, until a cash count or a reversal; after that
  an entry is fixed, except that a missing receipt can still be added.
- The balance never goes below zero (cash cannot), unless the box allows it; checked over the whole book, so an entry
  dated back cannot make an earlier day negative.
- No entry is dated before the box's opening day, before its last cash count, or in the future.
"""

import base64
import binascii
import json
import re
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta

from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .. import filestore, modules
from .. import settings as club_settings
from ..commands import CommandError, Context, NotFound
from ..dates import today
from ..models import Setting, StoredFile
from .models import PcBox, PcCount, PcEntry, PcKeeper

MODULE = "pettycash"
ALL = "pettycash.all"
KEY = "pettycash"
MAX_RECEIPT = 10 * 1024 * 1024  # bytes of one receipt as sent (a phone photo, a scanned PDF)
_DATA_URL = re.compile(r"^data:([a-z]+/[a-z0-9.+-]+)?;base64,([A-Za-z0-9+/=\s]+)$")


class PettyCashSettings(BaseModel):
    lock_days: int = 7  # text, category and receipt can be changed this many days after booking


def load_settings(s: Session) -> PettyCashSettings:
    return club_settings.load(s, KEY, PettyCashSettings)


def require(ctx: Context) -> None:
    modules.require(ctx, MODULE)


# --- money -----------------------------------------------------------------------------------------------------------

_SYMBOLS = {"EUR": "€", "USD": "$", "GBP": "£", "CHF": "CHF", "JPY": "¥"}


def currency(s: Session) -> str:
    """The club's currency (ISO 4217). Read defensively until the club setting for it is merged (branch "currencies"):
    a setting "currency" (a code, or an object with "code"), else a "currency" in the club's look, else EUR."""
    for key, field in (("currency", "code"), ("look", "currency")):
        row = s.get(Setting, key)
        if row is None:
            continue
        try:
            value = json.loads(row.value)
        except ValueError:
            value = row.value
        if isinstance(value, dict):
            value = value.get(field) or value.get("currency")
        if isinstance(value, str) and re.fullmatch(r"[A-Z]{3}", value):
            return value
    return "EUR"


def money(minor: int, lang: str, code: str = "EUR") -> str:
    """An amount as people read it: 1.234,50 € (German), €1,234.50 (English); two decimals."""
    sign = "-" if minor < 0 else ""
    whole, cents = divmod(abs(minor), 100)
    symbol = _SYMBOLS.get(code, code)
    if lang == "de":
        number = f"{whole:,}".replace(",", ".") + f",{cents:02d}"
        return f"{sign}{number} {symbol}"
    number = f"{whole:,}.{cents:02d}"
    return f"{sign}{symbol}{number}" if len(symbol) == 1 else f"{sign}{symbol} {number}"


def decimal(minor: int, lang: str) -> str:
    """An amount without currency for spreadsheets: 1234,50 (German) or 1234.50."""
    sign = "-" if minor < 0 else ""
    whole, cents = divmod(abs(minor), 100)
    return f"{sign}{whole}{',' if lang == 'de' else '.'}{cents:02d}"


# --- who sees which box ----------------------------------------------------------------------------------------------

def sees_all(ctx: Context) -> bool:
    return ctx.rights is None or ALL in ctx.rights


def own_box_ids(ctx: Context) -> set[int] | None:
    """The boxes this caller may see and book in; None: all."""
    if sees_all(ctx):
        return None
    if ctx.user_id is None:
        return set()
    return set(ctx.session.scalars(select(PcKeeper.box_id).where(PcKeeper.admin_user_id == ctx.user_id)))


def box_for(ctx: Context, box_id: int, *, open_only: bool = False) -> PcBox:
    """The box, if the caller may see it (a box of others is "not found", not "forbidden": nothing about it leaks);
    with `open_only` it must not be closed."""
    box = ctx.session.get(PcBox, box_id)
    allowed = own_box_ids(ctx)
    if box is None or (allowed is not None and box.id not in allowed):
        raise NotFound()
    if open_only and box.closed_on is not None:
        raise CommandError("pc_box_closed", 409, box.name)
    return box


def entry_for(ctx: Context, entry_id: int) -> tuple[PcEntry, PcBox]:
    entry = ctx.session.get(PcEntry, entry_id)
    if entry is None:
        raise NotFound()
    return entry, box_for(ctx, entry.box_id)


# --- balances --------------------------------------------------------------------------------------------------------

def ordered(s: Session, box_id: int) -> list[PcEntry]:
    """The book of a box in its order: by day, then by number."""
    return list(s.scalars(select(PcEntry).where(PcEntry.box_id == box_id).order_by(PcEntry.day, PcEntry.number)))


def balance(s: Session, box: PcBox, before: str | None = None, upto: str | None = None) -> int:
    """The balance: opening balance plus every entry (before the day `before`, or up to and including `upto`)."""
    signed = func.sum(func.iif(PcEntry.direction == "in", PcEntry.amount, -PcEntry.amount))
    q = select(func.coalesce(signed, 0)).where(PcEntry.box_id == box.id)
    if before is not None:
        q = q.where(PcEntry.day < before)
    if upto is not None:
        q = q.where(PcEntry.day <= upto)
    return box.opening_balance + int(s.scalar(q) or 0)


def check_not_negative(s: Session, box: PcBox) -> None:
    """Refuse when the book of `box` would go below zero on any day (unless the box allows it). Checked at the end of
    each day: entries of one day count together, whatever order they were booked in."""
    if box.allow_negative:
        return
    s.flush()
    running = box.opening_balance
    days: dict[str, int] = {}
    for e in ordered(s, box.id):
        running += e.signed
        days[e.day] = running
    for day, value in days.items():
        if value < 0:
            raise CommandError("pc_negative", 409, box.name, day)


def last_count(s: Session, box_id: int) -> PcCount | None:
    return s.scalars(select(PcCount).where(PcCount.box_id == box_id).order_by(PcCount.id.desc()).limit(1)).first()


def check_day(s: Session, box: PcBox, day: date) -> None:
    """An entry's day: not in the future, not before the box opened, not before its last cash count."""
    if day > today():
        raise CommandError("pc_future", 422)
    if day.isoformat() < box.opening_on:
        raise CommandError("pc_before_opening", 409, box.opening_on)
    count = last_count(s, box.id)
    if count is not None and day.isoformat() < count.day:
        raise CommandError("pc_before_count", 409, count.day)


def next_number(box: PcBox) -> int:
    number = box.next_number
    box.next_number = number + 1
    return number


def add_entry(ctx: Context, box: PcBox, *, day: date, direction: str, amount: int, kind: str, text: str,
              category_id: int | None = None, reverses_id: int | None = None) -> PcEntry:
    entry = PcEntry(box_id=box.id, number=next_number(box), day=day.isoformat(), direction=direction, amount=amount,
                    kind=kind, text=text, category_id=category_id, reverses_id=reverses_id,
                    created_by=actor_name(ctx), created_by_user_id=ctx.user_id)
    ctx.session.add(entry)
    ctx.session.flush()
    return entry


def actor_name(ctx: Context) -> str:
    """Who booked, as the book shows it: the account's name (or login); kept as text, so the book stays readable
    when the account is removed."""
    if ctx.user_id is not None:
        from ..models import AdminUser

        user = ctx.session.get(AdminUser, ctx.user_id)
        if user is not None:
            return user.name or user.login
    return ctx.actor


# --- what is fixed ---------------------------------------------------------------------------------------------------

@dataclass
class BookState:
    """What is known about a box's book to tell which entries are fixed."""

    upto_number: int  # the last cash count covered entries up to this number
    reversed_ids: set[int]
    lock_days: int
    closed: bool


def book_state(s: Session, box: PcBox) -> BookState:
    count = last_count(s, box.id)
    reversed_ids = set(s.scalars(select(PcEntry.reverses_id).where(PcEntry.box_id == box.id,
                                                                  PcEntry.reverses_id.is_not(None))))
    return BookState(count.upto_number if count else 0, {i for i in reversed_ids if i is not None},
                     load_settings(s).lock_days, box.closed_on is not None)


def fixed_reason(e: PcEntry, state: BookState, now: datetime | None = None) -> str:
    """Why an entry's text, category and receipt can no longer be changed ("" while they can): closed, counted,
    reversed (or a reversal itself), or older than the lock days."""
    if state.closed:
        return "closed"
    if e.number <= state.upto_number:
        return "counted"
    if e.id in state.reversed_ids or e.reverses_id is not None:
        return "reversed"
    booked = datetime.fromisoformat(e.created_at)
    if booked.tzinfo is None:
        booked = booked.replace(tzinfo=UTC)
    if (now or datetime.now(UTC)) - booked >= timedelta(days=state.lock_days):
        return "locked"
    return ""


# --- receipts --------------------------------------------------------------------------------------------------------

def receipt_from_data_url(value: str, name: str) -> tuple[bytes, str, str]:
    """A receipt as sent (data URL): a PDF as it is (checked by its first bytes and its end), a picture made anew
    without metadata like the website's photos (Pillow). Returns data, media type and file name."""
    from ..homepage import images

    m = _DATA_URL.match(value or "")
    if not m:
        raise CommandError("pc_bad_receipt", 400)
    if len(m.group(2)) > MAX_RECEIPT * 4 // 3 + 64:
        raise CommandError("pc_receipt_too_large", 400, f"{MAX_RECEIPT // 1024 // 1024} MB")
    try:
        raw = base64.b64decode(re.sub(r"\s+", "", m.group(2)), validate=True)
    except binascii.Error as exc:
        raise CommandError("pc_bad_receipt", 400) from exc
    if not raw:
        raise CommandError("pc_bad_receipt", 400)
    if len(raw) > MAX_RECEIPT:
        raise CommandError("pc_receipt_too_large", 400, f"{MAX_RECEIPT // 1024 // 1024} MB")
    stem = re.sub(r"[^\w.-]+", "_", re.sub(r"\.[A-Za-z0-9]{1,5}$", "", name or ""))[:60].strip("._") or "receipt"
    if raw.startswith(b"%PDF-"):
        if b"%%EOF" not in raw[-2048:]:
            raise CommandError("pc_bad_receipt", 400)  # cut off on the way, or not a PDF at all
        return raw, "application/pdf", f"{stem}.pdf"
    try:
        pic = images.picture(raw)
    except CommandError as exc:
        if exc.code in ("hp_heic", "hp_image_pixels"):
            raise
        raise CommandError("pc_bad_receipt", 400) from exc
    return pic.data, pic.media_type, f"{stem}.jpg"


def store_receipt(s: Session, entry: PcEntry, data_url: str, name: str) -> None:
    """Attach a receipt (replacing one there was): stored encrypted, a voucher may name people."""
    data, media_type, file_name = receipt_from_data_url(data_url, name)
    old = s.get(StoredFile, entry.receipt_file_id) if entry.receipt_file_id else None
    row = filestore.store().save(s, file_name, media_type, data, True, f"pc_entry:{entry.id}")
    entry.receipt_file_id = row.id
    if old is not None:
        s.flush()
        filestore.delete(s, old)


def remove_receipt(s: Session, entry: PcEntry) -> None:
    old = s.get(StoredFile, entry.receipt_file_id) if entry.receipt_file_id else None
    entry.receipt_file_id = None
    if old is not None:
        s.flush()
        filestore.delete(s, old)


# --- periods ---------------------------------------------------------------------------------------------------------

def period(year: int | None, month: int | None) -> tuple[str | None, str | None]:
    """First and last day of a year or a month of it (None, None: everything)."""
    if year is None:
        return None, None
    if month is None:
        return f"{year:04d}-01-01", f"{year:04d}-12-31"
    end = (date(year + (month == 12), month % 12 + 1, 1) - timedelta(days=1))
    return f"{year:04d}-{month:02d}-01", end.isoformat()


def keeper_rows(s: Session, box_ids: Iterable[int]) -> dict[int, list[PcKeeper]]:
    out: dict[int, list[PcKeeper]] = {}
    ids = list(box_ids)
    if ids:
        for k in s.scalars(select(PcKeeper).where(PcKeeper.box_id.in_(ids)).order_by(PcKeeper.id)):
            out.setdefault(k.box_id, []).append(k)
    return out
