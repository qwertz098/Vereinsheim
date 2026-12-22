"""Regression tests for review findings that had none yet (docs/testing.md maps every finding to its test). Each
would fail if its fix were taken out."""

import hashlib
import sqlite3
import threading
import time
from pathlib import Path

import pytest

from app import auth, cli, config, links
from app.auth import Throttle

from .conftest import ADMIN, make_client

ROOT = Path(__file__).parents[2]


# --- step 1 -----------------------------------------------------------------------------------------------------------

def test_set_password_from_the_command_line_ends_sessions_and_enables(admin, monkeypatch, capsys):
    """Step 1: "Passwort vergessen: python -m app.cli set-password" (the way back in without e-mail)."""
    me = admin.get("/api/v1/me").json()["id"]
    other = make_client()
    other.post("/api/v1/auth/login", json={"login": "anna", "password": ADMIN["password"]})
    answers = iter(["a brand new password", "a brand new password"])
    monkeypatch.setattr(cli.getpass, "getpass", lambda _prompt: next(answers))
    assert cli.main(["set-password", "anna"]) == 0
    assert other.get("/api/v1/me").status_code == 401  # every sign-in of the account ended
    fresh = make_client()
    assert fresh.post("/api/v1/auth/login", json={"login": "anna", "password": "a brand new password"}) \
        .json()["id"] == me
    answers = iter(["one long password", "another long password"])
    assert cli.main(["set-password", "anna"]) == 1  # the two entries differ
    answers = iter(["short", "short"])
    assert cli.main(["set-password", "anna"]) == 1
    assert cli.main(["set-password", "nobody"]) == 1
    assert "a brand new password" not in capsys.readouterr().out


def test_at_most_four_password_hashes_at_once(monkeypatch):
    """Step 1: scrypt takes 32 MB per run; a burst of sign-ins runs at most four at once."""
    running, peak, lock = [0], [0], threading.Lock()
    real = hashlib.scrypt

    def counting(*args, **kwargs):
        with lock:
            running[0] += 1
            peak[0] = max(peak[0], running[0])
        time.sleep(0.02)
        try:
            return real(*args, **kwargs)
        finally:
            with lock:
                running[0] -= 1

    monkeypatch.setattr(auth.hashlib, "scrypt", counting)
    threads = [threading.Thread(target=auth.hash_password, args=("long enough pass",)) for _ in range(12)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert 1 < peak[0] <= 4


def test_session_cookie_outside_development_is_host_only_and_secure(client, monkeypatch):
    """Step 1: cookie `__Host-` (only this host, only https), so the public site cannot plant or overwrite it."""
    monkeypatch.setenv("VH_DEV", "0")
    config.settings.cache_clear()
    r = client.post("/api/v1/auth/login", json=ADMIN, headers={"X-Vereinsheim-Site": "admin"})
    assert r.status_code == 200, r.text
    cookie = r.headers["set-cookie"]
    assert cookie.startswith("__Host-vh_session=") and "Secure" in cookie and "Path=/" in cookie
    assert "Domain=" not in cookie


def test_no_access_log_and_no_build_tools_in_the_image():
    """Step 1: no access log (personal links carry their token in the address, which must not end in `docker
    logs`); conventions: the runtime image holds no build tools (`./ci.sh image` checks the built image)."""
    dockerfile = (ROOT / "Dockerfile").read_text()
    cmd = next(line for line in dockerfile.splitlines() if line.startswith("CMD"))
    assert "--no-access-log" in cmd and "--proxy-headers" in cmd
    runtime = dockerfile.split("AS runtime", 1)[1]
    for tool in ("npm", "gcc", "build-essential", "uv sync"):
        assert tool not in runtime, tool


# --- step 3 -----------------------------------------------------------------------------------------------------------

def test_fee_categories_can_be_changed(admin):
    """Step 3: "Kategorien bearbeitbar" (what can be made can be changed and deleted just as easily)."""
    made = admin.post("/api/v1/fees/categories", json={"name": "Kinder", "age_from": 0, "age_to": 17}).json()
    r = admin.put(f"/api/v1/fees/categories/{made['id']}", json={"name": "Kinder und Jugend", "age_from": 0,
                                                                  "age_to": 20})
    assert r.status_code == 200 and r.json()["name"] == "Kinder und Jugend" and r.json()["age_to"] == 20
    admin.post("/api/v1/fees/categories", json={"name": "Rentner"})
    r = admin.put(f"/api/v1/fees/categories/{made['id']}", json={"name": "rentner"})
    assert r.status_code == 409  # names stay unique, whatever the case
    r = admin.put(f"/api/v1/fees/categories/{made['id']}", json={"name": "X", "age_from": 10, "age_to": 5})
    assert r.status_code == 422
    assert admin.delete(f"/api/v1/fees/categories/{made['id']}").status_code == 200
    assert [c["name"] for c in admin.get("/api/v1/fees/categories").json()["items"]] == ["Rentner"]


# --- step 4 -----------------------------------------------------------------------------------------------------------

def test_link_guesses_count_per_ipv6_64_and_the_table_is_bounded(monkeypatch):
    """Step 4: failed link guesses count per address, for IPv6 per /64 (one household's addresses); the table of
    addresses cannot grow without end."""
    a = links._guess_key("2001:db8:1:2::10")
    assert a == links._guess_key("2001:db8:1:2:ffff:1:2:3")
    assert a != links._guess_key("2001:db8:1:3::10")
    assert links._guess_key("192.0.2.1") != links._guess_key("192.0.2.2")
    t = Throttle()
    monkeypatch.setattr(Throttle, "MAX_KEYS", 50)
    for i in range(500):
        t.attempt({f"k{i}": 10})
    assert len(t._hits) <= 51
    # a key over its limit waits; others behind it do not
    for _ in range(3):
        assert t.attempt({"busy": 3}) == 0
    assert t.attempt({"busy": 3}) > 0 and t.attempt({"quiet": 3}) == 0


def test_link_guess_limit_over_http_per_64(admin):
    from fastapi.testclient import TestClient

    from app.main import create_app

    app = create_app()
    one = TestClient(app, client=("2001:db8:1:2::10", 1))
    same_net = TestClient(app, client=("2001:db8:1:2::99", 1))
    other_net = TestClient(app, client=("2001:db8:9:9::10", 1))
    for _ in range(links.GUESS_LIMIT):
        one.post("/api/v1/public/join/page", json={"token": "x" * 43})
    assert same_net.post("/api/v1/public/join/page", json={"token": "x" * 43}).status_code == 429
    assert other_net.post("/api/v1/public/join/page", json={"token": "x" * 43}).status_code == 404


# --- backups ----------------------------------------------------------------------------------------------------------

def test_prune_keeps_manual_backups_30_days_and_never_touches_copied_ones(monkeypatch, tmp_path):
    """Review of the backups: backups made by hand stay 30 days, files copied into the folder by hand and backups
    marked "keep" are never pruned, failed ones get no slot (decisions 2026-12-20, "30 Tage (Empfohlen)")."""
    from datetime import UTC, datetime, timedelta

    from app import backup

    now = datetime.now(UTC)
    made: list[backup.Info] = []

    def info(name, kind, days_old, keep=False, ok=True):
        path = tmp_path / name
        path.write_bytes(b"x")
        made.append(backup.Info(name=name, path=path, created_at=(now - timedelta(days=days_old)).isoformat(),
                                size=1, kind=kind, keep=keep, key_set_at="", schema_version=1,
                                test={"ok": ok}, encrypted=True))

    for d in range(40):
        info(f"nightly-{d}", "nightly", d)
    info("manual-recent", "manual", 29)
    info("manual-old", "manual", 31)
    info("copied-old", "copied", 400)
    info("kept-old", "nightly", 400, keep=True)
    info("failed-new", "nightly", 0.1, ok=False)
    monkeypatch.setattr(backup, "backups", lambda: list(made))
    monkeypatch.setattr(backup, "folder", lambda: tmp_path)
    gone = set(backup.prune(backup.BackupConfig(nightly=True, keep_daily=14, keep_monthly=12)))
    assert "manual-recent" not in gone and "manual-old" in gone
    assert "copied-old" not in gone and "kept-old" not in gone
    assert "failed-new" in gone
    assert (tmp_path / "copied-old").exists() and not (tmp_path / "manual-old").exists()


def test_production_scrypt_cost_is_unchanged():
    """The tests hash with a small scrypt cost (conftest.py); the server keeps N=2^15, r=8, p=1. The dummy hash is
    made when the module is imported, before the tests lower the cost, so it shows the server's parameters."""
    kind, n, r, p, _salt, _digest = auth._DUMMY_HASH.split("$")
    assert (kind, n, r, p) == ("scrypt", "32768", "8", "1")
    source = Path(auth.__file__).read_text(encoding="utf-8")
    assert '_SCRYPT = {"n": 2**15, "r": 8, "p": 1}' in source


def test_file_and_row_are_written_and_deleted_together(client):
    """Step 3: a stored file and its database row go together: a rolled-back write leaves no file behind, a rolled-back
    deletion keeps the file, a committed deletion removes it."""
    from app import db, filestore
    from app.config import settings
    from app.models import StoredFile

    root = settings().data_dir / "files"
    with pytest.raises(RuntimeError), db.session(write=True) as s:
        filestore.store().save(s, "x.pdf", "application/pdf", b"%PDF", encrypt=True, owner="test")
        raise RuntimeError("rolled back")
    assert not [p for p in root.rglob("*") if p.is_file()]
    with db.session(write=True) as s:
        row_id = filestore.store().save(s, "y.pdf", "application/pdf", b"%PDF", encrypt=True, owner="test").id
    (path,) = [p for p in root.rglob("*") if p.is_file()]
    with pytest.raises(RuntimeError), db.session(write=True) as s:
        filestore.delete(s, s.get(StoredFile, row_id))
        raise RuntimeError("rolled back")
    assert path.exists()
    with db.session(write=True) as s:
        filestore.delete(s, s.get(StoredFile, row_id))
    assert not path.exists()


def test_board_sees_possible_duplicates_of_a_sign_up(admin):
    """Step 4: the board sees members with the same name and birth date as a sign-up."""
    from .test_portal import person, sign_up

    known = admin.post("/api/v1/members", json={"first_name": "Mia", "last_name": "Neu", "birth_date": "2014-05-01",
                                                "joined_on": "2020-01-01"}).json()
    sign_up(admin, person=person())
    a = admin.get("/api/v1/portal/applications").json()["items"][0]
    dups = admin.get(f"/api/v1/portal/applications/{a['id']}").json()["possible_duplicates"]
    assert [d["id"] for d in dups] == [known["id"]]


def test_set_password_does_not_lock_the_database_while_asking(admin, monkeypatch):
    """The app keeps running beside the command: it must be able to write while the password is typed."""
    writes = []

    def ask(prompt):
        other = sqlite3.connect(config.settings().db_path, timeout=0.1)
        other.execute("BEGIN IMMEDIATE")  # "database is locked" if the command holds the write lock
        other.rollback()
        other.close()
        writes.append(prompt)
        return "a-new-password-2027"

    monkeypatch.setattr(cli.getpass, "getpass", ask)
    admin.post("/api/v1/admin-users", json={"login": "bert", "password": "old-password-123", "roles": ["board"]})
    assert cli.main(["set-password", "bert"]) == 0
    assert len(writes) == 2
