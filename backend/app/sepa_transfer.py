"""SEPA credit transfer file (ISO 20022 pain.001.001.09, the version of the Deutsche Kreditwirtschaft's DFÜ annex 3
since version 3.7 and still in 3.9 of 05.10.2025) for the upload to online banking: the club pays out (coach
payments). Pure functions: data in, XML bytes out. Texts and identifiers as in `sepa.py` (basic Latin character set,
maximum lengths)."""

from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from xml.etree import ElementTree as ET

from .sepa import outside_eea, sepa_id, sepa_text

NS = "urn:iso:std:iso:20022:tech:xsd:pain.001.001.09"


@dataclass(frozen=True)
class Address:
    """A structured postal address; needed (town and country at least) when a payee's IBAN is outside the EEA."""

    country: str = ""
    town: str = ""
    street: str = ""
    postcode: str = ""


@dataclass(frozen=True)
class Payer:
    name: str
    iban: str
    bic: str  # "" when unknown: NOTPROVIDED (allowed within SEPA)
    address: Address = Address()


@dataclass(frozen=True)
class Transfer:
    end_to_end_id: str
    amount_cents: int
    name: str
    iban: str
    bic: str
    remittance: str
    address: Address = Address()


def _sub(parent: ET.Element, tag: str, text: str | None = None, **attrs: str) -> ET.Element:
    el = ET.SubElement(parent, tag, attrs)
    if text is not None:
        el.text = text
    return el


def _amount(cents: int) -> str:
    return str((Decimal(cents) / 100).quantize(Decimal("0.01")))


def _address(parent: ET.Element, a: Address) -> None:
    if not (a.country and a.town):
        return
    el = _sub(parent, "PstlAdr")
    if a.street:
        _sub(el, "StrtNm", sepa_text(a.street, 70))
    if a.postcode:
        _sub(el, "PstCd", sepa_text(a.postcode, 16))
    _sub(el, "TwnNm", sepa_text(a.town, 35))
    _sub(el, "Ctry", a.country.upper())


def needs_address(iban: str) -> bool:
    """A transfer to an account outside the EEA (CH, GB, …) needs the payer's address (EPC SCT rulebook)."""
    return outside_eea(iban)


def pain001(message_id: str, payer: Payer, execution: date, transfers: list[Transfer],
            created: datetime | None = None) -> bytes:
    """The pain.001.001.09 document: one payment of the payer's account on `execution`, one transaction each."""
    if not transfers:
        raise ValueError("no transfers")
    if any(t.amount_cents <= 0 for t in transfers):
        raise ValueError("every transfer needs a positive amount")
    total = sum(t.amount_cents for t in transfers)
    created = (created or datetime.now().astimezone()).replace(microsecond=0)
    ET.register_namespace("", NS)
    doc = ET.Element(f"{{{NS}}}Document")
    root = _sub(doc, "CstmrCdtTrfInitn")

    head = _sub(root, "GrpHdr")
    _sub(head, "MsgId", sepa_id(message_id))
    _sub(head, "CreDtTm", created.isoformat())
    _sub(head, "NbOfTxs", str(len(transfers)))
    _sub(head, "CtrlSum", _amount(total))
    _sub(_sub(head, "InitgPty"), "Nm", sepa_text(payer.name, 70))

    info = _sub(root, "PmtInf")
    _sub(info, "PmtInfId", sepa_id(f"{message_id}-1"))
    _sub(info, "PmtMtd", "TRF")
    _sub(info, "BtchBookg", "true")
    _sub(info, "NbOfTxs", str(len(transfers)))
    _sub(info, "CtrlSum", _amount(total))
    _sub(_sub(_sub(info, "PmtTpInf"), "SvcLvl"), "Cd", "SEPA")
    _sub(_sub(info, "ReqdExctnDt"), "Dt", execution.isoformat())
    debtor = _sub(info, "Dbtr")
    _sub(debtor, "Nm", sepa_text(payer.name, 70))
    if any(needs_address(t.iban) for t in transfers):
        _address(debtor, payer.address)
    _sub(_sub(_sub(info, "DbtrAcct"), "Id"), "IBAN", payer.iban)
    inst = _sub(_sub(info, "DbtrAgt"), "FinInstnId")
    if payer.bic:
        _sub(inst, "BICFI", payer.bic)
    else:
        _sub(_sub(inst, "Othr"), "Id", "NOTPROVIDED")
    _sub(info, "ChrgBr", "SLEV")

    for t in transfers:
        tx = _sub(info, "CdtTrfTxInf")
        _sub(_sub(tx, "PmtId"), "EndToEndId", sepa_id(t.end_to_end_id))
        _sub(_sub(tx, "Amt"), "InstdAmt", _amount(t.amount_cents), Ccy="EUR")
        if t.bic:
            _sub(_sub(_sub(tx, "CdtrAgt"), "FinInstnId"), "BICFI", t.bic)
        creditor = _sub(tx, "Cdtr")
        _sub(creditor, "Nm", sepa_text(t.name, 70))
        _address(creditor, t.address)
        _sub(_sub(_sub(tx, "CdtrAcct"), "Id"), "IBAN", t.iban)
        _sub(_sub(tx, "RmtInf"), "Ustrd", sepa_text(t.remittance, 140))

    ET.indent(doc)
    return ET.tostring(doc, encoding="UTF-8", xml_declaration=True)
