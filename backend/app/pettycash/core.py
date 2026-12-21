"""Rules of the petty cash, shared by the commands: who may see a box, balances, what is fixed, receipts, money.

Kristian (2026-12-21): "Handkassen kann es mehrere geben, richtig? Diese sind dann einer oder mehreren Personen
zugeordnet." Every box has keepers; an account with the role "pettycash" sees and books only the boxes it keeps,
the board and the treasurer see all (right "pettycash.all").

Bookkeeping rules (GoBD-like, decisions 2026-12-21):
- What an entry booked (day, amount, direction, box, number) never changes and no entry is ever deleted; a mistake is
  corrected by a reversal entry (and a new, right one). The database enforces it as well (triggers in `schema.py`).
- Text and category can be changed until `editable_until`, set at booking from the lock days of then (raising them
  later opens no old entry), and only until a cash count or a reversal; each change is kept (pc_entry_change). A
  missing receipt can always be added; one there is is replaced only on the day of booking and never removed.
- The balance never goes below zero (cash cannot), unless the box allows it; checked after every entry in book order
  over the whole book, so an entry dated back cannot make an earlier moment negative.
- No entry is dated before the box's opening day, before its last cash count, or in the future.
"""

import base64
import binascii
import io
import re
import zipfile
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta

from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .. import dates, filestore, letterhead, modules, money
from .. import settings as club_settings
from ..commands import CommandError, Context, NotFound
from ..dates import today
from ..models import StoredFile, utcnow
from .models import PcBox, PcCount, PcEntry, PcEntryChange, PcKeeper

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

def amount(s: Session, minor: int, lang: str) -> str:
    """An amount in the club's currency as people read it (`money.format_amount`)."""
    return money.format_amount(minor, club_settings.currency(s), lang)


@club_settings.on_currency_change
def currency_changing(s: Session, old: str, new: str) -> None:
    """The club's currency changes (club_currency_update): refused once anything was booked or counted in the old one
    (a cash book keeps its amounts); otherwise the opening balances move to the new minor unit."""
    if s.scalar(select(PcEntry.id).limit(1)) is not None or s.scalar(select(PcCount.id).limit(1)) is not None:
        raise CommandError("pc_currency_locked", 409, old)
    if money.minor_units(old) != money.minor_units(new):
        for box in s.scalars(select(PcBox)):
            box.opening_balance = money.convert(box.opening_balance, old, new)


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
    """Refuse when the book of `box` would go below zero after any entry, in book order (day, then number), unless the
    box allows it: cash cannot be negative at any moment, so an expense booked before the day's income is refused
    even when the day ends above zero (book the income first)."""
    if box.allow_negative:
        return
    s.flush()
    running = box.opening_balance
    for e in ordered(s, box.id):
        running += e.signed
        if running < 0:
            raise CommandError("pc_negative", 409, box.name, e.day)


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
              category_id: int | None = None, reverses_id: int | None = None, editable: bool = True) -> PcEntry:
    """Book an entry with the box's next number. Text, category and receipt may change until `editable_until`: the
    club's lock days of today (`editable` False: never; reversals, transfers' and counts' entries)."""
    booked = utcnow()
    days = load_settings(ctx.session).lock_days if editable else 0
    until = (datetime.fromisoformat(booked) + timedelta(days=days)).isoformat()
    number = next_number(box)
    entry = PcEntry(box_id=box.id, number=number, day=day.isoformat(),
                    label=letterhead.petty_voucher_no(ctx.session, number, day.isoformat(), box.name),
                    direction=direction, amount=amount,
                    kind=kind, text=text, category_id=category_id, reverses_id=reverses_id,
                    created_by=actor_name(ctx), created_by_user_id=ctx.user_id, created_at=booked,
                    editable_until=until)
    ctx.session.add(entry)
    ctx.session.flush()
    return entry


def record_change(ctx: Context, entry: PcEntry, field: str, old: str, new: str) -> None:
    """Keep what a change of text, category or receipt replaced (pc_entry_change, never deleted)."""
    if old != new:
        ctx.session.add(PcEntryChange(entry_id=entry.id, field=field, old_value=old, new_value=new,
                                      changed_by=actor_name(ctx)))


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
    closed: bool


def book_state(s: Session, box: PcBox) -> BookState:
    count = last_count(s, box.id)
    reversed_ids = set(s.scalars(select(PcEntry.reverses_id).where(PcEntry.box_id == box.id,
                                                                  PcEntry.reverses_id.is_not(None))))
    return BookState(count.upto_number if count else 0, {i for i in reversed_ids if i is not None},
                     box.closed_on is not None)


def _utc(stamp: str) -> datetime:
    moment = datetime.fromisoformat(stamp)
    return moment if moment.tzinfo is not None else moment.replace(tzinfo=UTC)


def fixed_reason(e: PcEntry, state: BookState, now: datetime | None = None) -> str:
    """Why an entry's text, category and receipt can no longer be changed ("" while they can): closed, counted,
    reversed (or a reversal itself), or past the `editable_until` set when it was booked."""
    if state.closed:
        return "closed"
    if e.number <= state.upto_number:
        return "counted"
    if e.id in state.reversed_ids or e.reverses_id is not None:
        return "reversed"
    if not e.editable_until or (now or datetime.now(UTC)) >= _utc(e.editable_until):
        return "locked"
    return ""


def booked_today(e: PcEntry) -> bool:
    """The entry was booked today (the club's day): only then may its receipt be replaced."""
    return dates.local(e.created_at).date() == today()


# --- receipts --------------------------------------------------------------------------------------------------------

MAX_PDF_PAGES = 50  # a receipt, a delivery note, an invoice with its terms; not a book
# PDF names that run something, open something, or carry files (checked on every object the document reaches)
_PDF_FORBIDDEN = {"/JavaScript", "/JS", "/Launch", "/EmbeddedFile", "/EmbeddedFiles", "/OpenAction", "/AA",
                  "/RichMedia", "/XFA"}


@dataclass
class Receipt:
    data: bytes
    media_type: str
    name: str


def _check_pdf(raw: bytes) -> None:
    """A receipt PDF is stored as it is (never rewritten), so it is checked strictly first: one PDF from the first
    byte to its last %%EOF (nothing appended, not also a ZIP or a web page), readable by pypdf in strict mode, not
    encrypted, 1 to MAX_PDF_PAGES pages, and no object reachable from it that runs scripts, launches programs, acts
    on opening or embeds files."""
    from pypdf import PdfReader
    from pypdf.errors import PyPdfError
    from pypdf.generic import ArrayObject, DictionaryObject, IndirectObject

    if not re.match(rb"%PDF-[12]\.\d", raw) or not raw.rstrip().endswith(b"%%EOF"):
        raise CommandError("pc_bad_receipt", 400)  # cut off on the way, something appended, or not a PDF at all
    head = raw[:4096].lower()
    if b"<html" in head or b"<script" in head or b"<svg" in head:
        raise CommandError("pc_bad_receipt", 400)  # a page a browser would also show
    if zipfile.is_zipfile(io.BytesIO(raw)):
        raise CommandError("pc_bad_receipt", 400)  # also a ZIP (a polyglot)
    try:
        reader = PdfReader(io.BytesIO(raw), strict=True)
        if reader.is_encrypted:
            raise CommandError("pc_receipt_encrypted", 400)
        pages = len(reader.pages)
        if pages < 1:
            raise CommandError("pc_bad_receipt", 400)
        if pages > MAX_PDF_PAGES:
            raise CommandError("pc_receipt_pages", 400, MAX_PDF_PAGES)
        seen: set[tuple[int, int]] = set()
        todo: list[object] = [reader.trailer]
        while todo:
            obj = todo.pop()
            if isinstance(obj, IndirectObject):
                key = (obj.idnum, obj.generation)
                if key in seen:
                    continue
                seen.add(key)
                obj = obj.get_object()
            if isinstance(obj, DictionaryObject):  # also the dictionary of a stream
                for name, value in obj.items():
                    if name in _PDF_FORBIDDEN or value in ("/JavaScript", "/Launch"):
                        raise CommandError("pc_receipt_active", 400)
                    todo.append(value)
            elif isinstance(obj, ArrayObject):
                todo.extend(obj)
            if len(seen) > 100_000:
                raise CommandError("pc_bad_receipt", 400)
    except CommandError:
        raise
    except (PyPdfError, ValueError, KeyError, TypeError, AttributeError, RecursionError, OSError) as exc:
        raise CommandError("pc_bad_receipt", 400) from exc


def parse_receipt(value: str, name: str) -> Receipt:
    """A receipt as sent (data URL), checked and made ready once: a PDF as it is (`_check_pdf`), a picture made anew
    without metadata like the website's photos (Pillow)."""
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
        _check_pdf(raw)
        return Receipt(raw, "application/pdf", f"{stem}.pdf")
    try:
        pic = images.picture(raw)
    except CommandError as exc:
        if exc.code == "hp_heic":
            raise CommandError("pc_receipt_heic", 400) from exc
        if exc.code in ("hp_image_pixels", "hp_image_too_large"):
            raise CommandError("pc_receipt_pixels", 400) from exc
        raise CommandError("pc_bad_receipt", 400) from exc
    return Receipt(pic.data, pic.media_type, f"{stem}.jpg")


def store_receipt(ctx: Context, entry: PcEntry, receipt: Receipt) -> None:
    """Attach a receipt, stored encrypted (a voucher may name people). One there was (replaced on the day of booking)
    goes, and the history keeps its name."""
    s = ctx.session
    old = s.get(StoredFile, entry.receipt_file_id) if entry.receipt_file_id else None
    row = filestore.store().save(s, receipt.name, receipt.media_type, receipt.data, True, f"pc_entry:{entry.id}")
    entry.receipt_file_id = row.id
    if old is not None:
        record_change(ctx, entry, "receipt", old.name, receipt.name)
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
