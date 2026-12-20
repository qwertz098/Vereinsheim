from app.commands import REGISTRY
from tests.conftest import ADMIN, make_client


def test_login_and_me(admin):
    r = admin.get("/api/v1/me")
    assert r.status_code == 200
    assert r.json()["login"] == "anna"


def test_cookie_flags(client):
    r = client.post("/api/v1/auth/login", json=ADMIN)
    cookie = r.headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=strict" in cookie


def test_wrong_password(client):
    r = client.post("/api/v1/auth/login", json={"login": "anna", "password": "nope nope nope"})
    assert r.status_code == 401
    assert r.json()["code"] == "bad_login"


def test_unknown_login_same_answer(client):
    r = client.post("/api/v1/auth/login", json={"login": "nobody", "password": "nope nope nope"})
    assert r.status_code == 401
    assert r.json()["code"] == "bad_login"


def test_throttle(client):
    for _ in range(5):
        client.post("/api/v1/auth/login", json={"login": "anna", "password": "wrong password"})
    r = client.post("/api/v1/auth/login", json=ADMIN)
    assert r.status_code == 429
    assert r.json()["code"] == "too_many_attempts"


def test_needs_sign_in(client):
    r = client.get("/api/v1/me")
    assert r.status_code == 401
    assert r.json()["code"] == "unauthenticated"


def test_german_error(client):
    r = client.get("/api/v1/me", headers={"Accept-Language": "de-DE"})
    assert r.json()["detail"] == "Bitte anmelden."


def test_csrf_header_required_for_changes(client):
    client.post("/api/v1/auth/login", json=ADMIN)
    r = client.patch("/api/v1/me", json={"name": "Anna"})
    assert r.status_code == 403
    assert r.json()["code"] == "csrf"
    r = client.patch("/api/v1/me", json={"name": "Anna"}, headers={"X-Vereinsheim": "1"})
    assert r.status_code == 200


def test_admin_only_from_admin_networks():
    from fastapi.testclient import TestClient

    from app.main import create_app

    outside = TestClient(create_app(), client=("203.0.113.9", 4000))
    assert outside.post("/api/v1/auth/login", json=ADMIN).status_code == 404
    assert outside.get("/api/v1/me").status_code == 404
    assert outside.get("/api/v1/public/club/look").status_code == 200


def test_admin_not_on_public_site(client):
    r = client.post("/api/v1/auth/login", json=ADMIN, headers={"X-Vereinsheim-Site": "public"})
    assert r.status_code == 404
    client.post("/api/v1/auth/login", json=ADMIN)
    assert client.get("/api/v1/me", headers={"X-Vereinsheim-Site": "public"}).status_code == 404
    assert client.get("/api/v1/me", headers={"X-Vereinsheim-Site": "admin"}).status_code == 200


def test_logout(admin):
    assert admin.post("/api/v1/auth/logout").status_code == 200
    assert admin.get("/api/v1/me").status_code == 401


def test_api_token(admin):
    r = admin.post("/api/v1/api-tokens", json={"name": "excel import"})
    assert r.status_code == 200
    token = r.json()["token"]
    assert token.startswith("vh_")
    bot = make_client()
    r = bot.get("/api/v1/me", headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 200
    # tokens need no CSRF header
    r = bot.patch("/api/v1/me", json={"name": "Bot"}, headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 200
    listed = admin.get("/api/v1/api-tokens").json()["items"]
    assert listed[0]["last_used_at"] and "token" not in listed[0]
    assert admin.delete(f"/api/v1/api-tokens/{listed[0]['id']}").status_code == 200
    assert bot.get("/api/v1/me", headers={"Authorization": f"Bearer {token}"}).status_code == 401


def test_admin_users(admin):
    r = admin.post("/api/v1/admin-users", json={"login": "bernd", "password": "short"})
    assert r.json()["code"] == "weak_password"
    r = admin.post("/api/v1/admin-users", json={"login": "bernd", "password": "long enough pass"})
    assert r.status_code == 200
    bernd = r.json()["id"]
    assert admin.post("/api/v1/admin-users", json={"login": "BERND", "password": "long enough pass"}).status_code == 409
    other = make_client()
    assert other.post("/api/v1/auth/login", json={"login": "bernd", "password": "long enough pass"}).status_code == 200
    assert admin.patch(f"/api/v1/admin-users/{bernd}", json={"disabled": True}).status_code == 200
    assert other.get("/api/v1/me").status_code == 401
    assert admin.delete(f"/api/v1/admin-users/{bernd}").status_code == 200
    assert admin.delete(f"/api/v1/admin-users/{bernd}").status_code == 404


def test_last_admin_stays(admin):
    me = admin.get("/api/v1/me").json()["id"]
    assert admin.patch(f"/api/v1/admin-users/{me}", json={"disabled": True}).json()["code"] == "last_admin"
    assert admin.delete(f"/api/v1/admin-users/{me}").json()["code"] == "last_admin"


def test_password_change_needs_current(admin):
    r = admin.patch("/api/v1/me", json={"current_password": "wrong", "new_password": "a new long password"})
    assert r.status_code == 400
    r = admin.patch("/api/v1/me", json={"current_password": ADMIN["password"], "new_password": "a new long password"})
    assert r.status_code == 200


def test_unknown_field_is_an_error(admin):
    r = admin.patch("/api/v1/me", json={"nmae": "typo"})
    assert r.status_code == 422
    assert r.json()["code"] == "invalid_input"


def test_audit_log_hides_secrets(admin):
    from sqlalchemy import select

    from app import db
    from app.models import AuditLog

    admin.post("/api/v1/admin-users", json={"login": "carla", "password": "long enough pass"})
    with db.session() as s:
        row = s.scalars(select(AuditLog).where(AuditLog.command == "admin_user_create")).one()
    assert "long enough pass" not in row.detail
    assert row.actor == "admin:anna"


def test_every_admin_command_refuses_strangers(client):
    for cmd in REGISTRY.values():
        if cmd.access != "admin":
            continue
        path = "/api/v1" + cmd.path.replace("{id}", "1")
        r = client.request(cmd.method, path, json={} if cmd.method != "GET" else None)
        assert r.status_code == 401, (cmd.name, r.status_code)
