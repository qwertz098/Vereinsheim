"""Reports of the petty cash for the board and the treasurer (right "pettycash.all"): a month or a year per box and
category, the cash book as CSV or Excel (texts defused by `sheets.py`) and as PDF with the club's letterhead, and the
receipts of a period as one ZIP.

Retention: entries and receipts are vouchers (8 years since 2025), the cash book is a book (10 years), § 147 AO; the
user guide says so and asks to check with the tax adviser. Nothing here is ever deleted by itself."""

import csv
import hashlib
import io
import os
import re
import tempfile
import zipfile
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

from pydantic import Field
from reportlab.lib.units import mm
from sqlalchemy import func, select

from .. import filestore, pdfs, sheets
from .. import settings as club_settings
from ..commands import Context, FileResult, command
from ..dates import MONTHS_EN, shown, today
from ..i18n import message
from ..models import Department, StoredFile
from ..schemas import In, Out
from . import core
from .entries import EntryOut, entries_out
from .models import PcBox, PcCategory, PcCount, PcEntry

MONTHS_DE = ("Januar", "Februar", "März", "April", "Mai", "Juni", "Juli", "August", "September", "Oktober",
             "November", "Dezember")


class PeriodIn(In):
    year: int | None = Field(default=None, ge=1900, le=2100)  # left out: this year
    month: int | None = Field(default=None, ge=1, le=12)  # left out: the whole year
    box_id: int | None = None  # left out: every box


def _period(p: PeriodIn) -> tuple[int, int | None, str, str]:
    year = p.year or today().year
    start, end = core.period(year, p.month)
    return year, p.month, start or "", end or ""


def period_name(year: int, month: int | None, lang: str) -> str:
    if month is None:
        return str(year)
    return f"{(MONTHS_DE if lang == 'de' else MONTHS_EN)[month - 1]} {year}"


def _boxes(ctx: Context, box_id: int | None, start: str, end: str) -> list[PcBox]:
    """The boxes of a report: the one asked for, or every box that existed in the period."""
    if box_id is not None:
        return [core.box_for(ctx, box_id)]
    q = select(PcBox).where(PcBox.opening_on <= end).order_by(func.lower(PcBox.name))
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
    income: int
    expense: int
    closing: int
    entries: int
    without_receipt: int  # expenses (bookings, not reversed) without a receipt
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
    income: int
    expense: int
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
                     without_receipt=sum(1 for e in entries if e.kind == "booking" and e.direction == "out"
                                         and e.receipt_file_id is None and e.id not in undone),
                     lines=lines)


@command("pettycash_report", "Petty cash of a month or a year: per box the balance before and after, income and "
         "expenses per category (transfers, bank and cash count differences apart), and expenses without receipt.",
         input=PeriodIn, output=Report, method="GET", path="/pettycash/report", tag="pettycash", right=core.ALL)
def pettycash_report(ctx: Context, p: PeriodIn) -> Report:
    core.require(ctx)
    year, month, start, end = _period(p)
    boxes = [_box_report(ctx, b, start, end) for b in _boxes(ctx, p.box_id, start, end)]
    return Report(year=year, month=month, start=start, end=end, period=period_name(year, month, ctx.lang),
                  currency=core.currency(ctx.session), boxes=boxes, opening=sum(b.opening for b in boxes),
                  income=sum(b.income for b in boxes), expense=sum(b.expense for b in boxes),
                  closing=sum(b.closing for b in boxes))


# --- the cash book as a table ---------------------------------------------------------------------------------------

@dataclass
class Row:
    box: str
    entry: EntryOut


def _rows(ctx: Context, boxes: list[PcBox], start: str, end: str) -> list[Row]:
    out: list[Row] = []
    for box in boxes:
        _, items = entries_out(ctx, box, start, end)
        out.extend(Row(box.name, e) for e in items)
    return out


def _kind(ctx: Context, e: EntryOut) -> str:
    return message(f"pc_kind_{e.kind}", ctx.lang)


HEAD = ("box", "number", "day", "kind", "text", "category", "income", "expense", "balance", "receipt", "reverses",
        "booked_by", "booked_at")


def _head(lang: str) -> list[str]:
    return [message(f"pc_col_{h}", lang) for h in HEAD]


class _MoneyXlsx(sheets.XlsxWriter):
    """Amounts as numbers with two decimals."""

    def _cell(self, value: Any, font: Any = None) -> Any:
        cell = super()._cell(value, font)
        if isinstance(value, float):
            cell.number_format = "#,##0.00"
        return cell


class ExportIn(PeriodIn):
    format: Literal["csv", "xlsx"] = "xlsx"


def _slug(text: str) -> str:
    return re.sub(r"[^A-Za-z0-9]+", "-", text).strip("-").lower()[:40] or "box"


def _file_stem(ctx: Context, year: int, month: int | None, boxes: list[PcBox], single: bool) -> str:
    stem = f"{message('pc_file_cashbook', ctx.lang)}-{year}" + (f"-{month:02d}" if month else "")
    return f"{stem}-{_slug(boxes[0].name)}" if single and boxes else stem


@command("pettycash_export", "The cash book of a month or a year (one box or all) as Excel or CSV: every entry with "
         "box, number, day, kind, text, category, income, expense, running balance and receipt. Texts a spreadsheet "
         "would run as formulas are defused.", input=ExportIn, output=None, method="GET",
         path="/pettycash/export", tag="pettycash", right=core.ALL, audit=True)
def pettycash_export(ctx: Context, p: ExportIn) -> FileResult:
    core.require(ctx)
    year, month, start, end = _period(p)
    boxes = _boxes(ctx, p.box_id, start, end)
    lang = ctx.lang
    rows = _rows(ctx, boxes, start, end)

    def cells(r: Row, money: Callable[[int], Any]) -> list[Any]:
        e = r.entry
        return [r.box, e.number, e.day if p.format == "csv" else _date(e.day), _kind(ctx, e), e.text, e.category,
                money(e.amount) if e.direction == "in" else None, money(e.amount) if e.direction == "out" else None,
                money(e.balance), e.receipt.name if e.receipt else "", e.reverses_number, e.created_by,
                e.created_at]

    stem = _file_stem(ctx, year, month, boxes, p.box_id is not None)
    if p.format == "csv":
        w = sheets.CsvWriter()
        w.row(_head(lang))
        for r in rows:
            w.row(cells(r, lambda v: core.decimal(v, lang)))
        data, media, name = w.bytes(), "text/csv; charset=utf-8", f"{stem}.csv"
    else:
        x = _MoneyXlsx(lang)
        x.add_sheet(message("pc_file_cashbook", lang), _head(lang), [18, 6, 12, 14, 40, 18, 12, 12, 12, 24, 8, 18, 22])
        for r in rows:
            x.row(cells(r, lambda v: v / 100))
        data, media, name = x.bytes(), sheets.XLSX_MEDIA, f"{stem}.xlsx"
    return FileResult(data, media, hashlib.sha256(data).hexdigest()[:20], filename=name,
                      headers={"Cache-Control": "no-store"})


def _date(day: str) -> Any:
    from datetime import date

    return date.fromisoformat(day)


# --- the cash book as PDF ---------------------------------------------------------------------------------------------

class BookPdfIn(PeriodIn):
    box_id: int  # one box per book


Column = tuple[float, str]  # width, align ("l" or "r")
COLUMNS: list[Column] = [(11 * mm, "r"), (20 * mm, "l"), (66 * mm, "l"), (22 * mm, "r"), (22 * mm, "r"),
                         (25 * mm, "r")]
ROW_LINE = 3.9 * mm


class _BookWriter(pdfs._Writer):
    """The letterhead and page handling of the club's documents, with a table for the cash book."""

    head_cells: list[str] = []

    def cells(self, values: list[str], font: str = pdfs.REGULAR, size: float = 8.5, gray: float = 0,
              rule: bool = True) -> None:
        wrapped = [pdfs.wrap(self.clean(v), font, size, w - 2 * mm) if v else [""]
                   for (w, _), v in zip(COLUMNS, values, strict=True)]
        height = max(len(lines) for lines in wrapped) * ROW_LINE
        if self.y - height < pdfs.BOTTOM:
            self.new_page()
            self.table_head()
        x = self.left
        for (w, align), lines in zip(COLUMNS, wrapped, strict=True):
            y = self.y
            for line in lines:
                self.c.setFont(font, size)
                self.c.setFillGray(gray)
                if align == "r":
                    self.c.drawRightString(x + w - 1 * mm, y, line)
                else:
                    self.c.drawString(x + 1 * mm, y, line)
                self.lines.append((self.page, line))
                y -= ROW_LINE
            x += w
        self.c.setFillGray(0)
        self.y -= height
        if rule:
            self.c.setLineWidth(0.3)
            self.c.setStrokeGray(0.8)
            self.c.line(self.left, self.y + ROW_LINE - 1.2 * mm, self.right, self.y + ROW_LINE - 1.2 * mm)
            self.c.setStrokeGray(0)
        self.y -= 1.2 * mm

    def table_head(self) -> None:
        self.cells(self.head_cells, pdfs.BOLD, 8.5)


def book_pdf(ctx: Context, box: PcBox, year: int, month: int | None) -> pdfs.Rendered:
    from ..documents import _picture

    s = ctx.session
    lang = ctx.lang
    cur = core.currency(s)
    start, end = (x or "" for x in core.period(year, month))
    opening, items = entries_out(ctx, box, start, end)
    look = club_settings.load(s, "look", club_settings.ClubLook)
    name = period_name(year, month, lang)
    title = message("pc_pdf_title", lang, box.name, name)
    doc = pdfs.Document(title=title, club=look.name, logo=_picture(s),
                        footer=message("pc_pdf_footer", lang, look.name, box.name, shown(today(), lang)),
                        transliteration_note=message("doc_transliterated", lang))
    dep = s.get(Department, box.department_id) if box.department_id else None
    from .boxes import _keeper_names
    keepers = ", ".join(k.name for k in _keeper_names(ctx, core.keeper_rows(s, [box.id]).get(box.id, [])) if k.name)
    rows = [(message("pc_col_box", lang), box.name)]
    if dep:
        rows.append((message("pc_pdf_department", lang), dep.name))
    rows += [(message("pc_pdf_keepers", lang), keepers or "–"),
             (message("pc_pdf_period", lang), f"{shown(start, lang)} – {shown(end, lang)}"),
             (message("pc_pdf_currency", lang), cur)]
    if box.closed_on:
        rows.append((message("pc_pdf_closed", lang), shown(box.closed_on, lang)))
    w = _BookWriter(doc)
    w.head()
    w.section(pdfs.Section(message("pc_pdf_box", lang), rows))
    w.head_cells = [message("pc_col_number", lang), message("pc_col_day", lang), message("pc_col_text", lang),
                    message("pc_col_income", lang), message("pc_col_expense", lang), message("pc_col_balance", lang)]
    w.need(4 * ROW_LINE)
    w.table_head()
    m = lambda v: core.money(v, lang, cur)  # noqa: E731
    w.cells(["", shown(start, lang), message("pc_pdf_brought_forward", lang), "", "", m(opening)])
    for e in items:
        detail = [e.category or _kind(ctx, e)]
        if e.reverses_number:
            detail.append(message("pc_pdf_reverses", lang, e.reverses_number))
        if e.reversed_by_number:
            detail.append(message("pc_pdf_reversed_by", lang, e.reversed_by_number))
        detail.append(message("pc_pdf_receipt", lang, e.receipt.name) if e.receipt
                      else message("pc_pdf_no_receipt", lang) if e.kind == "booking" else "")
        text = e.text + "\n" + " · ".join(d for d in detail if d)
        w.cells([str(e.number), shown(e.day, lang), text, m(e.amount) if e.direction == "in" else "",
                 m(e.amount) if e.direction == "out" else "", m(e.balance)])
    income = sum(e.amount for e in items if e.direction == "in")
    expense = sum(e.amount for e in items if e.direction == "out")
    w.cells(["", "", message("pc_pdf_total", lang), m(income), m(expense), ""], pdfs.BOLD)
    w.cells(["", shown(end, lang), message("pc_pdf_carried_forward", lang), "", "", m(opening + income - expense)],
            pdfs.BOLD)
    counts = [c for c in s.scalars(select(PcCount).where(PcCount.box_id == box.id).order_by(PcCount.id))
              if start <= c.day <= end]
    w.y -= 4 * mm
    if counts:
        w.section(pdfs.Section(message("pc_pdf_counts", lang), [
            (shown(c.day, lang), message("pc_pdf_count_line", lang, m(c.counted), m(c.book), m(c.difference),
                                         c.counted_by or c.created_by)) for c in counts]))
    w.section(pdfs.Section(message("pc_pdf_retention_head", lang), [("", message("pc_pdf_retention", lang))]))
    data = w.finish()
    return pdfs.Rendered(data, w.lines, w.transliterated)


@command("pettycash_book_pdf", "The cash book of one box for a month or a year as PDF with the club's letterhead: "
         "balance brought forward, every entry with its running balance, totals, cash counts.", input=BookPdfIn,
         output=None, method="GET", path="/pettycash/book.pdf", tag="pettycash", right=core.ALL, audit=True)
def pettycash_book_pdf(ctx: Context, p: BookPdfIn) -> FileResult:
    core.require(ctx)
    year, month, _, _ = _period(p)
    box = core.box_for(ctx, p.box_id)
    rendered = book_pdf(ctx, box, year, month)
    stem = _file_stem(ctx, year, month, [box], True)
    return FileResult(rendered.data, "application/pdf", hashlib.sha256(rendered.data).hexdigest()[:20],
                      filename=f"{stem}.pdf",
                      headers={"Cache-Control": "no-store"})


# --- the receipts as ZIP ---------------------------------------------------------------------------------------------

@command("pettycash_receipts_zip", "The receipts of a month or a year (one box or all) as one ZIP, named by box, "
         "number and day, with an index (index.csv; alone when there are none).", input=PeriodIn, output=None,
         method="GET", path="/pettycash/receipts.zip", tag="pettycash", right=core.ALL, audit=True)
def pettycash_receipts_zip(ctx: Context, p: PeriodIn) -> FileResult:
    core.require(ctx)
    year, month, start, end = _period(p)
    boxes = _boxes(ctx, p.box_id, start, end)
    s = ctx.session
    names = {b.id: b.name for b in boxes}
    entries = list(s.scalars(select(PcEntry).where(PcEntry.box_id.in_(list(names)), PcEntry.day >= start,
                                                   PcEntry.day <= end, PcEntry.receipt_file_id.is_not(None))
                             .order_by(PcEntry.box_id, PcEntry.number)))
    handle, path = tempfile.mkstemp(prefix="vh-receipts-", suffix=".zip")  # readable by this user only
    os.close(handle)
    index = io.StringIO()
    table = csv.writer(index, delimiter=";", lineterminator="\r\n")
    table.writerow([message(f"pc_col_{h}", ctx.lang) for h in ("box", "number", "day", "text", "receipt")])
    try:
        with zipfile.ZipFile(path, "w", zipfile.ZIP_STORED) as z:  # photos and PDFs are compressed already
            for e in entries:
                f = s.get(StoredFile, e.receipt_file_id)
                if f is None:
                    continue
                ext = Path(f.name).suffix or ".bin"
                inner = f"{_slug(names[e.box_id])}/{e.number:04d}_{e.day}{ext}"
                z.writestr(inner, filestore.read(f))
                table.writerow([sheets.defuse(v) for v in (names[e.box_id], e.number, e.day, e.text, inner)])
            z.writestr("index.csv", "\ufeff" + index.getvalue())
    except Exception:
        Path(path).unlink(missing_ok=True)
        raise
    stem = _file_stem(ctx, year, month, boxes, p.box_id is not None)
    return FileResult(b"", "application/zip", Path(path).name,
                      filename=f"{stem}-{message('pc_file_receipts', ctx.lang)}.zip",
                      path=Path(path), delete_after=True, headers={"Cache-Control": "no-store"})


