"""IBAN and BIC: normalise, check (length per country, ISO 13616 check digits) and mask for lists."""

import re

# Length of the IBAN per SEPA country (EPC list of SEPA countries; the SEPA direct debit only reaches these).
SEPA_LENGTHS = {
    "AD": 24, "AT": 20, "BE": 16, "BG": 22, "CH": 21, "CY": 28, "CZ": 24, "DE": 22, "DK": 18, "EE": 20, "ES": 24,
    "FI": 18, "FR": 27, "GB": 22, "GI": 23, "GR": 27, "HR": 21, "HU": 28, "IE": 22, "IS": 26, "IT": 27, "LI": 21,
    "LT": 20, "LU": 20, "LV": 21, "MC": 27, "MT": 31, "NL": 18, "NO": 15, "PL": 28, "PT": 25, "RO": 24, "SE": 24,
    "SI": 19, "SK": 24, "SM": 27, "VA": 22,
}
_BIC = re.compile(r"^[A-Z]{4}[A-Z]{2}[A-Z0-9]{2}([A-Z0-9]{3})?$")


def normalise(iban: str) -> str:
    return re.sub(r"[\s-]+", "", iban or "").upper()


def problem(iban: str, sepa_only: bool = True) -> str | None:
    """None if the (normalised) IBAN is valid, else a short machine code. `sepa_only`: only countries the SEPA direct
    debit reaches (with their exact length); else any country (15 to 34 characters, a SEPA country's exact length),
    for clubs that do not collect by direct debit."""
    if not re.fullmatch(r"[A-Z]{2}[0-9]{2}[A-Z0-9]+", iban):
        return "format"
    expected = SEPA_LENGTHS.get(iban[:2])
    if expected is None and sepa_only:
        return "country"
    if (expected is not None and len(iban) != expected) or not 15 <= len(iban) <= 34:
        return "length"
    rearranged = iban[4:] + iban[:4]
    if int("".join(str(int(c, 36)) for c in rearranged)) % 97 != 1:
        return "checksum"
    return None


def grouped(iban: str) -> str:
    """DE89 3704 0044 0532 0130 00"""
    return " ".join(iban[i:i + 4] for i in range(0, len(iban), 4))


def masked(iban: str) -> str:
    """Country, check digits and the last four characters: DE89 •••• 3000. Enough to recognise an account."""
    return f"{iban[:4]} •••• {iban[-4:]}" if len(iban) > 8 else ""


def normalise_bic(bic: str) -> str:
    return re.sub(r"\s+", "", bic or "").upper()


def bic_ok(bic: str) -> bool:
    return bool(_BIC.match(bic))


# Where the bank's national identifier sits in the IBAN (start, end), for the countries whose layout is fixed and common
# among club members; elsewhere the bank is taken as unknown (SWIFT IBAN registry).
_BANK_CODE = {"DE": (4, 12), "AT": (4, 9), "CH": (4, 9), "LI": (4, 9), "NL": (4, 8), "BE": (4, 7), "LU": (4, 7),
              "FR": (4, 9), "ES": (4, 8), "IT": (5, 10)}


def same_bank(old: str, new: str) -> bool:
    """True if both (normalised) IBANs belong to the same bank as far as the IBAN shows (same country and national
    bank code); False when it differs or cannot be told."""
    where = _BANK_CODE.get(old[:2])
    if where is None or old[:2] != new[:2]:
        return False
    start, end = where
    return len(old) >= end and old[start:end] == new[start:end]
