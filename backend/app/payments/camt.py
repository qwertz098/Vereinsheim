"""Bank statements in ISO 20022 XML: camt.053 (statement), camt.054 (debit/credit notification) and camt.052 (account
report), versions 001.02 to 001.13 as banks deliver them; and MT940 as a fallback (`mt940.py`). Pure functions, no
database.

Read with the standard library's expat parser, safely: a document type declaration (and with it every entity, the
"billion laughs" and external entities, XXE) is refused before anything is read, and the size is limited by the
caller. Elements are matched by their local name, so the version's namespace does not matter beyond the check that it
is one of ours.

Each booked entry becomes one `BankEntry` per transaction detail (a batch booking of several transfers is split when
the bank lists them with their amounts), with what is needed to find the claim: the structured reference (RF or QR
reference), the end-to-end id of our own debits, the remittance text, the counterparty's name, and for returned
debits the reason code and the bank's charges.
"""

import hashlib
import re
import xml.parsers.expat
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from xml.etree.ElementTree import Element, TreeBuilder
from zoneinfo import ZoneInfo

from .. import money

_NAMESPACE = re.compile(r"^urn:iso:std:iso:20022:tech:xsd:camt\.(05[234])\.001\.(\d\d)$")
MIN_VERSION, MAX_VERSION = 2, 13
MAX_ENTRIES = 20_000


class StatementError(Exception):
    """The file cannot be read as a statement; `code` is an i18n message."""

    def __init__(self, code: str, *args: object):
        super().__init__(code, *args)
        self.code = code
        self.args_ = args


@dataclass
class BankEntry:
    ref: str  # unique per account: the bank's reference of the booking (and of the transaction in a batch)
    booked_on: date  # value day (else booking day), in the club's time zone
    amount_minor: int  # positive
    currency: str
    credit: bool  # money in
    returned: bool  # a direct debit (or transfer) that came back
    reason: str = ""  # its reason code
    charges_minor: int = 0
    counterparty: str = ""
    remittance: str = ""
    reference: str = ""  # structured creditor reference
    end_to_end_id: str = ""
    mandate_ref: str = ""
    message_id: str = ""  # of the payment file (a collection booked as one amount)
    batch: int = 1  # transactions in this booking when the bank did not split it
    booked: bool = True  # status BOOK (else pending or information only)


@dataclass
class Statement:
    format: str
    account: str  # IBAN of the statement's account ("" if not given)
    currency: str
    entries: list[BankEntry] = field(default_factory=list)


# --- safe XML --------------------------------------------------------------------------------------------------------

def _refuse(*_args: object) -> None:
    raise StatementError("statement_dtd")


def parse_xml(data: bytes) -> tuple[str, Element]:
    """The root's namespace and the tree with local tag names. Refuses DTDs and entities (XXE, entity expansion)."""
    builder = TreeBuilder()
    namespace = ""
    parser = xml.parsers.expat.ParserCreate(namespace_separator=" ")
    parser.StartDoctypeDeclHandler = _refuse
    parser.EntityDeclHandler = _refuse
    parser.UnparsedEntityDeclHandler = _refuse
    parser.ExternalEntityRefHandler = _refuse  # type: ignore[assignment]
    parser.SetParamEntityParsing(xml.parsers.expat.XML_PARAM_ENTITY_PARSING_NEVER)

    def start(tag: str, attrs: dict[str, str]) -> None:
        nonlocal namespace
        uri, _, local = tag.rpartition(" ")
        if not namespace:
            namespace = uri
        builder.start(local, {k.rpartition(" ")[2]: v for k, v in attrs.items()})

    parser.StartElementHandler = start
    parser.EndElementHandler = lambda tag: builder.end(tag.rpartition(" ")[2])
    parser.CharacterDataHandler = builder.data
    try:
        parser.Parse(data, True)
    except StatementError:
        raise
    except xml.parsers.expat.ExpatError as exc:
        raise StatementError("statement_bad_xml", str(exc)[:120]) from exc
    return namespace, builder.close()


# --- helpers ---------------------------------------------------------------------------------------------------------

def _find(el: Element | None, path: str) -> Element | None:
    if el is None:
        return None
    for part in path.split("/"):
        el = el.find(part)
        if el is None:
            return None
    return el


def _text(el: Element | None, path: str) -> str:
    found = _find(el, path) if path else el
    return " ".join((found.text or "").split()) if found is not None else ""


def _first(el: Element | None, *paths: str) -> str:
    for p in paths:
        value = _text(el, p)
        if value:
            return value
    return ""


def _amount(el: Element | None) -> tuple[int, str] | None:
    if el is None or not (el.text or "").strip():
        return None
    currency = (el.get("Ccy") or "").upper()
    try:
        value = Decimal(el.text.strip())  # type: ignore[union-attr]
    except InvalidOperation:
        return None
    if not money.valid(currency) or value < 0:
        return None
    return money.from_decimal(value, currency), currency


def _day(el: Element | None, tz: str) -> date | None:
    if el is None:
        return None
    if day := _text(el, "Dt"):
        try:
            return date.fromisoformat(day[:10])
        except ValueError:
            return None
    if stamp := _text(el, "DtTm"):
        try:
            moment = datetime.fromisoformat(stamp.replace("Z", "+00:00"))
        except ValueError:
            return None
        if moment.tzinfo is not None:
            moment = moment.astimezone(ZoneInfo(tz))
        return moment.date()
    return None


def _name(party: Element | None) -> str:
    """A party's name: version 08+ nests it in Pty (Dbtr/Pty/Nm), older ones not (Dbtr/Nm)."""
    return _first(party, "Pty/Nm", "Nm")


def _no_ref(value: str) -> str:
    return "" if value.upper() in ("NOTPROVIDED", "NONREF", "") else value


def _charges(el: Element | None) -> int:
    chrgs = _find(el, "Chrgs")
    if chrgs is None:
        return 0
    total = _amount(_find(chrgs, "TtlChrgsAndTaxAmt"))
    if total is not None:
        return total[0]
    return sum(a[0] for r in chrgs.findall("Rcrd") if (a := _amount(_find(r, "Amt"))) is not None)


# --- reading ---------------------------------------------------------------------------------------------------------

def read(data: bytes, tz: str = "Europe/Berlin") -> Statement:
    """A camt.052/053/054 file (versions 02 to 13) as a statement; MT940 if the text looks like one."""
    head = data.lstrip()[:64]
    if head.startswith(b":20:") or head.startswith(b"{1:") or b"\n:20:" in data[:400]:
        from .mt940 import read as read_mt940

        return read_mt940(data, tz)
    namespace, root = parse_xml(data)
    found = _NAMESPACE.match(namespace)
    if root.tag != "Document" or found is None:
        raise StatementError("statement_unknown")
    kind, version = found.group(1), int(found.group(2))
    if not MIN_VERSION <= version <= MAX_VERSION:
        raise StatementError("statement_version", f"camt.{kind}.001.{version:02d}")
    body = next(iter(root), None)
    reports = [] if body is None else [x for x in body if x.tag in ("Stmt", "Ntfctn", "Rpt")]
    out = Statement(format=f"camt.{kind}.001.{version:02d}", account="", currency="")
    count = 0
    for report in reports:
        account = _first(report, "Acct/Id/IBAN", "Acct/Id/Othr/Id")
        out.account = out.account or account
        out.currency = out.currency or _text(report, "Acct/Ccy")
        for ntry in report.findall("Ntry"):
            for entry in _entries(ntry, account, tz):
                count += 1
                if count > MAX_ENTRIES:
                    raise StatementError("statement_too_many", MAX_ENTRIES)
                out.entries.append(entry)
    return out


def _status(ntry: Element) -> str:
    return _first(ntry, "Sts/Cd", "Sts").upper()


def _entries(ntry: Element, account: str, tz: str) -> list[BankEntry]:
    amount = _amount(_find(ntry, "Amt"))
    if amount is None:
        return []
    credit = _text(ntry, "CdtDbtInd").upper() == "CRDT"
    reversal = _text(ntry, "RvslInd").lower() == "true"
    day = _day(_find(ntry, "ValDt"), tz) or _day(_find(ntry, "BookgDt"), tz)
    if day is None:
        return []
    family = _text(ntry, "BkTxCd/Domn/Fmly/Cd").upper()
    sub = _text(ntry, "BkTxCd/Domn/Fmly/SubFmlyCd").upper()
    entry_ref = _first(ntry, "AcctSvcrRef", "NtryRef")
    details = [tx for d in ntry.findall("NtryDtls") for tx in d.findall("TxDtls")]
    nb = _first(ntry, "NtryDtls/Btch/NbOfTxs")
    booked = _status(ntry) in ("BOOK", "")
    extra = _text(ntry, "AddtlNtryInf")
    tx_amounts = [_tx_amount(tx) for tx in details]
    split = len(details) > 1 and all(a is not None for a in tx_amounts)
    if not split:
        tx = details[0] if len(details) == 1 else None
        batch = int(nb) if nb.isdigit() else (len(details) or 1)
        return [_entry(ntry, tx, entry_ref, amount, credit, reversal, family, sub, day, booked, account, extra,
                       batch, 0)]
    return [_entry(ntry, tx, entry_ref, a, credit, reversal, family, sub, day, booked, account, extra, 1, i + 1)
            for i, (tx, a) in enumerate(zip(details, tx_amounts, strict=True)) if a is not None]


def _tx_amount(tx: Element) -> tuple[int, str] | None:
    return _amount(_find(tx, "Amt")) or _amount(_find(tx, "AmtDtls/TxAmt/Amt"))


def _entry(ntry: Element, tx: Element | None, entry_ref: str, amount: tuple[int, str], credit: bool, reversal: bool,
           family: str, sub: str, day: date, booked: bool, account: str, extra: str, batch: int,
           index: int) -> BankEntry:
    tx_ref = _text(tx, "Refs/AcctSvcrRef") if tx is not None else ""
    e2e = _no_ref(_text(tx, "Refs/EndToEndId")) if tx is not None else ""
    reason = _first(tx, "RtrInf/Rsn/Cd", "RtrInf/Rsn/Prtry") if tx is not None else ""
    returned = bool(reason) or reversal or (not credit and family == "RDDT") or (
        tx is not None and _find(tx, "RtrInf") is not None)
    if returned and not credit and tx is not None:
        original = _amount(_find(tx, "AmtDtls/InstdAmt/Amt"))
        if original is not None and original[1] == amount[1] and original[0] <= amount[0]:
            amount = original  # what we collected; the rest is the bank's charge
    parties = _find(tx, "RltdPties") if tx is not None else None
    if credit or returned:
        who = _name(_find(parties, "Dbtr")) or _name(_find(parties, "UltmtDbtr"))
    else:
        who = _name(_find(parties, "Cdtr")) or _name(_find(parties, "UltmtCdtr"))
    remittance = " ".join(x for x in [
        *((" ".join((u.text or "").split()) for u in tx.findall("RmtInf/Ustrd")) if tx is not None else ()),
        _text(tx, "AddtlTxInf") if tx is not None else "", extra] if x).strip()
    reference = ""
    if tx is not None:
        reference = _first(tx, "RmtInf/Strd/CdtrRefInf/Ref")
    charges = (_charges(tx) if tx is not None else 0) or _charges(ntry)
    ref = tx_ref or (f"{entry_ref}/{index}" if index and entry_ref else entry_ref)
    if not ref:  # no reference from the bank: made from what identifies the booking
        blob = "|".join([day.isoformat(), str(amount[0]), amount[1], str(credit), e2e, reference, remittance, who,
                         str(index)])
        ref = "H" + hashlib.sha256(blob.encode()).hexdigest()[:24]
    message_id = ""
    if tx is not None:
        message_id = _first(tx, "Refs/PmtInfId", "Refs/MsgId")
    return BankEntry(ref=f"{account}:{ref}" if account else ref, booked_on=day, amount_minor=amount[0],
                     currency=amount[1], credit=credit and not reversal, returned=returned, reason=reason.upper(),
                     charges_minor=charges, counterparty=who[:140], remittance=remittance[:500],
                     reference=reference.replace(" ", "").upper(), end_to_end_id=e2e,
                     mandate_ref=_text(tx, "Refs/MndtId") if tx is not None else "",
                     message_id=message_id, batch=batch, booked=booked)
