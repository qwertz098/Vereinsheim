"""A server may keep the club's files without encryption (app/fileencryption.py); the rest stays encrypted."""


import errno
import threading
import time
from dataclasses import replace
from pathlib import Path

import pytest
from sqlalchemy import select

from app import backup, backupfile, crypto, db, fileencryption, filestore, keyrotation, worker
from app import settings as club_settings
from app.config import settings
from app.homepage.content import file_loader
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
    monkeypatch.setattr(worker, "housekeep_if_running", lambda: items.append(worker._HOUSEKEEP))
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


def test_a_moment_of_cleaning_up_does_not_put_it_off(admin, asked):
    file_id = stored("asm_meeting:1", "a.pdf")
    switch(admin, False)
    held = threading.Event()

    def clean() -> None:
        with backup._folder_lock():
            held.set()
            time.sleep(0.2)

    other = threading.Thread(target=clean)
    other.start()
    held.wait()
    fileencryption.follow_setting()
    other.join()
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


def on_disk() -> list[Path]:
    root = settings().data_dir / "files"
    return sorted(p for p in root.rglob("*") if p.is_file())


class Stopped(BaseException):
    """The server is killed here."""


@pytest.mark.parametrize("when", ["before the commit", "after the commit"])
@pytest.mark.parametrize("encrypted", [True, False])
def test_a_stop_half_way_leaves_no_copy_behind(admin, asked, monkeypatch, when, encrypted):
    switch(admin, not encrypted)
    file_id = stored("asm_meeting:1", "a.pdf")
    switch(admin, encrypted)
    with monkeypatch.context() as m:
        # killed: neither the clean-up after a rollback nor the one after the commit runs
        m.setattr(Path, "unlink", lambda *a, **k: None)
        if when == "before the commit":
            m.setattr(filestore, "_to_disk", lambda folder: (_ for _ in ()).throw(Stopped()))
            with pytest.raises(Stopped):
                fileencryption.follow_setting()
        else:
            fileencryption.follow_setting()
    assert len(on_disk()) == 2 and content(file_id) == PDF  # one too many
    fileencryption.follow_setting()
    assert len(on_disk()) == 1 and content(file_id) == PDF
    assert raw(file_id).startswith(b"gAAAA") is encrypted
    assert not (settings().data_dir / filestore.JOURNAL).exists()


def test_a_backup_gets_its_turn_while_files_are_turned(keyed, asked, monkeypatch):  # noqa: F811
    for i in range(12):
        stored(f"asm_meeting:{i}", "a.pdf")
    switch(keyed, False)
    monkeypatch.setattr(fileencryption, "TURN", 0.05)
    real = fileencryption._turn
    monkeypatch.setattr(fileencryption, "_turn", lambda i: (time.sleep(0.05), real(i)))
    run = threading.Thread(target=fileencryption.follow_setting)
    run.start()
    time.sleep(0.1)
    keyed.post("/api/v1/backup/run", json={})
    job = backup.wait_for_job()
    run.join()
    assert job.ok, job.code
    fileencryption.follow_setting()  # what the backup kept back
    assert keyed.get(PATH).json()["waiting"] == 0


def test_a_file_read_while_it_moves_is_found(admin, asked):
    file_id = stored("hp_photo:1", "a.jpg")
    with db.session() as s:
        row = s.get(StoredFile, file_id)
        later = file_loader(row)
    switch(admin, False)
    fileencryption.follow_setting()
    assert later() == PDF and filestore.read(row) == PDF
    on_disk()[0].unlink()  # really gone: still an error
    with pytest.raises(FileNotFoundError):
        later()


def test_a_busy_database_only_delays(admin, asked, monkeypatch):
    file_id = stored("asm_meeting:1", "a.pdf")
    switch(admin, False)
    monkeypatch.setattr(fileencryption, "REST", 0.01)
    real, calls = fileencryption._turn, []

    def turn(i: int) -> None:
        calls.append(i)
        if len(calls) < 3:
            raise fileencryption.OperationalError("BEGIN IMMEDIATE", {}, Exception("database is locked"))
        real(i)

    monkeypatch.setattr(fileencryption, "_turn", turn)
    fileencryption.follow_setting()
    assert len(calls) == 3 and raw(file_id) == PDF


def test_a_full_disk_stops_at_once_and_leaves_no_halves(admin, asked, monkeypatch):
    ids = [stored("asm_meeting:1", f"{i}.pdf") for i in range(3)]
    switch(admin, False)
    tries = []

    def full(self, target) -> None:
        tries.append(target)
        raise OSError(errno.ENOSPC, "No space left on device")

    with monkeypatch.context() as m:
        m.setattr(Path, "replace", full)
        fileencryption.follow_setting()
    assert len(tries) == 1 and len(on_disk()) == 3 and all(content(i) == PDF for i in ids)
    fileencryption.follow_setting()
    assert [raw(i) for i in ids] == [PDF] * 3 and len(on_disk()) == 3


def test_after_a_backup_or_restore_the_worker_is_asked(keyed, asked):  # noqa: F811
    stored("asm_meeting:1", "a.pdf")
    keyed.post("/api/v1/backup/run", json={})
    backup.wait_for_job()
    time.sleep(0.2)
    assert asked == []  # nothing waits
    switch(keyed, False)
    asked.clear()
    keyed.post("/api/v1/backup/run", json={})
    backup.wait_for_job()
    end = time.monotonic() + 5
    while not asked and time.monotonic() < end:
        time.sleep(0.02)
    assert asked == [worker._HOUSEKEEP]


def test_the_real_worker_turns_them_over(admin):
    file_id = stored("asm_meeting:1", "a.pdf")
    switch(admin, False)
    assert worker.wait()
    assert raw(file_id) == PDF
    worker.shutdown()


def test_a_stopped_worker_is_neither_started_nor_left_with_work(admin):
    """The end of a backup asks for the housekeeping, also while the server is stopping."""
    worker.shutdown()
    worker.housekeep_if_running()
    assert not worker.running() and worker.wait(0)
    held, go = threading.Event(), threading.Event()
    worker._HOUSEKEEPING.append(slow := lambda: (held.set(), go.wait(5)))
    try:
        worker.start()
        assert held.wait(5)
        worker._put(worker._HOUSEKEEP)  # asked just before the stop
        stop = threading.Thread(target=worker.shutdown)
        stop.start()
        while not worker._stop.is_set():
            time.sleep(0.01)
        worker.housekeep_if_running()  # and just after it
        go.set()
        stop.join()
    finally:
        worker._HOUSEKEEPING.remove(slow)
    assert not worker.running() and worker.wait(0)  # nothing is left in the queue


def test_the_notice_says_encrypted_only_after_the_last_file(admin, asked):
    switch(admin, False)
    stored("asm_meeting:1", "a.pdf")
    switch(admin, True)
    with db.session() as s:
        assert not facts.collect(s).files_encrypted
    fileencryption.follow_setting()
    with db.session() as s:
        assert facts.collect(s).files_encrypted


def test_key_rotation_and_deletion_with_files_of_both_kinds(admin, asked):
    sealed = stored("asm_meeting:1", "a.pdf")
    switch(admin, False)
    lying_open, gone = stored("asm_meeting:1", "b.pdf"), stored("asm_meeting:1", "c.pdf")
    keyrotation.rotate()
    assert crypto.decrypt_bytes(raw(sealed)) == PDF and raw(lying_open) == PDF
    with db.session(write=True) as s:
        filestore.delete(s, s.get(StoredFile, gone))
        filestore.delete(s, s.get(StoredFile, sealed))
    fileencryption.follow_setting()
    assert len(on_disk()) == 1
