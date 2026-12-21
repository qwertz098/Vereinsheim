"""Reports and files of the petty cash: a month or a year per box and category (board and treasurer), the cash book as
CSV or Excel (texts defused by `sheets.py`) and as PDF with the club's letterhead (keepers too, for their own boxes),
and the receipts of a period as one ZIP (board and treasurer).

The files are made by a background job (a year of receipts takes a while; conventions, section 6), like the payment
requests of a fee run: the request answers with the job, the web app follows it (`job_get`) and fetches the file
once (`pettycash_download`); the file is stored encrypted and temporary (`files/.temporary`, left out of backups),
deleted when fetched and at the latest after an hour.

Retention: entries and receipts are vouchers (8 years since 2025), the cash book is a book (10 years), § 147 AO; the
user guide says so and asks to check with the tax adviser. Nothing here is ever deleted by itself."""

import csv
import io
import json
import os
import re
import tempfile
import zipfile
from collections.abc import Generator, Iterator
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any, Literal

from anyascii import anyascii
from pydantic import BaseModel, Field
from reportlab.lib.units import mm
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .. import db, filestore, money, pdfs, sheets, worker
from .. import settings as club_settings
from ..commands import CommandError, Context, FileResult, NotFound, audit, command
from ..dates import MONTHS_EN, shown, today
from ..documents import letterhead_logo
from ..i18n import message
from ..models import Department, Job, StoredFile
from ..schemas import ById, In, Out
from . import core
from .boxes import keeper_names
from .entries import EntryOut, entries_out
from .models import PcBox, PcCategory, PcCount, PcDownload, PcEntry

MONTHS_DE = ("Januar", "Februar", "März", "April", "Mai", "Juni", "Juli", "August", "September", "Oktober",
             "November", "Dezember")
JOB = "pettycash_file"
KEEP_MINUTES = 60  # an unfetched file is deleted after this
ZIP_BATCH = 20  # receipts per step of the job
worker.MODULE_OF[JOB] = core.MODULE


class PeriodIn(In):
    year: int | None = Field(default=None, ge=1900, le=2100)  # left out: this year
    month: int | None = Field(default=None, ge=1, le=12)  # left out: the whole year
    box_id: int | None = None  # left out: every box (the caller sees)


def _period(p: PeriodIn) -> tuple[int, int | None, str, str]:
    year = p.year or today().year
    start, end = core.period(year, p.month)
    return year, p.month, start or "", end or ""


def period_name(year: int, month: int | None, lang: str) -> str:
    if month is None:
        return str(year)
    return f"{(MONTHS_DE if lang == 'de' else MONTHS_EN)[month - 1]} {year}"


def _boxes(ctx: Context, box_id: int | None, start: str, end: str) -> list[PcBox]:
    """The boxes of a report or file: the one asked for, or every box the caller sees that existed in the period."""
    if box_id is not None:
        return [core.box_for(ctx, box_id)]
    q = select(PcBox).where(PcBox.opening_on <= end).order_by(func.lower(PcBox.name))
    if (allowed := core.own_box_ids(ctx)) is not None:
        q = q.where(PcBox.id.in_(allowed))
    return [b for b in ctx.session.scalars(q) if b.closed_on is None or b.closed_on >= start]


def _group(ctx: Context, e: PcEntry, original: dict[int, PcEntry], categories: dict[int, str]) -> tuple[str, str]:
    """Where an entry counts in a report: its category, or its kind (transfers, bank, cash count differences). A
    reversal counts where the entry it reverses counted, so both cancel out."""
    source = original.get(e.reverses_id, e) if e.kind == "reversal" and e.reverses_id else e
    if source.kind in ("transfer", "bank", "difference"):
        return source.kind, message(f"pc_group_{source.kind}", ctx.lang)
    if source.category_id and source.category_id in categories:
        return "category", categories[source.category_id]
    return "none", message("pc_group_none", ctx.lang)


class ReportLine(Out):
    kind: Literal["category", "transfer", "bank", "difference", "none"]
    label: str
    income: int
    expense: int


class BoxReport(Out):
    box_id: int
    name: str
    department: str
    closed_on: str | None
    opening: int
    income: int  # everything that came into the box, transfers from other boxes included
    expense: int
    closing: int
    entries: int
    without_receipt: int  # entries (income and expenses, not reversed) without a receipt
    transfer_in: int  # of `income`: from other boxes (with their reversals)
    transfer_out: int
    lines: list[ReportLine]


class Report(Out):
    year: int
    month: int | None
    start: str
    end: str
    period: str
    currency: str
    boxes: list[BoxReport]
    opening: int
    income: int  # of all boxes, without transfers between boxes (they are on their own line)
    expense: int
    transfer_in: int  # transfers between boxes: what came in, what went out (equal when all boxes are in the report)
    transfer_out: int
    closing: int


def _box_report(ctx: Context, box: PcBox, start: str, end: str) -> BoxReport:
    s = ctx.session
    entries = list(s.scalars(select(PcEntry).where(PcEntry.box_id == box.id, PcEntry.day >= start,
                                                   PcEntry.day <= end).order_by(PcEntry.day, PcEntry.number)))
    reversed_ids = [e.reverses_id for e in entries if e.reverses_id]
    undone = set(s.scalars(select(PcEntry.reverses_id).where(PcEntry.box_id == box.id,
                                                            PcEntry.reverses_id.is_not(None))))
    original = {e.id: e for e in s.scalars(select(PcEntry).where(PcEntry.id.in_(reversed_ids)))} if reversed_ids \
        else {}
    categories = {c.id: c.name for c in s.scalars(select(PcCategory))}
    groups: dict[tuple[str, str], list[int]] = {}
    for e in entries:
        sums = groups.setdefault(_group(ctx, e, original, categories), [0, 0])
        sums[0 if e.direction == "in" else 1] += e.amount
    order = {"category": 0, "none": 1, "bank": 2, "transfer": 3, "difference": 4}
    lines = [ReportLine(kind=k, label=label, income=v[0], expense=v[1])
             for (k, label), v in sorted(groups.items(), key=lambda kv: (order[kv[0][0]], kv[0][1].lower()))]
    opening = core.balance(s, box, before=start)
    income = sum(e.amount for e in entries if e.direction == "in")
    expense = sum(e.amount for e in entries if e.direction == "out")
    dep = s.get(Department, box.department_id) if box.department_id else None
    return BoxReport(box_id=box.id, name=box.name, department=dep.name if dep else "", closed_on=box.closed_on,
                     opening=opening, income=income, expense=expense, closing=opening + income - expense,
                     entries=len(entries),
                     without_receipt=sum(1 for e in entries if e.kind == "booking" and e.receipt_file_id is None
                                         and e.id not in undone),
                     transfer_in=sum(x.income for x in lines if x.kind == "transfer"),
                     transfer_out=sum(x.expense for x in lines if x.kind == "transfer"),
                     lines=lines)


@command("pettycash_report", "Petty cash of a month or a year: per box the balance before and after, income and "
         "expenses per category (transfers, bank and cash count differences apart), and entries without receipt; "
         "the total of all boxes leaves transfers between boxes out of income and expenses (their own line).",
         input=PeriodIn, output=Report, method="GET", path="/pettycash/report", tag="pettycash", right=core.ALL)
def pettycash_report(ctx: Context, p: PeriodIn) -> Report:
    core.require(ctx)
    year, month, start, end = _period(p)
    boxes = [_box_report(ctx, b, start, end) for b in _boxes(ctx, p.box_id, start, end)]
    t_in, t_out = sum(b.transfer_in for b in boxes), sum(b.transfer_out for b in boxes)
    return Report(year=year, month=month, start=start, end=end, period=period_name(year, month, ctx.lang),
                  currency=club_settings.currency(ctx.session), boxes=boxes, opening=sum(b.opening for b in boxes),
                  income=sum(b.income for b in boxes) - t_in, expense=sum(b.expense for b in boxes) - t_out,
                  transfer_in=t_in, transfer_out=t_out, closing=sum(b.closing for b in boxes))


# --- files: asked for, made in the background, fetched once ----------------------------------------------------------

Format = Literal["csv", "xlsx"]


class ExportIn(PeriodIn):
    format: Format = "xlsx"


class BookPdfIn(PeriodIn):
    box_id: int  # one box per book


def _ask(ctx: Context, kind: str, year: int, month: int | None, boxes: list[PcBox], single: bool,
         total: int) -> BaseModel:
    """Note what was asked (the boxes the caller may see, decided now) and start the job."""
    row = PcDownload(actor=ctx.actor, kind=kind, lang=ctx.lang,
                     params=json.dumps({"year": year, "month": month, "box_ids": [b.id for b in boxes],
                                        "single": single}))
    ctx.session.add(row)
    ctx.session.flush()
    ctx.audit_target = str(row.id)
    return worker.job_out(worker.create(ctx, JOB, row.id, max(total, 1)), ctx.lang)


@command("pettycash_export", "Make the cash book of a month or a year (one box or every box the caller sees) as "
         "Excel or CSV in the background: every entry with box, number, day, kind, text, category, income, expense, "
         "running balance and receipt; texts a spreadsheet would run as formulas are defused. Follow the job "
         "(job_get), then fetch the file once within an hour (pettycash_download). Keepers get their own boxes.",
         input=ExportIn, output=worker.JobOut, method="POST", path="/pettycash/export", tag="pettycash")
def pettycash_export(ctx: Context, p: ExportIn) -> BaseModel:
    core.require(ctx)
    year, month, start, end = _period(p)
    boxes = _boxes(ctx, p.box_id, start, end)
    return _ask(ctx, p.format, year, month, boxes, p.box_id is not None, len(boxes))


@command("pettycash_book_pdf", "Make the cash book of one box for a month or a year as PDF with the club's "
         "letterhead in the background: balance brought forward, every entry with its running balance, totals, cash "
         "counts. Fetch it once within an hour (pettycash_download). Keepers get their own boxes.",
         input=BookPdfIn, output=worker.JobOut, method="POST", path="/pettycash/book-pdf", tag="pettycash")
def pettycash_book_pdf(ctx: Context, p: BookPdfIn) -> BaseModel:
    core.require(ctx)
    year, month, _, _ = _period(p)
    box = core.box_for(ctx, p.box_id)
    return _ask(ctx, "pdf", year, month, [box], True, 1)


@command("pettycash_receipts_zip", "Make the receipts of a month or a year (one box or all) as one ZIP in the "
         "background, in a folder per box (its number and name), named by number and day, with an index "
         "(index.csv; alone when there are none). Fetch it once within an hour (pettycash_download).",
         input=PeriodIn, output=worker.JobOut, method="POST", path="/pettycash/receipts-zip", tag="pettycash",
         right=core.ALL)
def pettycash_receipts_zip(ctx: Context, p: PeriodIn) -> BaseModel:
    core.require(ctx)
    year, month, start, end = _period(p)
    boxes = _boxes(ctx, p.box_id, start, end)
    total = ctx.session.scalar(select(func.count()).select_from(PcEntry).where(
        PcEntry.box_id.in_([b.id for b in boxes]), PcEntry.day >= start, PcEntry.day <= end,
        PcEntry.receipt_file_id.is_not(None))) or 0
    return _ask(ctx, "zip", year, month, boxes, p.box_id is not None, total)


def _expired(row: PcDownload) -> bool:
    return datetime.now(UTC) - datetime.fromisoformat(row.created_at) > timedelta(minutes=KEEP_MINUTES)


def _drop(s: Session, row: PcDownload) -> None:
    if row.file_id is not None and (stored := s.get(StoredFile, row.file_id)) is not None:
        filestore.delete(s, stored)
    s.delete(row)


@worker.housekeeping
def clean_downloads() -> None:
    """Files nobody fetched go after an hour (those still being made stay until their job ends)."""
    limit = (datetime.now(UTC) - timedelta(minutes=KEEP_MINUTES)).replace(microsecond=0).isoformat()
    with db.session(write=True) as s:
        busy = select(Job.target_id).where(Job.kind == JOB, Job.finished_at.is_(None))
        for row in s.scalars(select(PcDownload).where(PcDownload.created_at < limit, PcDownload.id.not_in(busy))):
            _drop(s, row)


@command("pettycash_download", "Fetch a file of the petty cash made in the background once (only who asked for it); "
         "it is deleted then. Written to the audit log.", input=ById, output=None, method="GET",
         path="/pettycash/downloads/{id}", tag="pettycash", write=True, audit=False)
def pettycash_download(ctx: Context, p: ById) -> FileResult:
    core.require(ctx)
    s = ctx.session
    row = s.get(PcDownload, p.id)
    if row is None or row.actor != ctx.actor:
        raise NotFound()
    if _expired(row):
        raise CommandError("pc_file_gone", 410)
    if row.file_id is None:
        running = s.scalar(select(Job.id).where(Job.kind == JOB, Job.target_id == row.id,
                                                Job.finished_at.is_(None)))
        raise CommandError("pc_file_not_ready", 409) if running else NotFound()
    stored = s.get(StoredFile, row.file_id)
    if stored is None:
        raise NotFound()
    content = filestore.read(stored)
    name, media, etag = stored.name, stored.media_type, stored.sha256[:16]
    _drop(s, row)
    audit(ctx, "pettycash_download", str(p.id))
    return FileResult(content, media, etag, filename=name, headers={"Cache-Control": "no-store"})


@dataclass
class Asked:
    kind: str  # xlsx | csv | pdf | zip
    lang: str
    year: int
    month: int | None
    box_ids: list[int]
    single: bool


Made = tuple[bytes, str, str]  # content, media type, file name
Making = Generator[int, None, Made]  # yields the units done so far, returns the file


@worker.handler(JOB)
def download_job(run_: worker.Run) -> Iterator[worker.Step]:
    """Make the file asked for in steps (progress after each), then store it encrypted and temporary."""
    with db.session() as s:
        row = s.get(PcDownload, run_.target_id)
        if row is None:
            return
        params = json.loads(row.params)
        asked = Asked(row.kind, row.lang, params["year"], params["month"], params["box_ids"], params["single"])
    making = {"xlsx": _make_sheet, "csv": _make_sheet, "pdf": _make_pdf, "zip": _make_zip}[asked.kind](asked)
    while True:
        yield worker.Step(JOB, 0.0)
        try:
            done = next(making)
        except StopIteration as finished:
            content, media, name = finished.value
            break
        _progress(run_.job_id, done)

    def save(s: Session) -> None:
        row = s.get(PcDownload, run_.target_id)
        if row is None:  # cleaned up meanwhile
            return
        stored = filestore.store().save(s, name, media, content, encrypt=True, owner=f"pc_download:{row.id}",
                                        temporary=True)
        row.file_id = stored.id

    worker.write(save)


def _progress(job_id: int, done: int) -> None:
    def save(s: Session) -> None:
        job = s.get(Job, job_id)
        if job is not None:
            job.done = min(done, job.total)

    worker.write(save)


def _job_boxes(s: Session, asked: Asked) -> list[PcBox]:
    boxes = [b for i in asked.box_ids if (b := s.get(PcBox, i)) is not None]
    return sorted(boxes, key=lambda b: b.name.lower())


def _context(s: Session, asked: Asked) -> Context:
    """The job reads as the board would: the boxes were checked when the file was asked for."""
    return Context(session=s, actor="pettycash", lang=asked.lang)


def slug(text: str) -> str:
    """A name for files and folders: Latin letters and digits (umlauts and other scripts transliterated)."""
    return re.sub(r"[^A-Za-z0-9]+", "-", anyascii(text)).strip("-").lower()[:40] or "box"


def _file_stem(asked: Asked, boxes: list[PcBox]) -> str:
    stem = f"{message('pc_file_cashbook', asked.lang)}-{asked.year}" + (f"-{asked.month:02d}" if asked.month else "")
    return f"{stem}-{slug(boxes[0].name)}" if asked.single and boxes else stem


def csv_delimiter(lang: str) -> Literal[";", ","]:
    """German spreadsheets take ";" (the comma is the decimal mark), English ones ","."""
    return ";" if lang == "de" else ","


# --- the cash book as a table ----------------------------------------------------------------------------------------

HEAD = ("box", "number", "day", "kind", "text", "category", "income", "expense", "balance", "receipt", "reverses",
        "booked_by", "booked_at")


def _head(lang: str) -> list[str]:
    return [message(f"pc_col_{h}", lang) for h in HEAD]


def _kind(lang: str, e: EntryOut) -> str:
    return message(f"pc_kind_{e.kind}", lang)


class _MoneyXlsx(sheets.XlsxWriter):
    """Amounts as numbers with the digits of the club's currency (2 for EUR, 0 for JPY, 3 for KWD)."""

    def __init__(self, lang: str, code: str):
        super().__init__(lang)
        digits = money.minor_units(code)
        self.money_format = "#,##0" + ("." + "0" * digits if digits else "")

    def _cell(self, value: Any, font: Any = None) -> Any:
        from decimal import Decimal

        cell = super()._cell(value, font)
        if isinstance(value, Decimal):
            cell.number_format = self.money_format
        return cell


def _make_sheet(asked: Asked) -> Making:
    lang = asked.lang
    with db.session() as s:
        code = club_settings.currency(s)
    if asked.kind == "csv":
        sep = csv_delimiter(lang)

        def amount(v: int) -> Any:
            text = money.plain(v, code)
            return text.replace(".", ",") if sep == ";" else text

        w: Any = sheets.CsvWriter(delimiter=sep)
    else:
        def amount(v: int) -> Any:
            return money.to_decimal(v, code)

        w = _MoneyXlsx(lang, code)
        w.add_sheet(message("pc_file_cashbook", lang), _head(lang), [18, 6, 12, 14, 40, 18, 12, 12, 12, 24, 8, 18, 22])
    if asked.kind == "csv":
        w.row(_head(lang))
    start, end = (x or "" for x in core.period(asked.year, asked.month))
    for done, box_id in enumerate(asked.box_ids, start=1):
        with db.session() as s:
            box = s.get(PcBox, box_id)
            if box is None:
                continue
            ctx = _context(s, asked)
            _, items = entries_out(ctx, box, start, end)
            for e in items:
                w.row([box.name, e.number, e.day if asked.kind == "csv" else date.fromisoformat(e.day),
                       _kind(lang, e), e.text, e.category, amount(e.amount) if e.direction == "in" else None,
                       amount(e.amount) if e.direction == "out" else None, amount(e.balance),
                       e.receipt.name if e.receipt else "", e.reverses_number, e.created_by, e.created_at])
        yield done
    with db.session() as s:
        stem = _file_stem(asked, _job_boxes(s, asked))
    if asked.kind == "csv":
        return w.bytes(), "text/csv; charset=utf-8", f"{stem}.csv"
    return w.bytes(), sheets.XLSX_MEDIA, f"{stem}.xlsx"


# --- the cash book as PDF --------------------------------------------------------------------------------------------

COLUMNS: list[tuple[float, str]] = [(11 * mm, "r"), (20 * mm, "l"), (66 * mm, "l"), (22 * mm, "r"), (22 * mm, "r"),
                                    (25 * mm, "r")]


def book_pdf(ctx: Context, box: PcBox, year: int, month: int | None) -> pdfs.Rendered:
    """The cash book of `box` for a year or a month as one document of `pdfs`: the box, a table of every entry (its
    head on every page), the cash counts, the note on keeping."""
    s = ctx.session
    lang = ctx.lang
    cur = club_settings.currency(s)
    start, end = (x or "" for x in core.period(year, month))
    opening, items = entries_out(ctx, box, start, end)
    look = club_settings.load(s, "look", club_settings.ClubLook)
    title = message("pc_pdf_title", lang, box.name, period_name(year, month, lang))
    dep = s.get(Department, box.department_id) if box.department_id else None
    keepers = ", ".join(k.name for k in keeper_names(ctx, core.keeper_rows(s, [box.id]).get(box.id, [])) if k.name)
    rows: list[pdfs.Row] = [(message("pc_col_box", lang), box.name)]
    if dep:
        rows.append((message("pc_pdf_department", lang), dep.name))
    rows += [(message("pc_pdf_keepers", lang), keepers or "–"),
             (message("pc_pdf_period", lang), f"{shown(start, lang)} – {shown(end, lang)}"),
             (message("pc_pdf_currency", lang), cur)]
    if box.closed_on:
        rows.append((message("pc_pdf_closed", lang), shown(box.closed_on, lang)))

    def m(v: int) -> str:
        return money.format_amount(v, cur, lang)

    table = pdfs.Table(COLUMNS, [message(f"pc_col_{h}", lang) for h in ("number", "day", "text", "income", "expense",
                                                                        "balance")])
    table.rows.append(pdfs.TableRow(["", shown(start, lang), message("pc_pdf_brought_forward", lang), "", "",
                                     m(opening)]))
    for e in items:
        detail = [e.category or _kind(lang, e)]
        if e.reverses_number:
            detail.append(message("pc_pdf_reverses", lang, e.reverses_number))
        if e.reversed_by_number:
            detail.append(message("pc_pdf_reversed_by", lang, e.reversed_by_number))
        detail.append(message("pc_pdf_receipt", lang, e.receipt.name) if e.receipt
                      else message("pc_pdf_no_receipt", lang) if e.kind == "booking" else "")
        if e.changes:
            detail.append(message("pc_pdf_changed", lang, e.changes))
        table.rows.append(pdfs.TableRow([str(e.number), shown(e.day, lang),
                                         e.text + "\n" + " · ".join(d for d in detail if d),
                                         m(e.amount) if e.direction == "in" else "",
                                         m(e.amount) if e.direction == "out" else "", m(e.balance)]))
    income = sum(e.amount for e in items if e.direction == "in")
    expense = sum(e.amount for e in items if e.direction == "out")
    table.rows.append(pdfs.TableRow(["", "", message("pc_pdf_total", lang), m(income), m(expense), ""], bold=True))
    table.rows.append(pdfs.TableRow(["", shown(end, lang), message("pc_pdf_carried_forward", lang), "", "",
                                     m(opening + income - expense)], bold=True))
    sections = [pdfs.Section(message("pc_pdf_box", lang), rows),
                pdfs.Section(message("pc_pdf_entries", lang), table=table)]
    counts = [c for c in s.scalars(select(PcCount).where(PcCount.box_id == box.id).order_by(PcCount.id))
              if start <= c.day <= end]
    if counts:
        sections.append(pdfs.Section(message("pc_pdf_counts", lang), [
            (shown(c.day, lang), message("pc_pdf_count_line", lang, m(c.counted), m(c.book), m(c.difference),
                                         c.counted_by or c.created_by)) for c in counts]))
    sections.append(pdfs.Section(message("pc_pdf_retention_head", lang), [("", message("pc_pdf_retention", lang))]))
    doc = pdfs.Document(title=title, club=look.name, logo=letterhead_logo(s), sections=sections,
                        footer=message("pc_pdf_footer", lang, look.name, box.name, shown(today(), lang)),
                        transliteration_note=message("doc_transliterated", lang))
    return pdfs.render(doc)


def _make_pdf(asked: Asked) -> Making:
    with db.session() as s:
        boxes = _job_boxes(s, asked)
        if not boxes:
            raise worker.JobFailed("pc_file_gone")
        rendered = book_pdf(_context(s, asked), boxes[0], asked.year, asked.month)
        stem = _file_stem(asked, boxes)
    yield 1
    return rendered.data, "application/pdf", f"{stem}.pdf"


# --- the receipts as ZIP ---------------------------------------------------------------------------------------------

def _make_zip(asked: Asked) -> Making:
    """The receipts in a folder per box, `{id:02d}-{slug}` (the box's number keeps two boxes apart whose names make the
    same slug), each named by number and day; index.csv lists them with box, number, day and text."""
    start, end = (x or "" for x in core.period(asked.year, asked.month))
    with db.session() as s:
        boxes = _job_boxes(s, asked)
        folders = {b.id: f"{b.id:02d}-{slug(b.name)}" for b in boxes}
        names = {b.id: b.name for b in boxes}
        ids = list(s.scalars(select(PcEntry.id).where(PcEntry.box_id.in_(list(names)), PcEntry.day >= start,
                                                      PcEntry.day <= end, PcEntry.receipt_file_id.is_not(None))
                             .order_by(PcEntry.box_id, PcEntry.number)))
        stem = _file_stem(asked, boxes)
    handle, path = tempfile.mkstemp(prefix="vh-receipts-", suffix=".zip")  # readable by this user only
    os.close(handle)
    index = io.StringIO()
    table = csv.writer(index, delimiter=csv_delimiter(asked.lang), lineterminator="\r\n")
    table.writerow([message(f"pc_col_{h}", asked.lang) for h in ("box", "number", "day", "text", "receipt")])
    try:
        with zipfile.ZipFile(path, "w", zipfile.ZIP_STORED) as z:  # photos and PDFs are compressed already
            for start_at in range(0, len(ids), ZIP_BATCH):
                with db.session() as s:
                    for e in s.scalars(select(PcEntry).where(PcEntry.id.in_(ids[start_at:start_at + ZIP_BATCH]))
                                       .order_by(PcEntry.box_id, PcEntry.number)):
                        f = s.get(StoredFile, e.receipt_file_id) if e.receipt_file_id else None
                        if f is None:
                            continue
                        inner = f"{folders[e.box_id]}/{e.number:04d}_{e.day}{Path(f.name).suffix or '.bin'}"
                        z.writestr(inner, filestore.read(f))
                        table.writerow([sheets.defuse(v) for v in (names[e.box_id], e.number, e.day, e.text, inner)])
                yield min(start_at + ZIP_BATCH, len(ids))
            z.writestr("index.csv", "\ufeff" + index.getvalue())
        content = Path(path).read_bytes()
    finally:
        Path(path).unlink(missing_ok=True)
    return content, "application/zip", f"{stem}-{message('pc_file_receipts', asked.lang)}.zip"
