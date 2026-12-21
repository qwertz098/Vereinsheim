"""Meetings of a body (right "assembly": the board; reading also "assembly.minutes"): day, time, place or online
link, the agenda with attachments, motions with their deadline, the invitation (e-mail through the outbox, letters to
print, the website's calendar) with a warning when it is late, opening and closing."""

import hashlib
import json
from datetime import date
from typing import Annotated, Literal

from pydantic import Field, StringConstraints, model_validator
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from .. import filestore, messages, modules, pdfs
from ..commands import CommandError, Context, FileResult, NotFound, command
from ..dates import shown, today
from ..i18n import message
from ..models import Member, MemberContact, Message, MessageRecipient, StoredFile, utcnow
from ..schemas import ById, In, Name, Ok, Out
from . import core, papers, rules
from .models import (
    AsmAttachment,
    AsmAttendee,
    AsmBody,
    AsmCandidate,
    AsmInvitation,
    AsmItem,
    AsmMeeting,
    AsmMotion,
    AsmOffice,
)

TAG = "assembly"
Time = Annotated[str, StringConstraints(pattern=r"^([01]\d|2[0-3]):[0-5]\d$")]
Text = Annotated[str, StringConstraints(max_length=20000)]
ItemKind = Literal["info", "resolution", "statute", "election"]
Majority = Literal["simple", "absolute", "two_thirds", "three_quarters"]
MAX_ATTACHMENTS = 30


# --- answers ---------------------------------------------------------------------------------------------------------

class AttachmentOut(Out):
    id: int
    item_id: int | None
    name: str
    media_type: str
    size: int


class CandidateOut(Out):
    id: int
    member_id: int | None
    name: str
    votes: int | None
    elected: bool
    accepted: bool


class ItemOut(Out):
    id: int
    pos: int
    number: int  # 1, 2, … in the order of the agenda
    title: str
    description: str
    kind: str
    majority: str
    abstentions_count: bool | None  # None: the body's rule
    counts_abstentions: bool  # what applies
    secret: bool
    office_id: int | None
    office_name: str
    seats: int
    motion_id: int | None
    yes: int | None
    no: int | None
    abstain: int | None
    invalid: int | None
    ballots: int | None
    present_votes: int | None
    outcome: str
    resolution: str
    notes: str
    rounds: list[dict]
    voted_at: str | None
    applied_at: str | None
    candidates: list[CandidateOut]
    attachments: list[AttachmentOut]


class MotionOut(Out):
    id: int
    member_id: int | None
    name: str
    title: str
    text: str
    received_on: str
    late: bool  # came in after the deadline
    status: str
    item_id: int | None  # the agenda item it is on


class MeetingRow(Out):
    id: int
    body_id: int
    body_name: str
    title: str
    kind: str
    day: str
    start_time: str | None
    place: str
    online_url: str
    status: str
    invited_on: str | None
    latest_invite_day: str | None
    late: bool  # not invited and the latest day has passed, or invited after it
    locked: bool


class Meetings(Out):
    items: list[MeetingRow]


class Signed(Out):
    by: str
    at: str | None
    typed: bool


class MeetingFull(MeetingRow):
    end_time: str | None
    invite_forms: list[str]
    invite_note: str
    motion_deadline: str | None
    body_forms: list[str]
    proxies: bool
    proxy_limit: int
    items: list[ItemOut]
    motions: list[MotionOut]
    attachments: list[AttachmentOut]  # those not tied to an item
    invitations: dict[str, int]  # email, post, guardian, printed
    calendar_id: int | None
    calendar_status: str
    post_id: int | None
    entitled_count: int
    present_votes: int
    quorum_needed: int
    quorum_met: bool
    chair_name: str
    taker_name: str
    minutes_intro: str
    minutes_end: str
    chair_signed: Signed | None
    taker_signed: Signed | None
    opened_at: str | None
    closed_at: str | None
    locked_at: str | None
    cancel_reason: str
    created_by: str


def _attachment_outs(s: Session, rows: list[AsmAttachment]) -> list[AttachmentOut]:
    files = {f.id: f for f in s.scalars(select(StoredFile).where(StoredFile.id.in_([a.file_id for a in rows])))}
    return [AttachmentOut(id=a.id, item_id=a.item_id, name=a.name, media_type=files[a.file_id].media_type,
                          size=files[a.file_id].size) for a in rows if a.file_id in files]


def counts_abstentions(item: AsmItem, b: AsmBody) -> bool:
    return b.abstentions_count if item.abstentions_count is None else item.abstentions_count


def items_of(s: Session, meeting_id: int) -> list[AsmItem]:
    return list(s.scalars(select(AsmItem).where(AsmItem.meeting_id == meeting_id).order_by(AsmItem.pos, AsmItem.id)))


def item_outs(s: Session, m: AsmMeeting, b: AsmBody) -> list[ItemOut]:
    items = items_of(s, m.id)
    ids = [i.id for i in items]
    cands: dict[int, list[AsmCandidate]] = {}
    for c in s.scalars(select(AsmCandidate).where(AsmCandidate.item_id.in_(ids)).order_by(AsmCandidate.sort,
                                                                                          AsmCandidate.id)):
        cands.setdefault(c.item_id, []).append(c)
    atts: dict[int, list[AsmAttachment]] = {}
    for a in s.scalars(select(AsmAttachment).where(AsmAttachment.item_id.in_(ids)).order_by(AsmAttachment.id)):
        atts.setdefault(a.item_id or 0, []).append(a)
    offices = dict(s.execute(select(AsmOffice.id, AsmOffice.name).where(
        AsmOffice.id.in_({i.office_id for i in items if i.office_id}))).all())
    return [ItemOut(id=i.id, pos=i.pos, number=n, title=i.title, description=i.description, kind=i.kind,
                    majority=i.majority, abstentions_count=i.abstentions_count,
                    counts_abstentions=counts_abstentions(i, b), secret=i.secret, office_id=i.office_id,
                    office_name=offices.get(i.office_id or 0, ""), seats=i.seats, motion_id=i.motion_id, yes=i.yes,
                    no=i.no, abstain=i.abstain, invalid=i.invalid, ballots=i.ballots, present_votes=i.present_votes,
                    outcome=i.outcome, resolution=i.resolution, notes=i.notes, rounds=json.loads(i.rounds or "[]"),
                    voted_at=i.voted_at, applied_at=i.applied_at,
                    candidates=[CandidateOut(id=c.id, member_id=c.member_id, name=c.name, votes=c.votes,
                                             elected=c.elected, accepted=c.accepted) for c in cands.get(i.id, [])],
                    attachments=_attachment_outs(s, atts.get(i.id, [])))
            for n, i in enumerate(items, start=1)]


def motion_outs(s: Session, m: AsmMeeting, b: AsmBody) -> list[MotionOut]:
    deadline = rules.motion_deadline(date.fromisoformat(m.day), b.motion_days)
    on_items = dict(s.execute(select(AsmItem.motion_id, AsmItem.id).where(
        AsmItem.meeting_id == m.id, AsmItem.motion_id.is_not(None))).all())
    rows = s.scalars(select(AsmMotion).where(AsmMotion.meeting_id == m.id).order_by(AsmMotion.received_on,
                                                                                    AsmMotion.id))
    return [MotionOut(id=x.id, member_id=x.member_id, name=x.name, title=x.title, text=x.text,
                      received_on=x.received_on, late=deadline is not None and x.received_on > deadline.isoformat(),
                      status=x.status, item_id=on_items.get(x.id)) for x in rows]


def _row(s: Session, m: AsmMeeting, b: AsmBody) -> dict:
    latest = core.latest_day(s, m, b, core.forms_of(m.invite_forms) or None)
    day = today().isoformat()
    late = latest is not None and m.status not in ("cancelled",) and (
        (m.invited_on is None and m.status == "planned" and day > latest.isoformat())
        or (m.invited_on is not None and m.invited_on > latest.isoformat()))
    return dict(id=m.id, body_id=b.id, body_name=b.name, title=m.title, kind=m.kind, day=m.day,
                start_time=m.start_time, place=m.place, online_url=m.online_url, status=m.status,
                invited_on=m.invited_on, latest_invite_day=latest.isoformat() if latest else None, late=late,
                locked=m.locked_at is not None)


def _signed(by: str, at: str | None, raw: str | None) -> Signed | None:
    if raw is None:
        return None
    return Signed(by=by, at=at, typed=bool(json.loads(raw).get("typed")))


def full(s: Session, m: AsmMeeting) -> MeetingFull:
    b = core.body_for(s, m.body_id)
    loose = list(s.scalars(select(AsmAttachment).where(AsmAttachment.meeting_id == m.id,
                                                       AsmAttachment.item_id.is_(None)).order_by(AsmAttachment.id)))
    inv = {"email": 0, "post": 0, "guardian": 0, "printed": 0}
    for channel, guardian, printed in s.execute(select(AsmInvitation.channel, AsmInvitation.guardian,
                                                       AsmInvitation.printed_at).where(
            AsmInvitation.meeting_id == m.id)):
        inv[channel] += 1
        inv["guardian"] += 1 if guardian else 0
        inv["printed"] += 1 if printed else 0
    cal_status = ""
    if m.hp_event_id and modules.enabled(s).get("homepage"):
        from ..homepage.models import HpEvent

        e = s.get(HpEvent, m.hp_event_id)
        cal_status = e.status if e else ""
    present = core.present_votes(s, m.id)
    entitled = m.entitled_count
    needed = rules.quorum_needed(b.quorum_kind, b.quorum_value, entitled)
    deadline = rules.motion_deadline(date.fromisoformat(m.day), b.motion_days)
    return MeetingFull(**_row(s, m, b), end_time=m.end_time, invite_forms=core.forms_of(m.invite_forms),
                       invite_note=m.invite_note, motion_deadline=deadline.isoformat() if deadline else None,
                       body_forms=core.forms_of(b.invite_forms), proxies=b.proxies, proxy_limit=b.proxy_limit,
                       items=item_outs(s, m, b), motions=motion_outs(s, m, b),
                       attachments=_attachment_outs(s, loose), invitations=inv, calendar_id=m.hp_event_id,
                       calendar_status=cal_status, post_id=m.hp_post_id, entitled_count=entitled,
                       present_votes=present, quorum_needed=needed, quorum_met=present >= needed,
                       chair_name=m.chair_name, taker_name=m.taker_name, minutes_intro=m.minutes_intro,
                       minutes_end=m.minutes_end,
                       chair_signed=_signed(m.chair_signed_by, m.chair_signed_at, m.chair_signature),
                       taker_signed=_signed(m.taker_signed_by, m.taker_signed_at, m.taker_signature),
                       opened_at=m.opened_at, closed_at=m.closed_at, locked_at=m.locked_at,
                       cancel_reason=m.cancel_reason, created_by=m.created_by)


# --- meetings --------------------------------------------------------------------------------------------------------

class MeetingsQuery(In):
    body_id: int | None = None
    past: bool | None = None  # true: before today, false: today and later, left out: all


@command("assembly_meetings", "Meetings of all bodies (or one), the latest first, with the latest day to invite and "
         "whether the invitation is late.", input=MeetingsQuery, output=Meetings, method="GET",
         path="/assembly/meetings", tag=TAG)
def assembly_meetings(ctx: Context, p: MeetingsQuery) -> Meetings:
    s = core.require(ctx)
    query = select(AsmMeeting)
    if p.body_id is not None:
        query = query.where(AsmMeeting.body_id == p.body_id)
    if p.past is not None:
        day = today().isoformat()
        query = query.where(AsmMeeting.day < day if p.past else AsmMeeting.day >= day)
    rows = list(s.scalars(query.order_by(AsmMeeting.day.desc(), AsmMeeting.id.desc()).limit(500)))
    bodies = {b.id: b for b in s.scalars(select(AsmBody).where(AsmBody.id.in_({m.body_id for m in rows})))}
    return Meetings(items=[MeetingRow(**_row(s, m, bodies[m.body_id])) for m in rows])


@command("assembly_meeting", "One meeting with its agenda, motions, attachments, invitations, check-in, votes and "
         "minutes.", input=ById, output=MeetingFull, method="GET", path="/assembly/meetings/{id}", tag=TAG)
def assembly_meeting(ctx: Context, p: ById) -> MeetingFull:
    s = core.require(ctx)
    return full(s, core.meeting_for(s, p.id))


class MeetingIn(In):
    id: int | None = None
    body_id: int
    title: Name
    kind: Literal["ordinary", "extraordinary"] = "ordinary"
    day: date
    start_time: Time | None = None
    end_time: Time | None = None
    place: Annotated[str, StringConstraints(max_length=200)] = ""
    online_url: Annotated[str, StringConstraints(max_length=500, pattern=r"^$|^https://\S+$")] = ""
    invite_note: Annotated[str, StringConstraints(max_length=5000)] = ""
    reinvite: bool = False  # moving an invited meeting: the invitation is made again

    @model_validator(mode="after")
    def _check(self) -> "MeetingIn":
        if self.start_time is None:
            self.end_time = None
        elif self.end_time is not None and self.end_time < self.start_time:
            raise CommandError("asm_bad_times", 400)
        return self


@command("assembly_meeting_save", "Add or change a meeting: body, title, ordinary or extraordinary, day, times, place "
         "and/or online link, a note for the invitation. With the website on, the body's meetings get a draft date "
         "in its calendar. Moving an invited meeting (day, time, place, link) needs reinvite: the invitation is made "
         "again.", input=MeetingIn, output=MeetingFull, method="POST", path="/assembly/meetings", tag=TAG)
def assembly_meeting_save(ctx: Context, p: MeetingIn) -> MeetingFull:
    s = core.require(ctx)
    b = core.body_for(s, p.body_id)
    m = core.meeting_for(s, p.id) if p.id is not None else AsmMeeting(created_by=ctx.actor)
    if p.id is not None:
        core.check_changeable(m)
        moved = (m.day, m.start_time, m.place, m.online_url, m.body_id) != (
            p.day.isoformat(), p.start_time, p.place, p.online_url, p.body_id)
        if moved and m.status in ("open", "closed"):
            raise CommandError("asm_meeting_held", 409)
        if moved and m.status == "invited":
            if not p.reinvite:
                raise CommandError("asm_invited_fixed", 409)
            m.status, m.invited_on = "planned", None
            s.execute(delete(AsmInvitation).where(AsmInvitation.meeting_id == m.id))
    m.body_id, m.title, m.kind, m.day = b.id, p.title, p.kind, p.day.isoformat()
    m.start_time, m.end_time, m.place, m.online_url, m.invite_note = (p.start_time, p.end_time, p.place,
                                                                      p.online_url, p.invite_note)
    if p.id is None:
        s.add(m)
    s.flush()
    core.sync_calendar(s, m, b, ctx.actor)
    s.flush()
    return full(s, m)


def _drop_files(s: Session, meeting_id: int) -> None:
    for a in list(s.scalars(select(AsmAttachment).where(AsmAttachment.meeting_id == meeting_id))):
        f = s.get(StoredFile, a.file_id)
        s.delete(a)
        s.flush()
        if f is not None:
            filestore.delete(s, f)


def _drop_draft_date(s: Session, m: AsmMeeting) -> None:
    if not m.hp_event_id:
        return
    from ..homepage import content
    from ..homepage.models import HpEvent

    e = s.get(HpEvent, m.hp_event_id)
    m.hp_event_id = None
    if e is not None and e.status == "draft":
        s.flush()
        content.delete_event(s, e)


@command("assembly_meeting_delete", "Delete a meeting that was neither invited to nor held (with its agenda, "
         "attachments and its draft date on the website); an invited one is cancelled instead.", input=ById,
         output=Ok, method="DELETE", path="/assembly/meetings/{id}", tag=TAG)
def assembly_meeting_delete(ctx: Context, p: ById) -> Ok:
    s = core.require(ctx)
    m = core.meeting_for(s, p.id)
    if m.status not in ("planned", "cancelled") or m.locked_at is not None or s.scalar(
            select(AsmInvitation.id).where(AsmInvitation.meeting_id == m.id).limit(1)) is not None:
        raise CommandError("asm_meeting_kept", 409)
    if s.scalar(select(func.count()).select_from(AsmAttendee).where(AsmAttendee.meeting_id == m.id)):
        raise CommandError("asm_meeting_kept", 409)
    from .models import AsmTerm

    if s.scalar(select(AsmTerm.id).where(AsmTerm.meeting_id == m.id).limit(1)) is not None:
        raise CommandError("asm_meeting_kept", 409)
    _drop_files(s, m.id)
    _drop_draft_date(s, m)
    s.delete(m)
    return Ok()


class CancelIn(In):
    id: int
    reason: Annotated[str, StringConstraints(min_length=1, max_length=500)]


@command("assembly_meeting_cancel", "Cancel a meeting not yet held, with a reason (its draft date on the website "
         "goes; a published one stays for the editors to change). Invitations queued and not yet sent do not go out.",
         input=CancelIn, output=MeetingFull, method="POST", path="/assembly/meetings/{id}/cancel", tag=TAG)
def assembly_meeting_cancel(ctx: Context, p: CancelIn) -> MeetingFull:
    s = core.require(ctx)
    m = core.meeting_for(s, p.id)
    core.check_changeable(m)
    if m.status not in ("planned", "invited"):
        raise CommandError("asm_meeting_held", 409)
    m.status, m.cancel_reason = "cancelled", p.reason
    _drop_draft_date(s, m)
    s.flush()
    return full(s, m)


@command("assembly_meeting_open", "Open the meeting (the check-in starts; those entitled on its day are counted for "
         "the quorum), or open a closed one again before the minutes are signed.", input=ById, output=MeetingFull,
         method="POST", path="/assembly/meetings/{id}/open", tag=TAG, right="assembly.minutes")
def assembly_meeting_open(ctx: Context, p: ById) -> MeetingFull:
    s = core.require(ctx)
    m = core.meeting_for(s, p.id)
    core.check_changeable(m)
    if m.status in ("planned", "invited"):
        b = core.body_for(s, m.body_id)
        m.entitled_count = len(core.circle(s, b, m.day).voters)
        m.opened_at = utcnow()
    elif m.status != "closed":
        raise CommandError("asm_not_open", 409)
    m.status, m.closed_at = "open", None
    s.flush()
    return full(s, m)


@command("assembly_meeting_close", "Close the meeting (the check-in ends; the minutes can still be written until "
         "they are signed).", input=ById, output=MeetingFull, method="POST", path="/assembly/meetings/{id}/close",
         tag=TAG, right="assembly.minutes")
def assembly_meeting_close(ctx: Context, p: ById) -> MeetingFull:
    s = core.require(ctx)
    m = core.meeting_for(s, p.id)
    core.check_changeable(m)
    if m.status != "open":
        raise CommandError("asm_not_open", 409)
    m.status, m.closed_at = "closed", utcnow()
    s.flush()
    return full(s, m)


# --- agenda ----------------------------------------------------------------------------------------------------------

class ItemIn(In):
    id: int | None = None
    meeting_id: int
    title: Name
    description: Text = ""
    kind: ItemKind = "info"
    majority: Majority = "simple"
    abstentions_count: bool | None = None
    secret: bool = False
    office_id: int | None = None
    seats: int = Field(default=1, ge=1, le=50)
    motion_id: int | None = None
    pos: int | None = Field(default=None, ge=0, le=1000)  # left out: at the end (new) or where it is


def _renumber(s: Session, meeting_id: int) -> None:
    for n, i in enumerate(items_of(s, meeting_id)):
        i.pos = n * 10


@command("assembly_item_save", "Add or change an item of the agenda: title, text, kind (information, resolution, "
         "change of the statutes, election), the majority it needs, whether abstentions count (left out: the body's "
         "rule), secret ballot; for an election the office and the seats; the motion it deals with.", input=ItemIn,
         output=MeetingFull, method="POST", path="/assembly/items", tag=TAG)
def assembly_item_save(ctx: Context, p: ItemIn) -> MeetingFull:
    s = core.require(ctx)
    m = core.meeting_for(s, p.meeting_id)
    core.check_changeable(m)
    item = s.get(AsmItem, p.id) if p.id is not None else AsmItem(meeting_id=m.id)
    if item is None or item.meeting_id != m.id:
        raise NotFound()
    if p.kind == "election":
        office = s.get(AsmOffice, p.office_id) if p.office_id is not None else None
        if office is None:
            raise CommandError("asm_election_office", 400)
        if p.seats > office.seats:
            raise CommandError("asm_too_many_seats", 400, office.seats)
    elif p.office_id is not None:
        raise CommandError("asm_office_only_election", 400)
    if p.motion_id is not None:
        motion = s.get(AsmMotion, p.motion_id)
        if motion is None or motion.meeting_id != m.id:
            raise CommandError("asm_unknown_motion", 400)
    if item.id is not None and item.voted_at is not None and (item.kind, item.office_id, item.seats) != (
            p.kind, p.office_id, p.seats):
        raise CommandError("asm_item_voted", 409)
    item.title, item.description, item.kind, item.majority = p.title, p.description, p.kind, p.majority
    item.abstentions_count, item.secret, item.office_id = p.abstentions_count, p.secret, p.office_id
    item.seats, item.motion_id = p.seats, p.motion_id
    if p.pos is not None:
        item.pos = p.pos * 10 - 5
    elif item.id is None:
        item.pos = (s.scalar(select(func.max(AsmItem.pos)).where(AsmItem.meeting_id == m.id)) or 0) + 10
    if item.id is None:
        s.add(item)
    s.flush()
    _renumber(s, m.id)
    s.flush()
    return full(s, m)


@command("assembly_item_delete", "Remove an item of the agenda (its attachments stay with the meeting).", input=ById,
         output=MeetingFull, method="DELETE", path="/assembly/items/{id}", tag=TAG)
def assembly_item_delete(ctx: Context, p: ById) -> MeetingFull:
    s = core.require(ctx)
    item, m = core.item_for(s, p.id)
    core.check_changeable(m)
    if item.applied_at is not None:
        raise CommandError("asm_item_voted", 409)
    s.delete(item)
    s.flush()
    _renumber(s, m.id)
    return full(s, m)


# --- attachments -----------------------------------------------------------------------------------------------------

class AttachmentIn(In):
    meeting_id: int
    item_id: int | None = None
    file: Annotated[str, StringConstraints(max_length=14_000_000)]  # a data URL: PDF or picture
    name: Annotated[str, StringConstraints(max_length=200)] = ""


@command("assembly_attachment_add", "Attach a file to the meeting or an item of its agenda (PDF as it is, a picture "
         "made anew without metadata; at most 10 MB; stored encrypted). Attachments go with the e-mail invitation.",
         input=AttachmentIn, output=MeetingFull, method="POST", path="/assembly/attachments", tag=TAG)
def assembly_attachment_add(ctx: Context, p: AttachmentIn) -> MeetingFull:
    s = core.require(ctx)
    m = core.meeting_for(s, p.meeting_id)
    core.check_changeable(m)
    if p.item_id is not None:
        item = s.get(AsmItem, p.item_id)
        if item is None or item.meeting_id != m.id:
            raise NotFound()
    if (s.scalar(select(func.count()).select_from(AsmAttachment).where(AsmAttachment.meeting_id == m.id)) or 0) \
            >= MAX_ATTACHMENTS:
        raise CommandError("asm_too_many_files", 409, MAX_ATTACHMENTS)
    from ..pettycash.core import parse_receipt

    try:
        paper = parse_receipt(p.file, p.name or "attachment")
    except CommandError as exc:
        raise CommandError("asm_bad_file", 400) from exc
    stored = filestore.store().save(s, paper.name, paper.media_type, paper.data, True, f"asm_meeting:{m.id}")
    s.add(AsmAttachment(meeting_id=m.id, item_id=p.item_id, file_id=stored.id, name=paper.name))
    s.flush()
    return full(s, m)


@command("assembly_attachment_delete", "Remove an attachment (and its file).", input=ById, output=MeetingFull,
         method="DELETE", path="/assembly/attachments/{id}", tag=TAG)
def assembly_attachment_delete(ctx: Context, p: ById) -> MeetingFull:
    s = core.require(ctx)
    a = s.get(AsmAttachment, p.id)
    if a is None:
        raise NotFound()
    m = core.meeting_for(s, a.meeting_id)
    core.check_changeable(m)
    f = s.get(StoredFile, a.file_id)
    s.delete(a)
    s.flush()
    if f is not None:
        filestore.delete(s, f)
    return full(s, m)


@command("assembly_attachment_file", "An attachment's file.", input=ById, output=None, method="GET",
         path="/assembly/attachments/{id}/file", tag=TAG)
def assembly_attachment_file(ctx: Context, p: ById) -> FileResult:
    s = core.require(ctx)
    a = s.get(AsmAttachment, p.id)
    f = s.get(StoredFile, a.file_id) if a else None
    if a is None or f is None:
        raise NotFound()
    return FileResult(filestore.read(f), f.media_type, f.sha256, filename=a.name)


# --- motions ---------------------------------------------------------------------------------------------------------

class MotionIn(In):
    id: int | None = None
    meeting_id: int
    member_id: int | None = None  # who made it, if a member
    name: Annotated[str, StringConstraints(max_length=200)] = ""  # else who made it (a department, the board)
    title: Name
    text: Text = ""
    received_on: date
    status: Literal["received", "admitted", "rejected", "withdrawn"] = "received"


@command("assembly_motion_save", "Record or change a motion with the day it came in (one after the deadline is "
         "marked late; the meeting decides whether to admit it).", input=MotionIn, output=MeetingFull,
         method="POST", path="/assembly/motions", tag=TAG)
def assembly_motion_save(ctx: Context, p: MotionIn) -> MeetingFull:
    s = core.require(ctx)
    m = core.meeting_for(s, p.meeting_id)
    core.check_changeable(m)
    x = s.get(AsmMotion, p.id) if p.id is not None else AsmMotion(meeting_id=m.id, created_at=utcnow())
    if x is None or x.meeting_id != m.id:
        raise NotFound()
    name = p.name
    if p.member_id is not None and p.member_id != x.member_id:
        member = s.get(Member, p.member_id)
        if member is None:
            raise CommandError("unknown_member", 400, p.member_id)
        name = name or core.name_of(member)
    elif p.member_id is not None:
        name = name or x.name
    if not name:
        raise CommandError("asm_motion_from", 400)
    if p.received_on > today():
        raise CommandError("asm_future", 400)
    x.member_id, x.name, x.title, x.text = p.member_id, name, p.title, p.text
    x.received_on, x.status = p.received_on.isoformat(), p.status
    if p.id is None:
        s.add(x)
    s.flush()
    return full(s, m)


@command("assembly_motion_delete", "Remove a motion recorded by mistake.", input=ById, output=MeetingFull,
         method="DELETE", path="/assembly/motions/{id}", tag=TAG)
def assembly_motion_delete(ctx: Context, p: ById) -> MeetingFull:
    s = core.require(ctx)
    x = s.get(AsmMotion, p.id)
    if x is None:
        raise NotFound()
    m = core.meeting_for(s, x.meeting_id)
    core.check_changeable(m)
    s.delete(x)
    s.flush()
    return full(s, m)


# --- invitations -----------------------------------------------------------------------------------------------------

class InvitePreview(Out):
    forms: list[str]  # the body's
    deadlines: dict[str, str]  # latest day per form
    latest: str | None
    today: str
    late: bool
    voters: int  # entitled to vote
    through_guardian: int  # of them minors voting through a guardian
    copies: int  # members whose guardians get a copy (no vote)
    emails: int  # invitations that go by e-mail
    letters: int  # by post (no e-mail address, or post chosen)
    without: int  # reached neither way (no e-mail, post not chosen)
    no_birth_date: int
    excluded: dict[str, int]
    invited: int  # invitations made so far
    email_ready: bool  # module "Messages" on with a mail server
    website_ready: bool  # module "Website" on
    may_send: bool  # the account may send messages


class Planned:
    """One invitation to make."""

    def __init__(self, member_id: int, contact_id: int | None, name: str, email: str, lang: str, guardian: bool,
                 about: str):
        self.member_id, self.contact_id, self.name, self.email = member_id, contact_id, name, email
        self.lang, self.guardian, self.about = lang, guardian, about


def plan(s: Session, m: AsmMeeting, b: AsmBody, forms: list[str], lang: str) -> tuple[list[Planned], list[Planned],
                                                                                       int, core.Circle]:
    """Who gets which invitation: members who vote themselves (their own e-mail), guardians of minors voting through
    them or receiving a copy (the guardian contacts' e-mail; a guardian without one gets a letter at the minor's
    address). Returns (e-mails, letters, reached neither way, the circle)."""
    from ..i18n import LANGUAGES

    c = core.circle(s, b, m.day)
    members = {x.id: x for x in s.scalars(select(Member).where(Member.id.in_(
        [v.member_id for v in c.voters + c.copies])))}
    mail, post, none = [], [], 0
    by_email = "email" in forms
    by_post = "post" in forms

    def add(planned: Planned) -> None:
        nonlocal none
        if by_email and planned.email:
            mail.append(planned)
        elif by_post:
            post.append(planned)
        else:
            none += 1

    for v in c.voters + c.copies:
        x = members[v.member_id]
        lang_x = x.language if x.language in LANGUAGES else lang
        if v.right == "vote":
            add(Planned(x.id, None, v.name, x.email.strip(), lang_x, False, ""))
        if v.right in ("guardian", "invited"):
            if not v.guardians:
                if v.right == "guardian":  # nobody to vote for the minor: the minor's own address
                    add(Planned(x.id, None, v.name, x.email.strip(), lang_x, False, ""))
                continue
            for g in v.guardians:
                add(Planned(x.id, g.contact_id, g.name, g.email, lang_x, True, v.name))
    return mail, post, none, c


@command("assembly_invite_preview", "Before inviting: the latest day per form, whether it is late, how many are "
         "entitled (minors through guardians), how many get an e-mail or a letter, and who is reached neither way.",
         input=ById, output=InvitePreview, method="GET", path="/assembly/meetings/{id}/invite", tag=TAG)
def assembly_invite_preview(ctx: Context, p: ById) -> InvitePreview:
    s = core.require(ctx)
    m = core.meeting_for(s, p.id)
    b = core.body_for(s, m.body_id)
    forms = core.forms_of(b.invite_forms)
    mail, post, none, c = plan(s, m, b, forms, ctx.lang)
    found = core.deadlines(s, m, b, forms)
    latest = min(found.values()) if found else None
    cfg = messages.sending_settings(s)
    invited = s.scalar(select(func.count()).select_from(AsmInvitation).where(AsmInvitation.meeting_id == m.id)) or 0
    return InvitePreview(forms=forms, deadlines={k: v.isoformat() for k, v in found.items()},
                         latest=latest.isoformat() if latest else None, today=today().isoformat(),
                         late=latest is not None and today() > latest, voters=len(c.voters),
                         through_guardian=sum(1 for v in c.voters if v.right == "guardian"), copies=len(c.copies),
                         emails=len(mail), letters=len(post), without=none, no_birth_date=c.no_birth_date,
                         excluded=c.excluded, invited=invited,
                         email_ready=bool(modules.enabled(s).get("messages")) and messages.email_ready(cfg),
                         website_ready=bool(modules.enabled(s).get("homepage")),
                         may_send=ctx.rights is None or "messages" in ctx.rights)


class InviteIn(In):
    id: int
    late_ok: bool = False  # invite although the latest day has passed (the meeting may be contestable)
    again: bool = False  # invite those not invited yet (members who joined since, new guardians)


class InviteOut(Out):
    meeting: MeetingFull
    emails: int
    letters: int
    without: int
    late: bool


@command("assembly_invite", "Invite to the meeting in the body's forms: e-mails through the outbox (kind \"duty\": "
         "also to those who opted out of information; each their own text with the agenda and the invitation as PDF), "
         "letters to print for the others, the date on the website. Refused after the latest day unless late_ok. "
         "Needs the right to send messages for e-mails.", input=InviteIn, output=InviteOut, method="POST",
         path="/assembly/meetings/{id}/invite", tag=TAG)
def assembly_invite(ctx: Context, p: InviteIn) -> InviteOut:
    s = core.require(ctx)
    m = core.meeting_for(s, p.id)
    core.check_changeable(m)
    if m.status not in ("planned", "invited"):
        raise CommandError("asm_meeting_held", 409)
    if m.status == "invited" and not p.again:
        raise CommandError("asm_invited_already", 409)
    b = core.body_for(s, m.body_id)
    forms = core.forms_of(b.invite_forms)
    if not forms:
        raise CommandError("asm_no_forms", 409)
    found = core.deadlines(s, m, b, forms)
    latest = min(found.values())
    late = today() > latest
    if late and not p.late_ok:
        raise CommandError("asm_late", 409, latest.isoformat())
    if date.fromisoformat(m.day) < today():
        raise CommandError("asm_meeting_past", 409)
    mail, post, none, _ = plan(s, m, b, forms, ctx.lang)
    done = {(i.member_id, i.contact_id) for i in s.scalars(select(AsmInvitation).where(
        AsmInvitation.meeting_id == m.id))}
    mail = [x for x in mail if (x.member_id, x.contact_id) not in done]
    post = [x for x in post if (x.member_id, x.contact_id) not in done]
    if mail:
        if ctx.rights is not None and "messages" not in ctx.rights:
            raise CommandError("forbidden", 403)
        cfg = messages.sending_settings(s)
        if not modules.enabled(s).get("messages") or not messages.email_ready(cfg):
            if "post" not in forms:
                raise CommandError("asm_need_messages", 409)
            post, mail = post + mail, []  # no mail server: everybody gets a letter
    if not mail and not post and "website" not in forms:
        raise CommandError("asm_nobody", 409)
    day = today().isoformat()
    look_name = papers.club_name(s)
    if mail:
        cfg = messages.sending_settings(s)
        msg = Message(created_by=ctx.actor, audience_kind="members",
                               audience_names=json.dumps([x.name for x in mail][:500], ensure_ascii=False),
                               channels="email", subject=papers.subject(m, ctx.lang, look_name),
                               body=message("asm_mail_log", ctx.lang, m.title, shown(m.day, ctx.lang)),
                               reply_to=cfg.reply_to, lang=ctx.lang, kind="duty", route="email")
        s.add(msg)
        s.flush()
        for x in mail:
            inv = AsmInvitation(meeting_id=m.id, member_id=x.member_id, contact_id=x.contact_id, name=x.name,
                                channel="email", guardian=x.guardian, message_id=msg.id, made_on=day)
            s.add(inv)
            s.flush()
            key = f"c{x.contact_id}" if x.contact_id else f"m{x.member_id}"
            s.add(MessageRecipient(message_id=msg.id, member_id=x.member_id, contact_id=x.contact_id, name=x.name,
                                   channel="email", address=x.email, lang=x.lang, status="pending",
                                   people=json.dumps([key]), about=x.about if x.guardian else x.name,
                                   as_member=not x.guardian, mail_ref=f"assembly:{inv.id}"))
        s.flush()
        messages.start_job(ctx, msg)
    for x in post:
        s.add(AsmInvitation(meeting_id=m.id, member_id=x.member_id, contact_id=x.contact_id, name=x.name,
                            channel="post", guardian=x.guardian, made_on=day))
    if "website" in forms:
        core.sync_calendar(s, m, b, ctx.actor)
    m.invite_forms = json.dumps(forms)
    if m.invited_on is None:
        m.invited_on = day
    m.status = "invited"
    s.flush()
    return InviteOut(meeting=full(s, m), emails=len(mail), letters=len(post), without=none, late=late)


class InvitationOut(Out):
    id: int
    member_id: int | None
    name: str
    channel: str
    guardian: bool
    made_on: str
    printed_at: str | None
    status: str  # e-mail: pending, sent, failed, skipped …; letter: to_print or printed


class Invitations(Out):
    items: list[InvitationOut]


@command("assembly_invitations", "Who was invited how and whether the e-mail went out or the letter was printed.",
         input=ById, output=Invitations, method="GET", path="/assembly/meetings/{id}/invitations", tag=TAG)
def assembly_invitations(ctx: Context, p: ById) -> Invitations:
    s = core.require(ctx)
    m = core.meeting_for(s, p.id)
    rows = list(s.scalars(select(AsmInvitation).where(AsmInvitation.meeting_id == m.id).order_by(
        AsmInvitation.name.collate("vh_fold"), AsmInvitation.id)))
    states = dict(s.execute(select(MessageRecipient.mail_ref, MessageRecipient.status).where(
        MessageRecipient.mail_ref.in_([f"assembly:{i.id}" for i in rows if i.channel == "email"]))).all())
    return Invitations(items=[InvitationOut(
        id=i.id, member_id=i.member_id, name=i.name, channel=i.channel, guardian=i.guardian, made_on=i.made_on,
        printed_at=i.printed_at, status=states.get(f"assembly:{i.id}", "pending") if i.channel == "email" else (
            "printed" if i.printed_at else "to_print")) for i in rows])


@command("assembly_letters", "The invitations by post as one PDF to print (a letter per person with the address, the "
         "agenda and the motions' deadline); marks them printed.", input=ById, output=None, method="GET",
         path="/assembly/meetings/{id}/letters", tag=TAG, write=True, audit=True, right="assembly")
def assembly_letters(ctx: Context, p: ById) -> FileResult:
    s = core.require(ctx)
    m = core.meeting_for(s, p.id)
    rows = list(s.scalars(select(AsmInvitation).where(AsmInvitation.meeting_id == m.id,
                                                      AsmInvitation.channel == "post").order_by(
        AsmInvitation.name.collate("vh_fold"), AsmInvitation.id)))
    if not rows:
        raise CommandError("asm_no_letters", 409)
    docs = []
    stamp = utcnow()
    for inv in rows:
        member = s.get(Member, inv.member_id) if inv.member_id else None
        contact = s.get(MemberContact, inv.contact_id) if inv.contact_id else None
        docs.append(papers.invitation(s, m, inv, member, contact, ctx.lang))
        inv.printed_at = inv.printed_at or stamp
    data = pdfs.render_all(docs).data
    name = f"{message('asm_file_letters', ctx.lang)}-{m.day}.pdf"
    return FileResult(data, "application/pdf", hashlib.sha256(data).hexdigest(), filename=name)


# --- the e-mail of an invitation (messages.MAIL_BUILDERS) ------------------------------------------------------------

def mail(s: Session, invitation_id: int, lang: str, name: str) -> tuple[str, str, list[tuple[str, str, bytes]]]:
    inv = s.get(AsmInvitation, invitation_id)
    if inv is None:
        raise NotFound()
    m = core.meeting_for(s, inv.meeting_id)
    member = s.get(Member, inv.member_id) if inv.member_id else None
    contact = s.get(MemberContact, inv.contact_id) if inv.contact_id else None
    body = papers.mail_text(s, m, inv, lang, name)
    files: list[tuple[str, str, bytes]] = [
        (f"{message('asm_file_invitation', lang)}-{m.day}.pdf", "application/pdf",
         pdfs.render(papers.invitation(s, m, inv, member, contact, lang)).data)]
    total = 0
    for a in s.scalars(select(AsmAttachment).where(AsmAttachment.meeting_id == m.id).order_by(AsmAttachment.id)):
        f = s.get(StoredFile, a.file_id)
        if f is None or total + f.size > papers.MAIL_FILES_LIMIT:
            continue
        total += f.size
        files.append((a.name, f.media_type, filestore.read(f)))
    return papers.subject(m, lang, papers.club_name(s)), body, files


def withdrawn(s: Session, invitation_id: int) -> str:
    inv = s.get(AsmInvitation, invitation_id)
    m = s.get(AsmMeeting, inv.meeting_id) if inv else None
    if m is None:
        return "asm_withdrawn"
    return "asm_withdrawn" if m.status == "cancelled" else ""


messages.MAIL_BUILDERS["assembly"] = (mail, withdrawn)
