"""Members, their contacts, department memberships, groups and bank data; families.

Update rules for every command here: a field left out stays as it is; a field given as null is cleared (refused for
fields that must have a value); a given list replaces the old list, and list items with an `id` are kept and changed
in place, so later records (fees, consents, attendance) can point at them.

A member's IBAN is stored encrypted (crypto.py) and shown masked; the full IBAN only comes from `member_bank_get`,
which is written to the audit log like a change. Account details that are no IBAN (a US account with its routing
number; clubs outside the euro) are free text, kept the same way (encrypted, masked in lists, same rights).
"""

import json
from collections.abc import Callable
from datetime import date
from itertools import chain, count
from typing import Annotated, Any, Literal

from pydantic import AfterValidator, BeforeValidator, Field, StringConstraints, model_validator
from sqlalchemy import ColumnElement, Select, and_, exists, func, or_, select
from sqlalchemy.orm import Session

from . import amendments, crypto, demoguard, iban, links
from . import settings as club_settings
from .archive import check_may_read, check_not_archived
from .commands import CommandError, Context, NotFound, command
from .dates import age_on, iso, parse, today
from .feeruns import leaving_day, uses_sepa
from .models import (
    AdmissionFee,
    Department,
    Family,
    FeeItem,
    FeeRun,
    Member,
    MemberContact,
    MemberDepartment,
    MemberDocument,
    MemberGroup,
    MemberPause,
    MemberPeriod,
    SportGroup,
    utcnow,
)
from .schemas import ById, Email, In, Language, Line, Name, Ok, Out, ShortText, one_line


def _plausible(d: date) -> date:
    if not date(1900, 1, 1) <= d <= date(2100, 12, 31):
        raise ValueError("date outside 1900–2100")
    return d


Day = Annotated[date, AfterValidator(_plausible)]
LongText = Annotated[str, StringConstraints(max_length=4000)]
Phone = Annotated[str, StringConstraints(max_length=40, pattern=r"^[0-9+()/ .-]*$")]
Country = Annotated[str, BeforeValidator(lambda v: v.strip().upper() if isinstance(v, str) else v),
                    StringConstraints(pattern=r"^[A-Z]{2}$")]
MemberNo = Annotated[str, StringConstraints(min_length=1, max_length=20, pattern=r"^[A-Za-z0-9./-]+$")]
MandateRef = Annotated[str, StringConstraints(min_length=1, max_length=35, pattern=r"^[A-Za-z0-9+?/:().,'-]+$")]
Gender = Literal["", "f", "m", "d"]
ACCOUNT_MAX = 200  # characters of free-text account details
ContactKind = Literal["guardian", "emergency", "other"]
GroupRole = Literal["participant", "coach", "helper"]
Status = Literal["upcoming", "active", "leaving", "left", "withdrawn"]


# --- "current on a day": one definition for lists, counts and later the fee run -------------------------------------

def member_current(day: str) -> ColumnElement[bool]:
    """A member on `day`: joined on or before it, not yet left, not withdrawn before the start."""
    return and_(Member.joined_on <= day, or_(Member.left_on.is_(None), Member.left_on >= day),
                Member.withdrawn_on.is_(None))


def department_current(day: str) -> ColumnElement[bool]:
    """A department membership on `day` (its own dates; they always lie within the member's, see _check)."""
    return and_(MemberDepartment.joined_on <= day,
                or_(MemberDepartment.left_on.is_(None), MemberDepartment.left_on >= day))


def group_current(day: str) -> ColumnElement[bool]:
    """A group membership on `day` (rows keep their history: since/until)."""
    return and_(MemberGroup.since <= day, or_(MemberGroup.until.is_(None), MemberGroup.until >= day))


def pause_on(day: str) -> ColumnElement[bool]:
    """A pause that covers `day` (rows of member_pause)."""
    return and_(MemberPause.first_day <= day, or_(MemberPause.last_day.is_(None), MemberPause.last_day >= day))


def member_paused(day: str) -> ColumnElement[bool]:
    """The membership rests on `day`. Whether the person is a member then is `member_current`'s question."""
    return exists().where(MemberPause.member_id == Member.id, pause_on(day))


def paused_on(m: Member, day: date) -> bool:
    """A member on `day` whose membership rests then."""
    d = day.isoformat()
    return status_of(m, day) in ("active", "leaving") and any(
        x.first_day <= d and (x.last_day is None or x.last_day >= d) for x in m.pauses)


def status_of(m: Member, day: date) -> Status:
    d = day.isoformat()
    if m.withdrawn_on is not None:
        return "withdrawn"
    if m.joined_on > d:
        return "upcoming"
    if m.left_on is not None and m.left_on < d:
        return "left"
    if m.left_on is not None or m.notice_on is not None:
        return "leaving"
    return "active"


# --- inputs ----------------------------------------------------------------------------------------------------------

class DepartmentMembershipIn(In):
    id: int | None = None  # an existing row to keep and change
    department_id: int
    joined_on: Day
    left_on: Day | None = None

    @model_validator(mode="after")
    def _order(self) -> "DepartmentMembershipIn":
        if self.left_on and self.left_on < self.joined_on:
            raise ValueError("left_on is before joined_on")
        return self


class GroupMembershipIn(In):
    id: int | None = None  # an existing row to keep and change (else the open row of that group, if any)
    group_id: int
    role: GroupRole = "participant"
    since: Day | None = None  # default: the joining day for a new member, else today (not before joining)
    until: Day | None = None  # the last day in the group; leaving it out keeps the membership open


class PauseIn(In):
    id: int | None = None  # an existing pause to keep and change
    first_day: Day
    last_day: Day | None = None  # the last day it rests; null: until further notice

    @model_validator(mode="after")
    def _order(self) -> "PauseIn":
        if self.last_day and self.last_day < self.first_day:
            raise ValueError("last_day is before first_day")
        return self


class ContactIn(In):
    id: int | None = None  # an existing contact to keep and change
    kind: ContactKind
    name: Name
    relation: ShortText = ""
    phone: Phone = ""
    email: Email = ""
    whatsapp_on: Day | None = None
    info_opt_out: bool = False
    receives_messages: bool = True
    notes: LongText = ""


class MemberFields(In):
    member_no: MemberNo | None = None
    first_name: Name | None = None
    last_name: Name | None = None
    birth_date: Day | None = None
    gender: Gender | None = None
    street: Line | None = None  # one line: no control characters (they break spreadsheets and addresses)
    postcode: Annotated[str, StringConstraints(max_length=12), AfterValidator(one_line)] | None = None
    city: Line | None = None
    country: Country | None = None
    phone: Phone | None = None
    email: Email | None = None
    whatsapp_on: Day | None = None
    info_opt_out: bool | None = None
    language: Language | None = None
    joined_on: Day | None = None
    notice_on: Day | None = None
    left_on: Day | None = None
    family_id: int | None = None
    account_holder: Line | None = None
    iban: Annotated[str, StringConstraints(max_length=42)] | None = Field(
        default=None, description="Write only; null or \"\" removes it. Answers show only a masked form.")
    bic: Annotated[str, StringConstraints(max_length=11)] | None = None
    mandate_ref: MandateRef | None = None
    mandate_signed_on: Day | None = None
    account_details: Annotated[str, StringConstraints(max_length=ACCOUNT_MAX)] | None = Field(
        default=None, description="Account details that are no IBAN (e.g. a US account and routing number), one line. "
        "Write only; null or \"\" removes them, an IBAN given replaces them (and the other way round).")
    notes: LongText | None = None
    departments: list[DepartmentMembershipIn] | None = Field(default=None, max_length=50)
    groups: list[GroupMembershipIn] | None = Field(default=None, max_length=100)
    contacts: list[ContactIn] | None = Field(default=None, max_length=20)
    pauses: list[PauseIn] | None = Field(default=None, max_length=50, description=(
        "When the membership rests (first and last day included). The person stays a member; fees, votes and work "
        "hours follow the club's settings."))


class MemberCreate(MemberFields):
    first_name: Name
    last_name: Name
    joined_on: Day


class EarlierIn(In):
    id: int  # an earlier membership of this member (they are made by joining again, not here)
    joined_on: Day
    notice_on: Day | None = None
    left_on: Day


# the treasurer's fields (roles.py)
BANK_FIELDS = {"id", "account_holder", "iban", "bic", "mandate_ref", "mandate_signed_on", "account_details",
               "mandate_change"}


class MemberUpdate(MemberFields):
    id: int
    mandate_change: Literal["amend", "new"] | None = Field(default=None, description=(
        "When the IBAN or mandate reference of a member with a mandate changes: \"amend\" (default) keeps the mandate "
        "and the next debit carries the SEPA amendment details; \"new\" records a newly signed mandate (needs a new "
        "reference and signature date, no amendment details, lifts a stop after a return)."))
    earlier: list[EarlierIn] | None = Field(default=None, max_length=50, description=(
        "Corrections of earlier memberships (by id); those left out stay as they are."))


# Fields that must keep a value: null for them is an error, not "clear".
REQUIRED = frozenset({"first_name", "last_name", "joined_on"})


# --- outputs ---------------------------------------------------------------------------------------------------------

class DepartmentMembershipOut(Out):
    id: int
    department_id: int
    department: str
    joined_on: date
    left_on: date | None


class GroupMembershipOut(Out):
    id: int
    group_id: int
    group: str
    role: GroupRole
    since: date
    until: date | None
    current: bool  # in the group today


class ContactOut(Out):
    id: int
    kind: ContactKind
    name: str
    relation: str
    phone: str
    email: str
    whatsapp_on: date | None
    info_opt_out: bool
    receives_messages: bool
    notes: str


class PeriodOut(Out):
    id: int
    joined_on: date
    notice_on: date | None
    left_on: date


class PauseOut(Out):
    id: int
    first_day: date
    last_day: date | None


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
    info_opt_out: bool
    language: str
    joined_on: date
    notice_on: date | None
    left_on: date | None
    withdrawn_on: date | None  # withdrawn before the membership began: it never took effect
    archived_on: date | None  # archived (archive.py): hidden from lists, searches and messages
    retention_due: bool  # archived and its retention period is over: may be deleted for good
    status: Status
    cancellation_id: int | None  # the signed cancellation (or withdrawal) behind notice_on/left_on/withdrawn_on
    earlier: list[PeriodOut]  # earlier memberships of someone who joined again, oldest first
    pauses: list[PauseOut]  # when the membership rests, oldest first
    paused: bool  # it rests today
    family: FamilyRef | None
    account_holder: str
    iban_masked: str
    has_iban: bool
    bic: str
    mandate_ref: str | None
    mandate_signed_on: date | None
    # what the next debit tells the bank about a change within the mandate (amendments.KINDS)
    mandate_amendment: list[Literal["mandate_ref", "iban", "account", "creditor_id", "creditor_name"]]
    account_masked: str  # free-text account details, masked: "•••• 6789"
    has_account_details: bool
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
    paused: bool  # the membership rests today
    family: FamilyRef | None
    departments: list[str]
    iban_masked: str  # the IBAN masked, else the masked account details


class MemberPage(Out):
    total: int
    items: list[MemberRow]


# --- helpers ---------------------------------------------------------------------------------------------------------

def _age(m: Member, day: date) -> int | None:
    birth = parse(m.birth_date)
    return age_on(birth, day) if birth else None


def member_out(s: Session, m: Member) -> MemberOut:
    day = today()
    d_iso = day.isoformat()
    names = dict(s.execute(select(Department.id, Department.name)).all())
    group_names = dict(s.execute(select(SportGroup.id, SportGroup.name)).all())
    family = s.get(Family, m.family_id) if m.family_id else None
    return MemberOut(
        id=m.id, member_no=m.member_no, first_name=m.first_name, last_name=m.last_name,
        birth_date=parse(m.birth_date), age=_age(m, day), gender=m.gender, street=m.street, postcode=m.postcode,
        city=m.city, country=m.country, phone=m.phone, email=m.email, whatsapp_on=parse(m.whatsapp_on),
        info_opt_out=m.info_opt_out, language=m.language, joined_on=date.fromisoformat(m.joined_on),
        notice_on=parse(m.notice_on), left_on=parse(m.left_on), withdrawn_on=parse(m.withdrawn_on),
        archived_on=parse(m.archived_on), retention_due=m.retention_due_on is not None,
        status=status_of(m, day), cancellation_id=cancellation_on_file(s, m),
        earlier=[PeriodOut(id=e.id, joined_on=date.fromisoformat(e.joined_on), notice_on=parse(e.notice_on),
                           left_on=date.fromisoformat(e.left_on)) for e in m.earlier],
        pauses=[PauseOut(id=x.id, first_day=date.fromisoformat(x.first_day), last_day=parse(x.last_day))
                for x in m.pauses],
        paused=paused_on(m, day),
        family=FamilyRef(id=family.id, name=family.name) if family else None,
        account_holder=m.account_holder, iban_masked=m.iban_hint, has_iban=bool(m.iban_enc), bic=m.bic,
        mandate_ref=m.mandate_ref, mandate_signed_on=parse(m.mandate_signed_on),
        mandate_amendment=_amendment_kinds(s, m), account_masked=m.account_hint,
        has_account_details=bool(m.account_enc), notes=m.notes,
        departments=[DepartmentMembershipOut(id=d.id, department_id=d.department_id,
                                             department=names.get(d.department_id, ""),
                                             joined_on=date.fromisoformat(d.joined_on), left_on=parse(d.left_on))
                     for d in m.departments],
        groups=[GroupMembershipOut(id=g.id, group_id=g.group_id, group=group_names.get(g.group_id, ""), role=g.role,
                                   since=date.fromisoformat(g.since), until=parse(g.until),
                                   current=g.since <= d_iso and (g.until is None or g.until >= d_iso))
                for g in sorted(m.groups, key=lambda g: (group_names.get(g.group_id, "").casefold(), g.since))],
        contacts=[ContactOut(id=c.id, kind=c.kind, name=c.name, relation=c.relation,
                             phone=c.phone, email=c.email, whatsapp_on=parse(c.whatsapp_on),
                             info_opt_out=c.info_opt_out, receives_messages=c.receives_messages, notes=c.notes)
                  for c in m.contacts],
        created_at=m.created_at, updated_at=m.updated_at,
    )


def _next_member_no(s: Session) -> str:
    """One more than the highest number ever handed out (kept in the settings, so the number of a deleted member is
    never given to someone else), and above every plain number typed by hand."""
    counter = club_settings.load(s, "counters", club_settings.Counters)
    typed = [int(n) for n in s.scalars(select(Member.member_no).where(Member.member_no.is_not(None)))
             if n and n.isascii() and n.isdigit()]
    value = max(counter.member_no, max(typed, default=0)) + 1
    club_settings.store(s, "counters", club_settings.Counters(member_no=value))
    return str(value)


def _unique(s: Session, column, value: str | None, own_id: int | None, code: str) -> None:
    if not value:
        return
    found = s.scalar(select(Member.id).where(func.lower(column) == value.lower()))
    if found is not None and found != own_id:
        raise CommandError(code, 409, value)


def _amendment_kinds(s: Session, m: Member) -> list[Any]:
    if m.prev_mandate_ref is None and m.prev_creditor_id is None and m.prev_creditor_name is None:
        return []
    from .feeruns import fee_settings

    f = fee_settings(s)
    try:
        return amendments.kinds(amendments.pending(s, m, f.creditor_id, f.creditor_name))
    except CommandError as exc:
        if exc.code != "data_key_wrong":  # shown elsewhere
            raise
        return []


def _default_mandate_ref(s: Session, m: Member) -> None:
    """With bank data but no mandate reference: M-<member number> (numbers are never reused), else M-ID<id>; never one
    that names, or named, another mandate."""
    if not m.iban_enc or m.mandate_ref or not uses_sepa(s):
        return
    candidates = chain([f"M-{m.member_no}"] if m.member_no else [], [f"M-ID{m.id}"],
                       (f"M-ID{m.id}-{n}" for n in count(2)))
    m.mandate_ref = next(c for c in candidates
                         if not amendments.ref_taken(s, c, m.id) and not amendments.ref_replaced(s, m, c))


def _move_to_family(s: Session, m: Member, family_id: int | None) -> None:
    """Set the member's family; the family they leave loses them as its payer."""
    if m.family_id == family_id:
        return
    if m.family_id is not None:
        old = s.get(Family, m.family_id)
        if old is not None and old.payer_member_id == m.id:
            old.payer_member_id = None
    m.family_id = family_id


SIMPLE = ("first_name", "last_name", "gender", "street", "postcode", "city", "country", "phone", "email",
          "language", "account_holder", "notes")
DATES = ("birth_date", "joined_on", "notice_on", "left_on", "mandate_signed_on", "whatsapp_on")


def _apply(s: Session, m: Member, p: MemberFields) -> None:
    """Write the fields given in `p` to `m` (null clears)."""
    given = p.model_fields_set
    old_ref, old_signed = m.mandate_ref, m.mandate_signed_on
    new_mandate = isinstance(p, MemberUpdate) and p.mandate_change == "new"
    for name in given & REQUIRED:
        if getattr(p, name) is None:
            raise CommandError("required", 400, name)
    for name in SIMPLE:
        if name in given:
            setattr(m, name, getattr(p, name) or ("DE" if name == "country" else ""))
    for name in DATES:
        if name in given:
            setattr(m, name, iso(getattr(p, name)))
    if "info_opt_out" in given:
        m.info_opt_out = bool(p.info_opt_out)
    if "member_no" in given:
        _unique(s, Member.member_no, p.member_no, m.id, "member_no_taken")
        m.member_no = p.member_no
    if (p.mandate_ref or p.mandate_signed_on) and not uses_sepa(s):
        raise CommandError("sepa_off", 409)  # a mandate only where the club collects by direct debit
    touched = bool(given & {"iban", "mandate_ref"} or p.account_details)  # account details replace the IBAN
    old_iban = amendments.plain(m.iban_enc) if touched and old_ref else ""
    if "mandate_ref" in given:
        if p.mandate_ref and amendments.ref_taken(s, p.mandate_ref, m.id):
            raise CommandError("mandate_ref_taken", 409, p.mandate_ref)
        if p.mandate_ref and not new_mandate and amendments.ref_replaced(s, m, p.mandate_ref):
            raise CommandError("mandate_ref_replaced", 400, p.mandate_ref)
        m.mandate_ref = p.mandate_ref
    if "family_id" in given:
        if p.family_id is not None and s.get(Family, p.family_id) is None:
            raise CommandError("unknown_family", 400, p.family_id)
        _move_to_family(s, m, p.family_id)
    if "bic" in given:
        bic = iban.normalise_bic(p.bic or "")
        if bic and not iban.bic_ok(bic):
            raise CommandError("bad_bic", 400, bic)
        m.bic = bic
    if p.iban and p.account_details:
        raise CommandError("account_both", 400)
    if "iban" in given:
        value = iban.normalise(p.iban or "")
        if value:
            problem = iban.problem(value, sepa_only=uses_sepa(s))
            if problem:
                raise CommandError(f"bad_iban_{problem}", 400, iban.masked(value) or value[:4])
        if not demoguard.iban_allowed(value):
            raise CommandError("demo_iban", 400, demoguard.TEST_IBANS[0])
        m.iban_enc = crypto.encrypt(value) if value else ""
        m.iban_hint = iban.masked(value)
        if value:
            m.account_enc, m.account_hint = "", ""
    if "account_details" in given:
        text = account_text(p.account_details or "")
        if text and demoguard.active():
            raise CommandError("demo_account", 400)
        m.account_enc = crypto.encrypt(text) if text else ""
        m.account_hint = account_masked(text)
        if text:
            m.iban_enc, m.iban_hint = "", ""
    if old_ref or amendments.aliases(m):  # it has a mandate, or had one that was removed
        # within the same mandate the next debit tells the bank what changed; a new mandate is no amendment
        # (amendments.py, decisions 2026-12-21)
        if new_mandate:
            if "mandate_signed_on" not in given or not m.mandate_signed_on or \
                    m.mandate_signed_on < max(old_signed or "", m.prev_signed_on or ""):  # signed anew
                raise CommandError("new_mandate_signed", 400)
            amendments.new_mandate(s, m, old_ref)
        else:
            if old_ref and old_signed and not m.mandate_ref:  # removed (a day alone is corrected, not removed)
                m.prev_signed_on = max(old_signed, m.prev_signed_on or "")
            if touched:
                amendments.mandate_changed(s, m, old_ref, old_iban)
        if not m.mandate_ref and not m.iban_enc:
            amendments.drop_iban(m)
    if p.departments is not None:
        _set_departments(s, m, p.departments)
    if p.groups is not None:
        _set_groups(s, m, p.groups, new=isinstance(p, MemberCreate))
    if p.contacts is not None:
        _set_contacts(m, p.contacts)
    if p.pauses is not None:
        _set_pauses(m, p.pauses)


def account_text(text: str) -> str:
    """Free-text account details as stored: one line, no control characters."""
    return " ".join("".join(ch for ch in text if ch.isprintable()).split())


def account_masked(text: str) -> str:
    """The last four letters or digits, enough to recognise an account: "•••• 6789"; "" for short texts."""
    tail = "".join(ch for ch in text if ch.isalnum())[-4:]
    return f"•••• {tail}" if len(tail) == 4 and len(text) > 8 else ("••••" if text else "")


def _set_departments(s: Session, m: Member, rows: list[DepartmentMembershipIn]) -> None:
    known = set(s.scalars(select(Department.id)))
    old = {d.id: d for d in m.departments}
    kept: list[MemberDepartment] = []
    for r in rows:
        if r.department_id not in known:
            raise CommandError("unknown_department", 400, r.department_id)
        row = old.get(r.id) if r.id is not None else None
        if row is None:
            row = MemberDepartment(department_id=r.department_id, joined_on="")
        row.department_id, row.joined_on, row.left_on = r.department_id, r.joined_on.isoformat(), iso(r.left_on)
        kept.append(row)
    m.departments = kept


def _set_groups(s: Session, m: Member, rows: list[GroupMembershipIn], new: bool = False) -> None:
    """The given rows are the member's groups now (and planned ones); an open row not given is ended yesterday (or
    removed, if it began today or later: a correction). Ended rows stay as history unless given by id."""
    wanted = {g.group_id for g in rows}
    missing = sorted(wanted - set(s.scalars(select(SportGroup.id).where(SportGroup.id.in_(wanted)))))
    if missing:
        raise CommandError("unknown_group", 400, missing[0])
    day = today()
    d = day.isoformat()
    # read before the loop below: it writes new roles into these same rows
    before = {(g.group_id, g.role) for g in m.groups if g.until is None or g.until >= d}
    by_id = {g.id: g for g in m.groups if g.id is not None}
    open_rows = {g.group_id: g for g in m.groups if g.until is None or g.until >= d}
    joined = m.joined_on
    default_since = joined if new else max(d, joined)
    touched: set[int] = set()
    kept: list[MemberGroup] = []
    for r in rows:
        row = by_id.get(r.id) if r.id is not None else open_rows.get(r.group_id)
        if row is None or id(row) in touched:
            row = MemberGroup(group_id=r.group_id, since=default_since)
        touched.add(id(row))
        row.group_id, row.role = r.group_id, r.role
        if r.since is not None:
            row.since = r.since.isoformat()
        if r.until is not None or r.id is not None:
            row.until = iso(r.until)
        kept.append(row)
    yesterday = date.fromordinal(day.toordinal() - 1).isoformat()
    for g in m.groups:
        if id(g) in touched:
            continue
        if g.until is not None and g.until < d:
            kept.append(g)  # history
        elif g.since < d:
            g.until = yesterday  # left the group
            kept.append(g)
        # else: began today or later and is no longer wanted: removed
    for g in kept:
        if g.until is not None and g.until < g.since:
            raise CommandError("group_until_before_since", 400)
    by_group: dict[int, list[MemberGroup]] = {}
    for g in kept:
        by_group.setdefault(g.group_id, []).append(g)
    for spans in by_group.values():
        spans.sort(key=lambda g: g.since)
        for a, b in zip(spans, spans[1:], strict=False):
            if a.until is None or a.until >= b.since:
                raise CommandError("group_overlap", 400)
    added = sorted({(g.group_id, g.role) for g in kept if g.role in ("coach", "helper")
                    and (g.until is None or g.until >= d)} - before)
    if added:
        for hook in LEAD_HOOKS:
            hook(s, m, added)
    m.groups = kept


def _set_contacts(m: Member, rows: list[ContactIn]) -> None:
    old = {c.id: c for c in m.contacts}
    kept = []
    for i, c in enumerate(rows):
        row = (old.get(c.id) if c.id is not None else None) or MemberContact(kind=c.kind, name=c.name)
        row.kind, row.name, row.relation, row.phone, row.email = c.kind, c.name, c.relation, c.phone, c.email
        row.whatsapp_on, row.receives_messages, row.notes = iso(c.whatsapp_on), c.receives_messages, c.notes
        row.info_opt_out = c.info_opt_out
        row.sort = i
        kept.append(row)
    m.contacts = kept


def _set_pauses(m: Member, rows: list[PauseIn]) -> None:
    old = {x.id: x for x in m.pauses}
    kept = []
    for r in rows:
        row = (old.pop(r.id, None) if r.id is not None else None) or MemberPause()
        row.first_day, row.last_day = r.first_day.isoformat(), iso(r.last_day)
        kept.append(row)
    m.pauses = sorted(kept, key=lambda x: x.first_day)


def _spans(m: Member) -> set[tuple[str, str | None]]:
    return {(x.first_day, x.last_day) for x in m.pauses}


def _check_new_pauses(m: Member, before: set[tuple[str, str | None]]) -> None:
    """A pause entered now covers at least one day of a membership. One entered before is left alone: a planned pause
    may fall behind a later leaving day, and that is no reason to refuse other changes."""
    memberships = [(m.joined_on, m.left_on), *((e.joined_on, e.left_on) for e in m.earlier)]
    for first, last in _spans(m) - before:
        if not any((last is None or last >= began) and (ended is None or first <= ended)
                   for began, ended in memberships):
            raise CommandError("pause_outside_member", 400)


def _check(m: Member) -> None:
    if m.left_on and m.left_on < m.joined_on:
        raise CommandError("left_before_joined", 400)
    if m.notice_on and m.notice_on < m.joined_on:
        raise CommandError("notice_before_joined", 400)
    if m.birth_date and m.birth_date > m.joined_on:
        raise CommandError("born_after_joined", 400)
    if m.iban_enc and not m.account_holder:
        raise CommandError("account_holder_missing", 400)
    if m.mandate_signed_on and m.mandate_signed_on > today().isoformat():
        raise CommandError("mandate_date_future", 400)
    if m.earlier and m.earlier[-1].left_on >= m.joined_on:
        raise CommandError("joined_before_left", 400, m.earlier[-1].left_on)
    for e in m.earlier:
        if e.left_on < e.joined_on or (e.notice_on and e.notice_on < e.joined_on):
            raise CommandError("earlier_overlap", 400)
    for before, after in zip(m.earlier, m.earlier[1:], strict=False):
        if before.left_on >= after.joined_on:
            raise CommandError("earlier_overlap", 400)
    if m.pauses and m.pauses[0].first_day < min([m.joined_on, *(e.joined_on for e in m.earlier)]):
        raise CommandError("pause_before_member", 400)
    for rest, later in zip(m.pauses, m.pauses[1:], strict=False):
        if rest.last_day is None or rest.last_day >= later.first_day:
            raise CommandError("pause_overlap", 400)
    by_department: dict[int, list[MemberDepartment]] = {}
    for d in m.departments:
        earlier = next((e for e in m.earlier if e.joined_on <= d.joined_on <= e.left_on), None)
        if earlier is not None:  # a department membership of an earlier membership: it ended with that one
            if d.left_on is None or d.left_on > earlier.left_on:
                d.left_on = earlier.left_on
        else:
            if d.joined_on < m.joined_on:
                raise CommandError("department_before_member", 400)
            if m.left_on and d.joined_on > m.left_on:
                raise CommandError("department_after_member", 400)
            if m.left_on and (d.left_on is None or d.left_on > m.left_on):
                d.left_on = m.left_on  # leaving the club ends every department membership with it
        by_department.setdefault(d.department_id, []).append(d)
    for rows in by_department.values():
        rows.sort(key=lambda d: d.joined_on)
        for a, b in zip(rows, rows[1:], strict=False):
            if a.left_on is None or a.left_on >= b.joined_on:
                raise CommandError("department_overlap", 400)


def _load(s: Session, member_id: int) -> Member:
    m = s.get(Member, member_id)
    if m is None:
        raise NotFound()
    return m


# --- searching -------------------------------------------------------------------------------------------------------

def _escape(text: str) -> str:
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def search_condition(q: str) -> ColumnElement[bool] | None:
    """Every word must appear in the name, number, place, e-mail, phone or a contact's name; case and accents do
    not count ("muller" finds "Müller"), nor the order of words ("Muster, Mia" finds Mia Muster)."""
    words = [w for w in q.replace(",", " ").split() if w]
    if not words:
        return None
    columns = (Member.first_name, Member.last_name, Member.member_no, Member.email, Member.city, Member.phone)
    parts = []
    for word in words:
        pattern = func.vh_fold(f"%{_escape(word)}%")
        contact = exists().where(MemberContact.member_id == Member.id,
                                 func.vh_fold(MemberContact.name).like(pattern, escape="\\"))
        parts.append(or_(*(func.vh_fold(col).like(pattern, escape="\\") for col in columns), contact))
    return and_(*parts)


class MemberQuery(In):
    q: Annotated[str, StringConstraints(max_length=100)] = ""
    status: Literal["current", "active", "leaving", "paused", "left", "upcoming", "withdrawn", "all"] = "current"
    department_id: int | None = None
    group_id: int | None = None
    role: GroupRole | None = None  # with group_id: only participants, coaches or helpers of that group
    family_id: int | None = None
    import_batch: Annotated[str, StringConstraints(max_length=40)] | None = None  # members of one list import
    sort: Literal["name", "member_no", "joined_on", "birth_date"] = "name"
    limit: int = Field(default=100, ge=1, le=1000)
    offset: int = Field(default=0, ge=0)


def member_filter(p: MemberQuery, day: str, archived: bool = False) -> Select[Any]:
    """The members of the list's filters on `day`. Archived members never show (decisions 2026-12-21), except with
    `archived` (the export filter "archived"): then only they, with the other filters."""
    query = select(Member).where(Member.archived_on.is_not(None) if archived else Member.archived_on.is_(None))
    condition = search_condition(p.q)
    if condition is not None:
        query = query.where(condition)
    if p.status == "current":  # members on the day, also those who gave notice (or, before, in an earlier membership)
        earlier = exists().where(MemberPeriod.member_id == Member.id, MemberPeriod.joined_on <= day,
                                 MemberPeriod.left_on >= day)
        query = query.where(or_(member_current(day), earlier))
    elif p.status == "active":
        query = query.where(member_current(day), Member.left_on.is_(None), Member.notice_on.is_(None))
    elif p.status == "leaving":
        query = query.where(member_current(day), or_(Member.left_on.is_not(None), Member.notice_on.is_not(None)))
    elif p.status == "paused":
        query = query.where(member_current(day), member_paused(day))
    elif p.status == "left":
        query = query.where(Member.left_on < day)
    elif p.status == "upcoming":
        query = query.where(Member.joined_on > day, Member.withdrawn_on.is_(None))
    elif p.status == "withdrawn":
        query = query.where(Member.withdrawn_on.is_not(None))
    if p.department_id is not None:
        query = query.where(Member.id.in_(select(MemberDepartment.member_id).where(
            MemberDepartment.department_id == p.department_id, department_current(day))))
    if p.group_id is not None:
        in_group = select(MemberGroup.member_id).where(MemberGroup.group_id == p.group_id, group_current(day))
        if p.role is not None:
            in_group = in_group.where(MemberGroup.role == p.role)
        query = query.where(Member.id.in_(in_group))
    if p.family_id is not None:
        query = query.where(Member.family_id == p.family_id)
    if p.import_batch:
        query = query.where(Member.import_batch == p.import_batch)
    return query


# the orders of the member list (and the exports)
ORDER: dict[str, tuple[Any, ...]] = {
    "name": (Member.last_name.collate("vh_fold"), Member.first_name.collate("vh_fold")),
    "member_no": (func.length(Member.member_no), Member.member_no),
    "joined_on": (Member.joined_on.desc(),),
    "birth_date": (Member.birth_date,),
}


def _families_by_id(s: Session, members: list[Member]) -> dict[int, str]:
    return dict(s.execute(select(Family.id, Family.name).where(
        Family.id.in_({m.family_id for m in members if m.family_id}))).all())


@command("member_list", "Members, filtered and paged. Status \"current\" (default) are today's members including "
         "those who gave notice; \"paused\" those whose membership rests "
         "today; \"left\" former members; \"upcoming\" those who join later. `q` searches every "
         "word in name, number, place, e-mail, phone and contacts.", input=MemberQuery, output=MemberPage,
         method="GET", path="/members", tag="members")
def member_list(ctx: Context, p: MemberQuery) -> MemberPage:
    s = ctx.session
    day = today()
    query = member_filter(p, day.isoformat())
    total = s.scalar(select(func.count()).select_from(query.subquery())) or 0
    members = list(s.scalars(query.order_by(*ORDER[p.sort], Member.id).limit(p.limit).offset(p.offset)))
    families = _families_by_id(s, members)
    paused = set(s.scalars(select(MemberPause.member_id).where(
        MemberPause.member_id.in_([m.id for m in members]), pause_on(day.isoformat()))))
    deps: dict[int, list[str]] = {}
    for member_id, name in s.execute(
            select(MemberDepartment.member_id, Department.name).join(Department)
            .where(MemberDepartment.member_id.in_([m.id for m in members]), department_current(day.isoformat()))
            .order_by(Department.sort, Department.name.collate("vh_fold"))).all():
        deps.setdefault(member_id, []).append(name)
    items = [MemberRow(id=m.id, member_no=m.member_no, first_name=m.first_name, last_name=m.last_name,
                       birth_date=parse(m.birth_date), age=_age(m, day), city=m.city, phone=m.phone, email=m.email,
                       status=status_of(m, day),
                       paused=m.id in paused and status_of(m, day) in ("active", "leaving"),
                       family=FamilyRef(id=m.family_id, name=families[m.family_id]) if m.family_id in families
                       else None,
                       departments=deps.get(m.id, []), iban_masked=m.iban_hint or m.account_hint) for m in members]
    return MemberPage(total=total, items=items)


class SearchQuery(In):
    q: Annotated[str, StringConstraints(max_length=100)]
    current_only: bool = True
    limit: int = Field(default=8, ge=1, le=50)


class MemberHit(Out):
    id: int
    member_no: str | None
    first_name: str
    last_name: str
    city: str
    status: Status
    family: FamilyRef | None


class MemberHits(Out):
    items: list[MemberHit]


@command("member_search", "Search as you type: few fields, for choosing a member (no contact or bank data).",
         input=SearchQuery, output=MemberHits, method="GET", path="/members/search", tag="members")
def member_search(ctx: Context, p: SearchQuery) -> MemberHits:
    s = ctx.session
    day = today()
    query = select(Member)
    condition = search_condition(p.q)
    if condition is not None:
        query = query.where(condition)
    if p.current_only:
        query = query.where(member_current(day.isoformat()))
    query = query.where(Member.archived_on.is_(None))  # archived members are chosen nowhere
    members = list(s.scalars(query.order_by(Member.last_name.collate("vh_fold"),
                                            Member.first_name.collate("vh_fold")).limit(p.limit)))
    families = _families_by_id(s, members)
    return MemberHits(items=[MemberHit(
        id=m.id, member_no=m.member_no, first_name=m.first_name, last_name=m.last_name, city=m.city,
        status=status_of(m, day),
        family=FamilyRef(id=m.family_id, name=families[m.family_id]) if m.family_id in families else None)
        for m in members])


@command("member_get", "One member with contacts, departments, groups and masked bank data.", input=ById,
         output=MemberOut, method="GET", path="/members/{id}", tag="members")
def member_get(ctx: Context, p: ById) -> MemberOut:
    m = _load(ctx.session, p.id)
    check_may_read(ctx, m)
    return member_out(ctx.session, m)


@command("member_create", "Add a member. Without a member number the next one is taken (numbers are never handed "
         "out twice). With an IBAN the mandate reference defaults to M-<member number>.", input=MemberCreate,
         output=MemberOut, method="POST", path="/members", tag="members")
def member_create(ctx: Context, p: MemberCreate) -> MemberOut:
    s = ctx.session
    m = Member(first_name=p.first_name, last_name=p.last_name, joined_on=p.joined_on.isoformat())
    s.add(m)
    _apply(s, m, p)
    if not m.member_no:
        m.member_no = _next_member_no(s)
    s.flush()
    _default_mandate_ref(s, m)
    _check(m)
    _check_new_pauses(m, set())
    s.flush()
    return member_out(s, m)


@command("member_update", "Change a member. Fields left out stay, null clears; given lists (departments, groups, "
         "contacts) replace the old ones, items with an id are kept. Leaving the club ends the department "
         "memberships on the same day. The treasurer may change only the bank data.", input=MemberUpdate,
         output=MemberOut, method="PATCH", path="/members/{id}", tag="members", right="bank.write")
def member_update(ctx: Context, p: MemberUpdate) -> MemberOut:
    if ctx.rights is not None and "members" not in ctx.rights and p.model_fields_set - BANK_FIELDS:
        raise CommandError("forbidden", 403)
    s = ctx.session
    m = _load(s, p.id)
    check_not_archived(m)
    birth = m.birth_date
    joined = {0: m.joined_on} | {e.id: e.joined_on for e in m.earlier}
    departments = {d.id: (d.department_id, d.joined_on) for d in m.departments}
    before = (m.notice_on, m.left_on)
    had_mandate = bool(m.mandate_ref)
    rests = _spans(m)
    _apply(s, m, p)
    if (m.notice_on, m.left_on) != before:
        if cancellation_on_file(s, m, before[1]) is not None:  # one way only: take the cancellation back first
            raise CommandError("cancellation_on_file", 409)
        if m.left_on is not None:
            links.revoke_open(s, "cancel", [m.id])
    if p.earlier is not None:
        _set_earlier(m, p.earlier)
    _default_mandate_ref(s, m)
    if m.mandate_ref and not had_mandate and p.mandate_change is None:
        amendments.mandate_entered(s, m, "mandate_signed_on" in p.model_fields_set)
    _check(m)
    _check_new_pauses(m, rests)
    _follow_admissions(s, m, joined, departments)
    s.flush()
    if m.birth_date != birth:
        for hook in BIRTH_DATE_HOOKS:
            hook(s, m.id)
    return member_out(s, m)


# What modules check when a member becomes coach or helper of a group (qualifications: a valid police certificate for
# groups with minors, app/qualifications/core.py): called with the member and the new (group id, role) pairs, today or
# later; a hook raises CommandError to refuse. They register on import, so this module imports none of them.
LEAD_HOOKS: list[Callable[[Session, Member, list[tuple[int, str]]], None]] = []


# What modules do when a member's birth date changes (competitions work out coming age classes again); they register
# here on import, so this module imports none of them.
BIRTH_DATE_HOOKS: list[Callable[[Session, int], None]] = []


def _set_earlier(m: Member, rows: list[EarlierIn]) -> None:
    own = {e.id: e for e in m.earlier}
    for r in rows:
        e = own.get(r.id)
        if e is None:
            raise CommandError("earlier_unknown", 400, r.id)
        e.joined_on, e.notice_on, e.left_on = r.joined_on.isoformat(), iso(r.notice_on), r.left_on.isoformat()
    m.earlier.sort(key=lambda e: e.joined_on)


def _follow_admissions(s: Session, m: Member, joined: dict[int, str], departments: dict[int, tuple[int, str]]) -> None:
    """A corrected joining day (of the current or an earlier membership, or of a department) takes its admission fee
    (waiver or charge) along, so it is neither lost nor due twice. `joined`: the joining days before, by earlier
    membership id (0: the current one)."""
    now = {0: m.joined_on} | {e.id: e.joined_on for e in m.earlier}
    moves: list[tuple[int | None, str, str]] = [(None, old, now[k]) for k, old in joined.items()
                                                if k in now and now[k] != old]
    for d in m.departments:
        before = departments.get(d.id)
        if before and before[0] == d.department_id and before[1] != d.joined_on:
            moves.append((d.department_id, before[1], d.joined_on))
    for department_id, old, new in moves:
        same = (AdmissionFee.department_id.is_(None) if department_id is None
                else AdmissionFee.department_id == department_id)
        row = s.scalar(select(AdmissionFee).where(AdmissionFee.member_id == m.id, AdmissionFee.due_on == old, same))
        taken = s.scalar(select(AdmissionFee.id).where(AdmissionFee.member_id == m.id, AdmissionFee.due_on == new,
                                                       same))
        if row is not None and taken is None:
            row.due_on = new


class MemberDeleteIn(In):
    id: int
    confirm: Annotated[str, StringConstraints(max_length=420)] = Field(
        default="", description="For deleting for good: the member's first and last name, typed again.")


class MemberDeleted(Out):
    ok: bool = True
    archived: bool  # the setting "always archive" archived the member instead


@command("member_delete", "Delete a member, for example someone entered by mistake or a former member whose data "
         "must go. With the setting \"always archive\" a former member is archived instead (answer: archived). "
         "Otherwise (and for a current member entered by mistake) only the board deletes, for good, with `confirm` = "
         "the member's name; refused while they pay for a family, are in a draft fee run, or (former members) a fee "
         "period of their membership has no final run yet. Members who simply leave "
         "get a leaving date instead.", input=MemberDeleteIn, output=MemberDeleted, method="DELETE",
         path="/members/{id}", tag="members")
def member_delete(ctx: Context, p: MemberDeleteIn) -> MemberDeleted:
    from . import archive

    s = ctx.session
    m = _load(s, p.id)
    if archive.load(s).always_archive:
        if m.archived_on is not None:
            raise CommandError("already_archived", 409, m.archived_on)
        if archive.archivable(m, today()) or not archive.may_delete(ctx):
            archive.archive_member(s, m)  # a current member: refused there, unless the board deletes below
            ctx.audit_target = str(m.id)
            return MemberDeleted(archived=True)
        # a current member is no former member to archive: the board deletes one entered by mistake for good
    if not archive.may_delete(ctx):
        raise CommandError("forbidden", 403)
    if not archive.name_matches(m, p.confirm):
        raise CommandError("delete_confirm", 400)
    archive.delete_for_good(s, m)
    return MemberDeleted(archived=False)


class BankOut(Out):
    id: int
    account_holder: str
    iban: str
    bic: str
    mandate_ref: str | None
    mandate_signed_on: date | None
    account_details: str  # free text (no IBAN)


class RejoinIn(In):
    id: int
    joined_on: date


@command("member_rejoin", "A former member joins again: same record and member number, a new membership from "
         "joined_on (after the last leaving day). The earlier membership stays in the history; departments and "
         "groups are added again in the form. An archived member comes out of the archive.", input=RejoinIn,
         output=MemberOut, method="POST", path="/members/{id}/rejoin", tag="members")
def member_rejoin(ctx: Context, p: RejoinIn) -> MemberOut:
    s = ctx.session
    m = _load(s, p.id)
    if m.left_on is None or m.left_on >= today().isoformat():
        raise CommandError("not_left", 409)
    if p.joined_on.isoformat() <= m.left_on:
        raise CommandError("joined_before_left", 400, m.left_on)
    m.earlier.append(MemberPeriod(joined_on=m.joined_on, notice_on=m.notice_on, left_on=m.left_on))
    # a pause belongs to the membership it began in: one still running ended with it, one planned for after the new
    # start stays, one that would have begun in between goes
    left, again = m.left_on, p.joined_on.isoformat()
    m.pauses = [x for x in m.pauses if x.first_day <= left or x.first_day >= again]
    for pause in m.pauses:
        if pause.first_day <= left:
            pause.last_day = min(pause.last_day or left, left)
    # the groups ended with the earlier membership, like the departments (while the person was away they did not count)
    m.groups = [g for g in m.groups if g.since <= left or g.since >= again]
    for g in m.groups:
        if g.since <= left:
            g.until = min(g.until or left, left)
    m.joined_on, m.notice_on, m.left_on = p.joined_on.isoformat(), None, None
    m.archived_on, m.retention_due_on = None, None  # joining again brings an archived member back
    _check(m)
    s.flush()
    return member_out(s, m)


@command("member_rejoin_undo", "Take back a joining again entered by mistake: the current membership with its "
         "department memberships and its open admission fees goes, the last earlier one is current again. Refused "
         "when a final fee run charged anything for this member in a period that meets the current membership.",
         input=ById, output=MemberOut, method="POST", path="/members/{id}/rejoin/undo", tag="members")
def member_rejoin_undo(ctx: Context, p: ById) -> MemberOut:
    s = ctx.session
    m = _load(s, p.id)
    check_not_archived(m)
    if not m.earlier:
        raise CommandError("not_rejoined", 409)
    if (run_id := _charged_in(s, m)) is not None:
        raise CommandError("rejoin_charged", 409, run_id)
    for row in s.scalars(select(AdmissionFee).where(AdmissionFee.member_id == m.id,
                                                    AdmissionFee.due_on >= m.joined_on)):
        s.delete(row)  # open ones only: a charged one was refused above
    last = m.earlier.pop()
    m.departments = [d for d in m.departments if d.joined_on < m.joined_on]
    m.groups = [g for g in m.groups if g.since < m.joined_on]
    m.pauses = [x for x in m.pauses if x.first_day < m.joined_on]
    m.joined_on, m.notice_on, m.left_on = last.joined_on, last.notice_on, last.left_on
    _check(m)
    s.flush()
    return member_out(s, m)


def _charged_in(s: Session, m: Member) -> int | None:
    """The first final fee run that charged anything for this member (an admission fee of the current membership, or
    a line in a period meeting it), or None."""
    charged = s.scalar(select(AdmissionFee.run_id).where(
        AdmissionFee.member_id == m.id, AdmissionFee.due_on >= m.joined_on, AdmissionFee.run_id.is_not(None)))
    if charged is not None:
        return charged
    # extra runs (further claims asked for at once) charge no fees of a period (payments, review finding 23)
    query = select(FeeRun.id, FeeItem.lines).join(FeeItem).where(
        FeeRun.status == "final", FeeRun.kind != "extra", FeeRun.period_end >= m.joined_on).order_by(FeeRun.id)
    if m.left_on:
        query = query.where(FeeRun.period_start <= m.left_on)
    for run_id, lines in s.execute(query):
        if any(x.get("member_id") == m.id and x.get("kind") in ("person", "family", "admission")
               for x in json.loads(lines)):
            return int(run_id)
    return None


# --- cancelling ------------------------------------------------------------------------------------------------------
# The membership side of a cancellation; documents.py makes and stores its PDF, cancellation.py has the commands.

def cancellation_on_file(s: Session, m: Member, left_on: str | None = None) -> int | None:
    """The signed cancellation or withdrawal behind the member's current leaving data (`left_on`: the leaving day to
    match, default the member's), or None. A cancellation taken back, or one of an earlier membership, does not
    count."""
    doc = s.scalar(select(MemberDocument).where(
        MemberDocument.member_id == m.id, MemberDocument.kind.in_(("cancellation", "withdrawal")))
        .order_by(MemberDocument.id.desc()).limit(1))
    if doc is None or doc.withdrawn_at is not None:
        return None
    if doc.kind == "withdrawal":
        return doc.id if m.withdrawn_on is not None else None
    wanted = m.left_on if left_on is None else left_on
    return doc.id if wanted is not None and doc.left_on == wanted else None


Outcome = Literal["leave", "withdraw"]


def outcome_of(m: Member, notice_on: date) -> Outcome:
    """A cancellation before the membership has begun is a withdrawal: the membership never takes effect (Kristian,
    2026-12-20: "Als Rücktritt")."""
    return "withdraw" if notice_on.isoformat() < m.joined_on else "leave"


def cancel_membership(s: Session, m: Member, notice_on: date, left_on: date | None) -> tuple[Outcome, date | None]:
    """Record a cancellation received on `notice_on`: the last day (default: the earliest by the notice rules), every
    department membership ends with it; before the start a withdrawal instead (no last day, no fees). Open
    cancellation links of the member stop working. Returns what happened and the last day."""
    check_not_archived(m)
    if m.withdrawn_on is not None:
        raise CommandError("already_withdrawn", 409, m.withdrawn_on)
    outcome = outcome_of(m, notice_on)
    if outcome == "withdraw":
        if left_on is not None:
            raise CommandError("withdrawal_no_last_day", 400)
        if m.left_on is not None:
            raise CommandError("already_leaving", 409, m.left_on)
        m.withdrawn_on = notice_on.isoformat()
        links.revoke_open(s, "cancel", [m.id])
        return outcome, None
    left = left_on or leaving_day(s, notice_on)
    if m.left_on is not None and m.left_on <= left.isoformat():
        raise CommandError("already_leaving", 409, m.left_on)
    if left.isoformat() < m.joined_on:
        raise CommandError("left_before_joined", 400)
    m.notice_on, m.left_on = notice_on.isoformat(), left.isoformat()
    for d in m.departments:  # leaving the club ends every department membership with it
        if d.left_on is None or d.left_on > m.left_on:
            d.left_on = m.left_on
    links.revoke_open(s, "cancel", [m.id])
    return outcome, left


def take_back_cancellation(s: Session, m: Member, by: str) -> MemberDocument:
    """The member stays after all: notice and last day (or the withdrawal) are cleared, department memberships that
    ended with the cancellation run on, and the document is marked as taken back (it stays as a record)."""
    check_not_archived(m)
    doc_id = cancellation_on_file(s, m)
    doc = s.get(MemberDocument, doc_id) if doc_id is not None else None
    if doc is None:
        raise CommandError("no_cancellation", 409)
    if doc.kind == "withdrawal":
        m.withdrawn_on = None
    else:
        if m.left_on is not None and m.left_on < today().isoformat():
            raise CommandError("already_left", 409, m.left_on)
        for d in m.departments:
            if d.left_on == m.left_on:
                d.left_on = None
        m.notice_on, m.left_on = None, None
    doc.withdrawn_at, doc.withdrawn_by = utcnow(), by
    return doc


class LeavingIn(In):
    notice_on: date


class LeavingOut(Out):
    left_on: date


@command("member_leaving_date", "The last day of membership for a notice received on a day: by the notice period and "
         "fee periods when the fees module is on, else the end of that month.", input=LeavingIn, output=LeavingOut,
         method="GET", path="/members/leaving-date", tag="members")
def member_leaving_date(ctx: Context, p: LeavingIn) -> LeavingOut:
    return LeavingOut(left_on=leaving_day(ctx.session, p.notice_on))


@command("member_bank_get", "The full bank data of a member. Every call is written to the audit log.", input=ById,
         output=BankOut, method="GET", path="/members/{id}/bank", tag="members", audit=True,
         right="bank")
def member_bank_get(ctx: Context, p: ById) -> BankOut:
    m = _load(ctx.session, p.id)
    check_may_read(ctx, m)
    try:
        plain = crypto.decrypt(m.iban_enc) if m.iban_enc else ""
        details = crypto.decrypt(m.account_enc) if m.account_enc else ""
    except crypto.InvalidToken as exc:
        raise CommandError("data_key_wrong", 500) from exc
    return BankOut(id=m.id, account_holder=m.account_holder, iban=iban.grouped(plain), bic=m.bic,
                   mandate_ref=m.mandate_ref, mandate_signed_on=parse(m.mandate_signed_on), account_details=details)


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
    member_ids: list[int] = Field(default=[], max_length=30)
    payer_member_id: int | None = None
    notes: LongText = ""


class FamilyUpdate(In):
    id: int
    name: Name | None = None
    member_ids: list[int] | None = Field(default=None, max_length=30)
    payer_member_id: int | None = None  # null: nobody pays (yet)
    notes: LongText | None = None


def _families_out(s: Session, families: list[Family]) -> list[FamilyOut]:
    day = today()
    by_family: dict[int, list[FamilyMember]] = {}
    for m in s.scalars(select(Member).where(Member.family_id.in_([f.id for f in families]),
                                            Member.archived_on.is_(None))
                       .order_by(Member.birth_date.is_(None), Member.birth_date, Member.first_name)):
        by_family.setdefault(m.family_id or 0, []).append(
            FamilyMember(id=m.id, first_name=m.first_name, last_name=m.last_name, status=status_of(m, day)))
    return [FamilyOut(id=f.id, name=f.name, payer_member_id=f.payer_member_id, notes=f.notes,
                      members=by_family.get(f.id, [])) for f in families]


def _set_family_members(s: Session, f: Family, member_ids: list[int]) -> None:
    ids = set(member_ids)
    members = list(s.scalars(select(Member).where(Member.id.in_(ids))))
    if len(members) != len(ids):
        raise CommandError("unknown_member", 400, min(ids - {m.id for m in members}))
    moved = [m for m in members if m.archived_on is not None and m.family_id != f.id]
    if moved:
        raise CommandError("member_archived", 409, moved[0].archived_on)
    # archived members are not shown, so not listed: they stay where they are
    for m in s.scalars(select(Member).where(Member.family_id == f.id, Member.id.not_in(ids),
                                            Member.archived_on.is_(None))):
        _move_to_family(s, m, None)
    for m in members:
        _move_to_family(s, m, f.id)


def _check_payer(s: Session, f: Family) -> None:
    if f.payer_member_id is None:
        return
    payer = s.get(Member, f.payer_member_id)
    if payer is None or payer.family_id != f.id:
        raise CommandError("payer_not_in_family", 400)


@command("family_list", "All families with their members and who pays.", input=In, output=FamilyList,
         method="GET", path="/families", tag="members")
def family_list(ctx: Context, _: In) -> FamilyList:
    families = list(ctx.session.scalars(select(Family).order_by(Family.name.collate("vh_fold"))))
    return FamilyList(items=_families_out(ctx.session, families))


@command("family_get", "One family with its members.", input=ById, output=FamilyOut, method="GET",
         path="/families/{id}", tag="members")
def family_get(ctx: Context, p: ById) -> FamilyOut:
    f = ctx.session.get(Family, p.id)
    if f is None:
        raise NotFound()
    return _families_out(ctx.session, [f])[0]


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
    return _families_out(s, [f])[0]


@command("family_update", "Change a family: name, notes, payer (null: nobody); `member_ids` replaces the members "
         "(those left out stay members of the club, only without family).", input=FamilyUpdate, output=FamilyOut,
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
    if "payer_member_id" in p.model_fields_set:
        f.payer_member_id = p.payer_member_id
    _check_payer(s, f)
    return _families_out(s, [f])[0]


@command("family_delete", "Delete a family; its members stay members of the club, without family.", input=ById,
         output=Ok, method="DELETE", path="/families/{id}", tag="members")
def family_delete(ctx: Context, p: ById) -> Ok:
    s = ctx.session
    f = s.get(Family, p.id)
    if f is None:
        raise NotFound()
    for m in s.scalars(select(Member).where(Member.family_id == f.id)):
        m.family_id = None
    s.delete(f)
    return Ok()
