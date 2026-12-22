"""Backups: format and encryption, snapshot under concurrent writes, retention, Git push, restore, rights, secrets."""

import csv
import io
import json
import os
import sqlite3
import tarfile
import threading
import time
import zipfile
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from app import backup, backupfile, backupgit, db
from app.config import settings
from app.models import AuditLog

from .conftest import delete_member, make_client

KEY = "a long backup passphrase"


@pytest.fixture(autouse=True)
def no_job_left():
    yield
    backup.wait_for_job(30)  # a job of a failed test must not run into the next one


@pytest.fixture
def keyed(admin):
    assert admin.post("/api/v1/backup/key", json={"passphrase": KEY}).status_code == 200
    return admin


def _member(c, first="Eva", **extra):
    body = {"first_name": first, "last_name": "Kern", "joined_on": "2026-01-01", **extra}
    r = c.post("/api/v1/members", json=body)
    assert r.status_code == 200, r.text
    return r.json()["id"]


def _run(c, path="/api/v1/backup/run", **body):
    r = c.post(path, json=body)
    assert r.status_code == 200, r.text
    job = backup.wait_for_job()
    assert not job.running
    return job


# --- format -----------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("size", [0, 1, backupfile.CHUNK - 1, backupfile.CHUNK, backupfile.CHUNK + 1, 3 * 10**6])
def test_encryption_round_trip(size):
    plain = os.urandom(size)
    out = io.BytesIO()
    w = backupfile.EncryptingWriter(out, KEY)
    for i in range(0, size, 70_000):
        w.write(plain[i:i + 70_000])
    w.close()
    raw = out.getvalue()
    assert size < 64 or plain[:64] not in raw
    assert b"".join(backupfile.decrypt_chunks(io.BytesIO(raw), KEY)) == plain


def test_wrong_key_cut_off_and_tampered_files_are_refused():
    out = io.BytesIO()
    w = backupfile.EncryptingWriter(out, KEY)
    w.write(os.urandom(backupfile.CHUNK * 2 + 10))
    w.close()
    raw = out.getvalue()
    with pytest.raises(backupfile.BackupFileError) as e:
        list(backupfile.decrypt_chunks(io.BytesIO(raw), "another passphrase"))
    assert e.value.code == "backup_wrong_key"
    # cut after the first full chunk: every chunk is fine, but the final one is missing
    first = backupfile.HEADER.size + 4 + backupfile.CHUNK + 16
    with pytest.raises(backupfile.BackupFileError) as e:
        list(backupfile.decrypt_chunks(io.BytesIO(raw[:first]), KEY))
    assert e.value.code == "backup_damaged"
    flipped = bytearray(raw)
    flipped[first + 100] ^= 1
    with pytest.raises(backupfile.BackupFileError):
        list(backupfile.decrypt_chunks(io.BytesIO(bytes(flipped)), KEY))
    with pytest.raises(backupfile.BackupFileError):
        list(backupfile.decrypt_chunks(io.BytesIO(raw + b"x"), KEY))


def test_snapshot_is_consistent_while_writing(client, tmp_path):
    """Writers add a row to two tables in one transaction; every snapshot sees both or neither."""
    setup = sqlite3.connect(settings().db_path)
    setup.execute("CREATE TABLE t_a (n INTEGER)")
    setup.execute("CREATE TABLE t_b (n INTEGER)")
    setup.commit()
    setup.close()
    stop = threading.Event()

    def writer():
        conn = sqlite3.connect(settings().db_path, timeout=30)
        n = 0
        while not stop.is_set():
            with conn:
                conn.execute("INSERT INTO t_a VALUES (?)", (n,))
                conn.execute("INSERT INTO t_b VALUES (?)", (n,))
            n += 1
        conn.close()

    threads = [threading.Thread(target=writer) for _ in range(2)]
    for t in threads:
        t.start()
    try:
        counts = []
        for i in range(15):
            snap = tmp_path / f"s{i}.sqlite3"
            backupfile.snapshot(settings().db_path, snap)
            version, integrity = backupfile.check_database(snap)
            assert integrity == "ok"
            conn = sqlite3.connect(snap)
            a, b = (conn.execute(f"SELECT count(*) FROM {t}").fetchone()[0] for t in ("t_a", "t_b"))  # noqa: S608
            conn.close()
            assert a == b
            counts.append(a)
            assert not Path(str(snap) + "-wal").exists()
    finally:
        stop.set()
        for t in threads:
            t.join()
    assert counts[-1] > 0


def test_retention_keeps_14_daily_and_12_monthly():
    start = datetime(2025, 1, 1, 2, 0)
    items = []
    for d in range(500):  # nightly for 500 days, plus a second one on some days
        at = start + timedelta(days=d)
        items.append((f"n{d}", at, False, True))
        if d % 50 == 0 or d == 495:
            items.append((f"m{d}", at + timedelta(hours=10), False, True))
    items.append(("pinned", start, True, True))
    items.append(("failed", start + timedelta(days=499, hours=5), False, False))
    keep = backup.select_keep(items, 14, 12)
    assert "failed" not in keep  # slots only for backups whose test passed
    last = start + timedelta(days=499)
    days = {at.date() for name, at, _, _ in items if name in keep and at > last - timedelta(days=14)}
    assert len(days) == 14
    months = {(at.year, at.month) for name, at, _, _ in items if name in keep}
    assert len(months) == 13  # 12 months plus the pinned one from January 2025
    assert "pinned" in keep
    assert len(keep) == 14 + 12 - 1 + 1  # the current month's newest is also today's backup
    # the newest of a day wins
    assert "m495" in keep and "n495" not in keep


# --- server folder ----------------------------------------------------------------------------------------------------

def test_backup_run_test_and_list(keyed):
    _member(keyed, iban="DE89370400440532013000", account_holder="Eva Kern")
    job = _run(keyed, push=False)
    assert job.ok, job
    ov = keyed.get("/api/v1/backup").json()
    assert len(ov["backups"]) == 1
    b = ov["backups"][0]
    assert b["kind"] == "manual" and b["test"]["ok"] and b["size"] > 0
    assert ov["last_backup"]["ok"]
    assert "a long backup" not in json.dumps(ov)
    path = settings().backup_dir / b["name"]
    assert backupfile.is_encrypted(path)
    assert b"Kern" not in path.read_bytes()
    # download as it is: the same bytes
    r = keyed.get(f"/api/v1/backup/files/{b['name']}")
    assert r.status_code == 200 and r.content == path.read_bytes()
    assert keyed.get("/api/v1/backup/files/..%2F..%2Fvereinsheim.sqlite3").status_code == 404


def test_no_key_no_backup(admin):
    r = admin.post("/api/v1/backup/run", json={})
    assert r.status_code == 409 and r.json()["code"] == "backup_no_key"
    generated = admin.post("/api/v1/backup/key", json={}).json()["passphrase"]
    assert len(generated) >= 30
    assert admin.post("/api/v1/backup/key", json={"passphrase": "short"}).json()["code"] == "weak_backup_key"


def _download(c, kind, **extra):
    r = c.post("/api/v1/backup/downloads", json={"kind": kind, **extra}, headers=extra.pop("headers", {}))
    assert r.status_code == 200, r.text
    job = backup.wait_for_job()
    assert job.ok and job.download, job
    got = c.get(f"/api/v1/backup/downloads/{job.download}")
    assert got.status_code == 200
    assert c.get(f"/api/v1/backup/downloads/{job.download}").status_code == 404  # once
    return got


def test_downloads_plain_encrypted_and_export(keyed):
    _member(keyed, first="=cmd()", iban="DE89370400440532013000", account_holder="Eva Kern")
    enc = _download(keyed, "encrypted")
    assert enc.content.startswith(backupfile.MAGIC)
    r = keyed.post("/api/v1/backup/downloads", json={"kind": "plain"})
    assert r.status_code == 400 and r.json()["code"] == "backup_understood"
    plain = _download(keyed, "plain", understood=True)
    assert plain.headers["content-type"] == "application/gzip"
    with tarfile.open(fileobj=io.BytesIO(plain.content)) as tar:
        names = tar.getnames()
    assert backupfile.DB_NAME in names and names[-1] == "manifest.json"
    keyed.headers["Accept-Language"] = "de"
    export = _download(keyed, "export", understood=True)
    del keyed.headers["Accept-Language"]
    with zipfile.ZipFile(io.BytesIO(export.content)) as z:
        assert "admin_session.csv" not in z.namelist() and "api_token.csv" not in z.namelist()
        raw = z.read("member.csv").decode("utf-8")
        users = z.read("admin_user.csv").decode("utf-8-sig")
    assert raw.startswith("\ufeff")
    rows = list(csv.DictReader(io.StringIO(raw.lstrip("\ufeff")), delimiter=";"))
    assert rows[0]["first_name"] == "'=cmd()"  # no formula in Excel
    assert rows[0]["iban"] == "DE89370400440532013000"
    assert "password_hash" not in users
    # every download is in the audit log, as what it was
    with db.session() as s:
        commands = [a.command for a in s.query(AuditLog)]
    assert {"backup_download_encrypted", "backup_download_plain", "backup_download_export",
            "backup_download_get"} <= set(commands)
    assert not list((settings().data_dir / ".tmp").glob("download-*"))
    assert not settings().backup_dir.exists() or not any(p.name.startswith("download") for p in
                                                          settings().backup_dir.iterdir())


def test_test_restore_notices_another_data_key(keyed, monkeypatch):
    _run(keyed, push=False)
    name = keyed.get("/api/v1/backup").json()["backups"][0]["name"]
    from cryptography.fernet import Fernet

    from app import config, crypto

    other = Fernet.generate_key().decode()
    monkeypatch.setenv("VH_DATA_KEY", other)
    config.settings.cache_clear()
    crypto._fernet.cache_clear()
    result = backup.test_restore(settings().backup_dir / name, KEY)
    assert result["code"] == "backup_test_key_mismatch"


def test_restore_replaces_data_and_keeps_the_state_before(keyed):
    eva = _member(keyed)
    stored = settings().data_dir / "files" / "2026" / "abc-receipt.pdf"
    stored.parent.mkdir(parents=True)
    stored.write_bytes(b"%PDF receipt")
    _run(keyed, push=False)
    stored.unlink()
    (stored.parent / "later.pdf").write_bytes(b"later")
    name = keyed.get("/api/v1/backup").json()["backups"][0]["name"]
    _member(keyed, first="Later")
    delete_member(keyed, eva)
    assert keyed.post(f"/api/v1/backup/files/{name}/restore", json={}).json()["code"] == "backup_confirm"
    day = keyed.get("/api/v1/backup").json()["backups"][0]["day"]
    keyed.patch("/api/v1/backup/settings", json={"hour": 5})  # changed after the backup: stays
    r = keyed.post(f"/api/v1/backup/files/{name}/restore", json={"confirm": day})
    assert r.status_code == 200, r.text
    job = backup.wait_for_job()
    assert job.ok and job.code == "backup_restored", job
    names = [m["first_name"] for m in keyed.get("/api/v1/members").json()["items"]]
    assert names == ["Eva"]
    assert stored.read_bytes() == b"%PDF receipt" and not (stored.parent / "later.pdf").exists()
    listed = keyed.get("/api/v1/backup").json()["backups"]
    before = [b for b in listed if b["kind"] == "before-restore"]
    assert len(before) == 1 and before[0]["keep"]
    with db.session() as s:
        assert s.query(AuditLog).filter(AuditLog.command == "backup_restored").count() == 1
        # entries written after the backup came across: the deletion of Eva and the restore request
        assert s.query(AuditLog).filter(AuditLog.command == "member_delete").count() == 1
        assert s.query(AuditLog).filter(AuditLog.command == "backup_restore").one().target == name
    assert keyed.get("/api/v1/backup").json()["settings"]["hour"] == 5
    assert keyed.get("/api/v1/me").status_code == 200  # the acting sign-in was kept


def test_cli_restore_into_an_empty_data_folder(keyed, tmp_path, monkeypatch, capsys):
    from app import cli, config

    _member(keyed, iban="DE89370400440532013000", account_holder="Eva Kern")
    _run(keyed, push=False)
    file = next(settings().backup_dir.glob("*.vhbak"))
    copy = tmp_path / "copy.vhbak"
    copy.write_bytes(file.read_bytes())
    db._engine.dispose()
    monkeypatch.setenv("VH_DATA_DIR", str(tmp_path / "new"))
    monkeypatch.setenv("VH_BACKUP_PASSPHRASE", KEY)
    config.settings.cache_clear()
    assert cli.main(["test-restore", str(copy)]) == 0
    assert cli.main(["restore", str(copy)]) == 0
    assert cli.main(["restore", str(copy)]) == 1  # data there now: only with --replace
    assert cli.main(["restore", str(copy), "--replace"]) == 0
    c = make_client()
    c.post("/api/v1/auth/login", json={"login": "anna", "password": "correct horse battery"})
    items = c.get("/api/v1/members").json()["items"]
    assert [m["first_name"] for m in items] == ["Eva"]
    iban = c.get(f"/api/v1/members/{items[0]['id']}/bank").json()["iban"]
    assert iban.replace(" ", "") == "DE89370400440532013000"
    monkeypatch.setenv("VH_BACKUP_PASSPHRASE", "not the right one")
    assert cli.main(["restore", str(copy), "--replace"]) == 1


def test_scheduler_runs_once_per_club_day(keyed):
    from zoneinfo import ZoneInfo

    cfg = backup.BackupConfig(nightly=True, hour=2)
    day = datetime(2026, 12, 20, 1, 59, tzinfo=ZoneInfo("Europe/Berlin"))
    assert not backup.nightly_due(day, cfg, {})
    assert backup.nightly_due(day.replace(hour=2), cfg, {})
    assert not backup.nightly_due(day.replace(hour=3), cfg, {"last_success_day": "2026-12-20"})
    assert backup.nightly_due(day.replace(hour=23), cfg, {"last_success_day": "2026-12-19"})
    assert not backup.nightly_due(day.replace(hour=3), backup.BackupConfig(nightly=False), {})
    # a failed attempt is tried again an hour later, not at once
    tried = {"last_attempt": day.replace(hour=2, minute=0).isoformat()}
    assert not backup.nightly_due(day.replace(hour=2, minute=30), cfg, tried)
    assert backup.nightly_due(day.replace(hour=3, minute=0), cfg, tried)
    keyed.patch("/api/v1/backup/settings", json={"hour": 0})
    assert backup.tick()
    job = backup.wait_for_job()
    assert job.ok, job
    assert not backup.tick()  # once a day
    assert keyed.get("/api/v1/backup").json()["backups"][0]["kind"] == "nightly"


# --- git --------------------------------------------------------------------------------------------------------------

def test_push_to_a_bare_repository(keyed, tmp_path, monkeypatch):
    from dulwich.repo import Repo

    remote = tmp_path / "remote.git"
    Repo.init_bare(str(remote), mkdir=True).close()
    r = keyed.patch("/api/v1/backup/settings", json={"repo_url": str(remote), "repo_token": "secret-token-123"})
    assert r.status_code == 200 and r.json()["has_token"] and "secret-token" not in r.text
    test = keyed.post("/api/v1/backup/repo/test").json()
    assert test["ok"] and not test["branch_exists"]
    monkeypatch.setattr(backupgit, "PART", 4096)  # split even the small test backups
    monkeypatch.setattr(backupgit, "STEP", 4096)  # and push in several steps
    _run(keyed, push=True)
    _run(keyed, push=True)
    assert keyed.get("/api/v1/backup").json()["last_repo"]["ok"]
    with Repo(str(remote)) as repo:
        head = repo.refs[b"refs/heads/vereinsheim-backup"]
        commit = repo[head]
        assert commit.parents == []
        tree = repo[repo[commit.tree][b"backups"][1]]
        names = sorted({p.path.decode().split(".part")[0] for p in tree.items()})
        assert names == sorted(b["name"] for b in keyed.get("/api/v1/backup").json()["backups"])
        first = names[0]
        parts = sorted(p.path for p in tree.items() if p.path.decode().startswith(first))
        joined = b"".join(repo[tree[p][1]].data for p in parts)
        assert joined == (settings().backup_dir / first).read_bytes()
    assert keyed.post("/api/v1/backup/repo/test").json()["branch_exists"]


def test_repo_address_and_ssh_key(keyed):
    assert keyed.patch("/api/v1/backup/settings", json={"repo_url": "ftp://x"}).json()["code"] == "repo_bad_url"
    r = keyed.patch("/api/v1/backup/settings", json={"repo_url": "git@github.com:club/backup.git"}).json()
    assert r["repo_auth"] == "ssh"
    assert keyed.post("/api/v1/backup/repo/test").json()["code"] == "repo_no_ssh_key"
    public = keyed.post("/api/v1/backup/ssh-key").json()["ssh_public"]
    assert public.startswith("ssh-ed25519 ") and public.endswith(" vereinsheim-backup")
    ov = keyed.get("/api/v1/backup").json()
    assert ov["settings"]["ssh_public"] == public
    assert "PRIVATE KEY" not in json.dumps(ov)


# --- rights and secrets -----------------------------------------------------------------------------------------------

def test_only_the_backup_role(admin):
    uid = admin.post("/api/v1/admin-users", json={"login": "berta", "password": "long enough pass",
                                                  "roles": ["board", "treasurer", "members", "messages"]}).json()["id"]
    board = make_client()
    board.post("/api/v1/auth/login", json={"login": "berta", "password": "long enough pass"})
    board.headers["X-Vereinsheim"] = "1"
    for method, path in [("get", "/api/v1/backup"), ("post", "/api/v1/backup/run"),
                         ("post", "/api/v1/backup/downloads"), ("post", "/api/v1/backup/key")]:
        r = getattr(board, method)(path, **({"json": {}} if method == "post" else {}))
        assert r.status_code == 403, path
    admin.patch(f"/api/v1/admin-users/{uid}", json={"roles": ["backup"]})
    assert board.get("/api/v1/backup").status_code == 200


def test_no_secrets_in_audit_log(keyed):
    keyed.patch("/api/v1/backup/settings", json={"repo_url": "https://example.org/x.git", "repo_token": "tok-SECRET"})
    keyed.post("/api/v1/backup/key", json={"passphrase": "another SECRET passphrase"})
    with db.session() as s:
        details = " ".join(a.detail + a.target for a in s.query(AuditLog))
        stored = s.get(__import__("app.models", fromlist=["Setting"]).Setting, "backup").value
    assert "SECRET" not in details and "SECRET" not in stored
    assert "SECRET" not in keyed.get("/api/v1/backup").text


# --- review findings -------------------------------------------------------------------------------------------------

def test_download_builds_without_holding_the_write_lock(keyed, monkeypatch):
    gate = threading.Event()
    real = backup.write_backup

    def slow(*args, **kwargs):
        gate.wait(10)
        return real(*args, **kwargs)

    monkeypatch.setattr(backup, "write_backup", slow)
    assert keyed.post("/api/v1/backup/downloads", json={"kind": "encrypted"}).status_code == 200
    # while it builds: other changes go through, and a second build is refused
    started = time.monotonic()
    _member(keyed)
    assert time.monotonic() - started < 3
    assert keyed.post("/api/v1/backup/downloads", json={"kind": "encrypted"}).json()["code"] == "backup_busy"
    gate.set()
    assert backup.wait_for_job().ok


def test_restore_carries_backup_settings_and_rotate_key_reencrypts_them(keyed, monkeypatch):
    from cryptography.fernet import Fernet

    from app import cli, config, crypto

    keyed.patch("/api/v1/backup/settings", json={"repo_url": "https://example.org/x.git", "repo_token": "tok-1"})
    keyed.post("/api/v1/backup/ssh-key")
    old = os.environ["VH_DATA_KEY"]
    monkeypatch.setenv("VH_DATA_KEY", f"{Fernet.generate_key().decode()},{old}")
    config.settings.cache_clear()
    crypto._fernet.cache_clear()
    assert cli.main(["rotate-key"]) == 0
    monkeypatch.setenv("VH_DATA_KEY", os.environ["VH_DATA_KEY"].split(",")[0])
    config.settings.cache_clear()
    crypto._fernet.cache_clear()
    with db.session() as s:
        cfg = backup.load_config(s)
    assert crypto.decrypt(cfg.key_enc) == KEY and crypto.decrypt(cfg.repo_token_enc) == "tok-1"
    assert "PRIVATE KEY" in crypto.decrypt(cfg.ssh_private_enc)


def test_failures_are_recorded_and_retention_waits_for_a_passed_test(keyed, monkeypatch):
    _run(keyed, push=False)
    first = keyed.get("/api/v1/backup").json()["backups"][0]["name"]
    monkeypatch.setattr(backup, "test_restore", lambda *a, **k: backup._result("backup_damaged", ok=False))
    pruned = []
    monkeypatch.setattr(backup, "prune", lambda cfg: pruned.append(1) or [])
    job = _run(keyed, push=False)
    assert not job.ok and job.code == "backup_damaged"
    assert not pruned
    assert backup.read_state()["backup"]["code"] == "backup_damaged"
    assert first in [b["name"] for b in keyed.get("/api/v1/backup").json()["backups"]]
    # a run that cannot even start is recorded too
    monkeypatch.setattr(backup, "make_backup", lambda *a, **k: (_ for _ in ()).throw(OSError("disk full")))
    assert not _run(keyed, push=False).ok
    assert "disk full" in backup.read_state()["backup"]["args"][0]


def test_nightly_failure_is_retried_later(keyed, monkeypatch):
    monkeypatch.setattr(backup, "make_backup", lambda *a, **k: (_ for _ in ()).throw(OSError("nas gone")))
    keyed.patch("/api/v1/backup/settings", json={"hour": 0})
    assert backup.tick()
    assert not backup.wait_for_job().ok
    state = backup.read_state()
    assert "last_success_day" not in state and state["last_attempt"]
    assert not backup.tick()  # not again at once
    state["last_attempt"] = (datetime.now(UTC) - timedelta(hours=2)).isoformat()
    backup._write_json(backup._state_file(), state)
    monkeypatch.undo()
    keyed.patch("/api/v1/backup/settings", json={"hour": 0})
    assert backup.tick()
    assert backup.wait_for_job().ok
    assert backup.read_state()["last_success_day"]
    info = keyed.get("/api/v1/system").json()
    assert info["last_good_backup"] and not info["backup_overdue"]


def test_overdue_banner_for_every_admin(admin):
    info = admin.get("/api/v1/system").json()
    assert info["last_good_backup"] is None and info["backup_overdue"]


def test_restore_failing_half_way_puts_the_files_back(keyed, monkeypatch):
    _member(keyed)
    stored = settings().data_dir / "files" / "2026" / "now.pdf"
    stored.parent.mkdir(parents=True)
    _run(keyed, push=False)
    stored.write_bytes(b"made after the backup")
    backups_before = keyed.get("/api/v1/backup").json()["backups"]
    name, day = backups_before[0]["name"], backups_before[0]["day"]

    def broken(*_):
        raise sqlite3.OperationalError("disk I/O error")

    monkeypatch.setattr(backup, "copy_db", broken)
    keyed.post(f"/api/v1/backup/files/{name}/restore", json={"confirm": day})
    job = backup.wait_for_job()
    assert not job.ok and job.code == "backup_restore_failed"
    assert job.args[0].startswith("vereinsheim-")  # names the backup of the state before
    assert stored.read_bytes() == b"made after the backup"
    assert [m["first_name"] for m in keyed.get("/api/v1/members").json()["items"]] == ["Eva"]


def test_unencrypted_files_are_restored_by_the_command_line_only(keyed, tmp_path):
    plain = tmp_path / "plain.tar.gz"
    backup.write_backup(plain, None)
    root = settings().backup_dir
    root.mkdir(parents=True, exist_ok=True)
    (root / "copied-in.vhbak").write_bytes(plain.read_bytes())
    listed = {b["name"]: b for b in keyed.get("/api/v1/backup").json()["backups"]}
    assert listed["copied-in.vhbak"]["encrypted"] is False
    r = keyed.post("/api/v1/backup/files/copied-in.vhbak/restore",
                   json={"confirm": listed["copied-in.vhbak"]["day"]})
    assert r.status_code == 400 and r.json()["code"] == "backup_not_encrypted"
    keyed.post("/api/v1/backup/files/copied-in.vhbak/test", json={})
    assert backup.wait_for_job().code == "backup_not_encrypted"
    assert backup.test_restore(plain, None, require_encrypted=False)["ok"]


def test_missing_backup_folder_is_not_created(keyed, tmp_path, monkeypatch):
    from app import config

    monkeypatch.setenv("VH_BACKUP_DIR", str(tmp_path / "nas" / "backups"))
    config.settings.cache_clear()
    r = keyed.post("/api/v1/backup/run", json={})
    assert r.status_code == 409 and r.json()["code"] == "backup_dir_missing"
    assert not (tmp_path / "nas").exists()
    assert keyed.get("/api/v1/backup").json()["settings"]["folder_ok"] is False


def test_repo_guards_foreign_head_shrinking_and_passwords(keyed, tmp_path):
    from dulwich.objects import Blob, Commit, Tree
    from dulwich.repo import Repo

    assert keyed.patch("/api/v1/backup/settings",
                       json={"repo_url": "https://u:secret@example.org/x.git"}).json()["code"] == "repo_url_password"
    remote = tmp_path / "remote.git"
    Repo.init_bare(str(remote), mkdir=True).close()
    keyed.patch("/api/v1/backup/settings", json={"repo_url": str(remote)})
    _run(keyed, push=True)
    assert backup.read_state()["repo"]["ok"]
    # somebody else pushed to the branch: refused until confirmed
    with Repo(str(remote)) as repo:
        blob = Blob.from_string(b"other")
        tree = Tree()
        tree.add(b"x", 0o100644, blob.id)
        c = Commit()
        c.tree = tree.id
        c.author = c.committer = b"x <x@x>"
        c.author_time = c.commit_time = 0
        c.author_timezone = c.commit_timezone = 0
        c.message = b"elsewhere"
        for obj in (blob, tree, c):
            repo.object_store.add_object(obj)
        repo.refs[b"refs/heads/vereinsheim-backup"] = c.id
    keyed.post("/api/v1/backup/repo/push", json={})
    job = backup.wait_for_job()
    assert not job.ok and job.code == "repo_foreign_head"
    keyed.post("/api/v1/backup/repo/push", json={"force": True})
    assert backup.wait_for_job().ok
    # far fewer backups than at the last push: ask first
    state = backupgit.State.load(backup._repo_state_file())
    state.files = 10
    state.save(backup._repo_state_file())
    keyed.post("/api/v1/backup/repo/push", json={})
    assert backup.wait_for_job().code == "repo_shrinks"


def test_scrypt_parameters_from_a_file_are_bounded():
    with pytest.raises(backupfile.BackupFileError):
        backupfile.derive_key("x", b"s" * 16, log2_n=20, r=32, p=16)


# --- final review: databases of earlier development states, hashes in the export ------------------------------------

def _older_state() -> None:
    """The database as an image before the qualifications made it: the version says it is current, a table and a column
    are missing."""
    with db.engine().execution_options(sqlite_begin="IMMEDIATE").begin() as conn:
        conn.exec_driver_sql("DROP TABLE qual_reminder")
        conn.exec_driver_sql("ALTER TABLE member DROP COLUMN prev_signed_on")
        conn.exec_driver_sql("PRAGMA user_version = 1")


def test_final_c4_a_database_with_gaps_is_refused_at_the_start(keyed, tmp_path, caplog, capsys):
    from app import cli, migrations

    _member(keyed)
    _older_state()
    with pytest.raises(SystemExit):
        make_client()
    assert "member.prev_signed_on, qual_reminder" in caplog.text and "docs/ops/updates.md" in caplog.text
    assert cli.main(["backup"]) == 2
    assert "earlier development version" in capsys.readouterr().err
    path = settings().db_path
    assert sqlite3.connect(path).execute("SELECT count(*) FROM member").fetchone() == (1,)  # nothing was changed
    db.engine().dispose()
    assert migrations.gaps(path) == ["member.prev_signed_on", "qual_reminder"]


@pytest.mark.parametrize("kind", ["trigger", "index"])
def test_final_d1_a_database_without_a_guard_is_refused(keyed, kind):
    """Triggers and unique indexes came and went inside migration 1 too; without them bookings lose their guard."""
    from app import migrations

    path = settings().db_path
    db.engine().dispose()
    assert migrations.gaps(path) == []
    with sqlite3.connect(path) as conn:
        found = conn.execute("SELECT name FROM sqlite_master WHERE type = ? AND sql IS NOT NULL ORDER BY name", (kind,))
        name = found.fetchall()[0][0]  # read to the end: an open cursor would lock the table
        conn.execute(f"DROP {kind} {name}")
    conn.close()
    assert migrations.gaps(path) == [f"{kind} {name}"]
    with pytest.raises(SystemExit):
        make_client()


def test_final_c4_a_backup_of_an_earlier_state_is_refused(keyed, tmp_path):
    from app.commands import CommandError

    _member(keyed)
    old = tmp_path / "old.vhbak"
    good = tmp_path / "good.vhbak"
    backup.write_backup(good, KEY)
    _older_state()
    backup.write_backup(old, KEY)
    assert backup.test_restore(good, KEY)["ok"]
    result = backup.test_restore(old, KEY)
    assert not result["ok"] and result["code"] == "backup_too_old"
    with pytest.raises(CommandError) as exc:
        backup.restore(old, KEY, KEY)
    assert exc.value.code == "backup_too_old"
    count = sqlite3.connect(settings().db_path).execute("SELECT count(*) FROM member").fetchone()
    assert count == (1,) and [p.name for p in settings().data_dir.glob(".restore*")] == []  # nothing was replaced


def test_final_b3_c12_no_hash_or_secret_in_the_export(keyed):
    """Every column named after a hash, token or secret is left out, or listed here as harmless or encrypted for the
    club itself; tables left out as a whole do not count."""
    harmless = {"asm_item.secret"}  # a secret ballot
    export = _download(keyed, "export", understood=True)
    with zipfile.ZipFile(io.BytesIO(export.content)) as z:
        heads = {n.removesuffix(".csv"): z.read(n).decode("utf-8-sig").split("\r\n")[0].split(",")
                 for n in z.namelist() if n.endswith(".csv")}
    found = {f"{t}.{c}" for t, columns in heads.items() for c in columns
             if any(w in c for w in ("hash", "token", "secret", "password"))}
    assert found == harmless and "fac_facility" in heads
