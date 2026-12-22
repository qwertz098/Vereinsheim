"""The VPN (app/vpn): invitations, the file for WireGuard's container, blocking, restoring. The container is played by
the test (its state file); the real one with a real tunnel is tried by scripts/smoke-vpn.sh."""

import hashlib
import re
import sqlite3
import time
from pathlib import Path

import pytest
from sqlalchemy import select

from app import cli, config, crypto, db
from app.models import AdminUser, AuditLog, Setting
from app.vpn import core
from app.vpn.models import VpnDevice

from .conftest import ADMIN, make_client

API = "/api/v1"


@pytest.fixture
def folder(tmp_path, monkeypatch) -> Path:
    """The volumes shared with the container."""
    for name in ("config", "state"):
        (tmp_path / "vpn" / name).mkdir(parents=True)
    monkeypatch.setenv("VH_VPN_DIR", str(tmp_path / "vpn"))
    monkeypatch.setenv("VH_VPN_ENDPOINT", "verein.example.org:51820")
    monkeypatch.setenv("VH_ADMIN_URL", "https://verein.example.org:8443/admin")
    config.settings.cache_clear()
    return tmp_path / "vpn"


@pytest.fixture
def board(folder):
    client = make_client()
    assert client.post(f"{API}/auth/login", json=ADMIN).status_code == 200
    client.headers["X-Vereinsheim"] = "1"
    return client


def ok(r):
    assert r.status_code == 200, r.text
    return r.json()


def conf(folder: Path) -> str:
    return (folder / "config" / "wg0.conf").read_text()


def peers(folder: Path) -> dict[str, str]:
    """Public key -> address of everybody who may connect."""
    return dict(re.findall(r"\[Peer\]\nPublicKey = (\S+)\nAllowedIPs = (\S+)", conf(folder)))


def value(text: str, key: str) -> str:
    return re.search(rf"^{key} = (.+)$", text, re.M)[1]


def container(folder: Path, *, at: float | None = None, **seen: int) -> None:
    """What run.sh writes: alive, the file in effect, when each public key was last here."""
    digest = hashlib.sha256((folder / "config" / "wg0.conf").read_bytes()).hexdigest()
    lines = [f"at {int(at or time.time())}", f"conf {digest}", *(f"peer {k} {v}" for k, v in seen.items())]
    (folder / "state" / "status").write_text("\n".join(lines) + "\n")


def invite(client, name="Handy", user_id=1) -> dict:
    return ok(client.post(f"{API}/vpn/devices", json={"user_id": user_id, "name": name}))


def second_account(client) -> int:
    return ok(client.post(f"{API}/admin-users", json={"login": "bert", "password": "long enough 1", "roles": ["board"]}
                          ))["id"]


def test_without_the_container_nothing_happens(admin):
    out = ok(admin.get(f"{API}/vpn"))
    assert (out["set_up"], out["running"], out["devices"]) == (False, False, [])
    for call in (("POST", "/vpn/devices", {"user_id": 1, "name": "x"}), ("PATCH", "/vpn/devices/1", {"blocked": True}),
                 ("DELETE", "/vpn/devices/1", None), ("POST", "/vpn/devices/1/renew", None)):
        r = admin.request(call[0], API + call[1], json=call[2])
        assert (r.status_code, r.json()["code"]) == (409, "vpn_not_set_up"), call


def test_an_invitation_fits_the_servers_side(board, folder):
    got = invite(board)
    text = got["config"]
    server = value(conf(folder), "PrivateKey")
    # both ends know each other: the phone's private key belongs to the peer let in, the server's to the one it calls
    assert peers(folder) == {core.public_key(value(text, "PrivateKey")): "10.13.13.2/32"}
    assert value(text, "PublicKey") == core.public_key(server)
    assert (value(text, "Address"), value(text, "DNS")) == ("10.13.13.2/32", "10.13.13.1")
    assert value(text, "AllowedIPs") == "10.13.13.1/32"  # nothing but the server goes through the tunnel
    assert value(text, "Endpoint") == "verein.example.org:51820"
    assert got["qr"].startswith("data:image/png;base64,") and re.fullmatch(r"[a-z0-9-]{1,15}\.conf", got["filename"])
    assert (folder / "config" / "wg0.conf").stat().st_mode & 0o777 == 0o640


def test_no_private_key_stays_behind(board):
    private = value(invite(board)["config"], "PrivateKey")
    with db.session() as s:
        assert private not in "".join(s.scalars(select(Setting.value)))
        entry = s.scalars(select(AuditLog).where(AuditLog.command == "vpn_invite")).one()
    assert private not in entry.detail
    assert private.encode() not in config.settings().db_path.read_bytes()
    assert private not in board.get(f"{API}/vpn").text


def test_the_servers_key_is_encrypted_and_goes_along_with_a_new_data_key(board, folder):
    invite(board)
    server = value(conf(folder), "PrivateKey")
    with db.session() as s:
        stored = s.get(Setting, "vpn").value
    assert server not in stored and "server_key_enc" in stored  # found by keyrotation.py through its name
    assert crypto.decrypt(core.VpnConfig.model_validate_json(stored).server_key_enc) == server


def test_blocking_and_letting_in_again(board, folder):
    first, second = invite(board, "Handy"), invite(board, "Laptop")
    key = core.public_key(value(first["config"], "PrivateKey"))
    container(folder, **{key: 1_790_000_000})
    ok(board.patch(f"{API}/vpn/devices/{first['id']}", json={"blocked": True}))
    assert list(peers(folder).values()) == ["10.13.13.3/32"]
    container(folder)  # it forgets who is not let in; the page does not
    row = next(x for x in ok(board.get(f"{API}/vpn"))["devices"] if x["id"] == first["id"])
    assert row["blocked"] and row["last_seen_at"].startswith("2026-")
    ok(board.patch(f"{API}/vpn/devices/{first['id']}", json={"blocked": False}))
    assert peers(folder)[key] == "10.13.13.2/32"  # the same code works again
    ok(board.delete(f"{API}/vpn/devices/{second['id']}"))
    assert list(peers(folder)) == [key]


def test_a_new_code_ends_the_one_before(board, folder):
    before = invite(board)
    after = ok(board.post(f"{API}/vpn/devices/{before['id']}/renew"))
    assert peers(folder) == {core.public_key(value(after["config"], "PrivateKey")): "10.13.13.2/32"}
    assert value(after["config"], "PrivateKey") != value(before["config"], "PrivateKey")


def test_an_access_goes_with_its_account(board, folder):
    other = second_account(board)
    invite(board, "Berts Handy", other)
    ok(board.patch(f"{API}/admin-users/{other}", json={"disabled": True}))
    assert peers(folder) == {}
    assert ok(board.get(f"{API}/vpn"))["devices"][0]["account_disabled"]
    ok(board.patch(f"{API}/admin-users/{other}", json={"disabled": False}))
    assert len(peers(folder)) == 1
    ok(board.delete(f"{API}/admin-users/{other}"))
    assert peers(folder) == {} and ok(board.get(f"{API}/vpn"))["devices"] == []


def test_an_account_without_a_role_keeps_no_access(board, folder):
    """Who left the board: roles taken away, the account still there (the guided change of the board says so)."""
    other = second_account(board)
    invite(board, "Berts Handy", other)
    ok(board.patch(f"{API}/admin-users/{other}", json={"roles": []}))
    assert peers(folder) == {}
    assert ok(board.get(f"{API}/vpn"))["devices"][0]["account_without_role"]
    ok(board.patch(f"{API}/admin-users/{other}", json={"roles": ["treasurer"]}))
    assert len(peers(folder)) == 1


def test_the_first_access_gets_its_account_and_ends_with_it(board, folder):
    assert cli.main(["vpn-invite", "Berts Handy"]) == 0
    device = ok(board.get(f"{API}/vpn"))["devices"][0]
    other = second_account(board)
    url = f"{API}/vpn/devices/{device['id']}"
    assert board.patch(url, json={"user_id": 999}).status_code == 404
    ok(board.patch(url, json={"user_id": other}))
    assert len(peers(folder)) == 1
    assert board.patch(url, json={"user_id": 1}).json()["code"] == "vpn_has_account"
    ok(board.patch(f"{API}/admin-users/{other}", json={"disabled": True}))
    assert peers(folder) == {}


def test_a_new_code_for_a_blocked_access_works(board, folder):
    """The lost phone was blocked; the new one must get in."""
    lost = invite(board)
    ok(board.patch(f"{API}/vpn/devices/{lost['id']}", json={"blocked": True}))
    new = ok(board.post(f"{API}/vpn/devices/{lost['id']}/renew"))
    assert list(peers(folder)) == [core.public_key(value(new["config"], "PrivateKey"))]


def test_a_restore_does_not_let_in_who_left_since(board, folder, tmp_path):
    other = second_account(board)
    old = tmp_path / "old.sqlite3"
    with sqlite3.connect(config.settings().db_path) as live, sqlite3.connect(old) as copy:
        live.backup(copy)
    invite(board, "Berts Handy", other)
    ok(board.patch(f"{API}/admin-users/{other}", json={"disabled": True}))
    with sqlite3.connect(config.settings().db_path) as live, sqlite3.connect(old) as copy:
        core.carry_over(live, copy)
        assert copy.execute("SELECT user_id, blocked FROM vpn_device").fetchall() == [(other, 1)]


def test_a_refused_change_changes_nothing(board, folder):
    invite(board)
    before = conf(folder)
    assert board.post(f"{API}/vpn/devices", json={"user_id": 99, "name": "x"}).status_code == 404
    assert board.post(f"{API}/vpn/devices", json={"user_id": 1, "name": "a\nb"}).status_code == 422
    assert board.patch(f"{API}/vpn/devices/99", json={"blocked": True}).status_code == 404
    assert conf(folder) == before


def test_the_page_knows_what_is_in_effect(board, folder):
    invite(board)
    assert not ok(board.get(f"{API}/vpn"))["running"]
    container(folder)
    out = ok(board.get(f"{API}/vpn"))
    assert (out["running"], out["in_effect"], out["local_only"]) == (True, True, False)
    invite(board, "Laptop")  # the container has not looked yet
    assert not ok(board.get(f"{API}/vpn"))["in_effect"]
    container(folder, at=time.time() - 300)
    assert not ok(board.get(f"{API}/vpn"))["running"]
    (folder / "state" / "status").write_text("at x\npeer\nconf\n\x00")  # half written, damaged
    assert not ok(board.get(f"{API}/vpn"))["running"]


def test_whatever_the_container_wrote_an_access_can_be_blocked(board, folder):
    """Walk through the whole app (Fable, 2026-12-22): a time no computer knows, or bytes that are no text, in the
    container's file ended the page and the blocking in an error."""
    first = invite(board)
    key = core.public_key(value(first["config"], "PrivateKey"))
    for damaged in (f"at {int(time.time())}\npeer {key} 99999999999999999999\npeer a b c d\n".encode(),
                    f"at {int(time.time())}\npeer {key} ٣٣\n".encode(), b"at 1\npeer \xff\xfe 12\n\x00"):
        (folder / "state" / "status").write_bytes(damaged)
        assert ok(board.get(f"{API}/vpn"))["devices"][0]["last_seen_at"] is None
        ok(board.patch(f"{API}/vpn/devices/{first['id']}", json={"blocked": True}))
        assert peers(folder) == {}
        ok(board.patch(f"{API}/vpn/devices/{first['id']}", json={"blocked": False}))


def test_a_file_that_could_not_be_written_is_written_later(board, folder):
    invite(board)
    (folder / "config").rename(folder / "away")  # the volume is missing for a moment
    invite(board, "Laptop")  # the change itself is not lost
    assert not ok(board.get(f"{API}/vpn"))["in_effect"]
    (folder / "away").rename(folder / "config")
    ok(board.get(f"{API}/vpn"))
    assert len(peers(folder)) == 2


def test_free_numbers_are_used_again_and_the_last_is_the_last(board, folder):
    first = invite(board)
    with db.session(write=True) as s:
        s.add_all(VpnDevice(name=str(n), public_key=str(n), number=n) for n in range(3, 255))
    r = board.post(f"{API}/vpn/devices", json={"user_id": 1, "name": "x"})
    assert (r.status_code, r.json()["code"]) == (409, "vpn_full")
    ok(board.delete(f"{API}/vpn/devices/{first['id']}"))
    assert value(invite(board)["config"], "Address") == "10.13.13.2/32"


def test_the_very_first_access_on_the_command_line(folder, monkeypatch, capsys):
    monkeypatch.delenv("VH_ADMIN_LOGIN")
    config.settings.cache_clear()
    assert cli.main(["vpn-invite", "Annas Handy"]) == 0
    out = capsys.readouterr().out
    assert "█" in out and "https://verein.example.org:8443/admin" in out
    assert list(peers(folder)) == [core.public_key(value(out, "PrivateKey"))]
    with db.session() as s:
        assert s.scalars(select(VpnDevice)).one().user_id is None
    assert cli.main(["vpn-invite", "x", "nobody"]) == 1
    assert cli.main(["vpn-invite", " "]) == 1
    monkeypatch.delenv("VH_VPN_DIR")
    config.settings.cache_clear()
    assert cli.main(["vpn-invite", "x"]) == 2  # says that the VPN is not set up
    assert "compose.vpn.yaml" in capsys.readouterr().err


def test_a_restore_keeps_this_servers_accesses(board, folder, tmp_path):
    """Nobody is shut out by an older backup, and who was blocked since stays blocked."""
    other = second_account(board)
    old = tmp_path / "old.sqlite3"
    with sqlite3.connect(config.settings().db_path) as live, sqlite3.connect(old) as copy:
        live.backup(copy)
        copy.execute("UPDATE admin_user SET id = 77 WHERE id = ?", (other,))  # another number there
        copy.execute("INSERT INTO vpn_device (name, public_key, number, created_at) VALUES ('old', 'old', 9, '')")
    invite(board)
    blocked = invite(board, "Berts Handy", other)
    third = ok(board.post(f"{API}/admin-users", json={"login": "cora", "password": "long enough 1"}))["id"]
    invite(board, "Coras Handy", third)  # the backup does not know this account
    ok(board.patch(f"{API}/vpn/devices/{blocked['id']}", json={"blocked": True}))
    with sqlite3.connect(config.settings().db_path) as live, sqlite3.connect(old) as copy:
        core.carry_over(live, copy)
        rows = copy.execute("SELECT name, user_id, blocked FROM vpn_device ORDER BY number").fetchall()
        assert rows == [("Handy", 1, 0), ("Berts Handy", 77, 1)]
        key = live.execute("SELECT value FROM setting WHERE key = 'vpn'").fetchone()
        assert copy.execute("SELECT value FROM setting WHERE key = 'vpn'").fetchone() == key


def test_a_new_server_takes_the_backups_accesses(board, tmp_path):
    invite(board)
    empty = tmp_path / "empty.sqlite3"
    db.make_engine(empty).dispose()
    with sqlite3.connect(empty) as live, sqlite3.connect(config.settings().db_path) as backup:
        core.carry_over(live, backup)
        assert backup.execute("SELECT count(*) FROM vpn_device").fetchone() == (1,)
        assert backup.execute("SELECT count(*) FROM setting WHERE key = 'vpn'").fetchone() == (1,)


def test_a_restart_writes_the_file_anew(board, folder):
    invite(board)
    before = conf(folder)
    (folder / "config" / "wg0.conf").unlink()  # a new volume
    make_client()
    assert conf(folder) == before


def test_settings_are_checked(monkeypatch):
    for wrong in ("10.13", "8.8.8", "10.13.13.0", "x"):
        monkeypatch.setenv("VH_VPN_CLIENTS", wrong)
        with pytest.raises(config.ConfigError, match="VH_VPN_CLIENTS"):
            config.load()


def test_only_the_board(board):
    with db.session(write=True) as s:
        s.get(AdminUser, 1).roles = "treasurer,members,backup"
    assert board.get(f"{API}/vpn").status_code == 403
