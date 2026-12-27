"""Documents as PDF (step 4c): the membership application with the SEPA mandate and the signatures drawn on screen, and
the cancellation (or withdrawal) of a membership; payment requests with a QR code (EPC "GiroCode") or the Swiss
QR-bill's payment part. Pure functions: data in, PDF bytes out; the callers store them in
the file store.

Every document carries the club's letterhead (`Letterhead`, made from the settings by letterhead.py): logo, name and
address, optionally a DIN 5008 address field for window envelopes (form A or B, with fold marks), a footer of up to
three columns (board, bank, register), page numbers "Page 1 of 3" and the club's colour. The Swiss QR-bill's payment
part is drawn after its own rules in Liberation Sans (2.1.5, OFL; one of the
fonts the Style Guide allows), and no footer stands on its page.

A signature is kept as strokes (lists of points, 0..1 of the pad's width and height) and drawn as lines, so it is sharp
at any size and needs no image; a name typed instead of a drawn signature is printed as such. The club's logo is drawn
when it is a PNG or JPEG. The font (IBM Plex Sans, SIL Open Font License, app/fonts/) is embedded: Latin, Greek and
Cyrillic letters come out right. Characters it lacks (Chinese, Arabic, Hebrew, emoji …) are printed as a Latin
transliteration in [brackets] with a note, and the caller learns of it (`Rendered.transliterated`) to tell the board.
"""

import io
import logging
import re
from dataclasses import dataclass, field, replace
from pathlib import Path

from anyascii import anyascii
from PIL import Image
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen.canvas import Canvas

log = logging.getLogger(__name__)

FONTS = Path(__file__).parent / "fonts"
REGULAR, BOLD = "Plex", "Plex-SemiBold"
SWISS, SWISS_BOLD = "LiberationSans", "LiberationSans-Bold"  # the payment part of the QR-bill (Style Guide)
_glyphs: set[int] = set()

# A logo is at most 200 KB, but a small PNG can claim a huge picture; Pillow refuses more than this many pixels.
Image.MAX_IMAGE_PIXELS = 25_000_000

Stroke = list[tuple[float, float]]


def fonts() -> None:
    """Register the embedded fonts (once); whoever draws on a canvas of its own calls it first."""
    if not _glyphs:
        regular = TTFont(REGULAR, str(FONTS / "IBMPlexSans-Regular.ttf"))
        pdfmetrics.registerFont(regular)
        pdfmetrics.registerFont(TTFont(BOLD, str(FONTS / "IBMPlexSans-SemiBold.ttf")))
        pdfmetrics.registerFont(TTFont(SWISS, str(FONTS / "LiberationSans-Regular.ttf")))
        pdfmetrics.registerFont(TTFont(SWISS_BOLD, str(FONTS / "LiberationSans-Bold.ttf")))
        _glyphs.update(regular.face.charToGlyph)


# --- text the font can show ------------------------------------------------------------------------------------------

def _wide(ch: str) -> bool:
    """A character of a script written without spaces between syllables (Chinese, Japanese, Korean)."""
    o = ord(ch)
    return 0x2E80 <= o <= 0x9FFF or 0xAC00 <= o <= 0xD7AF or 0xF900 <= o <= 0xFAFF


def printable(text: str) -> tuple[str, bool]:
    """`text` with every run of characters the font lacks replaced by its Latin transliteration in [brackets]; and
    whether anything was replaced."""
    fonts()
    out: list[str] = []
    run: list[str] = []
    changed = False

    def flush() -> None:
        nonlocal changed
        if not run:
            return
        parts: list[str] = []
        for i, ch in enumerate(run):
            t = anyascii(ch)
            if parts and t and (_wide(ch) or _wide(run[i - 1])) and not parts[-1].endswith(" "):
                parts.append(" ")
            parts.append(t)
        latin = "".join(parts).strip()
        out.append(f"[{latin or '?'}]")
        changed = True
        run.clear()

    for ch in text:
        if ord(ch) in _glyphs or ch in "\n\t":
            flush()
            out.append(ch)
        elif ch.isspace() and run:
            run.append(" ")
        else:
            run.append(ch)
    flush()
    return "".join(out), changed


def wrap(text: str, font: str, size: float, width: float) -> list[str]:
    """Lines of at most `width` points; a word longer than a line is broken between characters."""
    fonts()
    lines: list[str] = []
    for paragraph in text.split("\n"):
        line = ""
        for word in paragraph.split(" "):
            candidate = f"{line} {word}" if line else word
            if pdfmetrics.stringWidth(candidate, font, size) <= width:
                line = candidate
                continue
            if line:
                lines.append(line)
                line = ""
            while pdfmetrics.stringWidth(word, font, size) > width:  # too long for a line of its own
                cut = 1
                while cut < len(word) and pdfmetrics.stringWidth(word[:cut + 1], font, size) <= width:
                    cut += 1
                lines.append(word[:cut])
                word = word[cut:]
            line = word
        lines.append(line)
    return lines


# --- the document ----------------------------------------------------------------------------------------------------

@dataclass
class Signature:
    strokes: list[Stroke]  # empty when the name was typed instead
    ratio: float  # width / height of the pad
    signed_by: str  # the name written under it
    signed_at: str  # when (and where), as shown
    caption: str = ""  # a line under it, e.g. "for Mia Neu" or "Signature of the account holder"
    typed: str = ""  # the name typed instead of a drawn signature
    typed_note: str = ""  # printed with a typed name: what it is


@dataclass(frozen=True)
class Span:
    """A piece of a formatted line."""

    text: str
    bold: bool = False
    italic: bool = False
    strike: bool = False
    href: str = ""


@dataclass
class Block:
    """A paragraph, heading, list entry, table or picture of a formatted text."""

    spans: list[Span] = field(default_factory=list)
    heading: int = 0
    bullet: str = ""  # "•" or "2." before the first line
    indent: int = 0  # how deep in lists and quotes
    tight: bool = False  # follows the block before without a gap
    rows: list[list[list[Span]]] = field(default_factory=list)  # a table, its head first
    picture: bytes | None = None
    rule: bool = False


@dataclass
class Rich:
    """A formatted text (richtext.paper makes it from Markdown)."""

    blocks: list[Block]


# (label, value); an empty label makes the value a paragraph over the full width
Row = tuple[str, str | Rich]


@dataclass
class QrBlock:
    """A QR code (its modules, see qrpay.matrix) with lines of text beside it."""

    modules: list[list[bool]]
    caption: list[str] = field(default_factory=list)
    size: float = 38 * mm


@dataclass
class TableRow:
    cells: list[str]  # one text per column; "\n" breaks a line
    bold: bool = False  # sums
    rule: bool = True  # a thin line under the row


@dataclass
class Table:
    """A table over the width of the page (the cash book): `columns` are (width, align "l" or "r"); the head row is
    printed again at the top of every page the table runs on."""

    columns: list[tuple[float, str]]
    head: list[str]
    rows: list[TableRow] = field(default_factory=list)
    size: float = 8.5


@dataclass
class Section:
    heading: str
    rows: list[Row] = field(default_factory=list)
    signatures: list[Signature] = field(default_factory=list)
    keep_together: bool = False  # never split over two pages (the declaration with its signature)
    qr: QrBlock | None = None  # drawn after the rows
    table: Table | None = None  # drawn after the rows (never kept together: it runs over pages)


@dataclass
class SwissPart:
    """The payment part with receipt of a Swiss QR-bill (A6 landscape at the foot of an A4 page, Swiss Payment
    Standards, "Style Guide QR-bill"): texts already in the reader's language, values already formatted."""

    modules: list[list[bool]]
    labels: dict[str, str]  # receipt, payment_part, account, reference, additional, payable_by, payable_by_blank,
    # currency, amount, acceptance, separate
    account: list[str]  # IBAN (in blocks) and the creditor's address lines
    reference: str  # grouped; "" without
    additional: str  # the unstructured message
    debtor: list[str]  # name and address lines; empty: a box to fill in
    currency: str
    amount: str  # "1 234.50"; "" for an open amount


@dataclass
class Letterhead:
    """The club's letterhead, the same on every document (letterhead.py makes it from the settings)."""

    name: str
    logo: bytes | None = None  # PNG or JPEG
    logo_position: str = "right"  # right | left | none
    sender: list[str] = field(default_factory=list)  # the club's address and contact lines, beside or under the name
    sender_line: str = ""  # the return address above the recipient in a window envelope (one short line)
    window: str = ""  # "" (no address field), "a" or "b": DIN 5008 form A or B
    footer_columns: list[list[str]] = field(default_factory=list)  # at most 3 columns of short lines
    page_numbers: bool = True
    colour: str = ""  # #rrggbb for the title and the rule under the head; "" black


@dataclass
class Document:
    title: str
    club: str
    logo: bytes | None = None  # PNG or JPEG (used when there is no `letterhead`)
    sections: list[Section] = field(default_factory=list)
    footer: str = ""
    transliteration_note: str = ""  # printed at the end when a name had to be transliterated
    swiss: SwissPart | None = None  # the QR-bill's payment part at the foot of the last page
    letterhead: Letterhead | None = None  # None: the club's name and logo only
    recipient: list[str] = field(default_factory=list)  # a letter's address: in the window, else under `to`
    to: str = ""  # the heading of the address without a window ("To")
    page_label: str = ""  # "Page {0} of": the total follows; "" numbers pages without the total
    zoom: float = 1  # below 1 the whole page is drawn smaller (a paper that must stay on one page)


@dataclass
class Rendered:
    data: bytes
    lines: list[tuple[int, str]]  # every line of text drawn, with its page (from 1): for tests and checks
    transliterated: bool


TOP, BOTTOM, MARGIN = 22 * mm, 26 * mm, 22 * mm
LABEL_W = 52 * mm
LINE = 5 * mm
FOOT_LINE = 3.2 * mm  # a line of the footer columns

# DIN 5008 address fields (from the top of the page): where the field begins, the height of its zone for notes and
# the return address, where the text begins after it, and the fold marks
WINDOW = {"a": {"top": 27 * mm, "notes": 17.7 * mm, "text": 80.5 * mm, "folds": (87 * mm, 192 * mm)},
          "b": {"top": 45 * mm, "notes": 17.7 * mm, "text": 98.5 * mm, "folds": (105 * mm, 210 * mm)}}
WINDOW_LEFT, WINDOW_WIDTH, WINDOW_HEIGHT = 20 * mm, 85 * mm, 45 * mm
INFO_LEFT = 125 * mm  # DIN 5008 information block, beside the address field


def _hex(colour: str) -> tuple[float, float, float] | None:
    if len(colour) != 7 or not colour.startswith("#"):
        return None
    n = int(colour[1:], 16)
    return ((n >> 16) & 255) / 255, ((n >> 8) & 255) / 255, (n & 255) / 255


def fit(text: str, font: str, size: float, width: float, smallest: float = 6) -> tuple[str, float]:
    """One line for a field `width` points wide (an address in a window): set smaller, down to `smallest`, before
    anything is cut, and a cut shows ("…")."""
    fonts()
    needed = pdfmetrics.stringWidth(text, font, size)
    if needed <= width:
        return text, size
    size = max(smallest, size * width / needed)
    if pdfmetrics.stringWidth(text, font, size) <= width + 0.01:
        return text, size
    while text and pdfmetrics.stringWidth(text + "…", font, size) > width:
        text = text[:-1]
    return text.rstrip() + "…", size


def _width(span: Span, size: float) -> float:
    return pdfmetrics.stringWidth(span.text, BOLD if span.bold else REGULAR, size)


def _shares(natural: list[float], width: float) -> list[float]:
    """Widths of a table's columns: what each needs; if that is too much, narrow columns keep theirs and the wide
    ones share the rest."""
    if sum(natural) <= width:
        return natural
    out, wide, rest = list(natural), set(range(len(natural))), width
    while True:
        share = rest / len(wide)
        fits = {k for k in wide if natural[k] <= share}
        if not fits:
            break
        rest -= sum(natural[k] for k in fits)
        wide -= fits
    for k in wide:
        out[k] = rest / len(wide)
    return out


class _Writer:
    def __init__(self, doc: Document):
        fonts()
        self.buffer = io.BytesIO()
        self.c = Canvas(self.buffer, pagesize=A4, pageCompression=1)
        self.c.setTitle(doc.title)
        self.c.setAuthor(doc.club)
        self.c.setCreator("Vereinsheim")
        self.page = 0
        self.doc_no = 0  # documents in this file (each counts its own pages)
        self.dry = False  # measuring: move down without drawing
        self.lines: list[tuple[int, str]] = []
        self.transliterated = False
        self.begin(doc)

    def begin(self, doc: Document) -> None:
        """Start a document on a new page (the first one, or the next of several in one file)."""
        self.doc = doc
        self.lh = doc.letterhead or Letterhead(name=doc.club, logo=doc.logo)
        self.width, self.height = A4[0] / doc.zoom, A4[1] / doc.zoom
        self.zoom()
        self.window = self.lh.window if doc.recipient else ""  # only letters get the address field
        self.left = 25 * mm if self.window else MARGIN
        self.right = self.width - (20 * mm if self.window else MARGIN)
        # the foot of every page, wrapped once: what it needs is kept free above the bottom margin
        columns = [col for col in self.lh.footer_columns if col][:3]
        self.column_w = (self.right - self.left) / max(len(columns), 1)
        self.foot = [[part for line in col for part in wrap(self.clean(line), REGULAR, 7, self.column_w - 3 * mm)]
                     for col in columns]
        number_w = 0.0
        if self.lh.page_numbers:
            number_w = pdfmetrics.stringWidth(doc.page_label.format(999), REGULAR, 7.5) + 9 * mm
        self.foot_text = wrap(self.clean(doc.footer), REGULAR, 7.5, self.right - self.left - number_w) \
            if doc.footer else []
        lines = max((len(c) for c in self.foot), default=0)
        self.foot_y = 12 * mm + max(len(self.foot_text) - 1, 0) * FOOT_LINE  # the first line of the footer text
        self.bottom = self.foot_y + 14 * mm + lines * FOOT_LINE + (2 * mm if lines else 0)
        self.y = self.height - TOP
        self.page += 1
        self.doc_page = 1
        self.doc_no += 1

    def zoom(self) -> None:
        """At the start of every page: the canvas forgets its scale with each new one."""
        if self.doc.zoom != 1:
            self.c.scale(self.doc.zoom, self.doc.zoom)

    # drawing primitives (skipped while measuring)

    def text(self, x: float, value: str, font: str = REGULAR, size: float = 10, gray: float = 0,
             coloured: bool = False) -> None:
        if not self.dry:
            self.c.setFont(font, size)
            self.c.setFillGray(gray)
            if coloured:
                self.colour()
            self.c.drawString(x, self.y, value)
            self.c.setFillGray(0)
            self.c.setStrokeGray(0)
            self.lines.append((self.page, value))

    def fitted(self, x: float, value: str, font: str, size: float, width: float, gray: float = 0) -> float:
        """A line of an address, never wider than its field; the width it takes."""
        line, size = fit(self.clean(value), font, size, width)
        self.text(x, line, font, size, gray)
        return pdfmetrics.stringWidth(line, font, size)

    def clean(self, value: str) -> str:
        shown, changed = printable(value)
        self.transliterated |= changed and not self.dry
        return shown

    def need(self, space: float) -> None:
        if self.y - space < self.bottom:
            self.new_page()

    def new_page(self) -> None:
        if self.dry:
            self.y = self.height - TOP
            return
        self.footer()
        self.c.showPage()
        self.zoom()
        self.page += 1
        self.doc_page += 1
        self.y = self.height - TOP

    def colour(self) -> None:
        rgb = _hex(self.lh.colour)
        if rgb:
            self.c.setFillColorRGB(*rgb)
            self.c.setStrokeColorRGB(*rgb)

    def footer(self) -> None:
        """The footer columns, the footer line and the page number ("Page 2 of" and the total, a form drawn once the
        document's last page is known)."""
        c = self.c
        if self.foot:
            top = self.foot_y + 6 * mm + max(len(col) for col in self.foot) * FOOT_LINE
            c.setLineWidth(0.4)
            c.setStrokeGray(0.75)
            self.colour()
            c.line(self.left, top, self.right, top)
            c.setStrokeGray(0)
            c.setFillGray(0.3)
            c.setFont(REGULAR, 7)
            for i, col in enumerate(self.foot):
                for n, line in enumerate(col):
                    c.drawString(self.left + i * self.column_w, top - (n + 1) * FOOT_LINE, line)
                    self.lines.append((self.page, line))
        c.setFillGray(0.4)
        c.setFont(REGULAR, 7.5)
        for n, line in enumerate(self.foot_text):
            c.drawString(self.left, self.foot_y - n * FOOT_LINE, line)
            self.lines.append((self.page, line))
        if self.lh.page_numbers:
            c.setFont(REGULAR, 7.5)
            if self.doc.page_label:
                label = self.doc.page_label.format(self.doc_page)
                c.drawRightString(self.right - 5 * mm, 12 * mm, label)
                self.lines.append((self.page, label))
                c.saveState()
                c.translate(self.right - 4 * mm, 12 * mm)
                c.doForm(f"vh-pages-{self.doc_no}")
                c.restoreState()
            else:
                c.drawRightString(self.right, 12 * mm, str(self.doc_page))
        c.setFillGray(0)

    # parts

    def logo(self, top: float) -> float:
        """The logo at the right or left edge with its top at `top`; its width (0 without)."""
        lh = self.lh
        if not lh.logo or lh.logo_position == "none":
            return 0.0
        try:
            image = ImageReader(io.BytesIO(lh.logo))
            w, h = image.getSize()
            height = 16 * mm
            width = min(60 * mm, height * w / h)
            x = self.left if lh.logo_position == "left" else self.right - width
            self.c.drawImage(image, x, top - height, width=width, height=height, preserveAspectRatio=True,
                             mask="auto")
            return width
        except Exception as exc:  # noqa: BLE001 - a broken logo must not stop the document
            log.warning("club logo not drawn in the PDF: %s", exc)
            return 0.0

    def head(self) -> None:
        """The letterhead, the address (in the DIN 5008 field or under a heading) and the title."""
        doc, lh = self.doc, self.lh
        # above the address field of form A there are only 27 mm: a letter's logo stays inside them
        top = self.height - 8 * mm if self.window else self.y + 4 * mm
        logo_w = self.logo(top)
        left_logo = logo_w and lh.logo_position == "left"
        if self.window:
            self.window_head()
        else:
            x = self.left + (logo_w + 6 * mm if left_logo else 0)
            width = self.right - x - (logo_w + 6 * mm if logo_w and not left_logo else 0)
            self.fitted(x, lh.name, BOLD if lh.sender else REGULAR, 10, width)
            self.y -= 4.2 * mm
            for line in lh.sender:
                self.fitted(x, line, REGULAR, 8, width, gray=0.35)
                self.y -= 3.6 * mm
            self.y = min(self.y, top - 18 * mm) - 3 * mm
        if not self.dry and _hex(lh.colour):
            self.colour()
            self.c.setLineWidth(1.2)
            self.c.line(self.left, self.y + 3 * mm, self.right, self.y + 3 * mm)
            self.c.setStrokeGray(0)
            self.c.setFillGray(0)
        self.y -= 4 * mm
        for line in wrap(self.clean(doc.title), BOLD, 16, self.right - self.left - (0 if self.window else 30 * mm)):
            self.text(self.left, line, BOLD, 16, coloured=True)
            self.y -= 7 * mm
        self.y -= 3 * mm
        if doc.recipient and not self.window:
            self.section(Section(doc.to, [("", "\n".join(doc.recipient))]))

    def window_head(self) -> None:
        """DIN 5008: the club's name and address in the information block on the right, the
        return address and the recipient in the address field, fold marks and the hole mark at the left edge."""
        lh, c = self.lh, self.c
        form = WINDOW[self.window]
        x, width = INFO_LEFT, self.right - INFO_LEFT
        self.y = self.height - form["top"] - 2 * mm  # the information block starts beside the address field
        self.fitted(x, lh.name, BOLD, 9.5, width)
        self.y -= 4.4 * mm
        for line in lh.sender:
            self.fitted(x, line, REGULAR, 8.5, width, gray=0.3)
            self.y -= 3.9 * mm
        field_top = self.height - form["top"]
        left, width = WINDOW_LEFT + 5 * mm, WINDOW_WIDTH - 7 * mm
        if lh.sender_line:
            self.y = field_top - form["notes"] + 1.5 * mm
            drawn = self.fitted(left, lh.sender_line, REGULAR, 7, width, gray=0.3)
            if not self.dry:
                c.setLineWidth(0.3)
                c.setStrokeGray(0.5)
                c.line(left, self.y - 0.8 * mm, left + drawn, self.y - 0.8 * mm)
                c.setStrokeGray(0)
        self.y = field_top - form["notes"] - 4.2 * mm
        for line in self.doc.recipient[:6]:
            self.fitted(left, line, REGULAR, 10, width)
            self.y -= 4.4 * mm
        if not self.dry:
            c.setLineWidth(0.3)
            c.setStrokeGray(0.6)
            for fold in form["folds"]:
                c.line(3 * mm, self.height - fold, 8 * mm, self.height - fold)
            c.line(3 * mm, self.height / 2, 10 * mm, self.height / 2)  # the hole mark
            c.setStrokeGray(0)
        self.y = self.height - form["text"]

    def section(self, sec: Section) -> None:
        if sec.keep_together:
            fits = self.height - TOP - self.bottom
            height = self.measure(sec)
            if height <= fits and self.y - height < self.bottom:
                self.new_page()
        self.need(6 * mm + LINE)  # the heading never stands alone at the bottom
        self.text(self.left, self.clean(sec.heading), BOLD, 11)
        self.y -= 6 * mm
        for label, value in sec.rows:
            self.row(label, value)
        for sig in sec.signatures:
            self.signature(sig)
        if sec.qr is not None:
            self.qr_block(sec.qr)
        if sec.table is not None:
            self.table(sec.table)
        self.y -= 4 * mm

    def table(self, table: Table) -> None:
        line = table.size * 0.46 * mm
        self.need(4 * line * 2)  # the head never stands alone at the bottom
        self.table_row(table, table.head, True, True, line, None)
        for r in table.rows:
            self.table_row(table, r.cells, r.bold, r.rule, line, table.head)

    def table_row(self, table: Table, cells: list[str], bold: bool, rule: bool, line: float,
                  head: list[str] | None) -> None:
        """One row; on a new page the head (`head`) comes first again."""
        font = BOLD if bold else REGULAR
        wrapped = [wrap(self.clean(v), font, table.size, w - 2 * mm) if v else [""]
                   for (w, _), v in zip(table.columns, cells, strict=True)]
        height = max(len(lines) for lines in wrapped) * line
        if self.y - height < self.bottom:
            self.new_page()
            if head is not None:
                self.table_row(table, head, True, True, line, None)
        x = self.left
        for (w, align), lines in zip(table.columns, wrapped, strict=True):
            y = self.y
            for text in lines:
                if not self.dry:
                    self.c.setFont(font, table.size)
                    if align == "r":
                        self.c.drawRightString(x + w - 1 * mm, y, text)
                    else:
                        self.c.drawString(x + 1 * mm, y, text)
                    self.lines.append((self.page, text))
                y -= line
            x += w
        self.y -= height
        if rule and not self.dry:
            self.c.setLineWidth(0.3)
            self.c.setStrokeGray(0.8)
            self.c.line(self.left, self.y + line - 1.2 * mm, self.right, self.y + line - 1.2 * mm)
            self.c.setStrokeGray(0)
        self.y -= 1.2 * mm

    def modules(self, modules: list[list[bool]], x: float, top: float, size: float, border: int = 0) -> None:
        """The QR symbol `size` wide with its top left corner at (x, top)."""
        if self.dry:
            return
        n = len(modules) + 2 * border
        box = size / n
        self.c.setFillGray(0)
        for r, row in enumerate(modules):
            c = 0
            while c < len(row):
                if row[c]:
                    start = c
                    while c < len(row) and row[c]:
                        c += 1
                    self.c.rect(x + (start + border) * box, top - (r + border + 1) * box, (c - start) * box, box,
                                stroke=0, fill=1)
                else:
                    c += 1

    def qr_block(self, block: QrBlock) -> None:
        self.need(block.size + 4 * mm)
        top = self.y
        self.modules(block.modules, self.left, top, block.size, border=4)  # the quiet zone the standards ask
        x = self.left + block.size + 6 * mm
        self.y = top - 6 * mm
        for text in block.caption:
            for line in wrap(self.clean(text), REGULAR, 9.5, self.right - x):
                self.text(x, line, size=9.5)
                self.y -= 4.6 * mm
        self.y = min(self.y, top - block.size) - 2 * mm

    def swiss(self, part: SwissPart) -> None:
        """The receipt (62 mm) and the payment part (148 mm) in the lowest 105 mm of the page, after the Style Guide
        of the Swiss Payment Standards (IG QR-bill 2.4): titles 11 pt, headings 6 pt (receipt) and 8 pt (payment
        part) bold, values 8 and 10 pt; the QR code 46 mm with a 5 mm quiet zone, the Swiss cross 7 mm; the amount
        section below the quiet zone; "Acceptance point" right-aligned. The texts are those of the payload."""
        if self.y < 112 * mm:
            self.new_page()
        c = self.c
        h = 105 * mm
        c.setLineWidth(0.4)
        c.setDash(2, 2)
        c.line(0, h, self.width, h)
        c.line(62 * mm, 0, 62 * mm, h)
        c.setDash()
        c.setFont(SWISS, 7)
        c.drawCentredString(self.width / 2, h + 1.5 * mm, self.clean(part.labels["separate"]))
        lab = part.labels

        def heading(x: float, y: float, text: str, size: float, right: bool = False) -> None:
            c.setFont(SWISS_BOLD, size)
            (c.drawRightString if right else c.drawString)(x, y, self.clean(text))
            self.lines.append((self.page, text))

        def values(x: float, y: float, lines: list[str], size: float, width: float) -> float:
            for text in lines:
                for line in wrap(self.clean(text), SWISS, size, width):
                    c.setFont(SWISS, size)
                    c.drawString(x, y, line)
                    self.lines.append((self.page, line))
                    y -= size + 1  # line spacing 9 pt (receipt) and 11 pt (payment part)
            return y

        def blank_box(x: float, top: float, w: float, bh: float) -> None:
            c.setLineWidth(0.75)
            for cx, cy, dx, dy in ((x, top, 1, -1), (x + w, top, -1, -1), (x, top - bh, 1, 1),
                                   (x + w, top - bh, -1, 1)):
                c.line(cx, cy, cx + dx * 3 * mm, cy)
                c.line(cx, cy, cx, cy + dy * 2 * mm)

        def section(x: float, y: float, label: str, lines: list[str], hsize: float, vsize: float,
                    width: float) -> float:
            heading(x, y, label, hsize)
            return values(x, y - vsize - 1, lines, vsize, width) - (vsize + 1) / 2

        # receipt: 5 mm margins, 52 mm wide
        x, w = 5 * mm, 52 * mm
        heading(x, h - 5 * mm - 11, lab["receipt"], 11)
        y = h - 12 * mm - 6
        y = section(x, y, lab["account"], part.account, 6, 8, w)
        if part.reference:
            y = section(x, y, lab["reference"], [part.reference], 6, 8, w)
        if part.debtor:
            section(x, y, lab["payable_by"], part.debtor, 6, 8, w)
        else:
            heading(x, y, lab["payable_by_blank"], 6)
            blank_box(x, y - 2, w, 20 * mm)
        amount_y = h - 68 * mm - 6  # the amount section of the receipt starts 68 mm below the top
        heading(x, amount_y, lab["currency"], 6)
        heading(x + 12 * mm, amount_y, lab["amount"], 6)
        values(x, amount_y - 9, [part.currency], 8, 12 * mm)
        if part.amount:
            values(x + 12 * mm, amount_y - 9, [part.amount], 8, 40 * mm)
        else:
            blank_box(x + 22 * mm, amount_y - 2, 30 * mm, 10 * mm)
        heading(x + w, h - 82 * mm - 6, lab["acceptance"], 6, right=True)

        # payment part: title, QR code (46 mm at 67 mm, 17 mm from the top), amount below its quiet zone, then the
        # information section at 118 mm
        px = 67 * mm
        heading(px, h - 5 * mm - 11, lab["payment_part"], 11)
        qr_top = h - 17 * mm
        size = 46 * mm
        self.modules(part.modules, px, qr_top, size)
        cx, cy, cross = px + size / 2, qr_top - size / 2, 7 * mm
        border = cross * 1.4 / 32  # the cross's white border
        c.setFillGray(1)
        c.rect(cx - cross / 2 - border, cy - cross / 2 - border, cross + 2 * border, cross + 2 * border, stroke=0,
               fill=1)
        c.setFillGray(0)
        c.rect(cx - cross / 2, cy - cross / 2, cross, cross, stroke=0, fill=1)
        c.setFillGray(1)
        arm, length = cross * 3 / 32, cross * 20 / 32  # arm: half of its 6/32 width
        c.rect(cx - length / 2, cy - arm, length, 2 * arm, stroke=0, fill=1)
        c.rect(cx - arm, cy - length / 2, 2 * arm, length, stroke=0, fill=1)
        c.setFillGray(0)
        amount_y = qr_top - size - 5 * mm - 8  # below the quiet zone
        heading(px, amount_y, lab["currency"], 8)
        heading(px + 14 * mm, amount_y, lab["amount"], 8)
        values(px, amount_y - 11, [part.currency], 10, 14 * mm)
        if part.amount:
            values(px + 14 * mm, amount_y - 11, [part.amount], 10, 37 * mm)
        else:
            blank_box(px + 14 * mm, amount_y - 3, 40 * mm, 15 * mm)
        tx, tw = 118 * mm, self.width - 118 * mm - 5 * mm
        y = h - 5 * mm - 8
        y = section(tx, y, lab["account"], part.account, 8, 10, tw)
        if part.reference:
            y = section(tx, y, lab["reference"], [part.reference], 8, 10, tw)
        if part.additional:
            y = section(tx, y, lab["additional"], [part.additional], 8, 10, tw)
        if part.debtor:
            section(tx, y, lab["payable_by"], part.debtor, 8, 10, tw)
        else:
            heading(tx, y, lab["payable_by_blank"], 8)
            blank_box(tx, y - 3, 65 * mm, 25 * mm)

    def measure(self, sec: Section) -> float:
        start, page, lines = self.y, self.page, len(self.lines)
        self.dry, self.y = True, self.height - TOP
        top = self.y
        sec_copy = Section(sec.heading, sec.rows, sec.signatures, keep_together=False)
        self.section(sec_copy)
        height = top - self.y
        self.dry, self.y, self.page = False, start, page
        del self.lines[lines:]
        return height

    def row(self, label: str, value: str | Rich) -> None:
        width = self.right - self.left
        if isinstance(value, Rich):
            if label:
                self.need(3 * LINE)  # the label never stands alone at the bottom
                self.text(self.left, self.clean(label), size=9, gray=0.35)
                self.y -= LINE
            self.rich(value)
            return
        if not label:
            for line in wrap(self.clean(value), REGULAR, 9.5, width):
                self.need(LINE)
                self.text(self.left, line, size=9.5)
                self.y -= 4.6 * mm
            self.y -= 1.5 * mm
            return
        labels = wrap(self.clean(label), REGULAR, 9, LABEL_W)
        values = wrap(self.clean(value or "–"), REGULAR, 10, width - LABEL_W - 3 * mm)
        self.need(LINE * max(len(labels), len(values)))
        top = self.y
        for line in labels:
            self.text(self.left, line, size=9, gray=0.35)
            self.y -= LINE
        low = self.y
        self.y = top
        for line in values:
            self.text(self.left + LABEL_W + 3 * mm, line, size=10)
            self.y -= LINE
        self.y = min(self.y, low)

    # formatted texts

    def flow(self, spans: list[Span], width: float, size: float) -> list[list[tuple[float, Span]]]:
        """Lines of (x, piece): broken between words, a word too long for a line between its characters."""
        words: list[list[Span] | None] = [[]]  # None: a line break; words keep the pieces they are made of
        for span in spans:
            for part in re.findall(r"\n| +|[^ \n]+", self.clean(span.text)):
                piece = replace(span, text=part)
                if part == "\n":
                    words += [None, []]
                elif part[0] == " ":
                    words += [[piece], []]
                else:
                    word = words[-1]
                    if word is not None:
                        word.append(piece)
        lines: list[list[tuple[float, Span]]] = [[]]
        x = 0.0
        for word in words:
            if word is None:
                lines.append([])
                x = 0.0
                continue
            needed = sum(_width(p, size) for p in word)
            space = bool(word) and word[0].text[0] == " "
            if x and x + needed > width:
                lines.append([])
                x = 0.0
            if space and not x:
                continue
            for piece in word:
                rest = piece
                while x + (w := _width(rest, size)) > width and rest.text:
                    cut = 0
                    while cut < len(rest.text) and x + _width(replace(rest, text=rest.text[:cut + 1]), size) <= width:
                        cut += 1
                    cut = cut or (0 if x else 1)
                    if cut:
                        lines[-1].append((x, replace(rest, text=rest.text[:cut])))
                    rest = replace(rest, text=rest.text[cut:])
                    lines.append([])
                    x = 0.0
                if rest.text:
                    line = lines[-1]
                    if line and replace(line[-1][1], text="") == replace(rest, text=""):  # one piece again
                        line[-1] = (line[-1][0], replace(rest, text=line[-1][1].text + rest.text))
                    else:
                        line.append((x, rest))
                    x += w
        return lines

    def spans(self, left: float, line: list[tuple[float, Span]], size: float) -> None:
        """One line of a formatted text at the height reached."""
        if self.dry or not line:
            return
        c = self.c
        for dx, span in line:
            x, w = left + dx, _width(span, size)
            if span.href:
                c.setFillColorRGB(0.05, 0.3, 0.6)
                c.setStrokeColorRGB(0.05, 0.3, 0.6)
                c.setLineWidth(0.4)
                c.line(x, self.y - 1.2, x + w, self.y - 1.2)
                c.linkURL(span.href, (x, self.y - 2, x + w, self.y + size), relative=1)
            out = c.beginText()
            out.setTextTransform(1, 0, 0.2 if span.italic else 0, 1, x, self.y)  # the font has no italic of its own
            out.setFont(BOLD if span.bold else REGULAR, size)
            out.textOut(span.text)
            c.drawText(out)
            if span.strike:
                c.setLineWidth(0.5)
                c.line(x, self.y + size * 0.3, x + w, self.y + size * 0.3)
            c.setFillGray(0)
            c.setStrokeGray(0)
        self.lines.append((self.page, "".join(span.text for _, span in line).rstrip()))

    def rich(self, value: Rich) -> None:
        for n, block in enumerate(value.blocks):
            if n and not block.tight:  # a heading stands closer to what it is about
                self.y -= 3 * mm if block.heading else 0.6 * mm if value.blocks[n - 1].heading else 1.8 * mm
            left = self.left + block.indent * 5 * mm
            if block.picture is not None:
                self.picture(block.picture, left)
            elif block.rows:
                self.rich_table(block.rows, left)
            elif block.rule:
                self.need(LINE)
                if not self.dry:
                    self.c.setLineWidth(0.4)
                    self.c.line(left, self.y, self.right, self.y)
                self.y -= 4.6 * mm
            else:
                size = {1: 12.5, 2: 11.5}.get(block.heading, 10.5) if block.heading else 9.5
                spans = [replace(s, bold=True) for s in block.spans] if block.heading else block.spans
                if block.heading:
                    self.need(3 * LINE)  # never alone at the bottom
                for k, line in enumerate(self.flow(spans, self.right - left, size)):
                    self.need(LINE)
                    if k == 0 and block.bullet:
                        self.text(left - 4.5 * mm, block.bullet, size=size)
                    self.spans(left, line, size)
                    self.y -= size * 0.484 * mm
        self.y -= 1.5 * mm

    def picture(self, data: bytes, left: float) -> None:
        """A picture at 150 dots per inch, at most as wide as the text and 11 cm high."""
        try:
            image = ImageReader(io.BytesIO(data))
            w, h = (x * 72 / 150 for x in image.getSize())
        except Exception as exc:  # noqa: BLE001 - a broken picture must not stop the document
            log.warning("a picture is not drawn in the PDF: %s", exc)
            return
        scale = min(1, (self.right - left) / w, 110 * mm / h)
        w, h = w * scale, h * scale
        self.need(h + 4 * mm)
        top = self.y + 3 * mm  # where the line's text would begin
        if not self.dry:
            self.c.drawImage(image, left, top - h, width=w, height=h, mask="auto")
        self.y = top - h - 5 * mm

    def rich_table(self, rows: list[list[list[Span]]], left: float) -> None:
        size, step, pad = 9.0, 4.4 * mm, 1.5 * mm
        rows = [[[replace(s, bold=True) for s in cell] for cell in rows[0]], *rows[1:]]
        natural = [max(sum(_width(replace(s, text=self.clean(s.text)), size) for s in row[k]) for row in rows)
                   + 2 * pad + 1 for k in range(len(rows[0]))]
        widths = _shares(natural, self.right - left)

        def draw(row: list[list[Span]], head: bool = False) -> None:
            cells = [self.flow(cell, w - 2 * pad, size) for cell, w in zip(row, widths, strict=True)]
            count = max(len(lines) for lines in cells)
            if not head and self.y - (count - 1) * step - step - 2 * mm < self.bottom:  # not to be cut in two
                self.new_page()
                draw(rows[0], head=True)
            for k in range(count):  # a row longer than the page runs on
                self.need(step + 2 * mm)
                x = left
                for lines, w in zip(cells, widths, strict=True):
                    if k < len(lines):
                        self.spans(x + pad, lines[k], size)
                    x += w
                self.y -= step
            if not self.dry:
                self.c.setLineWidth(0.3)
                self.c.setStrokeGray(0.7)
                self.c.line(left, self.y + step - 1.6 * mm, left + sum(widths), self.y + step - 1.6 * mm)
                self.c.setStrokeGray(0)
            self.y -= 1.4 * mm

        self.need(2 * (step + 2 * mm))
        draw(rows[0], head=True)
        for row in rows[1:]:
            draw(row)

    def signature(self, sig: Signature) -> None:
        box_h = min(40 * mm, 80 * mm / max(sig.ratio, 0.5))
        box_w = box_h * sig.ratio
        self.need(box_h + 18 * mm)
        self.y -= 2 * mm
        top = self.y
        if sig.typed:
            self.y = top - box_h + 4 * mm
            self.text(self.left + 2 * mm, self.clean(sig.typed), BOLD, 16)
        elif not self.dry:
            self.c.setLineWidth(1.1)
            self.c.setLineCap(1)
            self.c.setLineJoin(1)
            for stroke in sig.strokes:
                if not stroke:
                    continue
                path = self.c.beginPath()
                x0, y0 = stroke[0]
                path.moveTo(self.left + x0 * box_w, top - y0 * box_h)
                for x, y in stroke[1:] or [(x0 + 0.002, y0)]:
                    path.lineTo(self.left + x * box_w, top - y * box_h)
                self.c.drawPath(path, stroke=1, fill=0)
        self.y = top - box_h - 2 * mm
        if not self.dry:
            self.c.setLineWidth(0.5)
            self.c.line(self.left, self.y, self.left + max(box_w, 80 * mm), self.y)
        self.y -= 4.5 * mm
        under = " · ".join(x for x in (sig.signed_by.strip(), sig.signed_at) if x)
        for line in wrap(self.clean(under), REGULAR, 9, self.right - self.left):
            self.text(self.left, line, size=9)
            self.y -= 4.2 * mm
        for extra in (sig.caption, sig.typed_note):
            for line in wrap(self.clean(extra), REGULAR, 8.5, self.right - self.left) if extra else []:
                self.text(self.left, line, size=8.5, gray=0.35)
                self.y -= 4 * mm
        self.y -= 5 * mm

    def end_document(self) -> None:
        if self.transliterated and self.doc.transliteration_note:
            self.y -= 2 * mm
            for line in wrap(self.doc.transliteration_note, REGULAR, 8.5, self.right - self.left):
                self.need(LINE)
                self.text(self.left, line, size=8.5, gray=0.35)
                self.y -= 4 * mm
        if self.doc.swiss is not None:
            self.swiss(self.doc.swiss)  # nothing else may stand in the payment part: no footer on this page
        else:
            self.footer()
        if self.lh.page_numbers and self.doc.page_label:  # the total of "Page 2 of", now that it is known
            self.c.beginForm(f"vh-pages-{self.doc_no}", 0, -2 * mm, 12 * mm, 4 * mm)
            self.c.setFont(REGULAR, 7.5)
            self.c.setFillGray(0.4)
            self.c.drawString(0, 0, str(self.doc_page))
            self.c.endForm()
            self.lines.append((self.page, str(self.doc_page)))

    def finish(self) -> bytes:
        self.end_document()
        self.c.save()
        return self.buffer.getvalue()


def render(doc: Document) -> Rendered:
    return render_all([doc])


def render_all(docs: list[Document]) -> Rendered:
    """Several documents in one PDF, each starting on a page of its own (payment requests for printing)."""
    if not docs:
        raise ValueError("no documents")
    out = Renderer()
    for doc in docs:
        out.add(doc)
    return out.finish()


class Renderer:
    """Documents added one by one into one PDF (a background job adds a batch, reports progress, adds the next)."""

    def __init__(self) -> None:
        self.writer: _Writer | None = None

    def add(self, doc: Document) -> None:
        w = self.writer
        if w is None:
            w = self.writer = _Writer(doc)
        else:
            w.end_document()
            w.c.showPage()
            w.begin(doc)
        w.head()
        for sec in doc.sections:
            w.section(sec)

    def finish(self) -> Rendered:
        w = self.writer
        if w is None:
            raise ValueError("no documents")
        w.end_document()
        w.c.save()
        return Rendered(w.buffer.getvalue(), w.lines, w.transliterated)
