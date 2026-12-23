"""The club's letterhead and receipt numbers (decisions 2026-12-21, "Individueller Touch": "PDF-Briefkopf und Belege").

One letterhead for every PDF Vereinsheim makes (application, cancellation, payment requests and reminders, receipts,
pre-notifications, coach statements, the cash book, petty cash vouchers): logo position, the club's address block,
the return address line and the DIN 5008 address field (form A or B) for letters in window envelopes, up to three
footer columns (board, bank, register and tax number), page numbers and the club's colour. Generators call
`document()`, which also gives the footer line (an own text, owntexts.py) and the page label in the reader's language.

Receipt numbers: cash receipts (payments) and petty cash entries are numbered without gaps as before; how a number is
shown ("Q-2027-0042") is a format with {number}, {year} and, for petty cash, {box}. The label is made once, when the
number is given, and stored with the payment or entry: a later change of the format renames nothing.
"""

import base64
import re
from typing import Annotated, Literal

from pydantic import BaseModel, Field, StringConstraints
from sqlalchemy.orm import Session

from . import brand, owntexts, pdfs
from . import settings as club_settings
from .commands import CommandError, Context, FileResult, command
from .dates import shown, today
from .i18n import message
from .schemas import Empty, In, Out

MAX_SENDER_LINES, SENDER_LINE_CHARS = 8, 80
MAX_FOOTER_LINES, FOOTER_LINE_CHARS = 4, 70


class LetterheadSettings(BaseModel):
    """Stored under "letterhead"."""

    logo_position: Literal["right", "left", "none"] = "right"
    sender: str = ""  # the club's address and contact, one line each; "" takes the creditor's address (fees)
    sender_line: str = ""  # the return address in the window; "" is made from the name and the first lines
    window: Literal["", "a", "b"] = ""  # DIN 5008 address field for letters: off, form A or form B
    footer: list[str] = Field(default_factory=list)  # up to 3 columns, lines separated by line breaks
    page_numbers: bool = True
    colour: bool = True  # title and rules in the club's main colour (black if it is too light to read)


class ReceiptSettings(BaseModel):
    """Stored under "receipts": how receipt numbers are shown."""

    cash_format: str = "{number}"
    petty_format: str = "{box}-{number}"
    digits: int = 0  # at least this many digits, with leading zeros (0: as it is)


def settings_of(s: Session) -> LetterheadSettings:
    return club_settings.load(s, "letterhead", LetterheadSettings)


def logo(s: Session) -> bytes | None:
    """The club's logo as a raster picture: the logo itself when it is PNG or JPEG, else the square icon the web app
    drew from it (an SVG or WebP logo cannot go into the PDF)."""
    for key in ("logo", "icon"):
        pic = club_settings.load(s, key, club_settings.Logo)
        if pic.data and pic.media_type in ("image/png", "image/jpeg"):
            return base64.b64decode(pic.data)
    return None


def _lines(text: str) -> list[str]:
    return [line.strip() for line in text.splitlines() if line.strip()]


def head(s: Session, lh: LetterheadSettings | None = None) -> pdfs.Letterhead:
    """The letterhead of the club as stored (or as given: the preview of unsaved settings)."""
    from .feeruns import fee_settings

    lh = lh or settings_of(s)
    look = club_settings.load(s, "look", club_settings.ClubLook)
    sender = _lines(lh.sender)
    if not sender:
        f = fee_settings(s)
        sender = [x for x in (f.creditor_street, f"{f.creditor_postcode} {f.creditor_city}".strip()) if x]
    line = lh.sender_line or " · ".join([look.name, *sender[:2]])
    colour = look.primary if lh.colour and brand.contrast(look.primary, "#ffffff") >= 3 else ""
    return pdfs.Letterhead(name=look.name, logo=logo(s), logo_position=lh.logo_position, sender=sender,
                           sender_line=line if lh.window else "", window=lh.window,
                           footer_columns=[_lines(col) for col in lh.footer if _lines(col)][:3],
                           page_numbers=lh.page_numbers, colour=colour)


def document(s: Session | None, lang: str, title: str, *, made_on: str = "", head_: pdfs.Letterhead | None = None,
             recipient: list[str] | None = None, to: str = "", own: owntexts.Texts | None = None,
             transliteration_note: str = "") -> pdfs.Document:
    """A document with the club's letterhead, its footer line ("Club · made with Vereinsheim on …", or the club's
    own) and page numbers in `lang`. Pass `head_` and `own` when making many documents at once."""
    if head_ is None or own is None:
        assert s is not None  # noqa: S101 - without a session both must be given
    lh = head_ or head(s)  # type: ignore[arg-type]
    own = own or owntexts.load(s)  # type: ignore[arg-type]
    look_short = lh.name
    return pdfs.Document(title=title, club=lh.name, logo=lh.logo, letterhead=lh, recipient=recipient or [], to=to,
                         footer=own("doc_footer", lang, club=look_short, date=shown(made_on or today().isoformat(),
                                                                                     lang)),
                         page_label=message("lh_page_of", lang), transliteration_note=transliteration_note)


def add_to_footer(doc: pdfs.Document, detail: str) -> None:
    """What kind of paper it is, after the club's footer line (the cash book, a coach statement)."""
    doc.footer = f"{doc.footer} · {detail}"


# --- receipt numbers -------------------------------------------------------------------------------------------------

def receipts_of(s: Session) -> ReceiptSettings:
    return club_settings.load(s, "receipts", ReceiptSettings)


def receipt_label(fmt: str, digits: int, number: int, year: str = "", box: str = "") -> str:
    padded = str(number).zfill(digits) if digits else str(number)
    return owntexts.fill(fmt, {"number": padded, "year": year, "box": box})


def cash_receipt_no(s: Session, number: int, day: str) -> str:
    """The label of a new cash receipt (payments.core.book stores it)."""
    r = receipts_of(s)
    return receipt_label(r.cash_format, r.digits, number, day[:4])


def petty_voucher_no(s: Session, number: int, day: str, box: str) -> str:
    """The label of a new petty cash entry (pettycash.core.add_entry stores it)."""
    r = receipts_of(s)
    return receipt_label(r.petty_format, r.digits, number, day[:4], box)


_FORMAT_NAME = re.compile(r"\{([a-z]+)\}")


def _check_format(fmt: str, allowed: set[str], need: tuple[str, ...] = ("number",)) -> str:
    """`need`: a petty cash number also names its box, for every box counts from 1."""
    fmt = fmt.strip()
    names = _FORMAT_NAME.findall(fmt)
    rest = _FORMAT_NAME.sub("", fmt)
    if not set(need) <= set(names) or not set(names) <= allowed | {"number"} or "{" in rest or "}" in rest \
            or re.search(r"[\x00-\x1f]", fmt):
        raise CommandError("receipt_format_bad", 400, ", ".join("{" + n + "}" for n in need),
                           ", ".join("{" + n + "}" for n in sorted(allowed)))
    return fmt


# --- commands --------------------------------------------------------------------------------------------------------

class LetterheadOut(Out):
    logo_position: str
    sender: str
    sender_line: str
    window: str
    footer: list[str]
    page_numbers: bool
    colour: bool
    cash_format: str
    petty_format: str
    digits: int
    sender_default: str  # what an empty sender takes (the creditor's address of the fee settings)
    sender_line_default: str  # what an empty return address takes
    cash_example: str  # receipt numbers as the formats show them
    petty_example: str


def _out(s: Session) -> LetterheadOut:
    lh, r = settings_of(s), receipts_of(s)
    auto = head(s, lh.model_copy(update={"sender": "", "sender_line": "", "window": "b"}))
    year = today().isoformat()
    return LetterheadOut(**lh.model_dump(), **r.model_dump(), sender_default="\n".join(auto.sender),
                         sender_line_default=auto.sender_line,
                         cash_example=receipt_label(r.cash_format, r.digits, 42, year[:4]),
                         petty_example=receipt_label(r.petty_format, r.digits, 7, year[:4],
                                                     "Kiosk"))


@command("letterhead_settings", "The club's letterhead for every PDF (logo position, address, DIN 5008 address field, "
         "footer columns, page numbers, colour) and how receipt numbers are shown.", input=Empty,
         output=LetterheadOut, method="GET", path="/club/letterhead", tag="settings")
def letterhead_settings(ctx: Context, _: Empty) -> LetterheadOut:
    return _out(ctx.session)


Block = Annotated[str, StringConstraints(max_length=1200)]


class LetterheadUpdate(In):
    logo_position: Literal["right", "left", "none"] | None = None
    sender: Block | None = None
    sender_line: Annotated[str, StringConstraints(max_length=90)] | None = None
    window: Literal["", "a", "b"] | None = None
    footer: list[Block] | None = Field(default=None, max_length=3)
    page_numbers: bool | None = None
    colour: bool | None = None
    cash_format: Annotated[str, StringConstraints(min_length=1, max_length=40)] | None = None
    petty_format: Annotated[str, StringConstraints(min_length=1, max_length=40)] | None = None
    digits: int | None = Field(default=None, ge=0, le=8)


def _block(text: str, lines: int, chars: int) -> str:
    rows = [line.rstrip() for line in text.replace("\r\n", "\n").split("\n")]
    while rows and not rows[-1]:
        rows.pop()
    if len(rows) > lines or any(len(r) > chars for r in rows) or any(re.search(r"[\x00-\x1f]", r) for r in rows):
        raise CommandError("lh_too_many_lines", 400, lines, chars)
    return "\n".join(rows)


@command("letterhead_settings_update", "Change the letterhead or the receipt number formats. Fields left out stay.",
         input=LetterheadUpdate, output=LetterheadOut, method="PATCH", path="/club/letterhead", tag="settings")
def letterhead_settings_update(ctx: Context, p: LetterheadUpdate) -> LetterheadOut:
    s = ctx.session
    lh, r = settings_of(s), receipts_of(s)
    changes = p.model_dump(exclude_none=True)
    if "sender" in changes:
        changes["sender"] = _block(changes["sender"], MAX_SENDER_LINES, SENDER_LINE_CHARS)
    if "sender_line" in changes and re.search(r"[\x00-\x1f]", changes["sender_line"]):
        raise CommandError("lh_too_many_lines", 400, 1, 90)
    if "footer" in changes:
        changes["footer"] = [_block(col, MAX_FOOTER_LINES, FOOTER_LINE_CHARS) for col in changes["footer"]]
    if "cash_format" in changes:
        changes["cash_format"] = _check_format(changes["cash_format"], {"year"})
    if "petty_format" in changes:
        changes["petty_format"] = _check_format(changes["petty_format"], {"year", "box"}, need=("number", "box"))
    lh_changes = {k: v for k, v in changes.items() if k in LetterheadSettings.model_fields}
    r_changes = {k: v for k, v in changes.items() if k in ReceiptSettings.model_fields}
    if lh_changes:
        club_settings.store(s, "letterhead", lh.model_copy(update=lh_changes))
    if r_changes:
        club_settings.store(s, "receipts", r.model_copy(update=r_changes))
    return _out(s)


def preview(s: Session, lang: str) -> pdfs.Rendered:
    """A sample letter with the stored letterhead (address field, two pages, footer)."""
    doc = document(s, lang, message("lh_preview_title", lang),
                   recipient=message("lh_sample_recipient", lang).split("\n"), to=message("pr_to", lang))
    rows: list[pdfs.Row] = [("", message("lh_preview_text", lang))]
    rows += [(f"{message('lh_preview_amount', lang)} {i}", f"{i * 10},00") for i in range(1, 6)]
    doc.sections.append(pdfs.Section(message("lh_preview_section", lang), rows))
    return pdfs.render(doc)


@command("letterhead_preview", "A sample letter with the stored letterhead as PDF.", input=Empty, output=None,
         method="GET", path="/club/letterhead/preview", tag="settings")
def letterhead_preview(ctx: Context, _: Empty) -> FileResult:
    rendered = preview(ctx.session, ctx.lang)
    return FileResult(rendered.data, "application/pdf", "", filename="letterhead-preview.pdf")
