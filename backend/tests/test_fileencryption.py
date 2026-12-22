"""A server may keep the club's files without encryption (app/fileencryption.py); the rest stays encrypted."""


from dataclasses import replace

import pytest
from sqlalchemy import select

from app import backup, backupfile, db, fileencryption, filestore, worker
from app import settings as club_settings
from app.config import settings
from app.models import AuditLog, StoredFile
from app.privacy import facts

from .conftest import make_client
from .test_backup import _download, keyed, no_job_left  # noqa: F401
from .test_docexport import PDF, decrypt, export, names, stored
from .test_privacy import _text

PATH = "/api/v1/backup/file-encryption"


def switch(client, encrypted: bool) -> dict:
    r = client.put(PATH, json={"encrypted": encrypted})
    assert r.status_code == 200, r.text
    return r.json()


def raw(file_id: int) -> bytes:
    with db.session() as s:
        return (settings().data_dir / "files" / s.get(StoredFile, file_id).location).read_bytes()


def content(file_id: int) -> bytes:
    with db.session() as s:
        return filestore.read(s.get(StoredFile, file_id))


@pytest.fixture
def asked(monkeypatch) -> list[int]:
    """What the background run was asked to do; the tests then do it themselves."""
    items: list[int] = []
    monkeypatch.setattr(worker, "_put", items.append)
    return items


def test_on_unless_switched_off_and_files_follow_both_ways(admin, asked):
    assert admin.get(PATH).json() == {"encrypted": True, "waiting": 0}
    old = stored("asm_meeting:1", "old.pdf")
    download = stored("payment_file:1", "letters.pdf", temporary=True)
    assert switch(admin, False) == {"encrypted": False, "waiting": 1}  # the prepared download is not counted
    assert asked == [worker._HOUSEKEEP]  # at once, not within the hour
    new = stored("asm_meeting:2", "new.pdf")
    later = stored("payment_file:2", "letters.pdf", temporary=True)
    assert raw(new) == PDF and raw(old).startswith(b"gAAAA")
    fileencryption.follow_setting()
    assert raw(old) == raw(new) == PDF and content(old) == PDF
    assert raw(download).startswith(b"gAAAA") and raw(later).startswith(b"gAAAA")  # downloads always
    assert len([p for p in (settings().data_dir / "files").glob("2*/*")]) == 2  # nothing of before is left
    assert switch(admin, True)["waiting"] == 2
    fileencryption.follow_setting()
    assert raw(old).startswith(b"gAAAA") and raw(new).startswith(b"gAAAA") and content(new) == PDF
    assert admin.get(PATH).json() == {"encrypted": True, "waiting": 0}


def test_a_damaged_file_keeps_nothing_back(admin, asked):
    broken, good = stored("asm_meeting:1", "a.pdf"), stored("asm_meeting:1", "b.pdf")
    with db.session() as s:
        (settings().data_dir / "files" / s.get(StoredFile, broken).location).write_bytes(b"junk")
    switch(admin, False)
    fileencryption.follow_setting()
    assert raw(broken) == b"junk" and raw(good) == PDF
    assert admin.get(PATH).json()["waiting"] == 1


def test_no_file_moves_while_a_backup_runs(admin, asked):
    file_id = stored("asm_meeting:1", "a.pdf")
    switch(admin, False)
    with backup._folder_lock():
        fileencryption.follow_setting()
        assert raw(file_id).startswith(b"gAAAA")
    fileencryption.follow_setting()
    assert raw(file_id) == PDF


def test_only_the_backup_role_and_audited(admin, asked):
    ok = admin.post("/api/v1/admin-users", json={"login": "berta", "name": "B", "password": "long enough pass",
                                                 "roles": ["board"]})
    assert ok.status_code == 200, ok.text
    board = make_client()
    board.post("/api/v1/auth/login", json={"login": "berta", "password": "long enough pass"})
    board.headers["X-Vereinsheim"] = "1"
    assert board.get(PATH).status_code == 403
    assert board.put(PATH, json={"encrypted": False}).status_code == 403
    switch(admin, False)
    with db.session() as s:
        assert s.scalars(select(AuditLog).where(AuditLog.command == "backup_files_update")).one()


def test_the_desktop_app_always_encrypts(admin, monkeypatch, asked):
    switch(admin, False)  # as after restoring a server's backup there
    desktop = replace(settings(), local=True)
    for module in (filestore, fileencryption):
        monkeypatch.setattr(module, "settings", lambda: desktop)
    r = admin.put(PATH, json={"encrypted": False})
    assert r.status_code == 409 and r.json()["code"] == "files_desktop"
    assert raw(stored("asm_meeting:1", "a.pdf")).startswith(b"gAAAA")
    with db.session() as s:
        assert filestore.encrypts(s) and facts.collect(s).files_encrypted


@pytest.mark.parametrize("now", [True, False])
def test_a_restore_keeps_this_servers_choice(keyed, asked, now):  # noqa: F811
    switch(keyed, not now)
    file_id = stored("asm_meeting:1", "a.pdf")
    keyed.post("/api/v1/backup/run", json={})
    assert backup.wait_for_job().ok
    made = keyed.get("/api/v1/backup").json()["backups"][0]
    switch(keyed, now)
    r = keyed.post(f"/api/v1/backup/files/{made['name']}/restore", json={"confirm": made["day"]})
    assert r.status_code == 200, r.text
    assert backup.wait_for_job().ok
    with db.session() as s:
        assert filestore.encrypts(s) is now
    fileencryption.follow_setting()
    assert raw(file_id).startswith(b"gAAAA") is now and content(file_id) == PDF


def test_documents_come_out_the_same_when_they_lie_open(keyed, tmp_path, asked):  # noqa: F811
    stored("asm_meeting:1", "sealed.pdf")
    switch(keyed, False)
    stored("asm_meeting:1", "open.pdf")  # one of each, as while the files are turned over
    files = export(keyed)
    assert [files[n] for n in names(files)] == [PDF, PDF]
    backup.write_backup(tmp_path / "b.tar.gz", None)
    backupfile.extract(tmp_path / "b.tar.gz", None, tmp_path / "unpacked")
    for guide in ("guide.md", "de/guide.md"):
        run = decrypt(guide, tmp_path, tmp_path / "unpacked", ",".join(settings().data_keys))
        assert run.returncode == 0, run.stderr
        found = [p for p in (tmp_path / "out").rglob("*") if p.is_file()]
        assert [p.read_bytes() for p in found] == [PDF, PDF]
        for p in found:
            p.unlink()


def test_the_privacy_notice_follows(admin, asked):
    with db.session() as s:
        assert facts.collect(s).files_encrypted
    switch(admin, False)
    with db.session() as s:
        assert not facts.collect(s).files_encrypted
    on = ("donations", "qualifications", "fees")
    for lang, word, files in (("de", "verschlüsselt", "abgelegte Dateien"), ("en", "encrypted", "stored files")):
        sealed, plain = _text(lang, on=on), _text(lang, on=on, files_encrypted=False)
        assert files in sealed and files not in plain and "{" not in sealed + plain
        said = [part for part in plain.split("\n\n") if word in part]
        assert said and all("IBAN" in part or "backup" in part.lower() or "sicherung" in part.lower()
                            for part in said), said


def test_the_setting_is_on_by_default():
    assert club_settings.FileSettings().encrypted
