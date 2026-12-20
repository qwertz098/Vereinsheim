"""Phone numbers in international form, for WhatsApp (wa.me links and the Cloud API want the digits of E.164, no
plus). Pure functions, tested without a database.

- Only the ASCII digits 0-9 count; spaces, brackets and dashes are dropped. Digits of another script make the
  number unusable (dropping them would leave another number).
- "+49 …" and "0049 …" are international. After the calling code a trunk zero is dropped ("+49 (0)170 …",
  "+49 0170 …", "0049 (0)170 …"), except in countries whose numbers keep it (Italy).
- A number written nationally ("0170 1234567") gets the calling code of the person's country (the member's country;
  contacts take their member's). A number without + or 00 that starts with that country's calling code and is long
  enough for an international one ("49 170 1234567", "43 664 …" for AT) is taken as international.
- A national number of a country not in CALLING_CODES cannot be completed and counts as unusable; written with + it
  always works. Lengths outside what numbers have (national part 7 to 13 digits, at most 15 in all) are unusable.
"""

import re

# Calling codes of the countries members of a German club most often live in; another country is one more line.
CALLING_CODES: dict[str, str] = {
    "DE": "49", "AT": "43", "CH": "41", "LI": "423", "LU": "352", "NL": "31", "BE": "32", "FR": "33", "DK": "45",
    "PL": "48", "CZ": "420", "IT": "39", "ES": "34", "PT": "351", "GB": "44", "IE": "353", "SE": "46", "NO": "47",
    "FI": "358", "HU": "36", "SK": "421", "SI": "386", "HR": "385", "RO": "40", "BG": "359", "GR": "30", "TR": "90",
    "UA": "380", "RU": "7", "US": "1", "CA": "1",
}
# Countries whose national numbers keep their leading 0 after the calling code.
KEEP_ZERO = {"IT"}
_KEEP_ZERO_CODES = {CALLING_CODES[c] for c in KEEP_ZERO}
_CODES = sorted(set(CALLING_CODES.values()), key=len, reverse=True)
_NON_DIGIT = re.compile(r"[^0-9]")
MIN_NATIONAL, MAX_NATIONAL, MAX_TOTAL = 7, 13, 15


def _split(full: str) -> tuple[str, str] | None:
    """(calling code, rest) for a known calling code at the start of `full`."""
    for code in _CODES:
        if full.startswith(code):
            return code, full[len(code):]
    return None


def _finish(full: str) -> str | None:
    """Drop a trunk zero after a known calling code; None for implausible lengths."""
    parts = _split(full)
    if parts is not None:
        code, rest = parts
        if code not in _KEEP_ZERO_CODES:
            rest = rest.lstrip("0")
        if not MIN_NATIONAL <= len(rest) <= MAX_NATIONAL:
            return None
        full = code + rest
    if full.startswith("0") or not 8 <= len(full) <= MAX_TOTAL:
        return None
    return full


def international(raw: str, country: str = "DE") -> str | None:
    """The digits of the number in international form ("491701234567"), or None if it cannot be made one."""
    text = (raw or "").strip()
    if not text:
        return None
    if any(c.isdigit() and not c.isascii() for c in text):
        return None  # digits of another script: not read, and dropping them would make another number
    plus = text.startswith("+")
    digits = _NON_DIGIT.sub("", text)
    if not digits:
        return None
    if plus:
        return _finish(digits)
    if digits.startswith("00"):
        return _finish(digits[2:])
    land = (country or "DE").upper()
    code = CALLING_CODES.get(land)
    if code is None:
        return None
    if not digits.startswith("0") and digits.startswith(code) and len(digits) - len(code) >= 9:
        return _finish(digits)  # "49 170 1234567": the calling code without + or 00
    national = digits if land in KEEP_ZERO else digits.lstrip("0")
    if not MIN_NATIONAL <= len(national) <= MAX_NATIONAL:
        return None
    return _finish(code + national)


def is_mobile(digits: str) -> bool:
    """False only for numbers known not to be mobile: German landlines (mobile numbers start 015, 016, 017).
    Elsewhere every number counts as possibly mobile."""
    if digits.startswith("49"):
        return digits[2:4] in {"15", "16", "17"}
    return True
