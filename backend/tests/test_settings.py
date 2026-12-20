import base64

PNG = "data:image/png;base64," + base64.b64encode(b"\x89PNG\r\n\x1a\n" + b"0" * 100).decode()


def test_look_defaults_and_update(admin):
    assert admin.get("/api/v1/public/club/look").json()["name"] == "Vereinsheim"
    r = admin.patch("/api/v1/club/look", json={"name": "TSV Beispiel", "primary": "#AA0000"})
    assert r.status_code == 200
    assert r.json()["primary"] == "#aa0000"
    assert admin.get("/api/v1/public/club/look").json()["name"] == "TSV Beispiel"


def test_look_rejects_bad_values(admin):
    assert admin.patch("/api/v1/club/look", json={"primary": "red"}).status_code == 422
    assert admin.patch("/api/v1/club/look", json={"logo": "javascript:alert(1)"}).json()["code"] == "bad_logo"
    assert admin.patch("/api/v1/club/look", json={"name": ""}).status_code == 422
    svg = "data:image/svg+xml;base64," + base64.b64encode(b"<svg onload='x()'></svg>").decode()
    assert admin.patch("/api/v1/club/look", json={"logo": svg}).json()["code"] == "bad_logo"


def test_logo_is_served_apart_and_cached(admin):
    look = admin.patch("/api/v1/club/look", json={"logo": PNG}).json()
    assert look["logo_url"].startswith("/api/v1/public/club/logo?v=")
    r = admin.get(look["logo_url"])
    assert r.status_code == 200
    assert r.headers["content-type"] == "image/png"
    assert "max-age=31536000" in r.headers["cache-control"]
    again = admin.get(look["logo_url"], headers={"If-None-Match": r.headers["etag"]})
    assert again.status_code == 304
    # a name change leaves the logo alone
    assert admin.patch("/api/v1/club/look", json={"name": "X"}).json()["logo_url"] == look["logo_url"]
    assert admin.patch("/api/v1/club/look", json={"logo": ""}).json()["logo_url"] == ""


def test_modules(admin):
    assert admin.get("/api/v1/public/club/modules").json()["fees"] is True
    r = admin.patch("/api/v1/club/modules", json={"fees": False})
    assert r.json()["fees"] is False and r.json()["portal"] is True
