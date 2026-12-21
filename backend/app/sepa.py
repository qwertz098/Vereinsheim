"""SEPA direct debit file (ISO 20022 pain.008.001.08, the version of the Deutsche Kreditwirtschaft's DFÜ annex 3
since 2023/2025) for the upload to online banking. Pure functions: data in, XML bytes out.

Texts are reduced to the SEPA basic Latin character set (EPC: a–z A–Z 0–9 / - ? : ( ) . , ' + space), umlauts as
ae/oe/ue/ss and other scripts transliterated (anyascii), so every bank takes the file; fields are cut to their
maximum lengths.
"""

import re
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from decimal import Decimal
from xml.etree import ElementTree as ET

from anyascii import anyascii

NS = "urn:iso:std:iso:20022:tech:xsd:pain.008.001.08"
_ALLOWED = re.compile(r"[^A-Za-z0-9/\-?:().,'+ ]")
_GERMAN = str.maketrans({"ä": "ae", "ö": "oe", "ü": "ue", "Ä": "Ae", "Ö": "Oe", "Ü": "Ue", "ß": "ss", "&": "+"})


def sepa_text(text: str, max_length: int) -> str:
    """The text in the SEPA basic character set, at most `max_length` characters."""
    plain = anyascii((text or "").translate(_GERMAN))
    cleaned = re.sub(r"\s+", " ", _ALLOWED.sub(" ", plain)).strip()
    return cleaned[:max_length].rstrip()


def sepa_id(text: str, max_length: int = 35) -> str:
    """An identifier (message, end-to-end, mandate): basic characters without spaces."""
    return sepa_text(text, max_length).replace(" ", "")[:max_length]


@dataclass(frozen=True)
class Creditor:
    name: str
    iban: str
    bic: str  # "" when unknown: then NOTPROVIDED (allowed within SEPA)
    creditor_id: str  # Gläubiger-Identifikationsnummer, e.g. DE98ZZZ09999999999


@dataclass(frozen=True)
class Amendment:
    """What changed in a mandate since the bank last saw it (SEPA Core rulebook, DK annex 3; amendments.py).
    Each field holds the value the bank knows, "" when unchanged. `smnda`: the debtor's account moved to another
    bank (or the bank cannot be told): "SMNDA" instead of the original IBAN."""

    mandate_id: str = ""
    creditor_id: str = ""
    creditor_name: str = ""
    debtor_iban: str = ""
    smnda: bool = False

    def __bool__(self) -> bool:
        return bool(self.mandate_id or self.creditor_id or self.creditor_name or self.debtor_iban or self.smnda)


@dataclass(frozen=True)
class Debit:
    end_to_end_id: str
    amount_cents: int
    mandate_id: str
    mandate_signed_on: date
    debtor_name: str
    debtor_iban: str
    debtor_bic: str
    remittance: str
    debtor_country: str = ""  # with the town: a structured address (needed for debtors outside the EEA)
    debtor_town: str = ""
    debtor_street: str = ""
    debtor_postcode: str = ""
    amendment: Amendment | None = None  # set: AmdmntInd true with the details (the sequence type stays RCUR)


def _sub(parent: ET.Element, tag: str, text: str | None = None, **attrs: str) -> ET.Element:
    el = ET.SubElement(parent, tag, attrs)
    if text is not None:
        el.text = text
    return el


def _amount(cents: int) -> str:
    return str((Decimal(cents) / 100).quantize(Decimal("0.01")))


def _agent(parent: ET.Element, tag: str, bic: str) -> None:
    inst = _sub(_sub(parent, tag), "FinInstnId")
    if bic:
        _sub(inst, "BICFI", bic)
    else:
        _sub(_sub(inst, "Othr"), "Id", "NOTPROVIDED")


def _amendment(mandate: ET.Element, a: Amendment) -> None:
    """AmdmntInd and AmdmntInfDtls in the order of the schema: OrgnlMndtId, OrgnlCdtrSchmeId (Nm, Id),
    OrgnlDbtrAcct (the original IBAN within the same bank, else "SMNDA"; the original debtor agent is never given)."""
    _sub(mandate, "AmdmntInd", "true")
    details = _sub(mandate, "AmdmntInfDtls")
    if a.mandate_id:
        _sub(details, "OrgnlMndtId", sepa_id(a.mandate_id))
    if a.creditor_id or a.creditor_name:
        scheme = _sub(details, "OrgnlCdtrSchmeId")
        if a.creditor_name:
            _sub(scheme, "Nm", sepa_text(a.creditor_name, 70))
        if a.creditor_id:
            other = _sub(_sub(_sub(scheme, "Id"), "PrvtId"), "Othr")
            _sub(other, "Id", sepa_id(a.creditor_id))
            _sub(_sub(other, "SchmeNm"), "Prtry", "SEPA")
    if a.smnda:
        _sub(_sub(_sub(_sub(details, "OrgnlDbtrAcct"), "Id"), "Othr"), "Id", "SMNDA")
    elif a.debtor_iban:
        _sub(_sub(_sub(details, "OrgnlDbtrAcct"), "Id"), "IBAN", a.debtor_iban)


def pain008(message_id: str, creditor: Creditor, collection_date: date, debits: list[Debit],
            sequence_type: str = "RCUR", created: datetime | None = None) -> bytes:
    """The pain.008.001.08 document for one collection date and sequence type (CORE direct debit)."""
    if not debits:
        raise ValueError("no debits")
    if any(d.amount_cents <= 0 for d in debits):
        raise ValueError("every debit needs a positive amount")
    total = sum(d.amount_cents for d in debits)
    created = (created or datetime.now().astimezone()).replace(microsecond=0)
    ET.register_namespace("", NS)
    doc = ET.Element(f"{{{NS}}}Document")
    root = _sub(doc, "CstmrDrctDbtInitn")

    head = _sub(root, "GrpHdr")
    _sub(head, "MsgId", sepa_id(message_id))
    _sub(head, "CreDtTm", created.isoformat())
    _sub(head, "NbOfTxs", str(len(debits)))
    _sub(head, "CtrlSum", _amount(total))
    _sub(_sub(head, "InitgPty"), "Nm", sepa_text(creditor.name, 70))

    info = _sub(root, "PmtInf")
    _sub(info, "PmtInfId", sepa_id(f"{message_id}-{sequence_type}"))
    _sub(info, "PmtMtd", "DD")
    _sub(info, "BtchBookg", "true")
    _sub(info, "NbOfTxs", str(len(debits)))
    _sub(info, "CtrlSum", _amount(total))
    kind = _sub(info, "PmtTpInf")
    _sub(_sub(kind, "SvcLvl"), "Cd", "SEPA")
    _sub(_sub(kind, "LclInstrm"), "Cd", "CORE")
    _sub(kind, "SeqTp", sequence_type)
    _sub(info, "ReqdColltnDt", collection_date.isoformat())
    _sub(_sub(info, "Cdtr"), "Nm", sepa_text(creditor.name, 70))
    _sub(_sub(_sub(info, "CdtrAcct"), "Id"), "IBAN", creditor.iban)
    _agent(info, "CdtrAgt", creditor.bic)
    _sub(info, "ChrgBr", "SLEV")
    other = _sub(_sub(_sub(_sub(info, "CdtrSchmeId"), "Id"), "PrvtId"), "Othr")
    _sub(other, "Id", sepa_id(creditor.creditor_id))
    _sub(_sub(other, "SchmeNm"), "Prtry", "SEPA")

    for d in debits:
        tx = _sub(info, "DrctDbtTxInf")
        _sub(_sub(tx, "PmtId"), "EndToEndId", sepa_id(d.end_to_end_id))
        _sub(tx, "InstdAmt", _amount(d.amount_cents), Ccy="EUR")
        mandate = _sub(_sub(tx, "DrctDbtTx"), "MndtRltdInf")
        _sub(mandate, "MndtId", sepa_id(d.mandate_id))
        _sub(mandate, "DtOfSgntr", d.mandate_signed_on.isoformat())
        if d.amendment:
            _amendment(mandate, d.amendment)
        _agent(tx, "DbtrAgt", d.debtor_bic)
        debtor = _sub(tx, "Dbtr")
        _sub(debtor, "Nm", sepa_text(d.debtor_name, 70))
        if d.debtor_country and d.debtor_town:
            address = _sub(debtor, "PstlAdr")
            if d.debtor_street:
                _sub(address, "StrtNm", sepa_text(d.debtor_street, 70))
            if d.debtor_postcode:
                _sub(address, "PstCd", sepa_text(d.debtor_postcode, 16))
            _sub(address, "TwnNm", sepa_text(d.debtor_town, 35))
            _sub(address, "Ctry", d.debtor_country)
        _sub(_sub(_sub(tx, "DbtrAcct"), "Id"), "IBAN", d.debtor_iban)
        _sub(_sub(tx, "RmtInf"), "Ustrd", sepa_text(d.remittance, 140))

    ET.indent(doc)
    return ET.tostring(doc, encoding="UTF-8", xml_declaration=True)


_CREDITOR_ID = re.compile(r"^[A-Z]{2}[0-9]{2}[A-Z0-9]{3}[A-Z0-9]{1,28}$")


def same_creditor(a: str, b: str) -> bool:
    """Two creditor identifiers name the same creditor: the business code (positions 5 to 7, "ZZZ") is the creditor's
    own and no part of what identifies a mandate."""
    x, y = sepa_id(a).upper(), sepa_id(b).upper()
    return x[:4] + x[7:] == y[:4] + y[7:]


def creditor_id_problem(creditor_id: str) -> str | None:
    """None if the creditor identifier (Gläubiger-ID) is well formed and its check digits fit, else a code."""
    cid = re.sub(r"\s+", "", creditor_id).upper()
    if not _CREDITOR_ID.match(cid):
        return "format"
    # ISO 7064 MOD 97-10 over the national part (without the business code at 5–7) + country + "00"
    national = cid[7:] + cid[:2] + "00"
    digits = "".join(str(int(c, 36)) for c in national)
    return None if 98 - int(digits) % 97 == int(cid[2:4]) else "checksum"


# Countries of the EEA: debits to IBANs from other SEPA countries (CH, GB, MC, SM, AD, VA …) need the debtor's
# address and the BIC (EPC rulebook since November 2023).
EEA = frozenset("AT BE BG CY CZ DE DK EE ES FI FR GR HR HU IE IS IT LI LT LU LV MT NL NO PL PT RO SE SI SK".split())


def outside_eea(debtor_iban: str) -> bool:
    return debtor_iban[:2].upper() not in EEA


def _easter(year: int) -> date:
    """Easter Sunday (Gregorian, anonymous algorithm)."""
    a, b, c = year % 19, year // 100, year % 100
    d, e = b // 4, b % 4
    g = (8 * b + 13) // 25
    h = (19 * a + b - d - g + 15) % 30
    i, k = c // 4, c % 4
    l_ = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * l_) // 451
    n = h + l_ - 7 * m + 114
    return date(year, n // 31, n % 31 + 1)


def target_day(day: date) -> bool:
    """True on a TARGET2 business day: not Saturday or Sunday, 1 January, Good Friday, Easter Monday, 1 May,
    25 or 26 December. Banks collect direct debits only on these days."""
    if day.weekday() >= 5 or (day.month, day.day) in {(1, 1), (5, 1), (12, 25), (12, 26)}:
        return False
    easter = _easter(day.year)
    return day not in {easter - timedelta(days=2), easter + timedelta(days=1)}


def add_target_days(day: date, days: int) -> date:
    """The day that is `days` TARGET business days after `day`."""
    while days > 0:
        day += timedelta(days=1)
        if target_day(day):
            days -= 1
    return day


def earliest_collection(today: date, lead_days: int = 2) -> date:
    """The first collection date a file made today can have: the bank needs it one TARGET day before the collection
    (CORE); one more day leaves room to upload and sign it."""
    return add_target_days(today, lead_days)
