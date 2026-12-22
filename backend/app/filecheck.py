"""Checks of files people send as a data URL (receipts of the petty cash, attachments of assemblies): a PDF is kept
as it is and therefore checked strictly, a picture is made anew without metadata. Errors have codes `file_*` with
neutral texts; a module may say them in its own words (pettycash.core.parse_receipt)."""

import base64
import binascii
import io
import re
import zipfile
from dataclasses import dataclass

from .commands import CommandError

MAX_FILE = 10 * 1024 * 1024  # bytes of one file as sent (a phone photo, a scanned PDF)
_DATA_URL = re.compile(r"^data:([a-z]+/[a-z0-9.+-]+)?;base64,([A-Za-z0-9+/=\s]+)$")
MAX_PDF_PAGES = 50  # an invoice with its terms, a budget; not a book
# PDF names that run something, open something, or carry files (checked on every object the document reaches)
_PDF_FORBIDDEN = {"/JavaScript", "/JS", "/Launch", "/EmbeddedFile", "/EmbeddedFiles", "/OpenAction", "/AA",
                  "/RichMedia", "/XFA"}


@dataclass
class Upload:
    data: bytes
    media_type: str
    name: str


def check_pdf(raw: bytes) -> None:
    """A PDF is stored as it is (never rewritten), so it is checked strictly first: one PDF from the first
    byte to its last %%EOF (nothing appended, not also a ZIP or a web page), readable by pypdf in strict mode, not
    encrypted, 1 to MAX_PDF_PAGES pages, and no object reachable from it that runs scripts, launches programs, acts
    on opening or embeds files."""
    from pypdf import PdfReader
    from pypdf.errors import PyPdfError
    from pypdf.generic import ArrayObject, DictionaryObject, IndirectObject

    if not re.match(rb"%PDF-[12]\.\d", raw) or not raw.rstrip().endswith(b"%%EOF"):
        raise CommandError("file_unreadable", 400)  # cut off on the way, something appended, or not a PDF at all
    head = raw[:4096].lower()
    if b"<html" in head or b"<script" in head or b"<svg" in head:
        raise CommandError("file_unreadable", 400)  # a page a browser would also show
    if zipfile.is_zipfile(io.BytesIO(raw)):
        raise CommandError("file_unreadable", 400)  # also a ZIP (a polyglot)
    try:
        reader = PdfReader(io.BytesIO(raw), strict=True)
        if reader.is_encrypted:
            raise CommandError("file_encrypted", 400)
        pages = len(reader.pages)
        if pages < 1:
            raise CommandError("file_unreadable", 400)
        if pages > MAX_PDF_PAGES:
            raise CommandError("file_pages", 400, MAX_PDF_PAGES)
        seen: set[tuple[int, int]] = set()
        todo: list[object] = [reader.trailer]
        while todo:
            obj = todo.pop()
            if isinstance(obj, IndirectObject):
                key = (obj.idnum, obj.generation)
                if key in seen:
                    continue
                seen.add(key)
                obj = obj.get_object()
            if isinstance(obj, DictionaryObject):  # also the dictionary of a stream
                for name, value in obj.items():
                    if name in _PDF_FORBIDDEN or value in ("/JavaScript", "/Launch"):
                        raise CommandError("file_active", 400)
                    todo.append(value)
            elif isinstance(obj, ArrayObject):
                todo.extend(obj)
            if len(seen) > 100_000:
                raise CommandError("file_unreadable", 400)
    except CommandError:
        raise
    except (PyPdfError, ValueError, KeyError, TypeError, AttributeError, RecursionError, OSError) as exc:
        raise CommandError("file_unreadable", 400) from exc


def parse(value: str, name: str, fallback: str = "file") -> Upload:
    """A file as sent (data URL), checked and made ready once: a PDF as it is (`check_pdf`), a picture made anew
    without metadata like the website's photos (Pillow)."""
    from .homepage import images

    m = _DATA_URL.match(value or "")
    if not m:
        raise CommandError("file_unreadable", 400)
    if len(m.group(2)) > MAX_FILE * 4 // 3 + 64:
        raise CommandError("file_too_large", 400, f"{MAX_FILE // 1024 // 1024} MB")
    try:
        raw = base64.b64decode(re.sub(r"\s+", "", m.group(2)), validate=True)
    except binascii.Error as exc:
        raise CommandError("file_unreadable", 400) from exc
    if not raw:
        raise CommandError("file_unreadable", 400)
    if len(raw) > MAX_FILE:
        raise CommandError("file_too_large", 400, f"{MAX_FILE // 1024 // 1024} MB")
    stem = re.sub(r"[^\w.-]+", "_", re.sub(r"\.[A-Za-z0-9]{1,5}$", "", name or ""))[:60].strip("._") or fallback
    if raw.startswith(b"%PDF-"):
        check_pdf(raw)
        return Upload(raw, "application/pdf", f"{stem}.pdf")
    try:
        pic = images.picture(raw)
    except CommandError as exc:
        if exc.code == "hp_heic":
            raise CommandError("file_heic", 400) from exc
        if exc.code in ("hp_image_pixels", "hp_image_too_large"):
            raise CommandError("file_pixels", 400) from exc
        raise CommandError("file_unreadable", 400) from exc
    return Upload(pic.data, pic.media_type, f"{stem}.jpg")
