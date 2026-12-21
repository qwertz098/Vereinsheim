"""MT940 (SWIFT customer statement) as a fallback for banks that do not deliver CAMT: the booking lines (:61:) with
their purpose (:86:, the German structure with ?20–?29 subfields and SEPA keys EREF+, MREF+, SVWZ+). Pure functions;
the result is the same `Statement` as CAMT's."""

import hashlib
import re
from datetime import date
from decimal import Decimal, InvalidOperation

from .. import money
from .camt import MAX_ENTRIES, BankEntry, Statement, StatementError

_TAG = re.compile(r"^:(\d\d[A-Z]?):", re.MULTILINE)
_61 = re.compile(r"^(\d{6})(\d{4})?(R?[CD])([A-Z])?(\d+,\d{0,2})([A-Z]\w{3})?([^/\n]*)(?://([^\n]*))?")
_SEPA_KEYS = ("EREF", "KREF", "MREF", "CRED", "DEBT", "SVWZ", "ABWA", "ABWE", "COAM", "OAMT")
_REASON = re.compile(r"\b(AC0[146]|AC13|AG0[12]|AM0[45]|BE05|CNOR|DNOR|FF01|MD0[1267]|MS0[23]|RC01|RR0[1-4]|SL01)\b")
RETURN_CODES = {"108", "109", "159"}  # German business transaction codes of returned debits


def _decode(data: bytes) -> str:
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError:
        return data.decode("cp1252", errors="replace")


def _day(text: str) -> date:
    year = 2000 + int(text[:2]) if int(text[:2]) < 80 else 1900 + int(text[:2])
    try:
        return date(year, int(text[2:4]), int(text[4:6]))
    except ValueError as exc:
        raise StatementError("statement_bad_mt940", text) from exc


def _fields(text: str) -> list[tuple[str, str]]:
    marks = list(_TAG.finditer(text))
    return [(m.group(1), text[m.end():marks[i + 1].start() if i + 1 < len(marks) else len(text)].strip())
            for i, m in enumerate(marks)]


def _purpose(text: str) -> tuple[str, dict[str, str], str]:
    """(business transaction code, SEPA keys, name) of a :86: field."""
    flat = text.replace("\r", "").replace("\n", "")
    code = flat[:3] if flat[:3].isdigit() else ""
    parts = dict((m.group(1), m.group(2)) for m in re.finditer(r"\?(\d\d)([^?]*)", flat))
    remit = "".join(parts.get(f"{n:02d}", "") for n in [*range(20, 30), *range(60, 64)])
    name = " ".join(x for x in (parts.get("32", ""), parts.get("33", "")) if x)
    keys: dict[str, str] = {}
    pattern = re.compile(r"(" + "|".join(_SEPA_KEYS) + r")\+")
    marks = list(pattern.finditer(remit))
    if marks:
        for i, m in enumerate(marks):
            end = marks[i + 1].start() if i + 1 < len(marks) else len(remit)
            keys[m.group(1)] = remit[m.end():end].strip()
    else:
        keys["SVWZ"] = remit.strip() if remit else flat[3:].strip() if code else flat.strip()
    return code, keys, name


def read(data: bytes, tz: str = "Europe/Berlin") -> Statement:
    del tz  # MT940 days carry no time
    text = _decode(data)
    fields = _fields(text)
    if not any(tag == "61" for tag, _ in fields):
        raise StatementError("statement_unknown")
    out = Statement(format="mt940", account="", currency="")
    pending: BankEntry | None = None
    index = 0
    for tag, value in fields:
        if tag == "25":
            out.account = out.account or value.replace(" ", "")
        elif tag in ("60F", "60M") and len(value) >= 10:
            out.currency = out.currency or value[7:10]
        elif tag == "61":
            found = _61.match(value.replace("\r", ""))
            if found is None:
                raise StatementError("statement_bad_mt940", value[:40])
            day_text, _book, sign, _funds, amount_text, _kind, customer, bank = found.groups()
            currency = out.currency if money.valid(out.currency) else "EUR"
            whole, _, cents = amount_text.partition(",")
            if len(whole) > 15 or len(cents) > money.minor_units(currency):
                raise StatementError("statement_bad_amount", f"{amount_text} {currency}")
            try:
                amount = money.from_decimal(Decimal(f"{whole}.{cents or 0}"), currency)
            except InvalidOperation as exc:
                raise StatementError("statement_bad_mt940", value[:40]) from exc
            credit = sign in ("C", "RD")  # RD: reversal of a debit is money in
            index += 1
            if index > MAX_ENTRIES:
                raise StatementError("statement_too_many", MAX_ENTRIES)
            bank_ref = (bank or "").strip()
            if bank_ref.upper() in ("NONREF", "NOTPROVIDED"):
                bank_ref = ""
            pending = BankEntry(ref=bank_ref, booked_on=_day(day_text),
                                amount_minor=amount, currency=currency, credit=credit, returned=sign == "RC",
                                end_to_end_id="" if customer.strip().upper() == "NONREF" else customer.strip())
            out.entries.append(pending)
        elif tag == "86" and pending is not None:
            code, keys, name = _purpose(value)
            if not pending.ref:  # no bank reference: made from the booking's content only, so the same booking
                # read again (or twice on one day, which the treasurer then sees as "twice") has the same reference
                blob = "|".join([out.account, pending.booked_on.isoformat(), str(pending.amount_minor),
                                 "C" if pending.credit else "D", " ".join(value.split())])
                pending.ref = "H" + hashlib.sha256(blob.encode()).hexdigest()[:24]
            pending.counterparty = name[:140]
            pending.remittance = keys.get("SVWZ", "")[:500]
            if keys.get("EREF") and keys["EREF"].upper() != "NOTPROVIDED":
                pending.end_to_end_id = keys["EREF"]
            pending.mandate_ref = keys.get("MREF", "")
            if code in RETURN_CODES and not pending.credit:
                pending.returned = True
            if pending.returned and (reason := _REASON.search(value.replace("\n", ""))):
                pending.reason = reason.group(1)
            pending = None
    for e in out.entries:
        if not e.ref:  # a booking without purpose line
            blob = "|".join([out.account, e.booked_on.isoformat(), str(e.amount_minor), "C" if e.credit else "D"])
            e.ref = "H" + hashlib.sha256(blob.encode()).hexdigest()[:24]
        if out.account:
            e.ref = f"{out.account}:{e.ref}"
    return out
