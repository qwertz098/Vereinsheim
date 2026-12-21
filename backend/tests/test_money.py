"""Currencies and payment codes without a database: minor units, formatting, parsing, conversion, RF and QR
references, the EPC QR code and the Swiss QR-bill payload."""

import io
from decimal import Decimal

import pytest
import zxingcpp
from PIL import Image

from app import money, qrpay

# --- money -----------------------------------------------------------------------------------------------------------


def test_minor_units_follow_iso_4217():
    assert money.minor_units("EUR") == money.minor_units("CHF") == money.minor_units("USD") == 2
    assert money.minor_units("JPY") == money.minor_units("KRW") == money.minor_units("ISK") == 0
    assert money.minor_units("KWD") == money.minor_units("BHD") == money.minor_units("TND") == 3
    assert set(money.MINOR_UNITS) <= money.CODES  # every exception is an active code
    assert money.valid("CHF") and not money.valid("XYZ") and not money.valid("eur") and not money.valid("DEM")
    assert set(money.COMMON) <= money.CODES


@pytest.mark.parametrize(("minor", "code", "lang", "text"), [
    (1250, "EUR", "en", "€12.50"),
    (1250, "EUR", "de", "12,50\u00a0€"),
    (123450, "EUR", "en", "€1,234.50"),
    (123450, "EUR", "de", "1.234,50\u00a0€"),
    (1250, "CHF", "en", "CHF\u00a012.50"),
    (123450, "CHF", "de", "CHF\u00a01'234.50"),  # the Swiss franc the Swiss way in every language
    (-123450, "CHF", "en", "CHF\u00a0-1'234.50"),
    (1250, "GBP", "en", "£12.50"),
    (1250, "USD", "en", "$12.50"),
    (1250, "JPY", "en", "¥1,250"),
    (1250, "JPY", "de", "1.250\u00a0¥"),
    (1250, "KWD", "en", "KWD\u00a01.250"),
    (5, "EUR", "en", "€0.05"),
    (0, "CHF", "de", "CHF\u00a00.00"),
    (1250, "SEK", "de", "12,50\u00a0SEK"),
    (-1250, "EUR", "en", "-€12.50"),
    (100_000_000_00, "USD", "en", "$100,000,000.00"),
])
def test_amounts_as_text(minor, code, lang, text):
    assert money.format_amount(minor, code, lang) == text


def test_plain_amounts_for_files_and_codes():
    assert money.plain(1250, "EUR") == "12.50"
    assert money.plain(5, "CHF") == "0.05"
    assert money.plain(1250, "JPY") == "1250"
    assert money.plain(1250, "KWD") == "1.250"
    assert money.to_decimal(1250, "EUR") == Decimal("12.50")


@pytest.mark.parametrize(("text", "code", "minor"), [
    ("60", "EUR", 6000), ("60.00", "EUR", 6000), ("60,00", "EUR", 6000), ("1.200,50 €", "EUR", 120050),
    ("1,200.50", "USD", 120050), ("CHF 25", "CHF", 2500), ("25.5", "CHF", 2550), ("1'250.00", "CHF", 125000),
    ("1250", "JPY", 1250), ("¥1,250", "JPY", 1250), ("1.250", "KWD", 1250), ("0,05", "EUR", 5),
    # one mark and exactly three digits groups thousands where the currency has fewer decimals (review 1)
    ("1.200", "EUR", 120000), ("12.505", "EUR", 1250500), ("1.234.567", "EUR", 123456700), ("1,200", "CHF", 120000),
    ("CHF 120.–", "CHF", 12000), ("25.", "EUR", 2500), ("1.234,5", "EUR", 123450),
])
def test_amounts_as_typed(text, code, minor):
    assert money.parse(text, code) == minor


@pytest.mark.parametrize(("text", "code"), [
    ("", "EUR"), ("-5", "EUR"), ("12.3456", "EUR"), ("12.5", "JPY"), ("abc", "EUR"), ("NaN", "EUR"),
    ("Infinity", "USD"), ("12.34.5", "EUR"), ("1,2345", "KWD"), ("1.23,45", "EUR"),
    ("1e3", "EUR"), ("0.125", "EUR"),
])
def test_what_is_no_amount(text, code):
    assert money.parse(text, code) is None


def test_rounding_half_up_in_minor_units():
    assert money.from_decimal(Decimal("12.505"), "EUR") == 1251
    assert money.from_decimal(Decimal("12.504"), "EUR") == 1250
    assert money.from_decimal(Decimal("0.5"), "JPY") == 1
    assert money.from_decimal(Decimal("1.0005"), "KWD") == 1001


def test_convert_keeps_the_value_in_major_units():
    assert money.convert(6000, "EUR", "CHF") == 6000  # same digits: unchanged
    assert money.convert(6000, "EUR", "JPY") == 60
    assert money.convert(60, "JPY", "EUR") == 6000
    assert money.convert(1255, "EUR", "JPY") == 13  # 12.55 -> 13 (half up)
    assert money.convert(1250, "EUR", "KWD") == 12500
    assert money.convert(12505, "KWD", "EUR") == 1251


# --- references ------------------------------------------------------------------------------------------------------

def test_rf_creditor_reference():
    assert qrpay.rf_reference("539007547034") == "RF18539007547034"  # the example of ISO 11649
    assert qrpay.rf_valid("RF18 5390 0754 7034") and not qrpay.rf_valid("RF19539007547034")
    assert not qrpay.rf_valid("RF18") and not qrpay.rf_valid("XX18539007547034")
    ref = qrpay.item_reference(42, 4711)
    assert qrpay.rf_valid(ref) and len(ref) <= 25 and ref == qrpay.item_reference(42, 4711)  # always the same
    assert ref != qrpay.item_reference(42, 4712)
    with pytest.raises(ValueError):
        qrpay.rf_reference("A" * 22)
    with pytest.raises(ValueError):
        qrpay.rf_reference("ab-c")


def test_qr_reference_check_digit():
    assert qrpay.qrr_valid("210000000003139471430009017")  # the example of the Swiss Payment Standards
    assert qrpay.qrr_reference("21000000000313947143000901") == "210000000003139471430009017"
    assert not qrpay.qrr_valid("210000000003139471430009018")
    assert not qrpay.qrr_valid("21000000000313947143000901")  # 26 digits
    ref = qrpay.item_reference(42, 4711, qr_iban=True)
    assert len(ref) == 27 and ref.isdigit() and qrpay.qrr_valid(ref)
    for n in range(200):  # every check digit comes out right
        assert qrpay.qrr_valid(qrpay.qrr_reference(str(n * 7919)))
    with pytest.raises(ValueError):
        qrpay.qrr_reference("1" * 27)


def test_qr_iban_detection_and_grouping():
    assert qrpay.is_qr_iban("CH4431999123000889012")
    assert not qrpay.is_qr_iban("CH9300762011623852957")  # an ordinary IBAN
    assert not qrpay.is_qr_iban("DE89370400440532013000")
    assert qrpay.grouped_reference("RF18539007547034") == "RF18 5390 0754 7034"
    assert qrpay.grouped_reference("210000000003139471430009017") == "21 00000 00003 13947 14300 09017"


# --- EPC QR code -----------------------------------------------------------------------------------------------------

def epc(**kw):
    base = {"name": "TSV Beispiel 1890 e.V.", "iban": "DE02120300000000202051", "amount_minor": 6000,
            "bic": "BYLADEM1001", "reference": qrpay.rf_reference("123")}
    return qrpay.epc_payload(qrpay.EpcTransfer(**{**base, **kw}))


def test_epc_payload_lines_in_order():
    lines = epc().split("\n")
    assert lines[:4] == ["BCD", "002", "1", "SCT"]  # service tag, version 002, UTF-8, SEPA credit transfer
    assert lines[4] == "BYLADEM1001" and lines[5] == "TSV Beispiel 1890 e.V." and lines[6] == "DE02120300000000202051"
    assert lines[7] == "EUR60.00" and lines[8] == ""  # no purpose code
    assert lines[9] == qrpay.rf_reference("123") and len(lines) == 10  # trailing empty lines left out
    assert "\r" not in epc()


def test_epc_structured_and_unstructured_exclude_each_other():
    text = epc(reference="", text="Beitrag 2026/1  Mia\nNeu", note="Danke")
    lines = text.split("\n")
    assert lines[9] == "" and lines[10] == "Beitrag 2026/1 Mia Neu" and lines[11] == "Danke"  # one line each
    both = epc(text="also this").split("\n")
    assert both[9].startswith("RF") and len(both) == 10  # the text is left out


def test_epc_limits():
    assert epc(amount_minor=1).split("\n")[7] == "EUR0.01"
    assert epc(amount_minor=999_999_999_99).split("\n")[7] == "EUR999999999.99"
    assert epc(amount_minor=0).split("\n")[7] == ""  # the payer types it
    with pytest.raises(ValueError):
        epc(amount_minor=1_000_000_000_00)
    with pytest.raises(ValueError):
        epc(name="  ")
    with pytest.raises(ValueError):
        epc(iban="not an iban")
    with pytest.raises(ValueError):
        epc(reference="RF00123")  # wrong check digits
    long = epc(name="N" * 100, reference="", text="T" * 200, note="Ü" * 70, bic="")
    fields = long.split("\n")
    assert len(fields[5]) == 70 and len(fields[10]) == 140 and len(long.encode("utf-8")) <= qrpay.EPC_MAX_BYTES
    assert fields[4] == ""  # BIC optional in version 002
    # multi-byte names stay within 331 bytes by shortening what may be shortened
    wide = epc(name="€" * 70, reference="", text="€" * 140, note="€" * 70)
    assert len(wide.encode("utf-8")) <= qrpay.EPC_MAX_BYTES


# --- Swiss QR-bill ---------------------------------------------------------------------------------------------------

CREDITOR = qrpay.SwissAddress("FC Beispiel Zürich", "Musterstrasse 12a", "8000", "Zürich", "CH")
DEBTOR = qrpay.SwissAddress("Mia Muster", "Bahnhofweg 3", "3000", "Bern", "CH")


def bill(**kw):
    base = {"iban": "CH9300762011623852957", "creditor": CREDITOR, "currency": "CHF", "amount_minor": 12050,
            "reference": qrpay.rf_reference("4711"), "message": "Beiträge 2026", "debtor": DEBTOR}
    return qrpay.SwissBill(**{**base, **kw})


def test_swiss_payload_fields_in_order():
    lines = qrpay.swiss_payload(bill()).split("\n")
    assert len(lines) == 31
    assert lines[0:4] == ["SPC", "0200", "1", "CH9300762011623852957"]
    assert lines[4:11] == ["S", "FC Beispiel Zürich", "Musterstrasse", "12a", "8000", "Zürich", "CH"]
    assert lines[11:18] == [""] * 7  # ultimate creditor: reserved, empty
    assert lines[18:20] == ["120.50", "CHF"]
    assert lines[20:27] == ["S", "Mia Muster", "Bahnhofweg", "3", "3000", "Bern", "CH"]
    assert lines[27:29] == ["SCOR", qrpay.rf_reference("4711")]
    assert lines[29:31] == ["Beiträge 2026", "EPD"]


def test_swiss_reference_types():
    qr_iban = "CH4431999123000889012"
    ref = qrpay.item_reference(1, 2, qr_iban=True)
    lines = qrpay.swiss_payload(bill(iban=qr_iban, reference=ref)).split("\n")
    assert lines[27:29] == ["QRR", ref]
    with pytest.raises(ValueError):  # a QR-IBAN needs a QR reference
        qrpay.swiss_payload(bill(iban=qr_iban))
    with pytest.raises(ValueError):  # a wrong check digit
        qrpay.swiss_payload(bill(iban=qr_iban, reference=ref[:-1] + str((int(ref[-1]) + 1) % 10)))
    none = qrpay.swiss_payload(bill(reference="")).split("\n")
    assert none[27:29] == ["NON", ""]
    with pytest.raises(ValueError):
        qrpay.swiss_payload(bill(reference="RF00123"))


def test_swiss_limits_and_character_set():
    with pytest.raises(ValueError):
        qrpay.swiss_payload(bill(iban="DE89370400440532013000"))
    with pytest.raises(ValueError):
        qrpay.swiss_payload(bill(currency="USD"))
    with pytest.raises(ValueError):
        qrpay.swiss_payload(bill(creditor=qrpay.SwissAddress("FC", "Weg 1", "", "Zürich", "CH")))
    open_amount = qrpay.swiss_payload(bill(amount_minor=0)).split("\n")
    assert open_amount[18] == ""
    no_debtor = qrpay.swiss_payload(bill(debtor=qrpay.SwissAddress("", "", "", "", ""))).split("\n")
    assert no_debtor[20:27] == [""] * 7
    odd = qrpay.swiss_payload(bill(message="Tschüss 東京 ☺\tok", creditor=qrpay.SwissAddress(
        "Ελλάς Club", "Weg 1", "8000", "Zürich", "CH"))).split("\n")
    assert odd[29] == "Tschüss Dong Jing ok" or odd[29].startswith("Tschüss ")
    for line in odd:  # only the characters the standard allows
        assert all(0x20 <= ord(ch) <= 0x7E or 0xA0 <= ord(ch) <= 0x17F or ch in "ȘșȚț€" for ch in line)
    long = qrpay.swiss_payload(bill(message="x" * 500, creditor=qrpay.SwissAddress(
        "N" * 100, "S" * 100 + " 1", "P" * 30, "T" * 50, "CH")))
    lines = long.split("\n")
    assert len(lines[5]) == 70 and len(lines[6]) == 70 and len(lines[8]) == 16 and len(lines[9]) == 35
    assert len(lines[29]) == 140 and len(long) <= qrpay.SWISS_MAX_CHARS


def test_street_and_house_number():
    assert qrpay.split_street("Musterstrasse 12a") == ("Musterstrasse", "12a")
    assert qrpay.split_street("Rue du Lac 3-5") == ("Rue du Lac", "3-5")
    assert qrpay.split_street("Postfach") == ("Postfach", "")
    assert qrpay.swiss_amount_text(123456789) == "1 234 567.89"
    assert qrpay.swiss_amount_text(5) == "0.05"


# --- the QR symbol ---------------------------------------------------------------------------------------------------

def _read(png: bytes) -> list[str]:
    return [r.text for r in zxingcpp.read_barcodes(Image.open(io.BytesIO(png)))]


def test_qr_symbols_read_back():
    """What a banking app reads is exactly the payload: EPC and the Swiss QR-bill with its cross (review 9)."""
    payload = epc(name="Verein Größe € Ünïcode", reference="", text="Beitrag 2026/1 Mia")
    modules = qrpay.matrix(payload)
    assert len(modules) == len(modules[0]) and (len(modules) - 17) % 4 == 0  # a QR version's size
    assert _read(qrpay.png(payload)) == [payload]
    swiss = qrpay.swiss_payload(bill(message="Beiträge 2026 – Zürich"))
    assert _read(qrpay.png(swiss, swiss_cross=True)) == [swiss]


def test_swiss_cross_geometry():
    """7 mm of the 46 mm symbol; the arms 6/32 of the cross wide and 20/32 long (Style Guide; review 3)."""
    payload = qrpay.swiss_payload(bill())
    n = len(qrpay.matrix(payload))
    scale, border = 20, 4
    image = Image.open(io.BytesIO(qrpay.png(payload, scale=scale, border=border, swiss_cross=True))).convert("L")
    size = image.width
    symbol = n * scale
    side = round(symbol * 7 / 46)
    c = size // 2
    px = image.getpixel
    assert px((c, c)) == 255  # the middle of the white cross
    assert px((c + round(side * 9 / 32), c)) == 255  # inside the horizontal arm (10/32 from the middle)
    assert px((c + round(side * 12 / 32), c)) == 0  # past its end: the black square
    assert px((c + round(side * 4 / 32), c + round(side * 4 / 32))) == 0  # beside the arms (half width 3/32)
    assert px((c + round(side * 2 / 32), c + round(side * 6 / 32))) == 255  # inside the vertical arm
    assert px((c + round(side * 15 / 32), c + round(side * 15 / 32))) == 0  # the square's corner
    assert px((c + side // 2 + 2, c)) == 255  # the white border around the square


def test_swiss_printed_equals_the_payload():
    """The bill prints what the code holds: transliterated, cut and split as in the payload (review 4)."""
    long_name = "Ελλάς Fußballclub " + "N" * 80
    payload = qrpay.swiss_payload(bill(creditor=qrpay.SwissAddress(long_name, "Rue du Lac 3-5", "8000", "Zürich", "CH"),
                                       debtor=qrpay.SwissAddress("Mia Muster", "Hauptstr. 1", "79539", "Lörrach", "DE"),
                                       message="Tschüss 東京"))
    printed = qrpay.swiss_printed(payload)
    lines = payload.split("\n")
    assert printed.account[0] == "CH93 0076 2011 6238 5295 7"
    assert printed.account[1] == lines[5] and len(printed.account[1]) == 70 and "Ellas" in printed.account[1]
    assert printed.account[2] == "Rue du Lac 3-5" and printed.account[3] == "8000 Zürich"  # no CH- before Swiss
    assert printed.debtor == ["Mia Muster", "Hauptstr. 1", "DE-79539 Lörrach"]  # the country before others
    assert printed.additional == lines[29] and "東" not in printed.additional
    assert printed.amount == "120.50" and printed.currency == "CHF"
    assert printed.reference == qrpay.grouped_reference(lines[28])
