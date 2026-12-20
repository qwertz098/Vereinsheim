from datetime import date

from app.sepa import add_target_days, earliest_collection, outside_eea, sepa_text, target_day


def test_target_days():
    assert not target_day(date(2026, 4, 3))  # Good Friday
    assert not target_day(date(2026, 4, 6))  # Easter Monday
    assert not target_day(date(2026, 12, 25)) and not target_day(date(2026, 12, 26))
    assert not target_day(date(2026, 5, 1)) and not target_day(date(2027, 1, 1))
    assert not target_day(date(2026, 12, 19))  # Saturday
    assert target_day(date(2026, 12, 21))
    assert add_target_days(date(2026, 12, 23), 2) == date(2026, 12, 28)  # 24th, then 28th
    assert earliest_collection(date(2026, 12, 18)) == date(2026, 12, 22)


def test_texts_and_countries():
    assert sepa_text("Jürgen Groß & Söhne", 70) == "Juergen Gross + Soehne"
    assert sepa_text("Łódź", 70) == "Lodz"
    assert sepa_text("Γιώργος", 70) == "Giorgos"
    assert outside_eea("CH93 0076 2011") and outside_eea("GB29NWBK") and not outside_eea("DE89 •••• 3000")
