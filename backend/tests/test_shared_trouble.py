"""The shared folder when something goes wrong: slow or broken transfers, damaged files, two people at once, programs
that end in between. Found by the reviews of 2026-12-22 (docs/testing.md)."""

import hashlib
import json
import os
import sqlite3
import time
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from sqlalchemy import select, update

from app import backup, config, db, filestore, worker
from app.coachpay.models import CpDeclaration
from app.models import AuditLog, Job, MemberDocument, StoredFile
from app.qualifications.models import QualRecord, QualType
from app.shared import core, documents, folder
from tests.sharing import KEY, PDF, Computer, both_changed, cash_entry, files, state, store

NEW_KEY = "quite another key"


def own_backups() -> list[str]:
    return [i.name for i in backup.backups() if i.kind == "before-restore"]


def states(shared: Path) -> list[Path]:
    return sorted((shared / folder.STATES).glob("state-*"))


def fake_head(shared: Path, content: bytes, schema: int = 0) -> folder.State:
    """What somebody who reaches the folder but has no key could put there."""
    head = folder.look(shared).heads[0]
    fake = replace(head, id="deadbeef0000", number=head.number + 1, ancestors=(head.id, *head.ancestors),
                   sha256=hashlib.sha256(content).hexdigest(), size=len(content),
                   schema_version=schema or head.schema_version)
    archive = shared / folder.STATES / f"{fake.stem}.vhbak"
    archive.write_bytes(content)
    archive.with_suffix(".json").write_text(json.dumps({"format": 1, **fake.inside, "sha256": fake.sha256,
                                                        "size": fake.size}))
    return fake


def b_works(two) -> tuple[Computer, Computer]:
    """B has taken over; A was left on and does not know yet."""
    a, b = two
    a.look(later=70)
    b.open()
    assert b.ask("take")["mode"] == "working"
    return a, b


# --- nothing that was entered disappears ------------------------------------------------------------------------------

def test_a_change_while_another_state_is_taken_over_is_not_lost(two, monkeypatch):
    a, b = b_works(two)
    a.add("Arno")
    a.look(later=5)  # told to stop: its last changes are in the folder
    b.on()
    real = backup.unpack

    def slow(*args, **kw):
        out = real(*args, **kw)
        monkeypatch.setattr(backup, "unpack", real)
        b.add("Berta")
        return out

    monkeypatch.setattr(backup, "unpack", slow)
    got = b.look()
    assert "Berta" in b.names()
    assert got["reason"] == "conflict" and got["own_choice"]


def test_nobody_writes_while_the_data_is_replaced(two, monkeypatch):
    a, b = b_works(two)
    a.add("Arno")
    a.look(later=5)
    b.on()
    real, seen = backup.copy_db, []

    def copy(*args):
        assert not worker.running()
        r = b.client.post("/api/v1/members", json={"first_name": "X", "last_name": "Y", "joined_on": "2026-01-01"})
        seen.append((r.status_code, r.json()["code"]))
        real(*args)

    monkeypatch.setattr(backup, "copy_db", copy)
    b.look()
    assert seen == [(409, "shared_replacing")] and b.names() == {"Anna", "Arno"}
    assert worker.running() and core.view.mode == "working"
    b.add("Berta")


def test_the_worker_stops_also_when_a_change_takes_long(two, monkeypatch):
    a, _ = b_works(two)
    a.on()
    assert worker.running()

    def locked(_fn):
        raise core.OperationalError("UPDATE", {}, Exception("database is locked"))

    monkeypatch.setattr(worker, "write", locked)
    with core._turn:
        core.look()
    assert core.view.mode == "reading" and not worker.running()


def test_the_progress_of_a_mailing_counts_as_a_change(two):
    a, b = two
    with db.session(write=True) as s:
        s.add(Job(kind="message", status="running", total=100, done=10, actor="admin:local"))
        s.add(AuditLog(actor="admin:local", command="message_send"))
    a.look(later=20)
    b.open()
    b.ask("take")
    with db.session() as s:
        assert worker.job_out(s.scalars(select(Job)).one()).elsewhere is True  # it may have got further there
    b.add("Berta")
    b.look(later=5)
    a.on()
    with db.session(write=True) as s:  # A sent 30 more before it noticed B
        s.execute(update(Job).values(done=40, status="interrupted", finished_at=folder.now()))
    got = a.look()
    assert got["reason"] == "conflict" and got["own_choice"]


def test_clocks_do_not_make_two_states(two):
    a, b = two
    ahead = (datetime.now(UTC) + timedelta(minutes=30)).isoformat(timespec="seconds")
    with db.session(write=True) as s:
        s.add(Job(kind="message", status="done", created_at=ahead, finished_at=ahead, actor="admin:local"))
        s.add(AuditLog(actor="admin:local", command="test_change"))
    a.look(later=5)
    b.open()
    a.add("Arno")
    a.look(later=5)
    assert b.look()["reason"] == "busy" and b.names() == {"Anna", "Arno"} and own_backups() == []


def test_a_sign_in_alone_makes_no_second_state(two, shared):
    a, b = b_works(two)
    b.add("Berta")
    a.on()
    before = len(states(shared))
    with db.session(write=True) as s:
        s.add(AuditLog(actor="admin:local", command="sign_in"))
    a.look(later=5)
    assert len(states(shared)) == before
    got = b.look(later=5)
    assert (got["mode"], got["choices"]) == ("working", [])


def test_an_overruled_computer_tries_again_to_hand_its_changes_over(two, monkeypatch):
    a, b = b_works(two)
    a.add("Arno")
    with monkeypatch.context() as m:
        m.setattr(folder, "write_state", lambda *_: (_ for _ in ()).throw(OSError(28, "No space left on device")))
        a.look()
    assert core._owed and core.view.mode == "reading"
    a.look()
    assert not core._owed
    b.look()
    assert b.names() == {"Anna", "Arno"}


# --- states that are broken or never arrive ---------------------------------------------------------------------------

def test_a_state_whose_description_cannot_be_written_leaves_no_half(two, shared, monkeypatch):
    a, b = two
    a.add("Arno")
    real = folder.put

    def put(root, path, content):
        if path.name.startswith("state-"):
            raise OSError(28, "No space left on device")
        real(root, path, content)

    with monkeypatch.context() as m:
        m.setattr(folder, "put", put)
        assert a.look(later=5)["unreachable"]
    assert len(states(shared)) % 2 == 0
    core._next_try = 0.0
    a.look(later=5)
    a.close()
    assert b.open().state()["mode"] == "working" and b.names() == {"Anna", "Arno"}


def test_after_a_failure_the_next_attempt_waits(two, monkeypatch):
    a, _ = two
    a.add("Arno")
    tried = []

    def full(*_):
        tried.append(1)
        raise OSError(28, "No space left on device")

    monkeypatch.setattr(folder, "write_state", full)
    a.look(later=5)
    a.look(later=5)
    assert len(tried) == 1 and core._tries == 1


def test_its_own_half_state_is_removed(two, shared, monkeypatch):
    """Switched off between the state and its description."""
    a, _ = two
    a.add("Arno")
    real = folder.put
    with monkeypatch.context() as m:
        m.setattr(folder, "put", lambda root, path, content: (_ for _ in ()).throw(SystemExit)
                  if path.name.startswith("state-") else real(root, path, content))
        m.setattr(folder, "drop_state", lambda *_: None)
        m.setattr(core, "_quiet", lambda: True)
        with pytest.raises(SystemExit):
            core.look()
    a.crash()
    writing = json.loads((a.data / "shared.json").read_text())["writing"]
    half = shared / folder.STATES / f"state-{writing['number']:06d}-{writing['base']}.vhbak"
    assert half.exists()
    assert a.open().state()["mode"] == "working" and not half.exists()


def test_a_half_state_is_waited_for_only_a_while(two, shared):
    a, b = two
    a.add("Arno")
    a.look(later=5)
    half = shared / folder.STATES / "state-000099-aaaaaaaaaaaa.vhbak"
    half.write_bytes(b"half")
    a.add("Arne")
    got = a.look(later=5)
    assert (got["mode"], got["held"]) == ("working", "arriving")  # the page says why nothing goes into the folder
    core._halves[half.stem] = (datetime.now(UTC) - timedelta(minutes=31)).isoformat()
    assert a.look(later=5)["held"] == ""
    a.close()
    assert half.exists()
    b.open()
    assert b.ask("take")["mode"] == "working" and b.names() == {"Anna", "Arno", "Arne"}


def test_old_halves_are_removed(two, shared):
    a, _ = two
    old = shared / folder.STATES / "state-000000-aaaaaaaaaaaa.vhbak"
    old.write_bytes(b"x")
    a.look(later=70)
    assert old.exists()
    os.utime(old, (time.time() - 8 * 86400,) * 2)
    a.look(later=70)
    assert not old.exists()


def test_an_old_state_under_a_new_number_is_refused(two, shared):
    a, b = two
    old = max((shared / folder.STATES).glob("*.vhbak")).read_bytes()
    a.add("Arno")
    a.close()
    fake_head(shared, old)
    got = b.open().state()
    assert (got["mode"], got["reason"]) == ("reading", "damaged")
    a.open()
    assert a.names() == {"Anna", "Arno"}


def test_an_unreadable_state_stops_nobody_who_works(two, shared):
    a, _ = two
    fake_head(shared, b"x" * 5000)
    got = a.look()
    assert (got["mode"], got["held"], len(got["choices"])) == ("working", "damaged", 1) and worker.running()
    a.add("Arno")
    got = a.ask("choose", shown=[got["choices"][0]["id"]])
    assert (got["mode"], got["held"], got["problem"]) == ("working", "", "")
    a.add("Arne")
    assert a.look(later=5)["held"] == ""


def test_a_computer_that_reads_gets_out_of_an_unreadable_state_too(two, shared):
    a, b = two
    a.close()
    bad = fake_head(shared, b"x" * 5000, schema=99999)
    got = b.open().state()
    assert (got["mode"], got["reason"]) == ("reading", "too_new")
    got = b.ask("choose", shown=[bad.id])
    assert got["mode"] == "working"
    assert a.open().state()["reason"] == "busy"


def test_a_damaged_state_is_read_only_once(two, shared, monkeypatch):
    a, _ = two
    fake_head(shared, b"x" * 5000)
    real, tried = backup.unpack, []
    monkeypatch.setattr(backup, "unpack", lambda *args, **kw: (tried.append(1), real(*args, **kw)))
    a.look()
    a.look()
    assert len(tried) == 1


def test_a_task_names_what_is_missing(two, shared):
    a, b = two
    a.add("Arno")
    a.close()
    newest = max((shared / folder.STATES).glob("*.vhbak"))
    whole = newest.read_bytes()
    newest.write_bytes(bytes(len(whole)))  # the right size, not the right content yet
    b.open()
    assert b.ask("take")["problem_code"] == "shared_not_arrived"


def test_a_state_in_a_later_format_asks_for_the_update(two, shared):
    a, b = two
    a.add("Arno")
    a.close()
    side = max((shared / folder.STATES).glob("state-*.json"))
    side.write_text(json.dumps({**json.loads(side.read_text()), "format": 2}))
    assert b.open().state()["reason"] == "too_new"


# --- choosing ---------------------------------------------------------------------------------------------------------

def test_a_state_that_came_later_is_not_thrown_away_unseen(two):
    a, b = both_changed(two)
    shown = [c["id"] for c in a.state()["choices"]]
    b.add("Bruno")
    b.look(later=5)
    got = a.ask("choose", state="", shown=shown)
    assert got["mode"] == "reading" and "new has arrived" in got["problem"]
    assert [c["id"] for c in got["choices"]] != shown
    assert a.ask("choose", state="", shown=[c["id"] for c in got["choices"]])["mode"] == "working"


def test_the_choice_says_how_much_was_changed(two):
    a, b = both_changed(two)
    got = a.state()
    assert got["own_changes"] == 1 and got["choices"][0]["changes"] == 1 and got["choices"][0]["changed_at"]


def test_choosing_a_version_under_another_key(two):
    a, b = b_works(two)
    b.on()
    assert b.client.post("/api/v1/backup/key", json={"passphrase": NEW_KEY}).status_code == 200
    b.add("Berta")
    b.look(later=5)
    a.on()
    a.add("Arno")
    got = a.look(later=5)
    assert got["reason"] == "conflict"
    other = got["choices"][0]["id"]
    assert a.ask("choose", state=other)["problem_code"] == "shared_wrong_key"
    assert a.names() == {"Anna", "Arno"}
    got = a.ask("join", computer="Kasse", passphrase=NEW_KEY)  # takes neither by itself
    assert got["reason"] == "conflict" and a.names() == {"Anna", "Arno"}
    got = a.ask("choose", state=other, passphrase=NEW_KEY)
    assert got["mode"] == "working" and a.names() == {"Anna", "Berta"} and len(own_backups()) == 1


def test_documents_of_the_version_that_does_not_count_leave_the_folder(two, shared):
    a, b = b_works(two)
    b.on()
    cash_entry(b, text="only at B")
    b.look(later=5)
    a.on()
    cash_entry(a, text="only at A")
    assert a.look(later=5)["reason"] == "conflict"
    assert any("only at B" in f for f in files(shared))
    a.ask("choose", state="")
    assert [f for f in files(shared) if "only at" in f] == ["2026/Petty cash/2026-03-12 Receipt 0012 only at A.pdf"]
    b.look()
    b.look()
    a.look(later=70)
    assert len(files(shared)) == 1


# --- who works --------------------------------------------------------------------------------------------------------

def test_two_that_began_in_the_same_second(two, shared):
    a, b = two
    same = core._since
    b.open()
    core._begin_work()
    core._since = same
    folder.say_working(shared, "Vorstand", core.kept.computer_id, same)
    modes = {}
    for _ in range(2):
        modes = {a.look(later=6)["mode"], b.look(later=6)["mode"]}
    assert modes == {"working", "reading"}


@pytest.mark.parametrize("text", ['{"computer": "X", "since": "zzz", "seen": "zzz"}', '{"computer": "X"}', "[", "7"])
def test_a_damaged_note_of_a_computer_blocks_nobody(two, shared, text):
    a, b = two
    a.close()
    (shared / folder.STATES / "working-aaaaaaaaaaaa.json").write_text(text)
    assert b.open().state()["reason"] == "arriving"  # perhaps only half of it is there yet
    core._notes["aaaaaaaaaaaa"] = (datetime.now(UTC) - timedelta(minutes=3)).isoformat()
    assert b.look()["mode"] == "working"


def test_half_a_note_that_somebody_works_is_waited_for(two, shared):
    a, b = two
    note = next((shared / folder.STATES).glob("working-*"))
    whole = note.read_text()
    note.write_text(whole[:20])
    assert b.open().state()["mode"] == "reading"
    note.write_text(whole)
    assert b.look()["reason"] == "busy"


def test_taking_part_does_not_begin_to_work(computers, shared):
    """The other computer's note may still be on its way."""
    a, b = computers
    a.open()
    a.ask("start", computer="Kasse", passphrase=KEY)
    next((shared / folder.STATES).glob("working-*")).unlink()
    b.open()
    got = b.ask("join", computer="Vorstand", passphrase=KEY)
    assert (got["mode"], got["reason"]) == ("reading", "free")


def test_opened_just_before_the_other_ones_note_goes(two):
    a, b = two
    b.open()
    assert b.state()["reason"] == "busy"
    a.close()
    assert b.look()["mode"] == "working"


def test_a_clock_that_is_ahead_is_named(two, shared):
    a, b = two
    ahead = (datetime.now(UTC) + timedelta(minutes=20)).isoformat(timespec="seconds")
    note = next((shared / folder.STATES).glob("working-*"))
    note.write_text(json.dumps({"computer": "Kasse", "since": ahead, "seen": ahead}))
    other = b.open().state()["other"]
    assert other["clock"] is True and other["stale"] is False


# --- setting up and leaving -------------------------------------------------------------------------------------------

def test_leaving_while_the_folder_is_away_is_asked_twice(two, shared, tmp_path):
    a, _ = two
    a.add("Arno")
    shared.rename(tmp_path / "away")
    got = a.ask("leave")
    assert (got["mode"], got["problem_code"]) == ("working", "shared_not_left")
    assert a.ask("leave", anyway=True)["mode"] == "off"


def test_a_start_that_failed_leaves_nothing(computers, shared, monkeypatch):
    a, _ = computers
    a.open()
    cash_entry(a)
    (shared / "2026" / "Petty cash").mkdir(parents=True)
    (shared / "2026" / "Petty cash" / "own.pdf").write_bytes(b"not ours")
    monkeypatch.setattr(folder, "root_of", lambda p: p)
    with monkeypatch.context() as m:
        m.setattr(folder, "write_state", lambda *_: (_ for _ in ()).throw(OSError(28, "No space left on device")))
        got = a.ask("start", computer="Kasse", passphrase=KEY)
    assert got["mode"] == "off" and "No space" in got["problem"]
    assert files(shared) == ["2026/Petty cash/own.pdf"] and not (shared / folder.STATES).exists()


@pytest.mark.parametrize("when", ["before", "after"])
def test_switched_off_while_taking_part_for_the_first_time(computers, monkeypatch, when):
    a, b = computers
    a.open()
    a.add("Anna")
    a.ask("start", computer="Kasse", passphrase=KEY)
    a.close()
    b.open()
    b.add("Berta")
    with monkeypatch.context() as m:
        off = lambda *_a, **_k: (_ for _ in ()).throw(SystemExit)  # noqa: E731
        m.setattr(backup, "unpack", off) if when == "before" else m.setattr(core, "_note_base", off)
        m.setattr(core, "_stop_sharing", lambda **_: None)
        with pytest.raises(SystemExit):
            core.join("Vorstand", KEY)
    b.crash()
    got = b.open().state()
    if when == "before":  # as if it had not been asked for
        assert got["mode"] == "off" and b.names() == {"Berta"}
        assert b.ask("join", computer="Vorstand", passphrase=KEY)["mode"] == "reading"
    else:
        assert got["mode"] == "working"
    assert b.names() == {"Anna"} and len(own_backups()) == 1


@pytest.mark.parametrize("other_things", [False, True])
def test_a_folder_set_up_anew_that_is_still_empty(two, shared, tmp_path, other_things):
    """OneDrive was linked again: its files arrive later. Sharing does not end without a word."""
    a, b = two
    a.close()
    new = tmp_path / "OneDrive-new"
    new.mkdir()
    if other_things:
        (new / "Urlaub.jpg").write_bytes(b"x")
    b.shared = new
    got = b.open().state()
    assert (got["mode"], got["reason"]) == ("reading", "empty")
    if other_things:
        assert b.ask("take")["mode"] == "working"
        b.add("Berta")
        b.look(later=5)
        assert list((new / "Vereinsheim" / folder.STATES).glob("*.vhbak"))
    else:
        (shared / folder.STATES).rename(new / folder.STATES)
        assert b.look()["mode"] == "working"


def test_whatever_is_wrong_with_the_folder_the_app_starts(two, monkeypatch):
    a, b = two
    a.add("Arno")
    a.close()
    with monkeypatch.context() as m:
        m.setattr(backup, "copy_db", lambda *_: (_ for _ in ()).throw(sqlite3.OperationalError("disk I/O error")))
        got = b.open().state()
    assert got["mode"] == "reading" and got["problem_code"] == "shared_folder_failed"
    assert b.look()["mode"] == "working" and b.names() == {"Anna", "Arno"}


def test_a_failure_is_said_until_something_else_is_the_case(two, shared, tmp_path):
    a, _ = two
    a.add("Arno")
    shared.rename(tmp_path / "away")
    assert a.ask("release")["problem_code"] == "shared_not_released"
    assert a.look()["problem_code"] == "shared_not_released"
    (tmp_path / "away").rename(shared)
    got = a.look()
    assert (got["problem_code"], got["unreachable"]) == ("", False)


def test_closing_says_when_the_last_changes_stay_here(two, shared, tmp_path, monkeypatch):
    a, b = two
    a.add("Arno")
    shared.rename(tmp_path / "away")
    a.close()
    assert core.handed_over is False
    (tmp_path / "away").rename(shared)
    a.open()
    a.close()
    assert core.handed_over is True
    a.open()
    monkeypatch.setattr(core, "REACH_SECONDS", 0.05)
    monkeypatch.setattr(core, "_root", lambda: type("Hangs", (), {"is_dir": lambda _s: time.sleep(1)})())
    began = time.monotonic()
    core.on_closing()
    assert core.handed_over is False and time.monotonic() - began < 0.9


def test_a_task_waits_for_a_backup_that_runs(two, monkeypatch):
    a, _ = two
    with backup.folder_lock():
        a.client.post("/api/v1/shared/release", json={})
        time.sleep(0.5)
        assert core.view.busy == "release"
    while core.view.busy:
        time.sleep(0.01)
    assert a.state()["mode"] == "reading" and a.state()["problem"] == ""


# --- documents --------------------------------------------------------------------------------------------------------

def test_one_document_that_cannot_be_written_holds_nothing_up(two, shared, monkeypatch):
    a, b = two
    location = cash_entry(a, text="防" * 100)
    cash_entry(a, text="fine")
    real = folder.put

    def put(root, path, content):
        if "防" in path.name:
            raise OSError(36, "File name too long")
        real(root, path, content)

    with monkeypatch.context() as m:
        m.setattr(folder, "put", put)
        got = a.look(later=5)
    assert got["unsent_count"] == 1 and "防" in got["unsent"][0] and len(files(shared)) == 1
    a.look(later=70)
    assert a.state()["unsent_count"] == 0
    a.close()
    assert b.open().state()["waiting"] == 0 and (b.data / "files" / location).exists()


def test_missing_documents_are_counted_again_after_a_start(two, shared, tmp_path):
    a, b = two
    location = cash_entry(a)
    a.close()
    path = shared / files(shared)[0]
    path.rename(tmp_path / "held")
    assert b.open().state()["waiting"] == 1
    b.crash()
    (tmp_path / "held").rename(path)
    assert b.open().state()["waiting"] == 0
    assert (b.data / "files" / location).exists()
    (b.data / "files" / location).unlink()  # lost here: the folder still has it
    b.look(later=70)
    assert (b.data / "files" / location).exists()


def test_a_lost_list_changes_nothing_of_the_choice(two, shared):
    a, _ = two
    cash_entry(a)
    a.look(later=5)
    before = files(shared)
    (a.data / "shared-documents.json").write_text("{")
    a.add("Arno")
    assert a.look(later=5)["readable"] is True and files(shared) == before


def test_copies_of_documents_go_and_other_files_stay(two, shared):
    a, _ = two
    location = cash_entry(a)
    a.look(later=5)
    path = shared / files(shared)[0]
    renamed, own = path.with_name("renamed.pdf"), path.with_name("own.pdf")
    renamed.write_bytes(PDF)
    own.write_bytes(b"not the club's")
    (shared / "2026" / "elsewhere.pdf").write_bytes(PDF)  # not in a folder of the program
    a.look(later=70)
    assert path.exists() and not renamed.exists() and own.exists()
    renamed.write_bytes(PDF)
    with db.session(write=True) as s:
        filestore.delete(s, s.scalars(select(StoredFile).where(StoredFile.location == location)).one())
        s.add(AuditLog(actor="admin:local", command="test_change"))
    a.look(later=70)
    assert files(shared) == ["2026/Petty cash/own.pdf", "2026/elsewhere.pdf"]
    own.unlink()


def test_a_copy_goes_when_everything_is_encrypted(two, shared):
    a, _ = two
    cash_entry(a)
    a.look(later=5)
    path = shared / files(shared)[0]
    path.with_name("2026-03-12 copy-LAPTOP.pdf").write_bytes(PDF)
    a.ask("", computer="Kasse", readable=False)
    assert files(shared) == []


def test_names_are_compared_like_every_system_writes_them(tmp_path):
    import unicodedata

    docs = documents.Documents(paths={"x": "2026/Barkasse/2026-01-01 Bälle.pdf"})
    path = tmp_path / unicodedata.normalize("NFD", "2026/Barkasse/2026-01-01 Bälle.pdf")
    path.parent.mkdir(parents=True)
    path.write_bytes(b"x")
    assert documents.sweep(tmp_path, docs, {hashlib.sha256(b"x").hexdigest()}) == 0 and path.exists()


def test_what_members_handed_in_is_readable_unless_switched_off(two, shared):
    """Applications, declarations and proofs of qualifications: the club's choice, named by day, kind and person.
    What the club typed (a qualification called like one of our own words) stays as it is."""
    a, _ = two
    now = "2026-03-11T23:30:00Z"  # already the 12th where the club is
    member = a.add("Anna")
    locations = {}
    for owner in ("member", "cp_declaration", "qual_record"):
        locations[owner] = store(f"{owner}:{member if owner == 'member' else 1}", "scan.pdf", PDF + owner.encode())
    with db.session(write=True) as s:
        file = s.scalar(select(StoredFile.id).where(StoredFile.location == locations["member"]))
        s.add(MemberDocument(member_id=member, kind="application", file_id=file, created_at=now))
        s.add(CpDeclaration(id=1, member_id=member, year=2026, declared_on="2026-01-07", recorded_by="x",
                            recorded_at=now))
        s.add(QualType(id=901, name="declaration", created_at=now))
        s.flush()
        s.add(QualRecord(id=1, member_id=member, type_id=901, obtained_on="2025-06-01", created_at=now,
                         updated_at=now))
    a.look(later=5)
    assert files(shared) == ["2025/Qualifications/2025-06-01 declaration Anna Kern.pdf",
                             "2026/Coaches/2026-01-07 Declaration 2026 Anna Kern.pdf",
                             "2026/Members/2026-03-12 Application Anna Kern.pdf"]
    a.ask("", computer="Kasse", readable=False)
    a.look(later=5)
    assert files(shared) == [] and len(list((shared / folder.STATES / "documents").iterdir())) == 3


def test_an_own_file_that_is_open_is_deleted_later(two, monkeypatch):
    a, b = two
    location = cash_entry(a)
    a.look(later=5)
    b.open()
    a.on()
    with db.session(write=True) as s:
        filestore.delete(s, s.scalars(select(StoredFile).where(StoredFile.location == location)).one())
        s.add(AuditLog(actor="admin:local", command="test_change"))
    a.look(later=5)
    b.on()
    real = Path.unlink
    with monkeypatch.context() as m:
        m.setattr(Path, "unlink", lambda p, missing_ok=False: (_ for _ in ()).throw(PermissionError(13, "open"))
                  if p.name == Path(location).name else real(p, missing_ok))
        assert b.look()["reason"] == "busy"
    assert (b.data / "files" / location).exists()
    b.look()
    assert not (b.data / "files" / location).exists()


def test_a_chosen_folder_that_cannot_be_read(computers, monkeypatch):
    a, _ = computers
    a.open()
    monkeypatch.setattr(folder, "root_of", lambda _p: (_ for _ in ()).throw(PermissionError(13, "denied")))
    assert "cannot be reached" in a.state()["folder_problem"]


def test_only_the_computer_that_works_pushes_backups(two, monkeypatch):
    a, b = two
    pushed = []
    monkeypatch.setattr(backup, "push_repo", lambda *_a, **_k: pushed.append(1))
    cfg = backup.load_config
    monkeypatch.setattr(backup, "_read_config", lambda: _with_target(cfg))
    backup.run_backup("manual", push=True)
    assert pushed == [1]
    b.open()
    backup.run_backup("manual", push=True)
    assert pushed == [1]


def _with_target(load) -> backup.BackupConfig:
    with db.session() as s:
        return load(s).model_copy(update={"repo_url": "https://example.org/x.git", "repo_nightly": True})


def test_only_a_look_costs_little(two, monkeypatch):
    """Nothing changed: no copy of the database is made."""
    a, _ = two
    a.look(later=5)
    calls = []
    monkeypatch.setattr(core, "content_of", lambda _p: calls.append(1))
    for _ in range(3):
        a.look(later=5)
    assert calls == []
    assert config.settings().local and state("a", 1).stem == "state-000001-a"
