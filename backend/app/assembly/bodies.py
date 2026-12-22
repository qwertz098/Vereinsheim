"""Bodies, offices and their holders (right "assembly": the board; reading also "assembly.minutes"): the general
assembly, the board, a department's or the youth's assembly, committees; offices with seats and terms; who held them
when, elected at which meeting; terms that end soon."""

import json
from datetime import date, timedelta
from typing import Annotated, Literal

from pydantic import Field, StringConstraints, model_validator
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from ..archive import check_not_archived
from ..commands import CommandError, Context, NotFound, command
from ..dates import today
from ..db import fold
from ..members import member_current
from ..models import Department, Member
from ..schemas import ById, Empty, In, Name, Ok, Out
from . import core, rules
from .models import AsmBody, AsmMeeting, AsmOffice, AsmTerm

TAG = "assembly"
BodyKind = Literal["general", "board", "department", "youth", "committee", "other"]
OfficeKind = Literal["chair", "deputy", "treasurer", "secretary", "youth_warden", "member", "auditor", "other"]
Form = Literal["email", "post", "website"]
EndReason = Literal["term", "resigned", "left", "archived", "replaced", "removed"]
Note = Annotated[str, StringConstraints(max_length=500)]


class TermOut(Out):
    id: int
    office_id: int
    member_id: int | None
    name: str
    start_on: str
    end_on: str | None  # planned end
    ended_on: str | None
    end_reason: str
    meeting_id: int | None
    meeting_title: str
    note: str
    state: str  # current | overdue (past its end, until a successor) | ending (within the reminder) | ended | future


class OfficeOut(Out):
    id: int
    body_id: int
    name: str
    kind: str
    seats: int
    term_years: int
    until_successor: bool
    active: bool
    sort: int
    holders: list[TermOut]  # current and future
    vacant: int  # seats without a holder today


class BodyOut(Out):
    id: int
    name: str
    kind: str
    department_id: int | None
    department_name: str
    invite_days: int
    invite_forms: list[str]
    motion_days: int
    voters: str
    min_age: int | None
    max_age: int | None
    min_months: int
    active_only: bool
    paused_vote: bool
    minors: str
    proxies: bool
    proxy_limit: int
    quorum_kind: str
    quorum_value: int
    abstentions_count: bool
    calendar: bool
    active: bool
    sort: int
    offices: list[OfficeOut]
    meetings: int


class Bodies(Out):
    items: list[BodyOut]
    expiring: list[TermOut]  # current terms ending within the reminder or past their end (until a successor)


def _meeting_titles(s: Session, ids: set[int]) -> dict[int, str]:
    if not ids:
        return {}
    return dict(s.execute(select(AsmMeeting.id, AsmMeeting.title).where(AsmMeeting.id.in_(ids))).all())


def term_state(t: AsmTerm, day: str, remind: str) -> str:
    if t.ended_on is not None and t.ended_on < day:
        return "ended"
    if t.start_on > day:
        return "future"
    if t.ended_on is not None:  # its last day is entered: neither overdue nor about to end
        return "current"
    if t.end_on is not None and t.end_on < day:
        return "overdue"
    if t.end_on is not None and t.end_on <= remind:
        return "ending"
    return "current"


def term_outs(s: Session, terms: list[AsmTerm]) -> list[TermOut]:
    day = today()
    remind = (day + timedelta(days=core.load_settings(s).remind_days)).isoformat()
    titles = _meeting_titles(s, {t.meeting_id for t in terms if t.meeting_id})
    return [TermOut(id=t.id, office_id=t.office_id, member_id=t.member_id, name=t.name, start_on=t.start_on,
                    end_on=t.end_on, ended_on=t.ended_on, end_reason=t.end_reason, meeting_id=t.meeting_id,
                    meeting_title=titles.get(t.meeting_id or 0, ""), note=t.note,
                    state=term_state(t, day.isoformat(), remind)) for t in terms]


def _office_out(s: Session, o: AsmOffice) -> OfficeOut:
    day = today().isoformat()
    terms = list(s.scalars(select(AsmTerm).where(AsmTerm.office_id == o.id, or_(
        AsmTerm.ended_on.is_(None), AsmTerm.ended_on >= day)).order_by(AsmTerm.start_on, AsmTerm.id)))
    now = sum(1 for t in terms if t.start_on <= day)
    return OfficeOut(id=o.id, body_id=o.body_id, name=o.name, kind=o.kind, seats=o.seats, term_years=o.term_years,
                     until_successor=o.until_successor, active=o.active, sort=o.sort, holders=term_outs(s, terms),
                     vacant=max(o.seats - now, 0))


def body_out(s: Session, b: AsmBody) -> BodyOut:
    dep = s.get(Department, b.department_id) if b.department_id else None
    offices = list(s.scalars(select(AsmOffice).where(AsmOffice.body_id == b.id).order_by(AsmOffice.sort,
                                                                                          AsmOffice.id)))
    meetings = s.scalar(select(func.count()).select_from(AsmMeeting).where(AsmMeeting.body_id == b.id)) or 0
    return BodyOut(id=b.id, name=b.name, kind=b.kind, department_id=b.department_id,
                   department_name=dep.name if dep else "", invite_days=b.invite_days,
                   invite_forms=core.forms_of(b.invite_forms), motion_days=b.motion_days, voters=b.voters,
                   min_age=b.min_age, max_age=b.max_age, min_months=b.min_months, active_only=b.active_only,
                   paused_vote=b.paused_vote, minors=b.minors, proxies=b.proxies, proxy_limit=b.proxy_limit,
                   quorum_kind=b.quorum_kind, quorum_value=b.quorum_value,
                   abstentions_count=b.abstentions_count, calendar=b.calendar, active=b.active, sort=b.sort,
                   offices=[_office_out(s, o) for o in offices], meetings=meetings)


def expiring(s: Session) -> list[TermOut]:
    day = today()
    remind = (day + timedelta(days=core.load_settings(s).remind_days)).isoformat()
    terms = list(s.scalars(select(AsmTerm).where(
        core.term_current(day.isoformat()), AsmTerm.ended_on.is_(None), AsmTerm.end_on.is_not(None),
        AsmTerm.end_on <= remind).order_by(AsmTerm.end_on, AsmTerm.id)))
    # each successor already chosen (a future term of the same office) settles one, the one that ends first
    later = {office: int(n) for office, n in s.execute(select(AsmTerm.office_id, func.count()).where(
        AsmTerm.start_on > day.isoformat()).group_by(AsmTerm.office_id))}
    out = []
    for t in term_outs(s, terms):
        if later.get(t.office_id, 0) > 0:
            later[t.office_id] -= 1
        else:
            out.append(t)
    return out


@command("assembly_bodies", "The club's bodies with their rules, offices and today's holders, and the terms that end "
         "soon or have ended without a successor.", input=Empty, output=Bodies, method="GET",
         path="/assembly/bodies", tag=TAG)
def assembly_bodies(ctx: Context, _: Empty) -> Bodies:
    s = core.require(ctx)
    rows = s.scalars(select(AsmBody).order_by(AsmBody.sort, AsmBody.name.collate("vh_fold")))
    return Bodies(items=[body_out(s, b) for b in rows], expiring=expiring(s))


GENERAL_MIN_AGE = 18  # a new general assembly unless told otherwise (decisions 2026-12-22); null: no minimum


class BodyIn(In):
    id: int | None = None
    name: Name
    kind: BodyKind = "general"
    department_id: int | None = None
    invite_days: int = Field(default=14, ge=0, le=365)
    invite_forms: list[Form] = Field(default_factory=lambda: list[Form](["email", "post"]), max_length=3)
    motion_days: int = Field(default=7, ge=0, le=365)
    voters: Literal["members", "department", "offices"] = "members"
    min_age: int | None = Field(default=None, ge=0, le=120)
    max_age: int | None = Field(default=None, ge=0, le=120)
    min_months: int = Field(default=0, ge=0, le=600)
    active_only: bool = False
    paused_vote: bool = False  # members whose membership rests on the day vote too (not asked for "offices")
    minors: Literal["none", "guardians_invited", "guardians_vote"] = "none"
    proxies: bool = False
    proxy_limit: int = Field(default=1, ge=1, le=50)
    quorum_kind: Literal["none", "count", "percent"] = "none"
    quorum_value: int = Field(default=0, ge=0, le=100000)
    abstentions_count: bool = False
    calendar: bool | None = None  # left out: the general and the departments' meetings yes, the board's no
    active: bool = True
    sort: int = Field(default=0, ge=-10000, le=10000)

    @model_validator(mode="after")
    def _check(self) -> "BodyIn":
        if self.id is None and self.kind == "general" and "min_age" not in self.model_fields_set and (
                self.max_age is None or self.max_age >= GENERAL_MIN_AGE):
            self.min_age = GENERAL_MIN_AGE
        if self.min_age is not None and self.max_age is not None and self.min_age > self.max_age:
            raise CommandError("asm_bad_ages", 400)
        if self.quorum_kind == "percent" and self.quorum_value > 100:
            raise CommandError("asm_bad_quorum", 400)
        if self.voters == "department" and self.department_id is None:
            raise CommandError("asm_needs_department", 400)
        return self


@command("assembly_body_save", "Add or change a body: its kind, department, invitation (days, forms), motion "
         "deadline, who may vote (circle, ages on the meeting's day, months of membership, active members, "
         "resting ones, minors through guardians; a new general assembly starts with 18 years), proxies, quorum, "
         "whether abstentions count and whether its meetings go into the website's calendar.", input=BodyIn,
         output=BodyOut, method="POST", path="/assembly/bodies", tag=TAG)
def assembly_body_save(ctx: Context, p: BodyIn) -> BodyOut:
    s = core.require(ctx)
    b = s.get(AsmBody, p.id) if p.id is not None else AsmBody()
    if b is None:
        raise NotFound()
    if p.department_id is not None and s.get(Department, p.department_id) is None:
        raise CommandError("asm_unknown_department", 400)
    clash = s.scalar(select(AsmBody.id).where(func.vh_fold(AsmBody.name) == fold(p.name), AsmBody.id != (b.id or 0)))
    if clash is not None:
        raise CommandError("asm_body_exists", 409, p.name)
    for key in ("name", "kind", "department_id", "invite_days", "motion_days", "voters", "min_age", "max_age",
                "min_months", "active_only", "paused_vote", "minors", "proxies", "proxy_limit", "quorum_kind",
                "quorum_value", "abstentions_count", "active", "sort"):
        setattr(b, key, getattr(p, key))
    b.invite_forms = json.dumps([f for f in core.FORMS if f in p.invite_forms])
    if p.calendar is not None:
        b.calendar = p.calendar
    elif p.id is None:
        b.calendar = p.kind in ("general", "department", "youth")
    if p.id is None:
        s.add(b)
    s.flush()
    return body_out(s, b)


@command("assembly_body_delete", "Delete a body without meetings and offices (one with history is switched off "
         "instead).", input=ById, output=Ok, method="DELETE", path="/assembly/bodies/{id}", tag=TAG)
def assembly_body_delete(ctx: Context, p: ById) -> Ok:
    s = core.require(ctx)
    b = core.body_for(s, p.id)
    used = s.scalar(select(AsmMeeting.id).where(AsmMeeting.body_id == b.id).limit(1)) or s.scalar(
        select(AsmOffice.id).where(AsmOffice.body_id == b.id).limit(1))
    if used is not None:
        raise CommandError("asm_body_used", 409)
    s.delete(b)
    return Ok()


class OfficeIn(In):
    id: int | None = None
    body_id: int
    name: Name
    kind: OfficeKind = "other"
    seats: int = Field(default=1, ge=1, le=50)
    term_years: int = Field(default=2, ge=0, le=10)
    until_successor: bool = True
    active: bool = True
    sort: int = Field(default=0, ge=-10000, le=10000)


@command("assembly_office_save", "Add or change an office of a body: its kind, seats, years of a term (0: open) and "
         "whether holders stay in office after the end until a successor is chosen.", input=OfficeIn,
         output=OfficeOut, method="POST", path="/assembly/offices", tag=TAG)
def assembly_office_save(ctx: Context, p: OfficeIn) -> OfficeOut:
    s = core.require(ctx)
    core.body_for(s, p.body_id)
    o = s.get(AsmOffice, p.id) if p.id is not None else AsmOffice()
    if o is None:
        raise NotFound()
    clash = s.scalar(select(AsmOffice.id).where(AsmOffice.body_id == p.body_id,
                                                func.vh_fold(AsmOffice.name) == fold(p.name),
                                                AsmOffice.id != (o.id or 0)))
    if clash is not None:
        raise CommandError("asm_office_exists", 409, p.name)
    if o.id is not None and o.body_id != p.body_id and s.scalar(select(AsmTerm.id).where(
            AsmTerm.office_id == o.id).limit(1)) is not None:
        raise CommandError("asm_office_used", 409)
    for key in ("body_id", "name", "kind", "seats", "term_years", "until_successor", "active", "sort"):
        setattr(o, key, getattr(p, key))
    if p.id is None:
        s.add(o)
    s.flush()
    return _office_out(s, o)


@command("assembly_office_delete", "Delete an office nobody held (one with holders is switched off instead).",
         input=ById, output=Ok, method="DELETE", path="/assembly/offices/{id}", tag=TAG)
def assembly_office_delete(ctx: Context, p: ById) -> Ok:
    s = core.require(ctx)
    o = s.get(AsmOffice, p.id)
    if o is None:
        raise NotFound()
    if s.scalar(select(AsmTerm.id).where(AsmTerm.office_id == o.id).limit(1)) is not None:
        raise CommandError("asm_office_used", 409)
    s.delete(o)
    return Ok()


class TermsQuery(In):
    office_id: int | None = None
    body_id: int | None = None
    member_id: int | None = None


class Terms(Out):
    items: list[TermOut]


@command("assembly_terms", "The history of offices: who held which office when, elected at which meeting, and why "
         "the term ended (one office, a body or a member).", input=TermsQuery, output=Terms, method="GET",
         path="/assembly/terms", tag=TAG)
def assembly_terms(ctx: Context, p: TermsQuery) -> Terms:
    s = core.require(ctx)
    query = select(AsmTerm)
    if p.office_id is not None:
        query = query.where(AsmTerm.office_id == p.office_id)
    if p.body_id is not None:
        query = query.where(AsmTerm.office_id.in_(select(AsmOffice.id).where(AsmOffice.body_id == p.body_id)))
    if p.member_id is not None:
        query = query.where(AsmTerm.member_id == p.member_id)
    rows = list(s.scalars(query.order_by(AsmTerm.start_on.desc(), AsmTerm.id.desc()).limit(500)))
    return Terms(items=term_outs(s, rows))


class TermIn(In):
    id: int | None = None
    office_id: int
    member_id: int | None = None  # a new term needs a member; a kept one may stay without (deleted person)
    start_on: date
    end_on: date | None = None  # left out for a new term: from the office's years
    note: Note = ""


def _overlaps(s: Session, office_id: int, member_id: int, start: str, end: str | None, own: int | None) -> bool:
    query = select(AsmTerm.id).where(AsmTerm.office_id == office_id, AsmTerm.member_id == member_id,
                                     AsmTerm.id != (own or 0),
                                     or_(AsmTerm.ended_on.is_(None), AsmTerm.ended_on >= start))
    if end is not None:
        query = query.where(AsmTerm.start_on <= end)
    return s.scalar(query.limit(1)) is not None


@command("assembly_term_save", "Record a holder of an office by hand (appointed, co-opted, from before Vereinsheim) "
         "or correct the days of a term. Elections make terms through assembly_election_apply.", input=TermIn,
         output=TermOut, method="POST", path="/assembly/terms", tag=TAG)
def assembly_term_save(ctx: Context, p: TermIn) -> TermOut:
    s = core.require(ctx)
    o = s.get(AsmOffice, p.office_id)
    if o is None:
        raise NotFound()
    t = s.get(AsmTerm, p.id) if p.id is not None else None
    if p.id is not None and t is None:
        raise NotFound()
    if p.end_on is not None and p.end_on < p.start_on:
        raise CommandError("asm_bad_term", 400)
    if t is None or p.member_id != t.member_id:
        if p.member_id is None:
            raise CommandError("asm_term_member", 400)
        m = s.get(Member, p.member_id)
        if m is None:
            raise CommandError("unknown_member", 400, p.member_id)
        check_not_archived(m)
    start = p.start_on.isoformat()
    end = p.end_on.isoformat() if p.end_on else None
    if t is None:
        end = end or (e.isoformat() if (e := rules.term_end(p.start_on, o.term_years)) else None)
        t = AsmTerm(office_id=o.id, name="", start_on=start)
        s.add(t)
    if p.member_id is not None and _overlaps(s, o.id, p.member_id, start, t.ended_on or end, t.id):
        raise CommandError("asm_term_overlap", 409)
    if p.member_id is not None and p.member_id != t.member_id:
        m = s.get(Member, p.member_id)
        t.member_id, t.name = p.member_id, core.name_of(m) if m else ""
    if t.ended_on is not None and t.ended_on < start:
        raise CommandError("asm_bad_term", 400)
    t.office_id, t.start_on, t.end_on, t.note = o.id, start, end, p.note
    s.flush()
    return term_outs(s, [t])[0]


class TermEndIn(In):
    id: int
    ended_on: date | None  # null: ended by mistake, the term goes on
    reason: EndReason = "resigned"


@command("assembly_term_end", "End a term early (resigned, removed) or on its day; the office becomes vacant from "
         "the next day. Without a day the end is taken back.", input=TermEndIn,
         output=TermOut, method="POST", path="/assembly/terms/{id}/end", tag=TAG)
def assembly_term_end(ctx: Context, p: TermEndIn) -> TermOut:
    s = core.require(ctx)
    t = s.get(AsmTerm, p.id)
    if t is None:
        raise NotFound()
    if p.ended_on is None:
        m = s.get(Member, t.member_id) if t.member_id is not None else None
        if m is None:
            raise CommandError("asm_term_member", 409)
        check_not_archived(m)
        if _overlaps(s, t.office_id, m.id, t.start_on, None, t.id):
            raise CommandError("asm_term_overlap", 409)
        t.ended_on, t.end_reason = None, ""
    elif p.ended_on.isoformat() < t.start_on:
        raise CommandError("asm_bad_term", 400)
    else:
        t.ended_on, t.end_reason = p.ended_on.isoformat(), p.reason
    s.flush()
    return term_outs(s, [t])[0]


@command("assembly_term_delete", "Remove a term entered by mistake; one that ended is history and stays. The election "
         "that made it can be applied or counted again.",
         input=ById, output=Ok, method="DELETE", path="/assembly/terms/{id}", tag=TAG)
def assembly_term_delete(ctx: Context, p: ById) -> Ok:
    s = core.require(ctx)
    t = s.get(AsmTerm, p.id)
    if t is None:
        raise NotFound()
    if t.ended_on is not None:
        raise CommandError("asm_term_ended", 409)
    core.drop_term(s, t)
    return Ok()


class PeopleQuery(In):
    q: Annotated[str, StringConstraints(max_length=100)] = ""


class Person(Out):
    member_id: int
    name: str
    first_name: str
    last_name: str
    member_no: str | None


class People(Out):
    items: list[Person]


@command("assembly_people", "Search as you type for today's members (not archived): holders, candidates, who made a "
         "motion.", input=PeopleQuery, output=People, method="GET", path="/assembly/people", tag=TAG,
         right="assembly.minutes")
def assembly_people(ctx: Context, p: PeopleQuery) -> People:
    s = core.require(ctx)
    words = [w for w in p.q.replace(",", " ").split() if w]
    if not words:
        return People(items=[])
    query = select(Member).where(member_current(today().isoformat()), Member.archived_on.is_(None))
    for w in words:
        pattern = func.vh_fold(f"%{w.replace('%', '').replace('_', '')}%")
        query = query.where(or_(func.vh_fold(Member.first_name).like(pattern),
                                func.vh_fold(Member.last_name).like(pattern), Member.member_no == w))
    hits = s.scalars(query.order_by(Member.last_name.collate("vh_fold"), Member.first_name.collate("vh_fold"))
                     .limit(20))
    return People(items=[Person(member_id=m.id, name=core.name_of(m), first_name=m.first_name, last_name=m.last_name,
                                member_no=m.member_no) for m in hits])
