"""The attendance part of the coach's link (app/coachlinks.py): for the groups the member leads today, the sessions
of the last days and the next week, entering attendance (today and `back_days` back), the address book, messages to
the own groups and statistics.

What a coach sees of people: names and roles. Phone and e-mail (also of guardians and emergency contacts) only of
members who agreed to the consent topic chosen in the settings (template "coach_contact"); never addresses, birth
dates or bank data. Messages go through the club's outbox like the board's, to today's members of the own groups and
their contacts, only by the ways each one agreed to (WhatsApp consent) and without information messages for whoever
opted out (decisions 2026-12-20, row "Übungsleiter senden …"); the coach sees names and who is not reached, not
the addresses (except the WhatsApp numbers the coach sends to by hand, which open WhatsApp on the coach's phone).
"""

import hashlib
from datetime import date, timedelta
from typing import Annotated
from urllib.parse import quote

from pydantic import Field, StringConstraints
from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from .. import coachlinks, consents
from .. import messages as outbox_messages
from ..coachlinks import CoachIn
from ..commands import CommandError, Context, FileResult, command
from ..dates import today
from ..models import Member, Message, SportGroup
from ..schemas import Line, Out
from . import core, plan, stats
from .settings import contact_topic
from .settings import load as load_settings

TAG = "attendance"
AHEAD_DAYS = 7  # the coach sees the coming week too (to cancel a session ahead)
MESSAGES_PER_DAY = 10  # per link: a lost link cannot flood the members


def _coach(ctx: Context, p: CoachIn) -> coachlinks.Coach:
    coach = coachlinks.resolve(ctx, p.token, p.pin)
    if not coach.groups:
        raise CommandError("module_off", 409, "attendance")
    return coach


def _own_group(coach: coachlinks.Coach, group_id: int) -> None:
    if group_id not in coach.groups:
        raise CommandError("att_not_own_group", 403)


# --- sessions --------------------------------------------------------------------------------------------------------

class CoachSession(core.SessionOut):
    group_name: str
    editable: bool


class CoachSessions(Out):
    items: list[CoachSession]


@command("coach_sessions", "The sessions of the coach's groups from `back_days` ago to a week ahead, by day and "
         "time.", input=CoachIn, output=CoachSessions, method="POST", path="/public/coach/sessions", access="link",
         tag=TAG, write=False, audit=True)
def coach_sessions(ctx: Context, p: CoachIn) -> CoachSessions:
    s = ctx.session
    coach = _coach(ctx, p)
    back = load_settings(s).back_days
    t = today()
    names = {g.id: g.name for g in coachlinks.group_refs(s, coach.groups)}
    items = [CoachSession(**x.model_dump(), group_name=names[x.group_id],
                          editable=plan.editable(date.fromisoformat(x.day), t, back))
             for x in core.sessions(s, list(coach.groups), t - timedelta(days=back), t + timedelta(days=AHEAD_DAYS))]
    return CoachSessions(items=items)


class CoachSessionIn(CoachIn, core.SessionRef):
    pass


class CoachSessionDetail(core.SessionDetail):
    editable: bool


def _visible(s: Session, day: date) -> bool:
    t = today()
    return t - timedelta(days=load_settings(s).back_days) <= day <= t + timedelta(days=AHEAD_DAYS)


@command("coach_session", "One session of the coach's groups with its list (names and roles only).",
         input=CoachSessionIn, output=CoachSessionDetail, method="POST", path="/public/coach/session",
         access="link", tag=TAG, write=False, audit=True)
def coach_session(ctx: Context, p: CoachSessionIn) -> CoachSessionDetail:
    s = ctx.session
    coach = _coach(ctx, p)
    _own_group(coach, p.group_id)
    if not _visible(s, p.day):
        raise CommandError("att_too_old", 403, load_settings(s).back_days)
    found = core.find(s, p)
    d = core.detail(s, p.group_id, found.session, found.out, ctx.lang)
    return CoachSessionDetail(**d.model_dump(),
                              editable=plan.editable(p.day, today(), load_settings(s).back_days))


class CoachSaveIn(CoachIn, core.SaveIn):
    pass


@command("coach_session_save", "Enter attendance of a session of the own groups (today and the allowed days back), "
         "cancel it, or add a session that is not in the plan (if the club allows it). Sending the same again "
         "changes nothing (the phone's queue of unsent entries).", input=CoachSaveIn, output=CoachSessionDetail,
         method="POST", path="/public/coach/session/save", access="link", tag=TAG)
def coach_session_save(ctx: Context, p: CoachSaveIn) -> CoachSessionDetail:
    s = ctx.session
    coach = _coach(ctx, p)
    _own_group(coach, p.group_id)
    cfg = load_settings(s)
    if not plan.editable(p.day, today(), cfg.back_days):
        raise CommandError("att_too_old", 403, cfg.back_days)
    rec = core.save(s, p, ctx.actor, may_add=cfg.coach_sessions, may_edit_times=False)
    ctx.audit_target = str(rec.id)
    d = core.detail(s, p.group_id, rec, None, ctx.lang)
    return CoachSessionDetail(**d.model_dump(), editable=True)


# --- address book ----------------------------------------------------------------------------------------------------

class BookContact(Out):
    kind: str  # guardian | emergency | other
    name: str
    relation: str
    phone: str
    email: str


class BookPerson(Out):
    member_id: int
    name: str
    role: str
    shared: bool  # agreed: phone and e-mail shown
    phone: str
    email: str
    contacts: list[BookContact]


class BookGroup(Out):
    id: int
    name: str
    people: list[BookPerson]


class Book(Out):
    topic_set: bool  # a consent topic is chosen (else everyone is names only)
    groups: list[BookGroup]


def book(s: Session, group_ids: list[int]) -> Book:
    day = today().isoformat()
    topic = contact_topic(s)
    out: list[BookGroup] = []
    for g in s.scalars(select(SportGroup).where(SportGroup.id.in_(group_ids)).order_by(SportGroup.sort,
                                                                                       SportGroup.name)):
        roles = core.roster(s, g.id, day)
        members = list(s.scalars(select(Member).options(selectinload(Member.contacts))
                                 .where(Member.id.in_(roles))))
        agreed = consents.topic_consent(s, set(roles), topic)
        rows = []
        for m in members:
            shared = agreed.get(m.id) == "yes"
            rows.append(BookPerson(
                member_id=m.id, name=f"{m.first_name} {m.last_name}", role=roles[m.id], shared=shared,
                phone=m.phone if shared else "", email=m.email if shared else "",
                contacts=[BookContact(kind=c.kind, name=c.name, relation=c.relation, phone=c.phone, email=c.email)
                          for c in sorted(m.contacts, key=lambda c: c.sort) if c.phone or c.email] if shared else []))
        rows.sort(key=lambda r: (core.ROLE_ORDER[r.role], r.name.split(" ")[-1].casefold(), r.name.casefold()))
        out.append(BookGroup(id=g.id, name=g.name, people=rows))
    return Book(topic_set=topic is not None, groups=out)


class BookIn(CoachIn):
    group_id: int | None = None  # None: all own groups


@command("coach_book", "The address book of the coach's groups: names and roles; phone and e-mail (also of "
         "guardians and emergency contacts) of members who agreed.", input=BookIn, output=Book, method="POST",
         path="/public/coach/book", access="link", tag=TAG, write=False, audit=True)
def coach_book(ctx: Context, p: BookIn) -> Book:
    coach = _coach(ctx, p)
    if p.group_id is not None:
        _own_group(coach, p.group_id)
    return book(ctx.session, [p.group_id] if p.group_id is not None else list(coach.groups))


def _v(text: str) -> str:
    """A vCard text value (RFC 6350: backslash, comma, semicolon and line breaks escaped)."""
    return (text.replace("\\", "\\\\").replace(",", "\\,").replace(";", "\\;").replace("\r", "")
            .replace("\n", "\\n"))


def vcard(name: str, last: str, first: str, phone: str, email: str, org: str, note: str) -> str:
    lines = ["BEGIN:VCARD", "VERSION:3.0", f"FN:{_v(name)}", f"N:{_v(last)};{_v(first)};;;"]
    if phone:
        lines.append(f"TEL;TYPE=CELL:{_v(phone)}")
    if email:
        lines.append(f"EMAIL;TYPE=INTERNET:{_v(email)}")
    if org:
        lines.append(f"ORG:{_v(org)}")
    if note:
        lines.append(f"NOTE:{_v(note)}")
    lines.append("END:VCARD")
    return "\r\n".join(lines) + "\r\n"


class VcardIn(BookIn):
    member_id: int | None = None  # one person (with their contacts); None: the whole group or all groups


@command("coach_vcard", "Contacts of the address book as a vCard file for the phone: one person, a group or all "
         "own groups; only people who agreed (with their phone or e-mail).", input=VcardIn, output=None,
         method="POST", path="/public/coach/vcard", access="link", tag=TAG, write=False, audit=True)
def coach_vcard(ctx: Context, p: VcardIn) -> FileResult:
    from ..i18n import message

    coach = _coach(ctx, p)
    if p.group_id is not None:
        _own_group(coach, p.group_id)
    data = book(ctx.session, [p.group_id] if p.group_id is not None else list(coach.groups))
    cards: list[str] = []
    seen: set[str] = set()
    for g in data.groups:
        for person in g.people:
            if not person.shared or (p.member_id is not None and person.member_id != p.member_id):
                continue
            m = ctx.session.get(Member, person.member_id)
            if m is None:
                continue
            if person.phone or person.email:
                key = f"m{m.id}"
                if key not in seen:
                    seen.add(key)
                    cards.append(vcard(person.name, m.last_name, m.first_name, person.phone, person.email, g.name,
                                       message(f"att_role_{person.role}", ctx.lang)))
            for c in person.contacts:
                key = f"c{c.name}|{c.phone}|{c.email}"
                if key in seen:
                    continue
                seen.add(key)
                first, _, last = c.name.rpartition(" ")
                note = message(f"att_contact_{c.kind}", ctx.lang, person.name)
                cards.append(vcard(c.name, last or c.name, first, c.phone, c.email, g.name, note))
    if not cards:
        raise CommandError("att_no_contacts", 404)
    content = "".join(cards).encode()
    return FileResult(content, "text/vcard; charset=utf-8", hashlib.sha256(content).hexdigest()[:16],
                      filename="contacts.vcf")


# --- messages --------------------------------------------------------------------------------------------------------

class CoachMessageIn(CoachIn):
    group_ids: list[int] = Field(min_length=1, max_length=50)
    route: outbox_messages.Route = "email"
    kind: outbox_messages.Kind = "info"
    subject: Line = ""
    body: Annotated[str, StringConstraints(min_length=1, max_length=5000)]
    contacts: bool = True  # also guardians and other contacts who receive club messages


class Recipient(Out):
    name: str
    about: list[str]
    email: bool
    whatsapp: bool
    missing: list[str]


class CoachPreview(Out):
    people: list[Recipient]
    email_count: int
    whatsapp_count: int
    unreachable: int
    whatsapp_mode: str
    warnings: list[str]
    blocking: list[str]
    left_today: int  # messages this link may still send today


def _compose(s: Session, coach: coachlinks.Coach, p: CoachMessageIn) -> outbox_messages.Compose:
    for gid in p.group_ids:
        _own_group(coach, gid)
    from ..modules import enabled

    if not enabled(s).get("messages"):
        raise CommandError("module_off", 409, "messages")
    return outbox_messages.Compose(
        audience=outbox_messages.Audience(kind="group", ids=sorted(set(p.group_ids)), contacts=p.contacts),
        route=p.route, kind=p.kind, subject=p.subject, body=p.body, reply_to=coach.member.email or "")


def _left(s: Session, actor: str) -> int:
    start = today().isoformat()
    sent = s.scalar(select(func.count()).select_from(Message).where(Message.created_by == actor,
                                                                    Message.created_at >= start)) or 0
    return max(0, MESSAGES_PER_DAY - sent)


@command("coach_message_preview", "Who a message to the coach's groups would reach (names, by which way, who not "
         "and why). Sends nothing.", input=CoachMessageIn, output=CoachPreview, method="POST",
         path="/public/coach/message/preview", access="link", tag=TAG, write=False)
def coach_message_preview(ctx: Context, p: CoachMessageIn) -> CoachPreview:
    s = ctx.session
    coach = _coach(ctx, p)
    preview, people = outbox_messages.preview(s, _compose(s, coach, p), ctx.lang)
    return CoachPreview(
        people=[Recipient(name=x.name, about=x.about, email=bool(x.email), whatsapp=bool(x.whatsapp),
                          missing=x.missing) for x in people],
        email_count=preview.email_count, whatsapp_count=preview.whatsapp_count, unreachable=preview.unreachable,
        whatsapp_mode=preview.whatsapp_mode, warnings=preview.warnings, blocking=preview.blocking,
        left_today=_left(s, ctx.actor))


class ByHand(Out):
    name: str
    url: str  # https://wa.me/<number>?text=… (the coach's phone opens WhatsApp with it)


class CoachSent(Out):
    message_id: int
    emails: int  # going out in the background
    by_hand: list[ByHand]  # WhatsApp from the coach's own phone (club without its own WhatsApp number)
    whatsapp_text: str
    link_text: bool  # the links carry the text (false: too long, paste it)


@command("coach_message_send", "Send a message to the coach's own groups through the club's outbox (e-mail in the "
         "background; WhatsApp by the club's number, or as links to send from the coach's phone).",
         input=CoachMessageIn, output=CoachSent, method="POST", path="/public/coach/message/send", access="link",
         tag=TAG)
def coach_message_send(ctx: Context, p: CoachMessageIn) -> CoachSent:
    from ..models import MessageRecipient

    s = ctx.session
    coach = _coach(ctx, p)
    compose = _compose(s, coach, p)
    if _left(s, ctx.actor) <= 0:
        raise CommandError("att_message_limit", 429, MESSAGES_PER_DAY)
    preview, _people = outbox_messages.preview(s, compose, ctx.lang)
    if preview.blocking:
        raise CommandError("att_message_blocked", 409)
    m = outbox_messages.send(ctx, compose)
    text = outbox_messages.whatsapp_text(m.subject, m.body)
    fits = len(text) <= outbox_messages.LINK_TEXT_LIMIT
    rows = list(s.scalars(select(MessageRecipient).where(MessageRecipient.message_id == m.id)))
    by_hand = [ByHand(name=r.name, url=f"https://wa.me/{r.address}" + (f"?text={quote(text)}" if fits else ""))
               for r in rows if r.channel == "whatsapp" and r.status == "open"]
    return CoachSent(message_id=m.id, emails=sum(1 for r in rows if r.channel == "email"), by_hand=by_hand,
                     whatsapp_text=text, link_text=fits)


# --- statistics ------------------------------------------------------------------------------------------------------

class CoachStatsIn(CoachIn):
    year: int = Field(ge=2000, le=2100)


class CoachStats(Out):
    year: int
    hours: stats.Hours  # own sessions led
    groups: list[stats.GroupCount]


@command("coach_statistics", "The coach's own hours per month and the attendance per member of the groups led today, "
         "for a year.", input=CoachStatsIn, output=CoachStats, method="POST", path="/public/coach/statistics",
         access="link", tag=TAG, write=False, audit=True)
def coach_statistics(ctx: Context, p: CoachStatsIn) -> CoachStats:
    s = ctx.session
    coach = _coach(ctx, p)
    first = date(p.year, 1, 1)
    last = min(date(p.year, 12, 31), max(today(), first))
    return CoachStats(year=p.year, hours=stats.hours(s, [coach.member.id], p.year)[coach.member.id],
                      groups=stats.per_group(s, list(coach.groups), first, last, ctx.lang))

