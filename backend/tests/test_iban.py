from app import iban


def test_iban_rules():
    assert iban.problem(iban.normalise("de89 3704 0044 0532 0130 00")) is None
    assert iban.problem("DE8937040044053201300") == "length"
    assert iban.problem("XX89370400440532013000") == "country"
    assert iban.problem("DE88370400440532013000") == "checksum"
    assert iban.problem("1234") == "format"
    assert iban.masked("DE89370400440532013000") == "DE89 •••• 3000"
    assert iban.bic_ok("COBADEFFXXX") and iban.bic_ok("COBADEFF") and not iban.bic_ok("COBA")
