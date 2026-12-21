"""Amounts in German words, as the official receipts ask ("Betrag der Zuwendung – in Buchstaben –"). Pure functions.

Numbers are written as one word below a million ("eintausendzweihundertfünfzig"), millions as separate words
("eine Million zweihunderttausend"), as the Duden recommends; cents follow as "und fünfzig Cent"."""

_ONES = ["null", "eins", "zwei", "drei", "vier", "fünf", "sechs", "sieben", "acht", "neun", "zehn", "elf", "zwölf",
         "dreizehn", "vierzehn", "fünfzehn", "sechzehn", "siebzehn", "achtzehn", "neunzehn"]
_TENS = ["", "", "zwanzig", "dreißig", "vierzig", "fünfzig", "sechzig", "siebzig", "achtzig", "neunzig"]


def _below_hundred(n: int) -> str:
    if n < 20:
        return _ONES[n]
    tens, ones = divmod(n, 10)
    if ones == 0:
        return _TENS[tens]
    return ("ein" if ones == 1 else _ONES[ones]) + "und" + _TENS[tens]


def _below_thousand(n: int) -> str:
    hundreds, rest = divmod(n, 100)
    head = ("ein" if hundreds == 1 else _ONES[hundreds]) + "hundert" if hundreds else ""
    if rest == 0:
        return head
    return head + _below_hundred(rest)


def _below_million(n: int) -> str:
    thousands, rest = divmod(n, 1000)
    head = ("ein" if thousands == 1 else _below_thousand(thousands)) + "tausend" if thousands else ""
    if rest == 0:
        return head
    return head + _below_thousand(rest)


def number(n: int) -> str:
    """0 to 999 999 999 999 in German words."""
    if n < 0 or n >= 10**12:
        raise ValueError("number out of range")
    if n == 0:
        return "null"
    parts: list[str] = []
    billions, n = divmod(n, 10**9)
    millions, n = divmod(n, 10**6)
    if billions:
        parts.append("eine Milliarde" if billions == 1 else f"{_below_thousand(billions)} Milliarden")
    if millions:
        parts.append("eine Million" if millions == 1 else f"{_below_thousand(millions)} Millionen")
    if n:
        parts.append(_below_million(n))
    return " ".join(parts)


def euros(cents: int) -> str:
    """An amount in euro cents in words: "einhundertfünfzig Euro", "zwölf Euro und fünfzig Cent", "ein Euro"."""
    whole, rest = divmod(cents, 100)
    words = "ein" if whole == 1 else number(whole)
    text = f"{words} Euro"
    if rest:
        text += f" und {'ein' if rest == 1 else number(rest)} Cent"
    return text
