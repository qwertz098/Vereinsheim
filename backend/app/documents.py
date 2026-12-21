"""Signed documents of a member (step 4c): the application with the SEPA mandate, and the cancellation (or the
withdrawal before the membership began). This module renders them as PDF and stores them in the file store (encrypted:
they hold personal data); the membership changes are in members.py, the cancellation commands in cancellation.py.

The club always starts them (Kristian, 2026-12-20: "Anträge, Kündigungen ... Werden immer vom Verein ausgelöst"):
by a personal link the member opens (sign-up portal, cancellation link) or by entering it itself.

What a PDF says is what the person declared: the declarations, the mandate with the creditor's data, the WhatsApp
wording as shown, and how and when it was signed. These texts are a developer's reading of what such a record needs,
not legal advice; the user guide says so.
"""

import base64
import math
import re
from typing import Annotated, Literal

from pydantic import Field, StringConstraints, model_validator
from pydantic_core import PydanticCustomError
from sqlalchemy import select
from sqlalchemy.orm import Session

from . import crypto, filestore, iban, pdfs
from . import settings as club_settings
from .commands import CommandError, Context, FileResult, NotFound, command
from .dates import shown, shown_time, today
from .feeruns import creditor_address, fee_settings
from .i18n import message
from .models import Member, MemberDocument, StoredFile
from .schemas import ById, In, Out

DocumentKind = Literal["application", "cancellation", "withdrawal"]


# --- the signature ---------------------------------------------------------------------------------------------------

Coord = Annotated[float, Field(ge=0, le=1)]
MAX_POINTS = 5000


def signature_problem(strokes: list[list[tuple[float, float]]], ratio: float) -> str | None:
    """Why drawn strokes are no signature, or None. The same rule is in the web app (signature.ts): at least two
    distinct points, and wider or taller than a tenth of the pad's width or a path longer than 0.3 of it (a dot or a
    tiny scribble is not a signature)."""
    points = [p for s in strokes for p in s]
    if len(set(points)) < 2:
        return "signature_empty"
    xs, ys = [x for x, _ in points], [y / ratio for _, y in points]  # in units of the pad's width
    extent = max(max(xs) - min(xs), max(ys) - min(ys))
    length = sum(math.dist((a[0], a[1] / ratio), (b[0], b[1] / ratio))
                 for s in strokes for a, b in zip(s, s[1:], strict=False))
    if extent <= 0.1 and length <= 0.3:
        return "signature_small"
    return None


class SignatureIn(In):
    """A signature drawn on screen: strokes of points, each 0..1 of the pad's width and height (rounded to 3 places).
    Who cannot draw types their name instead and confirms that it stands for their signature."""

    strokes: list[Annotated[list[tuple[Coord, Coord]], Field(min_length=1, max_length=2000)]] = Field(
        default=[], max_length=300)
    ratio: float = Field(default=3, ge=1, le=6)  # width / height of the pad
    typed: Annotated[str, StringConstraints(strip_whitespace=True, max_length=200)] = ""
    typed_confirmed: bool = False

    @model_validator(mode="after")
    def _check(self) -> "SignatureIn":
        self.strokes = [[(round(x, 3), round(y, 3)) for x, y in s] for s in self.strokes]
        if self.typed:
            if self.strokes:
                raise PydanticCustomError("vh_signature_both", "drawn and typed at once")
            if not self.typed_confirmed:
                raise PydanticCustomError("vh_signature_unconfirmed", "the typed name is not confirmed")
            return self
        if sum(len(s) for s in self.strokes) > MAX_POINTS:
            raise PydanticCustomError("vh_signature_long", "too many points")
        if problem := signature_problem(self.strokes, self.ratio):
            raise PydanticCustomError(f"vh_{problem}", "not a signature")
        return self


def signature(sig: dict | None, lang: str, signed_by: str, signed_at: str, caption: str = "") -> pdfs.Signature | None:
    if not sig:
        return None
    typed = sig.get("typed") or ""
    return pdfs.Signature(strokes=[[(x, y) for x, y in s] for s in sig.get("strokes", [])],
                          ratio=sig.get("ratio", 3), signed_by=signed_by, signed_at=signed_at, caption=caption,
                          typed=typed, typed_note=t(lang, "typed_note") if typed else "")


# --- texts -----------------------------------------------------------------------------------------------------------

def t(lang: str, key: str, *args: object) -> str:
    """A text of the documents; a club name ending in a full stop ("e.V.") does not get a second one."""
    return re.sub(r"\.\.(?=\s|$)", ".", message(f"doc_{key}", lang, *args))


def letterhead_logo(s: Session) -> bytes | None:
    """The club's logo as a raster picture: the logo itself when it is PNG or JPEG, else the square icon the web app
    drew from it (an SVG or WebP logo cannot go into the PDF)."""
    for key in ("logo", "icon"):
        pic = club_settings.load(s, key, club_settings.Logo)
        if pic.data and pic.media_type in ("image/png", "image/jpeg"):
            return base64.b64decode(pic.data)
    return None


def _base(s: Session, kind: DocumentKind, lang: str) -> pdfs.Document:
    look = club_settings.load(s, "look", club_settings.ClubLook)
    return pdfs.Document(title=t(lang, f"{kind}_title"), club=look.name, logo=letterhead_logo(s),
                         footer=t(lang, "footer", look.name, shown(today(), lang)),
                         transliteration_note=t(lang, "transliterated"))


def _evidence(lang: str, at: str, link_id: int | None) -> list[pdfs.Row]:
    rows = [(t(lang, "signed_at"), shown_time(at, lang)), (t(lang, "way"), t(lang, "via_link"))]
    if link_id:
        rows.append((t(lang, "link"), f"#{link_id}"))
    return rows


# --- storing ---------------------------------------------------------------------------------------------------------

def store(s: Session, member: Member, kind: DocumentKind, rendered: pdfs.Rendered, *, left_on: str | None = None,
          link_id: int | None = None, submit_hash: str | None = None) -> MemberDocument:
    name = f"{kind}-{member.member_no or member.id}-{today().isoformat()}.pdf"
    stored = filestore.store().save(s, name, "application/pdf", rendered.data, encrypt=True,
                                    owner=f"member:{member.id}")
    doc = MemberDocument(member_id=member.id, kind=kind, file_id=stored.id, left_on=left_on, link_id=link_id,
                         submit_hash=submit_hash, transliterated=rendered.transliterated)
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

def application_pdf(s: Session, member: Member, data: dict, created_at: str, link_id: int | None,
                    texts: list[tuple[str, int, bool]]) -> pdfs.Rendered:
    """The application as the person sent it, in the language they used: person, contacts, mandate with the
    account holder's signature, answers, WhatsApp wording, the declaration and the signature."""
    lang = data.get("lang") or "en"
    p = data["person"]
    name = f"{p['first_name']} {p['last_name']}"
    minor = bool(data.get("minor"))
    signer = data.get("signed_by") or name
    place = data.get("place") or p.get("city", "")
    day = shown(created_at[:10], lang)
    signed_at = f"{day}, {place}" if place else day
    look = club_settings.load(s, "look", club_settings.ClubLook)
    doc = _base(s, "application", lang)
    person = pdfs.Section(t(lang, "person"), [
        (t(lang, "name"), name),
        (t(lang, "member_no"), member.member_no or ""),
        (t(lang, "birth_date"), shown(p.get("birth_date"), lang)),
        (t(lang, "address"), ", ".join(x for x in (p.get("street", ""),
                                                   f"{p.get('postcode', '')} {p.get('city', '')}".strip(),
                                                   p.get("country", "")) if x)),
        (t(lang, "contact"), " · ".join(x for x in (p.get("phone", ""), p.get("email", "")) if x)),
        (t(lang, "joined_on"), shown(member.joined_on, lang)),
    ])
    for c in p.get("contacts", []):
        person.rows.append((t(lang, f"contact_{c['kind']}"),
                            " · ".join(x for x in (c["name"], c.get("phone", ""), c.get("email", "")) if x)))
    if data.get("message"):
        person.rows.append((t(lang, "message"), data["message"]))
    doc.sections.append(person)
    holder_signed = False
    if data.get("iban") and data.get("mandate_agreed"):
        creditor = data.get("creditor") or {}
        mandate = pdfs.Section(t(lang, "mandate"), [
            (t(lang, "creditor"), creditor.get("name", "")),
            (t(lang, "creditor_address"), creditor.get("address", "")),
            (t(lang, "creditor_id"), creditor.get("id", "")),
            (t(lang, "payment_type"), t(lang, "recurring")),
            (t(lang, "mandate_ref"), member.mandate_ref or ""),
            (t(lang, "account_holder"), data.get("account_holder", "")),
            (t(lang, "iban"), iban.grouped(iban.normalise(data["iban"]))),
            (t(lang, "signed_on"), signed_at),
            ("", data.get("mandate_text", "")),
        ], keep_together=True)
        if data.get("holder_signature") and not data.get("holder_is_signer", True):
            holder_signed = True
            mandate.signatures.append(signature(data["holder_signature"], lang, data.get("account_holder", ""),
                                                signed_at, t(lang, "holder_signature")))  # type: ignore[arg-type]
        doc.sections.append(mandate)
    elif data.get("payment_text"):  # no direct debit: the agreement to pay by transfer, with the account if given
        payment = pdfs.Section(t(lang, "payment"), [(t(lang, "payment_method"), t(lang, "method_transfer"))],
                               keep_together=True)
        if data.get("iban") or data.get("account_details"):
            payment.rows.append((t(lang, "account_holder"), data.get("account_holder", "")))
            payment.rows.append((t(lang, "iban"), iban.grouped(iban.normalise(data["iban"]))) if data.get("iban")
                                else (t(lang, "account_details"), data["account_details"]))
        payment.rows.append(("", data["payment_text"]))
        doc.sections.append(payment)
    if texts:
        doc.sections.append(pdfs.Section(t(lang, "consents"), [
            (f"{title} ({t(lang, 'version', version)})", t(lang, "agreed" if agreed else "declined"))
            for title, version, agreed in texts]))
    if data.get("whatsapp"):
        doc.sections.append(pdfs.Section(t(lang, "whatsapp"), [
            ("", data.get("whatsapp_text") or t(lang, "whatsapp_yes")),
            (t(lang, "whatsapp_phone"), data.get("whatsapp_phone", "")),
        ]))
    declaration = [t(lang, "declare_application_minor", look.name, name) if minor
                   else t(lang, "declare_application", look.name)]
    if data.get("iban") and data.get("mandate_agreed"):
        declaration.append(t(lang, "declare_covers_holder" if holder_signed else "declare_covers_mandate"))
    else:
        declaration.append(t(lang, "declare_covers"))
    last = pdfs.Section(t(lang, "declaration"), [("", x) for x in declaration], keep_together=True)
    last.rows += _evidence(lang, created_at, link_id)
    sig = signature(data.get("signature"), lang, signer, signed_at, t(lang, "for", name) if minor else "")
    if sig is None:
        last.rows.append(("", t(lang, "no_signature")))
    else:
        last.signatures.append(sig)
    doc.sections.append(last)
    return pdfs.render(doc)


# --- cancellation ----------------------------------------------------------------------------------------------------

def cancellation_pdf(s: Session, m: Member, kind: DocumentKind, notice_on: str, left_on: str | None, lang: str, *,
                     via: str, recorded_by: str = "", reason: str = "", sig: dict | None = None,
                     signed_by: str = "", minor: bool = False, at: str = "",
                     link_id: int | None = None) -> pdfs.Rendered:
    """A cancellation (or withdrawal before the start): to whom, who, what was declared and how it reached the
    club; through a link with the declaration, the signature and when it was signed."""
    look = club_settings.load(s, "look", club_settings.ClubLook)
    name = f"{m.first_name} {m.last_name}"
    doc = _base(s, kind, lang)
    to = ", ".join(x for x in (look.name, creditor_address(fee_settings(s))) if x)
    doc.sections.append(pdfs.Section(t(lang, "addressee"), [(t(lang, "to"), to)]))
    doc.sections.append(pdfs.Section(t(lang, "person"), [
        (t(lang, "name"), name), (t(lang, "member_no"), m.member_no or ""),
        (t(lang, "birth_date"), shown(m.birth_date, lang))]))
    rows = [(t(lang, "notice_on"), shown(notice_on, lang))]
    if kind == "withdrawal":
        rows.append(("", t(lang, "withdrawal_effect", shown(m.joined_on, lang))))
    else:
        rows.append((t(lang, "left_on"), shown(left_on, lang)))
    rows.append((t(lang, "received"), t(lang, f"via_{via}")))
    if recorded_by:
        rows.append((t(lang, "recorded_by"), recorded_by))
    if reason:
        rows.append((t(lang, "reason"), reason))
    doc.sections.append(pdfs.Section(t(lang, kind), rows))
    if sig is not None:
        key = f"declare_{kind}" + ("_minor" if minor else "")
        last = pdfs.Section(t(lang, "declaration"), [("", t(lang, key, look.name, name, shown(m.joined_on, lang)))],
                            keep_together=True)
        last.rows += _evidence(lang, at, link_id)
        signed = signature(sig, lang, signed_by or name, shown(at[:10], lang), t(lang, "for", name) if minor else "")
        last.signatures.append(signed)  # type: ignore[arg-type]
        doc.sections.append(last)
    return pdfs.render(doc)


# --- the member's documents ------------------------------------------------------------------------------------------

class DocumentOut(Out):
    id: int
    kind: DocumentKind  # the web app names it in the reader's language
    created_at: str
    transliterated: bool  # a name in a script the PDF font lacks was printed transliterated: check the original
    withdrawn_at: str | None  # a cancellation taken back
    withdrawn_by: str


class DocumentList(Out):
    items: list[DocumentOut]


def doc_out(d: MemberDocument) -> DocumentOut:
    return DocumentOut(id=d.id, kind=d.kind, created_at=d.created_at,
                       transliterated=d.transliterated, withdrawn_at=d.withdrawn_at, withdrawn_by=d.withdrawn_by)


@command("member_documents", "A member's signed documents (application, cancellation, withdrawal), the newest first.",
         input=ById, output=DocumentList, method="GET", path="/members/{id}/documents", tag="members")
def member_documents(ctx: Context, p: ById) -> DocumentList:
    from .archive import check_may_read

    if (m := ctx.session.get(Member, p.id)) is None:
        raise NotFound()
    check_may_read(ctx, m)
    rows = ctx.session.scalars(select(MemberDocument).where(MemberDocument.member_id == p.id)
                               .order_by(MemberDocument.id.desc()))
    return DocumentList(items=[doc_out(d) for d in rows])


class DocumentRef(In):
    id: int  # the member
    document_id: int


@command("member_document_file", "One signed document as PDF. Every download is written to the audit log.",
         input=DocumentRef, output=None, method="GET", path="/members/{id}/documents/{document_id}", tag="members",
         audit=True)
def member_document_file(ctx: Context, p: DocumentRef) -> FileResult:
    s = ctx.session
    ctx.audit_target = f"{p.id}/{p.document_id}"
    doc = s.get(MemberDocument, p.document_id)
    if doc is None or doc.member_id != p.id:
        raise NotFound()
    from .archive import check_may_read

    check_may_read(ctx, s.get(Member, p.id))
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
