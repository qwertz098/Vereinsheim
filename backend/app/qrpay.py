"""Payment codes for payment requests: references and QR codes a banking app reads. Pure functions, no database.

- References: the ISO 11649 creditor reference ("RF" + two check digits + up to 21 letters and digits), used in every
  currency, and the 27-digit QR reference of Swiss QR-bills (check digit modulo 10, recursive) for a QR-IBAN.
- EUR: the EPC QR code ("GiroCode", EPC069-12, version 002, UTF-8): banking apps fill in a SEPA credit transfer.
- CHF (and EUR from a Swiss or Liechtenstein account): the Swiss QR-bill payload (Swiss Payment Standards,
  Implementation Guidelines QR-bill 2.4, valid from 2026-11-14; structured addresses only), drawn with its Swiss
  cross. What the bill prints is read back from the payload (`swiss_printed`), so text and code never differ.
- Other currencies have no common standard: no QR code (the request says so).

The QR symbol itself comes from ReportLab's encoder (BSD, already used for the PDFs), in byte mode with the UTF-8
text; `png` draws it with Pillow for e-mails. No extra dependency: the Python package `qrbill` is MIT but needs
python-stdnum (LGPL), which the licence rules do not allow (decisions 2026-12-21).
"""

import io
import re
from dataclasses import dataclass
from decimal import Decimal
from functools import lru_cache

from anyascii import anyascii
from PIL import Image
from reportlab.graphics.barcode import qrencoder

from . import money

# --- references ------------------------------------------------------------------------------------------------------

_RF_BODY = re.compile(r"^[A-Z0-9]{1,21}$")
_QRR_TABLE = (0, 9, 4, 6, 8, 2, 7, 1, 3, 5)


def _iso7064(text: str) -> int:
    """The number of letters and digits (A = 10 … Z = 35) modulo 97."""
    return int("".join(str(int(c, 36)) for c in text)) % 97


def rf_reference(body: str) -> str:
    """The ISO 11649 creditor reference for `body` (letters and digits, at most 21): RF18539007547034."""
    body = body.upper()
    if not _RF_BODY.match(body):
        raise ValueError("an RF reference holds 1 to 21 letters and digits")
    check = 98 - _iso7064(body + "RF00")
    return f"RF{check:02d}{body}"


def rf_valid(reference: str) -> bool:
    ref = reference.replace(" ", "").upper()
    return bool(re.fullmatch(r"RF[0-9]{2}[A-Z0-9]{1,21}", ref)) and _iso7064(ref[4:] + ref[:4]) == 1


def qrr_check_digit(digits: str) -> int:
    """The check digit of a QR reference (modulo 10, recursive)."""
    carry = 0
    for d in digits:
        carry = _QRR_TABLE[(carry + int(d)) % 10]
    return (10 - carry) % 10


def qrr_reference(number: str) -> str:
    """The 27-digit QR reference: `number` (digits) padded with zeros to 26, then the check digit."""
    if not number.isdigit() or len(number) > 26:
        raise ValueError("a QR reference holds at most 26 digits before its check digit")
    body = number.zfill(26)
    return body + str(qrr_check_digit(body))


def qrr_valid(reference: str) -> bool:
    ref = reference.replace(" ", "")
    return len(ref) == 27 and ref.isdigit() and qrr_check_digit(ref[:26]) == int(ref[26])


def is_qr_iban(iban: str) -> bool:
    """A Swiss or Liechtenstein QR-IBAN: its institution id (positions 5 to 9) lies in 30000–31999."""
    return iban[:2] in ("CH", "LI") and len(iban) == 21 and iban[4:9].isdigit() and 30000 <= int(iban[4:9]) <= 31999


def grouped_reference(reference: str) -> str:
    """For reading aloud and typing: RF references in blocks of four, QR references 2 + 5 × 5."""
    if reference.startswith("RF"):
        return " ".join(reference[i:i + 4] for i in range(0, len(reference), 4))
    if len(reference) == 27:
        return reference[:2] + " " + " ".join(reference[i:i + 5] for i in range(2, 27, 5))
    return reference


def item_reference(run_id: int, item_id: int, qr_iban: bool = False, prefix: str = "") -> str:
    """The reference of one claim of a fee run: always the same for the same item, so a payment can be matched. A
    QR reference starts with the customer id the bank gave for the QR-IBAN (`prefix`, digits), if any."""
    number = f"{run_id:05d}{item_id:07d}"
    return qrr_reference(prefix + number.zfill(26 - len(prefix))) if qr_iban else rf_reference(number)


QRR_PREFIX_MAX = 14  # 26 digits before the check digit, 12 of them for run and item


# --- the EPC QR code ("GiroCode") ------------------------------------------------------------------------------------

EPC_MAX_BYTES = 331


def _one_line(text: str) -> str:
    return " ".join((text or "").split())


@dataclass(frozen=True)
class EpcTransfer:
    name: str  # the beneficiary (max 70)
    iban: str
    amount_minor: int  # euro cents; 0: the payer types the amount
    bic: str = ""  # optional in version 002 (within the EEA)
    reference: str = ""  # an RF creditor reference (structured); else `text`
    text: str = ""  # unstructured remittance (max 140), used without reference
    note: str = ""  # beneficiary to originator information (max 70), shown to the payer


def epc_payload(t: EpcTransfer) -> str:
    """The EPC069-12 text: twelve lines joined by LF, at most 331 bytes in UTF-8. Structured and unstructured
    remittance exclude each other; trailing empty lines are left out."""
    if t.amount_minor < 0 or t.amount_minor > 999_999_999_99:
        raise ValueError("EPC QR amounts lie between EUR 0.01 and 999999999.99")
    name = _one_line(t.name)[:70]
    if not name:
        raise ValueError("the beneficiary's name is required")
    iban = t.iban.replace(" ", "").upper()
    if not re.fullmatch(r"[A-Z]{2}[0-9]{2}[A-Z0-9]{1,30}", iban):
        raise ValueError("not an IBAN")
    reference = t.reference.replace(" ", "").upper()
    if reference and not rf_valid(reference):
        raise ValueError("the structured reference must be an RF creditor reference")
    lines = ["BCD", "002", "1", "SCT", t.bic.replace(" ", "").upper(), name, iban,
             f"EUR{money.plain(t.amount_minor, 'EUR')}" if t.amount_minor else "", "",
             reference, "" if reference else _one_line(t.text)[:140], _one_line(t.note)[:70]]
    # only long texts in multi-byte letters can be too long: shorten the note, then the text, then the name
    for field in (11, 10, 5):
        while len("\n".join(lines).encode("utf-8")) > EPC_MAX_BYTES and lines[field]:
            lines[field] = lines[field][:-1].rstrip()
    if not lines[5]:
        raise ValueError("the EPC QR code would be longer than 331 bytes")
    while lines[-1] == "":
        lines.pop()
    return "\n".join(lines)


# --- the Swiss QR-bill -----------------------------------------------------------------------------------------------

# The characters the QR-bill allows (IG QR-bill, "Character set"): Basic Latin, Latin-1 Supplement, Latin
# Extended-A and a few more; everything else is transliterated.
_SWISS_EXTRA = set("ȘșȚț€")


def swiss_text(text: str, max_length: int) -> str:
    out = []
    for ch in _one_line(text):
        o = ord(ch)
        if 0x20 <= o <= 0x7E or 0xA0 <= o <= 0x17F or ch in _SWISS_EXTRA:
            out.append(ch)
        else:
            out.append(anyascii(ch))
    return "".join(out)[:max_length].rstrip()


_HOUSE = re.compile(r"^(.*\S)\s+(\d+\s?[A-Za-z]?(?:[-/]\d+[A-Za-z]?)?)$")


def split_street(street: str) -> tuple[str, str]:
    """("Musterstrasse", "5a") from "Musterstrasse 5a"; a street without number stays whole."""
    match = _HOUSE.match(_one_line(street))
    return (match.group(1), match.group(2)) if match else (_one_line(street), "")


@dataclass(frozen=True)
class SwissAddress:
    name: str
    street: str  # with the house number; split for the structured address
    postcode: str
    town: str
    country: str  # two letters

    def complete(self) -> bool:
        return bool(_one_line(self.name) and _one_line(self.postcode) and _one_line(self.town)
                    and re.fullmatch(r"[A-Z]{2}", self.country or ""))

    def lines(self) -> list[str]:
        street, number = split_street(self.street)
        return ["S", swiss_text(self.name, 70), swiss_text(street, 70), swiss_text(number, 16),
                swiss_text(self.postcode, 16), swiss_text(self.town, 35), self.country.upper()]


@dataclass(frozen=True)
class SwissBill:
    iban: str  # CH or LI; a QR-IBAN needs a QR reference
    creditor: SwissAddress
    currency: str  # CHF or EUR
    amount_minor: int  # 0: open amount
    reference: str = ""  # QRR (27 digits) or SCOR (RF…); "" with a normal IBAN: NON
    message: str = ""  # unstructured message (max 140)
    debtor: SwissAddress | None = None


SWISS_MAX_CHARS = 997


def swiss_reference_type(bill: SwissBill) -> str:
    if is_qr_iban(bill.iban):
        return "QRR"
    return "SCOR" if bill.reference else "NON"


def swiss_payload(bill: SwissBill) -> str:
    """The QR-bill data: 31 lines (version 0200, coding 1), joined by LF, at most 997 characters."""
    iban = bill.iban.replace(" ", "").upper()
    if iban[:2] not in ("CH", "LI") or len(iban) != 21:
        raise ValueError("a QR-bill needs a Swiss or Liechtenstein IBAN")
    if bill.currency not in ("CHF", "EUR"):
        raise ValueError("a QR-bill is in CHF or EUR")
    if not bill.creditor.complete():
        raise ValueError("the creditor's address is incomplete")
    if bill.amount_minor < 0 or bill.amount_minor > 999_999_999_99:
        raise ValueError("QR-bill amounts lie between 0.01 and 999999999.99")
    kind = swiss_reference_type(bill)
    reference = bill.reference.replace(" ", "").upper()
    if kind == "QRR" and not qrr_valid(reference):
        raise ValueError("a QR-IBAN needs a valid QR reference")
    if kind == "SCOR" and not (rf_valid(reference) and len(reference) <= 25):
        raise ValueError("a creditor reference (SCOR) must be a valid RF reference")
    debtor = bill.debtor.lines() if bill.debtor is not None and bill.debtor.complete() else [""] * 7
    lines = ["SPC", "0200", "1", iban, *bill.creditor.lines(), *[""] * 7,
             money.plain(bill.amount_minor, bill.currency) if bill.amount_minor else "", bill.currency,
             *debtor, kind, reference if kind != "NON" else "", swiss_text(bill.message, 140), "EPD"]
    payload = "\n".join(lines)
    if len(payload) > SWISS_MAX_CHARS:
        raise ValueError("the QR-bill data is too long")
    return payload


@dataclass(frozen=True)
class SwissPrinted:
    """What the payment part and receipt print, taken from the payload itself."""

    account: list[str]  # IBAN in blocks of four, then the creditor's address lines
    reference: str  # grouped; "" without
    additional: str
    debtor: list[str]  # "" lines left out; empty: the box to fill in
    currency: str
    amount: str  # "1 234.50"; "" for an open amount


def _address_lines(fields: list[str]) -> list[str]:
    """Name, street with number, postcode and town; the country code only for addresses outside Switzerland and
    Liechtenstein ("DE-12345 Musterstadt")."""
    _, name, street, number, postcode, town, country = fields
    place = f"{postcode} {town}".strip()
    if country not in ("CH", "LI") and place:
        place = f"{country}-{place}"
    return [x for x in (name, f"{street} {number}".strip(), place) if x]


def swiss_printed(payload: str) -> SwissPrinted:
    lines = payload.split("\n")
    iban = lines[3]
    amount = lines[18]
    reference = lines[28]
    debtor = lines[20:27]
    return SwissPrinted(
        account=[" ".join(iban[i:i + 4] for i in range(0, len(iban), 4)), *_address_lines(lines[4:11])],
        reference=grouped_reference(reference) if reference else "",
        additional=lines[29],
        debtor=_address_lines(debtor) if debtor[0] else [],
        currency=lines[19],
        amount=swiss_amount_text(int(Decimal(amount) * 100)) if amount else "",
    )


def swiss_amount_text(amount_minor: int) -> str:
    """Amounts on the bill: blocks of three digits separated by spaces, two decimals ("1 234.50")."""
    value = Decimal(amount_minor) / 100
    whole, _, frac = f"{value:.2f}".partition(".")
    blocks: list[str] = []
    while len(whole) > 3:
        blocks.insert(0, whole[-3:])
        whole = whole[:-3]
    blocks.insert(0, whole)
    return " ".join(blocks) + "." + frac


# --- the QR symbol ---------------------------------------------------------------------------------------------------

@lru_cache(maxsize=4096)
def _matrix(payload: str, level: str) -> tuple[tuple[bool, ...], ...]:
    code = qrencoder.QRCode(None, getattr(qrencoder.QRErrorCorrectLevel, level))
    code.addData(qrencoder.QR8bitByte(payload.encode("utf-8")))
    code.make()
    return tuple(tuple(bool(x) for x in row) for row in code.modules)


def matrix(payload: str, level: str = "M") -> list[list[bool]]:
    """The modules of the QR symbol for `payload` in byte mode (UTF-8), dark = True. Level M as both standards ask.
    Cached: a request's PDF and its e-mail picture use the same symbol."""
    return [list(row) for row in _matrix(payload, level)]


def png(payload: str, scale: int = 6, border: int = 4, swiss_cross: bool = False) -> bytes:
    """The QR symbol as a PNG (black on white, a quiet zone of `border` modules); with the Swiss cross for QR-bills."""
    modules = matrix(payload)
    n = len(modules)
    size = (n + 2 * border) * scale
    img = Image.new("1", (size, size), 1)
    pixels = img.load()
    assert pixels is not None  # noqa: S101 - Pillow returns the access object for a new image
    for r, row in enumerate(modules):
        for c, dark in enumerate(row):
            if dark:
                for dy in range(scale):
                    for dx in range(scale):
                        pixels[(c + border) * scale + dx, (r + border) * scale + dy] = 0
    if swiss_cross:
        img = img.convert("RGB")
        _draw_cross_png(img, size, n * scale)
    out = io.BytesIO()
    img.save(out, "PNG", optimize=True)
    return out.getvalue()


def _draw_cross_png(img: Image.Image, size: int, symbol: int) -> None:
    """The Swiss cross: 7 mm of the 46 mm symbol (without quiet zone), centred; a white border, a black square, a white
    cross whose arms are 6/32 of the square wide and 20/32 long (Style Guide QR-bill)."""
    from PIL import ImageDraw

    side = round(symbol * 7 / 46)
    x0 = (size - side) // 2
    draw = ImageDraw.Draw(img)
    pad = max(1, side // 14)
    draw.rectangle([x0 - pad, x0 - pad, x0 + side + pad, x0 + side + pad], fill="white")
    draw.rectangle([x0, x0, x0 + side, x0 + side], fill="black")
    arm, length = round(side * 3 / 32), round(side * 20 / 32)  # arm: half its width (6/32 of the cross)
    cx = x0 + side // 2
    draw.rectangle([cx - length // 2, cx - arm, cx + length // 2, cx + arm], fill="white")
    draw.rectangle([cx - arm, cx - length // 2, cx + arm, cx + length // 2], fill="white")
