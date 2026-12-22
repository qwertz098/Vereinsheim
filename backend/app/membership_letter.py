"""The confirmation of a membership, on request (docs/PLAN.md, "E-Mails": "Mitgliedschaftsbestätigung auf Anfrage"): a
letter for a health insurer's bonus programme, an employer or another club.

Made anew each time from what the member list says today and never stored: the club downloads it or sends it by e-mail,
signed on screen if it likes; members fetch it themselves in the members' area (memberarea/pages.py). It says who is a
member since when, earlier memberships, departments, and also what a reader would otherwise get wrong: that the
membership rests now or ends on a day already known. No fees, no groups, no reason for anything.
"""

from datetime import date

from pydantic import BaseModel
from sqlalchemy import delete, or_, select
from sqlalchemy.orm import Session

from . import automails, crypto, documents, letterhead, messages, pdfs
from .archive import check_may_read
from .commands import CommandError, Context, FileResult, NotFound, command
from .dates import shown, today
from .feeruns import fee_settings
from .i18n import LANGUAGES, message
from .members import paused_on, status_of
from .models import Department, Member, MemberDepartment, MessageRecipient, MessageSignature
from .payrequests import postal_address
from .schemas import ById, In, Name, Out

MAIL = "memberproof"  # the kind of `mail_ref`; the number is the member's


class Signed(BaseModel):
    """A signature given on screen: kept only until the e-mail with it is sent."""

    signature: dict
    by: str
    day: str


def _departments(s: Session, m: Member, day: str, lang: str) -> str:
    """The departments on `day`, a line each with the first day."""
    rows = s.execute(select(Department.name, MemberDepartment.joined_on).join(
        MemberDepartment, MemberDepartment.department_id == Department.id).where(
        MemberDepartment.member_id == m.id, MemberDepartment.joined_on <= day,
        or_(MemberDepartment.left_on.is_(None), MemberDepartment.left_on >= day)).order_by(
        Department.sort, Department.name))
    return "\n".join(message("proof_department", lang, name, shown(since, lang)) for name, since in rows)


def render(s: Session, m: Member, lang: str, *, sign: bool, signed: Signed | None = None) -> pdfs.Rendered:
    """`signed`: signed on screen, and true for that day; else `sign`: with a line for the club's signature, or with
    the note that it was made by the computer."""
    day = date.fromisoformat(signed.day) if signed else today()
    status = status_of(m, day)
    if status not in ("active", "leaving", "left"):  # not begun yet, or withdrawn before it began
        raise CommandError("proof_no_member", 409)
    former = status == "left"
    head = letterhead.head(s)
    name = f"{m.first_name} {m.last_name}"
    first, last = shown(m.joined_on, lang), shown(m.left_on, lang) if m.left_on else ""
    says = message("proof_was", lang, head.name, name, first, last) if former \
        else message("proof_is", lang, head.name, name, shown(day.isoformat(), lang))
    rows: list[pdfs.Row] = [("", says), (message("doc_name", lang), name)]
    if m.birth_date:
        rows.append((message("doc_birth_date", lang), shown(m.birth_date, lang)))
    if m.member_no:
        rows.append((message("doc_member_no", lang), m.member_no))
    rows.append((message("proof_since", lang), first))
    if last:
        rows.append((message("doc_left_on", lang), last))
    if m.earlier:
        rows.append((message("proof_earlier", lang), "\n".join(
            f"{shown(x.joined_on, lang)} – {shown(x.left_on, lang)}" for x in m.earlier)))
    if departments := _departments(s, m, m.left_on if former and m.left_on else day.isoformat(), lang):
        rows.append((message("proof_departments", lang), departments))
    if paused_on(m, day):
        d = day.isoformat()
        now = next(x for x in m.pauses if x.first_day <= d and (x.last_day is None or x.last_day >= d))
        rows.append((message("proof_rests", lang),
                     message("proof_rests_until", lang, shown(now.first_day, lang), shown(now.last_day, lang))
                     if now.last_day else message("proof_rests_from", lang, shown(now.first_day, lang))))
    # a letter's address only in the window: without one the person already stands in the text
    window = postal_address(m, lang, fee_settings(s).creditor_country) if head.window else []
    doc = letterhead.document(s, lang, message("proof_title", lang), head_=head, recipient=window,
                              transliteration_note=message("doc_transliterated", lang))
    doc.sections.append(pdfs.Section("", rows))
    if signed:
        sig = documents.signature(signed.signature, lang, signed.by, shown(signed.day, lang))
        assert sig is not None  # noqa: S101 - SignatureIn holds one
        doc.sections.append(pdfs.Section(message("proof_for_club", lang, head.name), signatures=[sig],
                                         keep_together=True))
    elif sign:
        line = "\n\n" + "_" * 40  # room to write by hand above the line
        doc.sections.append(pdfs.Section(message("proof_for_club", lang, head.name), [
            (message("proof_place_date", lang), line), (message("doc_signature", lang), line)], keep_together=True))
    else:
        doc.sections.append(pdfs.Section("", [("", message("proof_no_signature", lang))]))
    return pdfs.render(doc)


def file_name(m: Member, lang: str) -> str:
    return f"{message('proof_file', lang)}-{m.member_no or m.id}.pdf"


def result(s: Session, m: Member, lang: str, *, sign: bool, signed: Signed | None = None) -> FileResult:
    data = render(s, m, lang, sign=sign, signed=signed).data
    return FileResult(data, "application/pdf", "", filename=file_name(m, lang), headers={"Cache-Control": "no-store"})


# --- by e-mail -------------------------------------------------------------------------------------------------------

def _mail(s: Session, member_id: int, lang: str, name: str) -> automails.Mail:
    m = s.get_one(Member, member_id)
    subject, text, _ = automails.text(s, f"{MAIL}:{member_id}", lang, name, "proof_mail")
    kept = s.scalar(select(MessageSignature.signature_enc).select_from(MessageRecipient).outerjoin(  # this e-mail's own
        MessageSignature, MessageSignature.recipient_id == MessageRecipient.id).where(
        MessageRecipient.mail_ref == f"{MAIL}:{member_id}", MessageRecipient.status == "sending")
        .order_by(MessageRecipient.id.desc()).limit(1))
    signed = Signed.model_validate_json(crypto.decrypt(kept)) if kept else None
    pdf = render(s, m, lang, sign=False, signed=signed).data
    return subject, text, [(file_name(m, lang), "application/pdf", pdf)]


def _gone(s: Session, member_id: int) -> str:
    """Left since it was queued, or sent again from the log much later."""
    m = s.get(Member, member_id)
    return "" if m is not None and status_of(m, today()) in ("active", "leaving") else "removed"


def _done(s: Session, member_id: int, sent: bool) -> None:
    """Sent: the signature is not needed any more. What failed keeps it for "Continue sending"."""
    if sent:
        s.execute(delete(MessageSignature).where(MessageSignature.recipient_id.in_(select(MessageRecipient.id).where(
            MessageRecipient.mail_ref == f"{MAIL}:{member_id}", MessageRecipient.status == "sent"))))


messages.MAIL_BUILDERS[MAIL] = (_mail, _gone)
messages.MAIL_DONE[MAIL] = _done


def _recipient(s: Session, m: Member) -> automails.To | None:
    """Members of today only: the message log refuses who was archived, and former ones are written to by hand."""
    if m.archived_on is not None or not messages.can_mail(s) or status_of(m, today()) not in ("active", "leaving"):
        return None
    return automails.recipient(m)


# --- commands --------------------------------------------------------------------------------------------------------

def _member(ctx: Context, member_id: int) -> Member:
    m = ctx.session.get(Member, member_id)
    if m is None:
        raise NotFound()
    check_may_read(ctx, m)
    return m


def _lang(ctx: Context, m: Member) -> str:
    return m.language if m.language in LANGUAGES else ctx.lang


@command("member_proof", "The confirmation of a membership as PDF, in the member's language, with a line for the "
         "club's signature: since when, earlier memberships, departments, whether it rests or ends. For a former "
         "member from when to when. Made anew each time and not stored; written to the audit log.", input=ById,
         output=None, method="GET", path="/members/{id}/proof", tag="members", right="members", audit=True)
def member_proof(ctx: Context, p: ById) -> FileResult:
    m = _member(ctx, p.id)
    return result(ctx.session, m, _lang(ctx, m), sign=True)


class SignIn(In):
    id: int
    signature: documents.SignatureIn
    signed_by: Name  # who signs for the club


def _signed(p: SignIn) -> Signed:
    return Signed(signature=p.signature.model_dump(), by=p.signed_by, day=today().isoformat())


@command("member_proof_signed", "The confirmation of a membership as PDF, signed on screen for the club. Neither the "
         "PDF nor the signature is stored; written to the audit log.", input=SignIn, output=None, method="POST",
         path="/members/{id}/proof", tag="members", right="members", write=False, audit=True)
def member_proof_signed(ctx: Context, p: SignIn) -> FileResult:
    m = _member(ctx, p.id)
    return result(ctx.session, m, _lang(ctx, m), sign=True, signed=_signed(p))


class ProofTo(Out):
    name: str  # who would get it by e-mail; "" nobody: no e-mails, no address, or no member today
    email: str


@command("member_proof_to", "Who would get the confirmation of this membership by e-mail: the member, or a minor's "
         "guardian; empty where no e-mail can go out.", input=ById, output=ProofTo, method="GET",
         path="/members/{id}/proof/mail", tag="members", right="members")
def member_proof_to(ctx: Context, p: ById) -> ProofTo:
    to = _recipient(ctx.session, _member(ctx, p.id))
    return ProofTo(name=to.name if to else "", email=to.email if to else "")


class ProofMailIn(In):
    id: int
    signature: documents.SignatureIn | None = None  # signed on screen; else it says that it is valid without
    signed_by: Name | None = None


@command("member_proof_mail", "Send the confirmation of a membership by e-mail as PDF to the member, or a minor's "
         "guardian: signed on screen, or with the note that it is valid without a signature. A signature is kept "
         "encrypted until the e-mail is sent.", input=ProofMailIn, output=ProofTo, method="POST",
         path="/members/{id}/proof/mail", tag="members", right="members")
def member_proof_mail(ctx: Context, p: ProofMailIn) -> ProofTo:
    to = _recipient(ctx.session, _member(ctx, p.id))
    if to is None:
        raise CommandError("proof_nobody", 409)
    kept = ""
    if p.signature is not None:
        if p.signed_by is None:
            raise CommandError("signer_required", 400)
        signed = _signed(SignIn(id=p.id, signature=p.signature, signed_by=p.signed_by))
        kept = crypto.encrypt(signed.model_dump_json())
    if not automails.queue(ctx, MAIL, "automail_log_proof", [(to, p.id)], signature=kept):
        raise CommandError("proof_waiting", 409)
    return ProofTo(name=to.name, email=to.email)
