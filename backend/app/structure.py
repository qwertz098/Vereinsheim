"""Structure of the club: departments (Abteilungen / Vereinsbereiche, each with its own fees) and training groups.

Every level is optional (Kristian, 2026-12-20): a club may have no departments and no groups at all, groups without
departments, or departments without groups. A member can be in several groups, as participant, coach or helper.

Contact persons: the club, every department and every group have a main contact and a deputy; what a level leaves
empty comes from the level above (club → department → group). Update rules as in members.py: left out stays, null
clears (then the level above applies).
"""

from typing import Annotated

from pydantic import BaseModel, StringConstraints
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from . import settings as club_settings
from .commands import CommandError, Context, NotFound, command
from .dates import today
from .members import department_current, group_current, member_current
from .models import AdmissionFee, Department, Member, MemberDepartment, MemberGroup, SportGroup
from .schemas import ById, Empty, In, Name, Ok, Out

Description = Annotated[str, StringConstraints(max_length=500)]


# --- contact persons -------------------------------------------------------------------------------------------------

class ClubContacts(BaseModel):
    contact_member_id: int | None = None
    deputy_member_id: int | None = None


class PersonRef(Out):
    member_id: int
    name: str
    phone: str  # for the administration only; coach views and the website get their own, smaller form
    email: str
    source: str  # where it comes from: "own", "department" or "club"


class Contacts(Out):
    contact: PersonRef | None  # the main contact person in effect (own or inherited)
    deputy: PersonRef | None
    own_contact_member_id: int | None  # what is set on this level itself; None = inherited
    own_deputy_member_id: int | None


Level = tuple[str, int | None, int | None]  # (source, contact id, deputy id)


class Resolver:
    """Works out the contact persons of many levels with two queries in all (club setting, the members named)."""

    def __init__(self, s: Session, departments: list[Department], groups: list[SportGroup]):
        club = club_settings.load(s, "contacts", ClubContacts)
        self.club: Level = ("club", club.contact_member_id, club.deputy_member_id)
        self.departments = {d.id: d for d in departments}
        levels: list[Department | SportGroup] = [*departments, *groups]
        ids = {i for x in levels for i in (x.contact_member_id, x.deputy_member_id) if i}
        ids |= {i for i in (club.contact_member_id, club.deputy_member_id) if i}
        # an archived member counts as not set (the level above applies) until unarchived; the id stays
        self.people = {m.id: m for m in s.scalars(select(Member).where(
            Member.id.in_(ids), Member.archived_on.is_(None)))} if ids else {}

    def _person(self, member_id: int | None, source: str) -> PersonRef | None:
        m = self.people.get(member_id) if member_id else None
        if m is None:
            return None
        return PersonRef(member_id=m.id, name=f"{m.first_name} {m.last_name}", phone=m.phone, email=m.email,
                         source=source)

    def _effective(self, levels: list[Level]) -> Contacts:
        contact = next((p for src, c, _ in levels if (p := self._person(c, src))), None)
        deputy = next((p for src, _, d in levels if (p := self._person(d, src))), None)
        own = levels[0]
        return Contacts(contact=contact, deputy=deputy, own_contact_member_id=own[1], own_deputy_member_id=own[2])

    def club_contacts(self) -> Contacts:
        return self._effective([("own", self.club[1], self.club[2])])

    def department(self, d: Department) -> Contacts:
        return self._effective([("own", d.contact_member_id, d.deputy_member_id), self.club])

    def group(self, g: SportGroup) -> Contacts:
        levels: list[Level] = [("own", g.contact_member_id, g.deputy_member_id)]
        d = self.departments.get(g.department_id) if g.department_id else None
        if d is not None:
            levels.append(("department", d.contact_member_id, d.deputy_member_id))
        levels.append(self.club)
        return self._effective(levels)


class ContactsUpdate(In):
    """Main contact person and deputy (member ids). Left out: unchanged; null: empty, the level above applies."""

    contact_member_id: int | None = None
    deputy_member_id: int | None = None


def _set_contacts(s: Session, target, p: BaseModel) -> None:
    for name in ("contact_member_id", "deputy_member_id"):
        if name not in p.model_fields_set:
            continue
        value = getattr(p, name)
        person = s.get(Member, value) if value is not None else None
        if value is not None and person is None:
            raise CommandError("unknown_member", 400, value)
        if person is not None and person.archived_on is not None and value != getattr(target, name):
            raise CommandError("member_archived", 409, person.archived_on)
        setattr(target, name, value)
    if target.contact_member_id is not None and target.contact_member_id == target.deputy_member_id:
        raise CommandError("deputy_is_contact", 400)


def forget_contact(s: Session, member_id: int) -> None:
    """A member is deleted: take them out of the club's contact setting (the tables clear by their foreign keys)."""
    club = club_settings.load(s, "contacts", ClubContacts)
    if member_id in (club.contact_member_id, club.deputy_member_id):
        club_settings.store(s, "contacts", ClubContacts(
            contact_member_id=None if club.contact_member_id == member_id else club.contact_member_id,
            deputy_member_id=None if club.deputy_member_id == member_id else club.deputy_member_id))


@command("club_contacts", "The club's main contact person and deputy (departments and groups inherit them).",
         input=Empty, output=Contacts, method="GET", path="/club/contacts", tag="structure")
def club_contacts(ctx: Context, _: Empty) -> Contacts:
    return Resolver(ctx.session, [], []).club_contacts()


@command("club_contacts_update", "Set the club's main contact person or deputy (member ids; null empties).",
         input=ContactsUpdate, output=Contacts, method="PATCH", path="/club/contacts", tag="structure")
def club_contacts_update(ctx: Context, p: ContactsUpdate) -> Contacts:
    c = club_settings.load(ctx.session, "contacts", ClubContacts)
    _set_contacts(ctx.session, c, p)
    club_settings.store(ctx.session, "contacts", c)
    return Resolver(ctx.session, [], []).club_contacts()


# --- departments and groups ------------------------------------------------------------------------------------------

class GroupOut(Out):
    id: int
    department_id: int | None
    name: str
    description: str
    sort: int
    members: int  # current participants
    coaches: int  # current coaches and helpers
    contacts: Contacts


class DepartmentOut(Out):
    id: int
    name: str
    description: str
    sort: int
    members: int  # current members
    contacts: Contacts
    groups: list[GroupOut]


class DepartmentList(Out):
    items: list[DepartmentOut]
    groups_without_department: list[GroupOut]


Counts = dict[int, tuple[int, int]]


def _group_counts(s: Session, day: str) -> Counts:
    """Per group: (participants, coaches and helpers), counting only today's members."""
    out: dict[int, list[int]] = {}
    rows = s.execute(select(MemberGroup.group_id, MemberGroup.role, func.count()).join(Member)
                     .where(member_current(day), group_current(day)).group_by(MemberGroup.group_id, MemberGroup.role))
    for gid, role, n in rows.all():
        out.setdefault(gid, [0, 0])[0 if role == "participant" else 1] += n
    return {gid: (a, b) for gid, (a, b) in out.items()}


def _department_counts(s: Session, day: str) -> dict[int, int]:
    rows = s.execute(
        select(MemberDepartment.department_id, func.count(func.distinct(MemberDepartment.member_id))).join(Member)
        .where(department_current(day), member_current(day)).group_by(MemberDepartment.department_id))
    return {did: n for did, n in rows.all()}


def _group_out(g: SportGroup, counts: Counts, resolver: Resolver) -> GroupOut:
    members, coaches = counts.get(g.id, (0, 0))
    return GroupOut(id=g.id, department_id=g.department_id, name=g.name, description=g.description, sort=g.sort,
                    members=members, coaches=coaches, contacts=resolver.group(g))


def _structure(s: Session) -> DepartmentList:
    day = today().isoformat()
    departments = list(s.scalars(select(Department).order_by(Department.sort, Department.name.collate("vh_fold"))))
    groups = list(s.scalars(select(SportGroup).order_by(SportGroup.sort, SportGroup.name.collate("vh_fold"))))
    resolver = Resolver(s, departments, groups)
    gcounts, dcounts = _group_counts(s, day), _department_counts(s, day)
    by_department: dict[int | None, list[GroupOut]] = {}
    for g in groups:
        by_department.setdefault(g.department_id, []).append(_group_out(g, gcounts, resolver))
    return DepartmentList(
        items=[DepartmentOut(id=d.id, name=d.name, description=d.description, sort=d.sort,
                             members=dcounts.get(d.id, 0), contacts=resolver.department(d),
                             groups=by_department.get(d.id, [])) for d in departments],
        groups_without_department=by_department.get(None, []))


@command("department_list", "The structure of the club: departments with their groups, groups without department, "
         "contact persons, and how many current members each has.", input=Empty, output=DepartmentList, method="GET",
         path="/departments", tag="structure")
def department_list(ctx: Context, _: Empty) -> DepartmentList:
    return _structure(ctx.session)


def _department_out(s: Session, d: Department) -> DepartmentOut:
    return next(x for x in _structure(s).items if x.id == d.id)


def _group_result(s: Session, g: SportGroup) -> GroupOut:
    structure = _structure(s)
    return next(x for x in [*structure.groups_without_department, *(y for d in structure.items for y in d.groups)]
                if x.id == g.id)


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
    found = s.scalar(select(Department).where(func.vh_fold(Department.name) == func.vh_fold(name)))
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
    return _department_out(ctx.session, d)


@command("department_update", "Rename a department, change its description, position or contact persons.",
         input=DepartmentUpdate, output=DepartmentOut, method="PATCH", path="/departments/{id}", tag="structure")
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
    ctx.session.flush()
    return _department_out(ctx.session, d)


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
    # charged admission fees are history of the fees: they keep the department (deleting it is refused)
    charged = s.scalar(select(func.count()).select_from(AdmissionFee).where(
        AdmissionFee.department_id == d.id, AdmissionFee.run_id.is_not(None))) or 0
    if charged:
        raise CommandError("department_has_admissions", 409, charged)
    s.execute(delete(AdmissionFee).where(AdmissionFee.department_id == d.id))  # waivers of fees no longer due
    s.delete(d)
    return Ok()


class GroupIn(ContactsUpdate):
    department_id: int | None = None
    name: Name
    description: Description = ""
    sort: int = 0


class GroupUpdate(ContactsUpdate):
    id: int
    department_id: int | None = None  # null: out of its department
    name: Name | None = None
    description: Description | None = None
    sort: int | None = None


def _check_group(s: Session, department_id: int | None, name: str, own_id: int | None = None) -> None:
    if department_id is not None and s.get(Department, department_id) is None:
        raise CommandError("unknown_department", 400, department_id)
    same_place = SportGroup.department_id.is_(None) if department_id is None else (
        SportGroup.department_id == department_id)
    found = s.scalar(select(SportGroup).where(same_place, func.vh_fold(SportGroup.name) == func.vh_fold(name)))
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
    return _group_result(ctx.session, g)


@command("group_update", "Rename a group, move it to another department (null: out of it), change its description, "
         "position or contact persons.", input=GroupUpdate, output=GroupOut, method="PATCH", path="/groups/{id}",
         tag="structure")
def group_update(ctx: Context, p: GroupUpdate) -> GroupOut:
    s = ctx.session
    g = s.get(SportGroup, p.id)
    if g is None:
        raise NotFound()
    department_id = p.department_id if "department_id" in p.model_fields_set else g.department_id
    name = p.name if p.name is not None else g.name
    _check_group(s, department_id, name, g.id)
    g.department_id, g.name = department_id, name
    if p.description is not None:
        g.description = p.description
    if p.sort is not None:
        g.sort = p.sort
    _set_contacts(s, g, p)
    s.flush()
    return _group_result(s, g)


@command("group_delete", "Delete a training group (refused while attendance is entered for it); its participants "
         "and coaches stay members of the club, only the assignment to it ends.", input=ById, output=Ok,
         method="DELETE", path="/groups/{id}", tag="structure")
def group_delete(ctx: Context, p: ById) -> Ok:
    from .attendance.core import before_group_delete

    g = ctx.session.get(SportGroup, p.id)
    if g is None:
        raise NotFound()
    before_group_delete(ctx.session, g.id)  # refused with attendance entered (decisions 2026-12-21)
    ctx.session.delete(g)
    return Ok()
