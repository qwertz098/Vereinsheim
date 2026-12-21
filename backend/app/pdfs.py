"""Documents as PDF (step 4c): the membership application with the SEPA mandate and the signatures drawn on screen, and
the cancellation (or withdrawal) of a membership; payment requests with a QR code (EPC "GiroCode") or the Swiss
QR-bill's payment part. Pure functions: data in, PDF bytes out; the callers store them in
the file store.

A signature is kept as strokes (lists of points, 0..1 of the pad's width and height) and drawn as lines, so it is sharp
at any size and needs no image; a name typed instead of a drawn signature is printed as such. The club's logo is drawn
when it is a PNG or JPEG. The font (IBM Plex Sans, SIL Open Font License, app/fonts/) is embedded: Latin, Greek and
Cyrillic letters come out right. Characters it lacks (Chinese, Arabic, Hebrew, emoji …) are printed as a Latin
transliteration in [brackets] with a note, and the caller learns of it (`Rendered.transliterated`) to tell the board.
"""

import io
import logging
from dataclasses import dataclass, field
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
_glyphs: set[int] = set()

# A logo is at most 200 KB, but a small PNG can claim a huge picture; Pillow refuses more than this many pixels.
Image.MAX_IMAGE_PIXELS = 25_000_000

Stroke = list[tuple[float, float]]


def _fonts() -> None:
    if not _glyphs:
        regular = TTFont(REGULAR, str(FONTS / "IBMPlexSans-Regular.ttf"))
        pdfmetrics.registerFont(regular)
        pdfmetrics.registerFont(TTFont(BOLD, str(FONTS / "IBMPlexSans-SemiBold.ttf")))
        _glyphs.update(regular.face.charToGlyph)


# --- text the font can show ------------------------------------------------------------------------------------------

def _wide(ch: str) -> bool:
    """A character of a script written without spaces between syllables (Chinese, Japanese, Korean)."""
    o = ord(ch)
    return 0x2E80 <= o <= 0x9FFF or 0xAC00 <= o <= 0xD7AF or 0xF900 <= o <= 0xFAFF


def printable(text: str) -> tuple[str, bool]:
    """`text` with every run of characters the font lacks replaced by its Latin transliteration in [brackets]; and
    whether anything was replaced."""
    _fonts()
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
    _fonts()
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


Row = tuple[str, str]  # (label, value); an empty label makes the value a paragraph over the full width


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
class Document:
    title: str
    club: str
    logo: bytes | None = None  # PNG or JPEG
    sections: list[Section] = field(default_factory=list)
    footer: str = ""
    transliteration_note: str = ""  # printed at the end when a name had to be transliterated
    swiss: SwissPart | None = None  # the QR-bill's payment part at the foot of the last page


@dataclass
class Rendered:
    data: bytes
    lines: list[tuple[int, str]]  # every line of text drawn, with its page (from 1): for tests and checks
    transliterated: bool


TOP, BOTTOM, MARGIN = 22 * mm, 26 * mm, 22 * mm
LABEL_W = 52 * mm
LINE = 5 * mm


class _Writer:
    def __init__(self, doc: Document):
        _fonts()
        self.buffer = io.BytesIO()
        self.c = Canvas(self.buffer, pagesize=A4, pageCompression=1)
        self.c.setTitle(doc.title)
        self.c.setAuthor(doc.club)
        self.c.setCreator("Vereinsheim")
        self.doc = doc
        self.width, self.height = A4
        self.left, self.right = MARGIN, self.width - MARGIN
        self.y = self.height - TOP
        self.page = 1
        self.dry = False  # measuring: move down without drawing
        self.lines: list[tuple[int, str]] = []
        self.transliterated = False

    # drawing primitives (skipped while measuring)

    def text(self, x: float, value: str, font: str = REGULAR, size: float = 10, gray: float = 0) -> None:
        if not self.dry:
            self.c.setFont(font, size)
            self.c.setFillGray(gray)
            self.c.drawString(x, self.y, value)
            self.c.setFillGray(0)
            self.lines.append((self.page, value))

    def clean(self, value: str) -> str:
        shown, changed = printable(value)
        self.transliterated |= changed and not self.dry
        return shown

    def need(self, space: float) -> None:
        if self.y - space < BOTTOM:
            self.new_page()

    def new_page(self) -> None:
        if self.dry:
            self.y = self.height - TOP
            return
        self.footer()
        self.c.showPage()
        self.page += 1
        self.y = self.height - TOP

    def footer(self) -> None:
        if self.doc.footer:
            self.c.setFont(REGULAR, 7.5)
            self.c.setFillGray(0.4)
            self.c.drawString(self.left, 14 * mm, self.clean(self.doc.footer)[:160])
            self.c.drawRightString(self.right, 14 * mm, str(self.page))
            self.c.setFillGray(0)

    # parts

    def head(self) -> None:
        doc = self.doc
        if doc.logo:
            try:
                image = ImageReader(io.BytesIO(doc.logo))
                w, h = image.getSize()
                height = 16 * mm
                width = min(60 * mm, height * w / h)
                self.c.drawImage(image, self.right - width, self.y - height + 4 * mm, width=width, height=height,
                                 preserveAspectRatio=True, mask="auto")
            except Exception as exc:  # noqa: BLE001 - a broken logo must not stop the document
                log.warning("club logo not drawn in the PDF: %s", exc)
        self.text(self.left, self.clean(doc.club), size=10)
        self.y -= 9 * mm
        for line in wrap(self.clean(doc.title), BOLD, 16, self.right - self.left - 64 * mm):
            self.text(self.left, line, BOLD, 16)
            self.y -= 7 * mm
        self.y -= 3 * mm

    def section(self, sec: Section) -> None:
        if sec.keep_together:
            fits = self.height - TOP - BOTTOM
            height = self.measure(sec)
            if height <= fits and self.y - height < BOTTOM:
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
        if self.y - height < BOTTOM:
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
        c.setFont(REGULAR, 7)
        c.drawCentredString(self.width / 2, h + 1.5 * mm, self.clean(part.labels["separate"]))
        lab = part.labels

        def heading(x: float, y: float, text: str, size: float, right: bool = False) -> None:
            c.setFont(BOLD, size)
            (c.drawRightString if right else c.drawString)(x, y, self.clean(text))
            self.lines.append((self.page, text))

        def values(x: float, y: float, lines: list[str], size: float, width: float) -> float:
            for text in lines:
                for line in wrap(self.clean(text), REGULAR, size, width):
                    c.setFont(REGULAR, size)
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

    def row(self, label: str, value: str) -> None:
        width = self.right - self.left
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
        for line in wrap(self.clean(f"{sig.signed_by} · {sig.signed_at}"), REGULAR, 9, self.right - self.left):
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
            w.doc, w.page, w.y = doc, w.page + 1, w.height - TOP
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
