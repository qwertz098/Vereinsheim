"""The website module: safe Markdown, pictures made anew, only published content in public, addresses from the page
structure with redirects and short links, the photo consent check, coaches' links limited to their departments,
the calendar feed, the club's own CSS."""

import base64
import io
import re
import struct
import zlib
from datetime import date

import pytest
from PIL import Image

from app.commands import CommandError
from app.homepage import content, design, images, markdown
from app.homepage.ics import calendar
from tests.conftest import delete_member, make_client

PUBLIC = {"X-Vereinsheim-Site": "public"}


def jpeg(width=40, height=30, gps=True) -> bytes:
    img = Image.new("RGB", (width, height), (200, 80, 40))
    exif = Image.Exif()
    if gps:
        exif[0x010F] = "SecretCam"  # Make
        exif[0x8825] = {2: (52.0, 30.0, 0.0), 1: "N"}  # GPS info
    buf = io.BytesIO()
    img.save(buf, "JPEG", exif=exif.tobytes())
    return buf.getvalue() + b"TRAILING-SECRET"


def data_url(raw: bytes, kind="image/jpeg") -> str:
    return f"data:{kind};base64,{base64.b64encode(raw).decode()}"


@pytest.fixture
def site(admin):
    assert admin.patch("/api/v1/club/modules", json={"homepage": True}).status_code == 200
    return admin


def ok(r, status=200):
    assert r.status_code == status, r.text
    return r.json()


def topics(admin, photos=True, contact=False):
    if photos:
        ok(admin.post("/api/v1/homepage/topics/from-template", json={"which": "photos"}))
    if contact:
        ok(admin.post("/api/v1/homepage/topics/from-template", json={"which": "contact"}))
    texts = {t["topic"]: t["id"] for t in admin.get("/api/v1/consents/texts").json()["items"]}
    return texts


def member(admin, first, **kw):
    return ok(admin.post("/api/v1/members", json={"first_name": first, "last_name": "Muster",
                                                  "joined_on": "2020-01-01", **kw}))["id"]


def agree(admin, member_id, text_id, agreed=True):
    ok(admin.post(f"/api/v1/members/{member_id}/consents", json={"answers": {str(text_id): agreed}}))


def upload(client, path="/api/v1/homepage/photos", **body):
    return ok(client.post(path, json={"large": data_url(jpeg()), **body}))


def page(admin, title, **kw):
    return ok(admin.post("/api/v1/homepage/pages", json={"title": title, **kw}))


def publish(admin, kind, item):
    current = item
    if kind == "page":
        current = next(p for p in admin.get("/api/v1/homepage/pages").json()["items"] if p["id"] == item["id"])
    ok(admin.post("/api/v1/homepage/status", json={"kind": kind, "id": item["id"], "status": "published",
                                                   "updated_at": current["updated_at"]}))


def post(admin, **body):
    return ok(admin.post("/api/v1/homepage/posts", json={"title": "Match report", **body}))


def resolve(path):
    return make_client().get("/api/v1/public/homepage/resolve", params={"path": path}, headers=PUBLIC)


# --- Markdown --------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("text", [
    "<script>alert(1)</script>", "<img src=x onerror=alert(1)>", "[x](javascript:alert(1))",
    "[x](JaVaScRiPt:alert(1))", "[x](  javascript:alert(1))", "[x](vbscript:msgbox)",
    "[x](data:text/html;base64,PHNjcmlwdD4=)", "[x](//evil.example/)", "![x](javascript:alert(1))",
    '![x" onerror="alert(1)](photo:1)', "<a href='javascript:alert(1)'>x</a>",
    "[x](https://ok.example/\" onmouseover=\"alert(1))", "<iframe src=//evil></iframe>",
    "```\n<script>alert(1)</script>\n```", "| a | b |\n|---|---|\n| <script>x</script> | [y](javascript:1) |",
])
def test_markdown_is_safe(text):
    from html.parser import HTMLParser

    found: list[tuple[str, list[tuple[str, str | None]]]] = []

    class Tags(HTMLParser):
        def handle_starttag(self, tag, attrs):
            found.append((tag, attrs))

    Tags().feed(markdown.render(text, lambda i: f"/p/{i}"))
    allowed = {"p", "a", "img", "pre", "code", "em", "strong", "div", "table", "thead", "tbody", "tr", "th", "td"}
    for tag, attrs in found:
        assert tag in allowed, tag
        for name, value in attrs:
            assert not name.startswith("on"), name
            if name in ("href", "src"):
                assert value == "#" or value.startswith(("https://", "/p/")), value


def test_markdown_pictures_tables():
    html = markdown.render("![a](photo:7) ![b](https://tracker.example/x.png) ![c](photo:8)",
                           lambda i: "/ok" if i == 7 else None)
    assert '<img src="/ok" alt="a"' in html and "tracker" not in html
    assert markdown.photo_ids("![a](photo:7) ![c](photo:8) [l](photo:9)") == {7, 8}
    assert '<div class="table-scroll"><table>' in markdown.render("| a |\n|---|\n| 1 |")


# --- pictures --------------------------------------------------------------------------------------------------------

def test_pictures_are_made_anew():
    large, thumb = images.web_photo(jpeg(4000, 3000))
    assert (large.width, large.height) == (2600, 1950) and max(thumb.width, thumb.height) == 480
    for pic in (large, thumb):
        assert b"SecretCam" not in pic.data and b"TRAILING" not in pic.data and b"Exif" not in pic.data
        assert Image.open(io.BytesIO(pic.data)).format == "JPEG"
    with pytest.raises(CommandError, match="read"):
        images.web_photo(b"<svg xmlns='http://www.w3.org/2000/svg'><script>alert(1)</script></svg>")
    with pytest.raises(CommandError) as heic:
        images.web_photo(b"\0\0\0\x18ftypheic" + b"\0" * 40)
    assert heic.value.code == "hp_heic"
    header = b"IHDR" + struct.pack(">IIBBBBB", 30000, 30000, 8, 2, 0, 0, 0)
    bomb = (b"\x89PNG\r\n\x1a\n" + struct.pack(">I", 13) + header + struct.pack(">I", zlib.crc32(header))
            + struct.pack(">I", 0) + b"IEND" + struct.pack(">I", zlib.crc32(b"IEND")))
    with pytest.raises(CommandError) as big:
        images.web_photo(bomb)
    assert big.value.code == "hp_image_pixels"


# --- addresses -------------------------------------------------------------------------------------------------------

def test_addresses_come_from_the_structure(site):
    football = ok(site.post("/api/v1/departments", json={"name": "Fußball"}))["id"]
    u12 = ok(site.post("/api/v1/groups", json={"name": "U12", "department_id": football}))["id"]
    top = page(site, "Fußball", kind="department", department_id=football)
    sub = page(site, "U12", group_id=u12)
    assert (top["path"], sub["path"], sub["parent_id"]) == ("fussball", "fussball/u12", top["id"])
    for p in (top, sub):
        publish(site, "page", p)
    report = post(site, title="Derby won", page_id=sub["id"], publish=True)
    assert report["path"] == "fussball/u12/derby-won"
    assert ok(resolve("fussball/u12"))["page"]["title"] == "U12"
    assert ok(resolve("fussball/u12/derby-won"))["post"]["title"] == "Derby won"
    # reserved names and siblings
    r = site.post("/api/v1/homepage/pages", json={"title": "Admin", "slug": "admin"})
    assert r.status_code == 400 and r.json()["code"] == "hp_slug_reserved"
    assert page(site, "Coach")["slug"] == "coach-2"  # a made-up slug avoids reserved names by itself
    r = site.post("/api/v1/homepage/pages", json={"title": "Other", "slug": "u12", "parent_id": top["id"]})
    assert r.status_code == 409 and r.json()["code"] == "hp_slug_taken"
    # a post may not take the address of a page below its page
    r = site.post("/api/v1/homepage/posts", json={"title": "U12", "slug": "u12", "page_id": top["id"]})
    assert r.json()["code"] == "hp_slug_taken"
    # three levels are refused, so is a page with sub-pages going below another
    assert site.post("/api/v1/homepage/pages", json={"title": "Deep", "parent_id": sub["id"]}).json()["code"] \
        == "hp_bad_parent"


def test_rename_and_move_keep_old_addresses(site):
    club = page(site, "Verein")
    football = page(site, "Fussball")
    u12 = page(site, "U12", parent_id=football["id"])
    for p in (club, football, u12):
        publish(site, "page", p)
    report = post(site, title="Derby", page_id=u12["id"], publish=True)
    pages = {p["id"]: p for p in site.get("/api/v1/homepage/pages").json()["items"]}
    # rename the top page: the old address and everything below it lead on
    ok(site.post("/api/v1/homepage/pages", json={"id": football["id"], "title": "Football", "slug": "football",
                                                 "updated_at": pages[football["id"]]["updated_at"]}))
    assert ok(resolve("fussball")) == {"kind": "redirect", "to": "football", "home": None, "page": None,
                                       "post": None, "event": None}
    assert ok(resolve("fussball/u12/derby"))["to"] == "football/u12/derby"
    # move the sub-page: old address leads to the new one (no chains)
    pages = {p["id"]: p for p in site.get("/api/v1/homepage/pages").json()["items"]}
    ok(site.post("/api/v1/homepage/pages", json={"id": u12["id"], "title": "U12", "parent_id": club["id"],
                                                 "updated_at": pages[u12["id"]]["updated_at"]}))
    assert ok(resolve("football/u12"))["to"] == "verein/u12"
    assert ok(resolve("fussball/u12"))["to"] == "verein/u12"
    assert ok(resolve("football/u12/derby"))["to"] == "verein/u12/derby"
    # the server answers 301 itself
    r = make_client(follow_redirects=False).get("/fussball/u12", headers=PUBLIC)
    assert r.status_code in (301, 404)  # 404 without a built web app in the tests; see test_page_head
    # a new page taking an old address wins, and its redirect is gone
    newer = page(site, "Fussball")
    publish(site, "page", newer)
    assert ok(resolve("fussball"))["kind"] == "page"
    assert all(r["path"] != "fussball" for r in site.get("/api/v1/homepage/redirects").json()["items"])
    # deleted: not found
    assert site.delete(f"/api/v1/homepage/posts/{report['id']}").status_code == 200
    assert resolve("verein/u12/derby").status_code == 404
    assert resolve("football/u12/derby").status_code == 404


def test_short_links(site):
    p = page(site, "About us")
    assert resolve(f"p/{p['code']}").status_code == 404  # unpublished: nothing is revealed
    publish(site, "page", p)
    assert ok(resolve(f"p/{p['code']}"))["to"] == "about-us"
    assert len(p["code"]) == 5 and not set(p["code"]) & set("01ilo")
    assert site.post("/api/v1/homepage/pages", json={"title": "P", "slug": "p"}).json()["code"] == "hp_slug_reserved"
    site.delete(f"/api/v1/homepage/pages/{p['id']}")
    assert resolve(f"p/{p['code']}").status_code == 404


def test_page_head_redirect_and_not_found(site, tmp_path, monkeypatch):
    web = tmp_path / "web"
    web.mkdir()
    (web / "index.html").write_text("<html><head><title>X</title></head><body></body></html>")
    monkeypatch.setenv("VH_WEB_DIR", str(web))
    monkeypatch.setenv("VH_PUBLIC_URL", "https://club.example")
    from app import config

    config.settings.cache_clear()
    blog = page(site, "News", kind="blog")
    publish(site, "page", blog)
    p = post(site, title="Great <match>", summary="We won & celebrated", publish=True)
    c = make_client(follow_redirects=False)
    html = c.get(f"/{p['path']}", headers=PUBLIC).text
    assert "<title>Great &lt;match&gt; – Vereinsheim</title>" in html
    assert '<meta name="description" content="We won &amp; celebrated" />' in html
    assert '<link rel="canonical" href="https://club.example/news/great-match" />' in html
    r = c.get(f"/p/{p['code']}", headers=PUBLIC)
    assert r.status_code == 301 and r.headers["location"] == "/news/great-match"
    assert r.headers["cache-control"] == "max-age=3600"  # review 2, finding 8
    assert c.get("/nothing-here", headers=PUBLIC).status_code == 404
    assert c.get("/admin/members", headers=PUBLIC).status_code == 200  # the app's own pages are left alone
    assert c.get("/coach", headers=PUBLIC).status_code == 200


# --- only published content is public -------------------------------------------------------------------------------

def test_only_published_content_is_public(site):
    imprint = page(site, "Imprint", body="Club e.V.")
    assert resolve("imprint").status_code == 404
    cal = page(site, "Calendar", kind="calendar")
    blog = page(site, "News", kind="blog")
    p = post(site, body="Secret draft")
    e = ok(site.post("/api/v1/homepage/events", json={"title": "Party", "start_date": "2099-05-01"}))
    hidden = ok(site.post("/api/v1/homepage/events", json={"title": "Board", "start_date": "2099-05-02",
                                                           "members_only": True, "publish": True}))
    c = make_client()
    assert c.get("/api/v1/public/homepage/posts", headers=PUBLIC).json()["total"] == 0
    assert c.get("/api/v1/public/homepage/events?start=2099-01-01", headers=PUBLIC).json()["items"] == []
    for kind, item in (("page", imprint), ("page", cal), ("page", blog), ("post", p), ("event", e)):
        publish(site, kind, item)
    assert ok(resolve("imprint"))["page"]["html"] == "<p>Club e.V.</p>\n"
    assert ok(resolve(f"news/{p['slug']}"))["post"]["title"] == "Match report"
    assert ok(resolve(f"calendar/{e['slug']}"))["event"]["title"] == "Party"
    assert resolve(f"calendar/{hidden['slug']}").status_code == 404
    events = c.get("/api/v1/public/homepage/events?start=2099-01-01", headers=PUBLIC).json()["items"]
    assert [x["title"] for x in events] == ["Party"] and events[0]["path"] == f"calendar/{e['slug']}"
    assert c.get(f"/api/v1/public/homepage/events/{hidden['id']}/event.ics", headers=PUBLIC).status_code == 404
    r = c.get("/api/v1/public/homepage/site", headers=PUBLIC)
    assert r.headers["cache-control"] == "public, max-age=60" and r.headers["etag"]
    assert c.get("/api/v1/public/homepage/site", headers={**PUBLIC, "If-None-Match": r.headers["etag"]}).status_code \
        == 304
    # stale decision: someone changed the post meanwhile
    r = site.post("/api/v1/homepage/status", json={"kind": "post", "id": p["id"], "status": "draft",
                                                   "updated_at": p["updated_at"]})
    assert r.status_code == 409 and r.json()["code"] == "hp_changed"
    assert c.get("/api/v1/homepage/posts", headers=PUBLIC).status_code == 404  # administration not public


def test_module_off_refuses(admin):
    """The public website is simply not there while the module is off (404, as for any address); the
    administration says why (409 module_off)."""
    r = make_client().get("/api/v1/public/homepage/site", headers=PUBLIC)
    assert r.status_code == 404 and r.json()["code"] == "not_found"
    assert admin.get("/api/v1/homepage/pages").json()["code"] == "module_off"


# --- photos and consent ----------------------------------------------------------------------------------------------

def test_photo_consent_and_use(site):
    yes, no = member(site, "Yes"), member(site, "No")
    blog = page(site, "News", kind="blog")
    publish(site, "page", blog)
    p = post(site, publish=True)
    tagged_ok = upload(site, post_id=p["id"], member_ids=[yes])
    assert not tagged_ok["allowed"]  # no consent topic chosen yet: nobody counts as agreed
    overview = site.get("/api/v1/homepage/overview").json()
    assert not overview["photos_topic_ok"]
    texts = topics(site)
    agree(site, yes, texts["photos_website"])
    agree(site, no, texts["photos_website"], False)
    untagged = upload(site, post_id=p["id"])
    assert not untagged["allowed"] and untagged["untagged"]
    nobody = upload(site, post_id=p["id"], no_people=True)
    tagged_no = upload(site, post_id=p["id"], member_ids=[yes, no])
    assert nobody["public"] and not tagged_no["public"]
    assert [(b["member_id"], b["state"]) for b in tagged_no["blockers"]] == [(no, "no")]
    c = make_client()
    shown = ok(resolve(p["path"]))["post"]
    assert {x["id"] for x in shown["photos"]} == {nobody["id"], tagged_ok["id"]}
    assert c.get(f"/api/v1/public/homepage/photos/{tagged_no['id']}", headers=PUBLIC).status_code == 404
    r = c.get(f"/api/v1/public/homepage/photos/{tagged_ok['id']}", headers=PUBLIC)
    assert r.status_code == 200 and r.headers["content-type"] == "image/jpeg" and b"SecretCam" not in r.content
    assert r.headers["cache-control"] == "private, max-age=600"
    again = c.get(f"/api/v1/public/homepage/photos/{tagged_ok['id']}",
                  headers={**PUBLIC, "If-None-Match": r.headers["etag"]})
    assert again.status_code == 304 and not again.content
    # a photo that no published content uses is never served, even with nobody on it
    loose = upload(site, no_people=True)
    assert loose["allowed"] and not loose["used"]
    assert c.get(f"/api/v1/public/homepage/photos/{loose['id']}", headers=PUBLIC).status_code == 404
    ok(site.patch("/api/v1/homepage/design", json={"hero_photo_id": loose["id"]}))
    assert c.get(f"/api/v1/public/homepage/photos/{loose['id']}", headers=PUBLIC).status_code == 200
    # consent withdrawn: gone at the next request
    agree(site, yes, texts["photos_website"], False)
    assert c.get(f"/api/v1/public/homepage/photos/{tagged_ok['id']}", headers=PUBLIC).status_code == 404
    # taking the post back takes its photos off
    current = site.get(f"/api/v1/homepage/posts/{p['id']}").json()
    ok(site.post("/api/v1/homepage/status", json={"kind": "post", "id": p["id"], "status": "draft",
                                                  "updated_at": current["updated_at"]}))
    assert c.get(f"/api/v1/public/homepage/photos/{nobody['id']}", headers=PUBLIC).status_code == 404


def test_group_tag_means_todays_members(site):
    texts = topics(site)
    g = ok(site.post("/api/v1/groups", json={"name": "U12"}))["id"]
    a = member(site, "A", groups=[{"group_id": g, "role": "participant"}])
    b = member(site, "B", groups=[{"group_id": g, "role": "participant"}])
    member(site, "Gone", groups=[{"group_id": g, "role": "participant"}], left_on="2021-01-01")
    agree(site, a, texts["photos_website"])
    photo = upload(site, group_ids=[g])
    assert {t["member_id"] for t in photo["tags"]} == {a, b} and all(t["group_id"] == g for t in photo["tags"])
    assert [x["member_id"] for x in photo["blockers"]] == [b]
    agree(site, b, texts["photos_website"])
    assert site.get("/api/v1/homepage/photos").json()["items"][0]["allowed"]
    member(site, "Later", groups=[{"group_id": g, "role": "participant"}])
    assert site.get("/api/v1/homepage/photos").json()["items"][0]["allowed"]


def test_deleted_member_blocks_until_removed(site):
    texts = topics(site)
    m = member(site, "Gone")
    agree(site, m, texts["photos_website"])
    photo = upload(site, member_ids=[m])
    assert photo["allowed"]
    assert delete_member(site, m).status_code == 200
    again = site.get("/api/v1/homepage/photos").json()["items"][0]
    assert not again["allowed"] and again["blockers"][0]["member_id"] is None
    fixed = site.patch(f"/api/v1/homepage/photos/{photo['id']}", json={"drop_unknown": True, "no_people": True})
    assert fixed.json()["allowed"]


def test_photo_changes_change_the_post(site):
    p = post(site)
    photo = upload(site, post_id=p["id"])
    changed = site.get(f"/api/v1/homepage/posts/{p['id']}").json()["updated_at"]
    assert changed >= p["updated_at"]
    r = site.post("/api/v1/homepage/status", json={"kind": "post", "id": p["id"], "status": "published",
                                                   "updated_at": "2000-01-01T00:00:00+00:00"})
    assert r.status_code == 409
    assert photo["thumb_url"].endswith("size=thumb")
    small = site.get(photo["thumb_url"])
    assert small.status_code == 200 and max(Image.open(io.BytesIO(small.content)).size) <= 480


# --- coaches ---------------------------------------------------------------------------------------------------------

def coach_setup(site):
    football = ok(site.post("/api/v1/departments", json={"name": "Football"}))["id"]
    chess = ok(site.post("/api/v1/departments", json={"name": "Chess"}))["id"]
    u12 = ok(site.post("/api/v1/groups", json={"name": "U12", "department_id": football}))["id"]
    masters = ok(site.post("/api/v1/groups", json={"name": "Masters", "department_id": chess}))["id"]
    coach = member(site, "Coach", groups=[{"group_id": u12, "role": "coach"}])
    kid = member(site, "Kid", groups=[{"group_id": u12, "role": "participant"}])
    other = member(site, "Other", groups=[{"group_id": masters, "role": "participant"}])
    return football, chess, u12, masters, coach, kid, other


def website_link(site, member_id, department_ids, club_wide=False):
    """The member writes for the website about these departments; their coach link's token."""
    ok(site.put(f"/api/v1/homepage/coaches/{member_id}", json={"department_ids": department_ids,
                                                               "club_wide": club_wide}))
    made = ok(site.post("/api/v1/coaches", json={"member_id": member_id}))
    assert made["path"].startswith("/coach#")
    return made["path"].split("#", 1)[1]


def coach_client(token):
    c = make_client()

    def call(path, **body):
        return c.post(f"/api/v1/public/homepage/coach/{path}", json={"token": token, **body}, headers=PUBLIC)
    return call


def test_coach_link_only_own_department(site, monkeypatch):
    football, chess, u12, masters, coach, kid, other = coach_setup(site)
    candidates = site.get("/api/v1/homepage/coaches/candidates").json()["items"]
    assert [(c["member_id"], [d["id"] for d in c["departments"]]) for c in candidates] == [(coach, [football])]
    refused = site.put(f"/api/v1/homepage/coaches/{coach}", json={"department_ids": [chess]})
    assert refused.status_code == 400 and refused.json()["code"] == "hp_no_department_roles"
    call = coach_client(website_link(site, coach, [football]))
    start = ok(call("start"))
    assert [d["id"] for d in start["departments"]] == [football] and [g["id"] for g in start["groups"]] == [u12]
    assert call("post/save", title="Chess news", department_id=chess).status_code == 403
    assert call("post/save", title="Club news").status_code == 403  # no club-wide right
    p = ok(call("post/save", title="We won", department_id=football, body="**3:1**"))
    assert p["status"] == "draft"
    people = ok(call("people", q="mus"))
    assert {x["id"] for x in people["items"]} == {coach, kid}
    r = call("photo/upload", post_id=p["id"], large=data_url(jpeg()), member_ids=[other])
    assert r.status_code == 400
    photo = ok(call("photo/upload", post_id=p["id"], large=data_url(jpeg()), member_ids=[kid]))
    assert [t["member_id"] for t in photo["tags"]] == [kid] and photo["thumb_url"] == ""
    assert call("photo/file", id=photo["id"]).status_code == 200
    assert call("photo/file", id=photo["id"], size="large").status_code == 200
    # to review: locked for the coach until taken back
    sent = ok(call("post/save", id=p["id"], title="We won!", department_id=football, submit=True))
    assert sent["status"] == "review"
    locked = call("post/save", id=p["id"], title="Changed", department_id=football)
    assert locked.status_code == 409 and locked.json()["code"] == "hp_locked_review"
    assert call("photo/update", id=photo["id"], caption="x").status_code == 409
    ok(call("take-back", kind="post", id=p["id"]))
    sent = ok(call("post/save", id=p["id"], title="We won!", department_id=football, submit=True))
    overview = site.get("/api/v1/homepage/overview").json()
    assert [x["id"] for x in overview["review_posts"]] == [p["id"]]
    ok(site.post("/api/v1/homepage/status", json={"kind": "post", "id": p["id"], "status": "draft", "note": "Score?",
                                                  "updated_at": overview["review_posts"][0]["updated_at"]}))
    assert ok(call("start"))["posts"][0]["review_note"] == "Score?"
    current = site.get(f"/api/v1/homepage/posts/{p['id']}").json()
    ok(site.post("/api/v1/homepage/status", json={"kind": "post", "id": p["id"], "status": "published",
                                                  "updated_at": current["updated_at"]}))
    assert call("post/save", id=p["id"], title="Changed", department_id=football).json()["code"] == "hp_locked"
    other_post = post(site, department_id=football)
    assert call("post", id=other_post["id"]).status_code == 404
    assert call("event/save", title="Training", start_date="2099-01-01", department_id=chess).status_code == 403
    ev = ok(call("event/save", title="Training", start_date="2099-01-01", department_id=football, submit=True))
    assert ev["status"] == "review" and ev["mine"]
    # quotas
    monkeypatch.setattr("app.homepage.coach.MAX_OPEN", 1)
    assert call("post/save", title="Another", department_id=football).json()["code"] == "hp_quota_open"
    # losing every role: the link stops
    site.patch(f"/api/v1/members/{coach}", json={"groups": []})
    assert call("start").status_code == 404
    site.patch(f"/api/v1/members/{coach}", json={"groups": [{"group_id": u12, "role": "coach"}]})
    assert ok(call("start"))["departments"]
    # leaving the club: the link stops
    site.patch(f"/api/v1/members/{coach}", json={"left_on": "2021-01-01"})
    assert call("start").status_code == 404
    site.patch(f"/api/v1/members/{coach}", json={"left_on": None})
    ok(site.delete(f"/api/v1/homepage/coaches/{coach}"))
    # the link still opens the attendance part, not the website any more
    r = call("start")
    assert r.status_code == 403 and r.json()["code"] == "coach_no_website"


def test_photo_quota_per_post(site, monkeypatch):
    monkeypatch.setattr(content, "MAX_PHOTOS_PER_POST", 2)
    p = post(site)
    upload(site, post_id=p["id"])
    upload(site, post_id=p["id"])
    r = site.post("/api/v1/homepage/photos", json={"large": data_url(jpeg()), "post_id": p["id"]})
    assert r.status_code == 409 and r.json()["code"] == "hp_quota_photos"


# --- calendar --------------------------------------------------------------------------------------------------------

def test_ics_feed(site, monkeypatch):
    y = date.today().year + 1
    monkeypatch.setenv("VH_PUBLIC_URL", "https://club.example")
    from app import config

    config.settings.cache_clear()
    cal = page(site, "Kalender", kind="calendar")
    publish(site, "page", cal)
    site.post("/api/v1/homepage/events", json={
        "title": "Summer party; with, commas\x07", "start_date": f"{y}-07-01", "start_time": "18:00",
        "end_time": "23:30", "place": "Club house, Main St 1", "body": "Bring food\nand drinks",
        "contact_text": "info@club.example", "publish": True})
    site.post("/api/v1/homepage/events", json={"title": "Camp " + "x" * 80, "start_date": f"{y}-08-01",
                                               "end_date": f"{y}-08-03", "publish": True})
    site.post("/api/v1/homepage/events", json={"title": "Draft", "start_date": f"{y}-08-02"})
    for url in ("/api/v1/public/homepage/calendar.ics", "/calendar.ics"):
        r = make_client().get(url, headers=PUBLIC)
        assert r.status_code == 200 and r.headers["content-type"].startswith("text/calendar")
    text = r.text
    assert text.startswith("BEGIN:VCALENDAR\r\nVERSION:2.0\r\n") and text.endswith("END:VCALENDAR\r\n")
    assert all(len(line.encode()) <= 75 for line in text.split("\r\n"))
    unfolded = text.replace("\r\n ", "")
    assert "SUMMARY:Summer party\\; with\\, commas\r\n" in unfolded  # control characters dropped
    assert f"DTSTART:{y}0701T160000Z" in unfolded and f"DTEND:{y}0701T213000Z" in unfolded
    assert "LOCATION:Club house\\, Main St 1" in unfolded
    assert "Bring food\\nand drinks" in unfolded and "info@club.example" in unfolded
    assert "openstreetmap.org/search?query=Club%20house%2C%20Main%20St%201" in unfolded
    assert f"URL:https://club.example/kalender/summer-party-with-commas-{y}-07-01" in unfolded
    assert f"DTSTART;VALUE=DATE:{y}0801" in unfolded and f"DTEND;VALUE=DATE:{y}0804" in unfolded
    assert "Draft" not in unfolded and unfolded.count("BEGIN:VEVENT") == 2
    single = make_client().get("/api/v1/public/homepage/events/1/event.ics", headers=PUBLIC)
    assert single.status_code == 200 and single.text.count("BEGIN:VEVENT") == 1


def test_event_contact_attachment_and_delete(site, tmp_path, monkeypatch):
    monkeypatch.setenv("VH_PUBLIC_URL", "https://club.example")
    from app import config

    config.settings.cache_clear()
    m = member(site, "Contact", email="c@example.org")
    pdf = b"%PDF-1.7\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF"
    cal = page(site, "Calendar", kind="calendar")
    publish(site, "page", cal)
    e = ok(site.post("/api/v1/homepage/events", json={
        "title": "Tournament", "start_date": "2099-03-01", "contact_member_id": m, "publish": True}))
    files_of = f"/api/v1/homepage/events/{e['id']}/attachments"
    e = ok(site.post(files_of, json={"file": data_url(pdf, "application/pdf"), "name": "Invitation.pdf"}))
    e = ok(site.post(files_of, json={"file": data_url(jpeg()), "name": "Way there.jpeg"}))
    assert [a["name"] for a in e["attachments"]] == ["invitation.pdf", "way-there.jpg"] and not e["contact_public"]
    c = make_client()
    shown = ok(resolve(e["path"]))["event"]
    assert shown["contact"] is None and "c@example.org" not in str(shown)
    texts = topics(site, photos=False, contact=True)
    agree(site, m, texts["contact_public"])
    shown = ok(resolve(e["path"]))["event"]
    assert shown["contact"]["email"] == "c@example.org" and shown["short"] == f"/p/{e['code']}"
    assert [a["name"] for a in shown["attachments"]] == ["invitation.pdf", "way-there.jpg"]
    feed = c.get(shown["ics_url"], headers=PUBLIC).text.replace("\r\n ", "")
    assert feed.count("ATTACH:https://club.example/api/v1/public/homepage/events/") == 2
    r = c.get(shown["attachments"][0]["url"], headers=PUBLIC)
    assert r.status_code == 200 and r.content == pdf and "sandbox" in r.headers["content-security-policy"]
    assert r.headers["cache-control"] == "private, max-age=600"  # review 2, finding 15
    big = site.post(files_of, json={"file": data_url(b"%PDF-" + b"0" * (5 * 1024 * 1024))})
    assert big.status_code == 400 and big.json()["code"] in ("hp_attachment_too_large", "hp_image_too_large")
    assert site.post(files_of, json={"file": data_url(b"<html>", "text/html")}).status_code == 400
    for _ in range(content.MAX_ATTACHMENTS - 2):
        ok(site.post(files_of, json={"file": data_url(pdf, "application/pdf")}))
    full = site.post(files_of, json={"file": data_url(pdf, "application/pdf")})
    assert full.status_code == 409 and full.json()["code"] == "hp_quota_attachments"
    other = ok(site.post("/api/v1/homepage/events", json={"title": "Other", "start_date": "2099-03-02"}))
    first = e["attachments"][0]["id"]
    assert site.delete(f"/api/v1/homepage/events/{other['id']}/attachments/{first}").status_code == 404
    gone = ok(site.delete(f"{files_of}/{e['attachments'][1]['id']}"))
    assert "way-there.jpg" not in [a["name"] for a in gone["attachments"]]
    assert not list((tmp_path / "data" / "files").rglob("*way-there*"))
    files = list((tmp_path / "data" / "files").rglob("*invitation*"))
    assert len(files) == 1
    assert site.delete(f"/api/v1/homepage/events/{e['id']}").status_code == 200
    assert not files[0].exists()


def test_calendar_text_helpers():
    from types import SimpleNamespace

    e = SimpleNamespace(id=1, updated_at="2099-01-01T00:00:00+00:00", sequence=2, title="ä" * 60,
                        start_date="2099-01-01", start_time=None, end_date=None, end_time=None, place="")
    text = calendar([e], name="Club", host="x", timezone="Europe/Berlin", describe={}, urls={})  # type: ignore[list-item]
    assert all(len(line.encode()) <= 75 for line in text.split("\r\n"))
    assert "DTEND;VALUE=DATE:20990102" in text


# --- design ----------------------------------------------------------------------------------------------------------

def test_own_css_is_scoped_and_checked(site):
    css = design.scope_css("h1, .card > p { color: red }\n@media (max-width: 600px) { body { margin: 0 } }"
                           "\n/* note */ a:hover { background: url(/api/v1/public/homepage/photos/3?size=large) }")
    assert ".hp-site h1, .hp-site .card > p {color: red}" in css
    assert "@media (max-width: 600px) {\n.hp-site {margin: 0}\n}" in css
    assert "note" not in css
    for bad in ("@import url(https://evil.example/x.css);", "a { background: url(https://evil.example/t?c=1) }",
                "a { background: url(//evil.example/x) }", "@font-face { src: url(/x.woff) }",
                "a { width: expression(alert(1)) }", "a { background: u\\72l(https://evil) }",
                "</style><script>alert(1)</script>", "a { color: red", "a { b: c } }",
                "a[href^=x] { background-image: image-set('https://e/x' 1x) }",
                "a { & body { color: red } }", "a { @scope (body) { b { color: red } } }",
                "a { background: image(https\\:x) }", "a { background: image('x') }",
                "a { content: '//' }"):
        with pytest.raises(CommandError):
            design.scope_css(bad)
    r = site.patch("/api/v1/homepage/design", json={"custom_css": "@import 'https://evil/x.css';"})
    assert r.status_code == 400 and r.json()["code"] == "hp_bad_css"
    ok(site.patch("/api/v1/homepage/design", json={"custom_css": "h2 { color: green }", "layout": "magazine",
                                                   "heading_font": "oswald"}))
    c = make_client()
    frame = c.get("/api/v1/public/homepage/site", headers=PUBLIC).json()
    assert frame["layout"] == "magazine" and frame["css_url"]
    served = c.get(frame["css_url"], headers=PUBLIC)
    assert served.headers["content-type"].startswith("text/css") and served.text == ".hp-site h2 {color: green}"


# --- page tree and blogs ---------------------------------------------------------------------------------------------

def test_two_levels_and_page_blogs(site):
    football = ok(site.post("/api/v1/departments", json={"name": "Football"}))["id"]
    u12 = ok(site.post("/api/v1/groups", json={"name": "U12", "department_id": football}))["id"]
    top = page(site, "Football", kind="department", department_id=football)
    assert top["show_blog"]
    sub = page(site, "U12", group_id=u12)
    assert sub["parent_id"] == top["id"] and sub["show_blog"]
    about = page(site, "About")
    blog = page(site, "News", kind="blog")
    assert site.post("/api/v1/homepage/pages", json={"title": "x", "kind": "blog"}).json()["code"] == "hp_page_exists"
    assert site.delete(f"/api/v1/homepage/pages/{top['id']}").json()["code"] == "hp_page_has_children"
    for p in (top, sub, about, blog):
        publish(site, "page", p)
    ok(site.post("/api/v1/homepage/pages/order", json={"ids": [about["id"], top["id"], blog["id"]]}))
    on_dept = post(site, title="Department news", department_id=football, publish=True)
    on_group = post(site, title="U12 news", page_id=sub["id"], publish=True)
    elsewhere = post(site, title="Elsewhere", publish=True)
    assert (on_dept["path"], on_group["path"], elsewhere["path"]) == \
        ("football/department-news", "football/u12/u12-news", "news/elsewhere")
    menu = make_client().get("/api/v1/public/homepage/site", headers=PUBLIC).json()["menu"]
    assert [(m["title"], [x["title"] for x in m["children"]]) for m in menu] == \
        [("About", []), ("Football", ["U12"]), ("News", [])]
    shown = ok(resolve("football"))["page"]
    assert [x["title"] for x in shown["blog"]["items"]] == ["Department news"]
    assert [x["title"] for x in shown["children"]] == ["U12"]
    group_page = ok(resolve("football/u12"))["page"]
    assert group_page["parent"]["path"] == "football"
    assert [x["title"] for x in group_page["blog"]["items"]] == ["U12 news"]
    assert ok(resolve("news"))["page"]["blog"]["total"] == 3
    redirects = site.get("/api/v1/homepage/redirects").json()["items"]
    assert redirects == []


# --- addresses stay put (second review) ------------------------------------------------------------------------------

def test_draft_department_page_keeps_posts_online(site):
    football = ok(site.post("/api/v1/departments", json={"name": "Football"}))["id"]
    blog = page(site, "News", kind="blog")
    publish(site, "page", blog)
    dept = page(site, "Football", kind="department", department_id=football)  # a draft
    report = post(site, title="Won", department_id=football, publish=True)
    assert report["page_id"] == dept["id"] and report["path"] == "football/won"
    assert ok(resolve("football/won"))["post"]["title"] == "Won"
    # the address does not move by itself: publishing the department page changes nothing
    publish(site, "page", dept)
    assert site.get(f"/api/v1/homepage/posts/{report['id']}").json()["path"] == "football/won"


def test_draft_on_old_address_keeps_the_redirect(site):
    about = page(site, "About")
    publish(site, "page", about)
    pages = {p["id"]: p for p in site.get("/api/v1/homepage/pages").json()["items"]}
    ok(site.post("/api/v1/homepage/pages", json={"id": about["id"], "title": "About us", "slug": "about-us",
                                                 "updated_at": pages[about["id"]]["updated_at"]}))
    draft = page(site, "About")  # takes the old address, but only as a draft
    assert draft["path"] == "about"
    assert ok(resolve("about"))["to"] == "about-us"
    assert [r["path"] for r in site.get("/api/v1/homepage/redirects").json()["items"]] == ["about"]
    publish(site, "page", draft)
    assert ok(resolve("about"))["kind"] == "page"
    assert site.get("/api/v1/homepage/redirects").json()["items"] == []
    # never-published objects leave no redirects
    hidden = page(site, "Hidden")
    pages = {p["id"]: p for p in site.get("/api/v1/homepage/pages").json()["items"]}
    ok(site.post("/api/v1/homepage/pages", json={"id": hidden["id"], "title": "Hidden", "slug": "secret",
                                                 "updated_at": pages[hidden["id"]]["updated_at"]}))
    assert site.get("/api/v1/homepage/redirects").json()["items"] == []


def test_deleting_a_page_keeps_its_posts_addresses(site):
    blog = page(site, "News", kind="blog")
    club = page(site, "Club")
    for p in (blog, club):
        publish(site, "page", p)
    report = post(site, title="Party", page_id=club["id"], publish=True)
    assert report["path"] == "club/party"
    assert site.delete(f"/api/v1/homepage/pages/{club['id']}").status_code == 200
    assert ok(resolve("club/party"))["to"] == "news/party"
    assert resolve("club").status_code == 404


def test_automatic_slugs_avoid_every_collision(site):
    club = page(site, "Club")
    child = page(site, "Party", parent_id=club["id"])
    assert child["path"] == "club/party"
    report = post(site, title="Party", page_id=club["id"])
    assert report["path"] == "club/party-2"  # a post does not take a sub-page's address
    sub = page(site, "Party 2", parent_id=club["id"])
    assert sub["path"] == "club/party-2-2"  # nor a page a post's
    cal = page(site, "Calendar", kind="calendar")
    e = ok(site.post("/api/v1/homepage/events", json={"title": "Fest", "start_date": "2099-01-01"}))
    clash = page(site, e["slug"], parent_id=cal["id"])
    assert clash["slug"] == f"{e['slug']}-2"
    r = site.post("/api/v1/homepage/pages", json={"title": "x", "slug": e["slug"], "parent_id": cal["id"]})
    assert r.json()["code"] == "hp_slug_taken"


def test_every_page_of_the_app_answers_beside_the_website(site):
    """Every address of frontend/src/router.ts outside the website's catch-all is one of the app's own: answered with
    200 and never given to a page of the website. A page added there and not in `paths.APP_PAGES` fails here."""
    from pathlib import Path

    from app.homepage import paths, seo

    router = (Path(__file__).parents[2] / "frontend/src/router.ts").read_text(encoding="utf-8")
    pages = set(re.findall(r'path: "/([a-z][a-z0-9-]*)', router))
    assert {"admin", "feedback", "helper", "terms"} <= pages
    assert pages | {"help"} == paths.APP_PAGES and pages <= paths.RESERVED
    for name in pages - {"coach"}:  # the coach's page takes the club's name from the request (pwa.py)
        assert seo.respond(None, f"{name}/x", lambda: "page").status_code == 200, name
    assert seo.respond(None, "nowhere", lambda: "page").status_code == 404


def test_homepage_role_cannot_choose_consents(site):
    from tests.test_roles import _account

    _, editor = _account(site, "web", ["homepage"])
    assert editor.get("/api/v1/homepage/topics").status_code == 200
    assert editor.post("/api/v1/homepage/topics/from-template", json={"which": "photos"}).status_code == 403
    assert editor.patch("/api/v1/homepage/topics", json={"photos_topic": None}).status_code == 403
    assert editor.post("/api/v1/homepage/pages", json={"title": "Fine"}).status_code == 200
    assert editor.get("/api/v1/members").status_code == 403


def test_coach_shows_only_own_photos_and_counts_bytes(site, monkeypatch):
    football, chess, u12, masters, coach, kid, other = coach_setup(site)
    loose = upload(site, no_people=True)
    call = coach_client(website_link(site, coach, [football]))
    r = call("post/save", title="x", department_id=football, body=f"![a](photo:{loose['id']})")
    assert r.json()["code"] == "hp_photo_elsewhere"
    assert call("post/save", title="x", department_id=football, cover_photo_id=loose["id"]).json()["code"] \
        == "hp_photo_elsewhere"
    p = ok(call("post/save", title="Mine", department_id=football))
    photo = ok(call("photo/upload", post_id=p["id"], large=data_url(jpeg())))
    ok(call("post/save", id=p["id"], title="Mine", department_id=football, body=f"![a](photo:{photo['id']})",
            cover_photo_id=photo["id"]))
    monkeypatch.setattr("app.homepage.coach.MAX_BYTES_PER_DAY", 1000)
    r = call("photo/upload", post_id=p["id"], large=data_url(jpeg()))
    assert r.status_code == 409 and r.json()["code"] == "hp_quota_bytes"


def test_pictures_16_bit_and_colour_profiles():
    img = Image.new("I;16", (50, 40), 30000)
    buf = io.BytesIO()
    img.save(buf, "PNG")
    large, _ = images.web_photo(buf.getvalue())
    assert Image.open(io.BytesIO(large.data)).getpixel((1, 1))[0] in range(110, 125)  # grey, not white
    with pytest.raises(CommandError) as broken:
        images.web_photo(b"\xff\xd8\xff\xe0" + b"\0" * 100)
    assert broken.value.code == "hp_bad_image"


# --- regression tests of the review findings not covered above -------------------------------------------------------

def test_club_wide_needs_a_coach_role(site):
    """Review 1, finding 6: `club_wide` counts only while the member coaches somewhere."""
    football = ok(site.post("/api/v1/departments", json={"name": "Football"}))["id"]
    g = ok(site.post("/api/v1/groups", json={"name": "Free"}))["id"]
    contact = member(site, "Contact")
    site.patch(f"/api/v1/departments/{football}", json={"contact_member_id": contact})
    r = site.put(f"/api/v1/homepage/coaches/{contact}", json={"club_wide": True})
    assert r.json()["code"] == "hp_no_department_roles"
    coach = member(site, "Coach", groups=[{"group_id": g, "role": "coach"}])
    call = coach_client(website_link(site, coach, [], club_wide=True))
    assert ok(call("start"))["club_wide"]
    ok(call("post/save", title="Club news"))
    site.patch(f"/api/v1/members/{coach}", json={"groups": []})
    assert call("start").status_code == 404  # no role left at all


def test_caddy_takes_large_bodies_only_for_uploads():
    """Review 1, finding 7 and review 2, finding 9."""
    from pathlib import Path

    text = (Path(__file__).parents[2] / "caddy" / "Caddyfile").read_text()
    paths = "/api/v1/public/homepage/coach/photo/upload /api/v1/public/homepage/coach/event/attachment/upload"
    assert f"@coach_upload path {paths}\n" in text and f"@form not path {paths}\n" in text
    assert "max_size 9MB" in text and "homepage/coach/*" not in text


def test_photo_list_pages(site):
    """Review 1, finding 13: paging in SQL, with the total."""
    for _ in range(3):
        upload(site, no_people=True)
    page_ = site.get("/api/v1/homepage/photos", params={"limit": 2}).json()
    assert page_["total"] == 3 and len(page_["items"]) == 2
    assert len(site.get("/api/v1/homepage/photos", params={"limit": 2, "offset": 2}).json()["items"]) == 1


def test_coach_can_drop_unknown_tags(site):
    """Review 1, finding 14: a coach removes the tag of a deleted member."""
    football, chess, u12, masters, coach, kid, other = coach_setup(site)
    call = coach_client(website_link(site, coach, [football]))
    p = ok(call("post/save", title="Mine", department_id=football))
    photo = ok(call("photo/upload", post_id=p["id"], large=data_url(jpeg()), member_ids=[kid]))
    delete_member(site, kid)
    fixed = ok(call("photo/update", id=photo["id"], drop_unknown=True, no_people=True))
    assert fixed["tags"] == [] and fixed["allowed"]


def test_group_page_stays_on_two_levels(site):
    """Review 1, finding 14: a group page goes below its department's page only if that is a top-level page."""
    football = ok(site.post("/api/v1/departments", json={"name": "Football"}))["id"]
    u12 = ok(site.post("/api/v1/groups", json={"name": "U12", "department_id": football}))["id"]
    club = page(site, "Club")
    dept = page(site, "Football", kind="department", department_id=football, parent_id=club["id"])
    assert dept["parent_id"] == club["id"]
    group_page = page(site, "U12", group_id=u12)
    assert group_page["parent_id"] is None


def test_status_audit_names_kind_and_id(site):
    """Review 1, finding 14: the audit log names what was decided ("post:5")."""
    from sqlalchemy import select

    from app import db
    from app.models import AuditLog

    p = post(site)
    publish(site, "post", p)
    with db.session() as s:
        row = s.scalars(select(AuditLog).where(AuditLog.command == "homepage_status_set")).one()
    assert row.target == f"post:{p['id']}"


def test_renamed_parent_taken_over_keeps_child_redirects(site):
    """Review 2, finding 3: a page taking a renamed page's old address does not cut off the redirects below it."""
    old = page(site, "Football")
    child = page(site, "U12", parent_id=old["id"])
    for x in (old, child):
        publish(site, "page", x)
    report = post(site, title="Won", page_id=child["id"], publish=True)
    pages = {x["id"]: x for x in site.get("/api/v1/homepage/pages").json()["items"]}
    ok(site.post("/api/v1/homepage/pages", json={"id": old["id"], "title": "Soccer", "slug": "soccer",
                                                 "updated_at": pages[old["id"]]["updated_at"]}))
    newer = page(site, "Football")
    publish(site, "page", newer)
    assert ok(resolve("football"))["kind"] == "page"
    assert ok(resolve("football/u12"))["to"] == "soccer/u12"
    assert ok(resolve(report["path"]))["to"] == "soccer/u12/won"


def test_pictures_pixel_limit_and_colour_profile():
    """Review 2, findings 6 and 7: about 25 megapixels at most; colour profiles converted to sRGB and dropped."""
    from PIL import ImageCms

    header = b"IHDR" + struct.pack(">IIBBBBB", 6000, 5000, 8, 2, 0, 0, 0)
    big = (b"\x89PNG\r\n\x1a\n" + struct.pack(">I", 13) + header + struct.pack(">I", zlib.crc32(header))
           + struct.pack(">I", 0) + b"IEND" + struct.pack(">I", zlib.crc32(b"IEND")))
    with pytest.raises(CommandError) as refused:
        images.web_photo(big)
    assert refused.value.code == "hp_image_pixels"
    profile = ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB")).tobytes()
    buf = io.BytesIO()
    Image.new("RGB", (40, 30), (10, 200, 10)).save(buf, "JPEG", icc_profile=profile)
    large, _ = images.web_photo(buf.getvalue())
    out = Image.open(io.BytesIO(large.data))
    assert "icc_profile" not in out.info and out.getpixel((5, 5))[1] > 150


def test_coach_attachments_count_towards_the_allowance(site, monkeypatch):
    """Review 2, finding 10: attachments count too."""
    football, chess, u12, masters, coach, kid, other = coach_setup(site)
    call = coach_client(website_link(site, coach, [football]))
    monkeypatch.setattr("app.homepage.coach.MAX_BYTES_PER_DAY", 100)
    pdf = b"%PDF-1.7\n" + b"0" * 200
    fest = ok(call("event/save", title="Fest", start_date="2099-01-01", department_id=football))
    r = call("event/attachment/upload", id=fest["id"], file=data_url(pdf, "application/pdf"), name="x.pdf")
    assert r.status_code == 409 and r.json()["code"] == "hp_quota_bytes"
    r = call("event/save", title="Fest", start_date="2099-01-01", department_id=football,
             body="![x](photo:1)")
    assert r.json()["code"] == "hp_photo_elsewhere"


def test_verdicts_follow_tag_changes_at_once(site):
    """Review 1, finding 13 / review 2, finding 11: the cached answer changes with the next change."""
    texts = topics(site)
    m = member(site, "Mia")
    agree(site, m, texts["photos_website"])
    blog = page(site, "News", kind="blog")
    publish(site, "page", blog)
    p = post(site, publish=True)
    photo = upload(site, post_id=p["id"], member_ids=[m])
    c = make_client()
    assert c.get(f"/api/v1/public/homepage/photos/{photo['id']}", headers=PUBLIC).status_code == 200
    other = member(site, "Other")
    site.patch(f"/api/v1/homepage/photos/{photo['id']}", json={"member_ids": [m, other]})
    assert c.get(f"/api/v1/public/homepage/photos/{photo['id']}", headers=PUBLIC).status_code == 404


# --- group memberships with dates (member_group since/until) ----------------------------------------------------------

def test_group_tag_leaves_out_who_left_the_group(site):
    """A member still in the club but no longer in the group is not tagged, counted or offered to coaches."""
    texts = topics(site)
    football = ok(site.post("/api/v1/departments", json={"name": "Football"}))["id"]
    g = ok(site.post("/api/v1/groups", json={"name": "U12", "department_id": football}))["id"]
    stays = member(site, "Stays", groups=[{"group_id": g, "role": "participant"}])
    moved = member(site, "Moved", groups=[{"group_id": g, "role": "participant", "until": "2021-06-30"}])
    upcoming = member(site, "Upcoming", groups=[{"group_id": g, "role": "participant", "since": "2099-01-01"}])
    gone = member(site, "Gone", groups=[{"group_id": g, "role": "participant"}])
    site.patch(f"/api/v1/members/{gone}", json={"groups": []})  # ends yesterday, the row stays as history
    agree(site, stays, texts["photos_website"])
    photo = upload(site, group_ids=[g])
    assert {t["member_id"] for t in photo["tags"]} == {stays} and photo["allowed"]
    for m in (moved, upcoming, gone):
        assert m not in {t["member_id"] for t in photo["tags"]}
    sizes = {x["id"]: x["members"] for x in site.get("/api/v1/homepage/structure").json()["groups"]}
    assert sizes[g] == 1
    coach = member(site, "Coach", groups=[{"group_id": g, "role": "coach"}])
    call = coach_client(website_link(site, coach, [football]))
    assert {x["id"] for x in ok(call("people", q="muster"))["items"]} == {stays, coach}
    p = ok(call("post/save", title="Match", department_id=football))
    refused = call("photo/upload", post_id=p["id"], large=data_url(jpeg()), member_ids=[moved])
    assert refused.status_code == 400
    tagged = ok(call("photo/upload", post_id=p["id"], large=data_url(jpeg()), group_ids=[g]))
    assert {t["member_id"] for t in tagged["tags"]} == {stays, coach}


def test_ended_coach_role_makes_the_link_invalid(site):
    football, chess, u12, masters, coach, kid, other = coach_setup(site)
    call = coach_client(website_link(site, coach, [football]))
    assert ok(call("start"))["departments"]
    rows = site.get(f"/api/v1/members/{coach}").json()["groups"]
    row = next(r for r in rows if r["group_id"] == u12)
    # the coach role ended in the past: the history row alone gives no right
    site.patch(f"/api/v1/members/{coach}", json={"groups": [{"id": row["id"], "group_id": u12, "role": "coach",
                                                              "since": "2020-01-01", "until": "2021-12-31"}]})
    assert call("start").status_code == 404
    candidates = site.get("/api/v1/homepage/coaches/candidates").json()["items"]
    assert coach not in [c["member_id"] for c in candidates]
    refused = site.put(f"/api/v1/homepage/coaches/{coach}", json={"department_ids": [football]})
    assert refused.status_code == 400
    refused = site.post("/api/v1/coaches", json={"member_id": coach})
    assert refused.status_code == 400 and refused.json()["code"] == "coach_not_candidate"
    # a coach role that starts later does not count yet either
    site.patch(f"/api/v1/members/{coach}", json={"groups": [{"group_id": u12, "role": "coach",
                                                              "since": "2099-01-01"}]})
    assert call("start").status_code == 404


def test_photos_of_a_date(site):
    """A date's photos stand in its text, follow the consent rules, and go with it."""
    cal = page(site, "Calendar", kind="calendar")
    publish(site, "page", cal)
    e = ok(site.post("/api/v1/homepage/events", json={"title": "Fest", "start_date": "2099-03-01"}))
    photo = upload(site, event_id=e["id"], no_people=True)
    assert photo["event_id"] == e["id"] and photo["post_id"] is None
    loose = site.get("/api/v1/homepage/photos", params={"loose": True}).json()["items"]
    assert loose == []
    now = ok(site.get(f"/api/v1/homepage/events/{e['id']}"))
    assert now["updated_at"] != e["updated_at"] and [p["id"] for p in now["photos"]] == [photo["id"]]
    saved = ok(site.post("/api/v1/homepage/events", json={
        "id": e["id"], "updated_at": now["updated_at"], "title": "Fest", "start_date": "2099-03-01", "publish": True,
        "body": f"Come!\n\n![The hall](photo:{photo['id']})\n\n| When | What |\n|---|---|\n| 10 | Cake |"}))
    assert saved["photos"][0]["public"]
    shown = ok(resolve(saved["path"]))["event"]["html"]
    assert f"photos/{photo['id']}?size=large" in shown and "<table>" in shown
    c = make_client()
    feed = c.get(f"/api/v1/public/homepage/events/{e['id']}/event.ics", headers=PUBLIC).text.replace("\r\n ", "")
    assert "Come!" in feed and "photo:" not in feed  # calendar apps show no pictures
    # a post cannot take a date's photo as its cover
    r = site.post("/api/v1/homepage/posts", json={"title": "x", "cover_photo_id": photo["id"]})
    assert r.json()["code"] == "hp_photo_elsewhere"
    assert site.delete(f"/api/v1/homepage/events/{e['id']}").status_code == 200
    assert site.get("/api/v1/homepage/photos").json()["total"] == 0


def test_coach_adds_photos_and_files_to_own_draft_dates(site):
    football, chess, u12, masters, coach, kid, other = coach_setup(site)
    call = coach_client(website_link(site, coach, [football]))
    fest = ok(call("event/save", title="Fest", start_date="2099-01-01", department_id=football))
    photo = ok(call("photo/upload", event_id=fest["id"], large=data_url(jpeg()), no_people=True))
    body = f"![x](photo:{photo['id']})"
    saved = ok(call("event/save", id=fest["id"], title="Fest", start_date="2099-01-01", department_id=football,
                    body=body))
    assert [p["id"] for p in saved["photos"]] == [photo["id"]]
    assert call("photo/file", id=photo["id"]).status_code == 200
    second = call("event/save", title="Other", start_date="2099-01-02", department_id=football, body=body)
    assert second.json()["code"] == "hp_photo_elsewhere"
    pdf = data_url(b"%PDF-1.7\n%%EOF", "application/pdf")
    added = ok(call("event/attachment/upload", id=fest["id"], file=pdf, name="Plan.pdf"))
    assert ok(call("event", id=fest["id"]))["attachments"] == added["attachments"]
    ok(call("event/save", id=fest["id"], title="Fest", start_date="2099-01-01", department_id=football, body=body,
            submit=True))
    for r in (call("event/attachment/upload", id=fest["id"], file=pdf),
              call("event/attachment/delete", id=fest["id"], attachment_id=added["attachments"][0]["id"]),
              call("photo/upload", event_id=fest["id"], large=data_url(jpeg()), no_people=True),
              call("photo/delete", id=photo["id"])):
        assert r.json()["code"] == "hp_locked_review"
    mine = ok(site.post("/api/v1/homepage/events", json={"title": "Board", "start_date": "2099-03-01"}))
    assert call("event", id=mine["id"]).status_code == 404
    assert call("photo/upload", event_id=mine["id"], large=data_url(jpeg())).status_code == 404
