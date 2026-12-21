"""Module "exports": member list exports (filters, columns, formula defusing, IBAN rights, the job and its file) and
the statistics with historic counts and the federation report."""

import csv
import io
import json
from datetime import UTC, datetime, timedelta

import pytest
from openpyxl import load_workbook

from app import db, sheets, statistics, worker
from app.models import AuditLog, MemberExport, StoredFile

from .test_roles import _account

API = "/api/v1"


def _member(admin, first: str, last: str, joined: str, **extra) -> int:
    r = admin.post(f"{API}/members", json={"first_name": first, "last_name": last, "joined_on": joined, **extra})
    assert r.status_code == 200, r.text
    return r.json()["id"]


@pytest.fixture
def club(admin):
    football = admin.post(f"{API}/departments", json={"name": "Football"}).json()["id"]
    gym = admin.post(f"{API}/departments", json={"name": "Gymnastics"}).json()["id"]
    team = admin.post(f"{API}/groups", json={"name": "Team A", "department_id": football}).json()["id"]
    ids = {
        "eva": _member(
            admin,
            "Eva",
            "Kern",
            "2010-03-01",
            birth_date="1980-05-10",
            gender="f",
            iban="DE89370400440532013000",
            account_holder="Eva Kern",
            departments=[{"department_id": football, "joined_on": "2010-03-01"}],
            groups=[{"group_id": team, "role": "coach"}],
        ),
        "max": _member(
            admin,
            '=HYPERLINK("x")',
            "Muster",
            "2020-01-15",
            birth_date="2015-02-01",
            gender="m",
            city="+49 Stadt",
            departments=[
                {"department_id": football, "joined_on": "2020-01-15"},
                {"department_id": gym, "joined_on": "2021-01-01"},
            ],
        ),
        "old": _member(admin, "Otto", "Alt", "1990-01-01", birth_date="1950-12-31", gender="m"),
        "nob": _member(admin, "Nora", "Ohne", "2024-06-01", gender="d"),
    }
    # Otto left at the end of 2022 and came back in 2024
    assert admin.patch(f"{API}/members/{ids['old']}", json={"left_on": "2022-12-31"}).status_code == 200
    r = admin.post(f"{API}/members/{ids['old']}/rejoin", json={"joined_on": "2024-03-01"})
    assert r.status_code == 200, r.text
    return {"ids": ids, "football": football, "gym": gym, "team": team}


def _export(admin, **body):
    r = admin.post(f"{API}/exports", json=body)
    assert r.status_code == 200, r.text
    job = r.json()
    assert worker.wait(10)
    assert admin.get(f"{API}/jobs/{job['id']}").json()["status"] == "done"
    return job["target_id"], admin.get(f"{API}/exports/{job['target_id']}/file")


def _csv(r) -> list[list[str]]:
    text = r.content.decode("utf-8-sig")
    return list(csv.reader(io.StringIO(text), delimiter=";"))


def test_defuse():
    assert sheets.defuse("=1+1") == "'=1+1"
    for start in "+-@\t\r\n＝＋－＠":
        assert sheets.defuse(start + "x") == "'" + start + "x"
    assert sheets.defuse("Anna") == "Anna" and sheets.defuse(5) == 5 and sheets.defuse("") == ""


def test_export_csv_defuses_and_is_fetched_once(admin, club):
    export_id, r = _export(admin, format="csv", columns=["last_name", "first_name", "city", "birth_year"], sort="name")
    assert r.status_code == 200 and r.content.startswith(b"\xef\xbb\xbf")
    rows = _csv(r)
    assert rows[0] == ["Last name", "First name", "City", "Birth year"]
    muster = next(row for row in rows if row[0] == "Muster")
    assert muster[1] == '\'=HYPERLINK("x")' and muster[2] == "'+49 Stadt" and muster[3] == "2015"
    assert [row[0] for row in rows[1:]] == ["Alt", "Kern", "Muster", "Ohne"]
    # once only: the file and its row are gone
    assert admin.get(f"{API}/exports/{export_id}/file").status_code == 404
    with db.session() as s:
        assert s.get(MemberExport, export_id) is None
        assert s.query(StoredFile).count() == 0
        entries = [json.loads(a.detail)["fields"] for a in s.query(AuditLog).filter_by(command="member_export")]
    assert entries == [["sort", "column:last_name", "column:first_name", "column:city", "column:birth_year"]]
    assert "Muster" not in json.dumps(entries)


def test_export_windows_1252_and_tab(admin, club):
    _, r = _export(
        admin, format="csv", encoding="windows-1252", delimiter="tab", columns=["last_name", "gender"], gender="f"
    )
    text = r.content.decode("cp1252")
    assert text.splitlines() == ["Last name\tGender", "Kern\tf"]


def test_export_xlsx_with_dates_and_formula_text(admin, club):
    admin.headers["Accept-Language"] = "de"
    _, r = _export(
        admin,
        format="xlsx",
        columns=["first_name", "birth_date", "departments", "gender"],
        department_id=club["football"],
        sort="name",
    )
    sheet = load_workbook(io.BytesIO(r.content)).active
    rows = [[c.value for c in row] for row in sheet.iter_rows()]
    assert rows[0] == ["Vorname", "Geburtsdatum", "Abteilungen", "Geschlecht"]
    assert rows[1][0] == "Eva" and rows[1][1].date().isoformat() == "1980-05-10" and rows[1][3] == "w"
    # XLSX: a string cell, no apostrophe (decisions 2026-12-21)
    assert rows[2][0] == '=HYPERLINK("x")' and rows[2][2] == "Football, Gymnastics"
    assert sheet.cell(row=3, column=1).data_type == "s"  # text, not a formula


def test_filters(admin, club):
    def count(**q) -> int:
        r = admin.get(f"{API}/exports/count", params=q)
        assert r.status_code == 200, r.text
        return r.json()["total"]

    assert count() == 4
    assert count(department_id=club["gym"]) == 1
    assert count(group_id=club["team"], role="coach") == 1
    assert count(age_from=18) == 2 and count(age_to=17) == 1  # Nora has no birthday
    assert count(age_from=70, on="2020-06-01") == 0 and count(age_from=69, on="2020-06-01") == 1
    assert count(joined_from="2020-01-01", joined_to="2023-12-31") == 1
    assert count(gender="unknown") == 0 and count(gender="d") == 1
    assert count(status="all", left_from="2020-01-01") == 0  # Otto's leaving is history now
    left = _member(admin, "Lea", "Weg", "2000-01-01")
    admin.patch(f"{API}/members/{left}", json={"left_on": "2021-06-30"})
    assert count(status="left", left_from="2021-01-01", left_to="2021-12-31") == 1


def test_filter_by_category_and_consent(admin, club):
    kids = admin.post(f"{API}/fees/categories", json={"name": "Kinder", "age_to": 17}).json()["id"]
    assert admin.get(f"{API}/exports/count", params={"category_id": kids}).json()["total"] == 1
    text = admin.post(
        f"{API}/consents/texts", json={"topic": "photos", "content": {"en": {"title": "Photos", "body": "ok"}}}
    ).json()["id"]
    eva = club["ids"]["eva"]
    assert admin.post(f"{API}/members/{eva}/consents", json={"answers": {str(text): True}}).status_code == 200
    q = {"consent_topic": "photos"}
    assert admin.get(f"{API}/exports/count", params=q).json()["total"] == 1
    assert admin.get(f"{API}/exports/count", params={**q, "consent": "not_agreed"}).json()["total"] == 3
    # a later "no" counts
    admin.post(f"{API}/members/{eva}/consents", json={"answers": {str(text): False}})
    assert admin.get(f"{API}/exports/count", params=q).json()["total"] == 0
    options = admin.get(f"{API}/exports/options").json()
    assert options["consent_topics"] == [{"topic": "photos", "title": "Photos"}]
    assert options["categories"][0]["name"] == "Kinder"


def test_iban_masked_unless_ticked_and_allowed(admin, club):
    _, r = _export(admin, format="csv", columns=["last_name", "iban"], gender="f")
    masked = _csv(r)[1][1]
    assert "•" in masked and "0532" not in masked
    _, r = _export(admin, format="csv", columns=["last_name", "iban"], gender="f", full_iban=True)
    assert _csv(r)[1][1].replace(" ", "") == "DE89370400440532013000"
    with db.session() as s:
        last = s.query(AuditLog).filter_by(command="member_export").order_by(AuditLog.id.desc()).first()
        assert "full_iban" in json.loads(last.detail)["fields"]
        assert "DE89" not in last.detail


def test_rights(admin, club):
    _, cash = _account(admin, "kasse", ["treasurer"])
    _, office = _account(admin, "buero", ["members"])
    _, news = _account(admin, "news", ["messages"])
    assert cash.post(f"{API}/exports", json={"columns": ["iban"], "full_iban": True}).status_code == 200
    assert office.get(f"{API}/statistics").status_code == 200
    assert office.get(f"{API}/statistics/report").status_code == 200
    # the membership role exports, without bank data (Kristian: "Ja, ohne Bankdaten")
    assert office.post(f"{API}/exports", json={"columns": ["last_name"]}).status_code == 200
    assert office.post(f"{API}/exports", json={"columns": ["last_name", "iban"]}).status_code == 403
    assert office.post(f"{API}/exports", json={"columns": ["account_holder"]}).status_code == 403
    options = office.get(f"{API}/exports/options").json()
    assert not options["full_iban_allowed"]
    assert {c["key"] for c in options["columns"] if not c["allowed"]} == {
        "account_holder",
        "iban",
        "bic",
        "mandate_ref",
        "mandate_signed_on",
    }
    assert office.post(f"{API}/exports", json={"columns": ["iban"], "full_iban": True}).status_code == 403
    assert news.post(f"{API}/exports", json={"columns": ["last_name"]}).status_code == 403
    assert news.get(f"{API}/statistics").status_code == 403
    assert worker.wait(10)
    # only who asked fetches the file
    job = admin.post(f"{API}/exports", json={"columns": ["last_name"]}).json()
    assert worker.wait(10)
    assert cash.get(f"{API}/exports/{job['target_id']}/file").status_code == 404
    assert admin.get(f"{API}/exports/{job['target_id']}/file").status_code == 200


def test_module_off(admin, club):
    admin.patch(f"{API}/club/modules", json={"exports": False})
    r = admin.get(f"{API}/statistics")
    assert r.status_code == 409 and r.json()["code"] == "module_off"
    assert admin.post(f"{API}/exports", json={"columns": ["last_name"]}).status_code == 409


def test_old_files_expire(admin, club):
    job = admin.post(f"{API}/exports", json={"columns": ["last_name"]}).json()
    assert worker.wait(10)
    old = (datetime.now(UTC) - timedelta(hours=2)).replace(microsecond=0).isoformat()
    with db.session(write=True) as s:
        s.get(MemberExport, job["target_id"]).created_at = old
    r = admin.get(f"{API}/exports/{job['target_id']}/file")
    assert r.status_code == 410 and r.json()["code"] == "export_gone"
    job = admin.post(f"{API}/exports", json={"columns": ["last_name"]}).json()
    assert worker.wait(10)
    with db.session(write=True) as s:
        s.get(MemberExport, job["target_id"]).created_at = old
    from app import exports

    exports.clean_exports()
    with db.session() as s:
        assert s.query(MemberExport).count() == 0 and s.query(StoredFile).count() == 0


def test_large_export_in_batches(admin, club, monkeypatch):
    from app import exports

    monkeypatch.setattr(exports, "BATCH", 2)
    job_id = admin.post(f"{API}/exports", json={"columns": ["last_name"], "format": "csv"}).json()["id"]
    assert worker.wait(10)
    job = admin.get(f"{API}/jobs/{job_id}").json()
    assert job["status"] == "done" and job["done"] == job["total"] == 4


def test_presets(admin, club):
    presets = admin.get(f"{API}/exports/options").json()["presets"]
    assert presets[0]["key"] == "federation" and presets[0]["columns"] == ["birth_year", "gender", "departments"]
    r = admin.put(
        f"{API}/exports/presets",
        json={
            "items": [
                {"key": "federation", "columns": ["birth_year", "gender"]},
                {"name": "Trainer", "columns": ["last_name", "phone", "phone"]},
            ]
        },
    )
    assert r.status_code == 200, r.text
    items = r.json()["items"]
    assert items[1] == {"key": "", "name": "Trainer", "label": "Trainer", "columns": ["last_name", "phone"]}
    assert admin.put(f"{API}/exports/presets", json={"items": [{"columns": ["phone"]}]}).status_code == 400


# --- statistics -------------------------------------------------------------------------------------------------------


def test_statistics_now(admin, club):
    st = admin.get(f"{API}/statistics", params={"as_of": "2025-01-01", "years": 20}).json()
    assert st["total"] == 4
    assert {c["key"]: c["count"] for c in st["by_gender"]} == {"f": 1, "m": 2, "d": 1}
    deps = {c["label"]: c["count"] for c in st["by_department"]}
    assert deps == {"Football": 2, "Gymnastics": 1, "without department": 2}
    assert {c["label"]: c["count"] for c in st["by_group"]} == {"Team A": 1}
    bands = {c["key"]: c["count"] for c in st["by_age_band"]}
    assert bands["7–14"] == 1 and bands["41–60"] == 1 and bands["61+"] == 1 and bands["unknown"] == 1
    current = {c["key"]: c["count"] for c in st["by_duration_current"]}
    assert current == {"0": 2, "1": 1, "2": 0, "3": 1, "4": 0, "5": 0, "6": 0}  # Otto's current period: from 2024
    # all periods together (Kristian: "Alle Zeiten zusammen"): Otto 1990–2022 and since 2024 = 33 years
    total = {c["key"]: c["count"] for c in st["by_duration"]}
    assert total == {"0": 1, "1": 1, "2": 0, "3": 1, "4": 1, "5": 0, "6": 0}
    assert st["average_years"] > st["average_years_current"]
    years = {y["year"]: y for y in st["years"]}
    assert years[2022]["left"] == 1 and years[2024]["joined"] == 2 and years[2020]["joined"] == 1
    assert years[2023]["on_january_1"] == 2 and years[2022]["on_january_1"] == 3


def test_statistics_historic(admin, club):
    # on 1 June 2023 Otto was away; Max was in the club but not yet in gymnastics? (since 2021: yes)
    st = admin.get(f"{API}/statistics", params={"as_of": "2023-06-01"}).json()
    assert st["total"] == 2
    st = admin.get(f"{API}/statistics", params={"as_of": "2015-06-01"}).json()
    assert st["total"] == 2  # Eva and Otto (first membership)
    assert {c["label"]: c["count"] for c in st["by_department"]}["Football"] == 1


def test_statistics_withdrawn_never_counts(admin, club):
    with db.session(write=True) as s:
        from app.models import Member

        s.get(Member, club["ids"]["nob"]).withdrawn_on = "2024-05-01"
    st = admin.get(f"{API}/statistics", params={"as_of": "2025-01-01"}).json()
    assert st["total"] == 3


def test_federation_report(admin, club):
    r = admin.get(f"{API}/statistics/report", params={"as_of": "2026-01-01"}).json()
    assert r["age_basis"] == "year" and r["bands"][0] == "0–6"
    club_section = r["sections"][0]
    assert club_section["key"] == "club" and club_section["total"]["total"] == 4
    rows = {row["band"]: row for row in club_section["rows"]}
    assert rows["7–14"]["m"] == 1  # Max: 2026 - 2015 = 11
    assert rows["61+"]["m"] == 1 and rows["41–60"]["f"] == 1 and rows["without birthday"]["d"] == 1
    football = next(sec for sec in r["sections"] if sec["label"] == "Football")
    assert football["total"]["total"] == 2 and football["total"]["f"] == 1


def test_age_basis_year_versus_day(admin, club):
    # Otto, born 31 December 1950: on 1 January 2011 he is 60 by the day, 61 by the year
    admin.patch(f"{API}/statistics/settings", json={"report_bands": [0, 61]})
    r = admin.get(f"{API}/statistics/report", params={"as_of": "2011-01-01"}).json()
    assert {row["band"]: row["m"] for row in r["sections"][0]["rows"]} == {"0–60": 0, "61+": 1}
    admin.patch(f"{API}/statistics/settings", json={"report_age_basis": "day"})
    r = admin.get(f"{API}/statistics/report", params={"as_of": "2011-01-01"}).json()
    assert {row["band"]: row["m"] for row in r["sections"][0]["rows"]} == {"0–60": 1, "61+": 0}
    assert admin.patch(f"{API}/statistics/settings", json={"age_bands": [5, 3]}).status_code == 422


def test_statistics_files(admin, club):
    r = admin.get(f"{API}/statistics/file", params={"format": "xlsx", "as_of": "2025-01-01"})
    assert r.status_code == 200
    book = load_workbook(io.BytesIO(r.content))
    assert "Overview" in book.sheetnames and "Joins and leaves" in book.sheetnames
    r = admin.get(f"{API}/statistics/report/file", params={"format": "csv", "as_of": "2026-01-01"})
    lines = r.content.decode("utf-8-sig").splitlines()
    assert lines[0].startswith("Federation report") and "Whole club" in lines


def test_band_labels():
    assert statistics.band_labels([0, 7, 15]) == ["0–6", "7–14", "15+"]
    assert statistics.band_labels([0, 1, 5]) == ["0", "1–4", "5+"]


# --- group memberships with dates (Kristian, 2026-12-21: "Gruppenzugehörigkeit mit Datum") ----------------------------


def test_group_history_and_counts_by_day(admin, club):
    from app.dates import today

    eva, team = club["ids"]["eva"], club["team"]
    m = admin.get(f"{API}/members/{eva}").json()
    assert m["groups"][0]["since"] == "2010-03-01" and m["groups"][0]["until"] is None  # new member: since joining
    # leaving the group ends the row (yesterday) instead of deleting it
    r = admin.patch(f"{API}/members/{eva}", json={"groups": []})
    assert r.status_code == 200, r.text
    rows = r.json()["groups"]
    assert len(rows) == 1 and rows[0]["until"] is not None and not rows[0]["current"]
    assert admin.get(f"{API}/exports/count", params={"group_id": team}).json()["total"] == 0
    assert admin.get(f"{API}/exports/count", params={"group_id": team, "on": "2015-01-01"}).json()["total"] == 1
    st = admin.get(f"{API}/statistics", params={"as_of": "2015-01-01"}).json()
    assert {c["label"]: c["count"] for c in st["by_group"]} == {"Team A": 1}
    st = admin.get(f"{API}/statistics").json()
    assert {c["label"]: c["count"] for c in st["by_group"]} == {"Team A": 0}
    # joining again: a new row from today, the history stays
    rows = admin.patch(f"{API}/members/{eva}", json={"groups": [{"group_id": team, "role": "participant"}]}).json()[
        "groups"
    ]
    assert len(rows) == 2 and rows[1]["since"] == today().isoformat() and rows[1]["current"]
    structure = admin.get(f"{API}/departments").json()
    assert structure["items"][0]["groups"][0]["members"] == 1
    # changing the role keeps the row; removing a row that began today removes it (a correction)
    rows = admin.patch(f"{API}/members/{eva}", json={"groups": [{"group_id": team, "role": "coach"}]}).json()["groups"]
    assert len(rows) == 2 and rows[1]["role"] == "coach"
    assert len(admin.patch(f"{API}/members/{eva}", json={"groups": []}).json()["groups"]) == 1


def test_group_dates_checked(admin, club):
    eva, team = club["ids"]["eva"], club["team"]
    r = admin.patch(
        f"{API}/members/{eva}", json={"groups": [{"group_id": team, "since": "2020-01-01", "until": "2019-01-01"}]}
    )
    assert r.status_code == 400 and r.json()["code"] == "group_until_before_since"
    old = admin.get(f"{API}/members/{eva}").json()["groups"][0]["id"]
    r = admin.patch(
        f"{API}/members/{eva}",
        json={
            "groups": [
                {"id": old, "group_id": team, "since": "2010-03-01", "until": "2015-12-31"},
                {"group_id": team, "since": "2015-06-01"},
            ]
        },
    )
    assert r.status_code == 400 and r.json()["code"] == "group_overlap"
    r = admin.patch(
        f"{API}/members/{eva}",
        json={
            "groups": [
                {"id": old, "group_id": team, "since": "2010-03-01", "until": "2015-12-31"},
                {"group_id": team, "since": "2018-01-01"},
            ]
        },
    )
    assert r.status_code == 200, r.text
    assert admin.get(f"{API}/exports/count", params={"group_id": team, "on": "2017-01-01"}).json()["total"] == 0


# --- review findings -------------------------------------------------------------------------------------------------


def test_statistics_before_first_joining(admin, club):
    st = admin.get(f"{API}/statistics", params={"as_of": "1980-01-01"})
    assert st.status_code == 200 and st.json()["total"] == 0 and st.json()["years"] == []
    assert admin.get(f"{API}/statistics/file", params={"as_of": "1980-01-01"}).status_code == 200


def test_control_characters(admin, club):
    r = admin.patch(f"{API}/members/{club['ids']['eva']}", json={"street": "Weg\x0b1"})
    assert r.status_code == 422
    assert "control" in r.json()["detail"] or "Steuer" in r.json()["detail"]
    # older data (or imports from before) with one: the XLSX still opens, the character is left out
    from app.models import Member

    with db.session(write=True) as s:
        s.get(Member, club["ids"]["eva"]).notes = "x"
        s.get(Member, club["ids"]["eva"]).city = "Bo\x01nn"
    _, r = _export(admin, format="xlsx", columns=["city"], gender="f")
    assert load_workbook(io.BytesIO(r.content)).active["A2"].value == "Bonn"


def test_sheet_titles():
    taken: set[str] = set()
    assert sheets.sheet_title("History", taken) == "History (1)"
    assert sheets.sheet_title("Jo's [team]", taken) == "Jo s  team"
    long = "x" * 40
    assert sheets.sheet_title(long, taken) == "x" * 31
    assert sheets.sheet_title(long, taken) == "x" * 27 + " (2)"


def test_consent_filter_needs_member_right(admin, club):
    _, cash = _account(admin, "kasse", ["treasurer"])
    admin.post(f"{API}/consents/texts", json={"topic": "photos", "content": {"en": {"title": "Photos", "body": "ok"}}})
    assert cash.get(f"{API}/exports/count", params={"consent_topic": "photos"}).status_code == 403
    assert cash.post(f"{API}/exports", json={"columns": ["last_name"], "consent_topic": "photos"}).status_code == 403
    assert cash.get(f"{API}/exports/options").json()["consent_topics"] == []
    assert admin.get(f"{API}/exports/options").json()["consent_topics"] != []


def test_search_text_not_kept_and_mine(admin, club):
    job = admin.post(f"{API}/exports", json={"columns": ["last_name"], "q": "Kern"}).json()
    assert worker.wait(10)
    with db.session() as s:
        assert json.loads(s.get(MemberExport, job["target_id"]).params)["input"]["q"] == ""
    mine = admin.get(f"{API}/exports/mine").json()["items"]
    assert [m["id"] for m in mine] == [job["target_id"]] and mine[0]["ready"] and mine[0]["job"]["status"] == "done"
    r = admin.get(f"{API}/exports/{job['target_id']}/file")
    assert r.status_code == 200 and r.content
    assert admin.get(f"{API}/exports/mine").json()["items"] == []


def test_export_files_not_in_backups(admin, club, tmp_path):
    from app import backup, backupfile
    from app.config import settings

    job = admin.post(f"{API}/exports", json={"columns": ["last_name"]}).json()
    assert worker.wait(10)
    assert any(p.is_file() for p in (settings().data_dir / "files" / ".temporary").iterdir())
    out = tmp_path / "b.tar.gz"
    backup.write_backup(out, None)
    import tarfile

    with tarfile.open(out) as tar:
        names = tar.getnames()
        assert not any(".temporary" in n for n in names)
        db_file = tmp_path / "db.sqlite3"
        db_file.write_bytes(tar.extractfile(backupfile.DB_NAME).read())  # type: ignore[union-attr]
    import sqlite3

    conn = sqlite3.connect(db_file)
    assert conn.execute("SELECT count(*) FROM member_export").fetchone()[0] == 0
    assert conn.execute("SELECT count(*) FROM stored_file").fetchone()[0] == 0
    conn.close()
    assert admin.get(f"{API}/exports/{job['target_id']}/file").status_code == 200


def test_preset_names_unique(admin, club):
    r = admin.put(
        f"{API}/exports/presets",
        json={
            "items": [
                {"key": "federation", "columns": ["gender"]},
                {"name": "Report to the sports federation (birth year, gender, department)", "columns": ["phone"]},
            ]
        },
    )
    assert r.status_code == 409 and r.json()["code"] == "export_preset_duplicate"
    r = admin.put(
        f"{API}/exports/presets",
        json={"items": [{"name": "A", "columns": ["phone"]}, {"name": "a", "columns": ["email"]}]},
    )
    assert r.status_code == 409


def test_one_day_per_file(admin, club):
    # on 1 June 2023 Otto had left: status "current" on that day leaves him out; age never negative
    q = {"on": "2023-06-01"}
    assert admin.get(f"{API}/exports/count", params=q).json()["total"] == 2
    _, r = _export(
        admin, format="csv", columns=["last_name", "age", "status"], on="2010-01-01", status="all", sort="name"
    )
    rows = {row[0]: row for row in _csv(r)[1:]}
    assert rows["Muster"][1] == ""  # born 2015: no age in 2010
    assert rows["Muster"][2] == "joins later"


def test_import_batch_filter(admin, club):
    from app.models import Member

    with db.session(write=True) as s:
        s.get(Member, club["ids"]["eva"]).import_batch = "b1"
    assert admin.get(f"{API}/exports/count", params={"import_batch": "b1"}).json()["total"] == 1


def test_import_refuses_control_characters(admin):
    """Review 2: a control character in an address field is a problem of the row, not a broken XLSX later."""
    import base64

    data = b"Vorname;Nachname;Eintritt;Ort\nEva;Kern;01.01.2020;Bo\x0bnn\nMax;Muster;01.01.2020;Bonn\n"
    r = admin.post(
        f"{API}/members/import/preview",
        json={"file": base64.b64encode(data).decode()},
        headers={"Accept-Language": "en"},
    )
    assert r.status_code == 200, r.text
    rows = {row["line"]: row for row in r.json()["rows"]}
    assert rows[2]["status"] == "problem" and any("control characters" in t for t in rows[2]["texts"])
    assert rows.get(3, {"status": "ok"})["status"] != "problem"


def test_export_order_is_the_member_lists(admin, club):
    """Reviews 7 and 11: the export sorts like the member list (one ORDER), the sort is chosen."""
    for sort in ("name", "member_no", "joined_on", "birth_date"):
        listed = [m["last_name"] for m in admin.get(f"{API}/members", params={"sort": sort}).json()["items"]]
        _, r = _export(admin, format="csv", columns=["last_name"], sort=sort)
        assert [row[0] for row in _csv(r)[1:]] == listed, sort


def test_expired_export_stays_until_housekeeping(admin, club):
    """Review 9: refusing an expired export changes nothing (the refusal rolls back); housekeeping deletes it."""
    from app import exports

    job = admin.post(f"{API}/exports", json={"columns": ["last_name"]}).json()
    assert worker.wait(10)
    old = (datetime.now(UTC) - timedelta(hours=2)).replace(microsecond=0).isoformat()
    with db.session(write=True) as s:
        s.get(MemberExport, job["target_id"]).created_at = old
    for _ in range(2):  # the same answer every time, never a half-deleted state
        assert admin.get(f"{API}/exports/{job['target_id']}/file").status_code == 410
    exports.clean_exports()
    assert admin.get(f"{API}/exports/{job['target_id']}/file").status_code == 404
