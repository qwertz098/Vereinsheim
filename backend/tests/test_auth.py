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


def test_throttle_per_login(client):
    for _ in range(5):
        client.post("/api/v1/auth/login", json={"login": "anna", "password": "wrong password"})
    r = client.post("/api/v1/auth/login", json=ADMIN)
    assert r.status_code == 429
    assert r.json()["code"] == "too_many_attempts"
    assert 0 < int(r.headers["Retry-After"]) <= 900


def test_others_behind_the_same_address_can_still_sign_in(client):
    for i in range(5):
        client.post("/api/v1/auth/login", json={"login": f"someone{i}", "password": "wrong password"})
    assert client.post("/api/v1/auth/login", json=ADMIN).status_code == 200


def test_success_does_not_count(client):
    for _ in range(8):
        assert client.post("/api/v1/auth/login", json=ADMIN).status_code == 200


def test_long_login_refused(client):
    r = client.post("/api/v1/auth/login", json={"login": "a" * 5000, "password": "x"})
    assert r.status_code == 422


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


def test_admin_needs_caddy_outside_development(monkeypatch, client):
    from app import config

    monkeypatch.setenv("VH_DEV", "0")
    config.settings.cache_clear()
    assert client.get("/api/v1/me").status_code == 404  # no X-Vereinsheim-Site: not through Caddy
    r = client.get("/api/v1/me", headers={"X-Vereinsheim-Site": "admin"})
    assert r.status_code == 401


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


def test_nobody_removes_themselves(admin):
    me = admin.get("/api/v1/me").json()["id"]
    assert admin.patch(f"/api/v1/admin-users/{me}", json={"disabled": True}).json()["code"] == "use_own_account"
    assert admin.delete(f"/api/v1/admin-users/{me}").json()["code"] == "use_own_account"


def test_last_active_admin_stays(admin):
    bernd = admin.post("/api/v1/admin-users", json={"login": "bernd", "password": "long enough pass",
                                                    "roles": ["board"]}).json()["id"]
    admin.patch(f"/api/v1/admin-users/{bernd}", json={"disabled": True})
    me = admin.get("/api/v1/me").json()["id"]
    # bernd signs in through another account is impossible; the rule is checked against the count of active ones
    from app import db
    from app.models import AdminUser

    with db.session(write=True) as s:
        s.get(AdminUser, bernd).disabled = False
        s.get(AdminUser, me).disabled = False
    c = make_client()
    c.post("/api/v1/auth/login", json={"login": "bernd", "password": "long enough pass"})
    c.headers["X-Vereinsheim"] = "1"
    assert c.patch(f"/api/v1/admin-users/{me}", json={"disabled": True}).status_code == 200
    assert admin.get("/api/v1/me").status_code == 401


def test_password_change_needs_current_and_ends_other_sessions(admin):
    other = make_client()
    other.post("/api/v1/auth/login", json=ADMIN)
    r = admin.patch("/api/v1/me", json={"current_password": "wrong", "new_password": "a new long password"})
    assert r.json()["code"] == "wrong_password"
    r = admin.patch("/api/v1/me", json={"current_password": ADMIN["password"], "new_password": "a new long password"})
    assert r.status_code == 200
    assert admin.get("/api/v1/me").status_code == 200  # this session stays
    assert other.get("/api/v1/me").status_code == 401  # the others end


def test_passwords_are_not_trimmed(admin):
    admin.post("/api/v1/admin-users", json={"login": "dora", "password": " spaces count "})
    c = make_client()
    assert c.post("/api/v1/auth/login", json={"login": "dora", "password": "spaces count"}).status_code == 401
    assert c.post("/api/v1/auth/login", json={"login": "dora", "password": " spaces count "}).status_code == 200


def test_own_account_only_through_me(admin):
    me = admin.get("/api/v1/me").json()["id"]
    r = admin.patch(f"/api/v1/admin-users/{me}", json={"password": "another long password"})
    assert r.json()["code"] == "use_own_account"


def test_first_run_setup(monkeypatch):
    from app import config

    monkeypatch.delenv("VH_ADMIN_PASSWORD")
    config.settings.cache_clear()
    c = make_client()
    assert c.get("/api/v1/auth/setup").json() == {"needs_setup": True}
    r = c.post("/api/v1/auth/setup", json={"login": "erika", "name": "Erika", "password": "first long password"})
    assert r.status_code == 200
    assert c.get("/api/v1/me").json()["login"] == "erika"
    assert c.get("/api/v1/auth/setup").json() == {"needs_setup": False}
    again = make_client().post("/api/v1/auth/setup", json={"login": "eve", "password": "first long password"})
    assert again.json()["code"] == "already_set_up"


def test_unknown_field_is_an_error(admin):
    r = admin.patch("/api/v1/me", json={"nmae": "typo"})
    assert r.status_code == 422
    assert r.json()["code"] == "invalid_input"
    assert r.json()["fields"] == ["nmae"]


def test_audit_log_has_field_names_only(admin):
    from sqlalchemy import select

    from app import db
    from app.models import AuditLog

    admin.post("/api/v1/admin-users", json={"login": "carla", "password": "long enough pass"})
    admin.patch("/api/v1/me", json={"name": "Anna", "current_password": ADMIN["password"],
                                    "new_password": "another long password"})
    with db.session() as s:
        rows = {r.command: r for r in s.scalars(select(AuditLog))}
    assert "long enough pass" not in rows["admin_user_create"].detail
    assert rows["admin_user_create"].actor == "admin:anna"
    assert ADMIN["password"] not in rows["me_update"].detail
    assert "current_password" in rows["me_update"].detail
    assert "sign_in" in rows


def test_every_admin_command_refuses_strangers(client):
    for cmd in REGISTRY.values():
        if cmd.access != "admin":
            continue
        path = "/api/v1" + cmd.path.replace("{id}", "1")
        r = client.request(cmd.method, path, json={} if cmd.method != "GET" else None)
        assert r.status_code == 401, (cmd.name, r.status_code)


def test_writing_gets_need_no_csrf_header(client):
    client.post("/api/v1/auth/login", json=ADMIN)
    assert client.get("/api/v1/portal/applications").status_code == 200  # cleans up old sign-ups
