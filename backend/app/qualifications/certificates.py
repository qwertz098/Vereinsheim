"""Extended police certificates (§ 72a SGB VIII, § 30a BZRG) and self-declarations: only the board and the child
protection officer (right "qualifications.certificates"). The club notes what § 72a (5) allows and nothing else: that
a certificate was seen, its date of issue, when and by whom, and whether it had relevant entries; never the
certificate, a copy or anything of its content. Plus what each person needs (set by hand or from their groups) and the
invitation letter that asks for a certificate and confirms the activity for the free application."""

from datetime import date
from typing import Literal

from pydantic import Field
from sqlalchemy import delete, select

from .. import letterhead, pdfs
from .. import settings as club_settings
from ..archive import check_not_archived
from ..commands import CommandError, Context, FileResult, NotFound, command
from ..dates import shown, today
from ..feeruns import fee_settings
from ..i18n import message
from ..models import Member, SportGroup
from ..payrequests import postal_address
from ..schemas import ById, In, Line, Ok
from . import core, rules
from .admin import CertificateOut, PersonDetail, PersonIn, qualification_person
from .models import QualCertificate, QualPerson, QualReminder

TAG = core.TAG
RIGHT = core.CERT_RIGHT


def _member(ctx: Context, member_id: int) -> Member:
    m = ctx.session.get(Member, member_id)
    if m is None:
        raise NotFound()
    return m


class CertificateIn(In):
    member_id: int
    kind: Literal["certificate", "declaration"] = "certificate"
    issued_on: date | None = None  # the certificate's date of issue (not for a declaration)
    seen_on: date | None = None  # seen (a declaration: signed); left out: today
    seen_by: Line = Field(min_length=1)  # who saw it (a name, not an account)
    clear: bool = True  # no relevant entries (§ 72a (1) SGB VIII)


@command("qualification_certificate_save", "Note that an extended police certificate was seen (date of issue, when, "
         "by whom, whether it had relevant entries) or that a self-declaration was signed. Never the certificate or "
         "its content. A certificate older than the setting (three months) when seen is refused.",
         input=CertificateIn, output=CertificateOut, method="POST", path="/qualifications/certificates", tag=TAG,
         right=RIGHT)
def qualification_certificate_save(ctx: Context, p: CertificateIn) -> CertificateOut:
    s = core.require(ctx)
    m = _member(ctx, p.member_id)
    check_not_archived(m)
    cfg = core.load_settings(s)
    seen = p.seen_on or today()
    if seen > today():
        raise CommandError("qual_seen_future", 400)
    if p.kind == "certificate":
        if p.issued_on is None:
            raise CommandError("qual_issued_missing", 400)
        if p.issued_on > seen:
            raise CommandError("qual_issued_after_seen", 400)
        if rules.too_old(p.issued_on, seen, cfg.max_age_months):
            raise CommandError("qual_certificate_too_old", 400, cfg.max_age_months)
    issued = p.issued_on.isoformat() if p.kind == "certificate" and p.issued_on else None
    c = QualCertificate(member_id=m.id, kind=p.kind, issued_on=issued, seen_on=seen.isoformat(), seen_by=p.seen_by,
                        clear=p.clear if p.kind == "certificate" else True, created_by=ctx.actor)
    s.add(c)
    # a person who has one again is reported missing anew when it is gone some day
    s.execute(delete(QualReminder).where(QualReminder.subject == "certificate", QualReminder.ref_id == m.id,
                                         QualReminder.stage == "missing"))
    s.flush()
    return CertificateOut(id=c.id, kind=c.kind, issued_on=p.issued_on if issued else None, seen_on=seen,
                          seen_by=c.seen_by, clear=c.clear)


@command("qualification_certificate_delete", "Delete a certificate note or self-declaration (entered by mistake, or "
         "because the person does not take up the activity: § 72a (5) SGB VIII asks for it at once).", input=ById,
         output=Ok, method="DELETE", path="/qualifications/certificates/{id}", tag=TAG, right=RIGHT)
def qualification_certificate_delete(ctx: Context, p: ById) -> Ok:
    s = core.require(ctx)
    c = s.get(QualCertificate, p.id)
    if c is None:
        raise NotFound()
    s.delete(c)
    return Ok()


class RequirementIn(In):
    member_id: int
    requirement: Literal["auto", "none", "declaration", "certificate"]


@command("qualification_requirement_set", "What a person needs: \"auto\" (from the groups with minors they lead and "
         "the settings), or set by hand (none, a self-declaration, a police certificate), e.g. for a youth officer "
         "without a group.", input=RequirementIn, output=PersonDetail, method="PATCH",
         path="/qualifications/people/{member_id}/requirement", tag=TAG, right=RIGHT)
def qualification_requirement_set(ctx: Context, p: RequirementIn) -> PersonDetail:
    s = core.require(ctx)
    m = _member(ctx, p.member_id)
    check_not_archived(m)
    row = s.get(QualPerson, m.id)
    if row is None:
        row = QualPerson(member_id=m.id)
        s.add(row)
    row.requirement = p.requirement
    s.flush()
    return qualification_person(ctx, PersonIn(member_id=m.id))


LETTER_LANG = "de"


class LetterIn(In):
    member_id: int
    volunteer: bool = True  # the activity is voluntary: the letter asks for the free application


def letter(ctx: Context, m: Member, volunteer: bool) -> pdfs.Document:
    """The request for an extended police certificate (§ 30a (2) BZRG): who, which activity with minors, the
    confirmation that § 30a (1) applies, for volunteers the request to waive the fee, how the club handles it.
    Always German (LETTER_LANG), whatever the caller's or the person's language: it is for a German authority."""
    lang = LETTER_LANG
    s = ctx.session
    look = club_settings.load(s, "look", club_settings.ClubLook)
    cfg = core.load_settings(s)
    led = core.leads(s, today(), [m.id]).get(m.id, [])
    names = dict(s.execute(select(SportGroup.id, SportGroup.name)).all())
    roles_text = ", ".join(f"{message(f'qual_role_{x.role}', lang)} {names.get(x.group_id, '')}" for x in led) \
        or message("qual_letter_activity_general", lang)
    lines = postal_address(m, lang, fee_settings(s).creditor_country)  # the name, then the address
    rows: list[pdfs.Row] = [(message("qual_letter_name", lang), core.name_of(m))]
    if m.birth_date:
        rows.append((message("qual_letter_born", lang), shown(m.birth_date, lang)))
    if lines[1:]:
        rows.append((message("qual_letter_address", lang), ", ".join(lines[1:])))
    rows.append((message("qual_letter_activity", lang), roles_text))
    body: list[pdfs.Row] = [("", message("qual_letter_confirm", lang, look.name)),
                            ("", message("qual_letter_volunteer" if volunteer else "qual_letter_paid", lang)),
                            ("", message("qual_letter_how", lang, cfg.max_age_months)),
                            ("", message("qual_letter_privacy", lang, cfg.retention_months)
                             if cfg.retention_months else message("qual_letter_privacy_at_once", lang))]
    line = "\n\n" + "_" * 40  # room to write by hand above the line
    sign: list[pdfs.Row] = [(message("qual_letter_place_date", lang), line),
                            (message("qual_letter_signature", lang, look.name), line)]
    # the address stands among the person's details; in the DIN 5008 field too when the club sends window envelopes
    window = bool(letterhead.settings_of(s).window)
    doc = letterhead.document(s, lang, message("qual_letter_title", lang),
                              recipient=lines if window else [],
                              transliteration_note=message("doc_transliterated", lang))
    doc.sections = [pdfs.Section(message("qual_letter_person", lang), rows),
                    pdfs.Section(message("qual_letter_confirmation", lang), body),
                    pdfs.Section(message("qual_letter_for_club", lang), sign, keep_together=True)]
    return doc


@command("qualification_letter", "The letter asking a person for an extended police certificate (§ 30a (2) BZRG) as "
         "PDF, always in German: the activity with minors, the confirmation for the registration office and, for "
         "volunteers, the request to waive the fee. Notes the day of the invitation. Written to the audit log.",
         input=LetterIn, output=None, method="GET", path="/qualifications/people/{member_id}/letter", tag=TAG,
         right=RIGHT, write=True, audit=True)
def qualification_letter(ctx: Context, p: LetterIn) -> FileResult:
    s = core.require(ctx)
    m = _member(ctx, p.member_id)
    check_not_archived(m)
    data = pdfs.render(letter(ctx, m, p.volunteer)).data
    row = s.get(QualPerson, m.id)
    if row is None:
        row = QualPerson(member_id=m.id)
        s.add(row)
    row.invited_on = today().isoformat()
    name = f"{message('qual_letter_file', LETTER_LANG)}-{m.member_no or m.id}.pdf"
    return FileResult(data, "application/pdf", "", filename=name, headers={"Cache-Control": "no-store"})
