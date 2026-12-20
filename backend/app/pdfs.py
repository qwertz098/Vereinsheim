"""Documents as PDF (step 4c): the membership application with the SEPA mandate and the signature drawn on screen, and
the cancellation of a membership. Pure functions: data in, PDF bytes out; the callers store them in the file store.

The signature is kept as strokes (lists of points, 0..1 of the pad's width and height) and drawn as lines, so it is
sharp at any size and needs no image. The club's logo is drawn when it is a PNG or JPEG. The font (IBM Plex Sans, SIL
Open Font License, app/fonts/) is embedded, so names in Latin, Greek and Cyrillic letters come out right.
"""

import io
from dataclasses import dataclass, field
from pathlib import Path

from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.lib.utils import ImageReader, simpleSplit
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen.canvas import Canvas

FONTS = Path(__file__).parent / "fonts"
REGULAR, BOLD = "Plex", "Plex-SemiBold"
_registered = False

Stroke = list[tuple[float, float]]


def _fonts() -> None:
    global _registered
    if not _registered:
        pdfmetrics.registerFont(TTFont(REGULAR, str(FONTS / "IBMPlexSans-Regular.ttf")))
        pdfmetrics.registerFont(TTFont(BOLD, str(FONTS / "IBMPlexSans-SemiBold.ttf")))
        _registered = True


@dataclass
class Signature:
    strokes: list[Stroke]
    ratio: float  # width / height of the pad
    signed_by: str  # the name written under it
    signed_at: str  # when, as shown


@dataclass
class Document:
    """A document of sections; each section is a heading and lines of "label: value" or plain paragraphs."""

    title: str
    club: str
    logo: bytes | None = None
    logo_type: str = ""
    sections: list[tuple[str, list[tuple[str, str]]]] = field(default_factory=list)
    signature: Signature | None = None
    footer: str = ""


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
        self.left, self.right = 22 * mm, self.width - 22 * mm
        self.y = self.height - 22 * mm

    def _need(self, space: float) -> None:
        if self.y - space < 30 * mm:
            self._footer()
            self.c.showPage()
            self.y = self.height - 22 * mm

    def _footer(self) -> None:
        if self.doc.footer:
            self.c.setFont(REGULAR, 7.5)
            self.c.setFillGray(0.4)
            self.c.drawString(self.left, 14 * mm, self.doc.footer[:160])
            self.c.setFillGray(0)

    def head(self) -> None:
        doc = self.doc
        if doc.logo and doc.logo_type in ("image/png", "image/jpeg"):
            try:
                image = ImageReader(io.BytesIO(doc.logo))
                w, h = image.getSize()
                height = 16 * mm
                width = min(60 * mm, height * w / h)
                self.c.drawImage(image, self.right - width, self.y - height + 4 * mm, width=width, height=height,
                                 preserveAspectRatio=True, mask="auto")
            except Exception:  # noqa: BLE001, S110 - a broken logo must not stop the document
                pass
        self.c.setFont(REGULAR, 10)
        self.c.drawString(self.left, self.y, doc.club)
        self.y -= 9 * mm
        self.c.setFont(BOLD, 16)
        self.c.drawString(self.left, self.y, doc.title)
        self.y -= 10 * mm

    def section(self, heading: str, rows: list[tuple[str, str]]) -> None:
        self._need(14 * mm)
        self.c.setFont(BOLD, 11)
        self.c.drawString(self.left, self.y, heading)
        self.y -= 6 * mm
        for label, value in rows:
            if label:
                lines = simpleSplit(value or "–", REGULAR, 10, self.right - self.left - 55 * mm)
                self._need(5 * mm * len(lines))
                self.c.setFont(REGULAR, 9)
                self.c.setFillGray(0.35)
                self.c.drawString(self.left, self.y, label)
                self.c.setFillGray(0)
                self.c.setFont(REGULAR, 10)
                for line in lines:
                    self.c.drawString(self.left + 55 * mm, self.y, line)
                    self.y -= 5 * mm
            else:
                for paragraph in value.split("\n"):
                    for line in simpleSplit(paragraph, REGULAR, 9.5, self.right - self.left) or [""]:
                        self._need(5 * mm)
                        self.c.setFont(REGULAR, 9.5)
                        self.c.drawString(self.left, self.y, line)
                        self.y -= 4.6 * mm
        self.y -= 4 * mm

    def signature(self, sig: Signature) -> None:
        box_w = 80 * mm
        box_h = box_w / max(sig.ratio, 0.5)
        box_h = min(box_h, 40 * mm)
        self._need(box_h + 16 * mm)
        top = self.y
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
        self.c.setLineWidth(0.5)
        self.c.line(self.left, self.y, self.left + box_w, self.y)
        self.y -= 4.5 * mm
        self.c.setFont(REGULAR, 9)
        self.c.drawString(self.left, self.y, f"{sig.signed_by} · {sig.signed_at}")
        self.y -= 8 * mm

    def finish(self) -> bytes:
        self._footer()
        self.c.save()
        return self.buffer.getvalue()


def render(doc: Document) -> bytes:
    w = _Writer(doc)
    w.head()
    for heading, rows in doc.sections:
        w.section(heading, rows)
    if doc.signature is not None:
        w.signature(doc.signature)
    return w.finish()
