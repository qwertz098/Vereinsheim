"""Tables as files people open in Excel or LibreOffice: CSV and XLSX, safe against formula injection.

A cell that starts with `=`, `+`, `-` or `@` is run as a formula by spreadsheet programs ("formula injection": a name
typed as `=HYPERLINK(…)` in the sign-up portal would become a link in the treasurer's Excel). The import keeps such
values as they are (plan, "Umstieg"), so the exports make them harmless (decisions 2026-12-21):
- CSV has no types: every such text gets a leading apostrophe (OWASP), also with a tab, line break or the full-width
  forms ＝＋－＠ at the start, and also phone numbers starting with +, which Excel would otherwise compute.
- XLSX has types: every text is written as a string cell, which no program runs, so it needs no apostrophe. Control
  characters XML cannot hold are left out.
Used by the member exports, the statistics and the readable backup export.
"""

import csv
import io
import re
from collections.abc import Iterable, Sequence
from datetime import date
from typing import Any, Literal

FORMULA_START = ("=", "+", "-", "@", "\t", "\r", "\n", "＝", "＋", "－", "＠")
Encoding = Literal["utf-8", "windows-1252"]
Delimiter = Literal[";", ",", "tab"]
XLSX_MEDIA = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
_XML_ILLEGAL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")
_RESERVED_SHEETS = {"history"}  # Excel keeps this sheet name for itself


def defuse(value: Any) -> Any:
    """The value, with a leading apostrophe if it is a text a spreadsheet would run as a formula (for CSV)."""
    if isinstance(value, str) and value.startswith(FORMULA_START):
        return "'" + value
    return value


def _plain(value: Any) -> Any:
    if value is None:
        return ""
    if isinstance(value, bool):
        return "1" if value else "0"
    if isinstance(value, date):
        return value.isoformat()  # files hold ISO 8601 dates (CLAUDE.md)
    return defuse(value)


class CsvWriter:
    """Rows into a CSV for Excel: UTF-8 with BOM (Excel then reads umlauts right) or Windows-1252 for old programs;
    a character Windows-1252 lacks becomes "?"."""

    def __init__(self, encoding: Encoding = "utf-8", delimiter: Delimiter = ";"):
        self.encoding = encoding
        self.buf = io.StringIO()
        self.writer = csv.writer(self.buf, delimiter="\t" if delimiter == "tab" else delimiter, lineterminator="\r\n")

    def row(self, cells: Iterable[Any]) -> None:
        self.writer.writerow([_plain(c) for c in cells])

    def bytes(self) -> bytes:
        text = self.buf.getvalue()
        if self.encoding == "windows-1252":
            return text.encode("cp1252", errors="replace")
        return "\ufeff".encode() + text.encode("utf-8")


def sheet_title(title: str, taken: set[str]) -> str:
    """A sheet name Excel takes: at most 31 characters, none of []:*?/\\ and no apostrophe, not "History", unique."""
    clean = re.sub(r"[\[\]:*?/\\']", " ", _XML_ILLEGAL.sub("", title)).strip()[:31].strip() or "Sheet"
    if clean.casefold() in _RESERVED_SHEETS:
        clean = f"{clean} (1)"
    name, n = clean, 1
    while name.casefold() in taken:
        n += 1
        suffix = f" ({n})"
        name = clean[: 31 - len(suffix)].rstrip() + suffix
    taken.add(name.casefold())
    return name


class XlsxWriter:
    """Rows into an XLSX (Excel, LibreOffice, OpenOffice) in openpyxl's write-only mode (little memory for long lists):
    one or more sheets, a bold head row, real date cells shown in the reader's format, texts as string cells."""

    def __init__(self, lang: str):
        from openpyxl import Workbook  # loaded on the first export only

        self.book = Workbook(write_only=True)
        self.date_format = "DD.MM.YYYY" if lang == "de" else "YYYY-MM-DD"
        self.sheet: Any = None
        self.titles: set[str] = set()

    def add_sheet(self, title: str, head: Sequence[str], widths: Sequence[int] | None = None) -> None:
        from openpyxl.styles import Font
        from openpyxl.utils import get_column_letter

        self.sheet = self.book.create_sheet(sheet_title(title, self.titles))
        for i, width in enumerate(widths or [max(10, min(len(h) + 2, 40)) for h in head]):
            self.sheet.column_dimensions[get_column_letter(i + 1)].width = width
        self.sheet.freeze_panes = "A2"
        bold = Font(bold=True)
        self.sheet.append([self._cell(h, font=bold) for h in head])

    def _cell(self, value: Any, font: Any = None) -> Any:
        from openpyxl.cell import WriteOnlyCell

        if isinstance(value, date):
            cell = WriteOnlyCell(self.sheet, value=value)
            cell.number_format = self.date_format
        elif isinstance(value, str):
            cell = WriteOnlyCell(self.sheet, value=_XML_ILLEGAL.sub("", value))
            cell.data_type = "s"  # always text, never a formula (openpyxl would take "=…" as one)
        else:
            cell = WriteOnlyCell(self.sheet, value=value)
        if font is not None:
            cell.font = font
        return cell

    def row(self, cells: Iterable[Any]) -> None:
        self.sheet.append([None if c is None else self._cell(c) for c in cells])

    def bytes(self) -> bytes:
        out = io.BytesIO()
        self.book.save(out)
        return out.getvalue()
