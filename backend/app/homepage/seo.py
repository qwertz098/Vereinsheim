"""The website's addresses as the server answers them (the web app resolves them the same way, `paths.resolve`):

- a page, post or date: index.html with its title, description and picture in the head (search engines and link
  previews), and its canonical address;
- an old address or a short link /p/<code>: 301 to where it is now;
- an unknown address: index.html with status 404 (the web app shows "not found");
- /calendar.ics (`install`): the calendar feed (`?department=<address of a department page>`).

The app's own addresses (administration, sign-up and other link pages) are left alone. Without the module nothing
changes. One database session per request; a failure here never keeps the page from coming.
"""

import logging
import re
from collections.abc import Callable
from html import escape

from fastapi import FastAPI, Request, Response
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlalchemy import select

from .. import api, db, modules
from .. import settings as club_settings
from ..commands import run_new
from ..config import settings
from . import design, paths
from .models import HpPhoto

log = logging.getLogger("vereinsheim")
APP_PAGES = {"admin", "join", "consent", "cancel", "coach", "mail-password", "unsubscribe", "terms", "help",
             "index.html"}
NO_CACHE = {"Cache-Control": "no-cache"}


def respond(request: Request, path: str, page: Callable[[], str]) -> Response:
    path = path.strip("/")
    first = path.split("/", 1)[0]
    if first == "coach":  # the coach's page installs as an app (pwa.py)
        from .. import pwa

        return HTMLResponse(pwa.with_manifest(page()), headers=NO_CACHE)
    if first in APP_PAGES:
        return HTMLResponse(page(), headers=NO_CACHE)
    try:
        return _website(path, page)
    except Exception:  # a head is a nicety; the page itself must always come
        log.exception("website address %s", path[:100])
        return HTMLResponse(page(), headers=NO_CACHE)


def install(app: FastAPI) -> None:
    @app.get("/calendar.ics", include_in_schema=False)
    async def calendar_feed(request: Request) -> Response:
        return await run_in_threadpool(_calendar, request)


def _calendar(request: Request) -> Response:
    department = request.query_params.get("department", "")[:200]
    result = run_new("homepage_calendar_ics", {"department": department} if department else {}, actor="public",
                     client_ip=api.client_ip(request))
    return api._file_response(request, result)  # noqa: SLF001 - the same answer as the API route


def _website(path: str, page: Callable[[], str]) -> Response:
    with db.session() as s:
        if not modules.enabled(s).get("homepage"):
            return HTMLResponse(page(), headers=NO_CACHE)
        found = paths.resolve(s, path)
        if found is None:
            return HTMLResponse(page(), status_code=404, headers=NO_CACHE)
        if found.kind == "redirect":
            return RedirectResponse(f"/{found.to}", status_code=301, headers={"Cache-Control": "max-age=3600"})
        d = design.load(s)
        name = club_settings.load(s, "look", club_settings.ClubLook).name
        idx = paths.Index(s)
        title, description, photo, canonical = name, d.description, d.hero_photo_id, ""
        if found.kind == "page" and found.page is not None:
            title = f"{found.page.title} – {name}"
            description = found.page.summary or description
            photo, canonical = found.page.photo_id, idx.path(found.page) or ""
        elif found.kind == "post" and found.post is not None:
            post = found.post
            title, description = f"{post.title} – {name}", post.summary or description
            gallery = list(s.scalars(select(HpPhoto.id).where(HpPhoto.post_id == post.id)
                                     .order_by(HpPhoto.sort, HpPhoto.id)))
            allowed = paths.shown_ids(s, set(gallery))
            photo = post.cover_photo_id or next((i for i in gallery if i in allowed), None)
            canonical = idx.post_path(post) or ""
        elif found.kind == "event" and found.event is not None:
            title, canonical = f"{found.event.title} – {name}", idx.event_path(found.event) or ""
        shown = bool(photo) and photo in paths.shown_ids(s, {photo or 0})
    return HTMLResponse(head(page(), title, description, photo if shown else None, canonical), headers=NO_CACHE)


def head(html: str, title: str, description: str, photo: int | None, canonical: str) -> str:
    html = re.sub(r"<title>.*?</title>", lambda _: f"<title>{escape(title)}</title>", html, count=1, flags=re.S)
    html = re.sub(r'<meta property="og:title"[^>]*>',
                  lambda _: f'<meta property="og:title" content="{escape(title)}" />', html, count=1)
    tags = ['<meta property="og:type" content="website" />']
    if description:
        tags += [f'<meta name="description" content="{escape(description)}" />',
                 f'<meta property="og:description" content="{escape(description)}" />']
    base = settings().public_url
    if base:
        tags.append(f'<link rel="canonical" href="{escape(base)}/{escape(canonical)}" />')
        if photo:
            html = re.sub(r'\s*<meta property="og:image"[^>]*>', "", html)
            tags.append(f'<meta property="og:image" content="{escape(base)}/api/v1/public/homepage/photos/{photo}" />')
    return html.replace("</head>", "    " + "\n    ".join(tags) + "\n  </head>", 1)
