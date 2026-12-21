"""The receipts as PDF, following the official samples (texts in `messages.FORM`, German only): one page per receipt
(the letter of 2013 asks for no more than one A4 page), the annex of a collective receipt on its own page(s).

Pure functions from a snapshot of what was certified: the receipt's row, its lines and the tax data stored with it,
so a receipt can be drawn again the same way. A duplicate is the stored original with a mark on every page
(`stamp`), never a new rendering."""

import io
import json
from dataclasses import dataclass

from pypdf import PdfReader, PdfWriter
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.pdfgen.canvas import Canvas

from .. import money, pdfs
from ..dates import shown
from . import words
from .core import DonationSettings
from .messages import FORM

TICK, NO_TICK = FORM["ticked"], FORM["unticked"]
COLUMNS: list[tuple[float, str]] = [(32 * mm, "l"), (58 * mm, "l"), (46 * mm, "l"), (30 * mm, "r")]


@dataclass
class Line:
    received_on: str
    kind: str  # money | expense | in_kind
    amount: int
    waiver: bool


@dataclass
class Snapshot:
    number: str
    kind: str  # money | in_kind | collective
    issued_on: str
    period_start: str
    period_end: str
    total: int
    donor_name: str
    donor_address: list[str]
    tax: dict  # issuer_name, issuer_address, office, number, notice_kind, notice_date, notice_period, purposes,
    # fees_not_deductible, place, signer, machine_office, machine_notified_on; in kind: description, origin,
    # valuation_documents
    lines: list[Line]
    machine: bool


def tax_snapshot(issuer_name: str, issuer_address: str, cfg: DonationSettings, place: str,
                 extra: dict | None = None) -> dict:
    """What a receipt prints of the club, stored with it (`don_receipt.tax`)."""
    signer = ", ".join(x for x in (cfg.signer_name, cfg.signer_role) if x)
    return {"issuer_name": issuer_name, "issuer_address": issuer_address, "office": cfg.tax_office,
            "number": cfg.tax_number, "notice_kind": cfg.notice_kind, "notice_date": cfg.notice_date,
            "notice_period": cfg.notice_period, "purposes": cfg.purposes,
            "fees_not_deductible": cfg.fees_not_deductible, "place": place, "signer": signer,
            "machine_office": cfg.tax_office, "machine_notified_on": cfg.machine_notified_on, **(extra or {})}


def _euro(cents: int) -> str:
    return money.format_amount(cents, "EUR", "de")


def _status(tax: dict) -> str:
    values = {"purposes": tax["purposes"], "office": tax["office"], "number": tax["number"],
              "date": shown(tax["notice_date"], "de"), "period": tax.get("notice_period", "")}
    return f"{TICK} " + FORM["exemption" if tax["notice_kind"] == "exemption" else "60a"].format(**values)


def document(snap: Snapshot, logo: bytes | None, facsimile: tuple[list[list[tuple[float, float]]], float] | None
             ) -> list[pdfs.Document]:
    """The receipt (and, for a collective receipt, its annex) as documents for `pdfs.render_all`."""
    tax = snap.tax
    title = FORM[f"title_{snap.kind}"]
    club = FORM["issuer"].format(", ".join(x for x in (tax["issuer_name"], tax["issuer_address"]) if x))
    donor = ", ".join([snap.donor_name, *snap.donor_address])
    head = pdfs.Section(FORM["number"].format(snap.number), [("", FORM["subtitle"])])
    who = pdfs.Section(FORM["donor"], [("", donor)])
    rows: list[pdfs.Row] = []
    if snap.kind == "collective":
        rows += [(FORM["figures"], _euro(snap.total)),
                 (FORM["letters"], words.euros(snap.total)),
                 (FORM["period"], f"{shown(snap.period_start, 'de')} – {shown(snap.period_end, 'de')}")]
    else:
        rows += [(FORM["figures"], _euro(snap.total)), (FORM["letters"], words.euros(snap.total)),
                 (FORM["day"], shown(snap.period_start, "de"))]
    if snap.kind == "money":
        waiver = snap.lines[0].waiver
        marks = (TICK, NO_TICK) if waiver else (NO_TICK, TICK)
        rows.append(("", f"{FORM['waiver']}:  " + FORM["yes_no"].format(*marks)))
    if snap.kind == "in_kind":
        rows.append((FORM["in_kind_description"], tax.get("description", "")))
        origin = tax.get("origin", "")
        rows.append(("", f"{TICK} " + FORM[f"origin_{origin}"]))
        if tax.get("valuation_documents"):
            rows.append(("", f"{TICK} " + FORM["valuation_documents"]))
    rows.append(("", _status(tax)))
    rows.append(("", FORM["used_for"].format(purposes=tax["purposes"])))
    if tax.get("fees_not_deductible") and snap.kind != "in_kind":
        rows.append(("", FORM["fees_head"]))
        rows.append(("", f"{TICK} " + FORM["fees_collective" if snap.kind == "collective" else "fees_single"]))
    if snap.kind == "collective":
        rows.append(("", FORM["waiver_annex"]))
        rows.append(("", FORM["no_other"]))
    machine = snap.machine and facsimile is not None
    strokes, ratio = facsimile if machine and facsimile else ([], 4.0)
    note = FORM["machine"].format(office=tax.get("machine_office", ""), date=shown(tax.get("machine_notified_on"),
                                                                                    "de")) if machine else ""
    sig = pdfs.Signature(strokes=strokes, ratio=max(ratio, 3.5), signed_by=f"{tax['place']}, "
                         f"{shown(snap.issued_on, 'de')}", signed_at=tax.get("signer") or tax["issuer_name"],
                         caption=FORM["signature"], typed_note=note)
    body = pdfs.Section(FORM["total" if snap.kind == "collective" else "value" if snap.kind == "in_kind"
                             else "amount"], rows, signatures=[sig])
    hint = pdfs.Section(FORM["hint"], [("", FORM["hint_liability"]), ("", FORM["hint_age"])])
    footer = FORM["footer"].format(tax["issuer_name"], snap.number)
    docs = [pdfs.Document(title=title, club=club, logo=logo, sections=[head, who, body, hint], footer=footer)]
    if snap.kind == "collective":
        table = pdfs.Table(COLUMNS, [FORM["col_day"], FORM["col_kind"], FORM["col_waiver"], FORM["col_amount"]])
        for x in snap.lines:
            table.rows.append(pdfs.TableRow([shown(x.received_on, "de"), FORM["kind_money"],
                                             FORM["yes" if x.waiver else "no"], _euro(x.amount)]))
        table.rows.append(pdfs.TableRow(["", FORM["sum"], "", _euro(snap.total)], bold=True))
        docs.append(pdfs.Document(title=FORM["annex_title"], club=club, logo=logo, footer=footer, sections=[
            pdfs.Section(FORM["annex_head"].format(snap.number, snap.donor_name), [("", donor)], table=table)]))
    return docs


def render(snap: Snapshot, logo: bytes | None, facsimile: tuple[list[list[tuple[float, float]]], float] | None
           ) -> pdfs.Rendered:
    return pdfs.render_all(document(snap, logo, facsimile))


def stamp(original: bytes, text: str) -> bytes:
    """The stored receipt with `text` across the top of every page (the duplicate's mark); nothing else changes."""
    pdfs._fonts()  # noqa: SLF001 - the embedded font of the receipts
    writer = PdfWriter(clone_from=io.BytesIO(original))
    for page in writer.pages:
        width, height = float(page.mediabox.width), float(page.mediabox.height)
        buf = io.BytesIO()
        c = Canvas(buf, pagesize=(width, height) if width and height else A4)
        c.setFont(pdfs.BOLD, 10)
        c.setFillColorRGB(0.75, 0.1, 0.1)
        c.drawString(22 * mm, height - 11 * mm, text)
        c.save()
        page.merge_page(PdfReader(io.BytesIO(buf.getvalue())).pages[0])
    out = io.BytesIO()
    writer.write(out)
    return out.getvalue()


def snapshot_tax(raw: str) -> dict:
    return json.loads(raw or "{}")
