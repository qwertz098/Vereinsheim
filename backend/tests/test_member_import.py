import base64
import io
import zipfile
from datetime import date

import pytest
from openpyxl import Workbook, load_workbook

from app import member_import
from app.member_import import FIELDS, guess

IBAN = "DE89370400440532013000"
IBAN2 = "DE02120300000000202051"
IBAN3 = "DE75512108001245126199"

GERMAN = (
    "Mitgliedsnr;Vorname;Nachname;Geburtsdatum;Eintritt;Straße;PLZ;Ort;E-Mail;Telefon;Handy;IBAN;Kontoinhaber;"
    "Abteilung;Familie;Geschlecht\n"
    f"101;Jörg;Müller;03.04.1980;01.01.2010;Hauptstr. 1;1067;Dresden;joerg@example.org;0351 1;0170 2;{IBAN};"
    "Jörg Müller;Turnen;Müller;männlich\n"
    f"102;Lena;Müller;2012-05-06;01.02.2015;Hauptstr. 1;01067;Dresden;;;;{IBAN};;Turnen, Fußball;Müller;w\n"
    "103;Kai;Fehler;01.01.1990;01.01.2020;;;;;;;DE00123;;;;\n"
    "104;Ole;Alt;01.01.1970;01.01.2000;;;;;;;;;;;\n"
    "105;Jörg;Müller;03.04.1980;01.01.2010;;;;;;;;;;;\n"
    ";Ohne;Eintritt;01.01.2001;;;;;;;;;;;;\n"
    "106;Kurz;Jahr;01.01.90;01.01.2020;;;;;;;;;Schach;;\n"
    "#NV;Hash;Row;01.01.1990;01.01.2020;;;;;;;;;;;\n"
    ";;;;;;;;;;;;;;;\n"
)


def b64(data: bytes) -> str:
    return base64.b64encode(data).decode()


def setup_structure(admin):
    admin.post("/api/v1/departments", json={"name": "Turnen"})
    admin.post("/api/v1/departments", json={"name": "Fußball"})
    r = admin.post("/api/v1/members", json={"first_name": "Ole", "last_name": "Alt", "birth_date": "1970-01-01",
                                            "joined_on": "2000-01-01"})
    assert r.status_code == 200, r.text


def preview(admin, body, lang="en"):
    r = admin.post("/api/v1/members/import/preview", json=body, headers={"Accept-Language": lang})
    assert r.status_code == 200, r.text
    return r.json()


def import_all(admin, body, count=200, batch="test-batch-1"):
    start, results = 0, []
    while start is not None:
        r = admin.post("/api/v1/members/import", json={**body, "start": start, "count": count, "batch": batch})
        assert r.status_code == 200, r.text
        results.append(r.json())
        start = r.json()["next"]
    return results


def members(admin, **params):
    return admin.get("/api/v1/members", params={"status": "all", "limit": 1000, **params}).json()["items"]


def full(admin, first, last=None):
    m = next(x for x in members(admin) if x["first_name"] == first and (last is None or x["last_name"] == last))
    return admin.get(f"/api/v1/members/{m['id']}").json()


def test_guessing_headers():
    assert guess(["Vorname", "Name", "Geb.-Datum", "E-Mail", "Mitglied seit", "PLZ"]) == [
        "first_name", "last_name", "birth_date", "email", "joined_on", "postcode"]
    assert guess(["Name", "Date of birth", "Joined", "IBAN", "IBAN"]) == [
        "full_name", "birth_date", "joined_on", "iban", ""]


def test_german_csv(admin):
    setup_structure(admin)
    body = {"file": b64(GERMAN.encode())}
    p = preview(admin, body, "de")
    assert p["kind"] == "csv" and p["separator"] == ";" and p["encoding"] == "UTF-8"
    fields = [c["field"] for c in p["columns"]]
    assert fields[:5] == ["member_no", "first_name", "last_name", "birth_date", "joined_on"]
    assert fields[10] == "mobile" and fields[13] == "departments" and fields[14] == "family"
    assert p["total"] == 8  # the row starting with #NV is read, not dropped
    assert p["counts"] == {"ok": 0, "warning": 2, "duplicate": 2, "problem": 4}
    rows = {r["line"]: r for r in p["rows"]}
    assert rows[4]["status"] == "problem" and "DE00" in rows[4]["texts"][0]
    assert rows[5]["status"] == "duplicate" and rows[5]["duplicate_of"]  # Ole Alt exists
    assert rows[6]["status"] == "duplicate" and rows[6]["duplicate_row"] == 2  # Jörg twice in the file
    assert "Eintritt fehlt." in rows[7]["texts"]
    assert any("zweistelliges Jahr" in t for t in rows[8]["texts"])
    assert rows[9]["status"] == "problem" and any("falsche Form" in t for t in rows[9]["texts"])  # #NV
    assert any("Kontoinhaber" in t for t in rows[3]["texts"])  # Lena: account holder taken from her name
    assert any("0351 1" in t for t in rows[2]["texts"])  # Jörg: the landline goes to the notes
    assert p["unknown_departments"] == {"Schach": 1}
    assert any("2 Zeilen haben eine IBAN, aber kein Mandatsdatum" in n for n in p["notices"])
    assert [(f["name"], f["members"], f["payer"], f["made"]) for f in p["families"]] == [
        ("Müller", ["Jörg Müller", "Lena Müller"], "Jörg Müller", True)]
    assert p["families_total"] == 1
    assert [s["name"] for s in p["samples"]] == ["Jörg Müller", "Lena Müller"]
    assert p["samples"][0]["values"]["iban"] == "DE89 •••• 3000"
    # IBANs never shown in full in the samples
    iban_col = next(c for c in p["columns"] if c["field"] == "iban")
    assert IBAN not in iban_col["samples"] and iban_col["samples"][0] == "DE89 •••• 3000"

    results = import_all(admin, body)
    last = results[-1]
    assert last["imported"] == 2 and last["skipped_problems"] == 4 and last["skipped_duplicates"] == 2
    assert last["families_created"] == 1 and last["errors"] == [] and last["family_errors"] == []
    joerg = full(admin, "Jörg", "Müller")
    assert joerg["member_no"] == "101" and joerg["birth_date"] == "1980-04-03" and joerg["postcode"] == "01067"
    assert joerg["gender"] == "m" and joerg["phone"] == "0170 2" and "0351 1" in joerg["notes"]
    assert joerg["iban_masked"] == "DE89 •••• 3000" and joerg["mandate_ref"] == "M-101"
    assert [d["department"] for d in joerg["departments"]] == ["Turnen"]
    lena = full(admin, "Lena")
    assert sorted(d["department"] for d in lena["departments"]) == ["Fußball", "Turnen"]
    family = admin.get("/api/v1/families").json()["items"][0]
    assert family["name"] == "Müller" and family["payer_member_id"] == joerg["id"] and len(family["members"]) == 2
    # the members of this import can be listed
    assert {m["first_name"] for m in members(admin, import_batch="test-batch-1")} == {"Jörg", "Lena"}

    # importing again doubles nobody, also with duplicates=import: exact matches are never imported again
    again = import_all(admin, {**body, "duplicates": "import"}, batch="test-batch-2")[-1]
    assert again["imported"] == 2  # Ole Alt and the second Jörg Müller (other numbers): new people by choice
    assert again["families_created"] == 0 and again["families_unchanged"] == 1


def test_retry_of_a_batch_makes_nobody_twice(admin):
    text = "Vorname;Nachname;Eintritt\nMax;Muster;01.01.2020\nMax;Muster;01.01.2020\nEva;Muster;01.01.2020\n"
    body = {"file": b64(text.encode()), "duplicates": "import"}
    first = import_all(admin, body, batch="retry-1")[-1]
    assert first["imported"] == 3  # two Max Muster by choice
    # the same call again (an answer got lost): nothing new
    again = admin.post("/api/v1/members/import", json={**body, "start": 0, "count": 200, "batch": "retry-1"}).json()
    assert again["imported"] == 0 and again["skipped_duplicates"] == 3
    assert len(members(admin)) == 3


def test_families_only_of_this_import(admin):
    # an existing family "Müller" and a namesake: the import neither joins them nor uses the namesake
    old = admin.post("/api/v1/members", json={"first_name": "Udo", "last_name": "Müller",
                                              "joined_on": "2000-01-01"}).json()
    admin.post("/api/v1/families", json={"name": "Müller", "member_ids": [old["id"]]})
    text = ("Vorname;Nachname;Geburtsdatum;Eintritt;Familie;IBAN\n"
            f"Eva;Müller;01.01.1980;01.01.2020;Müller, Bachweg 2;{IBAN}\n"
            f"Udo;Müller;01.01.2010;01.01.2020;Müller, Bachweg 2;{IBAN3}\n"
            "Solo;Single;01.01.1990;01.01.2020;Single;\n")
    body = {"file": b64(text.encode()), "duplicates": "import"}
    p = preview(admin, body, "de")
    fams = {f["name"]: f for f in p["families"]}
    eva = fams["Müller, Bachweg 2"]
    assert eva["payer"] == "Eva Müller" and eva["made"]
    assert any("Eva Müller zahlt für die ganze Familie, auch für Udo Müller" in t for t in eva["texts"])
    assert not fams["Single"]["made"] and p["families_total"] == 1
    last = import_all(admin, body)[-1]
    assert last["families_created"] == 1
    families = {f["name"]: f for f in admin.get("/api/v1/families").json()["items"]}
    assert len(families["Müller"]["members"]) == 1  # the old family is untouched
    new = families["Müller, Bachweg 2"]
    assert sorted(m["first_name"] for m in new["members"]) == ["Eva", "Udo"]
    assert all(m["id"] != old["id"] for m in new["members"])


def test_too_big_family_reported(admin):
    lines = ["Vorname;Nachname;Eintritt;Familie"] + [f"P{i};Groß;01.01.2020;Groß" for i in range(31)]
    body = {"file": b64("\n".join(lines).encode())}
    p = preview(admin, body)
    assert not p["families"][0]["made"] and p["families_total"] == 0
    last = import_all(admin, body)[-1]
    assert last["imported"] == 31 and last["families_created"] == 0
    assert last["family_errors"][0]["name"] == "Groß" and "31" in last["family_errors"][0]["text"]


def test_numbers_and_references(admin):
    admin.post("/api/v1/members", json={"first_name": "Alt", "last_name": "Glied", "joined_on": "2000-01-01",
                                        "iban": IBAN, "account_holder": "Alt Glied", "mandate_ref": "REF-OLD"})
    text = ("Mitgliedsnr;Vorname;Nachname;Eintritt;IBAN;Mandatsreferenz;Mandatsdatum\n"
            ";Ohne;Nummer;01.01.2020;;;\n"
            "50;Mit;Nummer;01.01.2020;;;\n"
            "50;Noch;Einmal;01.01.2020;;;\n"
            f"51;Ref;Eins;01.01.2020;{IBAN};REF-1;01.01.2020\n"
            f"52;Ref;Zwei;01.01.2020;{IBAN};ref-1;01.01.2020\n"
            f"53;Ref;Alt;01.01.2020;{IBAN};REF-OLD;01.01.2020\n")
    body = {"file": b64(text.encode())}
    rows = {r["line"]: r for r in preview(admin, body, "de")["rows"]}
    assert rows[4]["status"] == "problem" and "steht auch in Zeile 3" in rows[4]["texts"][0]
    assert rows[6]["status"] == "problem" and "steht auch in Zeile 5" in rows[6]["texts"][0]
    assert rows[7]["status"] == "problem" and "REF-OLD" in rows[7]["texts"][0]
    last = import_all(admin, body, count=1)[-1]
    assert last["errors"] == []
    # the row without a number did not take 50, which a later row asked for
    assert full(admin, "Mit")["member_no"] == "50"
    assert int(full(admin, "Ohne")["member_no"]) > 53


def test_csv_variants(admin):
    # Excel's "sep=" line; data with commas in it
    text = "sep=;\nVorname;Nachname;Eintritt;Ort\nAnna;Komma;01.01.2020;Halle, Saale\n"
    p = preview(admin, {"file": b64(text.encode())})
    assert p["separator"] == ";" and p["counts"]["ok"] == 1 and len(p["columns"]) == 4
    # UTF-16 with BOM (Excel's "Unicode text"), tab separated, blank lines before the headers
    text = "\n\nVorname\tNachname\tEintritt\nZoë\tÄrger\t2020-01-01\n"
    p = preview(admin, {"file": b64(text.encode("utf-16"))})
    assert p["encoding"] == "UTF-16" and p["separator"] == "\t" and p["counts"]["ok"] == 1
    # one column: said so
    text = "Vorname|Nachname|Eintritt\nA|B|01.01.2020\n"
    p = preview(admin, {"file": b64(text.encode())}, "de")
    assert p["one_column"] and any("nur eine Spalte" in n for n in p["notices"])


def test_open_quote_and_too_large_field(admin):
    text = 'Vorname;Nachname;Eintritt\n"Anna;Auf;01.01.2020\nBernd;Zu;01.01.2020\nCarl;Zu;01.01.2020\n'
    p = preview(admin, {"file": b64(text.encode())}, "de")
    assert p["counts"]["problem"] == 1
    assert "Anführungszeichen nicht geschlossen" in p["rows"][0]["texts"][0]
    huge = 'Vorname;Nachname;Eintritt\nA;"' + "x" * 200_000 + '\n'
    r = admin.post("/api/v1/members/import/preview", json={"file": b64(huge.encode())})
    assert r.status_code == 400 and r.json()["code"] == "import_bad_csv"


def test_departments_with_comma_and_unknown(admin):
    admin.post("/api/v1/departments", json={"name": "Reha, Herz"})
    admin.post("/api/v1/departments", json={"name": "Turnen"})
    admin.post("/api/v1/groups", json={"name": "Lauftreff"})
    text = ("Vorname;Nachname;Eintritt;Bereiche;Gruppen\n"
            "A;Eins;01.01.2020;Reha, Herz;\n"
            "B;Zwei;01.01.2020;Turnen/Fußball;Lauftreff\n"
            "C;Drei;01.01.2020;Fußball;Yoga\n")
    body = {"file": b64(text.encode())}
    p = preview(admin, body)
    assert p["counts"]["ok"] == 1 and p["counts"]["problem"] == 2
    assert p["unknown_departments"] == {"Fußball": 2} and p["unknown_groups"] == {"Yoga": 1}
    # import without them: the rows come in with a warning
    p = preview(admin, {**body, "ignore_unknown": True})
    assert p["counts"]["problem"] == 0 and p["counts"]["warning"] == 2
    import_all(admin, {**body, "ignore_unknown": True})
    assert [d["department"] for d in full(admin, "A")["departments"]] == ["Reha, Herz"]
    assert [d["department"] for d in full(admin, "B")["departments"]] == ["Turnen"]


def test_postcode_and_phones(admin):
    text = ("Vorname;Nachname;Eintritt;PLZ;Land;Telefon\n"
            "De;Land;01.01.2020;1067;Deutschland;0351 1\n"
            "At;Land;01.01.2020;1010;AT;\n")
    import_all(admin, {"file": b64(text.encode())})
    assert full(admin, "De")["postcode"] == "01067" and full(admin, "De")["phone"] == "0351 1"
    assert full(admin, "At")["postcode"] == "1010"


def test_duplicate_rule_same_for_file_and_database(admin):
    admin.post("/api/v1/members", json={"first_name": "Max", "last_name": "Muster", "joined_on": "2000-01-01"})
    text = ("Vorname;Nachname;Geburtsdatum;Eintritt\n"
            "Max;Muster;01.01.1990;01.01.2020\n"  # the member has no birthday: maybe the same
            "Eva;Muster;01.01.1990;01.01.2020\n"
            "Eva;Muster;;01.01.2020\n")  # the earlier row has one, this none: maybe the same
    rows = {r["line"]: r for r in preview(admin, {"file": b64(text.encode())})["rows"]}
    assert rows[2]["duplicate_of"] and rows[4]["duplicate_row"] == 3


def test_validation_texts_in_german(admin):
    text = "Vorname;Nachname;Eintritt\n" + "A" * 250 + ";B;01.01.2020\n"
    rows = preview(admin, {"file": b64(text.encode())}, "de")["rows"]
    assert any("höchstens 200 Zeichen" in t for t in rows[0]["texts"])


def test_template_round_trip_xlsx(admin):
    setup_structure(admin)
    r = admin.get("/api/v1/members/import/template", headers={"Accept-Language": "de"})
    assert r.status_code == 200 and r.headers["content-disposition"].endswith('mitgliederliste.xlsx"')
    book = load_workbook(io.BytesIO(r.content))
    assert book.sheetnames == ["Mitglieder", "Hinweise"]
    sheet = book["Mitglieder"]
    assert sheet.freeze_panes == "A2" and sheet.max_row == 1  # no example row in the list itself
    headers = [c.value for c in sheet[1]]
    assert headers[:3] == ["Mitgliedsnummer", "Vorname", "Nachname"] and len(headers) == len(FIELDS)
    col = {name: i + 1 for i, name in enumerate(FIELDS)}
    letter = {name: sheet.cell(row=1, column=i).column_letter for name, i in col.items()}
    assert sheet.column_dimensions[letter["postcode"]].number_format == "@"
    assert sheet.column_dimensions[letter["birth_date"]].number_format == "DD.MM.YYYY"
    assert all(v.errorStyle == "warning" for v in sheet.data_validations.dataValidation)
    notes = [[c.value for c in row] for row in book["Hinweise"].iter_rows()]
    assert ["Familie", "nein"] == notes[-8][:2] and notes[-8][3] == "Mustermann, Musterweg 1"
    rows = [
        {"first_name": "Anna", "last_name": "Andersen", "birth_date": date(2015, 3, 1), "gender": "w",
         "postcode": "01069", "joined_on": date(2024, 9, 1), "departments": "Turnen", "family": "Andersen",
         "iban": IBAN2, "account_holder": "Bernd Andersen", "phone": "0351 777"},
        {"first_name": "Bernd", "last_name": "Andersen", "birth_date": "12.12.1985", "gender": "m",
         "joined_on": "01.09.2024", "family": "Andersen"},
    ]
    for i, values in enumerate(rows, start=2):
        for name, value in values.items():
            sheet.cell(row=i, column=col[name], value=value)
    out = io.BytesIO()
    book.save(out)
    body = {"file": b64(out.getvalue())}
    p = preview(admin, body)
    assert [c["field"] for c in p["columns"]] == list(FIELDS)
    assert p["kind"] == "xlsx" and p["total"] == 2 and p["counts"]["problem"] == 0, p
    last = import_all(admin, body)[-1]
    assert last["imported"] == 2 and last["families_created"] == 1
    anna = full(admin, "Anna")
    assert anna["postcode"] == "01069" and anna["gender"] == "f" and anna["birth_date"] == "2015-03-01"
    assert anna["account_holder"] == "Bernd Andersen"


def test_template_csv_english(admin):
    r = admin.get("/api/v1/members/import/template", params={"format": "csv", "lang": "en"})
    assert r.content.startswith(b"\xef\xbb\xbf") and r.headers["content-type"].startswith("text/csv")
    lines = r.content.decode("utf-8-sig").splitlines()
    assert lines[1].startswith("#Example (skipped)")
    lines.append(",Tom,Test,2010-01-01,m,,,,,,,,2025-01-01" + "," * 10)
    p = preview(admin, {"file": b64("\n".join(lines).encode())})
    assert [c["field"] for c in p["columns"]] == list(FIELDS)
    assert p["total"] == 1 and p["counts"]["ok"] == 1  # the example row is skipped
    assert p["notices"] == ["1 example row(s) of the template skipped."]


def test_ibans_masked_in_any_column(admin):
    text = f"Vorname;Nachname;Eintritt;Konto\nA;B;01.01.2020;{IBAN}\n"
    p = preview(admin, {"file": b64(text.encode()), "mapping": {"0": "first_name", "1": "last_name",
                                                                  "2": "joined_on", "3": "notes"}})
    assert p["columns"][3]["samples"][0] == "DE89 •••• 3000"


def _xlsx(rows) -> bytes:
    book = Workbook()
    sheet = book.active
    for row in rows:
        sheet.append(row)
    out = io.BytesIO()
    book.save(out)
    return out.getvalue()


def test_xlsx_guards(admin, monkeypatch):
    data = _xlsx([["Vorname", "Nachname", "Eintritt"], ["A", "B", "01.01.2020"]])
    with_strings = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(data)) as src, zipfile.ZipFile(with_strings, "w") as dst:
        for item in src.infolist():
            dst.writestr(item, src.read(item))
        dst.writestr("xl/sharedStrings.xml", "x" * 100)
    monkeypatch.setattr(member_import, "MAX_SHARED_STRINGS", 50)
    assert preview_code(admin, with_strings.getvalue()) == "import_unpacked_too_large"
    monkeypatch.undo()
    # a broken sheet inside a valid zip: a clean answer, no 500
    broken = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(data)) as src, zipfile.ZipFile(broken, "w") as dst:
        for item in src.infolist():
            content = src.read(item)
            if item.filename == "xl/worksheets/sheet1.xml":
                content = content.replace(b"</sheetData>", b"<row r=\"3\"><c r=\"A3\" t=\"n\"><v>x</v></c></row>"
                                                           b"</sheetData")
            dst.writestr(item, content)
    assert preview_code(admin, broken.getvalue()) == "import_bad_file"


def test_xlsx_stops_after_many_empty_rows(admin, monkeypatch):
    monkeypatch.setattr(member_import, "MAX_EMPTY_RUN", 3)
    rows = [["Vorname", "Nachname", "Eintritt"], ["A", "B", "01.01.2020"], [None], [None], [None], [None],
            ["C", "D", "01.01.2020"]]
    book = Workbook()
    sheet = book.active
    for i, row in enumerate(rows, start=1):
        for j, v in enumerate(row, start=1):
            sheet.cell(row=i, column=j, value=v)
    sheet.cell(row=6, column=5, value="")  # formatted, empty
    out = io.BytesIO()
    book.save(out)
    assert preview(admin, {"file": b64(out.getvalue())})["total"] == 1


def preview_code(admin, data: bytes) -> str:
    r = admin.post("/api/v1/members/import/preview", json={"file": b64(data)})
    assert r.status_code == 400, r.text
    return r.json()["code"]


@pytest.mark.parametrize(("data", "code"), [
    (b"\xd0\xcf\x11\xe0" + b"\0" * 100, "import_xls_old"),
    (b"  ", "import_empty"),
])
def test_files_refused(admin, data, code):
    assert preview_code(admin, data) == code


def test_ods_and_base64_refused(admin):
    ods = io.BytesIO()
    with zipfile.ZipFile(ods, "w") as z:
        z.writestr("mimetype", "application/vnd.oasis.opendocument.spreadsheet")
    assert preview_code(admin, ods.getvalue()) == "import_ods"
    r = admin.post("/api/v1/members/import/preview", json={"file": "not base64!"})
    assert r.json()["code"] == "import_bad_file"


def test_mapping_full_name_and_default_join(admin):
    text = "Mitglied;Geboren;Kommentar\nMustermann, Erika;01.02.1960;Ehrenmitglied\nMax Muster;;\n"
    body = {"file": b64(text.encode()), "mapping": {"0": "full_name", "1": "birth_date", "2": "notes"},
            "joined_default": "2026-01-01"}
    assert preview(admin, body)["counts"]["ok"] == 2
    import_all(admin, body)
    assert {(m["first_name"], m["last_name"]) for m in members(admin)} == {("Erika", "Mustermann"), ("Max", "Muster")}
    twice = {**body, "mapping": {"0": "full_name", "1": "full_name"}}
    assert admin.post("/api/v1/members/import/preview", json=twice).json()["code"] == "import_field_twice"
    no_names = {**body, "mapping": {"1": "birth_date"}}
    assert preview(admin, no_names)["names_missing"] is True
    r = admin.post("/api/v1/members/import", json={**no_names, "batch": "x-1234"})
    assert r.json()["code"] == "import_no_names"
