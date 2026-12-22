"""Qualifications in the administration (right "qualifications": board, membership role, child protection officer):
kinds of qualifications, each person's qualifications with renewals and scans, the dashboard with traffic lights, the
check before somebody becomes coach or helper of a group with minors, and the module's settings. Certificate notes
appear here only for who holds "qualifications.certificates" (certificates.py)."""

from datetime import date
from typing import Annotated, Literal

from pydantic import Field, StringConstraints
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from .. import filecheck, filestore, messages, modules
from .. import settings as club_settings
from ..archive import check_not_archived
from ..commands import CommandError, Context, FileResult, NotFound, command
from ..dates import parse, today
from ..db import fold
from ..i18n import LANGUAGES, message
from ..members import group_current, member_current
from ..models import Member, MemberGroup, SportGroup, StoredFile
from ..schemas import ById, Empty, In, Line, Name, Ok, Out
from . import core, rules
from .models import QualCertificate, QualPerson, QualRecord, QualReminder, QualType

TAG = core.TAG
Kind = Literal["licence", "youth_leader", "first_aid", "lifeguard", "referee", "other"]
ScanUrl = Annotated[str, StringConstraints(max_length=10 * 1024 * 1024 * 4 // 3 + 200)]


# --- kinds of qualifications -----------------------------------------------------------------------------------------

class TypeOut(Out):
    id: int
    name: str
    kind: str
    validity_years: int | None
    renewal_hours: int | None
    coaching: bool
    active: bool
    sort: int
    used: int  # records of it (a used kind is switched off, not deleted)


class Types(Out):
    items: list[TypeOut]


def type_outs(s: Session) -> list[TypeOut]:
    used = dict(s.execute(select(QualRecord.type_id, func.count()).group_by(QualRecord.type_id)).all())
    return [TypeOut(id=t.id, name=t.name, kind=t.kind, validity_years=t.validity_years, renewal_hours=t.renewal_hours,
                    coaching=t.coaching, active=t.active, sort=t.sort, used=used.get(t.id, 0))
            for t in s.scalars(select(QualType).order_by(QualType.sort, QualType.name.collate("vh_fold")))]


@command("qualification_types", "The kinds of qualifications the club keeps: licences, youth leader card, first aid, "
         "lifeguard, referee …, with their validity in years and the hours of further training a renewal asks for.",
         input=Empty, output=Types, method="GET", path="/qualifications/types", tag=TAG)
def qualification_types(ctx: Context, _: Empty) -> Types:
    return Types(items=type_outs(core.require(ctx)))


class TypeIn(In):
    id: int | None = None
    name: Name
    kind: Kind = "other"
    validity_years: int | None = Field(default=None, ge=1, le=20)  # None: unlimited
    renewal_hours: int | None = Field(default=None, ge=1, le=500)
    coaching: bool = False  # a coaching licence (shown with the coach payments)
    active: bool = True
    sort: int = Field(default=0, ge=-10000, le=10000)


@command("qualification_type_save", "Add or change a kind of qualification. A changed validity applies to records "
         "entered from now on; existing ones keep their valid-until day.", input=TypeIn, output=TypeOut,
         method="POST", path="/qualifications/types", tag=TAG)
def qualification_type_save(ctx: Context, p: TypeIn) -> TypeOut:
    s = core.require(ctx)
    t = s.get(QualType, p.id) if p.id is not None else QualType()
    if t is None:
        raise NotFound()
    clash = s.scalar(select(QualType.id).where(func.vh_fold(QualType.name) == fold(p.name),
                                              QualType.id != (t.id or 0)))
    if clash is not None:
        raise CommandError("qual_type_exists", 409, p.name)
    t.name, t.kind, t.validity_years, t.renewal_hours = p.name, p.kind, p.validity_years, p.renewal_hours
    t.coaching, t.active, t.sort = p.coaching, p.active, p.sort
    if p.id is None:
        s.add(t)
    s.flush()
    return next(x for x in type_outs(s) if x.id == t.id)


@command("qualification_type_delete", "Delete a kind of qualification nobody holds (a used one is switched off "
         "instead).", input=ById, output=Ok, method="DELETE", path="/qualifications/types/{id}", tag=TAG)
def qualification_type_delete(ctx: Context, p: ById) -> Ok:
    s = core.require(ctx)
    t = s.get(QualType, p.id)
    if t is None:
        raise NotFound()
    if s.scalar(select(QualRecord.id).where(QualRecord.type_id == t.id).limit(1)) is not None:
        raise CommandError("qual_type_used", 409)
    s.delete(t)
    return Ok()


# shipped kinds: (key, kind, validity years, renewal hours, coaching licence); names in the messages. The licences run
# as long as the DOSB's licence system allows (LiMS guide 2019: four years, A licences two); federations may set less
# (basketball, badminton: B three years).
SHIPPED: tuple[tuple[str, str, int | None, int | None, bool], ...] = (
    ("c", "licence", 4, 15, True), ("b", "licence", 4, 15, True), ("a", "licence", 2, 15, True),
    ("juleica", "youth_leader", 3, None, False), ("first_aid", "first_aid", 2, None, False),
    ("lifeguard", "lifeguard", 2, None, False), ("referee", "referee", None, None, False))


@command("qualification_types_defaults", "Add the usual kinds that are missing (coaching licences C, B and A of the "
         "DOSB with four, four and two years and 15 hours, the youth leader card Juleica with three years, first aid "
         "and lifeguard with two, referee), named in the caller's language; the club adjusts them to its "
         "federations' rules.", input=Empty, output=Types, method="POST", path="/qualifications/types/defaults",
         tag=TAG)
def qualification_types_defaults(ctx: Context, _: Empty) -> Types:
    s = core.require(ctx)
    have = {fold(n) for n in s.scalars(select(QualType.name))}
    for i, (key, kind, years, hours, coaching) in enumerate(SHIPPED):
        names = {lang: message(f"qual_type_{key}", lang) for lang in LANGUAGES}  # added by a colleague in another one
        if have.isdisjoint(fold(n) for n in names.values()):
            s.add(QualType(name=names[ctx.lang], kind=kind, validity_years=years, renewal_hours=hours,
                           coaching=coaching, sort=(i + 1) * 10))
    s.flush()
    return Types(items=type_outs(s))


# --- records ---------------------------------------------------------------------------------------------------------

class ScanOut(Out):
    name: str
    media_type: str
    size: int


class RecordOut(Out):
    id: int
    member_id: int
    type_id: int
    type_name: str
    kind: str
    coaching: bool
    obtained_on: date
    valid_until: date | None
    number: str
    issuer: str
    hours: int | None
    renewal_hours: int | None
    note: str
    scan: ScanOut | None
    renews_id: int | None
    current: bool  # nobody renews it
    state: str  # valid | due | expired (only for current ones; earlier ones: "renewed")


def record_outs(s: Session, rows: list[QualRecord], day: date | None = None) -> list[RecordOut]:
    cfg = core.load_settings(s)
    day = day or today()
    types = {t.id: t for t in s.scalars(select(QualType).where(QualType.id.in_({r.type_id for r in rows})))}
    files = {f.id: f for f in s.scalars(select(StoredFile).where(
        StoredFile.id.in_([r.scan_file_id for r in rows if r.scan_file_id])))}
    renewed = core.renewed_ids(s, [r.id for r in rows])
    out = []
    for r in rows:
        t = types[r.type_id]
        f = files.get(r.scan_file_id or 0)
        out.append(RecordOut(
            id=r.id, member_id=r.member_id, type_id=r.type_id, type_name=t.name, kind=t.kind, coaching=t.coaching,
            obtained_on=date.fromisoformat(r.obtained_on), valid_until=parse(r.valid_until), number=r.number,
            issuer=r.issuer, hours=r.hours, renewal_hours=t.renewal_hours, note=r.note,
            scan=ScanOut(name=f.name, media_type=f.media_type, size=f.size) if f else None, renews_id=r.renews_id,
            current=r.id not in renewed, state="renewed" if r.id in renewed else core.record_state(r, cfg, day)))
    return out


def _member(s: Session, member_id: int) -> Member:
    m = s.get(Member, member_id)
    if m is None:
        raise NotFound()
    return m


class RecordIn(In):
    id: int | None = None
    member_id: int
    type_id: int
    obtained_on: date
    valid_until: date | None = None  # left out: from the kind's validity; null: unlimited
    number: Line = ""
    issuer: Line = ""
    hours: int | None = Field(default=None, ge=0, le=10000)
    note: Annotated[str, StringConstraints(max_length=2000)] = ""
    scan: ScanUrl | None = None  # a photo or PDF as data URL
    scan_name: Annotated[str, StringConstraints(max_length=200)] = ""
    remove_scan: bool = False


def _save_scan(s: Session, r: QualRecord, scan: filecheck.Upload) -> int:
    return filestore.store().save(s, scan.name, scan.media_type, scan.data, True, f"qual_record:{r.id}").id


def _check_days(obtained: date, until: date | None) -> None:
    if obtained > today():
        raise CommandError("qual_obtained_future", 400)
    if until is not None and until < obtained:
        raise CommandError("qual_until_before", 400)


def _check_chain(s: Session, r: QualRecord, t: QualType, obtained: date) -> None:
    """A changed record still fits the one it renews and the one that renews it: the same kind, the days in order."""
    before = s.get(QualRecord, r.renews_id) if r.renews_id is not None else None
    after = s.scalar(select(QualRecord).where(QualRecord.renews_id == r.id))
    if (before is not None or after is not None) and t.id != r.type_id:
        raise CommandError("qual_renewed_kind", 409)
    if before is not None and obtained < date.fromisoformat(before.obtained_on):
        raise CommandError("qual_renewal_before", 400)
    if after is not None and obtained > date.fromisoformat(after.obtained_on):
        raise CommandError("qual_obtained_after_renewal", 400, date.fromisoformat(after.obtained_on))


@command("qualification_record_save", "Add or change a person's qualification: obtained, valid until (left out: "
         "from the kind's validity), number, issuer, hours of further training, a note and a scan (photo or PDF, "
         "stored encrypted).", input=RecordIn, output=RecordOut, method="POST", path="/qualifications/records",
         tag=TAG)
def qualification_record_save(ctx: Context, p: RecordIn) -> RecordOut:
    s = core.require(ctx)
    m = _member(s, p.member_id)
    check_not_archived(m)
    t = s.get(QualType, p.type_id)
    if t is None:
        raise CommandError("qual_unknown_type", 400)
    scan = filecheck.parse(p.scan, p.scan_name, "scan") if p.scan else None  # refused before anything is stored
    if p.id is not None:
        r = s.get(QualRecord, p.id)
        if r is None or r.member_id != m.id:
            raise NotFound()
    else:
        if not t.active:
            raise CommandError("qual_unknown_type", 400)
        r = QualRecord(member_id=m.id, type_id=t.id, obtained_on="", created_by=ctx.actor)
    until = p.valid_until if "valid_until" in p.model_fields_set else rules.valid_until(p.obtained_on, t.validity_years)
    _check_days(p.obtained_on, until)
    if p.id is not None:
        _check_chain(s, r, t, p.obtained_on)
    r.type_id, r.obtained_on, r.valid_until = t.id, p.obtained_on.isoformat(), until.isoformat() if until else None
    r.number, r.issuer, r.hours, r.note = p.number, p.issuer, p.hours, p.note
    if p.id is None:
        s.add(r)
    s.flush()
    if scan is not None:
        core.delete_scan(s, r)
        r.scan_file_id = _save_scan(s, r, scan)
    elif p.remove_scan:
        core.delete_scan(s, r)
    s.flush()
    return record_outs(s, [r])[0]


class RenewIn(In):
    id: int
    obtained_on: date  # the day of the renewal
    valid_until: date | None = None  # left out: continues from the previous end when renewed in time
    number: Line | None = None  # left out: the previous number
    issuer: Line | None = None
    hours: int | None = Field(default=None, ge=0, le=10000)
    note: Annotated[str, StringConstraints(max_length=2000)] = ""
    scan: ScanUrl | None = None
    scan_name: Annotated[str, StringConstraints(max_length=200)] = ""


@command("qualification_record_renew", "Renew a qualification: a new record from the day of the renewal; renewed in "
         "time it is valid from the end of the previous one, so renewing early loses nothing (a licence at most its "
         "years and 92 days from the renewal, as the DOSB allows). The previous one stays as history.",
         input=RenewIn, output=RecordOut, method="POST", path="/qualifications/records/{id}/renew", tag=TAG)
def qualification_record_renew(ctx: Context, p: RenewIn) -> RecordOut:
    s = core.require(ctx)
    old = s.get(QualRecord, p.id)
    if old is None:
        raise NotFound()
    check_not_archived(_member(s, old.member_id))
    if core.renewed_ids(s, [old.id]):
        raise CommandError("qual_already_renewed", 409)
    t = s.get(QualType, old.type_id)
    assert t is not None  # noqa: S101 - RESTRICT keeps it
    scan = filecheck.parse(p.scan, p.scan_name, "scan") if p.scan else None
    if p.obtained_on < date.fromisoformat(old.obtained_on):
        raise CommandError("qual_renewal_before", 400)
    until = p.valid_until if "valid_until" in p.model_fields_set else \
        rules.renewal_until(p.obtained_on, parse(old.valid_until), t.validity_years,
                            rules.LICENCE_EARLY_DAYS if t.kind == "licence" else None)
    _check_days(p.obtained_on, until)
    r = QualRecord(member_id=old.member_id, type_id=old.type_id, obtained_on=p.obtained_on.isoformat(),
                   valid_until=until.isoformat() if until else None,
                   number=old.number if p.number is None else p.number,
                   issuer=old.issuer if p.issuer is None else p.issuer, hours=p.hours, note=p.note, renews_id=old.id,
                   created_by=ctx.actor)
    s.add(r)
    s.flush()
    if scan is not None:
        r.scan_file_id = _save_scan(s, r, scan)
        s.flush()
    return record_outs(s, [r])[0]


@command("qualification_record_delete", "Delete a qualification entered by mistake, with its scan (the one it "
         "renewed is the current one again, or renewed by the one after it).", input=ById, output=Ok, method="DELETE",
         path="/qualifications/records/{id}", tag=TAG)
def qualification_record_delete(ctx: Context, p: ById) -> Ok:
    s = core.require(ctx)
    r = s.get(QualRecord, p.id)
    if r is None:
        raise NotFound()
    check_not_archived(_member(s, r.member_id))
    core.delete_scan(s, r)
    before, after = r.renews_id, s.scalars(select(QualRecord).where(QualRecord.renews_id == r.id)).first()
    s.execute(delete(QualReminder).where(QualReminder.subject == "record", QualReminder.ref_id == r.id))
    s.delete(r)
    s.flush()
    if after is not None:  # one in the middle of the history: the later one renews the earlier one instead
        after.renews_id = before
    return Ok()


@command("qualification_scan", "The scan of a qualification (photo as JPEG or PDF), as a download. Written to the "
         "audit log.", input=ById, output=None, method="GET", path="/qualifications/records/{id}/scan", tag=TAG,
         audit=True)
def qualification_scan(ctx: Context, p: ById) -> FileResult:
    s = core.require(ctx)
    r = s.get(QualRecord, p.id)
    f = s.get(StoredFile, r.scan_file_id) if r and r.scan_file_id else None
    if r is None or f is None:
        raise NotFound()
    return FileResult(filestore.read(f), f.media_type, "", filename=f.name,
                      headers={"Cache-Control": "no-store"})


# --- the dashboard ---------------------------------------------------------------------------------------------------

class LeadOut(Out):
    group_id: int
    name: str
    role: str
    minors: bool


class ProofOut(Out):
    needed: str  # none | declaration | certificate
    state: str  # valid | due | expired | missing | entries | not_required
    until: date | None
    kind: str  # certificate | declaration | ""
    requirement: str  # auto | none | declaration | certificate (set by hand)
    invited_on: date | None


class PersonRow(Out):
    member_id: int
    name: str
    leads: list[LeadOut]
    records: list[RecordOut]  # current ones
    state: str  # the worst of the records' (and the proof's, if shown): valid | due | expired | missing | none
    proof: ProofOut | None  # only with the right "qualifications.certificates"


class Overview(Out):
    today: date
    days_ahead: int
    certificates: bool  # the caller sees certificate notes
    counts: dict[str, int]  # people per state
    people: list[PersonRow]
    lead_check: str


ORDER = {"none": 0, "not_required": 0, "valid": 1, "due": 2, "missing": 3, "expired": 3, "entries": 4}


def _worst(states: list[str]) -> str:
    mapped = ["expired" if x in ("missing", "entries") else x for x in states if x not in ("not_required", "none")]
    return max(mapped, key=lambda x: ORDER[x]) if mapped else "none"


def people(ctx: Context, member_ids: list[int] | None = None) -> list[PersonRow]:
    """Today's members who lead a group, hold a qualification or certificate note, or were set to need a proof."""
    s = ctx.session
    day = today()
    d = day.isoformat()
    full = core.may_certificates(ctx)
    led = core.leads(s, day)
    records = core.current_records(s, member_ids)
    over = core.overrides(s)
    ids = set(led) | {r.member_id for r in records}
    if full:
        ids |= set(s.scalars(select(QualCertificate.member_id).distinct()))
        ids |= {mid for mid, p in over.items() if p.requirement != "auto"}
    if member_ids is not None:
        ids &= set(member_ids)
    members = list(s.scalars(select(Member).where(Member.id.in_(ids), Member.archived_on.is_(None), member_current(d))
                             .order_by(Member.last_name.collate("vh_fold"), Member.first_name.collate("vh_fold"))))
    group_names = dict(s.execute(select(SportGroup.id, SportGroup.name)).all())
    outs = record_outs(s, [r for r in records if r.member_id in ids], day)
    by_member: dict[int, list[RecordOut]] = {}
    for r in outs:
        by_member.setdefault(r.member_id, []).append(r)
    proofs = core.proofs(s, [m.id for m in members], day) if full else {}
    rows = []
    for m in members:
        mine = by_member.get(m.id, [])
        pr = proofs.get(m.id)
        person = over.get(m.id)
        proof = ProofOut(needed=pr.needed, state=pr.state, until=pr.until, kind=pr.kind,
                         requirement=person.requirement if person else "auto",
                         invited_on=parse(person.invited_on) if person else None) if pr else None
        states = [r.state for r in mine] + ([pr.state] if pr else [])
        rows.append(PersonRow(member_id=m.id, name=core.name_of(m),
                              leads=[LeadOut(group_id=x.group_id, name=group_names.get(x.group_id, ""), role=x.role,
                                             minors=x.minors) for x in led.get(m.id, [])],
                              records=mine, state=_worst(states), proof=proof))
    return rows


@command("qualification_overview", "The dashboard: today's coaches and helpers and everybody with a qualification, "
         "with traffic lights (valid, due within the days ahead, expired or missing); the police certificate's state "
         "only for the board and the child protection officer.", input=Empty, output=Overview, method="GET",
         path="/qualifications/overview", tag=TAG)
def qualification_overview(ctx: Context, _: Empty) -> Overview:
    s = core.require(ctx)
    cfg = core.load_settings(s)
    rows = people(ctx)
    counts: dict[str, int] = {"valid": 0, "due": 0, "expired": 0, "none": 0}
    for r in rows:
        counts[r.state] = counts.get(r.state, 0) + 1
    return Overview(today=today(), days_ahead=cfg.days_ahead, certificates=core.may_certificates(ctx), counts=counts,
                    people=rows, lead_check=cfg.lead_check)


class PersonIn(In):
    member_id: int


class CertificateOut(Out):
    id: int
    kind: str
    issued_on: date | None
    seen_on: date
    seen_by: str
    clear: bool


class PersonDetail(Out):
    member_id: int
    name: str
    archived: bool
    leads: list[LeadOut]
    records: list[RecordOut]  # all, newest first (renewed ones as history)
    proof: ProofOut | None
    certificates: list[CertificateOut] | None  # only with the right "qualifications.certificates"
    max_age_months: int  # the greatest age of a certificate when shown (setting)


@command("qualification_person", "One person's qualifications with their history, the groups they lead and, for the "
         "board and the child protection officer, what they need and the certificate notes.", input=PersonIn,
         output=PersonDetail, method="GET", path="/qualifications/people/{member_id}", tag=TAG)
def qualification_person(ctx: Context, p: PersonIn) -> PersonDetail:
    s = core.require(ctx)
    m = _member(s, p.member_id)
    day = today()
    rows = list(s.scalars(select(QualRecord).where(QualRecord.member_id == m.id)
                          .order_by(QualRecord.obtained_on.desc(), QualRecord.id.desc())))
    led = core.leads(s, day, [m.id]).get(m.id, [])
    names = dict(s.execute(select(SportGroup.id, SportGroup.name)).all())
    proof = certs = None
    if core.may_certificates(ctx):
        pr = core.proofs(s, [m.id], day)[m.id]
        person = s.get(QualPerson, m.id)
        proof = ProofOut(needed=pr.needed, state=pr.state, until=pr.until, kind=pr.kind,
                         requirement=person.requirement if person else "auto",
                         invited_on=parse(person.invited_on) if person else None)
        certs = [CertificateOut(id=c.id, kind=c.kind, issued_on=parse(c.issued_on),
                                seen_on=date.fromisoformat(c.seen_on), seen_by=c.seen_by, clear=c.clear)
                 for c in sorted(core.certificates_of(s, [m.id]).get(m.id, []),
                                 key=lambda c: (c.seen_on, c.id), reverse=True)]
    return PersonDetail(member_id=m.id, name=core.name_of(m), archived=m.archived_on is not None,
                        leads=[LeadOut(group_id=x.group_id, name=names.get(x.group_id, ""), role=x.role,
                                       minors=x.minors) for x in led],
                        records=record_outs(s, rows, day), proof=proof, certificates=certs,
                        max_age_months=core.load_settings(s).max_age_months)


class SearchIn(In):
    q: Annotated[str, StringConstraints(max_length=100)] = ""
    limit: int = Field(default=8, ge=1, le=30)


class Hit(Out):
    id: int
    member_no: str | None
    first_name: str
    last_name: str
    city: str  # always "" (names only: the child protection officer has no member list)
    status: str
    family: None = None


class Hits(Out):
    items: list[Hit]


@command("qualification_member_search", "Search as you type for a person to add a qualification or certificate note "
         "to: today's members, names and member number only (the child protection officer has no member list).",
         input=SearchIn, output=Hits, method="GET", path="/qualifications/members", tag=TAG)
def qualification_member_search(ctx: Context, p: SearchIn) -> Hits:
    s = core.require(ctx)
    words = [w for w in p.q.replace(",", " ").split() if w]
    if not words:
        return Hits(items=[])
    query = select(Member).where(member_current(today().isoformat()), Member.archived_on.is_(None))
    for w in words:
        pattern = func.vh_fold(f"%{w.replace('%', '').replace('_', '')}%")
        query = query.where(func.vh_fold(Member.first_name).like(pattern) | func.vh_fold(Member.last_name).like(
            pattern) | (Member.member_no == w))
    rows = s.scalars(query.order_by(Member.last_name.collate("vh_fold"), Member.first_name.collate("vh_fold"))
                     .limit(p.limit))
    return Hits(items=[Hit(id=m.id, member_no=m.member_no, first_name=m.first_name, last_name=m.last_name, city="",
                           status="active") for m in rows])


# --- the check before somebody leads a group --------------------------------------------------------------------------

class LeadRow(In):
    group_id: int
    role: Literal["participant", "coach", "helper"]


class LeadCheckIn(In):
    member_id: int | None = None  # None: a member being created
    groups: list[LeadRow] = Field(default_factory=list, max_length=200)  # the groups as they will be


class LeadCheck(Out):
    mode: str  # off | warn | block
    needed: str  # what the new leads in groups with minors need
    groups: list[str]  # groups with minors the person would lead without a valid proof (empty: fine)


@command("qualification_lead_check", "Before saving a member's groups: would they become coach or helper of a group "
         "with minors today without the proof it needs (a valid extended police certificate or self-declaration)? "
         "Says only that one is missing, nothing of the notes; the setting decides whether to warn or refuse.",
         input=LeadCheckIn, output=LeadCheck, method="POST", path="/qualifications/lead-check", tag=TAG,
         right="members", write=False, audit=False)
def qualification_lead_check(ctx: Context, p: LeadCheckIn) -> LeadCheck:
    s = core.require(ctx)
    cfg = core.load_settings(s)
    current: set[tuple[int, str]] = set()
    if p.member_id is not None:
        d = today().isoformat()
        current = set(s.execute(select(MemberGroup.group_id, MemberGroup.role).where(
            MemberGroup.member_id == p.member_id, group_current(d))).all())
    added: list[tuple[int, str]] = [(g.group_id, g.role) for g in p.groups
                                    if g.role in core.LEAD_ROLES and (g.group_id, g.role) not in current]
    if cfg.lead_check == "off":
        return LeadCheck(mode="off", needed="none", groups=[])
    need, names = core.lead_problem(s, p.member_id, added)
    return LeadCheck(mode=cfg.lead_check, needed=need, groups=names)


# --- settings --------------------------------------------------------------------------------------------------------

class SettingsOut(Out):
    days_ahead: int
    recheck_years: int
    max_age_months: int
    retention_months: int
    coach_needs: str
    helper_needs: str
    lead_check: str
    remind_people: bool
    remind_board: bool
    language: str
    mail_ready: bool  # the module "Messages" with a mail server: reminders can go out


def settings_out(s: Session) -> SettingsOut:
    cfg = core.load_settings(s)
    ready = bool(modules.enabled(s).get("messages")) and messages.email_ready(messages.sending_settings(s))
    return SettingsOut(**cfg.model_dump(), mail_ready=ready)


@command("qualification_settings", "Settings of qualifications: days ahead for reminders, re-check interval and "
         "greatest age of a police certificate, how long its notes stay, what coaches and helpers of groups with "
         "minors need, warning or refusing, reminders.", input=Empty, output=SettingsOut, method="GET",
         path="/qualifications/settings", tag=TAG)
def qualification_settings(ctx: Context, _: Empty) -> SettingsOut:
    return settings_out(core.require(ctx))


class SettingsUpdate(In):
    days_ahead: int | None = Field(default=None, ge=0, le=365)
    recheck_years: int | None = Field(default=None, ge=1, le=10)
    max_age_months: int | None = Field(default=None, ge=1, le=12)
    retention_months: int | None = Field(default=None, ge=0, le=6)  # § 72a (5): at most six months
    coach_needs: core.LevelSetting | None = None
    helper_needs: core.LevelSetting | None = None
    lead_check: Literal["off", "warn", "block"] | None = None
    remind_people: bool | None = None
    remind_board: bool | None = None
    language: Literal["en", "de"] | None = None  # the languages of i18n.LANGUAGES


@command("qualification_settings_update", "Change the settings of qualifications; fields left out stay. Only the "
         "board and the child protection officer.", input=SettingsUpdate, output=SettingsOut, method="PATCH",
         path="/qualifications/settings", tag=TAG, right=core.CERT_RIGHT)
def qualification_settings_update(ctx: Context, p: SettingsUpdate) -> SettingsOut:
    s = core.require(ctx)
    club_settings.store(s, core.KEY, core.load_settings(s).model_copy(update=p.model_dump(exclude_none=True)))
    return settings_out(s)
