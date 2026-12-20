"""Documents as PDF (step 4c): the membership application with the SEPA mandate and the signatures drawn on screen, and
the cancellation (or withdrawal) of a membership. Pure functions: data in, PDF bytes out; the callers store them in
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
class Section:
    heading: str
    rows: list[Row] = field(default_factory=list)
    signatures: list[Signature] = field(default_factory=list)
    keep_together: bool = False  # never split over two pages (the declaration with its signature)


@dataclass
class Document:
    title: str
    club: str
    logo: bytes | None = None  # PNG or JPEG
    sections: list[Section] = field(default_factory=list)
    footer: str = ""
    transliteration_note: str = ""  # printed at the end when a name had to be transliterated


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
        self.y -= 4 * mm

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

    def finish(self) -> bytes:
        if self.transliterated and self.doc.transliteration_note:
            self.y -= 2 * mm
            for line in wrap(self.doc.transliteration_note, REGULAR, 8.5, self.right - self.left):
                self.need(LINE)
                self.text(self.left, line, size=8.5, gray=0.35)
                self.y -= 4 * mm
        self.footer()
        self.c.save()
        return self.buffer.getvalue()


def render(doc: Document) -> Rendered:
    w = _Writer(doc)
    w.head()
    for sec in doc.sections:
        w.section(sec)
    data = w.finish()
    return Rendered(data, w.lines, w.transliterated)
