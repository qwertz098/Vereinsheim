"""Members, their contacts, department memberships, groups and bank data; families.

A member's IBAN is stored encrypted (crypto.py) and shown masked; the full IBAN only comes from `member_bank_get`,
which is written to the audit log like a change.
"""

from datetime import date
from typing import Annotated, Literal

from pydantic import Field, StringConstraints, model_validator
from sqlalchemy import Select, func, or_, select
from sqlalchemy.orm import Session

from . import crypto, iban
from .commands import CommandError, Context, NotFound, command
from .dates import age_on, iso, parse, today
from .models import (
    Department,
    Family,
    Member,
    MemberContact,
    MemberDepartment,
    MemberGroup,
    SportGroup,
)
from .schemas import ById, Email, In, Language, Name, Ok, Out, ShortText

Text = Annotated[str, StringConstraints(max_length=200)]
LongText = Annotated[str, StringConstraints(max_length=4000)]
Phone = Annotated[str, StringConstraints(max_length=40, pattern=r"^[0-9+()/ .-]*$")]
Country = Annotated[str, StringConstraints(pattern=r"^[A-Z]{2}$", to_upper=True)]
MandateRef = Annotated[str, StringConstraints(max_length=35, pattern=r"^[A-Za-z0-9+?/:().,' -]*$")]
Gender = Literal["", "f", "m", "d"]
ContactKind = Literal["guardian", "emergency", "other"]
GroupRole = Literal["participant", "coach", "helper"]
Status = Literal["active", "leaving", "left"]


# --- inputs ----------------------------------------------------------------------------------------------------------

class DepartmentMembershipIn(In):
    department_id: int
    joined_on: date
    left_on: date | None = None

    @model_validator(mode="after")
    def _order(self) -> "DepartmentMembershipIn":
        if self.left_on and self.left_on < self.joined_on:
            raise ValueError("left_on is before joined_on")
        return self


class GroupMembershipIn(In):
    group_id: int
    role: GroupRole = "participant"


class ContactIn(In):
    kind: ContactKind
    name: Name
    relation: Text = ""
    phone: Phone = ""
    email: Email = ""
    whatsapp_on: date | None = None
    receives_messages: bool = True
    notes: LongText = ""


class MemberFields(In):
    """Fields shared by create and update. In an update, a field left out stays as it is; lists replace the whole
    list when given."""

    member_no: Annotated[str, StringConstraints(max_length=20)] | None = None
    first_name: Name | None = None
    last_name: Name | None = None
    birth_date: date | None = None
    gender: Gender | None = None
    street: Text | None = None
    postcode: Annotated[str, StringConstraints(max_length=12)] | None = None
    city: Text | None = None
    country: Country | None = None
    phone: Phone | None = None
    email: Email | None = None
    whatsapp_on: date | None = None
    language: Language | None = None
    joined_on: date | None = None
    notice_on: date | None = None
    left_on: date | None = None
    family_id: int | None = None
    account_holder: Text | None = None
    iban: Annotated[str, StringConstraints(max_length=42)] | None = Field(
        default=None, description="Write only. \"\" removes it; the answer shows only a masked form.")
    bic: Annotated[str, StringConstraints(max_length=11)] | None = None
    mandate_ref: MandateRef | None = None
    mandate_signed_on: date | None = None
    notes: LongText | None = None
    departments: list[DepartmentMembershipIn] | None = None
    groups: list[GroupMembershipIn] | None = None
    contacts: list[ContactIn] | None = Field(default=None, max_length=20)


class MemberCreate(MemberFields):
    first_name: Name
    last_name: Name
    joined_on: date


class MemberUpdate(MemberFields):
    id: int
    # Explicitly clear a date or the family: names of fields to set to empty (null), e.g. ["left_on"].
    clear: list[Literal["birth_date", "notice_on", "left_on", "family_id", "mandate_signed_on", "whatsapp_on",
                        "member_no", "mandate_ref"]] = []


# --- outputs ---------------------------------------------------------------------------------------------------------

class DepartmentMembershipOut(Out):
    department_id: int
    department: str
    joined_on: date
    left_on: date | None


class GroupMembershipOut(Out):
    group_id: int
    group: str
    role: GroupRole


class ContactOut(Out):
    id: int
    kind: ContactKind
    name: str
    relation: str
    phone: str
    email: str
    whatsapp_on: date | None
    receives_messages: bool
    notes: str


class FamilyRef(Out):
    id: int
    name: str


class MemberOut(Out):
    id: int
    member_no: str | None
    first_name: str
    last_name: str
    birth_date: date | None
    age: int | None
    gender: str
    street: str
    postcode: str
    city: str
    country: str
    phone: str
    email: str
    whatsapp_on: date | None
    language: str
    joined_on: date
    notice_on: date | None
    left_on: date | None
    status: Status
    family: FamilyRef | None
    account_holder: str
    iban_masked: str
    has_iban: bool
    bic: str
    mandate_ref: str | None
    mandate_signed_on: date | None
    notes: str
    departments: list[DepartmentMembershipOut]
    groups: list[GroupMembershipOut]
    contacts: list[ContactOut]
    created_at: str
    updated_at: str


class MemberRow(Out):
    id: int
    member_no: str | None
    first_name: str
    last_name: str
    birth_date: date | None
    age: int | None
    city: str
    phone: str
    email: str
    status: Status
    family: FamilyRef | None
    departments: list[str]
    iban_masked: str


class MemberPage(Out):
    total: int
    items: list[MemberRow]


# --- helpers ---------------------------------------------------------------------------------------------------------

def status_of(m: Member, day: date) -> Status:
    if m.left_on is None:
        return "active"
    return "left" if m.left_on < day.isoformat() else "leaving"


def _age(m: Member, day: date) -> int | None:
    birth = parse(m.birth_date)
    return age_on(birth, day) if birth else None


def _family_ref(s: Session, family_id: int | None) -> FamilyRef | None:
    f = s.get(Family, family_id) if family_id else None
    return FamilyRef(id=f.id, name=f.name) if f else None


def member_out(s: Session, m: Member) -> MemberOut:
    day = today()
    names = dict(s.execute(select(Department.id, Department.name)).all())
    group_names = dict(s.execute(select(SportGroup.id, SportGroup.name)).all())
    return MemberOut(
        id=m.id, member_no=m.member_no, first_name=m.first_name, last_name=m.last_name,
        birth_date=parse(m.birth_date), age=_age(m, day), gender=m.gender, street=m.street, postcode=m.postcode,
        city=m.city, country=m.country, phone=m.phone, email=m.email, whatsapp_on=parse(m.whatsapp_on),
        language=m.language, joined_on=date.fromisoformat(m.joined_on), notice_on=parse(m.notice_on),
        left_on=parse(m.left_on), status=status_of(m, day), family=_family_ref(s, m.family_id),
        account_holder=m.account_holder, iban_masked=m.iban_hint, has_iban=bool(m.iban_enc), bic=m.bic,
        mandate_ref=m.mandate_ref, mandate_signed_on=parse(m.mandate_signed_on), notes=m.notes,
        departments=[DepartmentMembershipOut(department_id=d.department_id, department=names.get(d.department_id, ""),
                                             joined_on=date.fromisoformat(d.joined_on), left_on=parse(d.left_on))
                     for d in m.departments],
        groups=[GroupMembershipOut(group_id=g.group_id, group=group_names.get(g.group_id, ""),
                                   role=g.role)
                for g in sorted(m.groups, key=lambda g: group_names.get(g.group_id, "").lower())],
        contacts=[ContactOut(id=c.id, kind=c.kind, name=c.name, relation=c.relation,
                             phone=c.phone, email=c.email, whatsapp_on=parse(c.whatsapp_on),
                             receives_messages=c.receives_messages, notes=c.notes) for c in m.contacts],
        created_at=m.created_at, updated_at=m.updated_at,
    )


def _next_member_no(s: Session) -> str:
    numbers = [int(n) for n in s.scalars(select(Member.member_no).where(Member.member_no.is_not(None)))
               if n and n.isdigit()]
    return str(max(numbers, default=0) + 1)


def _unique(s: Session, column, value: str | None, own_id: int | None, code: str) -> None:
    if not value:
        return
    found = s.scalar(select(Member.id).where(column == value))
    if found is not None and found != own_id:
        raise CommandError(code, 409, value)


def _apply(s: Session, m: Member, p: MemberFields) -> None:
    """Write the given fields of `p` to `m` and check what depends on more than one field."""
    simple = ("first_name", "last_name", "gender", "street", "postcode", "city", "country", "phone", "email",
              "language", "account_holder", "notes")
    for name in simple:
        value = getattr(p, name)
        if value is not None:
            setattr(m, name, value)
    for name in ("birth_date", "joined_on", "notice_on", "left_on", "mandate_signed_on", "whatsapp_on"):
        value = getattr(p, name)
        if value is not None:
            setattr(m, name, value.isoformat())
    if p.member_no is not None:
        _unique(s, Member.member_no, p.member_no or None, m.id, "member_no_taken")
        m.member_no = p.member_no or None
    if p.mandate_ref is not None:
        _unique(s, Member.mandate_ref, p.mandate_ref or None, m.id, "mandate_ref_taken")
        m.mandate_ref = p.mandate_ref or None
    if p.family_id is not None:
        if s.get(Family, p.family_id) is None:
            raise CommandError("unknown_family", 400, p.family_id)
        m.family_id = p.family_id
    if p.bic is not None:
        bic = iban.normalise_bic(p.bic)
        if bic and not iban.bic_ok(bic):
            raise CommandError("bad_bic", 400, p.bic)
        m.bic = bic
    if p.iban is not None:
        value = iban.normalise(p.iban)
        if value:
            problem = iban.problem(value)
            if problem:
                raise CommandError(f"bad_iban_{problem}", 400, iban.grouped(value))
        m.iban_enc = crypto.encrypt(value)
        m.iban_hint = iban.masked(value)
    if p.departments is not None:
        known = set(s.scalars(select(Department.id)))
        for d in p.departments:
            if d.department_id not in known:
                raise CommandError("unknown_department", 400, d.department_id)
        m.departments = [MemberDepartment(department_id=d.department_id, joined_on=d.joined_on.isoformat(),
                                          left_on=iso(d.left_on)) for d in p.departments]
    if p.groups is not None:
        roles = {g.group_id: g.role for g in p.groups}  # a group listed twice: the last role counts
        known = set(s.scalars(select(SportGroup.id).where(SportGroup.id.in_(roles))))
        missing = sorted(set(roles) - known)
        if missing:
            raise CommandError("unknown_group", 400, missing[0])
        m.groups = [MemberGroup(group_id=gid, role=role) for gid, role in sorted(roles.items())]
    if p.contacts is not None:
        m.contacts = [MemberContact(kind=c.kind, name=c.name, relation=c.relation, phone=c.phone, email=c.email,
                                    whatsapp_on=iso(c.whatsapp_on), receives_messages=c.receives_messages,
                                    notes=c.notes, sort=i) for i, c in enumerate(p.contacts)]


def _check(m: Member) -> None:
    if m.left_on and m.left_on < m.joined_on:
        raise CommandError("left_before_joined", 400)
    if m.notice_on and m.notice_on < m.joined_on:
        raise CommandError("notice_before_joined", 400)
    if m.birth_date and m.birth_date > m.joined_on:
        raise CommandError("born_after_joined", 400)
    if m.iban_enc and not m.account_holder:
        raise CommandError("account_holder_missing", 400)


def _load(s: Session, member_id: int) -> Member:
    m = s.get(Member, member_id)
    if m is None:
        raise NotFound()
    return m


# --- member commands -------------------------------------------------------------------------------------------------

class MemberQuery(In):
    q: Annotated[str, StringConstraints(max_length=100)] = ""
    status: Literal["current", "active", "leaving", "left", "all"] = "current"
    department_id: int | None = None
    group_id: int | None = None
    role: GroupRole | None = None  # with group_id: only participants, coaches or helpers of that group
    family_id: int | None = None
    sort: Literal["name", "member_no", "joined_on", "birth_date"] = "name"
    limit: int = Field(default=100, ge=1, le=1000)
    offset: int = Field(default=0, ge=0)


def _filtered(p: MemberQuery, day: str) -> Select:
    query = select(Member)
    if p.q:
        like = f"%{p.q.replace('\\', '\\\\').replace('%', '\\%').replace('_', '\\_')}%"
        query = query.where(or_(*(col.ilike(like, escape="\\") for col in (
            Member.first_name, Member.last_name, Member.member_no, Member.email, Member.city, Member.phone)),
            (Member.first_name + " " + Member.last_name).ilike(like, escape="\\")))
    if p.status == "current":  # members today, including those who gave notice
        query = query.where(or_(Member.left_on.is_(None), Member.left_on >= day))
    elif p.status == "active":
        query = query.where(Member.left_on.is_(None))
    elif p.status == "leaving":
        query = query.where(Member.left_on >= day)
    elif p.status == "left":
        query = query.where(Member.left_on < day)
    if p.department_id is not None:
        query = query.where(Member.id.in_(select(MemberDepartment.member_id).where(
            MemberDepartment.department_id == p.department_id,
            or_(MemberDepartment.left_on.is_(None), MemberDepartment.left_on >= day))))
    if p.group_id is not None:
        in_group = select(MemberGroup.member_id).where(MemberGroup.group_id == p.group_id)
        if p.role is not None:
            in_group = in_group.where(MemberGroup.role == p.role)
        query = query.where(Member.id.in_(in_group))
    if p.family_id is not None:
        query = query.where(Member.family_id == p.family_id)
    return query


@command("member_list", "Members, filtered and paged. Status \"current\" (default) are today's members including "
         "those who gave notice; \"left\" are former members.", input=MemberQuery, output=MemberPage, method="GET",
         path="/members", tag="members")
def member_list(ctx: Context, p: MemberQuery) -> MemberPage:
    s = ctx.session
    day = today()
    query = _filtered(p, day.isoformat())
    total = s.scalar(select(func.count()).select_from(query.subquery())) or 0
    order = {
        "name": (func.lower(Member.last_name), func.lower(Member.first_name)),
        "member_no": (func.length(Member.member_no), Member.member_no),
        "joined_on": (Member.joined_on.desc(),),
        "birth_date": (Member.birth_date,),
    }[p.sort]
    members = list(s.scalars(query.order_by(*order, Member.id).limit(p.limit).offset(p.offset)))
    ids = [m.id for m in members]
    families = dict(s.execute(select(Family.id, Family.name).where(
        Family.id.in_({m.family_id for m in members if m.family_id}))).all())
    deps: dict[int, list[str]] = {}
    for member_id, name in s.execute(
            select(MemberDepartment.member_id, Department.name).join(Department)
            .where(MemberDepartment.member_id.in_(ids),
                   or_(MemberDepartment.left_on.is_(None), MemberDepartment.left_on >= day.isoformat()))
            .order_by(Department.sort, Department.name)):
        deps.setdefault(member_id, []).append(name)
    items = [MemberRow(id=m.id, member_no=m.member_no, first_name=m.first_name, last_name=m.last_name,
                       birth_date=parse(m.birth_date), age=_age(m, day), city=m.city, phone=m.phone, email=m.email,
                       status=status_of(m, day),
                       family=FamilyRef(id=m.family_id, name=families[m.family_id]) if m.family_id in families
                       else None,
                       departments=deps.get(m.id, []), iban_masked=m.iban_hint) for m in members]
    return MemberPage(total=total, items=items)


@command("member_get", "One member with contacts, departments, groups and masked bank data.", input=ById,
         output=MemberOut, method="GET", path="/members/{id}", tag="members")
def member_get(ctx: Context, p: ById) -> MemberOut:
    return member_out(ctx.session, _load(ctx.session, p.id))


@command("member_create", "Add a member. Without a member number the next free number is taken. With an IBAN the "
         "mandate reference defaults to the member number.", input=MemberCreate, output=MemberOut, method="POST",
         path="/members", tag="members")
def member_create(ctx: Context, p: MemberCreate) -> MemberOut:
    s = ctx.session
    m = Member(first_name=p.first_name, last_name=p.last_name, joined_on=p.joined_on.isoformat())
    _apply(s, m, p)
    if not m.member_no:
        m.member_no = _next_member_no(s)
    if m.iban_enc and not m.mandate_ref:
        m.mandate_ref = f"M-{m.member_no}"
        _unique(s, Member.mandate_ref, m.mandate_ref, None, "mandate_ref_taken")
    _check(m)
    s.add(m)
    s.flush()
    return member_out(s, m)


@command("member_update", "Change a member. Fields left out stay; given lists (departments, groups, contacts) "
         "replace the old ones; `clear` empties dates, the family or numbers.", input=MemberUpdate,
         output=MemberOut, method="PATCH", path="/members/{id}", tag="members")
def member_update(ctx: Context, p: MemberUpdate) -> MemberOut:
    s = ctx.session
    m = _load(s, p.id)
    for name in p.clear:
        setattr(m, name, None)
    _apply(s, m, p)
    _check(m)
    if m.family_id is None:
        s.query(Family).filter(Family.payer_member_id == m.id).update({Family.payer_member_id: None})
    s.flush()
    return member_out(s, m)


@command("member_delete", "Delete a member with contacts and assignments, for example someone entered by mistake or "
         "a former member whose data must go. Members who simply leave get a leaving date instead.", input=ById,
         output=Ok, method="DELETE", path="/members/{id}", tag="members")
def member_delete(ctx: Context, p: ById) -> Ok:
    ctx.session.delete(_load(ctx.session, p.id))
    return Ok()


class BankOut(Out):
    id: int
    account_holder: str
    iban: str
    bic: str
    mandate_ref: str | None
    mandate_signed_on: date | None


@command("member_bank_get", "The full bank data of a member. Every call is written to the audit log.", input=ById,
         output=BankOut, method="GET", path="/members/{id}/bank", tag="members", audit=True)
def member_bank_get(ctx: Context, p: ById) -> BankOut:
    m = _load(ctx.session, p.id)
    try:
        plain = crypto.decrypt(m.iban_enc)
    except crypto.InvalidToken as exc:
        raise CommandError("data_key_wrong", 500) from exc
    return BankOut(id=m.id, account_holder=m.account_holder, iban=iban.grouped(plain), bic=m.bic,
                   mandate_ref=m.mandate_ref, mandate_signed_on=parse(m.mandate_signed_on))


# --- families --------------------------------------------------------------------------------------------------------

class FamilyMember(Out):
    id: int
    first_name: str
    last_name: str
    status: Status


class FamilyOut(Out):
    id: int
    name: str
    payer_member_id: int | None
    notes: str
    members: list[FamilyMember]


class FamilyList(Out):
    items: list[FamilyOut]


class FamilyIn(In):
    name: Name
    member_ids: list[int] = []
    payer_member_id: int | None = None
    notes: LongText = ""


class FamilyUpdate(In):
    id: int
    name: Name | None = None
    member_ids: list[int] | None = None
    payer_member_id: int | None = None
    clear_payer: bool = False
    notes: LongText | None = None


def family_out(s: Session, f: Family) -> FamilyOut:
    day = today()
    members = s.scalars(select(Member).where(Member.family_id == f.id)
                        .order_by(Member.birth_date.is_(None), Member.birth_date, Member.first_name))
    return FamilyOut(id=f.id, name=f.name, payer_member_id=f.payer_member_id, notes=f.notes,
                     members=[FamilyMember(id=m.id, first_name=m.first_name, last_name=m.last_name,
                                           status=status_of(m, day)) for m in members])


def _set_family_members(s: Session, f: Family, member_ids: list[int]) -> None:
    ids = set(member_ids)
    found = set(s.scalars(select(Member.id).where(Member.id.in_(ids))))
    if ids - found:
        raise CommandError("unknown_member", 400, min(ids - found))
    s.query(Member).filter(Member.family_id == f.id, Member.id.not_in(ids)).update({Member.family_id: None})
    if ids:
        s.query(Member).filter(Member.id.in_(ids)).update({Member.family_id: f.id})


def _check_payer(s: Session, f: Family) -> None:
    if f.payer_member_id is None:
        return
    payer = s.get(Member, f.payer_member_id)
    if payer is None or payer.family_id != f.id:
        raise CommandError("payer_not_in_family", 400)


@command("family_list", "All families with their members and who pays.", input=In, output=FamilyList,
         method="GET", path="/families", tag="members")
def family_list(ctx: Context, _: In) -> FamilyList:
    families = ctx.session.scalars(select(Family).order_by(func.lower(Family.name)))
    return FamilyList(items=[family_out(ctx.session, f) for f in families])


@command("family_get", "One family with its members.", input=ById, output=FamilyOut, method="GET",
         path="/families/{id}", tag="members")
def family_get(ctx: Context, p: ById) -> FamilyOut:
    f = ctx.session.get(Family, p.id)
    if f is None:
        raise NotFound()
    return family_out(ctx.session, f)


@command("family_create", "Add a family. Members listed move into it (out of another family). The payer must be "
         "one of them.", input=FamilyIn, output=FamilyOut, method="POST", path="/families", tag="members")
def family_create(ctx: Context, p: FamilyIn) -> FamilyOut:
    s = ctx.session
    f = Family(name=p.name, notes=p.notes)
    s.add(f)
    s.flush()
    _set_family_members(s, f, p.member_ids)
    s.flush()
    f.payer_member_id = p.payer_member_id
    _check_payer(s, f)
    return family_out(s, f)


@command("family_update", "Change a family: name, notes, payer; `member_ids` replaces the members (those left out "
         "stay members of the club, only without family).", input=FamilyUpdate, output=FamilyOut,
         method="PATCH", path="/families/{id}", tag="members")
def family_update(ctx: Context, p: FamilyUpdate) -> FamilyOut:
    s = ctx.session
    f = s.get(Family, p.id)
    if f is None:
        raise NotFound()
    if p.name is not None:
        f.name = p.name
    if p.notes is not None:
        f.notes = p.notes
    if p.member_ids is not None:
        _set_family_members(s, f, p.member_ids)
        s.flush()
    if p.clear_payer:
        f.payer_member_id = None
    elif p.payer_member_id is not None:
        f.payer_member_id = p.payer_member_id
    if f.payer_member_id is not None and p.member_ids is not None and f.payer_member_id not in p.member_ids:
        f.payer_member_id = None
    _check_payer(s, f)
    return family_out(s, f)


@command("family_delete", "Delete a family; its members stay members of the club, without family.", input=ById,
         output=Ok, method="DELETE", path="/families/{id}", tag="members")
def family_delete(ctx: Context, p: ById) -> Ok:
    s = ctx.session
    f = s.get(Family, p.id)
    if f is None:
        raise NotFound()
    s.query(Member).filter(Member.family_id == f.id).update({Member.family_id: None})
    s.delete(f)
    return Ok()


__all__ = ["ShortText", "member_out", "status_of"]
