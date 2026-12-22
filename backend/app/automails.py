"""E-mails the club sends by itself (Kristian, 2026-12-22: "Ja, einschaltbar"): a sign-up arrived and was accepted, a
new consent text wants an answer, a cancellation arrived. Each kind is switched on by the board (off at first). Without
the module "messages", without a mail server, or for a person without an e-mail address nothing goes out, and links are
handed over as before.

They go through the message job like every e-mail (`messages.MAIL_BUILDERS`: the log shows who got one, a failed one
is sent again there). The texts and their builders stand beside what they are about: portal.py (sign-ups),
consents.py (consent requests, also sent by hand), cancellation.py. Here: the switches, whom to write to, the queue.
"""

import json
from dataclasses import dataclass
from typing import Literal, get_args

from pydantic import BaseModel
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from . import messages, modules, owntexts
from . import settings as club_settings
from .commands import Context, command
from .dates import age_on, parse, today
from .i18n import LANGUAGES, message
from .models import Job, Member, Message, MessageRecipient, utcnow
from .schemas import Empty, In, Out

Kind = Literal["join", "consents", "cancellation"]
KINDS: tuple[Kind, ...] = get_args(Kind)
Mail = tuple[str, str, list[tuple[str, str, bytes]]]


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


def on(s: Session, kind: Kind) -> bool:
    """Switched on, and e-mails can go out (a consent request carries a link: it needs the public address too)."""
    return bool(getattr(load(s), kind)) and messages.can_mail(s, links=kind == "consents")


# --- settings --------------------------------------------------------------------------------------------------------

class AutoMailsOut(Out):
    join: bool
    consents: bool
    cancellation: bool
    email_ready: bool  # a mail server is set up
    links_ready: bool  # and the site's public address, which links need (VH_PUBLIC_URL)


class AutoMailsUpdate(In):
    join: bool | None = None
    consents: bool | None = None
    cancellation: bool | None = None


def _out(s: Session) -> AutoMailsOut:
    cfg = load(s)
    return AutoMailsOut(join=cfg.join, consents=cfg.consents, cancellation=cfg.cancellation,
                        email_ready=messages.can_mail(s), links_ready=messages.can_mail(s, links=True))


@command("automail_settings", "Which e-mails the club sends by itself: confirming sign-ups, asking members about new "
         "consent texts, confirming cancellations; and whether e-mails can go out.", input=Empty, output=AutoMailsOut,
         method="GET", path="/messages/automatic", tag="messages")
def automail_settings(ctx: Context, _: Empty) -> AutoMailsOut:
    modules.require(ctx, "messages")
    return _out(ctx.session)


@command("automail_settings_update", "Switch the automatic e-mails on or off. Fields left out stay. Consent requests: "
         "only texts published after switching on are asked about.", input=AutoMailsUpdate, output=AutoMailsOut,
         method="PATCH", path="/messages/automatic", tag="messages")
def automail_settings_update(ctx: Context, p: AutoMailsUpdate) -> AutoMailsOut:
    modules.require(ctx, "messages")
    before = load(ctx.session)
    after = before.model_copy(update={**p.model_dump(exclude_none=True), "language": ctx.lang})
    if after.consents and not before.consents:
        after.consents_since = utcnow()
    club_settings.store(ctx.session, "automails", after)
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


def recipient(m: Member) -> To | None:
    """Who reads what concerns a member: for a minor the first guardian who gets the club's messages and has an
    address, else the member. None without an address."""
    birth = parse(m.birth_date)
    if birth is not None and age_on(birth, today()) < 18:
        for c in m.contacts:
            if c.kind == "guardian" and c.receives_messages and c.email.strip():
                return To(c.name, c.email.strip(), f"c{c.id}", m.id, c.id, full_name(m), m.language)
    if not m.email.strip():
        return None
    return To(full_name(m), m.email.strip(), f"m{m.id}", m.id, lang=m.language)


# --- the queue -------------------------------------------------------------------------------------------------------

def queue(ctx: Context, ref: str, log: str, people: list[tuple[To, int]]) -> None:
    """One e-mail per person: `ref` names the builder, the number what it is about; `log`: the text the message log
    shows as the subject."""
    if not people:
        return
    s = ctx.session
    msg = Message(created_by=ctx.actor, audience_kind="members",
                  **messages.named([(to.member_id, to.name) for to, _ in people]), channels="email",
                  subject=message(log, ctx.lang), body=message("auto_log_body", ctx.lang),
                  reply_to=messages.sending_settings(s).reply_to, lang=ctx.lang, kind="duty", route="email")
    s.add(msg)
    s.flush()
    for to, ident in people:
        s.add(MessageRecipient(
            message_id=msg.id, member_id=to.member_id, contact_id=to.contact_id, name=to.name, about=to.about,
            channel="email", address=to.email, lang=to.lang if to.lang in LANGUAGES else ctx.lang, status="pending",
            people=json.dumps([to.key] if to.key else []), as_member=to.key.startswith("m"), mail_ref=f"{ref}:{ident}"))
    s.flush()
    messages.start_job(ctx, msg)


def text(s: Session, lang: str, name: str, subject: str, body: str, *more: str, **values: str) -> Mail:
    """Subject, greeting and text from the club's own texts (owntexts.CATALOG), then what no own text may leave out."""
    own = owntexts.load(s)
    values["club"] = messages.club_name(s)
    return own(subject, lang, **values), "\n\n".join(
        [own("pr_mail_hello", lang, name=name), own(body, lang, **values), *(x for x in more if x)]), []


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
