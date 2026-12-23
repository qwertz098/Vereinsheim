"""Claims and payment requests of a fee run (module "fees"), for every currency and every payer not in the SEPA file.

Kristian, 2026-12-21: "dann lassen wir für andere währungen wie dollar, pfund und CHF SEPA weg. da können wir ja csv
export u.ä. anbieten" and "zahlungsaufforderung auch bei SEPA (sepa ist ja nicht immer aktiv in jedem verein) per
Nachricht/PDf und QR CODE". So a run gives:
- the claims as CSV or XLSX (every payer, draft or final; texts defused by `sheets`);
- a payment request per payer who is not in the SEPA file (transfer and cash payers, and those direct debit could
  not reach), as PDF in the payer's language with the club's letterhead: what for, amount, the club's account, a
  reference and the date to pay by, and a QR code a banking app reads: the EPC QR code ("GiroCode") in euros, the
  Swiss QR-bill with a Swiss or Liechtenstein account (in francs or euros; QR reference with a QR-IBAN, else an RF
  creditor reference), none in other currencies;
- the same by e-mail through the messages' outbox (kind "duty": opting out of information does not stop it), each
  recipient with their own text, the PDF and the QR code as a picture;
- the same by WhatsApp as a text (amount, day to pay by, IBAN, reference; no PDF, no QR code), to those who agreed to
  WhatsApp messages: from the sender's own phone (a link per recipient with their own text) or over the club's number
  (Kristian, 2026-12-21: "Ja, als Text").

The reference of a payer is the same every time (made from run and item), so a payment can be matched later. All
requests of a run as one PDF are made by a background job (hundreds of pages take a while) and fetched once, like
member exports; the file is temporary (deleted when fetched, at the latest after an hour, and when a member is deleted
for good), so the requests of deleted members follow the fee runs' anonymisation (feeforget.py): every request is
made anew from the run's items.
"""

import json
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from . import (
    archive,
    countries,
    db,
    filestore,
    iban,
    messages,
    modules,
    money,
    owntexts,
    pdfs,
    qrpay,
    richtext,
    roles,
    sheets,
    worker,
)
from . import letterhead as club_letterhead
from . import settings as club_settings
from .commands import CommandError, Context, FileResult, NotFound, audit, command
from .dates import shown
from .feeruns import MODULE, FeeSettings, Line, fee_settings, needs_request
from .i18n import LANGUAGES
from .i18n import message as text_of
from .models import FeeItem, FeeRequestFile, FeeRun, Job, Member, Message, MessageRecipient, StoredFile
from .schemas import In, Out

worker.MODULE_OF["fee_requests"] = MODULE
BATCH = 25  # requests per step of the job
KEEP_MINUTES = 60  # an unfetched file of all requests is deleted after this

# --- the pieces of a request -----------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Account:
    """The club's account for transfers (from the fee settings)."""

    name: str
    iban: str
    bic: str
    details: str  # an account that is no IBAN
    street: str
    postcode: str
    town: str
    country: str
    qr_prefix: str = ""  # the bank's customer id at the start of QR references (QR-IBAN only)

    @property
    def usable(self) -> bool:
        return bool(self.iban or self.details)

    @property
    def swiss(self) -> bool:
        return self.iban[:2] in ("CH", "LI")

    def address(self) -> qrpay.SwissAddress:
        return qrpay.SwissAddress(self.name, self.street, self.postcode, self.town, self.country)


@dataclass(frozen=True)
class Letterhead:
    """The club's name, its letterhead and own texts, loaded once for many requests."""

    name: str
    short: str
    pdf: pdfs.Letterhead
    own: owntexts.Texts


def letterhead(s: Session) -> Letterhead:
    look = club_settings.load(s, "look", club_settings.ClubLook)
    return Letterhead(look.name, look.short_name or look.name, club_letterhead.head(s), owntexts.load(s))


def club_account(s: Session, f: FeeSettings) -> Account:
    look = club_settings.load(s, "look", club_settings.ClubLook)
    return Account(name=f.creditor_name or look.name, iban=f.creditor_iban, bic=f.creditor_bic,
                   details=f.account_details, street=f.creditor_street, postcode=f.creditor_postcode,
                   town=f.creditor_city, country=f.creditor_country, qr_prefix=f.qr_reference_prefix)


QrKind = Literal["epc", "swiss", ""]


def qr_kind(currency: str, account: Account) -> QrKind:
    """Which QR code a transfer gets: the Swiss QR-bill with a Swiss or Liechtenstein IBAN (in francs or euros, the
    club's address complete), the EPC code in euros from any other IBAN; never the EPC code with a QR-IBAN (it is
    no account for ordinary transfers). Else none."""
    if currency in ("CHF", "EUR") and account.swiss and account.address().complete():
        return "swiss"
    if currency == "EUR" and account.iban and not qrpay.is_qr_iban(account.iban):
        return "epc"
    return ""


def reference(run: FeeRun, item: FeeItem, account: Account) -> str:
    """The payer's reference: a QR reference with a QR-IBAN (francs or euros), else an RF creditor reference."""
    qr = run.currency in ("CHF", "EUR") and qrpay.is_qr_iban(account.iban)
    return qrpay.item_reference(run.id, item.id, qr, account.qr_prefix if qr else "")


def _lang(member: Member | None, fallback: str) -> str:
    return member.language if member is not None and member.language in LANGUAGES else fallback


def _period(run: FeeRun, lang: str) -> str:
    if run.kind == "extra":  # further claims asked for on one day (payments/claims.py)
        return shown(run.period_start, lang)
    return f"{shown(run.period_start, lang)} – {shown(run.period_end, lang)}"


def _method(item: FeeItem) -> str:
    if item.end_to_end_id:
        return "sepa"
    return "cash" if item.problem == "cash" else "transfer"


def positions(item: FeeItem, lang: str) -> list[tuple[str, int]]:
    """What the amount is for, one row per fee (a family fee names everyone it covers)."""
    grouped: dict[str, tuple[list[str], Line]] = {}
    amounts: dict[str, int] = {}
    for x in json.loads(item.lines):
        line = Line(**x)
        names, _ = grouped.setdefault(line.key, ([], line))
        name = line.name or text_of("deleted_person", lang)
        if name not in names:
            names.append(name)
        amounts[line.key] = amounts.get(line.key, 0) + line.amount_cents
    out = []
    for key, (names, line) in grouped.items():
        if line.kind == "admission":
            what = text_of("pr_admission", lang)
        elif line.kind == "carry":
            start, _, end = line.note.partition("/")
            what = text_of("pr_carry", lang, f"{shown(start, lang)} – {shown(end, lang)}")
        elif line.kind == "credit":
            start, _, end = line.note.partition("/")
            what = text_of("pr_credit", lang, f"{shown(start, lang)} – {shown(end, lang)}")
        elif line.kind == "claim":
            kind, _, note = line.note.partition("|")
            what = text_of("pr_return_fee", lang) if kind == "return_fee" else text_of("pr_charge", lang)
            if note:
                what += f" ({note})"
        else:
            what = text_of("pr_family" if line.kind == "family" else "pr_base", lang)
            what += ", " + (text_of("pr_one_month", lang) if line.months == 1 else text_of("pr_months", lang,
                                                                                            line.months))
            if line.resting:  # charged at the lower rate (setting paused_percent)
                what += ", " + text_of("pr_resting", lang, line.resting)
            if line.rest_free:
                what += ", " + text_of("pr_rest_free", lang, line.rest_free)
            if line.capped:  # the family fee lowered to the members' fees alone (setting family_cap)
                what += ", " + text_of("pr_capped", lang)
        place = f" · {line.department}" if line.department else ""
        out.append((f"{', '.join(names)}{place} · {what}", amounts[key]))
    return out


def _names(item: FeeItem) -> str:
    return ", ".join(dict.fromkeys(Line(**x).name for x in json.loads(item.lines) if x.get("name")))


def _note(run: FeeRun, club: str, lang: str) -> str:
    return text_of("pr_note", lang, club, f"{run.period_start[:7]}/{run.period_end[:7]}")


def _debtor(payer: Member) -> qrpay.SwissAddress:
    return qrpay.SwissAddress(payer.account_holder or f"{payer.first_name} {payer.last_name}", payer.street,
                              payer.postcode, payer.city, payer.country)


@dataclass
class Request:
    """Everything one payment request shows, in one language (the QR code's texts included)."""

    run: FeeRun
    item: FeeItem
    payer: Member
    lang: str
    account: Account
    reference: str
    method: str  # transfer | cash
    qr: QrKind
    payload: str  # the QR code's text ("" without)
    head: Letterhead
    level: int = 0  # a reminder: 1 or 2 (payments)
    open_cents: int = 0  # what is asked for: the whole claim, or what is still open (a reminder)
    due: str = ""  # ISO day to pay by


def build(s: Session, run: FeeRun, item: FeeItem, lang: str, f: FeeSettings | None = None,
          head: Letterhead | None = None, *, payer_language: bool = True, level: int = 0,
          open_cents: int | None = None, due_on: str | None = None) -> Request:
    """The request of one item. `payer_language`: in the payer's language if they have one (the PDF for printing),
    else exactly `lang` (an e-mail to a contact in their language: text, PDF and QR-bill alike). A reminder
    (`level` 1 or 2) asks for `open_cents` by `due_on`."""
    f = f or fee_settings(s)
    head = head or letterhead(s)
    payer = s.get(Member, item.payer_member_id) if item.payer_member_id else None
    if payer is None:
        raise NotFound()
    if payer_language:
        lang = _lang(payer, lang)
    account = club_account(s, f)
    ref = reference(run, item, account)
    method = _method(item)
    if level and method == "sepa":
        method = "transfer"  # a reminder of a returned debit asks for a transfer
    amount = item.amount_cents if open_cents is None else open_cents
    kind: QrKind = qr_kind(run.currency, account) if method == "transfer" else ""
    payload = ""
    if kind == "epc":
        payload = qrpay.epc_payload(qrpay.EpcTransfer(
            name=account.name, iban=account.iban, bic=account.bic, amount_minor=amount, reference=ref,
            note=_note(run, head.short, lang)))
    elif kind == "swiss":
        payload = qrpay.swiss_payload(qrpay.SwissBill(
            iban=account.iban, creditor=account.address(), currency=run.currency, amount_minor=amount,
            reference=ref, message=_note(run, head.short, lang), debtor=_debtor(payer)))
    return Request(run, item, payer, lang, account, ref, method, kind, payload, head, level, amount,
                   due_on if due_on is not None else (run.due_on or ""))


def postal_address(m: Member, lang: str, home: str, name: str = "") -> list[str]:
    """The lines of a letter's address: the member (or `name`, a guardian) at the member's address, with the country
    when it is not the club's (`home`, fee_settings.creditor_country)."""
    abroad = countries.shown(m.country, lang) if m.country and m.country != home and m.city else ""
    return [x for x in (name or f"{m.first_name} {m.last_name}", m.street, f"{m.postcode} {m.city}".strip(), abroad)
            if x]


def document(r: Request, sepa_on: bool = True) -> pdfs.Document:
    lang, run, item = r.lang, r.run, r.item
    amount = money.format_amount(r.open_cents, run.currency, lang)
    due = shown(r.due, lang) if r.due else ""
    title = text_of(f"pr_title_reminder{r.level}", lang) if r.level else text_of("pr_title", lang)
    doc = club_letterhead.document(None, lang, title, made_on=(run.finalized_at or run.created_at)[:10],
                                   head_=r.head.pdf, own=r.head.own,
                                   recipient=postal_address(r.payer, lang, r.account.country),
                                   to=text_of("pr_to", lang), transliteration_note=text_of("doc_transliterated", lang))
    rows: list[pdfs.Row] = [(what, money.format_amount(cents, run.currency, lang))
                            for what, cents in positions(item, lang)]
    rows.append((text_of("pr_total", lang), money.format_amount(item.amount_cents, run.currency, lang)))
    if r.open_cents != item.amount_cents:
        rows.append((text_of("pr_paid_already", lang),
                     money.format_amount(item.amount_cents - r.open_cents, run.currency, lang)))
        rows.append((text_of("pr_still_open", lang), amount))
    heading = text_of("pr_further", lang, _period(run, lang)) if run.kind == "extra" else \
        text_of("pr_fees", lang, _period(run, lang))
    doc.sections.append(pdfs.Section(heading, rows))
    if r.level:
        doc.sections.append(pdfs.Section(text_of("pr_reminder_head", lang),
                                         [("", text_of(f"pr_reminder_text{r.level}", lang))]))
    intro = text_of("pr_cash_intro" if r.method == "cash" else "pr_transfer_intro", lang, amount, due)
    pay = pdfs.Section(text_of("pr_how", lang), [("", intro), (text_of("pr_amount", lang), amount)],
                       keep_together=True)
    if r.method == "transfer":
        if not r.account.usable:
            pay.rows.append(("", text_of("pr_no_account", lang)))
        pay.rows.append((text_of("pr_recipient", lang), r.account.name))
        if r.account.iban:
            pay.rows.append((text_of("pr_iban", lang), iban.grouped(r.account.iban)))
            if r.account.bic:
                pay.rows.append((text_of("pr_bic", lang), r.account.bic))
        elif r.account.details:
            pay.rows.append((text_of("pr_account", lang), r.account.details))
    pay.rows.append((text_of("pr_reference", lang), qrpay.grouped_reference(r.reference)))
    if due:
        pay.rows.append((text_of("pr_due_on", lang), due))
    if r.qr == "epc":
        pay.qr = pdfs.QrBlock(qrpay.matrix(r.payload), [text_of("pr_qr_epc", lang)])
    elif r.qr == "swiss":
        pay.rows.append(("", text_of("pr_qr_swiss", lang)))
        doc.swiss = swiss_part(r)
    elif r.method == "transfer":
        pay.rows.append(("", text_of("pr_qr_none", lang, run.currency)))
    doc.sections.append(pay)
    return doc


def swiss_part(r: Request) -> pdfs.SwissPart:
    """The payment part prints exactly what the QR code holds (read back from the payload)."""
    labels = {k: text_of(f"qrb_{k}", r.lang) for k in ("receipt", "payment_part", "account", "reference",
                                                       "additional", "payable_by", "payable_by_blank", "currency",
                                                       "amount", "acceptance", "separate")}
    printed = qrpay.swiss_printed(r.payload)
    return pdfs.SwissPart(modules=qrpay.matrix(r.payload), labels=labels, account=printed.account,
                          reference=printed.reference, additional=printed.additional, debtor=printed.debtor,
                          currency=printed.currency, amount=printed.amount)


class RunNotFinal(Exception):
    """The run of a queued payment request is no longer final (cancelled): the e-mail must not go out."""


class PaidMeanwhile(Exception):
    """A queued request's or reminder's claim has been paid (or settled) meanwhile: it must not go out."""


def open_of(s: Session, item_id: int) -> int:
    """What is owed on a claim now; 0 when nothing is (paid, settled, or not owed yet)."""
    from .payments import core

    state = core.claim(s, item_id)
    return max(state.open_cents, 0) if state.state in core.OWED else 0


def _reminder_due(s: Session, item: FeeItem, level: int, message_id: int) -> str:
    """The day to pay by of the reminder sent with this message (a later one may name another day)."""
    from .payments.models import PaymentReminder

    return s.scalar(select(PaymentReminder.due_on).where(
        PaymentReminder.item_id == item.id, PaymentReminder.level == level,
        PaymentReminder.message_id == message_id).order_by(PaymentReminder.id.desc()).limit(1)) or ""


def _request(s: Session, item_id: int, lang: str, level: int, message_id: int, f: FeeSettings | None = None,
             head: Letterhead | None = None) -> Request:
    """One payment request (or reminder, `level` 1 or 2) for a message in the recipient's language. Raises RunNotFinal
    if the run was cancelled meanwhile, PaidMeanwhile if the claim is settled; asks for what is still open."""
    item = s.get(FeeItem, item_id)
    run = s.get(FeeRun, item.run_id) if item else None
    if item is None or run is None:
        raise NotFound()
    if run.status != "final":
        raise RunNotFinal()
    owed = open_of(s, item.id)
    if not owed:
        raise PaidMeanwhile()
    lang = lang if lang in LANGUAGES else "en"
    if level:
        due_on = _reminder_due(s, item, level, message_id)
        return build(s, run, item, lang, f, head, payer_language=False, level=level, open_cents=owed, due_on=due_on)
    return build(s, run, item, lang, f, head, payer_language=False, open_cents=owed)


def _subject(r: Request) -> str:
    return r.head.own(f"pr_mail_subject_reminder{r.level}" if r.level else "pr_mail_subject", r.lang,
                      club=r.head.short, period=_period(r.run, r.lang))


def _lines(r: Request, name: str) -> list[str]:
    """The text of a request in a message (e-mail and WhatsApp): greeting, what for, how to pay."""
    lang, own = r.lang, r.head.own
    amount = money.format_amount(r.open_cents, r.run.currency, lang)
    due = shown(r.due, lang) if r.due else ""
    # a request names the whole claim and what was paid already, a reminder what is still open
    whole = amount if r.level else money.format_amount(r.item.amount_cents, r.run.currency, lang)
    lines = [own("pr_mail_hello", lang, name=name), "",
             own.rich(f"pr_mail_reminder{r.level}" if r.level else "pr_mail_fees", lang, period=_period(r.run, lang),
                 names=_names(r.item), amount=whole, due=due), "",
             text_of("pr_cash_intro" if r.method == "cash" else "pr_transfer_intro", lang, amount, due), ""]
    if not r.level and r.open_cents != r.item.amount_cents:
        paid = money.format_amount(r.item.amount_cents - r.open_cents, r.run.currency, lang)
        lines[3:3] = ["", f"{text_of('pr_paid_already', lang)}: {paid}"]
    if r.method == "transfer":
        if not r.account.usable:
            lines.append(text_of("pr_no_account", lang))
        lines.append(f"{text_of('pr_recipient', lang)}: {r.account.name}")
        if r.account.iban:
            lines.append(f"{text_of('pr_iban', lang)}: {iban.grouped(r.account.iban)}")
            if r.account.bic:
                lines.append(f"{text_of('pr_bic', lang)}: {r.account.bic}")
        elif r.account.details:
            lines.append(f"{text_of('pr_account', lang)}: {r.account.details}")
    lines += [f"{text_of('pr_amount', lang)}: {amount}",
              f"{text_of('pr_reference', lang)}: {qrpay.grouped_reference(r.reference)}"]
    if due:
        lines.append(f"{text_of('pr_due_on', lang)}: {due}")
    return lines


def mail(s: Session, item_id: int, lang: str, name: str, level: int = 0,
         message_id: int = 0) -> tuple[str, str, list[tuple[str, str, bytes]]]:
    """The e-mail of one payment request or reminder: subject, text and attachments (PDF, and the QR code as PNG).
    Raises what `_request` raises."""
    r = _request(s, item_id, lang, level, message_id)
    lang = r.lang
    lines = [*_lines(r, name), "", text_of("pr_mail_attached", lang)]
    files: list[tuple[str, str, bytes]] = []
    stem = f"{text_of('pr_file', lang)}-{r.run.period_start[:7]}-{r.item.id}"
    files.append((f"{stem}.pdf", "application/pdf", pdfs.render(document(r)).data))
    if r.payload:
        lines.append(text_of("pr_mail_qr", lang))
        files.append((f"{stem}-qr.png", "image/png", qrpay.png(r.payload, swiss_cross=r.qr == "swiss")))
    return _subject(r), richtext.join(lines, "\n"), files


def whatsapp(s: Session, item_id: int, lang: str, name: str, level: int = 0, message_id: int = 0,
             f: FeeSettings | None = None, head: Letterhead | None = None) -> str:
    """The WhatsApp text of one payment request or reminder (the subject in bold above it). Raises what `_request`
    raises."""
    r = _request(s, item_id, lang, level, message_id, f, head)
    return messages.whatsapp_text(_subject(r), richtext.join(_lines(r, name), "\n"))


# --- commands --------------------------------------------------------------------------------------------------------

def _run(s: Session, run_id: int) -> FeeRun:
    run = s.get(FeeRun, run_id)
    if run is None:
        raise NotFound()
    return run


def _final(s: Session, run_id: int) -> FeeRun:
    run = _run(s, run_id)
    if run.status != "final":
        raise CommandError("requests_need_final", 409)
    return run


def _request_items(s: Session, run: FeeRun, item_ids: list[int] | None = None) -> list[FeeItem]:
    query = select(FeeItem).where(FeeItem.run_id == run.id).order_by(FeeItem.payer_name.collate("vh_fold"),
                                                                       FeeItem.id)
    items = [i for i in s.scalars(query) if needs_request(i)]
    if item_ids is not None:
        wanted = set(item_ids)
        items = [i for i in items if i.id in wanted]
        if len(items) != len(wanted):
            raise NotFound()
    if not items:
        raise CommandError("no_requests", 409)
    return items


class ClaimsIn(In):
    id: int
    format: Literal["csv", "xlsx"] = "xlsx"
    encoding: sheets.Encoding = "utf-8"
    delimiter: sheets.Delimiter = ";"


@command("fee_run_claims", "The claims of a fee run as CSV or XLSX: per payer what they owe, for whom, how they pay, "
         "the reference and the date to pay by (a draft too). Every download is written to the audit log.",
         input=ClaimsIn, output=None, method="GET", path="/fees/runs/{id}/claims", tag="fees", audit=True,
         write=True)
def fee_run_claims(ctx: Context, p: ClaimsIn) -> FileResult:
    modules.require(ctx, MODULE)
    s, lang = ctx.session, ctx.lang
    run = _run(s, p.id)
    account = club_account(s, fee_settings(s))
    head = [text_of(f"claims_col_{c}", lang) for c in ("run", "period", "member_no", "payer", "email", "for",
                                                         "amount", "currency", "method", "state", "reference",
                                                         "due_on")]
    rows = []
    payers = {m.id: m for m in s.scalars(select(Member).where(Member.id.in_(
        select(FeeItem.payer_member_id).where(FeeItem.run_id == run.id))))}
    for item in s.scalars(select(FeeItem).where(FeeItem.run_id == run.id)
                          .order_by(FeeItem.payer_name.collate("vh_fold"), FeeItem.id)):
        payer = payers.get(item.payer_member_id or 0)
        final = run.status != "draft"
        method = _method(item) if final else ("sepa" if not item.problem else
                                              "cash" if item.problem == "cash" else "transfer")
        if item.problem and item.problem not in ("cash", "transfer"):
            state = text_of(f"claim_problem_{item.problem}", lang)
        elif item.end_to_end_id:
            state = text_of("claim_debited", lang)
        else:
            state = "" if final else text_of("claim_draft", lang)
        if item.problem and item.problem not in ("cash", "transfer") and item.problem != "no_payer":
            method = "transfer"  # asked with a payment request
        amount: object = money.to_decimal(item.amount_cents, run.currency)
        if p.format == "csv":
            amount = money.plain(item.amount_cents, run.currency)
            if lang == "de" and p.delimiter != ",":
                amount = str(amount).replace(".", ",")
        rows.append([run.id, f"{run.period_start} – {run.period_end}", payer.member_no if payer else "",
                     item.payer_name, payer.email if payer else "", _names(item), amount, run.currency,
                     text_of(f"method_{method}", lang) if item.problem != "no_payer" else "", state,
                     reference(run, item, account) if final and item.problem != "no_payer" else "",
                     date.fromisoformat(run.due_on) if run.due_on and needs_request(item) else None])
    name = f"{text_of('claims_sheet', lang).lower()}-{run.period_start}-{run.period_end}-{run.id}.{p.format}"
    if p.format == "csv":
        csv = sheets.CsvWriter(p.encoding, p.delimiter)
        csv.row(head)
        for r in rows:
            csv.row(r)
        data = csv.bytes()
        media = "text/csv; charset=" + ("utf-8" if p.encoding == "utf-8" else "windows-1252")
    else:
        book = sheets.XlsxWriter(lang)
        book.add_sheet(text_of("claims_sheet", lang), head, [6, 24, 12, 26, 28, 36, 12, 8, 16, 22, 30, 12])
        for r in rows:
            book.row([float(x) if isinstance(x, Decimal) else x for x in r])
        data = book.bytes()
        media = sheets.XLSX_MEDIA
    return FileResult(data, media, "", filename=name)


class RequestsIn(In):
    id: int
    item_id: int  # one payer (all of them: fee_run_requests_print, in the background)


@command("fee_run_request", "The payment request of one payer of a final fee run as PDF, with a QR code for banking "
         "apps (EPC in euros, Swiss QR-bill with a Swiss account). Every download is written to the audit log.",
         input=RequestsIn, output=None, method="GET", path="/fees/runs/{id}/requests/{item_id}", tag="fees",
         audit=True, write=True)
def fee_run_request(ctx: Context, p: RequestsIn) -> FileResult:
    modules.require(ctx, MODULE)
    s = ctx.session
    run = _final(s, p.id)
    item = _request_items(s, run, [p.item_id])[0]
    rendered = pdfs.render(document(build(s, run, item, ctx.lang)))
    name = f"{text_of('pr_file', ctx.lang)}-{run.period_start}-{run.id}-{item.id}.pdf"
    return FileResult(rendered.data, "application/pdf", "", filename=name)


class RunRef(In):
    id: int


@command("fee_run_requests_print", "Make the payment requests of everyone in a final fee run who is not in the SEPA "
         "file as one PDF (one page each, for printing), in the background; follow the job (job_get), then fetch the "
         "file once within an hour (fee_requests_file). Written to the audit log.", input=RunRef,
         output=worker.JobOut, method="POST", path="/fees/runs/{id}/requests/print", tag="fees")
def fee_run_requests_print(ctx: Context, p: RunRef) -> BaseModel:
    modules.require(ctx, MODULE)
    s = ctx.session
    run = _final(s, p.id)
    items = _request_items(s, run)
    row = FeeRequestFile(actor=ctx.actor, run_id=run.id, lang=ctx.lang)
    s.add(row)
    s.flush()
    return worker.job_out(worker.create(ctx, "fee_requests", row.id, len(items)), ctx.lang)


def _progress(job_id: int, done: int) -> None:
    def save(s: Session) -> None:
        job = s.get(Job, job_id)
        if job is not None:
            job.done = done

    worker.write(save)


@worker.handler("fee_requests")
def requests_job(run_: worker.Run) -> Iterator[worker.Step]:
    """Render the requests in batches (progress after each), then store the PDF encrypted and temporary."""
    with db.session() as s:
        row = s.get(FeeRequestFile, run_.target_id)
        run = s.get(FeeRun, row.run_id) if row else None
        if row is None or run is None or run.status != "final":
            return
        lang, run_id = row.lang, run.id
        ids = [i.id for i in s.scalars(select(FeeItem).where(FeeItem.run_id == run.id)
                                       .order_by(FeeItem.payer_name.collate("vh_fold"), FeeItem.id))
               if needs_request(i)]
        file_name = f"{text_of('pr_file', lang)}-{run.period_start}-{run.id}.pdf"
    out = pdfs.Renderer()
    for start in range(0, len(ids), BATCH):
        yield worker.Step("fee_requests", 0.0)
        with db.session() as s:
            run = s.get_one(FeeRun, run_id)
            f, head = fee_settings(s), letterhead(s)
            for item in s.scalars(select(FeeItem).where(FeeItem.id.in_(ids[start:start + BATCH]))
                                  .order_by(FeeItem.payer_name.collate("vh_fold"), FeeItem.id)):
                try:
                    out.add(document(build(s, run, item, lang, f, head)))
                except NotFound:
                    continue  # the payer was deleted meanwhile
        _progress(run_.job_id, min(start + BATCH, len(ids)))
    yield worker.Step("fee_requests", 0.0)
    if out.writer is None:
        return
    content = out.finish().data

    def save(s: Session) -> None:
        row = s.get(FeeRequestFile, run_.target_id)
        if row is None:  # cleaned up meanwhile
            return
        stored = filestore.store().save(s, file_name, "application/pdf", content,
                                        owner=f"fee_requests:{row.id}", temporary=True)
        row.file_id = stored.id

    worker.write(save)


def _expired(row: FeeRequestFile) -> bool:
    return datetime.now(UTC) - datetime.fromisoformat(row.created_at) > timedelta(minutes=KEEP_MINUTES)


def _drop(s: Session, row: FeeRequestFile) -> None:
    if row.file_id is not None:
        stored = s.get(StoredFile, row.file_id)
        if stored is not None:
            filestore.delete(s, stored)
    s.delete(row)


def forget_member(s: Session, member_id: int) -> None:
    """A member is deleted for good (archive.py): files of all requests not fetched yet may hold them, so they go;
    a file still being made is left (it is deleted unfetched within the hour)."""
    busy = select(Job.target_id).where(Job.kind == "fee_requests", Job.finished_at.is_(None))
    for row in s.scalars(select(FeeRequestFile).where(FeeRequestFile.id.not_in(busy))):
        _drop(s, row)


archive.on_forget(forget_member)


@worker.housekeeping
def clean_request_files() -> None:
    limit = (datetime.now(UTC) - timedelta(minutes=KEEP_MINUTES)).replace(microsecond=0).isoformat()
    with db.session(write=True) as s:
        busy = select(Job.target_id).where(Job.kind == "fee_requests", Job.finished_at.is_(None))
        for row in s.scalars(select(FeeRequestFile).where(FeeRequestFile.created_at < limit,
                                                          FeeRequestFile.id.not_in(busy))):
            _drop(s, row)


class FileRef(In):
    id: int  # the job's target_id


@command("fee_requests_file", "Fetch the PDF of all payment requests once (only who asked for it); it is deleted "
         "then. Written to the audit log.", input=FileRef, output=None, method="GET",
         path="/fees/request-files/{id}", tag="fees", write=True, audit=False)
def fee_requests_file(ctx: Context, p: FileRef) -> FileResult:
    modules.require(ctx, MODULE)
    s = ctx.session
    row = s.get(FeeRequestFile, p.id)
    if row is None or row.actor != ctx.actor:
        raise NotFound()
    if _expired(row):
        raise CommandError("requests_file_gone", 410)
    if row.file_id is None:
        running = s.scalar(select(Job.id).where(Job.kind == "fee_requests", Job.target_id == row.id,
                                                Job.finished_at.is_(None)))
        raise CommandError("requests_file_not_ready", 409) if running else NotFound()
    stored = s.get(StoredFile, row.file_id)
    if stored is None:
        raise NotFound()
    content = filestore.read(stored)
    name, media, etag = stored.name, stored.media_type, stored.sha256[:16]
    _drop(s, row)
    audit(ctx, "fee_requests_file", str(p.id))
    return FileResult(content, media, etag, filename=name)


class RecipientRow(Out):
    item_id: int
    payer_name: str
    amount_cents: int
    method: str  # transfer | cash
    emails: list[str]  # who gets the e-mail (the payer, contacts who receive club messages)
    whatsapp: list[str]  # the numbers WhatsApp reaches (who agreed to it: the payer, those contacts)
    sent: int  # e-mails and WhatsApp messages of this request sent, being sent or waiting to be sent
    by_hand: int  # of these, still to be sent from one's own WhatsApp
    settled: bool  # paid (or settled) already: not asked any more


class RequestsOverview(Out):
    items: list[RecipientRow]
    qr: QrKind  # the QR code transfer requests get
    email_ready: bool  # module "messages" on and a mail server set up
    may_send: bool  # the caller may send messages (right "messages")
    # all counts are of payers who still owe something
    by_email: int  # payers somebody can be reached for by e-mail
    without_email: int  # payers nobody can be reached for by e-mail: print their request
    not_sent: int  # payers with an address who have not been sent one yet
    whatsapp_mode: messages.WhatsAppMode  # links: from one's own phone; api: over the club's number
    whatsapp_ready: bool  # module "messages" on, and the club's number set up if it is used
    by_whatsapp: int  # payers somebody can be reached for by WhatsApp
    without_whatsapp: int  # payers nobody can be reached for by WhatsApp
    whatsapp_not_sent: int  # payers WhatsApp reaches who have not been sent one yet (by either way)


SendWay = Literal["email", "whatsapp"]


def _people(s: Session, payer_id: int | None, lang: str) -> list[messages.Person]:
    """The payer and the contacts who receive club messages, with the addresses of both ways; nobody for an archived
    payer (archived members get no messages: print theirs)."""
    payer = s.get(Member, payer_id) if payer_id else None
    if payer is None or payer.archived_on is not None:
        return []
    return messages.resolve(s, messages.Audience(kind="members", ids=[payer.id]), "both", "duty", lang)[0]


def _addresses(people: list[messages.Person], way: SendWay) -> dict[str, tuple[str, messages.Person]]:
    """Each address once, with the first person behind it."""
    out: dict[str, tuple[str, messages.Person]] = {}
    for x in people:
        address = x.email if way == "email" else x.whatsapp
        if address:
            out.setdefault(address.lower(), (address, x))
    return out


SENT_STATES = ("sent", "sending", "pending", "demo", "done")
BY_HAND_STATES = ("open", "opened")  # listed to be sent from one's own WhatsApp


def _sent(s: Session, item_ids: list[int]) -> dict[int, tuple[int, int]]:
    """Per item: requests (no reminders) sent or on their way, and how many of them wait to be sent by hand (as long
    as the person may still get them)."""
    out: dict[int, tuple[int, int]] = {}
    for r in s.scalars(select(MessageRecipient).join(Message).where(
            MessageRecipient.fee_item_id.in_(item_ids), Message.reminder_level == 0, Message.purpose == "",
            MessageRecipient.status.in_(SENT_STATES + BY_HAND_STATES))):
        by_hand = r.status in BY_HAND_STATES
        if r.fee_item_id is None or (by_hand and messages.still_reaches(s, r, "duty")):
            continue
        n, hand = out.get(r.fee_item_id, (0, 0))
        out[r.fee_item_id] = n + 1, hand + by_hand
    return out


def check_way(s: Session, ctx: Context, way: SendWay) -> messages.MessageSettings:
    """May the caller send payment requests and reminders this way, and is it set up? The settings to send with."""
    if not _may_send(ctx):
        raise CommandError("forbidden", 403)
    cfg = messages.sending_settings(s)
    if way == "email":
        if not modules.enabled(s).get("messages") or not messages.email_ready(cfg):
            raise CommandError("requests_need_messages", 409)
        return cfg
    modules.require(ctx, "messages")
    if cfg.whatsapp_mode == "api" and not messages.whatsapp_api_ready(cfg):
        raise CommandError("whatsapp_not_set_up", 409)
    return cfg


def add_recipients(s: Session, m: Message, item: FeeItem, way: SendWay, lang: str) -> int:
    """Everyone who gets the message of one claim (the payer, contacts who receive club messages), each address once;
    returns how many. WhatsApp without a club number is listed to be sent by hand."""
    found = _addresses(_people(s, item.payer_member_id, lang), way)
    for address, x in found.values():
        s.add(MessageRecipient(message_id=m.id, member_id=x.member_id, contact_id=x.contact_id, name=x.name,
                               channel=way, address=address, lang=x.lang,
                               status="open" if way == "whatsapp" and m.whatsapp_mode == "links" else "pending",
                               people=json.dumps([x.key]), as_member=x.contact_id is None,
                               about=", ".join(x.about) if x.contact_id else "", fee_item_id=item.id))
    return len(found)


def owing(s: Session, items: list[FeeItem]) -> set[int]:
    """The items something is still owed on."""
    from .payments import core

    return {c.item.id for c in core.claims(s, items) if c.state in core.OWED and c.open_cents > 0}


def _may_send(ctx: Context) -> bool:
    return ctx.rights is None or roles.allows(ctx.rights, "messages")


@command("fee_run_requests_overview", "Who gets a payment request of a final fee run, who can be reached by e-mail "
         "and by WhatsApp (the payer, and contacts who receive club messages) and who has been sent one. Sends "
         "nothing.",
         input=RunRef, output=RequestsOverview, method="GET", path="/fees/runs/{id}/requests/overview", tag="fees")
def fee_run_requests_overview(ctx: Context, p: RunRef) -> RequestsOverview:
    modules.require(ctx, MODULE)
    s = ctx.session
    run = _final(s, p.id)
    items = _request_items(s, run)
    sent = _sent(s, [i.id for i in items])
    owed = owing(s, items)
    rows = []
    for i in items:
        people = _people(s, i.payer_member_id, ctx.lang)
        n, by_hand = sent.get(i.id, (0, 0))
        settled = i.id not in owed
        rows.append(RecipientRow(
            item_id=i.id, payer_name=i.payer_name, amount_cents=i.amount_cents, method=_method(i),
            emails=[a for a, _ in _addresses(people, "email").values()],
            whatsapp=[f"+{a}" for a, _ in _addresses(people, "whatsapp").values()],
            sent=n - by_hand if settled else n, by_hand=0 if settled else by_hand, settled=settled))
    due = [r for r in rows if not r.settled]
    on = modules.enabled(s).get("messages", False)
    cfg = messages.sending_settings(s)
    return RequestsOverview(items=rows, qr=qr_kind(run.currency, club_account(s, fee_settings(s))),
                            email_ready=bool(on and messages.email_ready(cfg)),
                            may_send=_may_send(ctx), by_email=sum(1 for r in due if r.emails),
                            without_email=sum(1 for r in due if not r.emails),
                            not_sent=sum(1 for r in due if r.emails and not r.sent),
                            whatsapp_mode=cfg.whatsapp_mode,
                            whatsapp_ready=bool(on and (cfg.whatsapp_mode == "links"
                                                        or messages.whatsapp_api_ready(cfg))),
                            by_whatsapp=sum(1 for r in due if r.whatsapp),
                            without_whatsapp=sum(1 for r in due if not r.whatsapp),
                            whatsapp_not_sent=sum(1 for r in due if r.whatsapp and not r.sent))


class SendIn(In):
    id: int
    item_ids: list[int] | None = None  # left out: everyone who gets a request
    way: SendWay = "email"
    again: bool = False  # also to those already sent one by either way (else they are left out)


class SendOut(Out):
    message_id: int  # follow it under Messages › Sent
    emails: int
    without_email: int  # e-mail: payers nobody can be reached for
    whatsapp: int  # WhatsApp messages: sent over the club's number, or listed to send by hand
    without_whatsapp: int  # WhatsApp: payers nobody can be reached for
    skipped_sent: int  # left out: already sent one (again = false)


@command("fee_run_requests_send", "Send the payment requests of a final fee run (kind \"duty\": it reaches those who "
         "opted out of information). By e-mail in the background: each recipient gets their own amount, reference and "
         "PDF, and the QR code as a picture. By WhatsApp as a text with amount, day to pay by, account and reference, "
         "to those who agreed to it: over the club's number in the background, else listed in the message to send from "
         "one's own phone. Payers who owe nothing any more are left out, and those already sent one (or listed for it) "
         "by either way unless again is true. Needs the module "
         "\"Messages\" (for e-mail with a mail server), and the right to send messages too.", input=SendIn,
         output=SendOut, method="POST", path="/fees/runs/{id}/requests/send", tag="fees")
def fee_run_requests_send(ctx: Context, p: SendIn) -> SendOut:
    modules.require(ctx, MODULE)
    s = ctx.session
    run = _final(s, p.id)
    items = _request_items(s, run, p.item_ids)
    cfg = check_way(s, ctx, p.way)
    owed = owing(s, items)
    items = [i for i in items if i.id in owed]
    if not items:
        raise CommandError("payment_nothing_open", 409)
    skipped = 0
    if not p.again:
        sent = _sent(s, [i.id for i in items])
        skipped = sum(1 for i in items if sent.get(i.id))
        items = [i for i in items if not sent.get(i.id)]
        if not items:
            raise CommandError("requests_all_sent", 409)
    period = _period(run, ctx.lang)
    m = Message(created_by=ctx.actor, audience_kind="members",
                **messages.named((i.payer_member_id, i.payer_name) for i in items), channels=p.way,
                whatsapp_mode=cfg.whatsapp_mode if p.way == "whatsapp" else "",
                subject=text_of("pr_mail_subject", ctx.lang, letterhead(s).short, period),
                body=text_of("pr_mail_body", ctx.lang, run.id, period), reply_to=cfg.reply_to, lang=ctx.lang,
                kind="duty", route=p.way, fee_run_id=run.id)
    s.add(m)
    s.flush()
    counts = [add_recipients(s, m, item, p.way, ctx.lang) for item in items]
    n, without = sum(counts), counts.count(0)
    if not n:
        raise CommandError("requests_all_sent", 409) if skipped else CommandError("no_recipients", 400)
    s.flush()
    messages.start_job(ctx, m)
    by_mail = p.way == "email"
    return SendOut(message_id=m.id, emails=n if by_mail else 0, without_email=without if by_mail else 0,
                   whatsapp=0 if by_mail else n, without_whatsapp=0 if by_mail else without, skipped_sent=skipped)


def cancel_pending(s: Session, run_id: int) -> int:
    """A run is cancelled: payment requests of it not sent yet are skipped (also when sending is resumed later)."""
    rows = list(s.scalars(select(MessageRecipient).join(Message).where(
        Message.fee_run_id == run_id, MessageRecipient.status.in_(("pending", "failed", *BY_HAND_STATES)))))
    for r in rows:
        r.status, r.error = "skipped", "run_cancelled"
    return len(rows)
