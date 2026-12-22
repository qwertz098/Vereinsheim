"""Commands of the petty cash: entries (income, expenses, cash from and to the bank), transfers between boxes,
reversals, cash counts and receipts. Keepers book in their own boxes; the board and the treasurer in all."""

from typing import Annotated, Literal

from pydantic import Field, StringConstraints, model_validator
from sqlalchemy import select

from .. import filestore
from ..commands import CommandError, Context, FileResult, NotFound, command
from ..dates import today
from ..i18n import message
from ..members import Day
from ..models import StoredFile
from ..schemas import ById, In, Line, Out
from . import core
from .boxes import BoxOut, CountOut, box_out, count_out
from .models import PcBox, PcCategory, PcCount, PcEntry, PcEntryChange

HIGHEST_AMOUNT = 100_000_000  # minor units; up to a million in one entry
Amount = Annotated[int, Field(ge=1, le=HIGHEST_AMOUNT)]
Text = Annotated[Line, StringConstraints(min_length=1)]
DataUrl = Annotated[str, StringConstraints(max_length=core.MAX_RECEIPT * 4 // 3 + 200)]
Direction = Literal["in", "out"]
Kind = Literal["booking", "bank", "transfer", "difference", "reversal"]


class ReceiptOut(Out):
    name: str
    media_type: str
    size: int


class EntryOut(Out):
    id: int
    box_id: int
    number: int
    label: str  # the number as the club shows it (its format on the day it was given), on the voucher too
    day: str
    direction: Direction
    amount: int
    kind: Kind
    text: str
    category_id: int | None
    category: str
    receipt: ReceiptOut | None
    reverses_number: int | None  # this entry reverses that one
    reversed_by_number: int | None  # this entry was reversed by that one
    reverses_label: str  # the same two as shown, "" without
    reversed_by_label: str
    peer_box: str  # a transfer: the other box
    created_by: str
    created_at: str
    fixed: str  # why text, category and receipt can no longer change: closed, counted, reversed, locked; "" if they can
    editable_until: str  # set at booking: text and category change until then (and only while `fixed` is "")
    receipt_replaceable: bool  # a receipt there is can still be replaced (the day of booking, while not fixed)
    can_reverse: bool  # the caller may reverse it (not a reversal or a count's difference, not reversed, boxes open
    # and, for a transfer, the other box is one the caller sees too)
    changes: int  # how often text, category or receipt were changed (kept in the history)
    balance: int  # the balance after this entry (book order: day, then number)


class EntryList(Out):
    box: BoxOut
    year: int | None
    month: int | None
    opening: int  # balance before the first day of the period
    income: int
    expense: int
    closing: int
    items: list[EntryOut]
    counts: list[CountOut]


def entries_out(ctx: Context, box: PcBox, start: str | None = None, end: str | None = None
                ) -> tuple[int, list[EntryOut]]:
    """The entries of a box between two days with their running balance, and the balance before `start`."""
    s = ctx.session
    book = core.ordered(s, box.id)
    state = core.book_state(s, box)
    numbers = {e.id: e.number for e in book}
    labels = {e.id: e.label for e in book}
    reversed_by = {e.reverses_id: e for e in book if e.reverses_id is not None}
    categories = {c.id: c.name for c in s.scalars(select(PcCategory))}
    peers = {e.peer_id for e in book if e.peer_id is not None}
    peer_box = {e.id: e.box_id for e in s.scalars(select(PcEntry).where(PcEntry.id.in_(peers)))} if peers else {}
    boxes = {b.id: b for b in s.scalars(select(PcBox))}
    visible = core.own_box_ids(ctx)
    changes: dict[int, int] = {}
    for entry_id in s.scalars(select(PcEntryChange.entry_id).join(PcEntry, PcEntry.id == PcEntryChange.entry_id)
                              .where(PcEntry.box_id == box.id)):
        changes[entry_id] = changes.get(entry_id, 0) + 1
    files = {f.id: f for f in s.scalars(select(StoredFile).where(
        StoredFile.id.in_([e.receipt_file_id for e in book if e.receipt_file_id])))}
    running = box.opening_balance
    opening = box.opening_balance
    out: list[EntryOut] = []
    for e in book:
        running += e.signed
        if start is not None and e.day < start:
            opening = running
            continue
        if end is not None and e.day > end:
            break
        f = files.get(e.receipt_file_id) if e.receipt_file_id else None
        fixed = core.fixed_reason(e, state)
        peer = boxes.get(peer_box.get(e.peer_id, 0)) if e.peer_id else None
        can_reverse = (e.kind not in ("reversal", "difference") and e.id not in reversed_by and box.closed_on is None
                       and (e.peer_id is None or (peer is not None and peer.closed_on is None
                                                  and (visible is None or peer.id in visible))))
        out.append(EntryOut(
            id=e.id, box_id=e.box_id, number=e.number, label=e.label, day=e.day, direction=e.direction,
            amount=e.amount, kind=e.kind, text=e.text, category_id=e.category_id,
            category=categories.get(e.category_id, "") if e.category_id else "",
            receipt=ReceiptOut(name=f.name, media_type=f.media_type, size=f.size) if f else None,
            reverses_number=numbers.get(e.reverses_id) if e.reverses_id else None,
            reversed_by_number=reversed_by[e.id].number if e.id in reversed_by else None,
            reverses_label=labels.get(e.reverses_id, "") if e.reverses_id else "",
            reversed_by_label=reversed_by[e.id].label if e.id in reversed_by else "",
            peer_box=peer.name if peer else "", created_by=e.created_by, created_at=e.created_at, fixed=fixed,
            editable_until=e.editable_until, receipt_replaceable=not fixed and core.booked_today(e),
            can_reverse=can_reverse, changes=changes.get(e.id, 0), balance=running))
    return opening, out


class EntryListIn(In):
    id: int
    year: int | None = Field(default=None, ge=1900, le=2100)
    month: int | None = Field(default=None, ge=1, le=12)  # needs `year`

    @model_validator(mode="after")
    def _month_needs_year(self) -> "EntryListIn":
        if self.month is not None and self.year is None:
            self.month = None
        return self


@command("pettycash_entries", "The cash book of a box: its entries of a year or a month (or all) in book order with "
         "the running balance, the balances before and after, income, expenses and the cash counts.",
         input=EntryListIn, output=EntryList, method="GET", path="/pettycash/boxes/{id}/entries", tag="pettycash")
def pettycash_entries(ctx: Context, p: EntryListIn) -> EntryList:
    core.require(ctx)
    box = core.box_for(ctx, p.id)
    start, end = core.period(p.year, p.month)
    opening, items = entries_out(ctx, box, start, end)
    counts = [count_out(c) for c in ctx.session.scalars(
        select(PcCount).where(PcCount.box_id == box.id).order_by(PcCount.id))
        if (start is None or c.day >= start) and (end is None or c.day <= end)]
    income = sum(e.amount for e in items if e.direction == "in")
    expense = sum(e.amount for e in items if e.direction == "out")
    return EntryList(box=box_out(ctx, box), year=p.year, month=p.month if p.year else None, opening=opening,
                     income=income, expense=expense, closing=opening + income - expense, items=items, counts=counts)


def _one(ctx: Context, e: PcEntry) -> EntryOut:
    box = ctx.session.get(PcBox, e.box_id)
    if box is None:
        raise NotFound()
    _, items = entries_out(ctx, box, e.day, e.day)
    return next(i for i in items if i.id == e.id)


def _check_category(ctx: Context, category_id: int | None, direction: str, new: bool) -> None:
    if category_id is None:
        return
    c = ctx.session.get(PcCategory, category_id)
    if c is None:
        raise CommandError("pc_unknown_category", 404, category_id)
    if new and not c.active:
        raise CommandError("pc_category_off", 409, c.name)
    if c.kind != "both" and (c.kind == "income") != (direction == "in"):
        raise CommandError("pc_category_kind", 409, c.name)


class EntryCreate(In):
    box_id: int
    day: Day | None = None  # left out: today
    direction: Direction
    amount: Amount
    text: Text
    kind: Literal["booking", "bank"] = "booking"  # bank: cash taken from (in) or paid into (out) the bank account
    category_id: int | None = None
    receipt: DataUrl | None = None  # a photo or PDF as data URL
    receipt_name: Annotated[str, StringConstraints(max_length=200)] = ""


@command("pettycash_entry_create", "Book income or an expense in a cash box (or cash taken from or paid into the bank "
         "account), with a receipt as photo or PDF. Refused when the balance would go below zero (unless the box "
         "allows it), for a day in the future, before the box's opening day or before its last cash count.",
         input=EntryCreate, output=EntryOut, method="POST", path="/pettycash/entries", tag="pettycash")
def pettycash_entry_create(ctx: Context, p: EntryCreate) -> EntryOut:
    core.require(ctx)
    s = ctx.session
    box = core.box_for(ctx, p.box_id, open_only=True)
    day = p.day or today()
    core.check_day(s, box, day)
    category_id = p.category_id if p.kind == "booking" else None
    _check_category(ctx, category_id, p.direction, new=True)
    receipt = core.parse_receipt(p.receipt, p.receipt_name) if p.receipt else None  # refused before anything is booked
    e = core.add_entry(ctx, box, day=day, direction=p.direction, amount=p.amount, kind=p.kind, text=p.text,
                       category_id=category_id)
    core.check_not_negative(s, box)
    if receipt is not None:
        core.store_receipt(ctx, e, receipt)
    return _one(ctx, e)


class EntryUpdate(In):
    id: int
    text: Text | None = None
    category_id: int | None = None  # null: no category
    receipt: DataUrl | None = None  # a receipt for an entry without one, or a new one on the day of booking
    receipt_name: Annotated[str, StringConstraints(max_length=200)] = ""


def _category_name(ctx: Context, category_id: int | None) -> str:
    c = ctx.session.get(PcCategory, category_id) if category_id else None
    return c.name if c else ""


@command("pettycash_entry_update", "Change the text or category of an entry, or add its receipt: text and category "
         "until the end of the lock days that held when it was booked, and until a cash count or a reversal; a "
         "missing receipt can always be added, one there is replaced only on the day of booking and never removed. "
         "Every change is kept in the entry's history. Day, amount and direction never change, and no entry is "
         "deleted: book a reversal (and the right entry) instead.",
         input=EntryUpdate, output=EntryOut, method="PATCH", path="/pettycash/entries/{id}", tag="pettycash")
def pettycash_entry_update(ctx: Context, p: EntryUpdate) -> EntryOut:
    core.require(ctx)
    e, box = core.entry_for(ctx, p.id)
    reason = core.fixed_reason(e, core.book_state(ctx.session, box))
    given = p.model_fields_set - {"id", "receipt_name"}
    if "receipt" in given and not p.receipt:
        raise CommandError("pc_receipt_kept", 409)  # a receipt is never taken off an entry
    late_receipt = given == {"receipt"} and e.receipt_file_id is None
    if reason and not (late_receipt and reason != "closed"):
        raise CommandError("pc_entry_fixed", 409, message(f"pc_fixed_{reason}", ctx.lang))
    if p.receipt and e.receipt_file_id is not None and not core.booked_today(e):
        raise CommandError("pc_receipt_kept", 409)
    receipt = core.parse_receipt(p.receipt, p.receipt_name) if p.receipt else None
    if p.text is not None:
        core.record_change(ctx, e, "text", e.text, p.text)
        e.text = p.text
    if "category_id" in given:
        if e.kind != "booking" and p.category_id is not None:
            raise CommandError("pc_category_kind", 409, "")
        if p.category_id != e.category_id:
            _check_category(ctx, p.category_id, e.direction, new=True)
            core.record_change(ctx, e, "category", _category_name(ctx, e.category_id),
                               _category_name(ctx, p.category_id))
        e.category_id = p.category_id
    if receipt is not None:
        core.store_receipt(ctx, e, receipt)
    return _one(ctx, e)


class ReverseIn(In):
    id: int
    day: Day | None = None  # left out: today
    reason: Line = ""


class EntriesOut(Out):
    items: list[EntryOut]


@command("pettycash_entry_reverse", "Correct an entry by a reversal entry: the same amount the other way, on a day not "
         "before the entry (today if left out). A transfer is reversed in both boxes (only by someone who sees both); "
         "a cash count's difference is not reversed: count again.", input=ReverseIn,
         output=EntriesOut, method="POST", path="/pettycash/entries/{id}/reverse", tag="pettycash")
def pettycash_entry_reverse(ctx: Context, p: ReverseIn) -> EntriesOut:
    core.require(ctx)
    s = ctx.session
    e, box = core.entry_for(ctx, p.id)
    if e.kind == "difference":
        raise CommandError("pc_reverse_difference", 409)  # a wrong count is corrected by counting again
    legs = [(e, box)]
    if e.peer_id is not None and (peer := s.get(PcEntry, e.peer_id)) is not None:
        try:
            legs.append((peer, core.box_for(ctx, peer.box_id)))
        except NotFound:
            raise CommandError("pc_reverse_other_box", 409) from None  # the other leg is in a box of others
    day = p.day or today()
    made = []
    for leg, leg_box in legs:
        if leg.kind == "reversal":
            raise CommandError("pc_reverse_reversal", 409)
        if s.scalar(select(PcEntry.id).where(PcEntry.reverses_id == leg.id)) is not None:
            raise CommandError("pc_already_reversed", 409, leg.number)
        if leg_box.closed_on is not None:
            raise CommandError("pc_box_closed", 409, leg_box.name)
        if day.isoformat() < leg.day:
            raise CommandError("pc_reverse_before", 409, leg.day)
        core.check_day(s, leg_box, day)
        text = message("pc_text_reversal", ctx.lang, leg.number, leg.text)
        if p.reason:
            text = f"{text} – {p.reason}"
        made.append(core.add_entry(ctx, leg_box, day=day, direction="out" if leg.direction == "in" else "in",
                                   amount=leg.amount, kind="reversal", text=text[:400], category_id=leg.category_id,
                                   reverses_id=leg.id, editable=False))
    if len(made) == 2:
        made[0].peer_id, made[1].peer_id = made[1].id, made[0].id
    for _, leg_box in legs:
        core.check_not_negative(s, leg_box)
    ctx.audit_target = str(e.id)
    return EntriesOut(items=[_one(ctx, m) for m in made])


class TransferIn(In):
    from_box_id: int
    to_box_id: int
    day: Day | None = None  # left out: today
    amount: Amount
    text: Line = ""


@command("pettycash_transfer", "Move cash from one box to another: an expense in the one and income in the other, "
         "linked to each other. The caller must see both boxes.", input=TransferIn, output=EntriesOut, method="POST",
         path="/pettycash/transfers", tag="pettycash")
def pettycash_transfer(ctx: Context, p: TransferIn) -> EntriesOut:
    core.require(ctx)
    s = ctx.session
    if p.from_box_id == p.to_box_id:
        raise CommandError("pc_transfer_same", 422)
    source = core.box_for(ctx, p.from_box_id, open_only=True)
    target = core.box_for(ctx, p.to_box_id, open_only=True)
    day = p.day or today()
    core.check_day(s, source, day)
    core.check_day(s, target, day)
    out_text = message("pc_text_transfer_to", ctx.lang, target.name) + (f": {p.text}" if p.text else "")
    in_text = message("pc_text_transfer_from", ctx.lang, source.name) + (f": {p.text}" if p.text else "")
    leg_out = core.add_entry(ctx, source, day=day, direction="out", amount=p.amount, kind="transfer", text=out_text)
    leg_in = core.add_entry(ctx, target, day=day, direction="in", amount=p.amount, kind="transfer", text=in_text)
    leg_out.peer_id, leg_in.peer_id = leg_in.id, leg_out.id
    core.check_not_negative(s, source)
    ctx.audit_target = f"{source.id}>{target.id}"
    return EntriesOut(items=[_one(ctx, leg_out), _one(ctx, leg_in)])


class CountIn(In):
    id: int  # the box
    day: Day | None = None  # left out: today
    counted: Annotated[int, Field(ge=0, le=1_000_000_000)]
    counted_by: Line = ""
    note: Annotated[Line, StringConstraints(max_length=500)] = ""


class CountResult(Out):
    count: CountOut
    difference_entry: EntryOut | None


@command("pettycash_count", "Record a cash count (Kassensturz): what is in the box. A difference to the book is "
         "booked as an entry of its own; every entry up to the count is fixed from then on. The day is not before "
         "the box's last entry.", input=CountIn, output=CountResult, method="POST",
         path="/pettycash/boxes/{id}/count", tag="pettycash")
def pettycash_count(ctx: Context, p: CountIn) -> CountResult:
    core.require(ctx)
    s = ctx.session
    box = core.box_for(ctx, p.id, open_only=True)
    day = p.day or today()
    core.check_day(s, box, day)
    latest = s.scalar(select(PcEntry.day).where(PcEntry.box_id == box.id).order_by(PcEntry.day.desc()).limit(1))
    if latest is not None and day.isoformat() < latest:
        raise CommandError("pc_count_before_entry", 409, latest)
    book = core.balance(s, box)
    difference = p.counted - book
    entry = None
    if difference:
        text = message("pc_text_difference", ctx.lang, core.amount(s, p.counted, ctx.lang),
                       core.amount(s, book, ctx.lang))
        entry = core.add_entry(ctx, box, day=day, direction="in" if difference > 0 else "out",
                               amount=abs(difference), kind="difference", text=text, editable=False)
    count = PcCount(box_id=box.id, day=day.isoformat(), counted=p.counted, book=book, difference=difference,
                    entry_id=entry.id if entry else None, upto_number=box.next_number - 1, counted_by=p.counted_by,
                    note=p.note, created_by=core.actor_name(ctx))
    s.add(count)
    s.flush()
    return CountResult(count=count_out(count), difference_entry=_one(ctx, entry) if entry else None)


@command("pettycash_receipt", "The receipt of an entry (photo as JPEG or PDF), as a download. Every download is "
         "written to the audit log.", input=ById, output=None, method="GET", path="/pettycash/entries/{id}/receipt",
         tag="pettycash", audit=True)
def pettycash_receipt(ctx: Context, p: ById) -> FileResult:
    core.require(ctx)
    e, box = core.entry_for(ctx, p.id)
    f = ctx.session.get(StoredFile, e.receipt_file_id) if e.receipt_file_id else None
    if f is None:
        raise NotFound()
    name = f"{box.name}-{e.number}-{f.name}"
    return FileResult(b"", f.media_type, f.sha256[:32], filename=name, load=lambda: filestore.read(f))



@command("pettycash_entry_voucher", "A voucher of an entry as PDF with the club's letterhead (cash receipt for income, "
         "payment voucher for an expense; numbered by the club's format, with lines to sign), e.g. where the shop "
         "gave no receipt. Every download is written to the audit log.", input=ById, output=None, method="GET",
         path="/pettycash/entries/{id}/voucher", tag="pettycash", audit=True)
def pettycash_entry_voucher(ctx: Context, p: ById) -> FileResult:
    from .. import letterhead, money, pdfs
    from .. import settings as club_settings
    from ..dates import shown

    core.require(ctx)
    s, lang = ctx.session, ctx.lang
    e, box = core.entry_for(ctx, p.id)
    number = e.label
    title = message("voucher_title_in" if e.direction == "in" else "voucher_title_out", lang, number)
    if s.scalar(select(PcEntry.id).where(PcEntry.reverses_id == e.id)) is not None:
        title += f" – {message('voucher_reversed', lang)}"
    doc = letterhead.document(s, lang, title, transliteration_note=message("doc_transliterated", lang))
    category = s.get(PcCategory, e.category_id) if e.category_id else None
    amount = money.format_amount(e.amount, club_settings.currency(s), lang)
    rows: list[pdfs.Row] = [
        (message("voucher_box", lang), box.name), (message("voucher_entry", lang), e.label),
        (message("voucher_day", lang), shown(e.day, lang)),
        (message("voucher_kind", lang), message("voucher_kind_in" if e.direction == "in" else "voucher_kind_out",
                                                lang)),
        (message("voucher_amount", lang), amount)]
    if category is not None:
        rows.append((message("voucher_category", lang), category.name))
    rows += [(message("voucher_text", lang), e.text or "–"), (message("voucher_booked_by", lang), e.created_by or "–"),
             (message("voucher_receipt", lang),
              message("voucher_receipt_yes" if e.receipt_file_id else "voucher_receipt_no", lang))]
    doc.sections.append(pdfs.Section(title, rows))
    line = "\n\n\n______________________________"
    doc.sections.append(pdfs.Section(message("voucher_signatures", lang), [
        (message("voucher_sign_in" if e.direction == "in" else "voucher_sign_out", lang), line),
        (message("voucher_sign_keeper", lang), line)], keep_together=True))
    data = pdfs.render(doc).data
    return FileResult(data, "application/pdf", "", filename=f"{message('voucher_file', lang)}-{number}.pdf")
