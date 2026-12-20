"""Structure of the club: departments (Abteilungen / Vereinsbereiche, each with its own fees) and training groups.

Every level is optional (Kristian, 2026-12-20): a club may have no departments and no groups at all, groups without
departments, or departments without groups. A member can be in several groups, as participant, coach or helper."""

from typing import Annotated

from pydantic import BaseModel, StringConstraints
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from . import settings as club_settings
from .commands import CommandError, Context, NotFound, command
from .dates import today
from .models import Department, Member, MemberDepartment, MemberGroup, SportGroup
from .schemas import ById, Empty, In, Name, Ok, Out

Description = Annotated[str, StringConstraints(max_length=500)]


# --- contact persons: club -> department -> group, each level inherits what it leaves empty -------------------------

class ClubContacts(BaseModel):
    contact_member_id: int | None = None
    deputy_member_id: int | None = None


class PersonRef(Out):
    member_id: int
    name: str
    phone: str
    email: str
    source: str  # where it comes from: "own", "department" or "club"


class Contacts(Out):
    contact: PersonRef | None  # the main contact person in effect (own or inherited)
    deputy: PersonRef | None
    own_contact_member_id: int | None  # what is set on this level itself; None = inherited
    own_deputy_member_id: int | None


def _person(s: Session, member_id: int | None, source: str) -> PersonRef | None:
    m = s.get(Member, member_id) if member_id else None
    if m is None:
        return None
    return PersonRef(member_id=m.id, name=f"{m.first_name} {m.last_name}", phone=m.phone, email=m.email, source=source)


def _effective(s: Session, levels: list[tuple[str, int | None, int | None]]) -> Contacts:
    """`levels` from the own level up to the club: (source, contact id, deputy id). The first level that names
    someone wins, separately for contact and deputy."""
    contact = next((_person(s, c, src) for src, c, _ in levels if c and _person(s, c, src)), None)
    deputy = next((_person(s, d, src) for src, _, d in levels if d and _person(s, d, src)), None)
    own = levels[0]
    return Contacts(contact=contact, deputy=deputy, own_contact_member_id=own[1], own_deputy_member_id=own[2])


def club_contacts_of(s: Session) -> Contacts:
    c = club_settings.load(s, "contacts", ClubContacts)
    return _effective(s, [("own", c.contact_member_id, c.deputy_member_id)])


def department_contacts(s: Session, d: Department) -> Contacts:
    c = club_settings.load(s, "contacts", ClubContacts)
    return _effective(s, [("own", d.contact_member_id, d.deputy_member_id),
                          ("club", c.contact_member_id, c.deputy_member_id)])


def group_contacts(s: Session, g: SportGroup) -> Contacts:
    c = club_settings.load(s, "contacts", ClubContacts)
    levels = [("own", g.contact_member_id, g.deputy_member_id)]
    d = s.get(Department, g.department_id) if g.department_id else None
    if d is not None:
        levels.append(("department", d.contact_member_id, d.deputy_member_id))
    levels.append(("club", c.contact_member_id, c.deputy_member_id))
    return _effective(s, levels)


def _check_member(s: Session, member_id: int | None) -> None:
    if member_id is not None and s.get(Member, member_id) is None:
        raise CommandError("unknown_member", 400, member_id)


class ContactsUpdate(In):
    """Main contact person and deputy. Left out: unchanged; 0: empty again (inherited from above)."""

    contact_member_id: int | None = None
    deputy_member_id: int | None = None


def _set_contacts(s: Session, target, p: BaseModel) -> None:
    for name in ("contact_member_id", "deputy_member_id"):
        value = getattr(p, name)
        if value is None:
            continue
        _check_member(s, value or None)
        setattr(target, name, value or None)


@command("club_contacts", "The club's main contact person and deputy (departments and groups inherit them).",
         input=Empty, output=Contacts, method="GET", path="/club/contacts", tag="structure")
def club_contacts(ctx: Context, _: Empty) -> Contacts:
    return club_contacts_of(ctx.session)


@command("club_contacts_update", "Set the club's main contact person or deputy (member ids; 0 empties).",
         input=ContactsUpdate, output=Contacts, method="PATCH", path="/club/contacts", tag="structure")
def club_contacts_update(ctx: Context, p: ContactsUpdate) -> Contacts:
    c = club_settings.load(ctx.session, "contacts", ClubContacts)
    _set_contacts(ctx.session, c, p)
    club_settings.store(ctx.session, "contacts", c)
    return club_contacts_of(ctx.session)


class GroupOut(Out):
    id: int
    department_id: int | None
    name: str
    description: str
    sort: int
    members: int  # participants
    coaches: int  # coaches and helpers
    contacts: Contacts


class DepartmentOut(Out):
    id: int
    name: str
    description: str
    sort: int
    members: int  # current members (no end date or an end date not yet reached)
    contacts: Contacts
    groups: list[GroupOut]


class DepartmentList(Out):
    items: list[DepartmentOut]
    groups_without_department: list[GroupOut]


Counts = dict[int, tuple[int, int]]


def _group_counts(s: Session) -> Counts:
    """Per group: (participants, coaches and helpers)."""
    out: dict[int, list[int]] = {}
    rows = s.execute(select(MemberGroup.group_id, MemberGroup.role, func.count())
                     .group_by(MemberGroup.group_id, MemberGroup.role))
    for gid, role, n in rows:
        out.setdefault(gid, [0, 0])[0 if role == "participant" else 1] += n
    return {gid: (a, b) for gid, (a, b) in out.items()}


def _department_counts(s: Session, day: str) -> dict[int, int]:
    rows = s.execute(
        select(MemberDepartment.department_id, func.count(func.distinct(MemberDepartment.member_id)))
        .where((MemberDepartment.left_on.is_(None)) | (MemberDepartment.left_on >= day))
        .group_by(MemberDepartment.department_id))
    return {did: n for did, n in rows}


def _group_out(s: Session, g: SportGroup, counts: Counts) -> GroupOut:
    members, coaches = counts.get(g.id, (0, 0))
    return GroupOut(id=g.id, department_id=g.department_id, name=g.name, description=g.description, sort=g.sort,
                    members=members, coaches=coaches, contacts=group_contacts(s, g))


def department_out(s: Session, d: Department) -> DepartmentOut:
    groups = s.scalars(select(SportGroup).where(SportGroup.department_id == d.id)
                       .order_by(SportGroup.sort, func.lower(SportGroup.name)))
    gcounts = _group_counts(s)
    return DepartmentOut(id=d.id, name=d.name, description=d.description, sort=d.sort,
                         members=_department_counts(s, today().isoformat()).get(d.id, 0),
                         contacts=department_contacts(s, d),
                         groups=[_group_out(s, g, gcounts) for g in groups])


@command("department_list", "The structure of the club: departments with their groups, groups without department, "
         "and how many current members each has.",
         input=Empty, output=DepartmentList, method="GET", path="/departments", tag="structure")
def department_list(ctx: Context, _: Empty) -> DepartmentList:
    s = ctx.session
    gcounts, dcounts = _group_counts(s), _department_counts(s, today().isoformat())
    groups: dict[int | None, list[GroupOut]] = {}
    for g in s.scalars(select(SportGroup).order_by(SportGroup.sort, func.lower(SportGroup.name))):
        groups.setdefault(g.department_id, []).append(_group_out(s, g, gcounts))
    items = [DepartmentOut(id=d.id, name=d.name, description=d.description, sort=d.sort, members=dcounts.get(d.id, 0),
                           contacts=department_contacts(s, d), groups=groups.get(d.id, []))
             for d in s.scalars(select(Department).order_by(Department.sort, func.lower(Department.name)))]
    return DepartmentList(items=items, groups_without_department=groups.get(None, []))


class DepartmentIn(ContactsUpdate):
    name: Name
    description: Description = ""
    sort: int = 0


class DepartmentUpdate(ContactsUpdate):
    id: int
    name: Name | None = None
    description: Description | None = None
    sort: int | None = None


def _unique_department(s: Session, name: str, own_id: int | None = None) -> None:
    found = s.scalar(select(Department).where(Department.name == name))
    if found is not None and found.id != own_id:
        raise CommandError("name_taken", 409, name)


@command("department_create", "Add a department.", input=DepartmentIn, output=DepartmentOut, method="POST",
         path="/departments", tag="structure")
def department_create(ctx: Context, p: DepartmentIn) -> DepartmentOut:
    _unique_department(ctx.session, p.name)
    d = Department(name=p.name, description=p.description, sort=p.sort)
    _set_contacts(ctx.session, d, p)
    ctx.session.add(d)
    ctx.session.flush()
    return department_out(ctx.session, d)


@command("department_update", "Rename a department or change its description or position.", input=DepartmentUpdate,
         output=DepartmentOut, method="PATCH", path="/departments/{id}", tag="structure")
def department_update(ctx: Context, p: DepartmentUpdate) -> DepartmentOut:
    d = ctx.session.get(Department, p.id)
    if d is None:
        raise NotFound()
    if p.name is not None:
        _unique_department(ctx.session, p.name, d.id)
        d.name = p.name
    if p.description is not None:
        d.description = p.description
    if p.sort is not None:
        d.sort = p.sort
    _set_contacts(ctx.session, d, p)
    return department_out(ctx.session, d)


@command("department_delete", "Delete a department. Only possible while no member was ever in it and it has no "
         "groups: a department with a history is renamed instead.", input=ById, output=Ok, method="DELETE",
         path="/departments/{id}", tag="structure")
def department_delete(ctx: Context, p: ById) -> Ok:
    s = ctx.session
    d = s.get(Department, p.id)
    if d is None:
        raise NotFound()
    members = s.scalar(select(func.count()).select_from(MemberDepartment)
                       .where(MemberDepartment.department_id == d.id)) or 0
    groups = s.scalar(select(func.count()).select_from(SportGroup).where(SportGroup.department_id == d.id)) or 0
    if members or groups:
        raise CommandError("department_in_use", 409, members, groups)
    s.delete(d)
    return Ok()


class GroupIn(ContactsUpdate):
    department_id: int | None = None
    name: Name
    description: Description = ""
    sort: int = 0


class GroupUpdate(ContactsUpdate):
    id: int
    department_id: int | None = None
    no_department: bool = False  # take the group out of its department
    name: Name | None = None
    description: Description | None = None
    sort: int | None = None


def _check_group(s: Session, department_id: int | None, name: str, own_id: int | None = None) -> None:
    if department_id is not None and s.get(Department, department_id) is None:
        raise CommandError("unknown_department", 400, department_id)
    same_place = SportGroup.department_id.is_(None) if department_id is None else (
        SportGroup.department_id == department_id)
    found = s.scalar(select(SportGroup).where(same_place, func.lower(SportGroup.name) == name.lower()))
    if found is not None and found.id != own_id:
        raise CommandError("name_taken", 409, name)


@command("group_create", "Add a training group, in a department or on its own.", input=GroupIn, output=GroupOut,
         method="POST", path="/groups", tag="structure")
def group_create(ctx: Context, p: GroupIn) -> GroupOut:
    _check_group(ctx.session, p.department_id, p.name)
    g = SportGroup(department_id=p.department_id, name=p.name, description=p.description, sort=p.sort)
    _set_contacts(ctx.session, g, p)
    ctx.session.add(g)
    ctx.session.flush()
    return _group_out(ctx.session, g, {})


@command("group_update", "Rename a group, move it to another department or out of it, or change its description or "
         "position.",
         input=GroupUpdate, output=GroupOut, method="PATCH", path="/groups/{id}", tag="structure")
def group_update(ctx: Context, p: GroupUpdate) -> GroupOut:
    s = ctx.session
    g = s.get(SportGroup, p.id)
    if g is None:
        raise NotFound()
    department_id = None if p.no_department else (
        p.department_id if p.department_id is not None else g.department_id)
    name = p.name if p.name is not None else g.name
    _check_group(s, department_id, name, g.id)
    g.department_id, g.name = department_id, name
    if p.description is not None:
        g.description = p.description
    if p.sort is not None:
        g.sort = p.sort
    _set_contacts(s, g, p)
    return _group_out(s, g, _group_counts(s))


@command("group_delete", "Delete a training group; its participants and coaches stay members of the club, only the "
         "assignment to it ends.",
         input=ById, output=Ok, method="DELETE", path="/groups/{id}", tag="structure")
def group_delete(ctx: Context, p: ById) -> Ok:
    g = ctx.session.get(SportGroup, p.id)
    if g is None:
        raise NotFound()
    ctx.session.delete(g)
    return Ok()
