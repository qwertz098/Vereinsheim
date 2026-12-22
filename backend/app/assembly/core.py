"""Shared parts of assemblies: the module check, who is entitled on a meeting's day, the invitation's deadline, the
votes present, the website's calendar, and what happens to offices when members leave, are archived or deleted."""

import json
from dataclasses import dataclass, field
from datetime import date

from pydantic import BaseModel, Field
from sqlalchemy import and_, delete, func, inspect, or_, select, update
from sqlalchemy.orm import Session, selectinload

from .. import archive, modules
from .. import settings as club_settings
from ..commands import CommandError, Context, NotFound
from ..dates import parse, today
from ..members import department_current, group_current, member_current, member_paused, paused_on
from ..models import Member, MemberDepartment, MemberGroup
from . import rules
from .models import (
    AsmAttendee,
    AsmBody,
    AsmCandidate,
    AsmInvitation,
    AsmItem,
    AsmMeeting,
    AsmMotion,
    AsmOffice,
    AsmTerm,
)

MODULE = "assembly"
FORMS = ("email", "post", "website")


class AssemblySettings(BaseModel):
    """Stored under "assembly" (commands in settings.py)."""

    national_holidays: bool = True  # Germany's nationwide public holidays count as no working day
    state: rules.State = ""  # and those of this state, every year
    extra_holidays: list[date] = Field(default_factory=list)  # single days of the town's or the club's own
    workday: bool = True  # a last day on a weekend or holiday moves to the working day before
    post_days: int = 3  # days a letter travels: added to the deadline for invitations by post
    remind_days: int = 90  # terms ending within this many days are shown as expiring


def load_settings(s: Session) -> AssemblySettings:
    return club_settings.load(s, MODULE, AssemblySettings)


def require(ctx: Context) -> Session:
    """Refuse when the module is off; every command of the module calls this first."""
    modules.require(ctx, MODULE)
    return ctx.session


def name_of(m: Member) -> str:
    return f"{m.first_name} {m.last_name}".strip()


def body_for(s: Session, body_id: int) -> AsmBody:
    b = s.get(AsmBody, body_id)
    if b is None:
        raise NotFound()
    return b


# the rules of a body that are fixed on a meeting when it is opened
HELD = ("name", "voters", "department_id", "min_age", "max_age", "min_months", "active_only", "paused_vote", "minors",
        "proxies", "proxy_limit", "quorum_kind", "quorum_value", "abstentions_count", "motion_days")


def keep_rules(m: AsmMeeting, b: AsmBody) -> None:
    """Fix the body's rules on the meeting (when it is opened)."""
    m.rules = json.dumps({k: getattr(b, k) for k in HELD}, ensure_ascii=False)


def held_body(m: AsmMeeting, b: AsmBody) -> AsmBody:
    """The body as it counts for this meeting: once opened with the rules of that moment (a copy outside the
    session), so a later change of the body changes neither the result nor the minutes of a held meeting."""
    if not m.rules:
        return b
    return AsmBody(**{c.key: getattr(b, c.key) for c in inspect(AsmBody).column_attrs} | json.loads(m.rules))


def meeting_body(s: Session, m: AsmMeeting) -> AsmBody:
    return held_body(m, body_for(s, m.body_id))


def quorum_needed(m: AsmMeeting, b: AsmBody, entitled: int | None = None) -> int:
    """Votes the meeting's quorum asks for (`b` from `meeting_body`)."""
    return rules.quorum_needed(b.quorum_kind, b.quorum_value, m.entitled_count if entitled is None else entitled)


def meeting_for(s: Session, meeting_id: int) -> AsmMeeting:
    m = s.get(AsmMeeting, meeting_id)
    if m is None:
        raise NotFound()
    return m


def item_for(s: Session, item_id: int) -> tuple[AsmItem, AsmMeeting]:
    item = s.get(AsmItem, item_id)
    if item is None:
        raise NotFound()
    return item, meeting_for(s, item.meeting_id)


def forms_of(raw: str) -> list[str]:
    try:
        value = json.loads(raw or "[]")
    except ValueError:
        return []
    return [f for f in FORMS if f in value]


def check_changeable(m: AsmMeeting) -> None:
    """A locked (signed) or cancelled meeting stays as it is."""
    if m.locked_at is not None:
        raise CommandError("asm_locked", 409)
    if m.status == "cancelled":
        raise CommandError("asm_cancelled", 409)


def unsign(m: AsmMeeting) -> None:
    """A change of what the minutes say after the first signature takes it back: nobody signs what changes later."""
    m.chair_signature = m.taker_signature = None
    m.chair_signed_at = m.taker_signed_at = None
    m.chair_signed_by = m.taker_signed_by = ""


def anything_recorded(s: Session, m: AsmMeeting) -> bool:
    """Somebody checked in, something was voted on or written down: the meeting was held."""
    if m.minutes_intro or m.minutes_end:
        return True
    return any(s.scalar(q.limit(1)) is not None for q in (
        select(AsmAttendee.id).where(AsmAttendee.meeting_id == m.id),
        select(AsmTerm.id).where(AsmTerm.meeting_id == m.id),
        select(AsmItem.id).where(AsmItem.meeting_id == m.id, or_(
            AsmItem.voted_at.is_not(None), AsmItem.outcome != "", AsmItem.notes != "", AsmItem.rounds != "[]"))))


def check_running(m: AsmMeeting) -> None:
    """Check-in and votes: once the meeting is opened, until the minutes are signed."""
    check_changeable(m)
    if m.status not in ("open", "closed"):
        raise CommandError("asm_not_open", 409)


# --- terms -----------------------------------------------------------------------------------------------------------

def term_current(day: str):  # noqa: ANN201 - a SQL condition
    """A term held on `day`: begun, not ended (a term past its planned end without a successor still counts when its
    office says "until a successor"; `refresh_terms` ends the others)."""
    return and_(AsmTerm.start_on <= day, or_(AsmTerm.ended_on.is_(None), AsmTerm.ended_on >= day))


def holders(s: Session, office_id: int, day: str) -> list[AsmTerm]:
    return list(s.scalars(select(AsmTerm).where(AsmTerm.office_id == office_id, term_current(day))
                          .order_by(AsmTerm.start_on, AsmTerm.id)))


def end_terms_of(s: Session, member_id: int, day: str, reason: str) -> int:
    """End every term of a member still running on `day` (left, archived): ended the day given. A term that would
    have begun later never does: it goes."""
    rows = list(s.scalars(select(AsmTerm).where(AsmTerm.member_id == member_id, AsmTerm.ended_on.is_(None))))
    for t in rows:
        if t.start_on > day:
            drop_term(s, t)
        else:
            t.ended_on, t.end_reason = day, reason
    return len(rows)


def drop_term(s: Session, t: AsmTerm) -> None:
    """Delete a term; the election that made it can be applied (or counted) again."""
    item = s.get(AsmItem, t.item_id) if t.item_id else None
    if item is not None:
        item.applied_at = None
    s.delete(t)


def refresh_terms(s: Session, day: date) -> int:
    """Terms whose planned end has passed end on that day, unless their office keeps holders until a successor."""
    keep = select(AsmOffice.id).where(AsmOffice.until_successor.is_(True))
    rows = list(s.scalars(select(AsmTerm).where(AsmTerm.ended_on.is_(None), AsmTerm.end_on.is_not(None),
                                                AsmTerm.end_on < day.isoformat(), AsmTerm.office_id.not_in(keep))))
    for t in rows:
        t.ended_on, t.end_reason = t.end_on, "term"
    return len(rows)


@archive.on_archive
def member_archived(s: Session, member_id: int) -> None:
    """An archived member holds no office any more (decisions 2026-12-21)."""
    end_terms_of(s, member_id, today().isoformat(), "archived")


@archive.on_daily
def daily(s: Session, years: int, day: date) -> None:
    """Every night: terms of members who left end on their last day; terms past their end without "until a
    successor" end."""
    del years
    gone = s.execute(select(Member.id, Member.left_on).where(Member.left_on.is_not(None),
                                                             Member.left_on < day.isoformat(),
                                                             Member.id.in_(select(AsmTerm.member_id).where(
                                                                 AsmTerm.ended_on.is_(None)))))
    for member_id, left_on in gone:
        end_terms_of(s, member_id, left_on or day.isoformat(), "left")
    refresh_terms(s, day)


@archive.on_forget
def forget_member(s: Session, member_id: int) -> None:
    """A member deleted for good: offices held, candidacies, motions and the attendance of held meetings are records
    of the association and keep the name without the link to the person (decisions 2026-12-21); invitations and the
    attendance of meetings not yet held go."""
    s.execute(update(AsmTerm).where(AsmTerm.member_id == member_id).values(member_id=None))
    s.execute(update(AsmCandidate).where(AsmCandidate.member_id == member_id).values(member_id=None))
    s.execute(update(AsmMotion).where(AsmMotion.member_id == member_id).values(member_id=None))
    s.execute(delete(AsmInvitation).where(AsmInvitation.member_id == member_id))
    open_ = select(AsmMeeting.id).where(AsmMeeting.status.in_(("planned", "invited")))
    s.execute(delete(AsmAttendee).where(AsmAttendee.member_id == member_id, AsmAttendee.meeting_id.in_(open_)))
    s.execute(update(AsmAttendee).where(AsmAttendee.member_id == member_id).values(member_id=None))


# --- who is entitled -------------------------------------------------------------------------------------------------

@dataclass
class Guardian:
    contact_id: int
    name: str
    email: str


@dataclass
class Voter:
    member_id: int
    name: str
    right: str  # vote | guardian (a guardian votes for the minor) | invited (guardians invited, no vote)
    birth_date: str | None
    guardians: list[Guardian] = field(default_factory=list)


@dataclass
class Circle:
    voters: list[Voter]  # entitled to vote (themselves or through a guardian)
    copies: list[Voter]  # members whose guardians get the invitation as well (no vote of the guardian)
    excluded: dict[str, int]  # too_young, too_old, too_new, inactive, paused: how many
    no_birth_date: int  # counted as old enough
    resting: list[Voter] = field(default_factory=list)  # invited without a vote: only their membership rests


def rules_of(b: AsmBody) -> rules.Rules:
    minors = b.minors if b.minors in ("none", "guardians_invited", "guardians_vote") else "none"
    return rules.Rules(min_age=b.min_age, max_age=b.max_age, min_months=b.min_months, active_only=b.active_only,
                       paused_vote=bool(b.paused_vote), minors=minors)  # type: ignore[arg-type]


def guardians_of(m: Member) -> list[Guardian]:
    """The guardians who receive the club's messages about a member."""
    return [Guardian(c.id, c.name, c.email.strip()) for c in m.contacts
            if c.kind == "guardian" and c.receives_messages]


def circle(s: Session, b: AsmBody, day: str) -> Circle:
    """Who the body's meeting on `day` is for: today's rules applied to the members on that day (not archived), in
    the body's circle (the club, its department, the holders of its offices)."""
    query = select(Member).options(selectinload(Member.contacts)).where(member_current(day),
                                                                         Member.archived_on.is_(None))
    if b.voters == "department":
        query = query.where(Member.id.in_(select(MemberDepartment.member_id).where(
            MemberDepartment.department_id == (b.department_id or 0), department_current(day))))
    elif b.voters == "offices":
        query = query.where(Member.id.in_(select(AsmTerm.member_id).join(AsmOffice).where(
            AsmOffice.body_id == b.id, term_current(day))))
    # the vote of an office goes with the office, also while its holder's membership rests
    asks_paused = b.voters != "offices"
    rows = list(s.execute(query.add_columns(member_paused(day)).order_by(
        Member.last_name.collate("vh_fold"), Member.first_name.collate("vh_fold"), Member.id)))
    active: set[int] = set()
    if b.active_only and rows:
        active = set(s.scalars(select(MemberGroup.member_id).where(group_current(day))))
    r = rules_of(b)
    on = date.fromisoformat(day)
    out = Circle([], [], {}, 0)
    for m, paused in rows:
        birth = parse(m.birth_date)
        joined, is_active = date.fromisoformat(m.joined_on), m.id in active
        right = rules.voting_right(r, on, birth=birth, joined=joined, active=is_active, paused=asks_paused and paused)
        guardians = guardians_of(m)
        if right == "paused":  # who the invitation goes to is as if they voted
            right = rules.voting_right(r, on, birth=birth, joined=joined, active=is_active)
            out.excluded["paused"] = out.excluded.get("paused", 0) + 1
            if birth is None:
                out.no_birth_date += 1
            out.resting.append(Voter(m.id, name_of(m), right, m.birth_date, guardians))
            if right == "vote" and rules.guardians_invited(r, on, birth) and guardians:
                out.copies.append(Voter(m.id, name_of(m), "invited", m.birth_date, guardians))
            continue
        if right in ("vote", "guardian"):
            if birth is None:
                out.no_birth_date += 1
            out.voters.append(Voter(m.id, name_of(m), right, m.birth_date, guardians))
            if right == "vote" and rules.guardians_invited(r, on, birth) and guardians:
                out.copies.append(Voter(m.id, name_of(m), "invited", m.birth_date, guardians))
        else:
            out.excluded[right] = out.excluded.get(right, 0) + 1
    return out


def rests_without_vote(b: AsmBody, m: AsmMeeting, member: Member) -> bool:
    """Whether this member is invited to the meeting without a vote, because the membership rests on its day."""
    return b.voters != "offices" and not b.paused_vote and paused_on(member, date.fromisoformat(m.day))


# --- the invitation's deadline ---------------------------------------------------------------------------------------

def deadlines(s: Session, m: AsmMeeting, b: AsmBody, forms: list[str],
              cfg: AssemblySettings | None = None) -> dict[str, date]:
    """The latest day per form of invitation (by post the days a letter travels come on top). Pass the settings when
    asking for many meetings."""
    cfg = cfg or load_settings(s)
    day = date.fromisoformat(m.day)
    extra = set(cfg.extra_holidays)
    return {f: rules.latest_invite_day(day, b.invite_days, post_days=cfg.post_days if f == "post" else 0,
                                       workday=cfg.workday, extra_holidays=extra, state=cfg.state,
                                       national_holidays=cfg.national_holidays) for f in forms}


def latest_day(s: Session, m: AsmMeeting, b: AsmBody, cfg: AssemblySettings | None = None) -> date | None:
    """The latest day to invite: once invited, the one that counted then."""
    if m.latest_invite_on:
        return date.fromisoformat(m.latest_invite_on)
    found = deadlines(s, m, b, forms_of(b.invite_forms), cfg)
    return min(found.values()) if found else None


# --- votes present ---------------------------------------------------------------------------------------------------

def present_votes(s: Session, meeting_id: int) -> int:
    """Votes in the room: members and guardians present, and proxies carried by someone present."""
    own = s.scalar(select(func.count()).select_from(AsmAttendee).where(
        AsmAttendee.meeting_id == meeting_id, AsmAttendee.role.in_(("member", "guardian")),
        AsmAttendee.left_at.is_(None))) or 0
    holder = AsmAttendee.__table__.alias("holder")
    carried = s.scalar(select(func.count()).select_from(AsmAttendee).join(
        holder, holder.c.id == AsmAttendee.holder_id).where(
        AsmAttendee.meeting_id == meeting_id, AsmAttendee.role == "proxy", AsmAttendee.left_at.is_(None),
        holder.c.left_at.is_(None))) or 0
    return int(own) + int(carried)


# --- the website's calendar ------------------------------------------------------------------------------------------

def sync_calendar(s: Session, m: AsmMeeting, b: AsmBody, actor: str) -> None:
    """With the website on and the body's meetings in its calendar: a draft date for the meeting (the editors
    publish it), kept in step with the meeting's day, times and place; a cancelled meeting's date says so."""
    if not modules.enabled(s).get("homepage") or not b.calendar:
        return
    from ..homepage import content
    from ..homepage.models import HpEvent

    e = s.get(HpEvent, m.hp_event_id) if m.hp_event_id else None
    if e is None:
        if m.status == "cancelled":
            return
        e = HpEvent(author=actor, slug="", code="")
    title = m.title[:200]
    place = m.place or ("online" if m.online_url else "")
    content.apply_event(s, e, content.EventFields(
        title=title, slug=e.slug or None, start_date=date.fromisoformat(m.day), start_time=m.start_time,
        end_time=m.end_time if m.start_time else None, place=place[:200], body=e.body or "",
        department_id=b.department_id if b.kind in ("department", "youth") else e.department_id,
        members_only=bool(e.members_only), contact_member_id=e.contact_member_id, contact_text=e.contact_text or ""))
    m.hp_event_id = e.id
