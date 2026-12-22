"""Keys: numbers and the doors they open, who holds which key since when (signed on screen on issue and on return,
kept as strokes like the sign-up's signatures), the deposit (information only), lost keys, a receipt as PDF, and
the keys of members who leave: listed, counted in the notices and reminded by e-mail.

Deleting a member for good is refused while they hold a key (`archive.on_deletable`); afterwards their key records
stay without the name ("(deleted person)"), their signatures and notes go (`archive.on_forget`), and so do their
lendings' names. Archiving is not refused: the key stays listed under *Keys to collect*."""

import json
from datetime import date

from pydantic import Field
from sqlalchemy import func, or_, select, update
from sqlalchemy.orm import Session

from .. import archive, letterhead, messages, money, pdfs
from .. import settings as club_settings
from ..archive import check_not_archived
from ..commands import CommandError, Context, FileResult, NotFound, command
from ..dates import shown, today
from ..db import fold
from ..documents import SignatureIn, signature
from ..i18n import LANGUAGES, message
from ..members import member_current
from ..models import Member
from ..schemas import ById, Empty, In, Line, Ok, Out
from . import core
from .admin import TAG, Text, keys_to_collect, member_names
from .inventory import RemindOut, deleted, start_reminders
from .models import FacKey, FacKeyIssue, FacLending


class KeyOut(Out):
    id: int
    number: str
    doors: str
    facility_id: int | None
    facility_name: str
    deposit: int | None  # the usual deposit
    state: str  # available | issued | lost | retired
    note: str
    issue_id: int | None  # the open issue
    member_id: int | None
    holder: str
    issued_on: str
    issue_deposit: int | None
    deposit_paid: bool
    leaving: str | None  # the holder's last day of membership (or "archived"), when they leave


class Keys(Out):
    items: list[KeyOut]
    currency: str
    key_deposit: int | None  # the usual deposit a new key starts with (settings)


def _open(s: Session, key_ids: list[int]) -> dict[int, FacKeyIssue]:
    if not key_ids:
        return {}
    return {i.key_id: i for i in s.scalars(select(FacKeyIssue).where(
        FacKeyIssue.key_id.in_(key_ids), FacKeyIssue.returned_on.is_(None), FacKeyIssue.lost_on.is_(None)))}


def _leaving(m: Member | None) -> str | None:
    if m is None:
        return None
    if m.archived_on:
        return "archived"
    return m.left_on or m.withdrawn_on


def key_outs(s: Session, keys: list[FacKey], lang: str) -> list[KeyOut]:
    rows = core.facilities(s)
    issues = _open(s, [k.id for k in keys])
    members = {m.id: m for m in s.scalars(select(Member).where(
        Member.id.in_({i.member_id for i in issues.values() if i.member_id})))}
    out = []
    for k in keys:
        i = issues.get(k.id)
        m = members.get(i.member_id) if i and i.member_id else None
        state = k.state if k.state != "active" else ("issued" if i else "available")
        holder = f"{m.first_name} {m.last_name}" if m else (deleted(lang) if i and i.forgotten else "")
        out.append(KeyOut(id=k.id, number=k.number, doors=k.doors, facility_id=k.facility_id,
                          facility_name=core.full_name(k.facility_id, rows) if k.facility_id else "", deposit=k.deposit,
                          state=state, note=k.note, issue_id=i.id if i else None, member_id=m.id if m else None,
                          holder=holder, issued_on=i.issued_on if i else "", issue_deposit=i.deposit if i else None,
                          deposit_paid=bool(i and i.deposit_paid), leaving=_leaving(m)))
    return out


class KeyQuery(In):
    member_id: int | None = None  # only the keys this member holds


@command("facility_keys", "Keys with the doors they open and who holds them (with the deposit and whether the holder "
         "leaves the club).", input=KeyQuery, output=Keys, method="GET", path="/facilities/keys", tag=TAG)
def facility_keys(ctx: Context, p: KeyQuery) -> Keys:
    s = core.require(ctx)
    keys = list(s.scalars(select(FacKey).order_by(FacKey.number.collate("vh_fold"), FacKey.id)))
    out = key_outs(s, keys, ctx.lang)
    if p.member_id is not None:
        out = [k for k in out if k.member_id == p.member_id]
    return Keys(items=out, currency=club_settings.currency(s), key_deposit=core.load_settings(s).key_deposit)


class KeyIn(In):
    id: int | None = None
    number: Line = Field(min_length=1, max_length=40)
    doors: Text = ""
    facility_id: int | None = None
    deposit: int | None = Field(default=None, ge=0)
    state: str = Field(default="active", pattern=r"^(active|lost|retired)$")
    note: Text = ""


@command("facility_key_save", "Add a key (its number, the doors it opens, the usual deposit) or change one; a lost key "
         "that turns up is set active again.", input=KeyIn, output=KeyOut, method="POST", path="/facilities/keys",
         tag=TAG)
def facility_key_save(ctx: Context, p: KeyIn) -> KeyOut:
    s = core.require(ctx)
    if p.facility_id is not None:
        core.facility_or_404(s, p.facility_id)
    twin = s.scalar(select(FacKey.id).where(func.vh_fold(FacKey.number) == fold(p.number), FacKey.id != (p.id or 0)))
    if twin is not None:
        raise CommandError("fac_number_taken", 409, p.number)
    if p.id is None:
        core.check_amount(p.deposit)
        k = FacKey(number=p.number)
        s.add(k)
    else:
        found = s.get(FacKey, p.id)
        if found is None:
            raise NotFound()
        k = found
        core.check_amount(p.deposit, k.deposit)
        if p.state != "active" and _open(s, [k.id]):
            raise CommandError("fac_key_out", 409)
    k.number, k.doors, k.facility_id, k.deposit, k.state, k.note = (p.number, p.doors, p.facility_id, p.deposit,
                                                                    p.state, p.note)
    s.flush()
    return key_outs(s, [k], ctx.lang)[0]


@command("facility_key_delete", "Delete a key with its history (only when nobody holds it; usually set it to retired "
         "instead).", input=ById, output=Ok, method="DELETE", path="/facilities/keys/{id}", tag=TAG)
def facility_key_delete(ctx: Context, p: ById) -> Ok:
    s = core.require(ctx)
    k = s.get(FacKey, p.id)
    if k is None:
        raise NotFound()
    if _open(s, [k.id]):
        raise CommandError("fac_key_out", 409)
    s.delete(k)
    return Ok()


class IssueOut(Out):
    id: int
    key_id: int
    member_id: int | None
    holder: str
    issued_on: str
    deposit: int | None
    deposit_paid: bool
    returned_on: str | None
    deposit_back: bool
    lost_on: str | None
    signed_issue: bool
    signed_return: bool
    note: str


class KeyDetail(Out):
    key: KeyOut
    issues: list[IssueOut]
    currency: str


def issue_outs(s: Session, rows: list[FacKeyIssue], lang: str) -> list[IssueOut]:
    names = member_names(s, {r.member_id or 0 for r in rows})
    return [IssueOut(id=r.id, key_id=r.key_id, member_id=r.member_id,
                     holder=names.get(r.member_id or 0, "") or (deleted(lang) if r.forgotten else ""),
                     issued_on=r.issued_on, deposit=r.deposit, deposit_paid=r.deposit_paid, returned_on=r.returned_on,
                     deposit_back=r.deposit_back, lost_on=r.lost_on, signed_issue=bool(r.issue_signature),
                     signed_return=bool(r.return_signature), note=r.note) for r in rows]


@command("facility_key", "One key with everybody who held it.", input=ById, output=KeyDetail, method="GET",
         path="/facilities/keys/{id}", tag=TAG)
def facility_key(ctx: Context, p: ById) -> KeyDetail:
    s = core.require(ctx)
    k = s.get(FacKey, p.id)
    if k is None:
        raise NotFound()
    rows = list(s.scalars(select(FacKeyIssue).where(FacKeyIssue.key_id == k.id)
                          .order_by(FacKeyIssue.issued_on.desc(), FacKeyIssue.id.desc())))
    return KeyDetail(key=key_outs(s, [k], ctx.lang)[0], issues=issue_outs(s, rows, ctx.lang),
                     currency=club_settings.currency(s))


class IssueIn(In):
    id: int  # the key
    member_id: int
    issued_on: date | None = None  # None: today
    signature: SignatureIn  # the holder signs for the key
    deposit: int | None = Field(default=None, ge=0)  # left out: the key's usual deposit; null: none
    deposit_paid: bool = False
    note: Text = ""


@command("facility_key_issue", "Hand a key to a member of today (not archived), who signs for it on the screen; the "
         "deposit is noted for information (left out: the key's usual one, null: none).", input=IssueIn, output=KeyOut,
         method="POST", path="/facilities/keys/{id}/issue", tag=TAG)
def facility_key_issue(ctx: Context, p: IssueIn) -> KeyOut:
    s = core.require(ctx)
    k = s.get(FacKey, p.id)
    if k is None:
        raise NotFound()
    if k.state != "active":
        raise CommandError("fac_key_not_active", 409)
    if _open(s, [k.id]):
        raise CommandError("fac_key_out", 409)
    m = s.get(Member, p.member_id)
    if m is None:
        raise CommandError("fac_unknown_member", 400)
    check_not_archived(m)
    day = p.issued_on or today()
    core.check_not_future(day)
    if s.scalar(select(Member.id).where(Member.id == m.id, member_current(day.isoformat()))) is None:
        raise CommandError("fac_not_a_member", 400)
    core.check_amount(p.deposit, k.deposit)
    deposit = p.deposit if "deposit" in p.model_fields_set else k.deposit
    s.add(FacKeyIssue(key_id=k.id, member_id=m.id, issued_on=day.isoformat(), issued_by=ctx.actor,
                      issue_signature=p.signature.model_dump_json(), deposit=deposit, deposit_paid=p.deposit_paid,
                      note=p.note))
    s.flush()
    return key_outs(s, [k], ctx.lang)[0]


def _issue(s: Session, issue_id: int) -> FacKeyIssue:
    row = s.get(FacKeyIssue, issue_id)
    if row is None:
        raise NotFound()
    if row.returned_on is not None or row.lost_on is not None:
        raise CommandError("fac_key_back", 409)
    return row


class ReturnIn(In):
    id: int  # the issue
    returned_on: date | None = None
    signature: SignatureIn  # who gives it back signs (or who takes it, for a deleted person)
    deposit_back: bool = False
    note: Text = ""


@command("facility_key_return", "Take a key back, signed on the screen; note whether the deposit was paid back.",
         input=ReturnIn, output=IssueOut, method="POST", path="/facilities/key-issues/{id}/return", tag=TAG)
def facility_key_return(ctx: Context, p: ReturnIn) -> IssueOut:
    s = core.require(ctx)
    row = _issue(s, p.id)
    day = p.returned_on or today()
    core.check_not_future(day)
    if day.isoformat() < row.issued_on:
        raise CommandError("fac_before_handout", 400)
    row.returned_on, row.returned_by = day.isoformat(), ctx.actor
    row.return_signature, row.deposit_back = p.signature.model_dump_json(), p.deposit_back
    if p.note:
        row.note = f"{row.note}\n{p.note}".strip()
    s.flush()
    return issue_outs(s, [row], ctx.lang)[0]


class LostIn(In):
    id: int  # the issue
    lost_on: date | None = None
    note: Text = ""


@command("facility_key_lost", "A key reported lost by its holder: the issue ends, the key is marked lost (change the "
         "lock if needed; set the key active again if it turns up).", input=LostIn, output=IssueOut, method="POST",
         path="/facilities/key-issues/{id}/lost", tag=TAG)
def facility_key_lost(ctx: Context, p: LostIn) -> IssueOut:
    s = core.require(ctx)
    row = _issue(s, p.id)
    day = p.lost_on or today()
    core.check_not_future(day)
    if day.isoformat() < row.issued_on:
        raise CommandError("fac_before_handout", 400)
    row.lost_on, row.returned_by = day.isoformat(), ctx.actor
    if p.note:
        row.note = f"{row.note}\n{p.note}".strip()
    k = s.get(FacKey, row.key_id)
    assert k is not None  # noqa: S101 - CASCADE
    k.state = "lost"
    s.flush()
    return issue_outs(s, [row], ctx.lang)[0]


def receipt(s: Session, row: FacKeyIssue, lang: str) -> pdfs.Document:
    k = s.get(FacKey, row.key_id)
    assert k is not None  # noqa: S101 - CASCADE
    currency = club_settings.currency(s)
    holder = member_names(s, {row.member_id or 0}).get(row.member_id or 0) or deleted(lang)
    rows: list[pdfs.Row] = [(message("fac_pdf_key", lang), k.number), (message("fac_pdf_doors", lang), k.doors or "–"),
                            (message("fac_pdf_holder", lang), holder),
                            (message("fac_pdf_issued", lang), shown(row.issued_on, lang))]
    if row.deposit is not None:
        paid = message("fac_pdf_paid" if row.deposit_paid else "fac_pdf_not_paid", lang)
        rows.append((message("fac_pdf_deposit", lang), f"{money.format_amount(row.deposit, currency, lang)} ({paid})"))
    rows.append(("", message("fac_pdf_key_terms", lang)))
    sections = [pdfs.Section(message("fac_pdf_key_head", lang), rows)]
    sig = signature(json.loads(row.issue_signature) if row.issue_signature else None, lang, holder,
                    shown(row.issued_on, lang), message("fac_pdf_sign_issue", lang))
    if sig is not None:
        sections[0].signatures.append(sig)
    if row.returned_on:
        back: list[pdfs.Row] = [(message("fac_pdf_returned", lang), shown(row.returned_on, lang))]
        if row.deposit is not None:
            back.append((message("fac_pdf_deposit", lang),
                         message("fac_pdf_back" if row.deposit_back else "fac_pdf_kept", lang)))
        ret = pdfs.Section(message("fac_pdf_return_head", lang), back)
        sig2 = signature(json.loads(row.return_signature) if row.return_signature else None, lang, holder,
                         shown(row.returned_on, lang), message("fac_pdf_sign_return", lang))
        if sig2 is not None:
            ret.signatures.append(sig2)
        sections.append(ret)
    if row.lost_on:
        sections.append(pdfs.Section(message("fac_pdf_lost_head", lang),
                                     [(message("fac_pdf_lost", lang), shown(row.lost_on, lang))]))
    doc = letterhead.document(s, lang, message("fac_pdf_key_title", lang, k.number),
                              transliteration_note=message("doc_transliterated", lang))
    doc.sections = sections
    return doc


@command("facility_key_receipt", "The receipt of a key as PDF (key, doors, holder, deposit, the signatures of issue "
         "and return, or the day it was reported lost). Written to the audit log.", input=ById, output=None,
         method="GET", path="/facilities/key-issues/{id}/receipt", tag=TAG, audit=True, write=True)
def facility_key_receipt(ctx: Context, p: ById) -> FileResult:
    s = core.require(ctx)
    row = s.get(FacKeyIssue, p.id)
    if row is None:
        raise NotFound()
    k = s.get(FacKey, row.key_id)
    data = pdfs.render(receipt(s, row, ctx.lang)).data
    return FileResult(data, "application/pdf", "", filename=f"{message('fac_file_key', ctx.lang)}-"
                      f"{(k.number if k else row.key_id)}-{row.issued_on}.pdf".replace("/", "-").replace(" ", "-"))


# --- members who leave -----------------------------------------------------------------------------------------------

class DueOut(Out):
    issue_id: int
    key_id: int
    number: str
    doors: str
    member_id: int | None
    holder: str
    leaving: str | None  # the last day, or "archived"
    reminded_on: str | None


class Due(Out):
    items: list[DueOut]


@command("facility_keys_due", "Keys to collect: held by members who have given notice, left or were archived.",
         input=Empty, output=Due, method="GET", path="/facilities/keys/due", tag=TAG)
def facility_keys_due(ctx: Context, _: Empty) -> Due:
    s = core.require(ctx)
    rows = keys_to_collect(s)
    keys = {k.id: k for k in s.scalars(select(FacKey).where(FacKey.id.in_({r.key_id for r in rows})))}
    members = {m.id: m for m in s.scalars(select(Member).where(Member.id.in_({r.member_id for r in rows})))}
    out = []
    for r in rows:
        m = members.get(r.member_id or 0)
        k = keys[r.key_id]
        out.append(DueOut(issue_id=r.id, key_id=k.id, number=k.number, doors=k.doors, member_id=r.member_id,
                          holder=f"{m.first_name} {m.last_name}" if m else "", leaving=_leaving(m),
                          reminded_on=r.reminded_on))
    return Due(items=out)


def mail(s: Session, issue_id: int, lang: str, name: str) -> tuple[str, str, list[tuple[str, str, bytes]]]:
    """The request to give a key back, in the recipient's language (messages.MAIL_BUILDERS)."""
    row = s.get(FacKeyIssue, issue_id)
    k = s.get(FacKey, row.key_id) if row else None
    if row is None or k is None:
        raise NotFound()
    lang = lang if lang in LANGUAGES else "en"
    look = club_settings.load(s, "look", club_settings.ClubLook)
    body = "\n".join([message("fac_mail_hello", lang, name), "",
                      message("fac_key_mail_body", lang, k.number, k.doors or "–", shown(row.issued_on, lang)), "",
                      message("fac_mail_thanks", lang), look.name])
    return message("fac_key_mail_subject", lang, look.short_name or look.name, k.number), body, []


def withdrawn(s: Session, issue_id: int) -> str:
    row = s.get(FacKeyIssue, issue_id)
    return "" if row is not None and row.returned_on is None and row.lost_on is None else "fac_returned_meanwhile"


messages.MAIL_BUILDERS["fac_key"] = (mail, withdrawn)


class RemindIn(In):
    ids: list[int] | None = Field(default=None, max_length=2000)  # issues; left out: every key to collect


@command("facility_keys_remind", "Ask members who leave the club to give their keys back, by e-mail in the background "
         "(kind \"duty\"). Needs the module \"Messages\" with a mail server.", input=RemindIn, output=RemindOut,
         method="POST", path="/facilities/keys/remind", tag=TAG)
def facility_keys_remind(ctx: Context, p: RemindIn) -> RemindOut:
    s = core.require(ctx)
    rows = [r for r in keys_to_collect(s) if p.ids is None or r.id in set(p.ids)]
    if not rows:
        raise CommandError("fac_no_keys_due", 409)
    out, written = start_reminders(ctx, [(r.member_id or 0, r.id, "fac_key") for r in rows],
                                   message("fac_key_subject_log", ctx.lang),
                                   message("fac_key_log", ctx.lang, len(rows)))
    for r in rows:
        if r.id in written:
            r.reminded_on = today().isoformat()
    return out


# --- archive ---------------------------------------------------------------------------------------------------------

@archive.on_deletable
def _deletable(s: Session, member_id: int) -> None:
    """A member who still holds a key is not deleted for good (the key would be held by nobody)."""
    held = list(s.scalars(select(FacKey.number).join(FacKeyIssue, FacKeyIssue.key_id == FacKey.id).where(
        FacKeyIssue.member_id == member_id, FacKeyIssue.returned_on.is_(None), FacKeyIssue.lost_on.is_(None))))
    if held:
        raise CommandError("fac_delete_keys_out", 409, ", ".join(sorted(held)))


@archive.on_forget
def _forget(s: Session, member_id: int) -> None:
    """Key records and lendings of a member deleted for good stay without the person; signatures and notes go."""
    for r in s.scalars(select(FacKeyIssue).where(FacKeyIssue.member_id == member_id)):
        r.member_id, r.forgotten, r.issue_signature, r.return_signature, r.note = None, True, "", "", ""
    for x in s.scalars(select(FacLending).where(FacLending.member_id == member_id)):
        x.member_id, x.forgotten, x.note = None, True, ""
    from .models import FacBooking

    for b in s.scalars(select(FacBooking).where(FacBooking.member_id == member_id)):
        b.member_id = None
    s.flush()


@archive.on_daily
def daily(s: Session, years: int, day: date) -> None:
    """External renters are no members, so nothing else ends their data: name, contact and note of a booking go once
    the club's retention is over, counted from the end of the year of its last day; the booking itself stays."""
    from .models import FacBooking

    s.execute(update(FacBooking).where(
        FacBooking.last_day < f"{day.year - years:04d}-01-01",
        or_(FacBooking.renter != "", FacBooking.contact != "", FacBooking.note != ""))
        .values(renter="", contact="", note=""))
