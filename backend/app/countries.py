"""Names of countries for the last line of a postal address abroad: the neighbours and frequent ones, in English and
German; any other country shows its two letters."""

NAMES: dict[str, tuple[str, str]] = {
    "AT": ("AUSTRIA", "ÖSTERREICH"), "BE": ("BELGIUM", "BELGIEN"), "CH": ("SWITZERLAND", "SCHWEIZ"),
    "CZ": ("CZECHIA", "TSCHECHIEN"), "DE": ("GERMANY", "DEUTSCHLAND"), "DK": ("DENMARK", "DÄNEMARK"),
    "ES": ("SPAIN", "SPANIEN"), "FR": ("FRANCE", "FRANKREICH"), "GB": ("UNITED KINGDOM", "VEREINIGTES KÖNIGREICH"),
    "IT": ("ITALY", "ITALIEN"), "LI": ("LIECHTENSTEIN", "LIECHTENSTEIN"), "LU": ("LUXEMBOURG", "LUXEMBURG"),
    "NL": ("NETHERLANDS", "NIEDERLANDE"), "PL": ("POLAND", "POLEN"), "SE": ("SWEDEN", "SCHWEDEN"),
    "US": ("USA", "USA"),
}


def shown(code: str, lang: str) -> str:
    names = NAMES.get(code.upper())
    return names[1 if lang == "de" else 0] if names else code.upper()
