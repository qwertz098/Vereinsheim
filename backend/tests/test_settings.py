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


def _svg(raw: bytes) -> str:
    return "data:image/svg+xml;base64," + base64.b64encode(raw).decode()


def test_svg_logo_filter(admin):
    def code(raw: bytes):
        return admin.patch("/api/v1/club/look", json={"logo": _svg(raw)}).json().get("code")

    assert code("<svg><script>x()</script></svg>".encode("utf-16")) == "bad_logo"
    assert code(b'<svg><a href="&#106;avascript:x()"><rect/></a></svg>') == "bad_logo"
    assert code(b'<svg><a href="java\tscript:x()"><rect/></a></svg>') == "bad_logo"
    assert code(b'<?xml version="1.0" encoding="UTF-16"?><svg/>') == "bad_logo"
    assert code(b'<!DOCTYPE svg [<!ENTITY a "x">]><svg/>') == "bad_logo"
    ok = admin.patch("/api/v1/club/look", json={"logo": _svg(b'<?xml version="1.0" encoding="utf-8"?><svg/>')})
    assert ok.status_code == 200


def test_pictures_are_sandboxed(admin):
    look = admin.patch("/api/v1/club/look", json={"logo": _svg(b"<svg/>")}).json()
    r = admin.get(look["logo_url"])
    assert r.headers["content-security-policy"] == "default-src 'none'; style-src 'unsafe-inline'; sandbox"
    assert r.headers["content-type"] == "image/svg+xml; charset=utf-8"
    m = admin.get(look["mark_url"])
    assert m.headers["content-security-policy"].endswith("sandbox")
    assert "max-age=31536000" in m.headers["cache-control"]


def test_mark_in_club_colours_keeps_the_second_colour(admin):
    look = admin.patch("/api/v1/club/look", json={"primary": "#006633", "accent": "#ffcc00"}).json()
    svg = admin.get(look["mark_url"]).text
    assert 'fill="#006633"' in svg and 'fill="#ffcc00"' in svg and "paint-order" not in svg
    look = admin.patch("/api/v1/club/look", json={"accent": "#007030"}).json()
    svg = admin.get(look["mark_url"]).text
    assert 'fill="#007030"' in svg and 'stroke="#ffffff" stroke-width="3"' in svg  # outlined, not dropped


def test_icon_follows_logo_and_colours(admin):
    look = admin.patch("/api/v1/club/look", json={"logo": PNG, "icon": PNG}).json()
    assert look["icon_url"].startswith("/api/v1/public/club/icon?v=")
    assert admin.get(look["icon_url"]).headers["content-type"] == "image/png"
    # colours change, the logo stays: the icon (made from the logo) stays
    assert admin.patch("/api/v1/club/look", json={"primary": "#aa0000"}).json()["icon_url"] == look["icon_url"]
    # a new logo without icon drops the old icon; removing the logo removes the icon
    assert admin.patch("/api/v1/club/look", json={"logo": PNG}).json()["icon_url"] == ""
    admin.patch("/api/v1/club/look", json={"icon": PNG})
    assert admin.patch("/api/v1/club/look", json={"logo": ""}).json()["icon_url"] == ""
    # removing the logo with a new icon (the web app sends the mark in the club's colours) keeps that icon
    assert admin.patch("/api/v1/club/look", json={"logo": PNG}).json()["logo_url"]
    assert admin.patch("/api/v1/club/look", json={"logo": "", "icon": PNG}).json()["icon_url"]
    # without logo: the icon is the mark in the club's colours and goes when they change
    assert admin.patch("/api/v1/club/look", json={"icon": PNG}).json()["icon_url"]
    assert admin.patch("/api/v1/club/look", json={"accent": "#000000"}).json()["icon_url"] == ""
    assert admin.patch("/api/v1/club/look", json={"icon": _svg(b"<svg/>")}).json()["code"] == "bad_logo"
