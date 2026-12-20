"""Roles with rights: each command needs a right, roles grant rights, the server checks sessions and tokens."""

import json

from app import roles
from app.commands import REGISTRY
from app.main import load_commands

from .conftest import make_client

PW = "long enough pass"


def _account(admin, login: str, role_list: list[str]):
    uid = admin.post("/api/v1/admin-users", json={"login": login, "password": PW, "roles": role_list}).json()["id"]
    c = make_client()
    assert c.post("/api/v1/auth/login", json={"login": login, "password": PW}).status_code == 200
    c.headers["X-Vereinsheim"] = "1"
    return uid, c


def test_every_command_has_a_known_right(client):
    load_commands()
    for cmd in REGISTRY.values():
        assert cmd.right in roles.RIGHTS, cmd.name
    assert REGISTRY["member_list"].right == "members.read"
    assert REGISTRY["member_update"].right == "bank.write"  # the handler lets the treasurer change bank data only
    assert REGISTRY["member_create"].right == "members"
    assert REGISTRY["job_get"].right == roles.ANY
    assert REGISTRY["message_send"].right == "messages"
    assert REGISTRY["setup_apply"].right == "club"
    assert REGISTRY["admission_waive"].right == "fees"
    assert REGISTRY["mail_mailbox_create"].right == "club" and REGISTRY["mail_status"].right == "club"
    assert REGISTRY["message_settings_update"].right == "club"
    assert REGISTRY["member_cancel"].right == "members" and REGISTRY["member_documents"].right == "members.read"
    assert REGISTRY["member_bank_get"].right == "bank"
    assert REGISTRY["fee_run_create"].right == "fees"
    assert REGISTRY["club_look_update"].right == "club"
    assert REGISTRY["me"].right == roles.ANY
    assert roles.right_for("something_new", True) == "club"  # unknown tags: board only


def test_first_admin_has_every_role(admin):
    me = admin.get("/api/v1/me").json()
    assert me["roles"] == list(roles.ROLES)
    assert set(me["rights"]) == set(roles.RIGHTS)


def test_treasurer_reads_members_but_cannot_change_them(admin):
    member = admin.post("/api/v1/members", json={"first_name": "Eva", "last_name": "Kern",
                                                 "joined_on": "2026-01-01"}).json()["id"]
    _, cash = _account(admin, "kasse", ["treasurer"])
    me = cash.get("/api/v1/me").json()
    assert me["roles"] == ["treasurer"] and "fees" in me["rights"] and "members" not in me["rights"]
    assert cash.get("/api/v1/members").status_code == 200
    assert cash.get(f"/api/v1/members/{member}/bank").status_code == 200
    assert cash.get("/api/v1/fees/runs").status_code == 200
    r = cash.patch(f"/api/v1/members/{member}", json={"city": "Bonn"})
    assert r.status_code == 403 and r.json()["code"] == "forbidden"
    # bank data, yes (Kristian: "Bankdaten ändern, Rest lesen")
    r = cash.patch(f"/api/v1/members/{member}", json={"account_holder": "Eva Kern", "iban": "DE89370400440532013000"})
    assert r.status_code == 200, r.text
    assert cash.post("/api/v1/members", json={"first_name": "X", "last_name": "Y",
                                              "joined_on": "2026-01-01"}).status_code == 403
    assert cash.patch("/api/v1/club/look", json={"name": "X"}).status_code == 403
    assert cash.get("/api/v1/admin-users").status_code == 403
    assert cash.get("/api/v1/portal/applications").status_code == 403


def test_messages_role_sees_no_bank_data(admin):
    member = admin.post("/api/v1/members", json={"first_name": "Eva", "last_name": "Kern",
                                                 "joined_on": "2026-01-01"}).json()["id"]
    _, msg = _account(admin, "post", ["messages"])
    assert msg.get("/api/v1/members").status_code == 200
    assert msg.get(f"/api/v1/members/{member}/bank").status_code == 403
    assert msg.get("/api/v1/fees/runs").status_code == 403


def test_nobody_without_roles_does_anything_but_their_account(admin):
    _, none = _account(admin, "leer", [])
    assert none.get("/api/v1/me").json()["rights"] == []
    assert none.patch("/api/v1/me", json={"name": "Leer"}).status_code == 200
    assert none.get("/api/v1/members").status_code == 403
    assert none.get("/api/v1/system").status_code == 200


def test_role_changes_are_audited_with_names(admin):
    uid, _ = _account(admin, "kasse", ["treasurer"])
    r = admin.patch(f"/api/v1/admin-users/{uid}", json={"roles": ["treasurer", "members"]})
    assert r.json()["roles"] == ["treasurer", "members"]
    from app import db
    from app.models import AuditLog

    with db.session() as s:
        rows = [r for r in s.query(AuditLog).filter(AuditLog.command == "admin_roles", AuditLog.target == str(uid))]
    assert [json.loads(r.detail)["roles"] for r in rows] == [["treasurer"], ["treasurer", "members"]]
    assert admin.patch(f"/api/v1/admin-users/{uid}", json={"roles": ["kaiser"]}).status_code == 422


def test_last_board_role_stays(admin):
    me = admin.get("/api/v1/me").json()["id"]
    r = admin.patch(f"/api/v1/admin-users/{me}", json={"roles": ["treasurer"]})
    assert r.status_code == 409 and r.json()["code"] == "last_board"
    uid, other = _account(admin, "berta", ["board"])
    assert other.patch(f"/api/v1/admin-users/{me}", json={"roles": ["backup"]}).status_code == 200
    # now berta is the only board member: neither she nor anybody can take it from her
    assert other.patch(f"/api/v1/admin-users/{uid}", json={"roles": []}).json()["code"] == "last_board"
    assert admin.get("/api/v1/admin-users").status_code == 403  # anna is no longer board


def test_tokens_carry_roles_never_more_than_the_owner(admin):
    _, cash = _account(admin, "kasse", ["treasurer"])
    assert cash.post("/api/v1/api-tokens", json={"name": "x", "roles": ["board"]}).json()["code"] == "roles_not_yours"
    token = cash.post("/api/v1/api-tokens", json={"name": "skript"}).json()
    assert token["roles"] == ["treasurer"]
    bot = make_client()
    bot.headers["Authorization"] = f"Bearer {token['token']}"
    assert bot.get("/api/v1/fees/runs").status_code == 200
    assert bot.get("/api/v1/admin-users").status_code == 403
    # own tokens only, the board sees all
    assert [t["name"] for t in cash.get("/api/v1/api-tokens").json()["items"]] == ["skript"]
    reader = admin.post("/api/v1/api-tokens", json={"name": "lesen", "roles": ["members"]}).json()
    bot2 = make_client()
    bot2.headers["Authorization"] = f"Bearer {reader['token']}"
    assert bot2.get("/api/v1/members").status_code == 200
    assert bot2.get("/api/v1/fees/runs").status_code == 403
    assert bot2.get("/api/v1/me").json()["rights"] == sorted(roles.rights_of(["members"]))
    assert len(admin.get("/api/v1/api-tokens").json()["items"]) == 2
    assert cash.delete(f"/api/v1/api-tokens/{reader['id']}").status_code == 404
