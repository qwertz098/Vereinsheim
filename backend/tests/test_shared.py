"""One club on several computers through a shared folder (app/shared): two data folders, one folder between them."""

import json
import shutil
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from sqlalchemy import select

from app import backup, commands, config, db, filenames, filestore, localdata, worker
from app.models import AuditLog, Job, StoredFile
from app.shared import core, documents, folder
from tests.conftest import drop_later_tables, make_client
from tests.sharing import KEY, PDF, Computer, both_changed, cash_entry, files, state, store, stored_kinds

# --- setting up -------------------------------------------------------------------------------------------------------

def test_nothing_is_shared_without_setting_it_up(computers, shared):
    a, _ = computers
    a.open()
    got = a.state()
    assert (got["mode"], got["folder"], got["found"], got["left"]) == ("off", str(shared), None, False)
    a.add("Anna")
    a.close()
    assert list(shared.iterdir()) == []


def test_starting_needs_a_key_and_an_empty_folder(two, computers, tmp_path, monkeypatch, shared):
    a, _ = two
    assert (shared / "LIES MICH.txt").exists() or (shared / "README.txt").exists()
    c = Computer("Dritter", tmp_path, monkeypatch, shared)
    c.open()
    r = c.client.post("/api/v1/shared/start", json={"computer": "Dritter", "passphrase": "short"})
    assert r.json()["code"] == "weak_backup_key"
    got = c.ask("start", computer="Dritter", passphrase=KEY)
    assert got["mode"] == "off" and "already" in got["problem"]
    assert got["found"]["computer"] == "Kasse"
    a.on()


def test_a_wrong_key_changes_nothing(computers):
    a, b = computers
    a.open()
    a.ask("start", computer="Kasse", passphrase=KEY)
    b.open()
    b.add("Berta")
    got = b.ask("join", computer="Vorstand", passphrase="another key, wrong")
    assert got["mode"] == "off" and "does not open" in got["problem"]
    assert b.names() == {"Berta"}
    b.add("Bruno")  # and goes on working
    assert worker.running()


def test_what_was_on_a_joining_computer_is_backed_up(computers):
    a, b = computers
    a.open()
    a.add("Anna")
    a.ask("start", computer="Kasse", passphrase=KEY)
    b.open()
    b.add("Berta")
    b.ask("join", computer="Vorstand", passphrase=KEY)
    assert b.names() == {"Anna"}
    kept = [i for i in backup.backups() if i.kind == "before-restore"]
    assert len(kept) == 1 and kept[0].keep


def test_a_folder_with_other_things_gets_a_folder_of_its_own(computers, shared):
    (shared / "Urlaub.jpg").write_bytes(b"x")
    a, b = computers
    a.open()
    got = a.ask("start", computer="Kasse", passphrase=KEY)
    assert got["folder"] == str(shared / "Vereinsheim")
    b.open()
    assert b.state()["found"]["computer"] == "Kasse"


def test_the_programs_own_folder_is_refused(computers):
    a, _ = computers
    a.shared = a.data / "backups"
    a.data.mkdir()
    a.shared.mkdir()
    a.open()
    assert "belongs to the program" in a.state()["folder_problem"]


# --- working and reading ----------------------------------------------------------------------------------------------

def test_one_works_the_others_read_and_follow(two):
    a, b = two
    b.open()
    got = b.state()
    assert (got["mode"], got["reason"], got["other"]["computer"]) == ("reading", "busy", "Kasse")
    r = b.client.post("/api/v1/members", json={"first_name": "X", "last_name": "Y", "joined_on": "2026-01-01"})
    assert (r.status_code, r.json()["code"]) == (409, "shared_busy_elsewhere") and "Kasse" in r.text
    assert b.client.get("/api/v1/members").status_code == 200
    assert not worker.running()  # or both would send the same reminder

    a.add("Arno")
    a.look(later=5)
    assert b.on().names() == {"Anna"}
    got = b.look()
    assert b.names() == {"Anna", "Arno"} and got["replaced"] == 1
    b.on()
    core._eager = ""  # a while after opening
    a.close()
    got = b.look()
    assert (got["mode"], got["reason"]) == ("reading", "free")  # nobody works: it is offered, not done
    assert b.ask("take")["mode"] == "working"
    b.add("Berta")
    b.close()
    assert a.open().state()["mode"] == "working"
    assert a.names() == {"Anna", "Arno", "Berta"}


def test_closing_hands_the_last_changes_over(two):
    a, b = two
    a.add("Arno")
    a.close()
    assert not [p for p in (Path(core.kept.folder) / folder.STATES).iterdir() if p.name.startswith("working")]
    assert b.open().state()["mode"] == "working"
    assert b.names() == {"Anna", "Arno"}


def test_a_state_from_before_the_modules_had_their_migration(two, shared):
    """A computer with an earlier installer wrote it: every table, and version 1."""
    from app import db, migrations

    a, b = two
    a.add("Arno")
    with db.engine().execution_options(sqlite_begin="IMMEDIATE").begin() as conn:
        for statement in (*drop_later_tables(), "PRAGMA user_version = 1"):
            conn.exec_driver_sql(statement)
    a.close()
    newest = max((shared / folder.STATES).glob("state-*.json"))
    assert json.loads(newest.read_text())["schema_version"] == 1
    assert b.open().state()["mode"] == "working"
    assert b.names() == {"Anna", "Arno"}
    assert migrations.current_version(db.engine()) == len(migrations.MIGRATIONS)


def test_an_unchanged_database_writes_no_state(two, shared):
    a, b = two
    a.look(later=70)
    before = {p.name for p in (shared / folder.STATES).glob("state-*")}
    a.look(later=70)
    a.close()
    a.open()
    a.close()
    b.open()
    b.close()
    assert {p.name for p in (shared / folder.STATES).glob("state-*")} == before


def test_release_lets_another_work_without_closing(two):
    a, b = two
    a.add("Arno")
    got = a.ask("release")
    assert (got["mode"], got["reason"]) == ("reading", "free")
    assert b.open().state()["mode"] == "working"
    assert b.names() == {"Anna", "Arno"}
    assert a.look()["reason"] == "busy"


def test_taking_over_from_a_computer_left_on(two):
    a, b = two
    a.look(later=70)
    b.open()
    assert b.ask("take")["mode"] == "working"
    b.add("Berta")
    b.look(later=5)
    got = a.look()
    assert (got["mode"], got["reason"], got["other"]["computer"]) == ("reading", "busy", "Vorstand")
    assert not worker.running()
    assert a.look()["mode"] == "reading" and a.names() == {"Anna", "Berta"}
    assert b.look()["mode"] == "working"


def test_taking_over_counts_also_with_a_clock_that_is_slow(two, monkeypatch):
    a, b = two
    root = Path(a.state()["folder"])
    ahead = (datetime.now(UTC) + timedelta(minutes=9)).isoformat(timespec="seconds")
    folder.say_working(root, "Kasse", core.kept.computer_id, ahead)
    core._since = ahead
    b.open()
    b.ask("take")
    assert a.look()["reason"] == "busy"
    assert b.look()["mode"] == "working"


def test_a_crashed_computer_goes_on_and_others_are_told(two):
    a, b = two
    a.add("Arno")
    a.crash()
    b.open()
    got = b.state()
    assert got["reason"] == "busy" and got["other"]["stale"] is False
    b.patch.setattr(core, "STALE_MINUTES", -1)
    assert b.state()["other"]["stale"] is True
    b.close()
    assert a.open().state()["mode"] == "working"
    a.close()
    assert b.open().names() == {"Anna", "Arno"}


def test_the_daily_jobs_wait_for_the_computer_that_works(two):
    _, b = two
    b.open()
    assert core.may_write() is False
    b.ask("take")
    assert core.may_write() is True


# --- two states -------------------------------------------------------------------------------------------------------


def test_two_states_are_never_merged_and_the_person_chooses_this_one(two):
    a, b = both_changed(two)
    r = a.client.post("/api/v1/members", json={"first_name": "X", "last_name": "Y", "joined_on": "2026-01-01"})
    assert r.status_code == 409
    assert "Choose" in a.ask("take")["problem"]
    assert a.ask("choose", state="")["mode"] == "working"
    assert a.names() == {"Anna", "Arno"}
    b.look()
    b.look()
    assert b.names() == {"Anna", "Arno"}
    # the other one is kept where it was made
    kept = [i for i in backup.backups() if i.kind == "before-restore"]
    assert len(kept) == 1
    backup.restore(kept[0].path, KEY, KEY)
    assert b.names() == {"Anna", "Berta"}


def test_or_the_other_one(two):
    a, b = both_changed(two)
    other = a.state()["choices"][0]["id"]
    assert a.ask("choose", state=other)["mode"] == "working"
    assert a.names() == {"Anna", "Berta"}
    assert [i.kind for i in backup.backups()] == ["before-restore"]
    assert b.look()["reason"] == "busy" and b.names() == {"Anna", "Berta"}


def test_what_happens_by_itself_is_no_second_state(two):
    """The daily jobs do on every computer the same, and looking at things writes to the audit log."""
    a, b = two
    a.look(later=70)
    b.open()
    b.ask("take")
    b.add("Berta")
    b.look(later=5)
    a.on()
    with db.session(write=True) as s:
        s.add(AuditLog(actor="system", command="fee_run_create"))
        s.add(AuditLog(actor="admin:local", command="sign_in"))
        s.add(AuditLog(actor="admin:local", command="member_document_file"))
    a.look()
    assert a.look()["reason"] == "busy" and a.names() == {"Anna", "Berta"}


def test_a_sent_message_counts_even_after_its_command(two):
    a, _ = two
    a.look(later=70)
    with db.session() as s:
        assert core.changed_here(s, core.kept) is False
    with db.session(write=True) as s:
        s.add(Job(kind="message", status="done", actor="admin:local", finished_at="2099-01-01T00:00:00+00:00"))
    with db.session() as s:
        assert core.changed_here(s, core.kept) is True


def seen(*states: folder.State, arriving: bool = False) -> folder.Seen:
    return folder.Seen({s.id: s for s in states}, arriving, max((s.number for s in states), default=0))


@pytest.mark.parametrize(("base", "ancestors", "changed", "there", "what", "named"), [
    ("a", [], False, seen(state("a", 1)), "same", []),
    ("a", [], True, seen(state("a", 1)), "same", []),
    ("a", [], False, seen(state("a", 1), state("b", 2, "a")), "adopt", ["b"]),
    ("a", [], True, seen(state("a", 1), state("b", 2, "a")), "conflict", ["b"]),
    ("a", [], False, seen(state("c", 9, "b", "a")), "adopt", ["c"]),  # its own state is long gone
    ("x", [], False, seen(state("c", 9, "b", "a")), "adopt", ["c"]),  # was not chosen; backed up by adopt
    ("b", ["a"], False, seen(state("b", 2, "a"), state("c", 2, "a")), "conflict", ["c"]),
    ("a", [], False, seen(state("a", 1), state("b", 2, "a"), state("c", 2, "a")), "conflict", ["b", "c"]),
    ("c", ["b", "a"], True, seen(state("a", 1)), "same", []),  # an old copy of the folder was brought back
    ("a", [], False, seen(state("a", 1), arriving=True), "arriving", []),
    ("a", [], False, seen(), "empty", []),
])
def test_what_the_folder_means_for_this_computer(base, ancestors, changed, there, what, named):
    got = core.decide(base, ancestors, changed, there)
    assert (got.what, sorted(s.id for s in got.states)) == (what, named)


# --- a slow or missing folder -----------------------------------------------------------------------------------------

def test_a_state_that_is_still_coming(two, shared):
    a, b = two
    a.add("Arno")
    a.close()
    newest = max((shared / folder.STATES).glob("*.vhbak"))
    whole = newest.read_bytes()
    newest.write_bytes(whole[:-10])
    assert b.open().state()["reason"] == "arriving"
    newest.write_bytes(bytes(len(whole)))  # the right size, not yet the right content
    assert b.look()["reason"] == "arriving"
    newest.write_bytes(whole)
    got = b.look()
    assert got["mode"] == "working" and b.names() == {"Anna", "Arno"}  # it waited to work, nobody else does


def test_working_on_while_the_folder_is_away(two, shared, tmp_path):
    a, b = two
    a.close()
    shared.rename(tmp_path / "away")
    got = b.open().state()
    assert (got["mode"], got["reason"]) == ("reading", "offline")
    assert b.ask("take")["mode"] == "working"
    b.add("Berta")
    got = b.look()
    assert got["mode"] == "working" and got["unreachable"]
    assert "could not be written" in b.ask("release")["problem"] and core.view.mode == "working"
    (tmp_path / "away").rename(shared)
    assert b.look(later=5)["unreachable"] is False
    b.close()
    assert a.open().names() == {"Anna", "Berta"}


def test_an_emptied_folder_is_filled_again_only_on_request(two, shared):
    a, _ = two
    a.close()
    shutil.rmtree(shared / folder.STATES)
    a.open()
    assert a.state()["reason"] == "empty"
    a.ask("take")
    a.look(later=5)
    assert list((shared / folder.STATES).glob("*.vhbak"))


def test_a_moved_folder_is_found_again(two, shared, tmp_path):
    a, _ = two
    a.close()
    moved = tmp_path / "Nextcloud"
    shared.rename(moved)
    a.shared = moved
    got = a.open().state()
    assert (got["mode"], got["folder"]) == ("working", str(moved))


def test_a_newer_version_and_a_new_key_are_named(two, shared):
    a, b = two
    r = a.client.post("/api/v1/backup/key", json={"passphrase": "quite another key"})
    assert r.status_code == 200
    a.close()
    got = b.open().state()
    assert got["reason"] == "key"
    assert "does not open" in b.ask("join", computer="Vorstand", passphrase="still wrong one")["problem"]
    got = b.ask("join", computer="Vorstand", passphrase="quite another key")
    assert (got["mode"], got["problem"]) == ("working", "")
    count = len(list((shared / folder.STATES).glob("state-*.json")))
    b.close()
    assert len(list((shared / folder.STATES).glob("state-*.json"))) == count  # nothing changed
    newest = max((shared / folder.STATES).glob("state-*.json"))
    described = json.loads(newest.read_text())
    newest.write_text(json.dumps({**described, "id": described["id"][::-1], "number": 99, "schema_version": 999,
                                  "ancestors": [described["id"], *described["ancestors"]]}))
    name = f"state-000099-{described['id'][::-1]}"
    newest.with_suffix(".vhbak").rename(newest.with_name(name + ".vhbak"))
    newest.rename(newest.with_name(name + ".json"))
    assert a.open().state()["reason"] == "too_new"


# --- cut off in between -----------------------------------------------------------------------------------------------

def test_cut_off_after_writing_a_state(two, monkeypatch):
    a, b = two
    a.add("Arno")
    with monkeypatch.context() as m:
        m.setattr(core, "_settle", lambda fields: (_ for _ in ()).throw(SystemExit))
        m.setattr(core, "_quiet", lambda: True)
        with pytest.raises(SystemExit):
            core.look()
    a.crash()
    got = a.open().state()
    assert (got["mode"], got["reason"]) == ("working", "")  # its own state, not somebody else's


def test_cut_off_while_taking_a_state_over(two, monkeypatch):
    a, b = two
    a.add("Arno")
    a.close()
    with monkeypatch.context() as m:
        m.setattr(core, "_note_base", lambda state, scratch: (_ for _ in ()).throw(SystemExit))
        with pytest.raises(SystemExit):
            b.open()
    worker.shutdown()
    got = b.open().state()
    assert got["mode"] == "working" and b.names() == {"Anna", "Arno"}


# --- documents --------------------------------------------------------------------------------------------------------


def test_receipts_lie_readable_and_reach_the_other_computer(two, shared):
    a, b = two
    location = cash_entry(a)
    cash_entry(a)  # the same name again
    sepa = store("fee_run:1", "sepa-2026.xml", b"<iban/>")
    a.look(later=5)
    found = files(shared)
    assert found[1] == "2026/Petty cash/2026-03-12 Receipt 0012 Bälle neu.pdf" and len(found) == 2
    assert (shared / found[1]).read_bytes() == PDF
    sealed = list((shared / folder.STATES / "documents").iterdir())
    assert len(sealed) == 1 and b"iban" not in sealed[0].read_bytes()
    a.close()
    b.open()
    assert b.state()["waiting"] == 0
    with db.session() as s:
        rows = {r.location: r for r in s.scalars(select(StoredFile))}
        assert filestore.read(rows[location]) == PDF and filestore.read(rows[sepa]) == b"<iban/>"
    assert PDF not in (b.data / "files" / location).read_bytes()  # encrypted on the computer as before


def test_a_changed_or_deleted_file_is_put_back(two, shared):
    a, _ = two
    cash_entry(a)
    a.look(later=5)
    path = shared / files(shared)[0]
    path.write_bytes(b"scribbled")
    a.look(later=70)
    assert path.read_bytes() == PDF
    path.unlink()
    a.look(later=70)
    assert path.read_bytes() == PDF


def test_deleted_documents_leave_the_folder(two, shared):
    a, b = two
    location = cash_entry(a)
    a.look(later=5)
    b.open()
    assert (b.data / "files" / location).exists()
    a.on()
    with db.session(write=True) as s:
        filestore.delete(s, s.scalars(select(StoredFile).where(StoredFile.location == location)).one())
        s.add(AuditLog(actor="admin:local", command="test_change"))
    a.look(later=5)
    assert files(shared) == [] and not (shared / "2026").exists()
    b.look()
    assert not (b.data / "files" / location).exists()


def test_the_switch_encrypts_all_documents(two, shared):
    a, b = two
    cash_entry(a)
    a.look(later=5)
    assert a.ask("", computer="Kasse", readable=False)["readable"] is False
    assert files(shared) == []
    a.close()
    assert b.open().state()["readable"] is False
    assert b.ask("", computer="Büro", readable=True)["computer"] == "Büro"
    assert len(files(shared)) == 1


def test_a_document_that_comes_later(two, shared, tmp_path):
    a, b = two
    location = cash_entry(a)
    a.close()
    path = shared / files(shared)[0]
    path.rename(tmp_path / "later")
    assert b.open().state()["waiting"] == 1
    (tmp_path / "later").rename(path)
    assert b.look()["waiting"] == 0
    assert (b.data / "files" / location).exists()


def test_every_kind_of_file_has_a_place():
    """A new kind of stored file must be put into one of the two sets on purpose."""
    temporary = {"member_export", "fee_requests", "comp_download", "pc_download", "fac_download", "payment_file"}
    owners = stored_kinds()
    assert {"pc_entry", "member", "fee_run", "hp_photo"} <= owners
    assert owners <= documents.READABLE | documents.SEALED | temporary
    assert not documents.READABLE & documents.SEALED and documents.READABLE <= set(filenames.FOLDERS)


def test_names_every_system_takes():
    assert filenames.clean('a/b\\c:d*e?f"g<h>i|j\nk. ') == "a b c d e f g h i j k"
    assert len(filenames.clean("x" * 500)) == 100 and len(filenames.clean("防" * 100).encode()) <= 200


def test_nothing_outside_the_folder(tmp_path):
    with pytest.raises(ValueError):
        documents._inside(tmp_path / "a", "../b")


# --- the rest ---------------------------------------------------------------------------------------------------------

def test_the_folder_shows_no_data_in_clear(two, shared):
    a, _ = two
    a.add("Xaver")
    a.look(later=5)
    for p in (shared / folder.STATES).rglob("*"):
        if p.is_file():
            assert b"Xaver" not in p.read_bytes() and KEY.encode() not in p.read_bytes()
    assert KEY not in (a.data / "shared.json").read_text()


def test_bank_data_can_be_read_on_every_computer(two, tmp_path, monkeypatch, shared):
    """Each computer encrypts with its own data key; every state brings all of them."""
    a, b = two
    a.close()
    b.open()
    c = Computer("Dritter", tmp_path, monkeypatch, shared)
    b.close()
    c.open()
    c.ask("join", computer="Dritter", passphrase=KEY)
    c.close()
    a.open()
    keys = [set(localdata.read_keys(x.data)) for x in (a, b, c)]
    assert keys[0] < keys[2] or keys[0] == keys[2]
    assert localdata.read_keys(a.data)[0] in keys[1] and localdata.read_keys(a.data)[0] in keys[2]


def test_old_states_go(two, shared, monkeypatch):
    a, _ = two
    monkeypatch.setattr(folder, "KEEP_STATES", 3)
    for n in range(5):
        a.add(f"M{n}")
        a.look(later=20)
    assert len(list((shared / folder.STATES).glob("*.vhbak"))) == 3
    assert len(list((shared / folder.STATES).glob("state-*.json"))) == 3


def test_leaving_keeps_the_data_and_the_folder(two, shared):
    a, b = two
    a.add("Arno")
    got = a.ask("leave")
    assert (got["mode"], got["left"]) == ("off", True)
    a.add("Alma")
    assert worker.running()
    a.close()
    assert a.open().state()["mode"] == "off"
    assert b.open().names() == {"Anna", "Arno"} and b.state()["mode"] == "working"
    b.ask("release")
    assert b.ask("leave")["mode"] == "off" and worker.running()


def test_a_restored_backup_goes_to_the_others(two):
    a, b = two
    a.close()
    a.open()
    path = backup.make_backup("manual", KEY)
    a.add("Arno")
    a.look(later=5)
    backup.restore(path, KEY, KEY)
    a.close()
    assert b.open().names() == {"Anna"}


def test_reading_leaves_this_computers_own_things_to_change(two):
    _, b = two
    b.open()
    assert b.client.put("/api/v1/local/password", json={"new_password": "correct horse"}).status_code == 200
    assert b.client.post("/api/v1/backup/run").status_code == 200
    backup.wait_for_job()
    assert b.client.post("/api/v1/backup/key", json={"passphrase": "quite another key"}).status_code == 409
    for cmd in commands.REGISTRY.values():
        assert cmd.name not in core._ALWAYS or cmd.tags[0] in ("backup", "admins"), cmd.name


def test_a_server_has_no_shared_folder(monkeypatch, tmp_path):
    monkeypatch.setenv("VH_SHARED_DIR", str(tmp_path))
    config.settings.cache_clear()
    from tests.conftest import ADMIN

    c = make_client()
    c.post("/api/v1/auth/login", json=ADMIN)
    c.headers["X-Vereinsheim"] = "1"
    assert c.get("/api/v1/shared").json()["folder"] == ""
    for what, body in (("start", {"computer": "x"}), ("join", {"computer": "x", "passphrase": KEY}), ("take", {}),
                       ("release", {}), ("choose", {}), ("leave", {})):
        assert c.post(f"/api/v1/shared/{what}", json=body).status_code in (403, 404), what


def test_what_is_never_readable_there_is_not_swept(two, shared):
    """Only folders of readable kinds are swept: somebody may keep the zip of all documents unpacked beside them."""
    a, _ = two
    cash_entry(a)
    store("fee_run:1", "sepa-2026.xml", b"<iban/>")
    a.look(later=5)
    copy = shared / "2026" / filenames.FOLDERS["fee_run"]["en"] / "copy.xml"
    copy.parent.mkdir(parents=True)
    copy.write_bytes(b"<iban/>")
    a.look(later=70)
    assert copy.exists()
