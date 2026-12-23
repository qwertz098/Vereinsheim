"""The minutes (right "assembly.minutes": the board and the secretary; sending and the website are the board's): the
text per agenda item beside the attendance and the results the app inserts, the signatures of the chair and the
minute taker (drawn or typed), the final PDF stored once both signed (the meeting is locked then), sending it through
the outbox and a summary for the website (a draft for its editors)."""

import hashlib
import json
from typing import Annotated, Literal

from pydantic import Field, StringConstraints
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import db, documents, filestore, messages, modules, pdfs, releases, roles
from ..commands import CommandError, Context, FileResult, NotFound, command
from ..dates import local, shown, today
from ..i18n import message
from ..models import StoredFile, utcnow
from ..schemas import ById, In, Out
from . import core, papers
from .meetings import MeetingFull, Planned, full, members_of, outbox_message, people_for, plan, recipient
from .models import AsmAttendee, AsmItem, AsmMeeting

TAG = "assembly"
RIGHT = "assembly.minutes"
Text = Annotated[str, StringConstraints(max_length=20000)]
Who = Annotated[str, StringConstraints(max_length=200)]


class ItemNotes(In):
    id: int
    notes: Text | None = None
    resolution: Text | None = None


class MinutesIn(In):
    id: int  # the meeting
    chair_name: Who | None = None
    taker_name: Who | None = None
    intro: Text | None = None
    end: Text | None = None
    items: list[ItemNotes] = Field(default_factory=list, max_length=200)


@command("assembly_minutes_update", "Write the minutes: chair and minute taker, opening and closing text, the notes "
         "and the wording decided per agenda item (attendance and results are inserted by the app). A change after "
         "a signature takes the signatures back.", input=MinutesIn, output=MeetingFull, method="POST",
         path="/assembly/meetings/{id}/minutes", tag=TAG, right=RIGHT)
def assembly_minutes_update(ctx: Context, p: MinutesIn) -> MeetingFull:
    s = core.require(ctx)
    m = core.meeting_for(s, p.id)
    core.check_changeable(m)
    if m.status not in ("open", "closed"):
        raise CommandError("asm_not_open", 409)
    before = (m.chair_name, m.taker_name, m.minutes_intro, m.minutes_end)
    if p.chair_name is not None:
        m.chair_name = p.chair_name
    if p.taker_name is not None:
        m.taker_name = p.taker_name
    if p.intro is not None:
        m.minutes_intro = p.intro
    if p.end is not None:
        m.minutes_end = p.end
    changed = before != (m.chair_name, m.taker_name, m.minutes_intro, m.minutes_end)
    for x in p.items:
        item = s.get(AsmItem, x.id)
        if item is None or item.meeting_id != m.id:
            raise NotFound()
        if x.notes is not None and x.notes != item.notes:
            item.notes, changed = x.notes, True
        if x.resolution is not None and x.resolution != item.resolution:
            item.resolution, changed = x.resolution, True
    if changed:
        core.unsign(m)
    s.flush()
    return full(s, m)


class SignIn(In):
    id: int  # the meeting
    role: Literal["chair", "taker"]
    name: Annotated[str, StringConstraints(min_length=1, max_length=200)]
    signature: documents.SignatureIn


@command("assembly_minutes_sign", "Sign the minutes as chair or minute taker (drawn on the screen or the name typed "
         "and confirmed). Once both signed, the final PDF is stored and the meeting is locked: nothing of it changes "
         "any more.", input=SignIn, output=MeetingFull, method="POST", path="/assembly/meetings/{id}/sign", tag=TAG,
         right=RIGHT)
def assembly_minutes_sign(ctx: Context, p: SignIn) -> MeetingFull:
    s = core.require(ctx)
    m = core.meeting_for(s, p.id)
    core.check_changeable(m)
    if m.status != "closed":
        raise CommandError("asm_close_first", 409)
    raw = json.dumps(p.signature.model_dump(include={"strokes", "ratio", "typed"}))
    if p.role == "chair":
        m.chair_signature, m.chair_signed_by, m.chair_signed_at = raw, p.name, utcnow()
        m.chair_name = m.chair_name or p.name
    else:
        m.taker_signature, m.taker_signed_by, m.taker_signed_at = raw, p.name, utcnow()
        m.taker_name = m.taker_name or p.name
    if m.chair_signature and m.taker_signature:
        lang = ctx.lang
        data = pdfs.render(papers.minutes(s, m, lang, final=True)).data
        name = f"{message('asm_file_minutes', lang)}-{m.day}.pdf"
        stored = filestore.store().save(s, name, "application/pdf", data, f"asm_meeting:{m.id}")
        m.file_id, m.locked_at = stored.id, utcnow()
    s.flush()
    return full(s, m)


@command("assembly_minutes_pdf", "The minutes as PDF: the signed, stored file once locked (always the same bytes), "
         "before that a draft made now.", input=ById, output=None, method="GET",
         path="/assembly/meetings/{id}/minutes.pdf", tag=TAG, right=RIGHT)
def assembly_minutes_pdf(ctx: Context, p: ById) -> FileResult:
    s = core.require(ctx)
    m = core.meeting_for(s, p.id)
    if m.status not in ("open", "closed"):
        raise CommandError("asm_not_open", 409)
    if m.file_id is not None:
        f = s.get(StoredFile, m.file_id)
        if f is None:
            raise NotFound()
        return FileResult(filestore.read(f), "application/pdf", f.sha256, filename=f.name)
    data = pdfs.render(papers.minutes(s, m, ctx.lang, final=False)).data
    name = f"{message('asm_file_minutes_draft', ctx.lang)}-{m.day}.pdf"
    return FileResult(data, "application/pdf", hashlib.sha256(data).hexdigest(), filename=name)


class SendIn(In):
    id: int
    to: Literal["present", "entitled"] = "present"
    again: bool = False  # they went out before


class SendOut(Out):
    message_id: int
    emails: int
    without_email: int
    opted_out: int  # unsubscribed from information
    meeting: MeetingFull


def _recipients(s: Session, m: AsmMeeting, to: str, lang: str) -> list[Planned]:
    """Everyone entitled as they were invited (guardians for the minors who vote through them, guardians with a
    copy), or those present: members, those represented, and the guardian who voted (the minor's guardians when the
    name typed at the check-in is none of theirs)."""
    if to == "entitled":
        mail, no_address, _, c = plan(s, m, core.meeting_body(s, m), ["email", "post"], lang)
        resting = {v.member_id for v in c.resting}  # invited, but not entitled
        return [x for x in mail + no_address if x.member_id not in resting]
    rows = list(s.scalars(select(AsmAttendee).where(AsmAttendee.meeting_id == m.id, AsmAttendee.role != "guest",
                                                    AsmAttendee.member_id.is_not(None))))
    members = members_of(s, [a.member_id for a in rows])
    out = []
    for a in rows:
        x = members[a.member_id or 0]
        if a.role != "guardian":
            out += people_for(x, "vote", [], lang)
            continue
        guardians = people_for(x, "guardian", core.guardians_of(x), lang)
        named = [g for g in guardians if db.fold(g.name) == db.fold(a.name)]
        out += named or guardians
    return out


@command("assembly_minutes_send", "Send the signed minutes by e-mail in the background (kind \"information\"): to "
         "those present or to everyone entitled, for minors to their guardians. A second time only with again. Needs "
         "the module \"Messages\" with a mail server and the right to send messages.", input=SendIn, output=SendOut,
         method="POST", path="/assembly/meetings/{id}/send", tag=TAG)
def assembly_minutes_send(ctx: Context, p: SendIn) -> SendOut:
    s = core.require(ctx)
    if ctx.rights is not None and not roles.allows(ctx.rights, "messages"):
        raise CommandError("forbidden", 403)
    m = core.meeting_for(s, p.id)
    if m.locked_at is None or m.file_id is None:
        raise CommandError("asm_not_signed", 409)
    cfg = messages.sending_settings(s)
    if not modules.enabled(s).get("messages") or not messages.email_ready(cfg):
        raise CommandError("asm_need_messages", 409)
    if m.minutes_sent_at is not None and not p.again:
        raise CommandError("asm_sent_already", 409, shown(local(m.minutes_sent_at).date(), ctx.lang))
    people = {x.key: x for x in _recipients(s, m, p.to, ctx.lang)}
    members = members_of(s, [x.member_id for x in people.values()])
    contacts = {c.id: c for x in members.values() for c in x.contacts}
    going, without, opted_out = [], 0, 0
    for x in people.values():
        if members[x.member_id].archived_on is not None:
            continue
        if (contacts[x.contact_id] if x.contact_id else members[x.member_id]).info_opt_out:
            opted_out += 1
        elif not x.email:
            without += 1
        else:
            going.append(x)
    if not going:
        raise CommandError("no_recipients", 400)
    msg = outbox_message(ctx, cfg, going, _subject(s, m, ctx.lang),
                         message("asm_minutes_log", ctx.lang, m.title, shown(m.day, ctx.lang)), "info")
    s.add_all([recipient(msg, x, f"assembly_minutes:{m.id}") for x in going])
    m.minutes_sent_at = utcnow()
    s.flush()
    messages.start_job(ctx, msg)
    return SendOut(message_id=msg.id, emails=len(going), without_email=without, opted_out=opted_out,
                   meeting=full(s, m))


def _subject(s: Session, m: AsmMeeting, lang: str) -> str:
    return message("asm_minutes_subject", lang, papers.club_name(s), m.title, shown(m.day, lang))


def minutes_mail(s: Session, meeting_id: int, lang: str, name: str) -> tuple[str, str, list[tuple[str, str, bytes]]]:
    m = core.meeting_for(s, meeting_id)
    f = s.get(StoredFile, m.file_id) if m.file_id else None
    if f is None:
        raise NotFound()
    body = "\n".join([message("asm_mail_hello", lang, name), "",
                      message("asm_minutes_body", lang, m.title, shown(m.day, lang))])
    return _subject(s, m, lang), body, [(f.name, "application/pdf", filestore.read(f))]


def minutes_withdrawn(s: Session, meeting_id: int) -> str:
    m = s.get(AsmMeeting, meeting_id)
    return "" if m is not None and m.file_id is not None else "asm_withdrawn"


messages.MAIL_BUILDERS["assembly_minutes"] = (minutes_mail, minutes_withdrawn)


class WebsiteIn(In):
    id: int
    with_names: bool = False  # name those elected (the editors check before publishing)


@command("assembly_minutes_website", "Make a summary of the resolutions and elections as a draft post of the "
         "website (module \"Website\"); the editors publish it. Names of those elected only with with_names. Made "
         "again, the draft is replaced while it is a draft.", input=WebsiteIn, output=MeetingFull, method="POST",
         path="/assembly/meetings/{id}/website", tag=TAG)
def assembly_minutes_website(ctx: Context, p: WebsiteIn) -> MeetingFull:
    s = core.require(ctx)
    m = core.meeting_for(s, p.id)
    if not modules.enabled(s).get("homepage"):
        raise CommandError("module_off", 409, "homepage")
    if m.locked_at is None:
        raise CommandError("asm_not_signed", 409)
    from ..homepage import content
    from ..homepage.models import HpPost

    post = s.get(HpPost, m.hp_post_id) if m.hp_post_id else None
    if post is not None and post.status != "draft":
        raise CommandError("asm_post_published", 409)
    title, summary, body = papers.summary(s, m, ctx.lang, p.with_names)
    if post is None:
        post = HpPost(author=ctx.actor, slug="", code="", title="", post_date=today().isoformat())
    b = core.body_for(s, m.body_id)
    content.apply_post(s, post, content.PostFields(
        title=title, summary=summary, body=body, post_date=today(), event_id=m.hp_event_id,
        department_id=b.department_id if b.kind in ("department", "youth") else None), today())
    m.hp_post_id = post.id
    s.flush()
    return full(s, m)


def _waited(s: Session, meeting_ids: list[int], went: bool) -> None:
    for m in s.scalars(select(AsmMeeting).where(AsmMeeting.id.in_(meeting_ids))):
        m.minutes_sent_at = utcnow() if went else None


releases.MAIL_WAITED["assembly_minutes"] = _waited
