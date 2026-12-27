"""E-mails the club sends by itself (Kristian, 2026-12-22: "Ja, einschaltbar"): a sign-up arrived and was accepted, a
new consent text wants an answer, a cancellation arrived. Each kind is switched on by the board (off at first). Without
the module "messages", without a mail server, or for a person without an e-mail address nothing goes out, and links are
handed over as before.

They go through the message job like every e-mail (`messages.MAIL_BUILDERS`: the log shows who got one, a failed one
is sent again there). What a restart or a mail server out of order left unsent is tried again at every start and every
night (`send_left`); the board sees on the start page that something waits. The texts and their builders stand beside
what they are about: portal.py (sign-ups), consents.py (consent requests, also sent by hand), cancellation.py. Here:
the switches, whom to write to, the queue.
"""

import json
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from typing import Literal, get_args

from pydantic import BaseModel
from sqlalchemy import ColumnElement, delete, func, or_, select, update
from sqlalchemy.orm import Session

from . import demoguard, messages, modules, owntexts, richtext, worker
from . import settings as club_settings
from .archive import on_daily
from .commands import CommandError, Context, command
from .config import settings
from .dates import age_on, parse, today
from .i18n import LANGUAGES, message
from .models import Job, Member, Message, MessageRecipient, MessageSignature, utcnow
from .schemas import Empty, In, Out
from .shared import core as shared

Kind = Literal["join", "consents", "cancellation"]
KINDS: tuple[Kind, ...] = get_args(Kind)
Mail = tuple[str, str, list[tuple[str, str, bytes]]]
REFS: dict[Kind, list[str]] = {k: [] for k in KINDS}  # the kinds of `mail_ref` behind each switch (`register`)
KEEP_TRYING_DAYS = 30  # older confirmations would only confuse


class AutoMails(BaseModel):
    """Stored under "automails"."""

    join: bool = False  # a sign-up arrived; it was accepted
    consents: bool = False  # members are asked about a new consent text
    cancellation: bool = False  # a cancellation arrived
    # texts published from here on are still to be asked about (set when switched on, moved on by every round)
    consents_since: str = ""
    language: str = "en"  # for members without one of their own, where nobody is at work (the daily round)


def load(s: Session) -> AutoMails:
    return club_settings.load(s, "automails", AutoMails)


def register(kind: Kind, ref: str, builder: Callable[[Session, int, str, str], Mail],
             withdrawn: Callable[[Session, int], str]) -> None:
    messages.MAIL_BUILDERS[ref] = (builder, withdrawn)
    REFS[kind].append(ref)


def offered(kind: Kind) -> bool:
    """In the desktop app nobody signs up from outside and no link works: only cancellations are confirmed."""
    return kind == "cancellation" or not settings().local


def on(s: Session, kind: Kind) -> bool:
    """Switched on, and e-mails can go out (a consent request carries a link: it needs the public address too)."""
    return offered(kind) and bool(getattr(load(s), kind)) and messages.can_mail(s, links=kind == "consents")


# --- settings --------------------------------------------------------------------------------------------------------

class AutoMailsOut(Out):
    join: bool
    consents: bool
    cancellation: bool
    email_ready: bool  # a mail server is set up
    links_ready: bool  # and the site's public address, which links need (VH_PUBLIC_URL)
    waiting: int  # not sent because the mail server failed or the app stopped; tried again every night


class AutoMailsUpdate(In):
    join: bool | None = None
    consents: bool | None = None
    cancellation: bool | None = None


def _out(s: Session) -> AutoMailsOut:
    cfg = load(s)
    return AutoMailsOut(join=cfg.join, consents=cfg.consents, cancellation=cfg.cancellation,
                        email_ready=messages.can_mail(s), links_ready=messages.can_mail(s, links=True),
                        waiting=sum(n for _, _, n in _left(s)))


@command("automail_settings", "Which e-mails the club sends by itself: confirming sign-ups, asking members about new "
         "consent texts, confirming cancellations; and whether e-mails can go out.", input=Empty, output=AutoMailsOut,
         method="GET", path="/messages/automatic", tag="messages")
def automail_settings(ctx: Context, _: Empty) -> AutoMailsOut:
    modules.require(ctx, "messages")
    return _out(ctx.session)


@command("automail_settings_update", "Switch the automatic e-mails on or off. Fields left out stay. Consent requests: "
         "only texts published after switching on are asked about. Switching off also stops what has not gone "
         "out yet.", input=AutoMailsUpdate, output=AutoMailsOut,
         method="PATCH", path="/messages/automatic", tag="messages")
def automail_settings_update(ctx: Context, p: AutoMailsUpdate) -> AutoMailsOut:
    modules.require(ctx, "messages")
    if any(getattr(p, kind) and not offered(kind) for kind in KINDS):
        raise CommandError("needs_server", 409)
    before = load(ctx.session)
    after = before.model_copy(update={**p.model_dump(exclude_none=True), "language": ctx.lang})
    if after.consents and not before.consents:
        after.consents_since = utcnow()
    club_settings.store(ctx.session, "automails", after)
    for kind in KINDS:
        if getattr(before, kind) and not getattr(after, kind):
            _stop(ctx.session, kind)
    return _out(ctx.session)


# --- whom to write to ------------------------------------------------------------------------------------------------

@dataclass(frozen=True)
class To:
    """One person to write to. `key`: as in message_recipient.people ("" for somebody who is not in the member list
    yet)."""

    name: str
    email: str
    key: str = ""
    member_id: int | None = None
    contact_id: int | None = None
    about: str = ""  # a guardian: the child's name
    lang: str = ""


def full_name(m: Member) -> str:
    return f"{m.first_name} {m.last_name}"


def same_name(a: str, b: str) -> bool:
    return a.casefold().split() == b.casefold().split()


def recipient(m: Member, signed_by: str = "") -> To | None:
    """Who reads what concerns a member: for a minor a guardian who gets the club's messages and has an address (who
    signed, else the first), never the child; else the member. None without an address."""
    birth = parse(m.birth_date)
    if birth is not None and age_on(birth, today()) < 18:
        guardians = [c for c in m.contacts if c.kind == "guardian" and c.receives_messages and c.email.strip()]
        if not guardians:
            return None
        c = next((x for x in guardians if same_name(x.name, signed_by)), guardians[0])
        return To(c.name, c.email.strip(), f"c{c.id}", m.id, c.id, full_name(m), m.language)
    if not m.email.strip():
        return None
    return To(full_name(m), m.email.strip(), f"m{m.id}", m.id, lang=m.language)


# --- the queue -------------------------------------------------------------------------------------------------------

def _of(ref: str) -> ColumnElement[bool]:
    """Rows of one kind of e-mail ("<ref>:<number>"), as a range so the index is used."""
    return MessageRecipient.mail_ref.between(f"{ref}:", f"{ref}:~")


def queue(ctx: Context, ref: str, log: str, people: list[tuple[To, int]], *,
          signature: str = "") -> int:
    """One e-mail per person: `ref` names the builder, the number what it is about; `log`: the code of the text the
    message log shows as the subject. Who is still to get the same e-mail from a job at work gets no second one; what
    an ended job left unsent is replaced by this one. Returns how many were queued."""
    s = ctx.session
    waiting: dict[str, list[MessageRecipient]] = {}
    for r in s.scalars(select(MessageRecipient).where(_of(ref), MessageRecipient.status.in_(("pending", "sending")))):
        waiting.setdefault(r.mail_ref, []).append(r)
    active = set(s.scalars(select(Job.target_id).where(Job.kind == "message", Job.status.in_(worker.ACTIVE))))
    people = [(to, i) for to, i in people if not any(r.message_id in active for r in waiting.get(f"{ref}:{i}", []))]
    if not people:
        return 0
    for _, i in people:
        for r in waiting.get(f"{ref}:{i}", []):
            if r.status == "pending":
                r.status, r.error = "skipped", "asked_again"
    refs = {f"{ref}:{i}" for _, i in people}
    for r in s.scalars(select(MessageRecipient).join(  # signed on screen and failed or cut off: this one instead
            MessageSignature, MessageSignature.recipient_id == MessageRecipient.id).where(_of(ref))).all():
        if r.mail_ref in refs:
            r.status, r.error = "skipped", "asked_again"
            messages.drop_signature(s, r.id)
    msg = Message(created_by=ctx.actor, audience_kind="members",
                  **messages.named([(to.member_id, to.name) for to, _ in people]), channels="email",
                  subject=log, body="automail_log_body",  # codes: shown in the reader's language
                  reply_to=messages.sending_settings(s).reply_to, lang=ctx.lang, kind="duty", route="email")
    s.add(msg)
    s.flush()
    for to, ident in people:
        r = MessageRecipient(
            message_id=msg.id, member_id=to.member_id, contact_id=to.contact_id, name=to.name, about=to.about,
            channel="email", address=to.email, lang=to.lang if to.lang in LANGUAGES else ctx.lang, status="pending",
            people=json.dumps([to.key] if to.key else []), as_member=to.key.startswith("m"), mail_ref=f"{ref}:{ident}")
        s.add(r)
        if signature and not demoguard.active():  # signed on screen, encrypted; the demo sends nothing
            s.flush()
            s.add(MessageSignature(recipient_id=r.id, signature_enc=signature))
    s.flush()
    messages.start_job(ctx, msg)
    return len(people)


def _stop(s: Session, kind: Kind) -> None:
    """Switched off: what waits does not go out (consent requests somebody sent by hand still do)."""
    by = select(Message.id).where(Message.created_by == "system")
    s.execute(update(MessageRecipient).where(
        or_(*(_of(ref) for ref in REFS[kind])), MessageRecipient.status == "pending",
        *([MessageRecipient.message_id.in_(by)] if kind == "consents" else []),
    ).values(status="skipped", error="switched_off"))


def _left(s: Session) -> list[tuple[Message, Job, int]]:
    """Automatic e-mails whose job failed or was cut off, with how many people wait for one. Not counted: a job the club
    stopped itself, an address that was refused, and what was cut off on another computer (app/shared): who got the
    e-mail there is not known here, somebody decides that in the log."""
    cfg = load(s)
    since = (datetime.now(UTC) - timedelta(days=KEEP_TRYING_DAYS)).replace(microsecond=0).isoformat()
    newest = select(func.max(Job.id)).where(Job.kind == "message").group_by(Job.target_id)
    out = []
    for m, job in s.execute(select(Message, Job).join(Job, Job.target_id == Message.id).where(
            Job.id.in_(newest), Job.status.in_(("failed", "interrupted")), Message.created_at >= since,
            Message.body_cleared_at.is_(None)).order_by(Message.id)):
        ref = (s.scalar(select(MessageRecipient.mail_ref).where(MessageRecipient.message_id == m.id).limit(1)) or "")
        kind = next((k for k in KINDS if ref.partition(":")[0] in REFS[k]), None)
        if kind is None or not offered(kind) or not getattr(cfg, kind) or job.id in shared.kept.elsewhere:
            continue
        if kind == "consents" and m.created_by != "system":
            continue
        n = s.scalar(select(func.count()).select_from(MessageRecipient).where(
            MessageRecipient.message_id == m.id, MessageRecipient.status == "pending")) or 0
        if n := n + (_stuck(s, m, job) is not None):
            out.append((m, job, n))
    return out


def _stuck(s: Session, m: Message, job: Job) -> MessageRecipient | None:
    """The one whose turn it was when the mail server failed for everybody (messages.send_job goes by id)."""
    return s.scalar(select(MessageRecipient).where(
        MessageRecipient.message_id == m.id, MessageRecipient.status == "failed")
        .order_by(MessageRecipient.id.desc()).limit(1)) if job.status == "failed" else None


@on_daily
def send_left(s: Session, _retention_years: int, _day: date) -> None:
    """At every start and every night: send what a restart or a mail server out of order left behind."""
    if not messages.can_mail(s):
        return
    for m, job, _ in _left(s):
        if (r := _stuck(s, m, job)) is not None:
            r.status, r.error = "pending", ""
            s.flush()
        messages.start_job(Context(session=s, actor="system", via="system", lang=m.lang), m)


def about(s: Session, mail_ref: str) -> str:
    """While an e-mail is made: the child's name if a guardian gets it, as it was queued ("" else)."""
    return s.scalar(select(MessageRecipient.about).where(
        MessageRecipient.mail_ref == mail_ref, MessageRecipient.status == "sending")
        .order_by(MessageRecipient.id.desc()).limit(1)) or ""


def about_line(child: str, lang: str) -> str:
    return message("auto_about", lang, child) if child else ""


def text(s: Session, mail_ref: str, lang: str, name: str, key: str, *more: str, **values: str) -> Mail:
    """Subject (`<key>_subject`), greeting and text (`key`) from the club's own texts (owntexts.CATALOG), for a
    guardian whom it is about, then what no own text may leave out."""
    own = owntexts.load(s)
    values["club"] = messages.club_name(s)
    parts = (own("pr_mail_hello", lang, name=name), own.rich(key, lang, **values),
             about_line(about(s, mail_ref), lang), *more)
    return own(f"{key}_subject", lang, **values), richtext.join(x for x in parts if x), []


def adopt(s: Session, mail_ref: str, member_id: int) -> None:
    """Somebody written to before they were a member is one now: the log entry is theirs, so deleting the member
    clears it (messages.forget_member)."""
    for r in s.scalars(select(MessageRecipient).where(MessageRecipient.mail_ref == mail_ref)):
        r.member_id = member_id
        s.get_one(Message, r.message_id).audience_ids = json.dumps([member_id])


def forget(s: Session, mail_ref: str) -> None:
    """The log entries about somebody who never became a member go with what they had sent."""
    ids = list(s.scalars(select(MessageRecipient.message_id).where(
        MessageRecipient.mail_ref == mail_ref, MessageRecipient.member_id.is_(None))))
    if ids:
        s.execute(delete(Job).where(Job.kind == "message", Job.target_id.in_(ids), Job.finished_at.is_not(None)))
        s.execute(delete(Message).where(Message.id.in_(ids)))
