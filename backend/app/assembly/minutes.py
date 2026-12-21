"""The minutes (right "assembly.minutes": the board and the secretary; sending and the website are the board's): the
text per agenda item beside the attendance and the results the app inserts, the signatures of the chair and the
minute taker (drawn or typed), the final PDF stored once both signed (the meeting is locked then), sending it through
the outbox and a summary for the website (a draft for its editors)."""

import hashlib
import json
from typing import Annotated, Literal

from pydantic import Field, StringConstraints
from sqlalchemy import select

from .. import documents, filestore, messages, modules, pdfs, roles
from ..commands import CommandError, Context, FileResult, NotFound, command
from ..dates import shown, today
from ..i18n import message
from ..models import Message, MessageRecipient, StoredFile, utcnow
from ..schemas import ById, In, Out
from . import core, papers
from .meetings import MeetingFull, full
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


def _unsign(m: AsmMeeting) -> None:
    m.chair_signature = m.taker_signature = None
    m.chair_signed_at = m.taker_signed_at = None
    m.chair_signed_by = m.taker_signed_by = ""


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
        _unsign(m)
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
        stored = filestore.store().save(s, name, "application/pdf", data, True, f"asm_meeting:{m.id}")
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


class SendOut(Out):
    message_id: int
    emails: int
    without_email: int


@command("assembly_minutes_send", "Send the signed minutes by e-mail in the background (kind \"information\"): to "
         "those present or to everyone entitled. Needs the module \"Messages\" with a mail server and the right to "
         "send messages.", input=SendIn, output=SendOut, method="POST", path="/assembly/meetings/{id}/send", tag=TAG)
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
    if p.to == "present":
        ids = [i for i in s.scalars(select(AsmAttendee.member_id).where(
            AsmAttendee.meeting_id == m.id, AsmAttendee.role.in_(("member", "proxy")),
            AsmAttendee.member_id.is_not(None))) if i is not None]
    else:
        ids = [v.member_id for v in core.circle(s, core.body_for(s, m.body_id), m.day).voters]
    from ..models import Member

    people = [x for x in s.scalars(select(Member).where(Member.id.in_(ids), Member.archived_on.is_(None)))]
    msg = Message(created_by=ctx.actor, audience_kind="members",
                  audience_names=json.dumps([core.name_of(x) for x in people][:500], ensure_ascii=False),
                  channels="email", subject=_subject(s, m, ctx.lang),
                  body=message("asm_minutes_log", ctx.lang, m.title, shown(m.day, ctx.lang)), reply_to=cfg.reply_to,
                  lang=ctx.lang, kind="info", route="email")
    s.add(msg)
    s.flush()
    from ..i18n import LANGUAGES

    emails = without = 0
    for x in people:
        if not x.email.strip() or x.info_opt_out:
            without += 1
            continue
        s.add(MessageRecipient(message_id=msg.id, member_id=x.id, name=core.name_of(x), channel="email",
                               address=x.email.strip(), lang=x.language if x.language in LANGUAGES else ctx.lang,
                               status="pending", people=json.dumps([f"m{x.id}"]), about=core.name_of(x),
                               as_member=True, mail_ref=f"assembly_minutes:{m.id}"))
        emails += 1
    if not emails:
        raise CommandError("no_recipients", 400)
    s.flush()
    messages.start_job(ctx, msg)
    return SendOut(message_id=msg.id, emails=emails, without_email=without)


def _subject(s, m: AsmMeeting, lang: str) -> str:  # noqa: ANN001 - a session
    return message("asm_minutes_subject", lang, papers.club_name(s), m.title, shown(m.day, lang))


def minutes_mail(s, meeting_id: int, lang: str, name: str) -> tuple[str, str, list[tuple[str, str, bytes]]]:  # noqa: ANN001
    m = core.meeting_for(s, meeting_id)
    f = s.get(StoredFile, m.file_id) if m.file_id else None
    if f is None:
        raise NotFound()
    body = "\n".join([message("asm_mail_hello", lang, name), "",
                      message("asm_minutes_body", lang, m.title, shown(m.day, lang))])
    return _subject(s, m, lang), body, [(f.name, "application/pdf", filestore.read(f))]


def minutes_withdrawn(s, meeting_id: int) -> str:  # noqa: ANN001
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
