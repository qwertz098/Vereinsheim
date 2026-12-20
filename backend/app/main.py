"""The web application: API, health check and the built web app (frontend/dist) with SPA fallback.

Start: `uvicorn app.main:create_app --factory` (the image does this). Settings come from the environment.
"""

import logging
from pathlib import Path

from fastapi import FastAPI, Request, Response
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text

from . import __version__, api, auth, db
from .config import ConfigError, settings

log = logging.getLogger("vereinsheim")

# Pages that carry a personal token in their address must never pass it on (Referer), and no page may be framed.
SECURITY_HEADERS = {
    "Content-Security-Policy": "default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; "
                               "frame-ancestors 'none'; base-uri 'none'; form-action 'self'; object-src 'none'",
    "Referrer-Policy": "no-referrer",
    "X-Content-Type-Options": "nosniff",
    "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
}


def load_commands() -> None:
    """Import every module that registers commands (each registers itself once, on import)."""
    from . import auth as _auth  # noqa: F401
    from . import settings as _settings  # noqa: F401
    from . import system as _system  # noqa: F401


def create_app() -> FastAPI:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    try:
        cfg = settings()
    except ConfigError as exc:
        log.error("%s", exc)
        raise SystemExit(2) from exc
    db.open_db(cfg.db_path)
    with db.session(write=True) as s:
        if auth.ensure_first_admin(s, cfg.admin_login, cfg.admin_password):
            log.info("created the first administrator '%s' from VH_ADMIN_LOGIN", cfg.admin_login)
    load_commands()

    app = FastAPI(title="Vereinsheim", version=__version__, docs_url="/api/docs", redoc_url=None,
                  openapi_url="/api/openapi.json")
    app.add_middleware(GZipMiddleware, minimum_size=1024)

    @app.middleware("http")
    async def security_headers(request: Request, call_next):
        response: Response = await call_next(request)
        for name, value in SECURITY_HEADERS.items():
            response.headers.setdefault(name, value)
        if request.url.path.startswith("/api/"):
            response.headers.setdefault("Cache-Control", "no-store")
        return response

    api.install_error_handlers(app)
    app.include_router(api.auth_router())
    app.include_router(api.command_router())

    @app.get("/health", include_in_schema=False)
    def health() -> JSONResponse:
        try:
            with db.engine().connect() as conn:
                conn.execute(text("SELECT 1"))
        except Exception:
            log.exception("health check: database not reachable")
            return JSONResponse({"status": "error"}, status_code=503)
        return JSONResponse({"status": "ok", "version": __version__})

    if cfg.web_dir and cfg.web_dir.is_dir():
        mount_web(app, cfg.web_dir)
    return app


def mount_web(app: FastAPI, web_dir: Path) -> None:
    """Serve the built web app. Files under assets/ have a content hash in their name and are cached for a year;
    everything else is checked with ETag. Unknown paths outside /api get index.html (the app's own routing)."""
    assets = web_dir / "assets"
    if assets.is_dir():
        app.mount("/assets", ImmutableStatic(directory=assets), name="assets")
    index = web_dir / "index.html"
    root = web_dir.resolve()

    @app.get("/{path:path}", include_in_schema=False)
    def spa(path: str) -> Response:
        if path.startswith("api/"):
            return JSONResponse({"detail": "Not found.", "code": "not_found"}, status_code=404)
        candidate = (web_dir / path).resolve()
        if path and candidate.is_file() and candidate.is_relative_to(root):
            return FileResponse(candidate)
        return FileResponse(index, headers={"Cache-Control": "no-cache"})


class ImmutableStatic(StaticFiles):
    def file_response(self, *args, **kwargs) -> Response:
        response = super().file_response(*args, **kwargs)
        response.headers["Cache-Control"] = "public, max-age=31536000, immutable"
        return response
