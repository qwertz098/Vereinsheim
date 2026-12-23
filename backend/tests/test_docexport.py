"""Every stored file is encrypted, and all documents can be taken out readable (app/docexport.py, app/filenames.py)."""

import csv
import io
import re
import sqlite3
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest
from sqlalchemy import select

from app import backup, backupfile, cli, crypto, db, docexport, fileencryption, filenames, filestore
from app.config import settings
from app.models import AuditLog, StoredFile

from .conftest import make_client
from .sharing import stored_kinds
from .test_backup import _download, keyed, no_job_left  # noqa: F401
from .test_documents import accepted
from .test_homepage import data_url, jpeg, ok, upload

PDF = b"%PDF-1.7 a paper"
PATH = "/api/v1/backup/downloads"
GUIDES = Path(__file__).parents[2] / "docs"


def stored(owner: str, name: str, data: bytes = PDF, **kw) -> int:
    with db.session(write=True) as s:
        return filestore.store().save(s, name, "application/pdf", data, owner, **kw).id


def unpacked(content: bytes) -> dict[str, bytes]:
    with zipfile.ZipFile(io.BytesIO(content)) as z:
        assert z.testzip() is None
        return {n: z.read(n) for n in z.namelist()}


def names(files: dict[str, bytes]) -> list[str]:
    return sorted(n for n in files if n not in ("index.csv", "README.txt"))


def export(client, lang="en") -> dict[str, bytes]:
    client.headers["Accept-Language"] = lang
    try:
        return unpacked(_download(client, "documents", understood=True).content)
    finally:
        del client.headers["Accept-Language"]


def test_every_file_is_encrypted_pictures_too(admin):
    admin.patch("/api/v1/club/modules", json={"homepage": True, "training": True})
    photo = upload(admin)
    ok(admin.post("/api/v1/training/exercises", json={"title": "Rolle", "picture": data_url(jpeg())}))
    date_ = ok(admin.post("/api/v1/homepage/events", json={"title": "Fest", "start_date": "2026-07-01"}))
    ok(admin.post(f"/api/v1/homepage/events/{date_['id']}/attachments", json={
        "file": data_url(PDF, "application/pdf"), "name": "Plan.pdf"}))
    with db.session() as s:
        rows = list(s.scalars(select(StoredFile)))
        assert {r.owner.partition(":")[0] for r in rows} == {"hp_photo", "tr_exercise", "hp_event"}
        for r in rows:
            raw = (settings().data_dir / "files" / r.location).read_bytes()
            assert r.encrypted and raw.startswith(b"gAAAA"), r.owner
    # and still served as they were
    shown = admin.get(f"/api/v1/homepage/photos/{photo['id']}/file?size=large")
    assert shown.status_code == 200 and shown.content.startswith(b"\xff\xd8")


def test_documents_come_out_readable(keyed):  # noqa: F811
    accepted(keyed)
    first, second = stored("fee_run:99", "sepa.xml", b"<a/>"), stored("fee_run:98", "sepa.xml", b"<b/>")
    stored("payment_file:1", "letters.pdf", temporary=True)  # a prepared download is no document
    refused = keyed.post(PATH, json={"kind": "documents"})
    assert refused.status_code == 400 and refused.json()["code"] == "backup_understood"
    files = export(keyed, "de")
    year = filenames_year()
    application = next(n for n in files if n.startswith(f"{year}/Mitglieder/"))
    assert re.fullmatch(r"\d{4}/Mitglieder/\d{4}-\d\d-\d\d Aufnahmeantrag Mia Neu\.pdf", application)
    assert files[application].startswith(b"%PDF")
    sepa = [n for n in names(files) if "/SEPA-Dateien/" in n]  # the same name twice: both are there
    assert sorted(files[n] for n in sepa) == [b"<a/>", b"<b/>"] and first != second
    assert len(names(files)) == 3
    table = list(csv.DictReader(io.StringIO(files["index.csv"].decode("utf-8-sig")), delimiter=";"))
    assert sorted(r["Datei"] for r in table) == names(files)
    assert "NICHT verschlüsselt" in files["README.txt"].decode()
    with db.session() as s:
        assert "backup_download_documents" in {a.command for a in s.scalars(select(AuditLog))}
    assert not list((settings().data_dir / ".tmp").iterdir())


def filenames_year() -> str:
    with db.session() as s:
        return filenames.day_of(s.scalars(select(StoredFile.created_at)).first())[:4]


def test_an_unreadable_file_is_named_and_keeps_nothing_back(keyed):  # noqa: F811
    stored("asm_meeting:1", "good.pdf")
    for name in ("gone.pdf", "broken.pdf", "swapped.pdf"):
        stored("asm_meeting:1", name)
    with db.session() as s:
        at = {r.name: settings().data_dir / "files" / r.location for r in s.scalars(select(StoredFile))}
    at["gone.pdf"].unlink()
    at["broken.pdf"].write_bytes(b"gAAAA nonsense")
    at["swapped.pdf"].write_bytes(crypto.encrypt_bytes(b"something else"))
    keyed.post(PATH, json={"kind": "documents", "understood": True})
    job = backup.wait_for_job()
    assert not job.ok and job.code == "docexport_unreadable" and job.args == ["1", "3"] and job.download
    files = unpacked(keyed.get(f"{PATH}/{job.download}").content)
    assert [Path(n).name for n in names(files)] == [f"{filenames_day()} good.pdf"]
    note = files["README.txt"].decode()
    assert all(n in note for n in ("gone.pdf", "broken.pdf", "swapped.pdf")) and "good.pdf" not in note
    assert "(files/2" in note  # where to look for it


def filenames_day() -> str:
    with db.session() as s:
        return filenames.day_of(s.scalars(select(StoredFile.created_at)).first())


def test_the_day_is_the_clubs_not_the_servers(keyed):  # noqa: F811
    """Shortly after midnight it is still the day before in UTC, which the database keeps."""
    file = stored("asm_meeting:1", "night.pdf")
    with db.session(write=True) as s:
        s.get_one(StoredFile, file).created_at = "2026-12-31T23:30:00+00:00"
    files = export(keyed)
    [name] = names(files)
    assert name.startswith("2027/") and Path(name).name == "2027-01-01 night.pdf"
    [row] = csv.reader(io.StringIO(files["index.csv"].decode("utf-8-sig")).readlines()[1:])
    assert row[1] == "2027-01-01"


def test_only_the_backup_role_takes_documents_out(admin):
    r = admin.post("/api/v1/admin-users", json={"login": "berta", "name": "B", "password": "long enough pass",
                                                "roles": ["board"]})
    assert r.status_code == 200, r.text
    board = make_client()
    board.post("/api/v1/auth/login", json={"login": "berta", "password": "long enough pass"})
    board.headers["X-Vereinsheim"] = "1"
    assert board.post(PATH, json={"kind": "documents", "understood": True}).status_code == 403


def test_every_kind_has_a_folder_and_a_query_that_runs(admin):
    assert set(filenames.FOLDERS) == set(filenames._QUERIES)
    conn = sqlite3.connect(settings().db_path)
    try:
        for kind in [*filenames.FOLDERS, "unheard_of"]:  # nothing to be found: day and name of the file itself
            row = filenames.Row(1, "2026/x", f"{kind}:7", "Scan.PDF", 1, "", True, "2026-05-04T10:00:00")
            for lang in ("de", "en"):
                folder = filenames.FOLDERS.get(kind, filenames.OTHER)[lang]
                assert filenames.readable(conn, row, lang) == f"2026/{folder}/2026-05-04 Scan.pdf"
    finally:
        conn.close()


def test_every_kind_of_stored_file_has_a_folder():
    temporary = {"member_export", "fee_requests", "comp_download", "pc_download", "fac_download", "payment_file",
                 "payment_import"}
    assert stored_kinds() - temporary == set(filenames.FOLDERS)


@pytest.mark.parametrize(("text", "name"), [("../../etc/passwd", ".. .. etc passwd"), ('a:b*?"<>|c', "a b c"),
                                            ("Ende. ", "Ende"), ("x" * 300, "x" * 100)])
def test_names_fit_every_system(text, name):
    assert filenames.clean(text) == name


def test_names_that_differ_only_in_case_stay_apart():
    assert filenames.unique("2026/A/b.pdf", "x", {"2026/a/b.pdf"}) == "2026/A/b (2d7116).pdf"
    assert filenames.unique("2026/v1.0/b", "x", {"2026/v1.0/b"}) == "2026/v1.0/b (2d7116)"


def test_a_failed_export_leaves_nothing(admin, tmp_path, monkeypatch):
    stored("asm_meeting:1", "a.pdf")

    def broken(*_):
        raise RuntimeError

    monkeypatch.setattr(filenames, "readable", broken)
    with pytest.raises(RuntimeError):
        docexport.write(tmp_path / "x.zip", settings().db_path, settings().data_dir / "files", "en")
    assert not (tmp_path / "x.zip").exists()


def test_the_command_line_exports_too(admin, tmp_path, capsys):
    stored("asm_meeting:1", "a.pdf")
    out = tmp_path / "all.zip"
    assert cli.main(["export-documents", str(out), "de"]) == 0
    assert "1 Dateien" in capsys.readouterr().out
    assert out.stat().st_mode & 0o077 == 0  # only for its owner
    assert any("/Versammlungen/" in n for n in unpacked(out.read_bytes()))
    with db.session() as s:
        assert [a.command for a in s.scalars(select(AuditLog).where(AuditLog.actor == "cli"))] \
            == ["backup_download_documents"]
    assert cli.main(["export-documents", str(out)]) == 1  # never over a file that is there
    assert cli.main(["export-documents", str(tmp_path / "nowhere" / "x.zip")]) == 1


def decrypt(guide: str, tmp_path: Path, folder: Path, key: str) -> subprocess.CompletedProcess:
    text = (GUIDES / guide).read_text()
    script = tmp_path / "decrypt_files.py"
    script.write_text(text[text.index("# decrypt_files.py"):].partition("\n```")[0])
    return subprocess.run(  # noqa: S603 - our own script; getpass reads standard input when there is no terminal
        [sys.executable, "-W", "ignore", str(script), str(folder), str(tmp_path / "out")], input=key + "\n",
        capture_output=True, text=True, timeout=60, start_new_session=True)


@pytest.mark.parametrize("guide", ["guide.md", "de/guide.md"])
def test_the_guides_script_reads_the_documents_without_vereinsheim(admin, tmp_path, guide):
    broken = stored("asm_meeting:1", "Kaputt.pdf")  # a damaged one first: the others come out all the same
    stored("asm_meeting:1", "Protokoll.pdf")
    stored("payment_file:1", "letters.pdf", temporary=True)
    data, key = settings().data_dir, ",".join(settings().data_keys)
    with db.session() as s:
        (data / "files" / s.get(StoredFile, broken).location).write_bytes(b"junk")
    backup.write_backup(tmp_path / "b.tar.gz", None)
    backupfile.extract(tmp_path / "b.tar.gz", None, tmp_path / "unpacked")
    for folder in (data, tmp_path / "unpacked"):
        run = decrypt(guide, tmp_path, folder, key)
        assert run.returncode == 0 and "1 files decrypted, 1 not" in run.stdout, run.stderr
        found = [p for p in (tmp_path / "out").rglob("*") if p.is_file()]
        assert [p.name for p in found] == ["2 Protokoll.pdf"] and found[0].read_bytes() == PDF
        assert found[0].stat().st_mode & 0o077 == 0
        found[0].unlink()
    for folder, wrong, says in ((data, "typo", "not a VH_DATA_KEY"), (tmp_path, key, "no vereinsheim.sqlite3")):
        run = decrypt(guide, tmp_path, folder, wrong)
        assert run.returncode and says in run.stderr and "Traceback" not in run.stderr


def test_files_that_lie_open_are_encrypted_later(admin):
    file_id = stored("hp_photo:1", "photo.jpg", b"a picture")
    gone = stored("hp_photo:2", "photo.jpg", b"another")
    root = settings().data_dir / "files"
    with db.session(write=True) as s:  # as they were stored before every file was encrypted
        for i in (file_id, gone):
            row = s.get(StoredFile, i)
            row.encrypted = False
            (root / row.location).write_bytes(b"a picture")
        before = s.get(StoredFile, file_id).location
        (root / s.get(StoredFile, gone).location).unlink()
    fileencryption.follow_setting()
    with db.session() as s:
        row = s.get(StoredFile, file_id)
        assert row.encrypted and filestore.read(row) == b"a picture"
        assert b"picture" not in (root / row.location).read_bytes() and not (root / before).exists()
        assert not s.get(StoredFile, gone).encrypted  # missing: stays as it is, and keeps nothing back
        kept = row.location
    fileencryption.follow_setting()
    with db.session() as s:
        assert s.get(StoredFile, file_id).location == kept


def test_a_bad_place_in_the_database_keeps_nothing_back(admin, tmp_path):
    bad = stored("asm_meeting:1", "bad.pdf")
    stored("asm_meeting:1", "good.pdf")
    with db.session(write=True) as s:
        s.get(StoredFile, bad).location = "../../etc/passwd"
    done = docexport.write(tmp_path / "x.zip", settings().db_path, settings().data_dir / "files", "en")
    assert done.files == 1 and len(done.unreadable) == 1


def test_a_document_deleted_meanwhile_is_not_missing(admin, tmp_path):
    snap = tmp_path / "snap.sqlite3"
    with db.session(write=True) as s:
        row = filestore.store().save(s, "a.pdf", "application/pdf", PDF, "asm_meeting:1")
    backupfile.snapshot(settings().db_path, snap)
    with db.session(write=True) as s:
        filestore.delete(s, s.get(StoredFile, row.id))
    files = settings().data_dir / "files"
    assert docexport.write(tmp_path / "x.zip", snap, files, "en", deleted=lambda i: i == row.id).unreadable == []
    assert len(docexport.write(tmp_path / "x.zip", snap, files, "en").unreadable) == 1


def test_no_export_without_room(keyed, monkeypatch):  # noqa: F811
    stored("asm_meeting:1", "a.pdf")
    monkeypatch.setattr(docexport, "space", lambda _: 10**18)
    keyed.post(PATH, json={"kind": "documents", "understood": True})
    job = backup.wait_for_job()
    assert job.code == "docexport_no_room" and not job.download
    assert not list((settings().data_dir / ".tmp").iterdir())


def test_the_preview_of_a_picture_stays_out(admin, tmp_path):
    admin.patch("/api/v1/club/modules", json={"homepage": True})
    upload(admin, caption="Sommerfest")
    steps = []
    docexport.write(tmp_path / "x.zip", settings().db_path, settings().data_dir / "files", "de",
                    lambda *step: steps.append(step))
    found = names(unpacked((tmp_path / "x.zip").read_bytes()))
    assert len(found) == 1 and found[0].endswith(" Sommerfest.jpg") and steps == [(1, 1)]


def test_names_show_no_other_order():
    assert filenames.clean("rechnung\u202egpj.exe") == "rechnunggpj.exe"


def test_the_zip_uses_the_clubs_day_and_leaves_the_clubs_words_alone(admin, tmp_path):
    admin.patch("/api/v1/club/modules", json={"homepage": True})
    date_ = ok(admin.post("/api/v1/homepage/events", json={"title": "receipt", "start_date": "2026-07-01"}))
    ok(admin.post(f"/api/v1/homepage/events/{date_['id']}/attachments", json={
        "file": data_url(PDF, "application/pdf"), "name": "Plan.pdf"}))
    late = stored("fee_run:99", "sepa.xml", b"<a/>")
    with db.session(write=True) as s:
        s.get(StoredFile, late).created_at = "2026-12-31T23:30:00+00:00"  # already the new year in the club
    docexport.write(tmp_path / "x.zip", settings().db_path, settings().data_dir / "files", "de")
    found = names(unpacked((tmp_path / "x.zip").read_bytes()))
    assert "2027/SEPA-Dateien/2027-01-01 sepa.xml" in found
    assert any(n.startswith("2026/Termine/2026-07-01 receipt") for n in found), found
