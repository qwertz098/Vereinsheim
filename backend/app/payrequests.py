"""Claims and payment requests of a fee run (module "fees"), for every currency and every payer not in the SEPA file.

Kristian, 2026-12-21: "dann lassen wir für andere währungen wie dollar, pfund und CHF SEPA weg. da können wir ja csv
export u.ä. anbieten" and "zahlungsaufforderung auch bei SEPA (sepa ist ja nicht immer aktiv in jedem verein) per
Nachricht/PDf und QR CODE". So a run gives:
- the claims as CSV or XLSX (every payer, draft or final; texts defused by `sheets`);
- a payment request per payer who is not in the SEPA file (transfer and cash payers, and those direct debit could
  not reach), as PDF in the payer's language with the club's letterhead: what for, amount, the club's account, a
  reference and the date to pay by, and a QR code a banking app reads: the EPC QR code ("GiroCode") in euros, the
  Swiss QR-bill in francs (QR reference with a QR-IBAN, else an RF creditor reference), none in other currencies;
- the same by e-mail through the messages' outbox (kind "duty": opting out of information does not stop it), each
  recipient with their own text, the PDF and the QR code as a picture. WhatsApp is not offered: a link opens WhatsApp
  with a text only (no PDF), and bank details are better not passed through Meta (decisions 2026-12-21).

The reference of a payer is the same every time (made from run and item), so a payment can be matched later.
"""

import json
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Literal

from sqlalchemy import select
from sqlalchemy.orm import Session

from . import iban, messages, modules, money, pdfs, qrpay, sheets
from . import settings as club_settings
from .commands import CommandError, Context, FileResult, NotFound, command
from .dates import shown
from .documents import _picture
from .feeruns import MODULE, FeeSettings, Line, fee_settings, needs_request
from .i18n import LANGUAGES
from .i18n import message as text_of
from .models import FeeItem, FeeRun, Member, Message, MessageRecipient
from .schemas import In, Out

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

    @property
    def usable(self) -> bool:
        return bool(self.iban or self.details)


def club_account(s: Session, f: FeeSettings) -> Account:
    look = club_settings.load(s, "look", club_settings.ClubLook)
    return Account(name=f.creditor_name or look.name, iban=f.creditor_iban, bic=f.creditor_bic,
                   details=f.account_details, street=f.creditor_street, postcode=f.creditor_postcode,
                   town=f.creditor_city, country=f.creditor_country)


QrKind = Literal["epc", "swiss", ""]


def qr_kind(currency: str, account: Account) -> QrKind:
    """Which QR code a transfer gets: EPC in euros (an IBAN), the Swiss QR-bill in francs (a Swiss or Liechtenstein
    IBAN and the club's address), else none."""
    if currency == "EUR" and account.iban:
        return "epc"
    if currency == "CHF" and account.iban[:2] in ("CH", "LI") and qrpay.SwissAddress(
            account.name, account.street, account.postcode, account.town, account.country).complete():
        return "swiss"
    return ""


def reference(run: FeeRun, item: FeeItem, account: Account) -> str:
    """The payer's reference: a QR reference with a QR-IBAN in francs, else an RF creditor reference."""
    return qrpay.item_reference(run.id, item.id, run.currency == "CHF" and qrpay.is_qr_iban(account.iban))


def _lang(member: Member | None, fallback: str) -> str:
    return member.language if member is not None and member.language in LANGUAGES else fallback


def _period(run: FeeRun, lang: str) -> str:
    return f"{shown(run.period_start, lang)} – {shown(run.period_end, lang)}"


def _method(item: FeeItem) -> str:
    if item.end_to_end_id:
        return "sepa"
    return "cash" if item.problem == "cash" else "transfer"


def _positions(item: FeeItem, lang: str) -> list[tuple[str, int]]:
    """What the amount is for, one row per fee (a family fee names everyone it covers)."""
    grouped: dict[str, tuple[list[str], Line]] = {}
    amounts: dict[str, int] = {}
    for x in json.loads(item.lines):
        line = Line(**x)
        names, first = grouped.setdefault(line.key, ([], line))
        if line.name not in names:
            names.append(line.name)
        amounts[line.key] = amounts.get(line.key, 0) + line.amount_cents
    out = []
    for key, (names, line) in grouped.items():
        if line.kind == "admission":
            what = text_of("pr_admission", lang)
        else:
            what = text_of("pr_family" if line.kind == "family" else "pr_base", lang)
            what += ", " + (text_of("pr_one_month", lang) if line.months == 1 else text_of("pr_months", lang,
                                                                                            line.months))
        place = f" · {line.department}" if line.department else ""
        out.append((f"{', '.join(names)}{place} · {what}", amounts[key]))
    return out


def _names(item: FeeItem) -> str:
    return ", ".join(dict.fromkeys(Line(**x).name for x in json.loads(item.lines)))


def _epc(run: FeeRun, item: FeeItem, account: Account, ref: str, club: str, lang: str) -> str:
    return qrpay.epc_payload(qrpay.EpcTransfer(
        name=account.name, iban=account.iban, bic=account.bic, amount_minor=item.amount_cents, reference=ref,
        note=text_of("pr_note", lang, club, f"{run.period_start[:7]}/{run.period_end[:7]}")))


def _debtor(payer: Member) -> qrpay.SwissAddress:
    return qrpay.SwissAddress(payer.account_holder or f"{payer.first_name} {payer.last_name}", payer.street,
                              payer.postcode, payer.city, payer.country)


def _swiss(run: FeeRun, item: FeeItem, account: Account, ref: str, payer: Member, club: str,
           lang: str) -> qrpay.SwissBill:
    return qrpay.SwissBill(
        iban=account.iban, creditor=qrpay.SwissAddress(account.name, account.street, account.postcode, account.town,
                                                       account.country),
        currency=run.currency, amount_minor=item.amount_cents, reference=ref,
        message=text_of("pr_note", lang, club, f"{run.period_start[:7]}/{run.period_end[:7]}"), debtor=_debtor(payer))


@dataclass
class Request:
    """Everything one payment request shows."""

    run: FeeRun
    item: FeeItem
    payer: Member
    lang: str
    account: Account
    reference: str
    method: str  # transfer | cash
    qr: QrKind
    payload: str  # the QR code's text ("" without)
    club: str


def build(s: Session, run: FeeRun, item: FeeItem, fallback_lang: str, f: FeeSettings | None = None) -> Request:
    f = f or fee_settings(s)
    payer = s.get(Member, item.payer_member_id) if item.payer_member_id else None
    if payer is None:
        raise NotFound()
    look = club_settings.load(s, "look", club_settings.ClubLook)
    club = look.short_name or look.name
    lang = _lang(payer, fallback_lang)
    account = club_account(s, f)
    ref = reference(run, item, account)
    method = _method(item)
    kind: QrKind = qr_kind(run.currency, account) if method == "transfer" else ""
    payload = ""
    if kind == "epc":
        payload = _epc(run, item, account, ref, club, lang)
    elif kind == "swiss":
        payload = qrpay.swiss_payload(_swiss(run, item, account, ref, payer, club, lang))
    return Request(run, item, payer, lang, account, ref, method, kind, payload, club)


def _address(m: Member) -> list[str]:
    return [x for x in (f"{m.first_name} {m.last_name}", m.street, f"{m.postcode} {m.city}".strip()) if x]


def document(s: Session, r: Request) -> pdfs.Document:
    lang, run, item = r.lang, r.run, r.item
    look = club_settings.load(s, "look", club_settings.ClubLook)
    amount = money.format_amount(item.amount_cents, run.currency, lang)
    due = shown(run.due_on, lang) if run.due_on else ""
    doc = pdfs.Document(title=text_of("pr_title", lang), club=look.name, logo=_picture(s),
                        footer=text_of("doc_footer", lang, look.name, shown(run.finalized_at[:10] if run.finalized_at
                                                                              else run.created_at[:10], lang)),
                        transliteration_note=text_of("doc_transliterated", lang))
    doc.sections.append(pdfs.Section(text_of("pr_to", lang), [("", "\n".join(_address(r.payer)))]))
    rows = [(what, money.format_amount(cents, run.currency, lang)) for what, cents in _positions(item, lang)]
    rows.append((text_of("pr_total", lang), amount))
    doc.sections.append(pdfs.Section(text_of("pr_fees", lang, _period(run, lang)), rows))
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
        doc.swiss = _swiss_part(r)
    elif r.method == "transfer":
        pay.rows.append(("", text_of("pr_qr_none", lang, run.currency)))
    doc.sections.append(pay)
    return doc


def _swiss_part(r: Request) -> pdfs.SwissPart:
    lang, a = r.lang, r.account
    labels = {k: text_of(f"qrb_{k}", lang) for k in ("receipt", "payment_part", "account", "reference", "additional",
                                                     "payable_by", "payable_by_blank", "currency", "amount",
                                                     "acceptance", "separate")}
    debtor = _debtor(r.payer)
    debtor_lines = [debtor.name, debtor.street, f"{debtor.country}-{debtor.postcode} {debtor.town}"] \
        if debtor.complete() else []
    return pdfs.SwissPart(
        modules=qrpay.matrix(r.payload), labels=labels,
        account=[iban.grouped(a.iban), a.name, a.street, f"{a.country}-{a.postcode} {a.town}"],
        reference=qrpay.grouped_reference(r.reference),
        additional=text_of("pr_note", lang, r.club, f"{r.run.period_start[:7]}/{r.run.period_end[:7]}"),
        debtor=[x for x in debtor_lines if x], currency=r.run.currency,
        amount=qrpay.swiss_amount_text(r.item.amount_cents))


def mail(s: Session, item_id: int, fallback_lang: str, name: str) -> tuple[str, str, list[tuple[str, str, bytes]]]:
    """The e-mail of one payment request: subject, text and attachments (PDF, and the QR code as PNG)."""
    item = s.get(FeeItem, item_id)
    run = s.get(FeeRun, item.run_id) if item else None
    if item is None or run is None:
        raise NotFound()
    r = build(s, run, item, fallback_lang)
    lang = fallback_lang if fallback_lang in LANGUAGES else r.lang
    r.lang = lang
    amount = money.format_amount(item.amount_cents, run.currency, lang)
    due = shown(run.due_on, lang) if run.due_on else ""
    period = _period(run, lang)
    lines = [text_of("pr_mail_hello", lang, name), "",
             text_of("pr_mail_fees", lang, period, _names(item), amount), "",
             text_of("pr_cash_intro" if r.method == "cash" else "pr_transfer_intro", lang, amount, due), ""]
    if r.method == "transfer":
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
    lines += ["", text_of("pr_mail_attached", lang)]
    files: list[tuple[str, str, bytes]] = []
    stem = f"{text_of('pr_file', lang)}-{run.period_start[:7]}-{item.id}"
    files.append((f"{stem}.pdf", "application/pdf", pdfs.render(document(s, r)).data))
    if r.payload:
        lines.append(text_of("pr_mail_qr", lang))
        files.append((f"{stem}-qr.png", "image/png", qrpay.png(r.payload, swiss_cross=r.qr == "swiss")))
    subject = text_of("pr_mail_subject", lang, r.club, period)
    return subject, "\n".join(lines), files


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
    item_id: int | None = None  # one payer; left out: everyone who gets a request, one page each


@command("fee_run_requests", "Payment requests of a final fee run as PDF, with a QR code for banking apps (EPC in "
         "euros, Swiss QR-bill in francs): one payer, or everyone who is not in the SEPA file, one page each (for "
         "printing). Every download is written to the audit log.", input=RequestsIn, output=None, method="GET",
         path="/fees/runs/{id}/requests", tag="fees", audit=True, write=True)
def fee_run_requests(ctx: Context, p: RequestsIn) -> FileResult:
    modules.require(ctx, MODULE)
    s = ctx.session
    run = _final(s, p.id)
    f = fee_settings(s)
    items = _request_items(s, run, [p.item_id] if p.item_id is not None else None)
    rendered = pdfs.render_all([document(s, build(s, run, i, ctx.lang, f)) for i in items])
    stem = text_of("pr_file", ctx.lang)
    name = f"{stem}-{run.period_start}-{run.id}" + (f"-{p.item_id}" if p.item_id is not None else "") + ".pdf"
    return FileResult(rendered.data, "application/pdf", "", filename=name)


class RecipientRow(Out):
    item_id: int
    payer_name: str
    amount_cents: int
    method: str  # transfer | cash
    emails: list[str]  # who gets the e-mail (the payer, contacts who receive club messages)
    sent: int  # e-mails of this request already sent (or handed to the server)


class RequestsOverview(Out):
    items: list[RecipientRow]
    qr: QrKind  # the QR code transfer requests get
    email_ready: bool  # module "messages" on and a mail server set up
    without_email: int  # payers nobody can be reached for by e-mail: print their request


def _reachable(s: Session, payer_id: int, lang: str) -> list[messages.Person]:
    people, _ = messages.resolve(s, messages.Audience(kind="members", ids=[payer_id]), "email", "duty", lang)
    return [x for x in people if x.email]


@command("fee_run_requests_overview", "Who gets a payment request of a final fee run, and who can be reached by "
         "e-mail (the payer, and contacts who receive club messages). Sends nothing.", input=RequestsIn,
         output=RequestsOverview, method="GET", path="/fees/runs/{id}/requests/overview", tag="fees")
def fee_run_requests_overview(ctx: Context, p: RequestsIn) -> RequestsOverview:
    modules.require(ctx, MODULE)
    s = ctx.session
    run = _final(s, p.id)
    items = _request_items(s, run)
    sent: dict[int, int] = {}
    for fid in s.scalars(select(MessageRecipient.fee_item_id).where(
            MessageRecipient.fee_item_id.in_([i.id for i in items]),
            MessageRecipient.status.in_(("sent", "sending", "pending", "demo")))):
        if fid is not None:
            sent[fid] = sent.get(fid, 0) + 1
    rows = [RecipientRow(item_id=i.id, payer_name=i.payer_name, amount_cents=i.amount_cents, method=_method(i),
                         emails=[x.email for x in _reachable(s, i.payer_member_id or 0, ctx.lang)],
                         sent=sent.get(i.id, 0)) for i in items]
    on = modules.enabled(s).get("messages", False)
    return RequestsOverview(items=rows, qr=qr_kind(run.currency, club_account(s, fee_settings(s))),
                            email_ready=bool(on and messages.email_ready(messages.sending_settings(s))),
                            without_email=sum(1 for r in rows if not r.emails))


class SendIn(In):
    id: int
    item_ids: list[int] | None = None  # left out: everyone who gets a request


class SendOut(Out):
    message_id: int  # follow it under Messages › Sent
    emails: int
    without_email: int


@command("fee_run_requests_send", "Send the payment requests of a final fee run by e-mail in the background (kind "
         "\"duty\": it reaches those who opted out of information): each recipient gets their own amount, reference "
         "and PDF, and the QR code as a picture. Needs the module \"Messages\" with a mail server.", input=SendIn,
         output=SendOut, method="POST", path="/fees/runs/{id}/requests/send", tag="fees")
def fee_run_requests_send(ctx: Context, p: SendIn) -> SendOut:
    modules.require(ctx, MODULE)
    s = ctx.session
    run = _final(s, p.id)
    items = _request_items(s, run, p.item_ids)
    cfg = messages.sending_settings(s)
    if not modules.enabled(s).get("messages") or not messages.email_ready(cfg):
        raise CommandError("requests_need_messages", 409)
    period = _period(run, ctx.lang)
    m = Message(created_by=ctx.actor, audience_kind="members",
                audience_names=json.dumps([i.payer_name for i in items], ensure_ascii=False), channels="email",
                subject=text_of("pr_mail_subject", ctx.lang, club_settings.load(s, "look", club_settings.ClubLook)
                                .name, period),
                body=text_of("pr_mail_body", ctx.lang, run.id, period), reply_to=cfg.reply_to, lang=ctx.lang,
                kind="duty", route="email", fee_run_id=run.id)
    s.add(m)
    s.flush()
    emails = without = 0
    for item in items:
        people = _reachable(s, item.payer_member_id or 0, ctx.lang)
        if not people:
            without += 1
        seen: set[str] = set()
        for x in people:
            if x.email.lower() in seen:
                continue
            seen.add(x.email.lower())
            s.add(MessageRecipient(message_id=m.id, member_id=x.member_id, contact_id=x.contact_id, name=x.name,
                                   channel="email", address=x.email, lang=x.lang, status="pending",
                                   people=json.dumps([x.key]), as_member=x.contact_id is None,
                                   about=", ".join(x.about) if x.contact_id else "", fee_item_id=item.id))
            emails += 1
    if not emails:
        raise CommandError("no_recipients", 400)
    s.flush()
    messages.start_job(ctx, m)
    return SendOut(message_id=m.id, emails=emails, without_email=without)
