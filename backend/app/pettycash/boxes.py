"""Commands of the petty cash: boxes with their keepers, categories and settings.

Boxes, categories and settings are managed by the board and the treasurer (right "pettycash.all"); keepers (role
"pettycash") read the boxes they keep and the categories."""

from datetime import date
from typing import Annotated, Literal

from pydantic import AfterValidator, Field, StringConstraints
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .. import roles
from .. import settings as club_settings
from ..archive import check_not_archived, on_archive, on_forget
from ..commands import CommandError, Context, NotFound, command
from ..dates import today
from ..members import Day
from ..models import AdminUser, Department, Member
from ..schemas import ById, Empty, In, Name, Ok, Out, one_line
from . import core
from .models import PcBox, PcCategory, PcCount, PcEntry, PcKeeper

Note = Annotated[str, StringConstraints(max_length=500), AfterValidator(one_line)]
Amount = Annotated[int, Field(ge=0, le=1_000_000_000)]
CategoryKind = Literal["income", "expense", "both"]


# --- boxes -----------------------------------------------------------------------------------------------------------

class KeeperOut(Out):
    admin_user_id: int | None
    member_id: int | None
    name: str


class CountOut(Out):
    id: int
    day: str
    counted: int
    book: int
    difference: int
    counted_by: str
    note: str
    created_by: str
    created_at: str


class BoxOut(Out):
    id: int
    name: str
    department_id: int | None
    department: str
    opening_balance: int
    opening_on: str
    allow_negative: bool
    closed_on: str | None
    note: str
    balance: int
    entries: int
    keepers: list[KeeperOut]
    mine: bool  # the caller keeps this box
    last_count: CountOut | None
    currency: str


class BoxList(Out):
    items: list[BoxOut]
    currency: str
    all: bool  # the caller sees every box (board, treasurer)


def count_out(c: PcCount) -> CountOut:
    return CountOut(id=c.id, day=c.day, counted=c.counted, book=c.book, difference=c.difference,
                    counted_by=c.counted_by, note=c.note, created_by=c.created_by, created_at=c.created_at)


def keeper_names(ctx: Context, keepers: list[PcKeeper]) -> list[KeeperOut]:
    """The keepers as the book shows them: the account's name (or login), the member's name."""
    s = ctx.session
    out = []
    for k in keepers:
        if k.admin_user_id is not None:
            user = s.get(AdminUser, k.admin_user_id)
            name = (user.name or user.login) if user else ""
        else:
            member = s.get(Member, k.member_id) if k.member_id else None
            name = f"{member.first_name} {member.last_name}" if member else ""
        out.append(KeeperOut(admin_user_id=k.admin_user_id, member_id=k.member_id, name=name))
    return out


def box_out(ctx: Context, box: PcBox, keepers: list[PcKeeper] | None = None) -> BoxOut:
    s = ctx.session
    if keepers is None:
        keepers = core.keeper_rows(s, [box.id]).get(box.id, [])
    dep = s.get(Department, box.department_id) if box.department_id else None
    count = core.last_count(s, box.id)
    n = s.scalar(select(func.count()).select_from(PcEntry).where(PcEntry.box_id == box.id)) or 0
    return BoxOut(id=box.id, name=box.name, department_id=box.department_id, department=dep.name if dep else "",
                  opening_balance=box.opening_balance, opening_on=box.opening_on, allow_negative=box.allow_negative,
                  closed_on=box.closed_on, note=box.note, balance=core.balance(s, box), entries=n,
                  keepers=keeper_names(ctx, keepers),
                  mine=ctx.user_id is not None and any(k.admin_user_id == ctx.user_id for k in keepers),
                  last_count=count_out(count) if count else None, currency=club_settings.currency(s))


class BoxListIn(In):
    closed: bool = False  # also closed boxes


@command("pettycash_boxes", "The cash boxes the caller may see (board and treasurer: all; keepers: their own), with "
         "balance, keepers and the last cash count.", input=BoxListIn, output=BoxList, method="GET",
         path="/pettycash/boxes", tag="pettycash")
def pettycash_boxes(ctx: Context, p: BoxListIn) -> BoxList:
    core.require(ctx)
    s = ctx.session
    q = select(PcBox).order_by(PcBox.closed_on.is_not(None), func.lower(PcBox.name))
    allowed = core.own_box_ids(ctx)
    if allowed is not None:
        q = q.where(PcBox.id.in_(allowed))
    if not p.closed:
        q = q.where(PcBox.closed_on.is_(None))
    boxes = list(s.scalars(q))
    keepers = core.keeper_rows(s, [b.id for b in boxes])
    return BoxList(items=[box_out(ctx, b, keepers.get(b.id, [])) for b in boxes], currency=club_settings.currency(s),
                   all=core.sees_all(ctx))


@command("pettycash_box", "One cash box.", input=ById, output=BoxOut, method="GET", path="/pettycash/boxes/{id}",
         tag="pettycash")
def pettycash_box(ctx: Context, p: ById) -> BoxOut:
    core.require(ctx)
    return box_out(ctx, core.box_for(ctx, p.id))


class BoxFields(In):
    name: Name | None = None
    department_id: int | None = None
    allow_negative: bool | None = None
    note: Note | None = None
    keeper_user_ids: list[int] | None = Field(default=None, max_length=50)  # accounts that book in it
    keeper_member_ids: list[int] | None = Field(default=None, max_length=50)  # members named as responsible


class BoxCreate(BoxFields):
    name: Name
    opening_balance: Amount = 0
    opening_on: Day | None = None  # left out: today


class BoxUpdate(BoxFields):
    id: int
    opening_balance: Amount | None = None  # only while the box has no entries
    opening_on: Day | None = None  # only while the box has no entries
    closed: bool | None = None  # close (balance must be zero) or open again


def _check_name(ctx: Context, name: str, box_id: int | None) -> None:
    q = select(PcBox.id).where(func.lower(PcBox.name) == name.lower())
    if box_id is not None:
        q = q.where(PcBox.id != box_id)
    if ctx.session.scalar(q) is not None:
        raise CommandError("pc_box_name_taken", 409, name)


def _set_keepers(ctx: Context, box: PcBox, user_ids: list[int] | None, member_ids: list[int] | None) -> None:
    s = ctx.session
    current = core.keeper_rows(s, [box.id]).get(box.id, [])
    if user_ids is not None:
        have = {k.admin_user_id for k in current}
        for uid in dict.fromkeys(user_ids):
            user = s.get(AdminUser, uid)
            if user is None:
                raise CommandError("pc_unknown_account", 404, uid)
            if uid not in have and not can_book(user):
                raise CommandError("pc_keeper_cannot_book", 409, user.name or user.login)
        for k in current:
            if k.admin_user_id is not None and k.admin_user_id not in user_ids:
                s.delete(k)
        have = {k.admin_user_id for k in current}
        for uid in dict.fromkeys(user_ids):
            if uid not in have:
                s.add(PcKeeper(box_id=box.id, admin_user_id=uid))
    if member_ids is not None:
        for mid in dict.fromkeys(member_ids):
            member = s.get(Member, mid)
            if member is None:
                raise CommandError("pc_unknown_member", 404, mid)
            if not any(k.member_id == mid for k in current):
                check_not_archived(member)
        for k in current:
            if k.member_id is not None and k.member_id not in member_ids:
                s.delete(k)
        have = {k.member_id for k in current}
        for mid in dict.fromkeys(member_ids):
            if mid not in have:
                s.add(PcKeeper(box_id=box.id, member_id=mid))
    s.flush()


def can_book(user: AdminUser) -> bool:
    """The account may book in the boxes it keeps: not disabled, and a role with the right "pettycash" (the role
    Petty cash, the treasurer or the board)."""
    return not user.disabled and "pettycash" in roles.rights_of(roles.parse(user.roles))


def _check_department(ctx: Context, department_id: int | None) -> None:
    if department_id is not None and ctx.session.get(Department, department_id) is None:
        raise CommandError("pc_unknown_department", 404, department_id)


DEFAULT_CATEGORIES: dict[str, list[tuple[str, str]]] = {
    "en": [("Sales", "income"), ("Donations", "income"), ("Participant fees", "income"), ("Material", "expense"),
           ("Food and drink", "expense"), ("Travel", "expense"), ("Postage and office", "expense"),
           ("Other", "both")],
    "de": [("Verkauf", "income"), ("Spenden", "income"), ("Teilnehmerbeiträge", "income"), ("Material", "expense"),
           ("Verpflegung", "expense"), ("Fahrtkosten", "expense"), ("Porto und Büro", "expense"),
           ("Sonstiges", "both")],
}


def _default_categories(ctx: Context) -> None:
    """The first box brings a list of categories to start with (in the language of who made it); change it later."""
    s = ctx.session
    if s.scalar(select(func.count()).select_from(PcCategory)):
        return
    for i, (name, kind) in enumerate(DEFAULT_CATEGORIES.get(ctx.lang, DEFAULT_CATEGORIES["en"])):
        s.add(PcCategory(name=name, kind=kind, sort=i))


@command("pettycash_box_create", "Add a cash box with its opening balance and keepers (accounts that book in it, "
         "members named as responsible). The first box also adds a list of categories to start with.",
         input=BoxCreate, output=BoxOut, method="POST", path="/pettycash/boxes", tag="pettycash", right=core.ALL)
def pettycash_box_create(ctx: Context, p: BoxCreate) -> BoxOut:
    core.require(ctx)
    _check_name(ctx, p.name, None)
    _check_department(ctx, p.department_id)
    opening = p.opening_on or today()
    if opening > today():
        raise CommandError("pc_future", 422)
    box = PcBox(name=p.name, department_id=p.department_id, opening_balance=p.opening_balance,
                opening_on=opening.isoformat(), allow_negative=bool(p.allow_negative), note=p.note or "")
    ctx.session.add(box)
    ctx.session.flush()
    _set_keepers(ctx, box, p.keeper_user_ids or [], p.keeper_member_ids or [])
    _default_categories(ctx)
    return box_out(ctx, box)


@command("pettycash_box_update", "Change a cash box: name, department, keepers, note, whether its balance may go "
         "below zero; the opening balance and day only while it has no entries and no cash count. `closed` closes "
         "it (its balance must be zero: move the cash first) or opens it again.", input=BoxUpdate, output=BoxOut,
         method="PATCH", path="/pettycash/boxes/{id}", tag="pettycash", right=core.ALL)
def pettycash_box_update(ctx: Context, p: BoxUpdate) -> BoxOut:
    core.require(ctx)
    s = ctx.session
    box = core.box_for(ctx, p.id)
    given = p.model_fields_set
    if p.name is not None:
        _check_name(ctx, p.name, box.id)
        box.name = p.name
    if "department_id" in given:
        _check_department(ctx, p.department_id)
        box.department_id = p.department_id
    if p.note is not None:
        box.note = p.note
    has_entries = (s.scalar(select(func.count()).select_from(PcEntry).where(PcEntry.box_id == box.id)) or 0) \
        or core.last_count(s, box.id) is not None  # a count fixes the opening too (also a trigger: schema.py)
    for field in ("opening_balance", "opening_on"):
        value = getattr(p, field)
        if value is None:
            continue
        stored = value.isoformat() if isinstance(value, date) else value
        if stored != getattr(box, field):
            if has_entries:
                raise CommandError("pc_opening_fixed", 409)
            if isinstance(value, date) and value > today():
                raise CommandError("pc_future", 422)
            setattr(box, field, stored)
    _set_keepers(ctx, box, p.keeper_user_ids, p.keeper_member_ids)
    if p.allow_negative is not None and p.allow_negative != box.allow_negative:
        box.allow_negative = p.allow_negative
        core.check_not_negative(s, box)  # forbidding it again: only if the book never went below zero
    if p.closed is True and box.closed_on is None:
        if (left := core.balance(s, box)) != 0:
            raise CommandError("pc_close_balance", 409, core.amount(s, left, ctx.lang))
        box.closed_on = today().isoformat()
    elif p.closed is False:
        box.closed_on = None
    return box_out(ctx, box)


@command("pettycash_box_delete", "Delete a cash box that was made by mistake: only while it has no entries and no "
         "cash count (a box with a book is closed instead).", input=ById, output=Ok, method="DELETE",
         path="/pettycash/boxes/{id}", tag="pettycash", right=core.ALL)
def pettycash_box_delete(ctx: Context, p: ById) -> Ok:
    core.require(ctx)
    s = ctx.session
    box = core.box_for(ctx, p.id)
    if s.scalar(select(PcEntry.id).where(PcEntry.box_id == box.id).limit(1)) is not None \
            or core.last_count(s, box.id) is not None:
        raise CommandError("pc_box_has_entries", 409)
    s.delete(box)
    return Ok()


class AccountOption(Out):
    id: int
    name: str
    login: str
    roles: list[str]
    books: bool  # the account's roles let it book (pettycash, treasurer or board)


class AccountOptions(Out):
    items: list[AccountOption]


@command("pettycash_keeper_options", "Accounts that can be made keepers of a box, with whether their roles let them "
         "book (role pettycash, treasurer or board).", input=Empty, output=AccountOptions, method="GET",
         path="/pettycash/keeper-options", tag="pettycash", right=core.ALL)
def pettycash_keeper_options(ctx: Context, _: Empty) -> AccountOptions:
    core.require(ctx)
    users = ctx.session.scalars(select(AdminUser).where(AdminUser.disabled.is_(False)).order_by(AdminUser.login))
    items = []
    for u in users:
        held = roles.parse(u.roles)
        items.append(AccountOption(id=u.id, name=u.name, login=u.login, roles=held, books=can_book(u)))
    return AccountOptions(items=items)


# --- categories ------------------------------------------------------------------------------------------------------

class CategoryOut(Out):
    id: int
    name: str
    kind: CategoryKind
    active: bool
    sort: int
    used: int


class CategoryList(Out):
    items: list[CategoryOut]


def _category_out(ctx: Context, c: PcCategory) -> CategoryOut:
    """`used`: entries with the category in the boxes the caller sees (a keeper learns nothing of other boxes)."""
    q = select(func.count()).select_from(PcEntry).where(PcEntry.category_id == c.id)
    if (allowed := core.own_box_ids(ctx)) is not None:
        q = q.where(PcEntry.box_id.in_(allowed))
    used = ctx.session.scalar(q) or 0
    return CategoryOut(id=c.id, name=c.name, kind=c.kind, active=c.active, sort=c.sort, used=used)


@command("pettycash_categories", "The categories of entries (for income, expenses or both), switched-off ones too.",
         input=Empty, output=CategoryList, method="GET", path="/pettycash/categories", tag="pettycash")
def pettycash_categories(ctx: Context, _: Empty) -> CategoryList:
    core.require(ctx)
    rows = ctx.session.scalars(select(PcCategory).order_by(PcCategory.sort, func.lower(PcCategory.name)))
    return CategoryList(items=[_category_out(ctx, c) for c in rows])


class CategoryCreate(In):
    name: Name
    kind: CategoryKind = "both"
    sort: int = Field(default=0, ge=0, le=10_000)


class CategoryUpdate(In):
    id: int
    name: Name | None = None
    kind: CategoryKind | None = None
    active: bool | None = None  # switched off: kept for the entries that have it, not offered for new ones
    sort: int | None = Field(default=None, ge=0, le=10_000)


def _check_category_name(ctx: Context, name: str, category_id: int | None) -> None:
    q = select(PcCategory.id).where(func.lower(PcCategory.name) == name.lower())
    if category_id is not None:
        q = q.where(PcCategory.id != category_id)
    if ctx.session.scalar(q) is not None:
        raise CommandError("pc_category_name_taken", 409, name)


@command("pettycash_category_create", "Add a category of entries.", input=CategoryCreate, output=CategoryOut,
         method="POST", path="/pettycash/categories", tag="pettycash", right=core.ALL)
def pettycash_category_create(ctx: Context, p: CategoryCreate) -> CategoryOut:
    core.require(ctx)
    _check_category_name(ctx, p.name, None)
    c = PcCategory(name=p.name, kind=p.kind, sort=p.sort)
    ctx.session.add(c)
    ctx.session.flush()
    return _category_out(ctx, c)


@command("pettycash_category_update", "Rename a category, change what it is for or its place, switch it off or on. "
         "Entries keep it; renaming changes it in every report.", input=CategoryUpdate, output=CategoryOut,
         method="PATCH", path="/pettycash/categories/{id}", tag="pettycash", right=core.ALL)
def pettycash_category_update(ctx: Context, p: CategoryUpdate) -> CategoryOut:
    core.require(ctx)
    c = ctx.session.get(PcCategory, p.id)
    if c is None:
        raise NotFound()
    if p.name is not None:
        _check_category_name(ctx, p.name, c.id)
        c.name = p.name
    for field in ("kind", "active", "sort"):
        if (value := getattr(p, field)) is not None:
            setattr(c, field, value)
    return _category_out(ctx, c)


@command("pettycash_category_delete", "Delete a category no entry has (one in use is switched off instead).",
         input=ById, output=Ok, method="DELETE", path="/pettycash/categories/{id}", tag="pettycash", right=core.ALL)
def pettycash_category_delete(ctx: Context, p: ById) -> Ok:
    core.require(ctx)
    c = ctx.session.get(PcCategory, p.id)
    if c is None:
        raise NotFound()
    if ctx.session.scalar(select(PcEntry.id).where(PcEntry.category_id == c.id).limit(1)) is not None:
        raise CommandError("pc_category_used", 409, c.name)
    ctx.session.delete(c)
    return Ok()


# --- settings --------------------------------------------------------------------------------------------------------

class SettingsOut(Out):
    lock_days: int
    currency: str  # the club's currency (read only here)
    max_receipt_mb: int


class SettingsIn(In):
    lock_days: int | None = Field(default=None, ge=0, le=60)


def _settings_out(ctx: Context) -> SettingsOut:
    return SettingsOut(lock_days=core.load_settings(ctx.session).lock_days,
                       currency=club_settings.currency(ctx.session),
                       max_receipt_mb=core.MAX_RECEIPT // 1024 // 1024)


@command("pettycash_settings", "Settings of the petty cash: for how many days after booking text, category and "
         "receipt of an entry can still be changed; the club's currency.", input=Empty, output=SettingsOut,
         method="GET", path="/pettycash/settings", tag="pettycash")
def pettycash_settings(ctx: Context, _: Empty) -> SettingsOut:
    core.require(ctx)
    return _settings_out(ctx)


@command("pettycash_settings_update", "Change the settings of the petty cash.", input=SettingsIn, output=SettingsOut,
         method="PATCH", path="/pettycash/settings", tag="pettycash", right=core.ALL)
def pettycash_settings_update(ctx: Context, p: SettingsIn) -> SettingsOut:
    from .. import settings as club_settings

    core.require(ctx)
    current = core.load_settings(ctx.session)
    club_settings.store(ctx.session, core.KEY, current.model_copy(update=p.model_dump(exclude_none=True)))
    return _settings_out(ctx)



# --- members archived or deleted for good -----------------------------------------------------------------------------

@on_archive
def archive_member(s: Session, member_id: int) -> None:
    """An archived member no longer keeps a box (the archive is read only and hidden everywhere); a box left without
    keepers is shown with a warning until the board names new ones. The entries stay as they are."""
    for k in s.scalars(select(PcKeeper).where(PcKeeper.member_id == member_id)):
        s.delete(k)
    s.flush()


@on_forget
def forget_member(s: Session, member_id: int) -> None:
    """A member deleted for good is no longer named as keeper of any box; the entries stay (they never name members:
    the book records who booked by account name)."""
    for k in s.scalars(select(PcKeeper).where(PcKeeper.member_id == member_id)):
        s.delete(k)
    s.flush()
