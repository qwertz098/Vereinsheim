"""Money: the club's currency (one per club) and amounts as text. Pure functions, no database.

Amounts are integers in the currency's minor unit everywhere (database, API, files): cents for EUR, CHF, GBP, USD;
yen for JPY (no minor unit); fils for KWD (three digits). The number of digits comes from ISO 4217 (the table below
lists the active codes; those with other than two digits are in `MINOR_UNITS`). Funds codes (CHE, CHW, USN, …) and
precious metals are left out: no club charges its fees in them.

The web app formats with `Intl.NumberFormat` and the digits the server gives (`minor_units`); texts made on the server
(PDFs, e-mails) use `format_amount`, which follows the same conventions for English and German: "€12.50",
"CHF 12.50", "12,50 €", "12,50 CHF".
"""

from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

# Active ISO 4217 currency codes (list one, as of 2025: XCG replaced ANG, ZWG replaced ZWL, SLE replaced SLL).
CODES = frozenset("""
AED AFN ALL AMD AOA ARS AUD AWG AZN BAM BBD BDT BGN BHD BIF BMD BND BOB BRL BSD BTN BWP BYN BZD CAD CDF CHF CLP
CNY COP CRC CUP CVE CZK DJF DKK DOP DZD EGP ERN ETB EUR FJD FKP GBP GEL GHS GIP GMD GNF GTQ GYD HKD HNL HTG HUF IDR
ILS INR IQD IRR ISK JMD JOD JPY KES KGS KHR KMF KPW KRW KWD KYD KZT LAK LBP LKR LRD LSL LYD MAD MDL MGA MKD MMK MNT
MOP MRU MUR MVR MWK MXN MYR MZN NAD NGN NIO NOK NPR NZD OMR PAB PEN PGK PHP PKR PLN PYG QAR RON RSD RUB RWF SAR SBD
SCR SDG SEK SGD SHP SLE SOS SRD SSP STN SVC SYP SZL THB TJS TMT TND TOP TRY TTD TWD TZS UAH UGX USD UYU UZS VED VES
VND VUV WST XAF XCD XCG XOF XPF YER ZAR ZMW ZWG
""".split())

# Digits after the decimal point where they are not two (ISO 4217 "minor unit").
MINOR_UNITS: dict[str, int] = {
    "BHD": 3, "BIF": 0, "CLP": 0, "DJF": 0, "GNF": 0, "IQD": 3, "ISK": 0, "JOD": 3, "JPY": 0, "KMF": 0, "KRW": 0,
    "KWD": 3, "LYD": 3, "OMR": 3, "PYG": 0, "RWF": 0, "TND": 3, "UGX": 0, "VND": 0, "VUV": 0, "XAF": 0, "XOF": 0,
    "XPF": 0,
}

# Signs shown instead of the code (as Intl.NumberFormat does in English and German); every other currency shows its
# code.
SYMBOLS = {"EUR": "€", "USD": "$", "GBP": "£", "JPY": "¥"}

# The currencies offered first in the settings (Kristian: "dollar, pfund und CHF"); any other code can be typed.
COMMON = ("EUR", "CHF", "GBP", "USD")

DEFAULT = "EUR"
NBSP = "\u00a0"


def valid(code: str) -> bool:
    return code in CODES


def minor_units(code: str) -> int:
    return MINOR_UNITS.get(code, 2)


def is_sepa_currency(code: str) -> bool:
    """SEPA direct debit exists only in euros."""
    return code == "EUR"


def to_decimal(minor: int, code: str) -> Decimal:
    """12.50 for 1250 EUR; 1250 for 1250 JPY."""
    digits = minor_units(code)
    return (Decimal(minor) / (10 ** digits)).quantize(Decimal(1).scaleb(-digits))


def plain(minor: int, code: str) -> str:
    """The amount as a plain decimal with a point and all digits of the currency, no grouping: "12.50", "1250",
    "1.250" (KWD). For files and payment codes."""
    return f"{to_decimal(minor, code):f}"


def from_decimal(value: Decimal, code: str) -> int:
    """Minor units of an amount in major units, rounded half up to the currency's digits (12.505 EUR -> 1251)."""
    return int((value * (10 ** minor_units(code))).quantize(Decimal(1), rounding=ROUND_HALF_UP))


def parse(text: str, code: str) -> int | None:
    """An amount as people type it ("60", "60.00", "60,00", "1.200,50 €", "1,200.50", "CHF 25") in minor units;
    None if it is no amount or has more digits than the currency."""
    clean = text.strip().replace(NBSP, "").replace(" ", "").replace("'", "")
    for mark in (code, SYMBOLS.get(code, ""), "€"):
        if mark:
            clean = clean.replace(mark, "")
    if not clean or clean.startswith("-"):
        return None
    if "," in clean and "." in clean:  # the later one is the decimal mark
        clean = clean.replace(".", "").replace(",", ".") if clean.rfind(",") > clean.rfind(".") else \
            clean.replace(",", "")
    elif clean.count(",") == 1 and len(clean.split(",")[1]) != 3:
        clean = clean.replace(",", ".")
    elif "," in clean:
        clean = clean.replace(",", "")  # 1,200: grouping
    elif clean.count(".") > 1:
        clean = clean.replace(".", "")
    try:
        value = Decimal(clean)
    except InvalidOperation:
        return None
    if not value.is_finite() or value < 0:
        return None
    exponent = value.as_tuple().exponent
    if isinstance(exponent, int) and -exponent > minor_units(code):
        return None
    return from_decimal(value, code)


def _grouped(number: str, group: str) -> tuple[str, str]:
    whole, _, frac = number.partition(".")
    parts: list[str] = []
    while len(whole) > 3:
        parts.insert(0, whole[-3:])
        whole = whole[:-3]
    parts.insert(0, whole)
    return group.join(parts), frac


def format_amount(minor: int, code: str, lang: str) -> str:
    """The amount for people, in the language: "€1,234.50", "CHF 12.50", "¥1,250" (en); "1.234,50 €",
    "12,50 CHF", "1.250 ¥" (de)."""
    sign = "-" if minor < 0 else ""
    whole, frac = _grouped(plain(abs(minor), code), "." if lang == "de" else ",")
    number = whole + ((("," if lang == "de" else ".") + frac) if frac else "")
    symbol = SYMBOLS.get(code)
    if lang == "de":
        return f"{sign}{number}{NBSP}{symbol or code}"
    if symbol:
        return f"{sign}{symbol}{number}"
    return f"{sign}{code}{NBSP}{number}"


def convert(minor: int, old: str, new: str) -> int:
    """The same number in major units in another currency's minor units (12.50 EUR -> 1250 CHF; 60.00 EUR -> 60 JPY;
    rounded half up where digits are lost). Used when a club corrects its currency before the first final run."""
    shift = minor_units(new) - minor_units(old)
    if shift >= 0:
        return minor * 10 ** shift
    return int((Decimal(minor) / (10 ** -shift)).quantize(Decimal(1), rounding=ROUND_HALF_UP))
