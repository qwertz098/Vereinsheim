"""The inventory: items (single pieces with a number, or stock such as balls with a quantity), lending to members or
groups with a due day and the return, damage and loss notes, reminders for items overdue (e-mail through the message
job, `messages.MAIL_BUILDERS`), and the list as Excel/CSV or PDF (made in the background, fetched once, like the
competitions' files).

Available pieces = quantity − pieces lent and not back; a lost or retired single item has none. A loss of stock
lowers its quantity (a note says when and why); pieces missing on return are such a loss. Lendings go only to
members of today who are not archived; a deleted member's lendings stay without the name ("(deleted person)")."""

import json
from collections.abc import Iterator
from datetime import UTC, date, datetime, timedelta
from typing import Annotated, Literal

from pydantic import BaseModel, Field, StringConstraints
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .. import db, filestore, letterhead, messages, modules, money, pdfs, sheets, worker
from .. import settings as club_settings
from ..archive import check_not_archived
from ..commands import CommandError, Context, FileResult, NotFound, audit, command
from ..dates import shown, today
from ..db import fold
from ..i18n import LANGUAGES, message
from ..members import member_current
from ..models import Department, Job, Member, Message, MessageRecipient, SportGroup, StoredFile
from ..schemas import ById, In, Line, Ok, Out
from . import core
from .admin import TAG, Text, member_names
from .models import FacDownload, FacItem, FacItemNote, FacKey, FacLending

Condition = Literal["new", "good", "worn", "damaged", "lost", "retired"]
GONE = ("lost", "retired")


def deleted(lang: str) -> str:
    return message("fac_deleted_person", lang)


def lent_out(s: Session, item_ids: list[int]) -> dict[int, int]:
    """Item id -> pieces lent and not back."""
    if not item_ids:
        return {}
    return dict(s.execute(select(FacLending.item_id, func.sum(FacLending.quantity)).where(
        FacLending.item_id.in_(item_ids), FacLending.returned_on.is_(None)).group_by(FacLending.item_id))
        .all())


def available(item: FacItem, lent: int) -> int:
    return 0 if item.condition in GONE else max(0, item.quantity - lent)


# --- items -----------------------------------------------------------------------------------------------------------

class ItemOut(Out):
    id: int
    name: str
    category: str
    number: str
    facility_id: int | None
    facility_name: str
    location: str
    department_id: int | None
    department_name: str
    value: int | None
    purchase_date: date | None
    condition: str
    stock: bool
    quantity: int
    lent: int
    available: int
    overdue: int  # lendings past their due day
    note: str


class Items(Out):
    items: list[ItemOut]
    currency: str


def item_outs(s: Session, items: list[FacItem]) -> list[ItemOut]:
    rows = core.facilities(s)
    deps = dict(s.execute(select(Department.id, Department.name)).all())
    lent = lent_out(s, [i.id for i in items])
    late = dict(s.execute(select(FacLending.item_id, func.count()).where(
        FacLending.returned_on.is_(None), FacLending.due_on < today().isoformat()).group_by(FacLending.item_id))
        .all())
    return [ItemOut(id=i.id, name=i.name, category=i.category, number=i.number, facility_id=i.facility_id,
                    facility_name=core.full_name(i.facility_id, rows) if i.facility_id else "", location=i.location,
                    department_id=i.department_id, department_name=deps.get(i.department_id or 0, ""), value=i.value,
                    purchase_date=date.fromisoformat(i.purchase_date) if i.purchase_date else None,
                    condition=i.condition, stock=i.stock, quantity=i.quantity, lent=lent.get(i.id, 0),
                    available=available(i, lent.get(i.id, 0)), overdue=late.get(i.id, 0), note=i.note)
            for i in items]


class ItemQuery(In):
    q: Annotated[str, StringConstraints(max_length=100)] = ""
    category: Annotated[str, StringConstraints(max_length=80)] = ""
    facility_id: int | None = None
    department_id: int | None = None
    retired: bool = False  # also lost and retired items


def find_items(s: Session, p: ItemQuery) -> list[FacItem]:
    q = select(FacItem)
    if not p.retired:
        q = q.where(FacItem.condition.not_in(GONE))
    if p.category:
        q = q.where(func.vh_fold(FacItem.category) == fold(p.category))
    if p.facility_id is not None:
        q = q.where(FacItem.facility_id == p.facility_id)
    if p.department_id is not None:
        q = q.where(FacItem.department_id == p.department_id)
    items = list(s.scalars(q.order_by(FacItem.category.collate("vh_fold"), FacItem.name.collate("vh_fold"),
                                      FacItem.number, FacItem.id)))
    words = [fold(w) for w in p.q.split()]
    if words:
        items = [i for i in items if all(w in fold(f"{i.name} {i.number} {i.category} {i.location}") for w in words)]
    return items


@command("facility_items", "The inventory: items and stock with what is lent and available (lost and retired ones "
         "only when asked).", input=ItemQuery, output=Items, method="GET", path="/facilities/items", tag=TAG)
def facility_items(ctx: Context, p: ItemQuery) -> Items:
    s = core.require(ctx)
    return Items(items=item_outs(s, find_items(s, p)), currency=club_settings.currency(s))


class ItemIn(In):
    id: int | None = None
    name: Annotated[str, StringConstraints(min_length=1, max_length=200)]
    category: Annotated[str, StringConstraints(max_length=80)] = ""
    number: Annotated[str, StringConstraints(max_length=40)] = ""
    facility_id: int | None = None
    location: Line = ""
    department_id: int | None = None
    value: int | None = Field(default=None, ge=0)  # core.check_amount
    purchase_date: date | None = None
    condition: Condition = "good"
    stock: bool = False
    quantity: int = Field(default=1, ge=0, le=1_000_000)
    note: Text = ""


@command("facility_item_save", "Add an item (a single piece with its number, or stock with a quantity) or change one. "
         "The quantity of stock cannot go below what is lent.", input=ItemIn, output=ItemOut, method="POST",
         path="/facilities/items", tag=TAG)
def facility_item_save(ctx: Context, p: ItemIn) -> ItemOut:
    s = core.require(ctx)
    if p.facility_id is not None:
        core.facility_or_404(s, p.facility_id)
    if p.department_id is not None and s.get(Department, p.department_id) is None:
        raise CommandError("fac_unknown_department", 400)
    quantity = p.quantity if p.stock else 1
    if p.number:
        twin = s.scalar(select(FacItem.id).where(func.vh_fold(FacItem.number) == fold(p.number),
                                                 FacItem.id != (p.id or 0)))
        if twin is not None:
            raise CommandError("fac_number_taken", 409, p.number)
    if p.id is None:
        core.check_amount(p.value)
        item = FacItem(name=p.name)
        s.add(item)
    else:
        found = s.get(FacItem, p.id)
        if found is None:
            raise NotFound()
        item = found
        core.check_amount(p.value, item.value)
        lent = lent_out(s, [item.id]).get(item.id, 0)
        if quantity < lent or (lent and p.condition in GONE):
            raise CommandError("fac_still_lent", 409, lent)
    item.name, item.category, item.number, item.facility_id = p.name, p.category, p.number, p.facility_id
    item.location, item.department_id, item.value = p.location, p.department_id, p.value
    item.purchase_date = p.purchase_date.isoformat() if p.purchase_date else None
    item.condition, item.stock, item.quantity, item.note = p.condition, p.stock, quantity, p.note
    s.flush()
    return item_outs(s, [item])[0]


@command("facility_item_delete", "Delete an item with its lendings and notes (only when nothing is lent; usually set "
         "it to retired instead, so its history stays).", input=ById, output=Ok, method="DELETE",
         path="/facilities/items/{id}", tag=TAG)
def facility_item_delete(ctx: Context, p: ById) -> Ok:
    s = core.require(ctx)
    item = s.get(FacItem, p.id)
    if item is None:
        raise NotFound()
    if lent := lent_out(s, [item.id]).get(item.id, 0):
        raise CommandError("fac_still_lent", 409, lent)
    s.delete(item)
    return Ok()


# --- lendings --------------------------------------------------------------------------------------------------------

class LendingOut(Out):
    id: int
    item_id: int
    item_name: str
    item_number: str
    quantity: int
    member_id: int | None
    group_id: int | None
    borrower: str  # the member's or group's name, or "(deleted person)"
    lent_on: date
    due_on: date | None
    returned_on: date | None
    missing: int
    overdue: bool
    reminders: int
    reminded_on: str | None
    note: str


class Lendings(Out):
    items: list[LendingOut]


def lending_outs(s: Session, rows: list[FacLending], lang: str) -> list[LendingOut]:
    items = {i.id: i for i in s.scalars(select(FacItem).where(FacItem.id.in_({r.item_id for r in rows})))}
    names = member_names(s, {r.member_id or 0 for r in rows})
    groups = core.group_names(s)
    day = today().isoformat()
    out = []
    for r in rows:
        if r.member_id:
            who = names.get(r.member_id, "")
        elif r.group_id:
            who = groups.get(r.group_id, "")
        else:
            who = deleted(lang) if r.forgotten else ""
        item = items.get(r.item_id)
        out.append(LendingOut(id=r.id, item_id=r.item_id, item_name=item.name if item else "",
                              item_number=item.number if item else "", quantity=r.quantity, member_id=r.member_id,
                              group_id=r.group_id, borrower=who, lent_on=date.fromisoformat(r.lent_on),
                              due_on=date.fromisoformat(r.due_on) if r.due_on else None,
                              returned_on=date.fromisoformat(r.returned_on) if r.returned_on else None,
                              missing=r.missing,
                              overdue=r.returned_on is None and r.due_on is not None and r.due_on < day,
                              reminders=r.reminders, reminded_on=r.reminded_on, note=r.note))
    return out


class LendingQuery(In):
    state: Literal["open", "overdue", "all"] = "open"
    item_id: int | None = None
    member_id: int | None = None


@command("facility_lendings", "Lendings: open ones (default), overdue ones or all, of an item or a member.",
         input=LendingQuery, output=Lendings, method="GET", path="/facilities/lendings", tag=TAG)
def facility_lendings(ctx: Context, p: LendingQuery) -> Lendings:
    s = core.require(ctx)
    q = select(FacLending)
    if p.state != "all":
        q = q.where(FacLending.returned_on.is_(None))
    if p.state == "overdue":
        q = q.where(FacLending.due_on < today().isoformat())
    if p.item_id is not None:
        q = q.where(FacLending.item_id == p.item_id)
    if p.member_id is not None:
        q = q.where(FacLending.member_id == p.member_id)
    rows = list(s.scalars(q.order_by(FacLending.returned_on.is_not(None), FacLending.due_on, FacLending.lent_on.desc(),
                                     FacLending.id.desc()).limit(2000)))
    return Lendings(items=lending_outs(s, rows, ctx.lang))


class LendIn(In):
    item_id: int
    quantity: int = Field(default=1, ge=1, le=1_000_000)
    member_id: int | None = None
    group_id: int | None = None
    lent_on: date | None = None  # None: today
    due_on: date | None = None  # None: after the settings' lending days
    note: Text = ""


@command("facility_lend", "Lend pieces of an item to a member of today (not archived) or a group, due back on a day "
         "(the settings' lending days by default).", input=LendIn, output=LendingOut, method="POST",
         path="/facilities/lendings", tag=TAG)
def facility_lend(ctx: Context, p: LendIn) -> LendingOut:
    s = core.require(ctx)
    item = s.get(FacItem, p.item_id)
    if item is None:
        raise NotFound()
    if (p.member_id is None) == (p.group_id is None):
        raise CommandError("fac_one_borrower", 400)
    day = p.lent_on or today()
    core.check_not_future(day)
    if p.member_id is not None:
        m = s.get(Member, p.member_id)
        if m is None:
            raise CommandError("fac_unknown_member", 400)
        check_not_archived(m)
        if s.scalar(select(Member.id).where(Member.id == m.id, member_current(day.isoformat()))) is None:
            raise CommandError("fac_not_a_member", 400)
    elif s.get(SportGroup, p.group_id) is None:
        raise CommandError("fac_unknown_group", 400)
    free = available(item, lent_out(s, [item.id]).get(item.id, 0))
    if p.quantity > free:
        raise CommandError("fac_not_available", 409, free)
    due = p.due_on or day + timedelta(days=core.load_settings(s).lending_days)
    if due < day:
        raise CommandError("fac_before_handout", 400)
    row = FacLending(item_id=item.id, quantity=p.quantity, member_id=p.member_id, group_id=p.group_id,
                     lent_on=day.isoformat(), due_on=due.isoformat(), lent_by=ctx.actor, note=p.note)
    s.add(row)
    s.flush()
    return lending_outs(s, [row], ctx.lang)[0]


class ReturnIn(In):
    id: int
    returned_on: date | None = None  # None: today
    missing: int = Field(default=0, ge=0)  # pieces not given back (a loss)
    damage: Text = ""  # a damage noticed on return (a note on the item)
    note: Text = ""


@command("facility_return", "Take a lending back: pieces missing become a loss of the item, a damage a note (and a "
         "single item damaged).", input=ReturnIn, output=LendingOut, method="POST",
         path="/facilities/lendings/{id}/return", tag=TAG)
def facility_return(ctx: Context, p: ReturnIn) -> LendingOut:
    s = core.require(ctx)
    row = s.get(FacLending, p.id)
    if row is None:
        raise NotFound()
    if row.returned_on is not None:
        raise CommandError("fac_already_returned", 409)
    day = p.returned_on or today()
    core.check_not_future(day)
    if day.isoformat() < row.lent_on:
        raise CommandError("fac_before_handout", 400)
    if p.missing > row.quantity:
        raise CommandError("fac_too_many_missing", 400, row.quantity)
    item = s.get(FacItem, row.item_id)
    assert item is not None  # noqa: S101 - the lending's item (CASCADE)
    row.returned_on, row.returned_by, row.missing = day.isoformat(), ctx.actor, p.missing
    if p.note:
        row.note = f"{row.note}\n{p.note}".strip()
    if p.missing:
        _loss(s, item, p.missing, day, message("fac_missing_on_return", ctx.lang), ctx.actor, row.id)
    if p.damage:
        s.add(FacItemNote(item_id=item.id, lending_id=row.id, kind="damage", day=day.isoformat(), text=p.damage,
                          created_by=ctx.actor))
        if not item.stock and item.condition not in GONE:
            item.condition = "damaged"
    s.flush()
    return lending_outs(s, [row], ctx.lang)[0]


def _loss(s: Session, item: FacItem, pieces: int, day: date, text: str, actor: str, lending_id: int | None) -> None:
    s.add(FacItemNote(item_id=item.id, lending_id=lending_id, kind="loss", quantity=pieces, day=day.isoformat(),
                      text=text, created_by=actor))
    if item.stock:
        item.quantity = max(0, item.quantity - pieces)
    else:
        item.condition = "lost"


@command("facility_lending_delete", "Remove a lending entered by mistake (only one still open).", input=ById,
         output=Ok, method="DELETE", path="/facilities/lendings/{id}", tag=TAG)
def facility_lending_delete(ctx: Context, p: ById) -> Ok:
    s = core.require(ctx)
    row = s.get(FacLending, p.id)
    if row is None:
        raise NotFound()
    if row.returned_on is not None:
        raise CommandError("fac_already_returned", 409)
    s.delete(row)
    return Ok()


# --- notes -----------------------------------------------------------------------------------------------------------

class NoteOut(Out):
    id: int
    kind: str
    quantity: int
    day: date
    text: str
    lending_id: int | None


class ItemDetail(Out):
    item: ItemOut
    lendings: list[LendingOut]
    notes: list[NoteOut]
    currency: str


@command("facility_item", "One item with its lendings and notes (damage, loss, repair).", input=ById,
         output=ItemDetail, method="GET", path="/facilities/items/{id}", tag=TAG)
def facility_item(ctx: Context, p: ById) -> ItemDetail:
    s = core.require(ctx)
    item = s.get(FacItem, p.id)
    if item is None:
        raise NotFound()
    lendings = list(s.scalars(select(FacLending).where(FacLending.item_id == item.id)
                              .order_by(FacLending.lent_on.desc(), FacLending.id.desc()).limit(500)))
    notes = s.scalars(select(FacItemNote).where(FacItemNote.item_id == item.id)
                      .order_by(FacItemNote.day.desc(), FacItemNote.id.desc()))
    return ItemDetail(item=item_outs(s, [item])[0], lendings=lending_outs(s, lendings, ctx.lang),
                      notes=[NoteOut(id=n.id, kind=n.kind, quantity=n.quantity, day=date.fromisoformat(n.day),
                                     text=n.text, lending_id=n.lending_id) for n in notes],
                      currency=club_settings.currency(s))


class NoteIn(In):
    id: int  # the item
    kind: Literal["damage", "loss", "repair", "note"]
    quantity: int = Field(default=0, ge=0, le=1_000_000)  # pieces lost (stock)
    day: date | None = None
    text: Text = ""


@command("facility_item_note", "Note a damage, a loss (stock: pieces fewer; a single item: lost), a repair (a damaged "
         "single item is good again) or anything else about an item.", input=NoteIn, output=NoteOut, method="POST",
         path="/facilities/items/{id}/notes", tag=TAG)
def facility_item_note(ctx: Context, p: NoteIn) -> NoteOut:
    s = core.require(ctx)
    item = s.get(FacItem, p.id)
    if item is None:
        raise NotFound()
    day = p.day or today()
    core.check_not_future(day)
    if p.kind == "loss":
        pieces = p.quantity if item.stock else 1
        free = available(item, lent_out(s, [item.id]).get(item.id, 0))
        if pieces < 1 or pieces > free:
            raise CommandError("fac_not_available", 409, free)
        _loss(s, item, pieces, day, p.text, ctx.actor, None)
        s.flush()
        n = s.scalars(select(FacItemNote).where(FacItemNote.item_id == item.id).order_by(FacItemNote.id.desc())).first()
        assert n is not None  # noqa: S101 - just added
    else:
        n = FacItemNote(item_id=item.id, kind=p.kind, day=day.isoformat(), text=p.text, created_by=ctx.actor)
        s.add(n)
        if not item.stock and p.kind == "damage" and item.condition not in GONE:
            item.condition = "damaged"
        if not item.stock and p.kind == "repair" and item.condition == "damaged":
            item.condition = "good"
        s.flush()
    return NoteOut(id=n.id, kind=n.kind, quantity=n.quantity, day=date.fromisoformat(n.day), text=n.text,
                   lending_id=n.lending_id)


# --- reminders -------------------------------------------------------------------------------------------------------

def mail(s: Session, lending_id: int, lang: str, name: str) -> tuple[str, str, list[tuple[str, str, bytes]]]:
    """The reminder of one overdue lending in the recipient's language (messages.MAIL_BUILDERS)."""
    row = s.get(FacLending, lending_id)
    item = s.get(FacItem, row.item_id) if row else None
    if row is None or item is None:
        raise NotFound()
    lang = lang if lang in LANGUAGES else "en"
    look = club_settings.load(s, "look", club_settings.ClubLook)
    what = f"{row.quantity} × {item.name}" if item.stock else f"{item.name} {item.number}".strip()
    body = "\n".join([message("fac_mail_hello", lang, name), "",
                      message("fac_lending_mail_body", lang, what, shown(row.lent_on, lang),
                              shown(row.due_on or "", lang)), "", message("fac_mail_thanks", lang),
                      look.name])
    return message("fac_lending_mail_subject", lang, look.short_name or look.name, item.name), body, []


def withdrawn(s: Session, lending_id: int) -> str:
    row = s.get(FacLending, lending_id)
    return "" if row is not None and row.returned_on is None else "fac_returned_meanwhile"


messages.MAIL_BUILDERS["fac_lending"] = (mail, withdrawn)


class RemindIn(In):
    ids: list[int] | None = Field(default=None, max_length=2000)  # left out: every overdue lending of a member


class RemindOut(Out):
    message_id: int | None
    emails: int
    without_email: int  # members without an e-mail address (remind them in person)


def start_reminders(ctx: Context, refs: list[tuple[int, int, str]], subject: str,
                    log: str) -> tuple[RemindOut, set[int]]:
    """One e-mail per (member, row id, mail kind) through the message job ("duty": also to who opted out of
    information); members without an address are counted. With the row ids that got an e-mail."""
    s = ctx.session
    cfg = messages.sending_settings(s)
    if not modules.enabled(s).get("messages") or not messages.email_ready(cfg):
        raise CommandError("fac_need_messages", 409)
    m = Message(created_by=ctx.actor, audience_kind="members", channels="email",
                subject=subject, body=log, reply_to=cfg.reply_to, lang=ctx.lang, kind="duty", route="email")
    s.add(m)
    s.flush()
    without = 0
    written: set[int] = set()
    named: list[tuple[int | None, str]] = []
    archived = set(s.scalars(select(Member.id).where(Member.id.in_({r[0] for r in refs}),
                                                     Member.archived_on.is_not(None))))
    for member_id, ident, ref in refs:
        if member_id in archived:  # archived members get no messages (decisions 2026-12-21): in person
            without += 1
            continue
        people, _ = messages.resolve(s, messages.Audience(kind="members", ids=[member_id]), "email", "duty", ctx.lang)
        own = [x for x in people if x.email and x.contact_id is None]
        if not own:
            without += 1
            continue
        x = own[0]
        named.append((x.member_id, x.name))
        s.add(MessageRecipient(message_id=m.id, member_id=x.member_id, name=x.name, channel="email", address=x.email,
                               lang=x.lang, status="pending", people=json.dumps([x.key]), as_member=True,
                               mail_ref=f"{ref}:{ident}"))
        written.add(ident)
    if not written:
        s.delete(m)
        s.flush()
        return RemindOut(message_id=None, emails=0, without_email=without), written
    for column, value in messages.named(named).items():
        setattr(m, column, value)
    s.flush()
    messages.start_job(ctx, m)
    return RemindOut(message_id=m.id, emails=len(written), without_email=without), written


@command("facility_lendings_remind", "Remind members of items overdue by e-mail (in the background, kind \"duty\"), "
         "each lending its own e-mail; groups' lendings are reminded in person. Needs the module \"Messages\" with a "
         "mail server.", input=RemindIn, output=RemindOut, method="POST", path="/facilities/lendings/remind", tag=TAG)
def facility_lendings_remind(ctx: Context, p: RemindIn) -> RemindOut:
    s = core.require(ctx)
    q = select(FacLending).where(FacLending.returned_on.is_(None), FacLending.member_id.is_not(None),
                                 FacLending.due_on < today().isoformat())
    if p.ids is not None:
        q = q.where(FacLending.id.in_(p.ids))
    rows = list(s.scalars(q.order_by(FacLending.id)))
    if not rows:
        raise CommandError("fac_nothing_overdue", 409)
    out, written = start_reminders(ctx, [(r.member_id or 0, r.id, "fac_lending") for r in rows],
                                   message("fac_lending_subject_log", ctx.lang),
                                   message("fac_lending_log", ctx.lang, len(rows)))
    for r in rows:
        if r.id in written:  # the others are still to be reminded in person
            r.reminded_on, r.reminders = today().isoformat(), r.reminders + 1
    return out


# --- files -----------------------------------------------------------------------------------------------------------

class ExportIn(In):
    what: Literal["inventory", "keys"] = "inventory"
    format: Literal["xlsx", "csv", "pdf"] = "xlsx"
    encoding: sheets.Encoding = "utf-8"
    delimiter: sheets.Delimiter = ";"
    category: Annotated[str, StringConstraints(max_length=80)] = ""
    facility_id: int | None = None
    department_id: int | None = None
    retired: bool = False


JOB = "facilities_file"
KEEP_MINUTES = 60
worker.MODULE_OF[JOB] = "facilities"


@command("facility_export", "Make the inventory list or the list of keys and their holders as Excel, CSV or PDF (with "
         "the club's letterhead) in the background; follow the job, then fetch the file once within an hour "
         "(facility_download).", input=ExportIn, output=worker.JobOut, method="POST", path="/facilities/export",
         tag=TAG)
def facility_export(ctx: Context, p: ExportIn) -> BaseModel:
    s = core.require(ctx)
    row = FacDownload(actor=ctx.actor, lang=ctx.lang, params=json.dumps(p.model_dump()))
    s.add(row)
    s.flush()
    ctx.audit_target = str(row.id)
    return worker.job_out(worker.create(ctx, JOB, row.id, 1), ctx.lang)


def _expired(row: FacDownload) -> bool:
    return datetime.now(UTC) - datetime.fromisoformat(row.created_at) > timedelta(minutes=KEEP_MINUTES)


def _drop(s: Session, row: FacDownload) -> None:
    if row.file_id is not None and (stored := s.get(StoredFile, row.file_id)) is not None:
        filestore.delete(s, stored)
    s.delete(row)


@worker.housekeeping
def clean_downloads() -> None:
    limit = (datetime.now(UTC) - timedelta(minutes=KEEP_MINUTES)).replace(microsecond=0).isoformat()
    with db.session(write=True) as s:
        busy = select(Job.target_id).where(Job.kind == JOB, Job.finished_at.is_(None))
        for row in s.scalars(select(FacDownload).where(FacDownload.created_at < limit, FacDownload.id.not_in(busy))):
            _drop(s, row)


@command("facility_download", "Fetch a file of the halls made in the background once (only who asked for it); it is "
         "deleted then. Written to the audit log.", input=ById, output=None, method="GET",
         path="/facilities/downloads/{id}", tag=TAG, write=True, audit=False)
def facility_download(ctx: Context, p: ById) -> FileResult:
    s = core.require(ctx)
    row = s.get(FacDownload, p.id)
    if row is None or row.actor != ctx.actor:
        raise NotFound()
    if _expired(row):
        raise CommandError("fac_file_gone", 410)
    if row.file_id is None:
        running = s.scalar(select(Job.id).where(Job.kind == JOB, Job.target_id == row.id, Job.finished_at.is_(None)))
        raise CommandError("fac_file_not_ready", 409) if running else NotFound()
    stored = s.get(StoredFile, row.file_id)
    if stored is None:
        raise NotFound()
    content = filestore.read(stored)
    name, media, etag = stored.name, stored.media_type, stored.sha256[:16]
    _drop(s, row)
    audit(ctx, "facility_download", str(p.id))
    return FileResult(content, media, etag, filename=name, headers={"Cache-Control": "no-store"})


Made = tuple[bytes, str, str]


def _amount(value: int | None, currency: str, lang: str) -> str:
    return money.format_amount(value, currency, lang) if value is not None else ""


def table(s: Session, p: ExportIn, lang: str) -> tuple[str, list[str], list[list[object]], list[tuple[float, str]]]:
    """Title, head, rows and PDF columns (mm, align) of the list asked for."""
    from reportlab.lib.units import mm

    t = lambda code: message(code, lang)  # noqa: E731
    rows: list[list[object]] = []
    if p.what == "keys":
        head = [t("fac_col_key"), t("fac_col_doors"), t("fac_col_facility"), t("fac_col_state"),
                t("fac_col_holder"), t("fac_col_issued"), t("fac_col_deposit")]
        from .keys import key_outs

        currency = club_settings.currency(s)
        for k in key_outs(s, list(s.scalars(select(FacKey).order_by(FacKey.number))), lang):
            since = date.fromisoformat(k.issued_on) if k.issued_on else None
            rows.append([k.number, k.doors, k.facility_name, t(f"fac_key_state_{k.state}"), k.holder,
                         since if p.format != "pdf" else shown(since, lang), _amount(k.issue_deposit, currency, lang)])
        columns = [(18 * mm, "l"), (40 * mm, "l"), (30 * mm, "l"), (18 * mm, "l"), (34 * mm, "l"), (20 * mm, "l"),
                   (18 * mm, "r")]
        return t("fac_sheet_keys"), head, rows, columns
    currency = club_settings.currency(s)
    head = [t("fac_col_number"), t("fac_col_name"), t("fac_col_category"), t("fac_col_location"),
            t("fac_col_department"), t("fac_col_condition"), t("fac_col_quantity"), t("fac_col_lent"),
            f"{t('fac_col_value')} ({currency})", t("fac_col_purchased")]
    items = find_items(s, ItemQuery(category=p.category, facility_id=p.facility_id, department_id=p.department_id,
                                    retired=p.retired))
    for i in item_outs(s, items):
        where = " · ".join(x for x in (i.facility_name, i.location) if x)
        value = None if i.value is None else float(money.to_decimal(i.value, currency))
        rows.append([i.number, i.name, i.category, where, i.department_name, t(f"fac_condition_{i.condition}"),
                     i.quantity, i.lent, value if p.format != "pdf" else _amount(i.value, currency, lang),
                     i.purchase_date if p.format != "pdf" else shown(i.purchase_date, lang)])
    columns = [(16 * mm, "l"), (36 * mm, "l"), (20 * mm, "l"), (28 * mm, "l"), (18 * mm, "l"), (16 * mm, "l"),
               (9 * mm, "r"), (9 * mm, "r"), (16 * mm, "r"), (14 * mm, "l")]
    return t("fac_sheet_inventory"), head, rows, columns


def make_file(s: Session, p: ExportIn, lang: str) -> Made:
    title, head, rows, columns = table(s, p, lang)
    name = "keys" if p.what == "keys" else "inventory"
    if p.format == "csv":
        w = sheets.CsvWriter(p.encoding, p.delimiter)
        w.row(head)
        for line in rows:
            w.row(line)
        return w.bytes(), "text/csv; charset=" + p.encoding, f"{name}.csv"
    if p.format == "pdf":
        tab = pdfs.Table(columns, head, [pdfs.TableRow(["" if c is None else str(c) for c in line]) for line in rows],
                         size=7.5)
        doc = letterhead.document(s, lang, title, transliteration_note=message("doc_transliterated", lang))
        doc.sections = [pdfs.Section(message("fac_pdf_as_of", lang, shown(today(), lang)), table=tab)]
        return pdfs.render(doc).data, "application/pdf", f"{name}.pdf"
    book = sheets.XlsxWriter(lang)
    book.add_sheet(title, head)
    for line in rows:
        book.row(line)
    return book.bytes(), sheets.XLSX_MEDIA, f"{name}.xlsx"


@worker.handler(JOB)
def download_job(run_: worker.Run) -> Iterator[worker.Step]:
    with db.session() as s:
        row = s.get(FacDownload, run_.target_id)
        if row is None:
            return
        asked, lang = ExportIn.model_validate(json.loads(row.params)), row.lang
        yield worker.Step(JOB, 0.0)
        content, media, name = make_file(s, asked, lang)

    def save(s: Session) -> None:
        row = s.get(FacDownload, run_.target_id)
        if row is None:
            return
        stored = filestore.store().save(s, name, media, content, encrypt=True, owner=f"fac_download:{row.id}",
                                        temporary=True)
        row.file_id = stored.id
        job = s.get(Job, run_.job_id)
        if job is not None:
            job.done = job.total

    worker.write(save)
