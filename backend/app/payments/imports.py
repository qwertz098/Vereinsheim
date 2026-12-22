"""Bank statement import: CAMT.053/054 (and .052), MT940 as a fallback.

Upload → a background job reads the file (camt.py, mt940.py) and suggests for each booking the claim it belongs to →
the treasurer checks the preview, changes or drops suggestions → booking writes the entries. Nothing is booked
without that confirmation.

Matching, in this order (the first two are sure and preselected; the others are suggestions only):
1. the reference of the payment request (RF creditor reference or Swiss QR reference made from run and item), given
   structured or written in the remittance text;
2. the end-to-end id of our own SEPA debit ("VH<run>-<item>"): returned debits, and collections the bank books one by
   one; a collection booked as one amount is matched to its run by the file's message id;
3. a collection booked as one amount with the run's total near its collection date;
4. the amount owed together with the payer's last name in the counterparty's name, if exactly one claim fits.

A booking is booked once: the bank's reference (AcctSvcrRef, else NtryRef, per transaction; made from the booking's
data when the bank gives none), prefixed with the account, is stored with the entry, so reading the same statement
again books nothing twice. Amounts in another currency than the club's are shown but not booked. The uploaded file is
deleted once it is read; the preview's rows go after 30 days (the bookings stay).
"""

import base64
import binascii
import json
import logging
import re
import xml.etree.ElementTree as ET
from collections.abc import Iterator
from datetime import UTC, date, datetime, timedelta
from typing import Annotated

from pydantic import Field, StringConstraints
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from .. import archive, db, filestore, modules, money, qrpay, worker
from .. import settings as club_settings
from ..commands import CommandError, Context, FileResult, NotFound, command
from ..config import settings as env
from ..dates import shown, today
from ..db import fold
from ..feeruns import MODULE, fee_settings
from ..models import FeeItem, FeeRun, Job, Member, StoredFile, utcnow
from ..schemas import ById, Empty, In, Ok, Out
from . import camt, core
from .admin import record_return
from .models import Payment, PaymentImport, PaymentImportEntry

log = logging.getLogger("vereinsheim.payments")
TAG = "payments"
worker.MODULE_OF["payment_import"] = MODULE
MAX_BYTES = 10 * 1024 * 1024
KEEP_DAYS = 30
CHUNK = 500
SURE = ("reference", "end_to_end", "file")
FileData = Annotated[str, StringConstraints(max_length=MAX_BYTES * 4 // 3 + 16, strip_whitespace=True)]


# --- references ------------------------------------------------------------------------------------------------------

_RF = re.compile(r"RF\s?\d\s?\d(?:\s?[A-Z0-9]){1,21}", re.IGNORECASE)
_QRR = re.compile(r"(?<!\d)\d{2}(?:\s?\d{5}){5}(?!\d)")
_E2E = re.compile(r"^VH(\d+)-(\d+)$")


def item_of_reference(ref: str) -> tuple[int, int] | None:
    """(run, item) of a reference made by payrequests.reference: RF + 5 digits run + 7 digits item, or a QR reference
    whose 12 digits before the check digit are run and item."""
    ref = ref.replace(" ", "").upper()
    if ref.startswith("RF") and qrpay.rf_valid(ref):
        body = ref[4:]
        if body.isdigit() and len(body) == 12:
            return int(body[:5]), int(body[5:])
        return None
    if len(ref) == 27 and qrpay.qrr_valid(ref):
        return int(ref[14:19]), int(ref[19:26])
    return None


def references_in(text: str) -> list[str]:
    """Valid RF and QR references written in a text (with or without spaces). Every length of an RF match is
    tried, longest first (the next word may stick to it, and a shorter valid reference may hide in a longer one);
    only those item_of_reference can read are kept, then any other valid one."""
    found: list[str] = []
    for m in _RF.finditer(text):
        candidate = m.group(0).replace(" ", "").upper()
        valid = [candidate[:n] for n in range(len(candidate), 4, -1) if qrpay.rf_valid(candidate[:n])]
        ours = [v for v in valid if item_of_reference(v) is not None]
        found += ours or valid[:1]
    found += [m.group(0).replace(" ", "") for m in _QRR.finditer(text) if qrpay.qrr_valid(m.group(0))]
    return list(dict.fromkeys(found))


# --- matching --------------------------------------------------------------------------------------------------------

class Matcher:
    """What matching needs, loaded once per statement."""

    def __init__(self, s: Session, day: date):
        self.s = s
        self.claims = {c.item.id: c for c in core.claims(s, day=day)}
        self.by_e2e = {c.item.end_to_end_id: c for c in self.claims.values() if c.item.end_to_end_id}
        self.runs = {r.id: r for r in s.scalars(select(FeeRun).where(FeeRun.status == "final",
                                                                      FeeRun.collection_date.is_not(None)))}
        self.by_message = {r.message_id: r for r in self.runs.values() if r.message_id}
        # what each run's collection should bring now: its debits not confirmed yet
        self.expected: dict[int, int] = {}
        for c in self.claims.values():
            if c.state == "expected":
                self.expected[c.run.id] = self.expected.get(c.run.id, 0) + c.item.amount_cents
        # and what the daily job has booked as collected on its own, per run
        self.assumed: dict[int, int] = {run: int(total) for run, total in s.execute(
            select(FeeItem.run_id, func.sum(Payment.amount_cents)).join(Payment, Payment.item_id == FeeItem.id)
            .where(Payment.way == "sepa", Payment.actor == "system").group_by(FeeItem.run_id))}

    def collected_before(self, e: camt.BankEntry) -> bool:
        """The collection of a run whose debits are all booked already (assumed collected): the money must not be
        booked a second time, neither as fees nor as a donation."""
        if e.returned or not e.credit:
            return False
        named = (self.by_message.get(e.message_id) or self.by_message.get(e.message_id.rsplit("-", 1)[0])) \
            if e.message_id else None
        if named is None and e.batch <= 1 and e.end_to_end_id:
            return False  # a single transfer, not a collection
        for r in [named] if named is not None else list(self.runs.values()):
            when = date.fromisoformat(r.collection_date or "")
            if not self.expected.get(r.id) and self.assumed.get(r.id) == e.amount_minor and \
                    (named is not None or when - timedelta(days=3) <= e.booked_on <= when + timedelta(days=21)):
                return True
        return False

    def item(self, run_id: int, item_id: int) -> core.ClaimState | None:
        c = self.claims.get(item_id)
        return c if c is not None and c.run.id == run_id else None

    def match(self, e: camt.BankEntry) -> tuple[int | None, int | None, str, int]:
        """(item, run, how, difference) for a bank entry; (None, None, "", 0) if nothing fits. A run's collection
        is sure only when the amount equals its debits still expected; else the difference is shown."""
        if e.returned:
            c = self.by_e2e.get(e.end_to_end_id)
            if c is not None:
                return c.item.id, None, "end_to_end", 0
            if e.mandate_ref:
                fits = [c for c in self.by_e2e.values() if c.item.mandate_ref == e.mandate_ref
                        and c.item.amount_cents == e.amount_minor]
                if fits:
                    best = max(fits, key=lambda c: (c.run.collection_date or "", c.item.id))
                    return best.item.id, None, "mandate", 0
            return None, None, "", 0
        if not e.credit:
            return None, None, "", 0
        for ref in ([e.reference] if e.reference else []) + references_in(e.remittance):
            found = item_of_reference(ref)
            if found and (c := self.item(*found)) is not None:
                return c.item.id, None, "reference", 0
        if (m := _E2E.match(e.end_to_end_id)) and (c := self.item(int(m.group(1)), int(m.group(2)))) is not None:
            return c.item.id, None, "end_to_end", 0
        run = (self.by_message.get(e.message_id) or self.by_message.get(e.message_id.rsplit("-", 1)[0])) \
            if e.message_id else None  # the file's MsgId, or its PmtInfId ("<MsgId>-RCUR")
        if run is not None:
            difference = e.amount_minor - self.expected.get(run.id, 0)
            return None, run.id, "file" if difference == 0 else "file_differs", difference
        if e.batch > 1 or not e.end_to_end_id:
            for r in self.runs.values():
                when = date.fromisoformat(r.collection_date or "")
                if self.expected.get(r.id) == e.amount_minor and \
                        when - timedelta(days=3) <= e.booked_on <= when + timedelta(days=7):
                    return None, r.id, "file_amount", 0
        words = set(fold(e.counterparty).split())
        if words:
            fits = [c for c in self.claims.values() if c.state in core.OWED and c.open_cents == e.amount_minor
                    and c.item.payer_name and fold(c.item.payer_name).split()[-1] in words]
            if len(fits) == 1:
                return fits[0].item.id, None, "name_amount", 0
        return None, None, "", 0


# --- upload and the job ----------------------------------------------------------------------------------------------

class UploadIn(In):
    file_name: Annotated[str, StringConstraints(max_length=200)] = ""
    data: FileData  # base64


class ImportOut(Out):
    id: int
    file_name: str
    format: str
    status: str  # reading | ready | booked | failed
    error: str  # failed: why, in the reader's language
    account: str
    entries: int
    booked: int  # entries booked from it
    created_at: str
    booked_at: str | None
    job_id: int | None  # reading: the job to follow


class ImportList(Out):
    items: list[ImportOut]


def _import_out(s: Session, row: PaymentImport, lang: str) -> ImportOut:
    from ..i18n import message as text_of

    booked = s.scalar(select(func.count()).select_from(PaymentImportEntry).where(
        PaymentImportEntry.import_id == row.id, PaymentImportEntry.payment_id.is_not(None))) or 0
    job_id = s.scalar(select(Job.id).where(Job.kind == "payment_import", Job.target_id == row.id)
                      .order_by(Job.id.desc()).limit(1))
    error = ""
    if row.error:
        code, *args = json.loads(row.error)
        error = text_of(code, lang, *args)
    return ImportOut(id=row.id, file_name=row.file_name, format=row.format, status=row.status, error=error,
                     account=row.account, entries=row.entries, booked=booked, created_at=row.created_at,
                     booked_at=row.booked_at, job_id=job_id)


@command("payment_import_upload", "Read a bank statement (CAMT.053/054/052 XML, versions 02 to 13, a ZIP of them, or "
         "MT940; at most 10 MB, base64) in the background; then look at its preview (payment_import_get) and book "
         "what fits (payment_import_book). Nothing is booked before that.", input=UploadIn, output=ImportOut,
         method="POST", path="/payments/imports", tag=TAG)
def payment_import_upload(ctx: Context, p: UploadIn) -> ImportOut:
    modules.require(ctx, MODULE)
    s = ctx.session
    try:
        raw = base64.b64decode(p.data, validate=True)
    except (binascii.Error, ValueError) as exc:
        raise CommandError("statement_bad_file", 400) from exc
    if len(raw) > MAX_BYTES:
        raise CommandError("statement_too_large", 413, "10 MB")
    if not raw.strip():
        raise CommandError("import_empty", 400)
    row = PaymentImport(actor=ctx.actor, file_name=p.file_name[:200])
    s.add(row)
    s.flush()
    stored = filestore.store().save(s, f"statement-{row.id}", "application/octet-stream", raw, encrypt=True,
                                    owner=f"payment_import:{row.id}", temporary=True)
    row.file_id = stored.id
    worker.create(ctx, "payment_import", row.id, 0)
    s.flush()
    return _import_out(s, row, ctx.lang)


def _fail(import_id: int, code: str, *args: object) -> None:
    def save(s: Session) -> None:
        row = s.get(PaymentImport, import_id)
        if row is not None:
            row.status, row.error = "failed", json.dumps([code, *[str(a) for a in args]], ensure_ascii=False)
            _drop_file(s, row)

    worker.write(save)


def _drop_file(s: Session, row: PaymentImport) -> None:
    if row.file_id is not None and (stored := s.get(StoredFile, row.file_id)) is not None:
        row.file_id = None
        filestore.delete(s, stored)


@worker.handler("payment_import")
def import_job(run_: worker.Run) -> Iterator[worker.Step]:
    """Read the statement and write its preview. Whatever goes wrong ends in "failed" with the upload deleted, never
    in a job that stops with the file left (review finding 7)."""
    import_id = run_.target_id
    if import_id is None:
        return
    try:
        yield from _read_statement(run_, import_id)
    except camt.StatementError as exc:
        _fail(import_id, exc.code, *exc.args_)
    except Exception:
        log.exception("reading bank statement %s failed", import_id)
        _fail(import_id, "statement_bad_file")


def _read_statement(run_: worker.Run, import_id: int) -> Iterator[worker.Step]:
    with db.session() as s:
        row = s.get(PaymentImport, import_id)
        stored = s.get(StoredFile, row.file_id) if row is not None and row.file_id else None
        if row is None or stored is None:
            return
        data = filestore.read(stored)
        currency = club_settings.currency(s)
    yield worker.Step("payment_import", 0.0)
    statement = camt.read(data, env().timezone)
    del data
    total = len(statement.entries)

    def head(s: Session) -> None:
        job = s.get(Job, run_.job_id)
        if job is not None:
            job.total = total

    worker.write(head)
    with db.session() as s:
        matcher = Matcher(s, today())
        booked: dict[str, int] = {}
        refs = [e.ref for e in statement.entries]
        for start in range(0, len(refs), CHUNK):
            for ref, booked_item in s.execute(select(Payment.base_ref, Payment.item_id).where(
                    Payment.base_ref.in_(refs[start:start + CHUNK]))):
                booked[ref or ""] = booked_item
        elsewhere: dict[str, str] = {}
        for start in range(0, len(refs), CHUNK):
            elsewhere.update(core.booked_elsewhere(s, refs[start:start + CHUNK]))
        made: list[PaymentImportEntry] = []
        seen: set[str] = set()
        for e in statement.entries:
            item_id, run_id, how, difference = matcher.match(e)
            problem = ""
            if not e.booked:
                problem = "not_booked"
            elif e.currency != currency:
                problem = "currency"
            elif e.ref in booked:
                problem, item_id, run_id, how = "booked_before", booked[e.ref], None, ""
            elif e.ref in elsewhere:  # taken by another module (a donation)
                problem, item_id, run_id, how = elsewhere[e.ref], None, None, ""
            elif e.ref in seen:
                problem = "twice"
            elif item_id is None and matcher.collected_before(e):
                problem, run_id, how, difference = "collected_before", None, "", 0
            seen.add(e.ref)
            kind = "return" if e.returned else "credit" if e.credit else "debit"
            if kind == "credit" and run_id is not None:
                kind = "collection"
            made.append(PaymentImportEntry(
                import_id=import_id, bank_ref=e.ref, booked_on=e.booked_on.isoformat(),
                amount_cents=e.amount_minor, currency=e.currency, kind=kind, reason=e.reason,
                charges_cents=min(e.charges_minor, core.MAX_FEE), counterparty=e.counterparty,
                remittance=e.remittance, reference=e.reference, end_to_end_id=e.end_to_end_id,
                match_item_id=item_id, match_run_id=run_id, match_how=how, difference_cents=difference,
                problem=problem))
    for start in range(0, len(made), CHUNK):
        yield worker.Step("payment_import", 0.0)
        part = made[start:start + CHUNK]

        def save(s: Session, part: list[PaymentImportEntry] = part, done: int = start + len(part)) -> None:
            s.add_all(part)
            job = s.get(Job, run_.job_id)
            if job is not None:
                job.done = done

        worker.write(save)

    def finish(s: Session) -> None:
        row = s.get(PaymentImport, import_id)
        if row is None:
            return
        row.status, row.format, row.entries = "ready", statement.format, total
        row.account = _masked(statement.account)
        _drop_file(s, row)

    worker.write(finish)


def _masked(account: str) -> str:
    account = account.replace(" ", "")
    return f"{account[:4]} •••• {account[-4:]}" if len(account) > 8 else account


# --- preview and booking ---------------------------------------------------------------------------------------------

class EntryOut(Out):
    id: int
    booked_on: date
    amount_cents: int
    currency: str
    kind: str  # credit | return | collection | debit
    reason: str
    charges_cents: int  # the bank's charge of a return (passed on as the return fee if the settings say so)
    charges_high: bool  # more than the bank fee of the settings: not ticked, check it
    counterparty: str
    remittance: str
    reference: str
    end_to_end_id: str
    match_item_id: int | None
    match_run_id: int | None
    match_how: str  # reference | end_to_end | mandate | file | file_differs | file_amount | name_amount | ""
    match_label: str  # payer and period of the suggested claim, or the run
    match_open_cents: int | None
    match_payer_id: int | None  # the suggested claim's payer (a split goes to claims of this payer only)
    difference_cents: int  # a run's collection: the amount less the debits still expected
    suggested: bool  # preselected for booking: a sure match without a problem
    problem: str  # not_booked | currency | booked_before | twice | collected_before | donation (booked as a donation)
    payment_id: int | None  # booked


class ImportDetail(ImportOut):
    rows: list[EntryOut]


def _label(c: core.ClaimState | None, run: FeeRun | None, lang: str) -> str:
    if c is not None:
        r = c.run
        period = shown(r.period_start, lang)
        if r.kind != "extra":
            period = f"{period} – {shown(r.period_end, lang)}"
        return f"{c.item.payer_name} · {period}"
    if run is not None:
        return f"{shown(run.period_start, lang)} – {shown(run.period_end, lang)} · {run.file_count}"
    return ""


@command("payment_import_get", "A read bank statement with each booking and the claim suggested for it.", input=ById,
         output=ImportDetail, method="GET", path="/payments/imports/{id}", tag=TAG)
def payment_import_get(ctx: Context, p: ById) -> ImportDetail:
    modules.require(ctx, MODULE)
    s = ctx.session
    row = s.get(PaymentImport, p.id)
    if row is None:
        raise NotFound()
    entries = list(s.scalars(select(PaymentImportEntry).where(PaymentImportEntry.import_id == row.id)
                             .order_by(PaymentImportEntry.id)))
    ids = {e.match_item_id for e in entries if e.match_item_id}
    items = list(s.scalars(select(FeeItem).where(FeeItem.id.in_(ids)))) if ids else []
    states = {c.item.id: c for c in core.claims(s, items)}
    bank_fee = core.payment_settings(s).return_bank_fee_cents
    rows = []
    for e in entries:
        c = states.get(e.match_item_id or 0)
        run = s.get(FeeRun, e.match_run_id) if e.match_run_id else None
        bookable = e.kind != "debit" and not e.problem and (c is not None or run is not None)
        high = e.kind == "return" and e.charges_cents > bank_fee
        rows.append(EntryOut(
            id=e.id, booked_on=date.fromisoformat(e.booked_on), amount_cents=e.amount_cents, currency=e.currency,
            kind=e.kind, reason=e.reason, charges_cents=e.charges_cents, charges_high=high,
            counterparty=e.counterparty, remittance=e.remittance, reference=e.reference,
            end_to_end_id=e.end_to_end_id, match_item_id=e.match_item_id if c is not None else None,
            match_run_id=e.match_run_id, match_how=e.match_how, match_label=_label(c, run, ctx.lang),
            match_open_cents=c.open_cents if c else None,
            match_payer_id=c.item.payer_member_id if c else None, difference_cents=e.difference_cents,
            suggested=bookable and e.payment_id is None and e.match_how in SURE and not high, problem=e.problem,
            payment_id=e.payment_id))
    return ImportDetail(**_import_out(s, row, ctx.lang).model_dump(), rows=rows)


@command("payment_import_list", "Bank statements read in the last 30 days.", input=Empty, output=ImportList,
         method="GET", path="/payments/imports", tag=TAG)
def payment_import_list(ctx: Context, _: Empty) -> ImportList:
    modules.require(ctx, MODULE)
    s = ctx.session
    rows = s.scalars(select(PaymentImport).order_by(PaymentImport.id.desc()))
    return ImportList(items=[_import_out(s, r, ctx.lang) for r in rows])


class Part(In):
    item_id: int
    amount_cents: Annotated[int, Field(ge=1, le=100_000_00)]


class BookRow(In):
    id: int  # the statement's entry
    item_id: int | None = None  # the claim (credits, returns)
    # a credit split over several claims of the same payer (one transfer for two half-years); the parts add up to
    # the entry's amount
    parts: Annotated[list[Part], Field(max_length=50)] | None = None
    run_id: int | None = None  # a collection booked as one amount: the run whose debits it confirms
    charge_fee: bool | None = None  # returns: the return fee as the settings say (null), or yes/no


class BookIn(In):
    id: int
    rows: Annotated[list[BookRow], Field(min_length=1, max_length=camt.MAX_ENTRIES)]


class BookResult(Out):
    entry_id: int
    ok: bool
    code: str  # why it was not booked
    error: str


class BookOut(ImportDetail):
    results: list[BookResult]


@command("payment_import_book", "Book the chosen entries of a read bank statement to their claims: credits as "
         "transfers (or SEPA debits when matched by end-to-end id), also split over several claims of one payer; a "
         "collection booked as one amount to the debits of its run (only when the amounts agree); returns as "
         "returned debits (with the return fee per the settings and the payer's mandate). Each bank booking is "
         "booked once; what cannot be booked is reported and left.", input=BookIn, output=BookOut, method="POST",
         path="/payments/imports/{id}/book", tag=TAG)
def payment_import_book(ctx: Context, p: BookIn) -> BookOut:
    modules.require(ctx, MODULE)
    s = ctx.session
    row = s.get(PaymentImport, p.id)
    if row is None:
        raise NotFound()
    if row.status not in ("ready", "booked"):
        raise CommandError("statement_not_ready", 409)
    results = []
    for want in p.rows:
        e = s.get(PaymentImportEntry, want.id)
        if e is None or e.import_id != row.id:
            raise NotFound()
        savepoint = s.begin_nested()
        try:
            _book(s, ctx, row, e, want)
            savepoint.commit()
            results.append(BookResult(entry_id=e.id, ok=True, code="", error=""))
        except CommandError as exc:
            savepoint.rollback()
            results.append(BookResult(entry_id=want.id, ok=False, code=exc.code, error=exc.text(ctx.lang)))
    row.status, row.booked_at = "booked", utcnow()
    s.flush()
    return BookOut(**payment_import_get(ctx, ById(id=row.id)).model_dump(), results=results)


def _book(s: Session, ctx: Context, row: PaymentImport, e: PaymentImportEntry, want: BookRow) -> None:
    if e.payment_id is not None or e.problem == "booked_before" or core.booked_before(s, e.bank_ref) is not None \
            or core.booked_elsewhere(s, [e.bank_ref]):
        raise CommandError("payment_booked_before", 409)
    if e.problem:
        raise CommandError(f"statement_{e.problem}", 409)
    day = date.fromisoformat(e.booked_on)
    if e.kind == "collection" or (e.kind == "credit" and want.run_id is not None):
        run = s.get(FeeRun, want.run_id) if want.run_id is not None else None
        if run is None or run.status != "final":
            raise NotFound()
        expected = [c for c in core.claims(s, run_ids=[run.id]) if c.state == "expected"]
        if not expected:
            raise CommandError("payment_nothing_open", 409)
        total = sum(c.item.amount_cents for c in expected)
        if total != e.amount_cents:  # a run's collection confirms its debits only when the amounts agree
            raise CommandError("statement_run_differs", 409, e.amount_cents - total)
        first = None
        for c in expected:
            pay = core.book(s, ctx, c.item, c.item.amount_cents, "sepa", day, bank_ref=f"{e.bank_ref}#{c.item.id}",
                            base_ref=e.bank_ref, import_id=row.id)
            first = first or pay
        e.payment_id = first.id if first else None
        return
    if e.kind == "credit" and want.parts:
        if sum(x.amount_cents for x in want.parts) != e.amount_cents:
            raise CommandError("statement_parts_sum", 400)
        states = [core.claim(s, x.item_id) for x in want.parts]
        payers = {st.item.payer_member_id for st in states}
        if len(payers) != 1 or None in payers or len({x.item_id for x in want.parts}) != len(want.parts):
            raise CommandError("payment_other_payer", 409)
        first = None
        for x, st in zip(want.parts, states, strict=True):
            pay = core.book(s, ctx, st.item, x.amount_cents, "transfer", day, bank_ref=f"{e.bank_ref}#{st.item.id}",
                            base_ref=e.bank_ref, import_id=row.id, counterparty=e.counterparty,
                            note=e.remittance[:200])
            first = first or pay
        e.payment_id = first.id if first else None
        return
    if want.item_id is None:
        raise CommandError("statement_no_claim", 400)
    c = core.claim(s, want.item_id)
    if e.kind == "return":
        pay, _, _ = record_return(s, ctx, c.item, day, e.reason or "MS03", charge_fee=want.charge_fee,
                                  bank_fee=e.charges_cents or None, bank_ref=e.bank_ref, import_id=row.id,
                                  counterparty=e.counterparty)
    elif e.kind == "credit":
        way = "sepa" if e.match_how == "end_to_end" and c.item.end_to_end_id and want.item_id == e.match_item_id \
            else "transfer"
        pay = core.book(s, ctx, c.item, e.amount_cents, way, day, bank_ref=e.bank_ref, import_id=row.id,
                        counterparty=e.counterparty, note=e.remittance[:200])
    else:
        raise CommandError("statement_not_ours", 409)
    e.payment_id = pay.id


@command("payment_import_delete", "Remove a read bank statement and its preview; what was booked from it stays.",
         input=ById, output=Ok, method="DELETE", path="/payments/imports/{id}", tag=TAG)
def payment_import_delete(ctx: Context, p: ById) -> Ok:
    modules.require(ctx, MODULE)
    s = ctx.session
    row = s.get(PaymentImport, p.id)
    if row is None:
        raise NotFound()
    if row.status == "reading" and s.scalar(select(Job.id).where(
            Job.kind == "payment_import", Job.target_id == row.id, Job.finished_at.is_(None))) is not None:
        raise CommandError("statement_reading", 409)
    _drop_file(s, row)
    s.delete(row)
    return Ok()


def forget_member(s: Session, member_id: int) -> None:
    """A member is deleted for good: preview rows that belong to their claims go, and rows without a claim that
    name them (the counterparty or the text); booked entries keep the booking."""
    items = select(FeeItem.id).where(FeeItem.payer_member_id == member_id)
    s.execute(delete(PaymentImportEntry).where(PaymentImportEntry.match_item_id.in_(items)))
    m = s.get(Member, member_id)
    if m is None:
        return
    name = fold(f"{m.first_name} {m.last_name}")
    if not name.strip():
        return
    hay = func.vh_fold(PaymentImportEntry.counterparty + " " + PaymentImportEntry.remittance)
    s.execute(delete(PaymentImportEntry).where(PaymentImportEntry.payment_id.is_(None),
                                                func.instr(hay, name) > 0))
    reversed_name = fold(f"{m.last_name} {m.first_name}")
    s.execute(delete(PaymentImportEntry).where(PaymentImportEntry.payment_id.is_(None),
                                                func.instr(hay, reversed_name) > 0))


archive.on_forget(forget_member)


@worker.housekeeping
def clean_imports() -> None:
    limit = (datetime.now(UTC) - timedelta(days=KEEP_DAYS)).replace(microsecond=0).isoformat()
    with db.session(write=True) as s:
        busy = select(Job.target_id).where(Job.kind == "payment_import", Job.finished_at.is_(None))
        for row in s.scalars(select(PaymentImport).where(PaymentImport.created_at < limit,
                                                         PaymentImport.id.not_in(busy))):
            _drop_file(s, row)
            s.delete(row)


# --- a sample statement for the demo ---------------------------------------------------------------------------------

NS = "urn:iso:std:iso:20022:tech:xsd:camt.053.001.08"


@command("payment_import_sample", "A made-up bank statement (camt.053.001.08) that fits the open claims of the demo "
         "or sample club, to try the import: transfers with and without reference, a returned debit, a donation and "
         "a payment out. Only in a demo or sample club.", input=Empty, output=None, method="GET",
         path="/payments/imports/sample", tag=TAG)
def payment_import_sample(ctx: Context, _: Empty) -> FileResult:
    modules.require(ctx, MODULE)
    s = ctx.session
    from .. import demo

    if demo.marker(s) is None:
        raise NotFound()
    return FileResult(sample_statement(s), "application/xml", "", filename="camt053-sample.xml")


def sample_statement(s: Session) -> bytes:
    """Invented bookings for the claims as they are now (references, end-to-end ids and names fit the club)."""
    from ..payrequests import club_account, reference

    currency = club_settings.currency(s)
    account = club_account(s, fee_settings(s))
    day = today()
    claims = core.claims(s)
    owed = [c for c in claims if c.state in core.OWED and c.method != "sepa" and c.open_cents > 0]
    paid_debits = [c for c in claims if c.method == "sepa" and c.state in ("paid", "expected")]
    bookings: list[dict[str, object]] = []
    for n, c in enumerate(owed[:2]):
        bookings.append({"credit": True, "amount": c.open_cents if n == 0 else c.open_cents // 2,
                         "name": c.item.payer_name, "ref": reference(c.run, c.item, account),
                         "text": "Mitgliedsbeitrag" if n == 0 else "Teilzahlung Beitrag"})
    if len(owed) > 2:
        c = owed[2]
        bookings.append({"credit": True, "amount": c.open_cents, "name": c.item.payer_name,
                         "text": f"Beitrag {c.item.payer_name}"})
    if paid_debits:
        c = paid_debits[-1]
        bookings.append({"credit": False, "returned": True, "amount": c.item.amount_cents, "charges": 300,
                         "name": c.item.payer_name, "e2e": c.item.end_to_end_id, "reason": "AM04",
                         "text": "RUECKLASTSCHRIFT"})
    bookings.append({"credit": True, "amount": 5000, "name": "Erika Spendabel", "text": "Spende Sommerfest"})
    bookings.append({"credit": False, "amount": 12000, "name": "Hallenverwaltung", "text": "Hallenmiete"})
    ET.register_namespace("", NS)
    q = f"{{{NS}}}"
    root = ET.Element(f"{q}Document")
    body = ET.SubElement(root, f"{q}BkToCstmrStmt")
    hdr = ET.SubElement(body, f"{q}GrpHdr")
    ET.SubElement(hdr, f"{q}MsgId").text = f"SAMPLE-{day.isoformat()}"
    ET.SubElement(hdr, f"{q}CreDtTm").text = f"{day.isoformat()}T08:00:00+01:00"
    stmt = ET.SubElement(body, f"{q}Stmt")
    ET.SubElement(stmt, f"{q}Id").text = f"STMT-{day.isoformat()}"
    acct = ET.SubElement(stmt, f"{q}Acct")
    ET.SubElement(ET.SubElement(acct, f"{q}Id"), f"{q}IBAN").text = account.iban or "DE02120300000000202051"
    ET.SubElement(acct, f"{q}Ccy").text = currency
    for n, b in enumerate(bookings, start=1):
        ntry = ET.SubElement(stmt, f"{q}Ntry")
        ET.SubElement(ntry, f"{q}NtryRef").text = f"S{day.strftime('%Y%m%d')}{n:03d}"
        ET.SubElement(ntry, f"{q}Amt", Ccy=currency).text = money.plain(int(b["amount"]), currency)  # type: ignore
        ET.SubElement(ntry, f"{q}CdtDbtInd").text = "CRDT" if b["credit"] else "DBIT"
        ET.SubElement(ET.SubElement(ntry, f"{q}Sts"), f"{q}Cd").text = "BOOK"
        ET.SubElement(ET.SubElement(ntry, f"{q}BookgDt"), f"{q}Dt").text = (day - timedelta(days=1)).isoformat()
        ET.SubElement(ET.SubElement(ntry, f"{q}ValDt"), f"{q}Dt").text = (day - timedelta(days=1)).isoformat()
        ET.SubElement(ntry, f"{q}AcctSvcrRef").text = f"SAMPLE{day.strftime('%Y%m%d')}{n:04d}"
        code = ET.SubElement(ET.SubElement(ntry, f"{q}BkTxCd"), f"{q}Domn")
        ET.SubElement(code, f"{q}Cd").text = "PMNT"
        fam = ET.SubElement(code, f"{q}Fmly")
        returned = bool(b.get("returned"))
        ET.SubElement(fam, f"{q}Cd").text = "RDDT" if returned else "RCDT" if b["credit"] else "ICDT"
        ET.SubElement(fam, f"{q}SubFmlyCd").text = "UPDD" if returned else "ESCT"
        tx = ET.SubElement(ET.SubElement(ntry, f"{q}NtryDtls"), f"{q}TxDtls")
        refs = ET.SubElement(tx, f"{q}Refs")
        ET.SubElement(refs, f"{q}EndToEndId").text = str(b.get("e2e") or "NOTPROVIDED")
        if returned:
            amt = ET.SubElement(tx, f"{q}AmtDtls")
            ET.SubElement(ET.SubElement(amt, f"{q}InstdAmt"), f"{q}Amt", Ccy=currency).text = \
                money.plain(int(b["amount"]), currency)  # type: ignore[call-overload]
            chrgs = ET.SubElement(tx, f"{q}Chrgs")
            ET.SubElement(chrgs, f"{q}TtlChrgsAndTaxAmt", Ccy=currency).text = \
                money.plain(int(b["charges"]), currency)  # type: ignore[call-overload]
        parties = ET.SubElement(tx, f"{q}RltdPties")
        party = ET.SubElement(parties, f"{q}Dbtr" if b["credit"] or returned else f"{q}Cdtr")
        ET.SubElement(ET.SubElement(party, f"{q}Pty"), f"{q}Nm").text = str(b["name"])
        rmt = ET.SubElement(tx, f"{q}RmtInf")
        ET.SubElement(rmt, f"{q}Ustrd").text = str(b["text"])
        if b.get("ref"):
            strd = ET.SubElement(ET.SubElement(rmt, f"{q}Strd"), f"{q}CdtrRefInf")
            tp = ET.SubElement(ET.SubElement(strd, f"{q}Tp"), f"{q}CdOrPrtry")
            ET.SubElement(tp, f"{q}Cd").text = "SCOR"
            ET.SubElement(strd, f"{q}Ref").text = str(b["ref"])
        if returned:
            rtr = ET.SubElement(tx, f"{q}RtrInf")
            ET.SubElement(ET.SubElement(rtr, f"{q}Rsn"), f"{q}Cd").text = str(b["reason"])
    ET.indent(root)
    return ET.tostring(root, encoding="UTF-8", xml_declaration=True)

