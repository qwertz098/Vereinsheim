"""Cancelling a membership (step 4c): entered by the club (letter, e-mail, orally) or sent by the member through a
personal cancellation link (/cancel#<token>) with a signature on screen. Before the membership has begun a cancellation
is a withdrawal: the membership never takes effect (Kristian, 2026-12-20: "Als Rücktritt"). A cancellation can be
taken back; its document stays, marked as such.

The membership side is in members.py, the PDF in documents.py.
"""

import hashlib
from datetime import date
from typing import Annotated, Literal

from pydantic import StringConstraints
from sqlalchemy import select
from sqlalchemy.orm import Session

from . import automails, documents, links, modules
from . import settings as club_settings
from .archive import check_not_archived
from .commands import CommandError, Context, NotFound, command
from .dates import age_on, parse, shown, today
from .feeruns import leaving_day
from .i18n import message
from .members import Outcome, cancel_membership, outcome_of, take_back_cancellation
from .models import Member, MemberDocument, MessageRecipient, PersonalLink, utcnow
from .schemas import ById, In, Name, Out


def _member(s: Session, member_id: int, change: bool = True) -> Member:
    m = s.get(Member, member_id)
    if m is None:
        raise NotFound()
    if change:
        check_not_archived(m)
    return m


def _kind(outcome: Outcome) -> documents.DocumentKind:
    return "withdrawal" if outcome == "withdraw" else "cancellation"


# --- the confirmation by e-mail (automails.py) -----------------------------------------------------------------------

MAIL, BACK = "cancelled", "uncancelled"  # the kinds of `mail_ref`; the number is the filed document's


def _confirm(ctx: Context, m: Member, doc: MemberDocument) -> None:
    """Tell the member (a minor's guardian) that the cancellation arrived, where the club switched that on."""
    to = automails.recipient(m) if automails.on(ctx.session, "cancellation") else None
    if to is not None:
        automails.queue(ctx, MAIL, "automail_log_cancelled", [(to, doc.id)])


def _mail(s: Session, document_id: int, lang: str, name: str) -> automails.Mail:
    doc = s.get_one(MemberDocument, document_id)
    m = s.get_one(Member, doc.member_id)
    kind = "auto_withdrawn" if doc.kind == "withdrawal" else "auto_cancelled"
    received = (m.withdrawn_on if doc.kind == "withdrawal" else m.notice_on) or doc.created_at[:10]
    return automails.text(s, f"{MAIL}:{document_id}", lang, name, kind, message("auto_not_you", lang),
                          received=shown(received, lang),
                          date=shown(doc.left_on, lang) if doc.left_on else "")


def _taken_back(s: Session, document_id: int) -> str:
    doc = s.get(MemberDocument, document_id)
    return "cancellation_taken_back" if doc is None or doc.withdrawn_at is not None else ""


def _confirm_back(ctx: Context, m: Member, doc: MemberDocument) -> None:
    """Whoever was told that the cancellation arrived is told that it was taken back."""
    s = ctx.session
    told = s.scalar(select(MessageRecipient.id).where(
        MessageRecipient.mail_ref == f"{MAIL}:{doc.id}", MessageRecipient.status.in_(("sent", "sending"))).limit(1))
    to = automails.recipient(m) if told is not None and automails.on(s, "cancellation") else None
    if to is not None:
        automails.queue(ctx, BACK, "automail_log_uncancelled", [(to, doc.id)])


def _back_mail(s: Session, document_id: int, lang: str, name: str) -> automails.Mail:
    return automails.text(s, f"{BACK}:{document_id}", lang, name, "auto_uncancelled", message("auto_not_you", lang))


def _back_gone(s: Session, document_id: int) -> str:
    return "" if s.get(MemberDocument, document_id) else "removed"


automails.register("cancellation", MAIL, _mail, _taken_back)
automails.register("cancellation", BACK, _back_mail, _back_gone)


class ConfirmationTo(Out):
    name: str  # who gets the confirmation of a cancellation by e-mail; "" nobody: switched off, or no address
    email: str
    on: bool  # these e-mails go out at all


@command("cancel_mail_get", "Who would get the confirmation of a cancellation of this member by e-mail: the member, "
         "or a minor's guardian; empty where these e-mails are off or there is no address.", input=ById,
         output=ConfirmationTo, method="GET", path="/members/{id}/cancel-mail", tag="members")
def cancel_mail_get(ctx: Context, p: ById) -> ConfirmationTo:
    m = _member(ctx.session, p.id, change=False)
    on = automails.on(ctx.session, "cancellation")
    to = automails.recipient(m) if on else None
    return ConfirmationTo(name=to.name if to else "", email=to.email if to else "", on=on)


# --- entered by the club ---------------------------------------------------------------------------------------------

class CancelIn(In):
    id: int
    notice_on: date  # when the cancellation reached the club; not in the future
    left_on: date | None = None  # default: the earliest possible day; none for a withdrawal before the start
    via: Literal["letter", "email", "oral"] = "letter"
    reason: Annotated[str, StringConstraints(max_length=1000)] = ""
    confirm: bool = False  # a last day before the notice day or earlier than the notice rules allow
    send_mail: bool = True  # confirm it to the member by e-mail, where the club switched that on (automails.py)


@command("member_cancel", "Enter a cancellation the club received (letter, e-mail, orally): sets the notice day and "
         "the last day (default: the earliest by the notice rules) and files the cancellation as a PDF. Before the "
         "membership has begun it is a withdrawal: the membership never takes effect. A last day earlier than the "
         "notice rules allow needs `confirm`.", input=CancelIn, output=documents.DocumentOut, method="POST",
         path="/members/{id}/cancel", tag="members")
def member_cancel(ctx: Context, p: CancelIn) -> documents.DocumentOut:
    s = ctx.session
    m = _member(s, p.id)
    if p.notice_on > today():
        raise CommandError("notice_future", 400)
    if p.left_on is not None and outcome_of(m, p.notice_on) == "leave" and not p.confirm:
        earliest = leaving_day(s, p.notice_on)
        if p.left_on < p.notice_on or p.left_on < earliest:
            raise CommandError("cancel_early", 409, p.left_on.isoformat(), earliest.isoformat(),
                               earliest=earliest.isoformat())
    outcome, left = cancel_membership(s, m, p.notice_on, p.left_on)
    kind = _kind(outcome)
    by = ctx.actor.split(":", 1)[-1]
    pdf = documents.cancellation_pdf(s, m, kind, p.notice_on.isoformat(), left.isoformat() if left else None,
                                     ctx.lang, via=p.via, recorded_by=by, reason=p.reason)
    doc = documents.store(s, m, kind, pdf, left_on=left.isoformat() if left else None)
    if p.send_mail:
        _confirm(ctx, m, doc)
    return documents.doc_out(doc)


@command("member_cancel_withdraw", "Take back the member's cancellation (or withdrawal): the member stays, department "
         "memberships that ended with it run on. The document stays, marked as taken back. Refused once the last day "
         "has passed (then the member joins again).", input=ById, output=documents.DocumentOut, method="POST",
         path="/members/{id}/cancel/withdraw", tag="members")
def member_cancel_withdraw(ctx: Context, p: ById) -> documents.DocumentOut:
    s = ctx.session
    m = _member(s, p.id)
    doc = take_back_cancellation(s, m, ctx.actor.split(":", 1)[-1])
    _confirm_back(ctx, m, doc)
    return documents.doc_out(doc)


# --- the member's cancellation link ----------------------------------------------------------------------------------

class LinkMade(Out):
    path: str  # /cancel#<token>: shown only now
    expires_at: str | None


class LinkState(Out):
    open: bool  # an open (unused, unexpired, not revoked) link exists
    created_at: str | None
    expires_at: str | None


def _open_link(s: Session, member_id: int) -> PersonalLink | None:
    for link in s.scalars(select(PersonalLink).where(PersonalLink.kind == "cancel", PersonalLink.member_id == member_id)
                          .order_by(PersonalLink.id.desc())):
        if links.usable(link, "cancel"):
            return link
    return None


def _leaving(m: Member) -> None:
    if m.withdrawn_on is not None:
        raise CommandError("already_withdrawn", 409, m.withdrawn_on)
    if m.left_on is not None:
        raise CommandError("already_leaving", 409, m.left_on)


@command("cancel_link_create", "Make a personal link with which a member cancels their membership and signs on "
         "screen (valid 30 days, usable once). Older open links of the member stop working.", input=ById,
         output=LinkMade, method="POST", path="/members/{id}/cancel-link", tag="members")
def cancel_link_create(ctx: Context, p: ById) -> LinkMade:
    modules.require(ctx, "portal")
    s = ctx.session
    m = _member(s, p.id)
    _leaving(m)
    links.revoke_open(s, "cancel", [m.id])
    made = links.make(s, "cancel", member_id=m.id, days=30)
    return LinkMade(path=f"/cancel#{made.token}", expires_at=made.link.expires_at)


@command("cancel_link_get", "Whether the member has an open cancellation link, since when and until when (the link "
         "itself is shown only when made).", input=ById, output=LinkState, method="GET",
         path="/members/{id}/cancel-link", tag="members")
def cancel_link_get(ctx: Context, p: ById) -> LinkState:
    _member(ctx.session, p.id, change=False)
    link = _open_link(ctx.session, p.id)
    return LinkState(open=link is not None, created_at=link.created_at if link else None,
                     expires_at=link.expires_at if link else None)


@command("cancel_link_revoke", "Stop the member's open cancellation link at once.", input=ById, output=LinkState,
         method="POST", path="/members/{id}/cancel-link/revoke", tag="members")
def cancel_link_revoke(ctx: Context, p: ById) -> LinkState:
    _member(ctx.session, p.id)
    links.revoke_open(ctx.session, "cancel", [p.id])
    return LinkState(open=False, created_at=None, expires_at=None)


# --- the public page -------------------------------------------------------------------------------------------------

class CancelPage(Out):
    club: str
    first_name: str
    outcome: Outcome  # leave: a member until left_on; withdraw: the membership (from joined_on) never begins
    left_on: date | None  # the last day if cancelled today (leave)
    joined_on: date  # when the membership begins or began
    minor: bool  # under 18: a parent or guardian cancels and signs


def _minor(m: Member) -> bool:
    birth = parse(m.birth_date)
    return birth is not None and age_on(birth, today()) < 18


def _page(s: Session, m: Member, outcome: Outcome, left: date | None) -> CancelPage:
    look = club_settings.load(s, "look", club_settings.ClubLook)
    return CancelPage(club=look.name, first_name=m.first_name, outcome=outcome, left_on=left,
                      joined_on=date.fromisoformat(m.joined_on), minor=_minor(m))


def _resolve(ctx: Context, token: str) -> tuple[PersonalLink, Member]:
    s = ctx.session
    if not modules.enabled(s).get("portal"):
        raise CommandError("link_invalid", 404)
    link = links.resolve(s, "cancel", token, ctx.client_ip)
    m = s.get(Member, link.member_id) if link.member_id else None
    if m is None or m.left_on is not None or m.withdrawn_on is not None:  # cancelled another way meanwhile
        raise CommandError("link_invalid", 404)
    return link, m


@command("cancel_page", "What a cancellation link shows (public, with the link's token): the member's first name, "
         "whether a cancellation today ends the membership (and on which day) or withdraws it before it begins, and "
         "whether a parent or guardian signs.", input=links.TokenIn, output=CancelPage, method="POST",
         path="/public/cancel/page", access="link", tag="members", write=False)
def cancel_page(ctx: Context, p: links.TokenIn) -> CancelPage:
    _, m = _resolve(ctx, p.token)
    outcome = outcome_of(m, today())
    return _page(ctx.session, m, outcome, leaving_day(ctx.session, today()) if outcome == "leave" else None)


class CancelSubmit(links.TokenIn):
    signature: documents.SignatureIn
    signed_by: Name  # who signs: the member, or for a child the parent or guardian
    reason: Annotated[str, StringConstraints(max_length=1000)] = ""


def _hash(p: CancelSubmit) -> str:
    return hashlib.sha256(p.model_dump_json(exclude={"token"}).encode()).hexdigest()


@command("cancel_submit", "Cancel the membership through a cancellation link (public, with the link's token), signed "
         "on screen. The link is used up; the cancellation (or withdrawal) is filed as a PDF. The same cancellation "
         "sent again gets the same answer.", input=CancelSubmit, output=CancelPage, method="POST",
         path="/public/cancel/submit", access="link", tag="members")
def cancel_submit(ctx: Context, p: CancelSubmit) -> CancelPage:
    s = ctx.session
    digest = _hash(p)
    try:
        link, m = _resolve(ctx, p.token)
    except CommandError as exc:
        # The same cancellation sent again (the answer to the first send got lost): it arrived, say so.
        used = links.find(s, p.token)
        doc = s.scalar(select(MemberDocument).where(MemberDocument.link_id == used.id,
                                                    MemberDocument.submit_hash == digest)) if used else None
        if exc.code == "link_invalid" and doc is not None and (member := s.get(Member, doc.member_id)):
            outcome: Outcome = "withdraw" if doc.kind == "withdrawal" else "leave"
            ctx.audit_target = str(member.id)
            return _page(s, member, outcome, parse(doc.left_on))
        raise
    links.use(link)  # first: cancelling stops the member's other open links, not this one
    notice = today()
    outcome, left = cancel_membership(s, m, notice, None)
    kind = _kind(outcome)
    at = utcnow()
    pdf = documents.cancellation_pdf(s, m, kind, notice.isoformat(), left.isoformat() if left else None, ctx.lang,
                                     via="link", reason=p.reason, sig=p.signature.model_dump(),
                                     signed_by=p.signed_by, minor=_minor(m), at=at, link_id=link.id)
    doc = documents.store(s, m, kind, pdf, left_on=left.isoformat() if left else None, link_id=link.id,
                          submit_hash=digest)
    ctx.actor = links.actor(link)
    ctx.audit_target = str(m.id)
    _confirm(ctx, m, doc)
    return _page(s, m, outcome, left)
