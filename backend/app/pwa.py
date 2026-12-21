"""The coach's page as an installable web app (plan: "als installierbare Web-App (PWA)"; decisions 2026-12-21).

- `/coach.webmanifest`: name, colours and icons from the club's look (decisions 2026-12-20: the manifest gives the
  club's name and icon), starting at /coach. Only the coach's page links to it, so the administration and the
  website do not offer themselves for installing.
- `frontend/public/coach-sw.js`: the service worker, scope /coach. It keeps the app shell (the page and its hashed
  files) for a start without network, never an API answer: no personal data lies in its cache.
"""

from fastapi import FastAPI
from fastapi.responses import JSONResponse

from . import brand, db

MANIFEST_LINK = '<link rel="manifest" href="/coach.webmanifest" />'


def manifest(look: brand.HeadLook) -> dict[str, object]:
    name = look.name or brand.DEFAULT_NAME
    if brand.is_default(look):
        icons = [{"src": "/icons/icon-192.png", "sizes": "192x192", "type": "image/png"},
                 {"src": "/icons/icon-512.png", "sizes": "512x512", "type": "image/png"},
                 {"src": "/icons/icon-maskable-512.png", "sizes": "512x512", "type": "image/png",
                  "purpose": "maskable"}]
    elif look.icon_url or look.logo_url:
        icons = [{"src": look.icon_url or look.logo_url, "sizes": "512x512"}]
    else:
        icons = [{"src": look.mark_url, "sizes": "any", "type": "image/svg+xml"}]
    return {"name": name, "short_name": look.short_name or name, "start_url": "/coach", "scope": "/coach",
            "display": "standalone", "background_color": "#ffffff", "theme_color": look.primary, "icons": icons,
            "id": "/coach"}


def with_manifest(html: str) -> str:
    return html.replace("</head>", f"    {MANIFEST_LINK}\n  </head>", 1)


def install(app: FastAPI) -> None:
    @app.get("/coach.webmanifest", include_in_schema=False)
    def coach_manifest() -> JSONResponse:
        from . import settings as club

        with db.session() as s:
            body = manifest(club.head_look(s))
        return JSONResponse(body, media_type="application/manifest+json", headers={"Cache-Control": "no-cache"})
