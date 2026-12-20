"""Signed documents of a member (step 4c): the application with the SEPA mandate, and the cancellation. Each is a PDF in
the file store (encrypted: it holds personal data), listed on the member.

The club always starts them (Kristian, 2026-12-20: "Anträge, Kündigungen ... Werden immer vom Verein ausgelöst"):
by a personal link the member opens (sign-up portal, cancellation link) or by entering it itself.
"""

import base64
from datetime import date, timedelta
from typing import Annotated, Literal

from pydantic import Field, StringConstraints, model_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from . import crypto, filestore, iban, links, modules, pdfs
from . import settings as club_settings
from .commands import CommandError, Context, FileResult, NotFound, command
from .dates import today
from .i18n import message
from .models import Member, MemberDocument, StoredFile, utcnow
from .schemas import ById, In, Out

DocumentKind = Literal["application", "cancellation"]


# --- the signature ---------------------------------------------------------------------------------------------------

Point = tuple[Annotated[float, Field(ge=0, le=1)], Annotated[float, Field(ge=0, le=1)]]


class SignatureIn(In):
    """A signature drawn on screen: strokes of points, each 0..1 of the pad's width and height."""

    strokes: list[Annotated[list[Point], Field(min_length=1, max_length=2000)]] = Field(min_length=1, max_length=300)
    ratio: float = Field(ge=0.5, le=8)  # width / height of the pad

    @model_validator(mode="after")
    def _size(self) -> "SignatureIn":
        if sum(len(s) for s in self.strokes) > 20000:
            raise ValueError("too many points")
        if sum(len(s) for s in self.strokes) < 5:
            raise ValueError("the signature is empty")
        return self


def signature(sig: dict | None, signed_by: str, signed_at: str) -> pdfs.Signature | None:
    if not sig:
        return None
    return pdfs.Signature(strokes=[[(x, y) for x, y in s] for s in sig["strokes"]], ratio=sig["ratio"],
                          signed_by=signed_by, signed_at=signed_at)


# --- texts -----------------------------------------------------------------------------------------------------------

def t(lang: str, key: str, *args: object) -> str:
    return message(f"doc_{key}", lang, *args)


def _day(iso: str | None, lang: str) -> str:
    if not iso:
        return "–"
    y, m, d = iso[:10].split("-")
    return f"{d}.{m}.{y}" if lang == "de" else f"{m}/{d}/{y}"


def _base(s: Session, title: str, lang: str) -> pdfs.Document:
    look = club_settings.load(s, "look", club_settings.ClubLook)
    logo = club_settings.load(s, "logo", club_settings.Logo)
    return pdfs.Document(title=title, club=look.name, logo=base64.b64decode(logo.data) if logo.data else None,
                         logo_type=logo.media_type, footer=t(lang, "footer", look.name, _day(utcnow(), lang)))


# --- storing ---------------------------------------------------------------------------------------------------------

def store(s: Session, member: Member, kind: DocumentKind, title: str, data: bytes) -> MemberDocument:
    name = f"{kind}-{member.member_no or member.id}-{today().isoformat()}.pdf"
    stored = filestore.store().save(s, name, "application/pdf", data, encrypt=True, owner=f"member:{member.id}")
    doc = MemberDocument(member_id=member.id, kind=kind, title=title, file_id=stored.id)
    s.add(doc)
    s.flush()
    return doc


def forget_member(s: Session, member_id: int) -> None:
    """Delete a member's documents with their files (the member is being deleted)."""
    for doc in s.scalars(select(MemberDocument).where(MemberDocument.member_id == member_id)):
        row = s.get(StoredFile, doc.file_id)
        s.delete(doc)
        s.flush()
        if row is not None:
            filestore.delete(s, row)


# --- the application -------------------------------------------------------------------------------------------------

def application_pdf(s: Session, member: Member, data: dict, created_at: str, texts: list[tuple[str, int, bool]],
                    mandate_text: str, lang: str) -> bytes:
    """The application as the person sent it: person, contacts, mandate, answers, signature."""
    p = data["person"]
    doc = _base(s, t(lang, "application_title"), lang)
    doc.sections.append((t(lang, "person"), [
        (t(lang, "name"), f"{p['first_name']} {p['last_name']}"),
        (t(lang, "member_no"), member.member_no or ""),
        (t(lang, "birth_date"), _day(p.get("birth_date"), lang)),
        (t(lang, "address"), ", ".join(x for x in (p.get("street", ""),
                                                   f"{p.get('postcode', '')} {p.get('city', '')}".strip(),
                                                   p.get("country", "")) if x)),
        (t(lang, "contact"), " · ".join(x for x in (p.get("phone", ""), p.get("email", "")) if x)),
        (t(lang, "joined_on"), _day(member.joined_on, lang)),
    ]))
    for c in p.get("contacts", []):
        doc.sections[-1][1].append((t(lang, f"contact_{c['kind']}"),
                                    " · ".join(x for x in (c["name"], c.get("phone", ""), c.get("email", "")) if x)))
    if data.get("whatsapp"):
        doc.sections[-1][1].append((t(lang, "whatsapp"), t(lang, "whatsapp_yes")))
    if data.get("iban") and data.get("mandate_agreed"):
        doc.sections.append((t(lang, "mandate"), [
            (t(lang, "account_holder"), data.get("account_holder", "")),
            (t(lang, "iban"), iban.grouped(iban.normalise(data["iban"]))),
            (t(lang, "mandate_ref"), member.mandate_ref or ""),
            (t(lang, "signed_on"), _day(created_at, lang)),
            ("", mandate_text),
        ]))
    if texts:
        doc.sections.append((t(lang, "consents"), [
            (f"{title} ({t(lang, 'version', version)})", t(lang, "agreed" if agreed else "declined"))
            for title, version, agreed in texts]))
    signer = data.get("declared_by") or f"{p['first_name']} {p['last_name']}"
    doc.signature = signature(data.get("signature"), signer, _day(created_at, lang))
    if doc.signature is None:
        doc.sections.append((t(lang, "signature"), [("", t(lang, "no_signature"))]))
    return pdfs.render(doc)


# --- cancellation ----------------------------------------------------------------------------------------------------

def leaving_day(s: Session, notice_on: date) -> date:
    """The last day of membership for a notice received on `notice_on`: by the fee rules when the fees module is on,
    else the end of that month."""
    if modules.enabled(s).get("fees"):
        from . import fees
        from .feeruns import fee_settings

        f = fee_settings(s)
        return fees.earliest_leaving(notice_on, f.period_months, f.notice_weeks, f.year_start_month)
    first_next = (notice_on.replace(day=1) + timedelta(days=32)).replace(day=1)
    return first_next - timedelta(days=1)


def _cancel(s: Session, m: Member, notice_on: date, left_on: date) -> None:
    if m.left_on is not None and m.left_on <= left_on.isoformat():
        raise CommandError("already_leaving", 409, m.left_on)
    if left_on.isoformat() < m.joined_on or notice_on.isoformat() < m.joined_on:
        raise CommandError("left_before_joined", 400)
    m.notice_on, m.left_on = notice_on.isoformat(), left_on.isoformat()
    for d in m.departments:  # leaving the club ends every department membership with it
        if d.left_on is None or d.left_on > m.left_on:
            d.left_on = m.left_on


def cancellation_pdf(s: Session, m: Member, notice_on: date, left_on: date, how: str, by: str,
                     reason: str, sig: dict | None, lang: str) -> bytes:
    doc = _base(s, t(lang, "cancellation_title"), lang)
    rows = [(t(lang, "name"), f"{m.first_name} {m.last_name}"), (t(lang, "member_no"), m.member_no or ""),
            (t(lang, "birth_date"), _day(m.birth_date, lang)),
            (t(lang, "notice_on"), _day(notice_on.isoformat(), lang)),
            (t(lang, "left_on"), _day(left_on.isoformat(), lang)), (t(lang, "received"), t(lang, f"via_{how}"))]
    if by:
        rows.append((t(lang, "recorded_by"), by))
    if reason:
        rows.append((t(lang, "reason"), reason))
    doc.sections.append((t(lang, "cancellation"), rows))
    doc.signature = signature(sig, f"{m.first_name} {m.last_name}", _day(notice_on.isoformat(), lang))
    return pdfs.render(doc)


class CancelIn(In):
    id: int
    notice_on: date  # when the cancellation reached the club
    left_on: date | None = None  # default: the earliest possible day
    via: Literal["letter", "email", "oral"] = "letter"
    reason: Annotated[str, StringConstraints(max_length=1000)] = ""


class DocumentOut(Out):
    id: int
    kind: DocumentKind
    title: str
    created_at: str


class DocumentList(Out):
    items: list[DocumentOut]


def _doc_out(d: MemberDocument) -> DocumentOut:
    return DocumentOut(id=d.id, kind=d.kind, title=d.title, created_at=d.created_at)


def _member(s: Session, member_id: int) -> Member:
    m = s.get(Member, member_id)
    if m is None:
        raise NotFound()
    return m


@command("member_cancel", "Enter a cancellation the club received (letter, e-mail, orally): sets the notice day and "
         "the last day (default: the earliest by the notice rules) and files the cancellation as a PDF.",
         input=CancelIn, output=DocumentOut, method="POST", path="/members/{id}/cancel", tag="members")
def member_cancel(ctx: Context, p: CancelIn) -> DocumentOut:
    s = ctx.session
    m = _member(s, p.id)
    left = p.left_on or leaving_day(s, p.notice_on)
    _cancel(s, m, p.notice_on, left)
    pdf = cancellation_pdf(s, m, p.notice_on, left, p.via, ctx.actor.removeprefix("admin:"), p.reason, None, ctx.lang)
    return _doc_out(store(s, m, "cancellation", t(ctx.lang, "cancellation_title"), pdf))


class LinkMade(Out):
    path: str  # /cancel#<token>: shown only now
    expires_at: str | None


@command("cancel_link_create", "Make a personal link with which a member cancels their membership and signs on "
         "screen (valid 30 days, usable once). Older open links of the member stop working.", input=ById,
         output=LinkMade, method="POST", path="/members/{id}/cancel-link", tag="members")
def cancel_link_create(ctx: Context, p: ById) -> LinkMade:
    modules.require(ctx, "portal")
    s = ctx.session
    m = _member(s, p.id)
    if m.left_on is not None:
        raise CommandError("already_leaving", 409, m.left_on)
    links.revoke_open(s, "cancel", [m.id])
    made = links.make(s, "cancel", member_id=m.id, days=30)
    return LinkMade(path=f"/cancel#{made.token}", expires_at=made.link.expires_at)


class CancelPage(Out):
    club: str
    first_name: str
    left_on: date  # the last day if cancelled today


@command("cancel_page", "What a cancellation link shows (public, with the link's token): the member's first name and "
         "the last day of membership if they cancel today.", input=links.TokenIn, output=CancelPage, method="POST",
         path="/public/cancel/page", access="link", tag="members", write=False)
def cancel_page(ctx: Context, p: links.TokenIn) -> CancelPage:
    s = ctx.session
    if not modules.enabled(s).get("portal"):
        raise CommandError("link_invalid", 404)
    link = links.resolve(s, "cancel", p.token, ctx.client_ip)
    m = s.get(Member, link.member_id) if link.member_id else None
    if m is None:
        raise CommandError("link_invalid", 404)
    look = club_settings.load(s, "look", club_settings.ClubLook)
    return CancelPage(club=look.name, first_name=m.first_name, left_on=leaving_day(s, today()))


class CancelSubmit(links.TokenIn):
    signature: SignatureIn
    reason: Annotated[str, StringConstraints(max_length=1000)] = ""


@command("cancel_submit", "Cancel the membership through a cancellation link (public, with the link's token), signed "
         "on screen. The link is used up; the cancellation is filed as a PDF.", input=CancelSubmit,
         output=CancelPage, method="POST", path="/public/cancel/submit", access="link", tag="members")
def cancel_submit(ctx: Context, p: CancelSubmit) -> CancelPage:
    s = ctx.session
    if not modules.enabled(s).get("portal"):
        raise CommandError("link_invalid", 404)
    link = links.resolve(s, "cancel", p.token, ctx.client_ip)
    m = s.get(Member, link.member_id) if link.member_id else None
    if m is None:
        raise CommandError("link_invalid", 404)
    notice = today()
    left = leaving_day(s, notice)
    _cancel(s, m, notice, left)
    pdf = cancellation_pdf(s, m, notice, left, "link", "", p.reason, p.signature.model_dump(), ctx.lang)
    store(s, m, "cancellation", t(ctx.lang, "cancellation_title"), pdf)
    links.use(link)
    ctx.actor = links.actor(link)
    look = club_settings.load(s, "look", club_settings.ClubLook)
    return CancelPage(club=look.name, first_name=m.first_name, left_on=left)


# --- the member's documents ------------------------------------------------------------------------------------------

@command("member_documents", "A member's signed documents (application, cancellation), the newest first.", input=ById,
         output=DocumentList, method="GET", path="/members/{id}/documents", tag="members")
def member_documents(ctx: Context, p: ById) -> DocumentList:
    _member(ctx.session, p.id)
    rows = ctx.session.scalars(select(MemberDocument).where(MemberDocument.member_id == p.id)
                               .order_by(MemberDocument.id.desc()))
    return DocumentList(items=[_doc_out(d) for d in rows])


class DocumentRef(In):
    id: int  # the member
    document_id: int


@command("member_document_file", "One signed document as PDF. Every download is written to the audit log.",
         input=DocumentRef, output=None, method="GET", path="/members/{id}/documents/{document_id}", tag="members",
         audit=True)
def member_document_file(ctx: Context, p: DocumentRef) -> FileResult:
    s = ctx.session
    doc = s.get(MemberDocument, p.document_id)
    if doc is None or doc.member_id != p.id:
        raise NotFound()
    row = s.get(StoredFile, doc.file_id)
    if row is None:
        raise NotFound()
    try:
        data = filestore.read(row)
    except crypto.InvalidToken as exc:
        raise CommandError("data_key_wrong", 500) from exc
    except FileNotFoundError as exc:
        raise CommandError("file_missing", 500, row.name) from exc
    return FileResult(data, "application/pdf", row.sha256[:16], filename=row.name)


def answers_for_pdf(answers: list) -> list[tuple[str, int, bool]]:
    return [(a.title, a.version, a.agreed) for a in answers]

