"""The mark and the club's look in the page head."""

import base64
from pathlib import Path

from app import brand
from app.brand import DEFAULT_ACCENT, DEFAULT_PRIMARY

from .conftest import make_client

FAVICON = Path(__file__).resolve().parents[2] / "frontend" / "public" / "favicon.svg"
INDEX = """<!doctype html>
<html lang="en">
  <head>
    <meta charset="utf-8" />
    <link rel="icon" href="/icons/favicon-32.png" sizes="32x32" type="image/png" />
    <link rel="icon" href="/favicon.svg" type="image/svg+xml" />
    <link rel="apple-touch-icon" href="/icons/apple-touch-icon.png" />
    <meta name="theme-color" content="#1f6fd1" />
    <title>Vereinsheim</title>
  </head>
  <body><div id="app"></div></body>
</html>
"""
PNG = "data:image/png;base64," + base64.b64encode(b"\x89PNG\r\n\x1a\n" + b"0" * 100).decode()


def test_shipped_favicon_is_the_mark():
    assert FAVICON.read_text().strip() == brand.mark_svg(DEFAULT_PRIMARY, DEFAULT_ACCENT)


def test_contrast():
    assert round(brand.contrast("#000000", "#ffffff"), 1) == 21.0
    assert brand.on_colour("#ffd400") == "#000000"


def _page(client, path="/join"):
    r = client.get(path)
    assert r.status_code == 200
    assert r.headers["cache-control"] == "no-cache"
    return r.text


def test_page_head_shows_the_club(tmp_path, monkeypatch):
    (tmp_path / "web").mkdir()
    (tmp_path / "web" / "index.html").write_text(INDEX)
    monkeypatch.setenv("VH_WEB_DIR", str(tmp_path / "web"))
    monkeypatch.setenv("VH_PUBLIC_URL", "https://verein.example")
    client = make_client()
    page = _page(client)
    assert "<title>Vereinsheim</title>" in page and 'href="/favicon.svg"' in page and 'sizes="32x32"' in page
    assert page.count("<title>") == 1 and page.count('name="theme-color"') == 1

    client.post("/api/v1/auth/login", json={"login": "anna", "password": "correct horse battery"})
    client.headers["X-Vereinsheim"] = "1"
    client.patch("/api/v1/club/look", json={"name": "TSV <Beispiel> & Co", "primary": "#006633"})
    page = _page(client, "/")
    assert "<title>TSV &lt;Beispiel&gt; &amp; Co</title>" in page
    assert '<meta name="theme-color" content="#006633" />' in page
    assert '<link rel="icon" href="/api/v1/public/club/mark?v=006633e0a24a" type="image/svg+xml" />' in page
    assert "/favicon.svg" not in page and "sizes=" not in page
    assert 'rel="apple-touch-icon" href="/icons/apple-touch-icon.png"' in page  # the web app draws it

    look = client.patch("/api/v1/club/look", json={"logo": PNG, "icon": PNG, "short_name": "TSV"}).json()
    page = _page(client, "/admin/members")
    assert "<title>TSV</title>" in page
    assert f'<link rel="apple-touch-icon" href="{look["icon_url"]}" />' in page
    assert f'<meta property="og:image" content="https://verein.example{look["icon_url"]}" />' in page
    assert page.count("<link") == 2
