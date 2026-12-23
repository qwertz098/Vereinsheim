"""The attendance part of the coach's link (app/coachlinks.py): for the groups the member leads today, the sessions
of the last days and the next week, entering attendance (today and `back_days` back), the address book, messages to
the own groups and statistics.

What a coach sees of people: names and roles. Phone and e-mail (also of guardians and emergency contacts) only of
members who agreed to the consent topic chosen in the settings (template "coach_contact"); never addresses, birth
dates or bank data. Messages go through the club's outbox like the board's, to today's members of the own groups and
their contacts, only by the ways each one agreed to (WhatsApp consent) and without information messages for whoever
opted out (decisions 2026-12-20, row "Übungsleiter senden …"); the coach sees names and who is not reached, not
the addresses (except the WhatsApp numbers the coach sends to by hand, which open WhatsApp on the coach's phone,
and only of members who agreed to the address book's consent topic, like the address book; the others are "not
reached"). Coaches send information; club duty only where the club allows it, helpers only where the club allows
it. At most `MESSAGES_PER_DAY` messages per coach in any 24 hours, whichever of their links sent them.
"""

import hashlib
import json
from datetime import UTC, date, datetime, timedelta
from typing import Annotated
from urllib.parse import quote

from pydantic import Field, StringConstraints
from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from .. import coachlinks, consents, richtext
from .. import messages as outbox_messages
from ..coachlinks import CoachIn
from ..commands import CommandError, Context, FileResult, command
from ..dates import today
from ..members import group_current
from ..models import Member, MemberContact, MemberGroup, Message, PersonalLink, SportGroup
from ..schemas import Line, Out
from . import consent, core, plan, stats
from .settings import contact_topic
from .settings import load as load_settings

TAG = "attendance"
AHEAD_DAYS = 7  # the coach sees the coming week too (to cancel a session ahead)
MESSAGES_PER_DAY = 10  # per coach in any 24 hours (all their links): a lost link cannot flood the members


def _now() -> datetime:
    return datetime.now(UTC)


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
    told: int  # members on that day's list who said ahead that they will not come


class CoachSessions(Out):
    items: list[CoachSession]


def _told(s: Session, x: core.SessionOut, told: dict[core.SessionKey, set[int]]) -> int:
    """How many on the session's own list will not come (somebody may have left the group since they told)."""
    ids = told.get(core.session_key(x))
    return len(ids & set(core.roster(s, x.group_id, x.day))) if ids else 0


@command("coach_sessions", "The sessions of the coach's groups from `back_days` ago to a week ahead, by day and "
         "time.", input=CoachIn, output=CoachSessions, method="POST", path="/public/coach/sessions", access="link",
         tag=TAG, write=False, audit=True)
def coach_sessions(ctx: Context, p: CoachIn) -> CoachSessions:
    s = ctx.session
    coach = _coach(ctx, p)
    back = load_settings(s).back_days
    t = today()
    names = {g.id: g.name for g in coachlinks.group_refs(s, coach.groups)}
    items = []
    first, last = t - timedelta(days=max(back, 1)), t + timedelta(days=AHEAD_DAYS)
    told = core.absences(s, list(coach.groups), first.isoformat(), last.isoformat())
    for x in core.sessions(s, list(coach.groups), first, last):
        day = date.fromisoformat(x.day)
        editable = plan.editable(day, t, back, plan.overnight(x.start_time, x.end_time))
        if day >= t - timedelta(days=back) or editable:  # yesterday only for a session past midnight
            items.append(CoachSession(**x.model_dump(), group_name=names[x.group_id], editable=editable,
                                      told=_told(s, x, told)))
    return CoachSessions(items=items)


class CoachSessionIn(CoachIn, core.SessionRef):
    pass


class CoachSessionDetail(core.SessionDetail):
    editable: bool
    consents_missing: list[int]  # member ids the coach can ask about consent texts (consent.py)


def _detail(s: Session, coach: coachlinks.Coach, d: core.SessionDetail, editable: bool) -> CoachSessionDetail:
    return CoachSessionDetail(**d.model_dump(), editable=editable,
                              consents_missing=consent.missing(s, coach, d.session.group_id, d.people))


def _visible(s: Session, day: date) -> bool:
    t = today()
    return t - timedelta(days=max(load_settings(s).back_days, 1)) <= day <= t + timedelta(days=AHEAD_DAYS)


@command("coach_session", "One session of the coach's groups with its list (names and roles, and "
         "who has a consent text to answer).",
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
    return _detail(s, coach, d, plan.editable(
        p.day, today(), load_settings(s).back_days, plan.overnight(found.out.start_time, found.out.end_time)))


class CoachSaveIn(CoachIn, core.SaveIn):
    pass


@command("coach_session_save", "Enter attendance of a session of the own groups (today and the allowed days back), "
         "cancel it (also up to a week ahead), or add a session that is not in the plan (if the club allows it; "
         "`client_key` required). Sending the same again changes nothing (the phone's queue of unsent entries).",
         input=CoachSaveIn, output=CoachSessionDetail, method="POST", path="/public/coach/session/save",
         access="link", tag=TAG)
def coach_session_save(ctx: Context, p: CoachSaveIn) -> CoachSessionDetail:
    s = ctx.session
    coach = _coach(ctx, p)
    _own_group(coach, p.group_id)
    cfg = load_settings(s)
    t = today()
    new = p.session_id is None and p.schedule_id is None
    if new and not p.client_key:  # the phone's key makes sending it again (the offline queue) add it once
        raise CommandError("att_key_required", 400)
    found = None if new else core.find(s, p)
    overnight = found is not None and plan.overnight(found.out.start_time, found.out.end_time)
    only_cancel = found is not None and p.cancelled is not None and not p.entries and p.note is None
    if not plan.editable(p.day, t, cfg.back_days, overnight):
        if p.day > t and not (only_cancel and p.day <= t + timedelta(days=AHEAD_DAYS)):
            raise CommandError("att_future", 400)  # ahead: only cancelling (and undoing it), the coming week
        if p.day <= t:
            raise CommandError("att_too_old", 403, cfg.back_days)
    if found is not None and p.cancelled is False and found.out.cancelled and found.out.board_cancelled:
        raise CommandError("att_board_cancelled", 403)
    rec = core.save(s, p, ctx.actor, may_add=cfg.coach_sessions, may_edit_times=False,
                    added_per_day=cfg.coach_sessions_per_day)
    ctx.audit_target = str(rec.id)
    d = core.detail(s, p.group_id, rec, None, ctx.lang)
    return _detail(s, coach, d, plan.editable(
        p.day, t, cfg.back_days, plan.overnight(rec.start_time, rec.end_time)))


# --- address book ----------------------------------------------------------------------------------------------------

BOOK_CONTACTS = ("guardian", "emergency")  # what a coach needs at training; "other" contacts stay with the board


class BookContact(Out):
    kind: str  # guardian | emergency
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
                          for c in sorted(m.contacts, key=lambda c: c.sort)
                          if c.kind in BOOK_CONTACTS and (c.phone or c.email)] if shared else []))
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
    left_today: int  # messages the coach may still send (24 hours)
    duty: bool  # the club lets coaches send club duty messages


def message_groups(s: Session, coach: coachlinks.Coach) -> list[int]:
    """The own groups the coach may send to: as coach; as helper only where the club allows helpers to."""
    helpers = load_settings(s).helper_messages
    return [gid for gid, role in coach.groups.items() if role == "coach" or helpers]


def _compose(s: Session, coach: coachlinks.Coach, p: CoachMessageIn) -> outbox_messages.Compose:
    for gid in p.group_ids:
        _own_group(coach, gid)
    from ..modules import enabled

    if not enabled(s).get("messages"):
        raise CommandError("module_off", 409, "messages")
    allowed = message_groups(s, coach)
    if any(gid not in allowed for gid in p.group_ids):
        raise CommandError("att_helper_messages", 403)
    if p.kind == "duty" and not load_settings(s).coach_duty:
        raise CommandError("att_no_duty", 403)
    return outbox_messages.Compose(
        audience=outbox_messages.Audience(kind="group", ids=sorted(set(p.group_ids)), contacts=p.contacts),
        route=p.route, kind=p.kind, subject=p.subject, body=p.body, reply_to=coach.member.email or "")


def _stamp(moment: datetime) -> str:
    return moment.replace(microsecond=0).isoformat()  # the form of models.utcnow, so the strings compare


def _left(s: Session, member_id: int) -> int:
    """Messages the coach may still send: `MESSAGES_PER_DAY` in the last 24 hours, counted over all the member's
    coach links (a renewed link starts no new count)."""
    actors = [coachlinks.links.actor(x) for x in s.scalars(select(PersonalLink).where(
        PersonalLink.kind == coachlinks.KIND, PersonalLink.member_id == member_id))]
    sent = s.scalar(select(func.count()).select_from(Message).where(
        Message.created_by.in_(actors), Message.created_at > _stamp(_now() - timedelta(hours=24)))) or 0
    return max(0, MESSAGES_PER_DAY - sent)


def _agreed_owners(s: Session) -> set[int]:
    """Members who agreed to the address book's consent topic (unset: nobody)."""
    topic = contact_topic(s)
    if topic is None:
        return set()
    ids = set(s.scalars(select(Member.id).where(Member.archived_on.is_(None))))
    return {mid for mid, state in consents.topic_consent(s, ids, topic).items() if state == "yes"}


def _owners(s: Session, keys: list[str]) -> list[int | None]:
    """The members behind recipients' keys ("m<id>" a member, "c<id>" a contact of a member)."""
    contact_ids = [int(k[1:]) for k in keys if k.startswith("c")]
    of = dict(s.execute(select(MemberContact.id, MemberContact.member_id).where(
        MemberContact.id.in_(contact_ids))).tuples().all()) if contact_ids else {}
    return [int(k[1:]) if k.startswith("m") else of.get(int(k[1:])) for k in keys]


@command("coach_message_preview", "Who a message to the coach's groups would reach (names, by which way, who not "
         "and why). Sends nothing.", input=CoachMessageIn, output=CoachPreview, method="POST",
         path="/public/coach/message/preview", access="link", tag=TAG, write=False)
def coach_message_preview(ctx: Context, p: CoachMessageIn) -> CoachPreview:
    s = ctx.session
    coach = _coach(ctx, p)
    preview, people = outbox_messages.preview(s, _compose(s, coach, p), ctx.lang)
    by_hand = preview.whatsapp_mode == "links"
    agreed = _agreed_owners(s) if by_hand else set()
    out = []
    for x in people:
        whatsapp = bool(x.whatsapp)
        missing = list(x.missing)
        if whatsapp and by_hand:
            owner = _owners(s, [f"m{x.member_id}" if x.member_id is not None else f"c{x.contact_id}"])[0]
            if owner not in agreed:  # the coach's phone would get the number: only with the address book's consent
                whatsapp = False
                missing.append("coach_contact")
        out.append(Recipient(name=x.name, about=x.about, email=bool(x.email), whatsapp=whatsapp, missing=missing))
    return CoachPreview(
        people=out, email_count=preview.email_count, whatsapp_count=sum(1 for r in out if r.whatsapp),
        unreachable=preview.unreachable, whatsapp_mode=preview.whatsapp_mode, warnings=preview.warnings,
        blocking=preview.blocking, left_today=_left(s, coach.member.id), duty=load_settings(s).coach_duty)


class CoachTextIn(CoachIn):
    text: Annotated[str, StringConstraints(max_length=5000)]


@command("coach_text_preview", "The text of a message as it will look in an e-mail (Markdown).", input=CoachTextIn,
         output=richtext.Html, method="POST", path="/public/coach/message/text", access="link", tag=TAG, write=False)
def coach_text_preview(ctx: Context, p: CoachTextIn) -> richtext.Html:
    _coach(ctx, p)
    return richtext.preview(p.text)


class ByHand(Out):
    name: str
    url: str  # https://wa.me/<number>?text=… (the coach's phone opens WhatsApp with it)


class CoachSent(Out):
    message_id: int
    emails: int  # going out in the background
    by_hand: list[ByHand]  # WhatsApp from the coach's own phone (club without its own WhatsApp number)
    not_reached: list[str]  # WhatsApp by hand, but no consent to show the number to coaches: not sent to them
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
    if _left(s, coach.member.id) <= 0:
        raise CommandError("att_message_limit", 429, MESSAGES_PER_DAY)
    preview, _people = outbox_messages.preview(s, compose, ctx.lang)
    if preview.blocking:
        raise CommandError("att_message_blocked", 409)
    m = outbox_messages.send(ctx, compose)
    text = outbox_messages.whatsapp_text(m.subject, m.body)
    fits = len(text) <= outbox_messages.LINK_TEXT_LIMIT
    rows = list(s.scalars(select(MessageRecipient).where(MessageRecipient.message_id == m.id)))
    agreed = _agreed_owners(s)
    by_hand: list[ByHand] = []
    not_reached: list[str] = []
    for r in rows:
        if r.channel != "whatsapp" or r.status != "open":
            continue
        keys = json.loads(r.people or "[]")
        if keys and all(owner in agreed for owner in _owners(s, keys)):
            by_hand.append(ByHand(name=r.name, url=f"https://wa.me/{r.address}"
                                  + (f"?text={quote(text)}" if fits else "")))
        else:  # the number would land on the coach's phone without consent: not sent, and the board sees why
            r.status, r.error, r.address = "skipped", "coach_contact", ""
            not_reached.append(r.name)
    return CoachSent(message_id=m.id, emails=sum(1 for r in rows if r.channel == "email"), by_hand=by_hand,
                     not_reached=not_reached, whatsapp_text=text, link_text=fits)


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
    day = today().isoformat()
    # each group since the coach leads it (current stint), and only who is on its list today (not archived)
    since: dict[int, date] = {}
    for gid, start in s.execute(select(MemberGroup.group_id, func.min(MemberGroup.since)).where(
            MemberGroup.member_id == coach.member.id, MemberGroup.group_id.in_(list(coach.groups)),
            MemberGroup.role.in_(coachlinks.COACH_ROLES), group_current(day)).group_by(MemberGroup.group_id)).all():
        since[gid] = date.fromisoformat(start)
    only = {gid: set(core.roster(s, gid, day)) for gid in coach.groups}
    return CoachStats(year=p.year, hours=stats.hours(s, [coach.member.id], p.year)[coach.member.id],
                      groups=stats.per_group(s, list(coach.groups), first, last, ctx.lang, since=since, only=only))

