"""Invitations and sign-in links by e-mail, through the message job (`messages.MAIL_BUILDERS`): each person's link is
made when their e-mail goes out, so no token ever stands in the message log, in the database or in a queue."""

from collections.abc import Callable
from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .. import db, messages, releases
from ..commands import Context
from ..config import settings as app_settings
from ..dates import local
from ..i18n import LANGUAGES, message
from ..models import Message, MessageRecipient
from . import access
from .models import MaAccount

INVITE, SIGN_IN = "ma_invite", "ma_signin"  # the kinds of `mail_ref`


def queue(ctx: Context, kind: str, people: list[tuple[access.Holder, MaAccount]], lang: str) -> int:
    """Queue one e-mail per person (all with an address); returns how many."""
    s = ctx.session
    what = "ma_log_invite" if kind == INVITE else "ma_log_sign_in"
    msg = Message(created_by=ctx.actor, audience_kind="members",
                  **messages.named([(_member_id(h), h.name) for h, _ in people]), channels="email",
                  subject=message(what, lang), body=message("ma_log_body", lang),
                  reply_to=messages.sending_settings(s).reply_to, lang=lang, kind="duty", route="email")
    s.add(msg)
    s.flush()
    for h, account in people:
        s.add(MessageRecipient(
            message_id=msg.id, member_id=_member_id(h), contact_id=None if h.member else h.person[0].contact_id,
            name=h.name, channel="email", address=h.email, lang=h.language if h.language in LANGUAGES else lang,
            status="pending", people=access.recipient_people(h), as_member=h.member is not None,
            mail_ref=f"{kind}:{account.id}"))
    s.flush()
    messages.start_job(Context(session=s, actor=ctx.actor, via=ctx.via), msg)
    return len(people)


def sent(s: Session, email: str, hours: int) -> int:
    """Sign-in links to this address in the last hours, also those still waiting."""
    since = (datetime.now(UTC) - timedelta(hours=hours)).isoformat()
    return s.scalar(select(func.count()).select_from(MessageRecipient).join(
        Message, Message.id == MessageRecipient.message_id).where(
        MessageRecipient.mail_ref.like(f"{SIGN_IN}:%"), Message.created_at >= since,
        func.lower(MessageRecipient.address) == email.strip().lower())) or 0


def _member_id(h: access.Holder) -> int:
    return h.member.id if h.member else h.children[0].id


def _withdrawn(s: Session, account_id: int) -> str:
    """Blocked, deleted, or nothing to see any more since the e-mail was queued: it does not go out."""
    account = s.get(MaAccount, account_id)
    gone = account is None or account.disabled or access.holder_of(s, account) is None
    return "removed" if gone else ""


def _made(account_id: int, *, once: bool, minutes: int | None = None) -> tuple[str, str]:
    """A new link (in a short transaction of its own: the job reads only) and the day it ends."""
    with db.session(write=True) as s:
        link, path = access.make_link(s, s.get_one(MaAccount, account_id), once=once, minutes=minutes)
        return app_settings().public_url + path, local(link.expires_at).date().isoformat() if link.expires_at else ""


Mail = tuple[str, str, list[tuple[str, str, bytes]]]


def _mail(s: Session, account_id: int, lang: str, name: str, subject: str, lines: Callable[[str], list[str]]) -> Mail:
    club = messages.club_name(s)
    return message(subject, lang, club), "\n\n".join([message("ma_mail_hello", lang, name), *lines(club)]), []


def invitation(s: Session, account_id: int, lang: str, name: str) -> Mail:
    def lines(club: str) -> list[str]:
        holder = access.holder_of(s, s.get_one(MaAccount, account_id))
        own = holder is None or holder.me is not None
        children = ", ".join(c.first_name for c in holder.children) if holder else ""
        intro = message("ma_mail_invite_children", lang, club, children) if not own else \
            message("ma_mail_invite_both", lang, club, children) if children else message("ma_mail_invite", lang, club)
        once = not access.load(s).link
        url, until = _made(account_id, once=once)
        return [intro, message("ma_mail_once" if once else "ma_mail_link", lang, url, until)]

    return _mail(s, account_id, lang, name, "ma_mail_subject_invite", lines)


def sign_in_link(s: Session, account_id: int, lang: str, name: str) -> Mail:
    def lines(_club: str) -> list[str]:
        url, _ = _made(account_id, once=True, minutes=access.MAIL_LINK_MINUTES)
        return [message("ma_mail_sign_in", lang, url, access.MAIL_LINK_MINUTES)]

    return _mail(s, account_id, lang, name, "ma_mail_subject_sign_in", lines)


messages.MAIL_BUILDERS[INVITE] = (invitation, _withdrawn)
messages.MAIL_BUILDERS[SIGN_IN] = (sign_in_link, _withdrawn)


def _waited(s: Session, account_ids: list[int], went: bool) -> None:
    """Invitations taken back before they went out: who has never been in is not invited any more."""
    for account in [] if went else s.scalars(select(MaAccount).where(MaAccount.id.in_(account_ids),
                                                                     MaAccount.last_used_at.is_(None))):
        account.invited_at = None


releases.MAIL_WAITED[INVITE] = _waited
messages.MAIL_FOOTERS.update({INVITE: "ma_mail_footer_invite", SIGN_IN: "ma_mail_footer_sign_in"})
