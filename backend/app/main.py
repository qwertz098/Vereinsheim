"""The web application: API, health check and the built web app (frontend/dist) with SPA fallback.

Start: `uvicorn app.main:create_app --factory` (the image does this). Settings come from the environment.
"""

import asyncio
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request, Response
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text
from starlette.exceptions import HTTPException as StarletteHTTPException

from . import __version__, api, auth, backup, brand, db, demoguard, jobs, migrations, releases
from .commands import CommandError
from .config import ConfigError, settings

log = logging.getLogger("vereinsheim")

# Pages that carry a personal token in their address must never pass it on (Referer), and no page may be framed.
# Added in a pure ASGI middleware (SecurityHeaders), so error answers get them too.
SECURITY_HEADERS = {
    # 'unsafe-inline' for styles: Vue binds style attributes (theme colours); scripts stay strict.
    "Content-Security-Policy": "default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; "
                               "frame-ancestors 'none'; base-uri 'none'; form-action 'self'; object-src 'none'",
    "Referrer-Policy": "no-referrer",
    "X-Content-Type-Options": "nosniff",
    "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
}


def load_commands() -> None:
    """Import every module that registers commands (each registers itself once, on import)."""
    from . import archive as _archive  # noqa: F401
    from . import auth as _auth  # noqa: F401
    from . import automails as _automails  # noqa: F401
    from . import backup as _backup  # noqa: F401
    from . import cancellation as _cancellation  # noqa: F401
    from . import coachlinks as _coachlinks  # noqa: F401
    from . import consent_templates as _consent_templates  # noqa: F401
    from . import consents as _consents  # noqa: F401
    from . import demo as _demo  # noqa: F401
    from . import documents as _documents  # noqa: F401
    from . import exports as _exports  # noqa: F401
    from . import feeruns as _feeruns  # noqa: F401
    from . import fileencryption as _fileencryption  # noqa: F401
    from . import letterhead as _letterhead  # noqa: F401
    from . import local as _local  # noqa: F401
    from . import mailcommands as _mailcommands  # noqa: F401
    from . import member_import as _member_import  # noqa: F401
    from . import members as _members  # noqa: F401
    from . import membership_letter as _membership_letter  # noqa: F401
    from . import messages as _messages  # noqa: F401
    from . import modules as _modules  # noqa: F401
    from . import owntexts as _owntexts  # noqa: F401
    from . import payrequests as _payrequests  # noqa: F401
    from . import portal as _portal  # noqa: F401
    from . import settings as _settings  # noqa: F401
    from . import setup as _setup  # noqa: F401
    from . import statistics as _statistics  # noqa: F401
    from . import structure as _structure  # noqa: F401
    from . import system as _system  # noqa: F401
    from . import terms as _terms  # noqa: F401
    from . import worker as _worker  # noqa: F401
    from .assembly import bodies as _asm_bodies  # noqa: F401
    from .assembly import conduct as _asm_conduct  # noqa: F401
    from .assembly import meetings as _asm_meetings  # noqa: F401
    from .assembly import minutes as _asm_minutes  # noqa: F401
    from .assembly import settings as _asm_settings  # noqa: F401
    from .attendance import admin as _att_admin  # noqa: F401
    from .attendance import coach as _att_coach  # noqa: F401
    from .attendance import member as _att_member  # noqa: F401
    from .attendance import settings as _att_settings  # noqa: F401
    from .badges import admin as _bdg_admin  # noqa: F401
    from .badges import coach as _bdg_coach  # noqa: F401
    from .badges import member as _bdg_member  # noqa: F401
    from .coachpay import coach as _cp_coach  # noqa: F401
    from .coachpay import rates as _cp_rates  # noqa: F401
    from .coachpay import runs as _cp_runs  # noqa: F401
    from .competitions import admin as _comp_admin  # noqa: F401
    from .competitions import coach as _comp_coach  # noqa: F401
    from .competitions import evaluations as _comp_evaluations  # noqa: F401
    from .competitions import member as _comp_member  # noqa: F401
    from .competitions import public as _comp_public  # noqa: F401
    from .competitions import settings as _comp_settings  # noqa: F401
    from .docslink import admin as _docs_admin  # noqa: F401
    from .docslink import reading as _docs_reading  # noqa: F401
    from .docslink import search as _docs_search  # noqa: F401
    from .donations import admin as _don_admin  # noqa: F401
    from .donations import bank as _don_bank  # noqa: F401
    from .donations import receipts as _don_receipts  # noqa: F401
    from .facilities import admin as _fac_admin  # noqa: F401
    from .facilities import coach as _fac_coach  # noqa: F401
    from .facilities import inventory as _fac_inventory  # noqa: F401
    from .facilities import keys as _fac_keys  # noqa: F401
    from .facilities import public as _fac_public  # noqa: F401
    from .guides import admin as _guides_admin  # noqa: F401
    from .homepage import admin as _hp_admin  # noqa: F401
    from .homepage import coach as _hp_coach  # noqa: F401
    from .homepage import design as _hp_design  # noqa: F401
    from .homepage import public as _hp_public  # noqa: F401
    from .homepage import topics as _hp_topics  # noqa: F401
    from .honours import admin as _ho_admin  # noqa: F401
    from .memberarea import admin as _ma_admin  # noqa: F401
    from .memberarea import pages as _ma_pages  # noqa: F401
    from .payments import admin as _pay_admin  # noqa: F401
    from .payments import imports as _pay_imports  # noqa: F401
    from .payments import papers as _pay_papers  # noqa: F401
    from .pettycash import boxes as _pc_boxes  # noqa: F401
    from .pettycash import entries as _pc_entries  # noqa: F401
    from .pettycash import reports as _pc_reports  # noqa: F401
    from .privacy import admin as _privacy_admin  # noqa: F401
    from .qualifications import admin as _qual_admin  # noqa: F401
    from .qualifications import certificates as _qual_certificates  # noqa: F401
    from .qualifications import coach as _qual_coach  # noqa: F401
    from .shared import admin as _shared_admin  # noqa: F401
    from .training import admin as _tr_admin  # noqa: F401
    from .training import coach as _tr_coach  # noqa: F401
    from .training import member as _tr_member  # noqa: F401
    from .training import public as _tr_public  # noqa: F401
    from .training import settings as _tr_settings  # noqa: F401
    from .training import stats as _tr_stats  # noqa: F401
    from .vpn import admin as _vpn_admin  # noqa: F401
    from .workhours import admin as _wh_admin  # noqa: F401
    from .workhours import link as _wh_link  # noqa: F401
    from .workhours import years as _wh_years  # noqa: F401


def create_app() -> FastAPI:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    try:
        cfg = settings()
    except ConfigError as exc:
        log.error("%s", exc)
        raise SystemExit(2) from exc
    if cfg.demo:
        demoguard.install()  # before anything could open a connection
        log.warning("VH_DEMO=1: public demo, the administration opens without password; nothing is sent")
        demoguard.drop_outdated(cfg.db_path)
    try:
        db.open_db(cfg.db_path)
    except migrations.SchemaError as exc:
        log.error("%s", exc)
        raise SystemExit(2) from exc
    backup.finish_restore()
    with db.session(write=True) as s:
        try:
            # the demo has its own board (demo.seed); an administrator from .env would make it real data
            if not cfg.demo and auth.ensure_first_admin(s, cfg.admin_login, cfg.admin_password):
                log.info("created the first administrator '%s' from VH_ADMIN_LOGIN", cfg.admin_login)
        except CommandError as exc:
            log.error("VH_ADMIN_LOGIN/VH_ADMIN_PASSWORD: %s", exc)
            raise SystemExit(2) from exc
        if auth.has_admin(s) and cfg.admin_password:
            log.warning("VH_ADMIN_PASSWORD is still set; remove it from .env, it is only used for the first start.")
    load_commands()
    from . import demo, worker
    from .docslink import sync as docs_sync
    from .shared import core as shared
    from .vpn import core as vpn

    vpn.try_apply()  # who may connect, for the VPN's container (nothing without it)
    if cfg.demo:
        try:
            demo.prepare()
        except ConfigError as exc:
            log.error("%s", exc)
            raise SystemExit(2) from exc

    shared.open_folder()  # may replace the data, and starts the worker itself when this computer works
    if shared.view.mode == "off":
        if interrupted := worker.recover():
            log.warning("%d background jobs were cut off by the last stop; continue them in the app", interrupted)
        worker.start()  # housekeeping (retention) now and hourly, even if nothing is sent

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        # the daily jobs (automatic draft fee run, nightly backup) and, in the demo, its resets run beside the web app
        # and what waits for its grace period to end
        tasks = [asyncio.create_task(jobs.loop()), asyncio.create_task(releases.loop())]
        shared.follow()
        if cfg.demo:
            tasks.append(asyncio.create_task(demo.loop()))
        elif not cfg.local:
            docs_sync.start()  # copies of documents in Docs; does nothing until the club is connected to one
        try:
            yield
        finally:
            for task in tasks:
                task.cancel()
            # stop sending at the next recipient and wait, so nothing is sent twice by a second process starting
            await asyncio.to_thread(worker.shutdown)
            await asyncio.to_thread(docs_sync.shutdown)
            if cfg.local:
                may_write = shared.may_write()
                await asyncio.to_thread(shared.on_closing)
                if may_write:
                    await asyncio.to_thread(backup.on_closing)

    if not (cfg.demo or cfg.local):  # they have no mail server to keep in step
        from .mailserver import start_background

        start_background()

    # The reference for people is in the app (Settings › API); agents read /api/openapi.json. FastAPI's own pages
    # load their scripts from a CDN, which the CSP (and "works without internet") rules out.
    app = FastAPI(title="Vereinsheim", version=__version__, docs_url=None, redoc_url=None,
                  openapi_url="/api/openapi.json", lifespan=lifespan)
    app.add_middleware(GZipMiddleware, minimum_size=1024)
    if cfg.demo:  # inside SecurityHeaders (added later, so outside): its own answers get the headers too
        from .demogate import DemoGate

        app.add_middleware(DemoGate, max_body=cfg.demo_max_body, max_data_bytes=cfg.demo_max_data_mb * 1_000_000)
    if cfg.local:
        app.add_middleware(LocalHost)
    app.add_middleware(SecurityHeaders)

    api.install_error_handlers(app)
    app.include_router(api.auth_router())
    if cfg.local:
        app.include_router(api.local_router())
    app.include_router(api.command_router())
    from .memberarea import signin

    app.include_router(signin.router())  # the members' area: its routes set a cookie, like the sign-in above

    @app.get("/health", include_in_schema=False)
    def health() -> JSONResponse:
        try:
            with db.engine().connect() as conn:
                conn.execute(text("SELECT 1"))
        except Exception:
            log.exception("health check: database not reachable")
            return JSONResponse({"status": "error"}, status_code=503)
        return JSONResponse({"status": "ok"})

    if cfg.demo:
        @app.get("/robots.txt", include_in_schema=False)
        def robots() -> Response:
            # the demo is no club's site: search engines keep out (with X-Robots-Tag on every answer, demogate.py)
            return Response("User-agent: *\nDisallow: /\n", media_type="text/plain")

    from .homepage import seo

    seo.install(app)  # /calendar.ics of the club's website
    from . import pwa

    pwa.install(app)  # /coach.webmanifest
    if cfg.web_dir and cfg.web_dir.is_dir():
        mount_web(app, cfg.web_dir)
    return app


def mount_web(app: FastAPI, web_dir: Path) -> None:
    """Serve the built web app. Files under assets/ have a content hash in their name and are cached for a year;
    everything else is checked with ETag. Unknown paths outside /api get index.html (the app's own routing)."""
    assets = web_dir / "assets"
    if assets.is_dir():
        app.mount("/assets", ImmutableStatic(directory=assets), name="assets")
    help_dir = web_dir / "help"
    if help_dir.is_dir():
        # The documentation site (scripts/build_docs.py --in-app, built into the image): /help/ English, /help/de/
        # German. Only on the administration site, like the administration (Caddy's public site does not pass it
        # either, caddy/Caddyfile).
        @app.get("/help", include_in_schema=False)
        def help_start(request: Request) -> Response:  # with the slash, so the pages' relative links work
            if not api.admin_reachable(request):
                return NOT_FOUND()
            return RedirectResponse("/help/", status_code=308)

        app.mount("/help", HelpStatic(directory=help_dir, html=True), name="help")
    index = web_dir / "index.html"
    root = web_dir.resolve()
    # index.html with the club's title, theme colour and icons (brand.render_index), per look version: link
    # previews and the first paint show the club, not Vereinsheim.
    cache: dict[tuple[object, ...], str] = {}

    def page() -> str:
        from . import settings as club  # registers commands; imported late like load_commands

        source_key = (index.stat().st_mtime_ns,)
        try:
            with db.session() as s:
                key = source_key + club.look_version(s)
                if key not in cache:
                    if len(cache) > 32:
                        cache.clear()
                    cache[key] = brand.render_index(index.read_text(encoding="utf-8"), club.head_look(s))
                return cache[key]
        except Exception:
            log.exception("page head: club look not readable, serving Vereinsheim's")
            return index.read_text(encoding="utf-8")

    @app.get("/{path:path}", include_in_schema=False)
    def spa(path: str, request: Request) -> Response:
        if path.startswith("api/"):
            return NOT_FOUND()
        candidate = (web_dir / path).resolve()
        # the help is served by its mount (with the administration check); never by another spelling of its path
        if candidate.is_relative_to(root / "help"):
            return NOT_FOUND()
        if path and path != "index.html" and candidate.is_file() and candidate.is_relative_to(root):
            return FileResponse(candidate)
        from .homepage import seo  # the website: its addresses, redirects, page heads and /calendar.ics

        return seo.respond(request, path, page)


class SecurityHeaders:
    """Security headers on every answer, errors included; API answers are never cached."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        api_path = scope["path"].startswith("/api/")

        async def send_with_headers(message):
            if message["type"] == "http.response.start":
                headers = list(message.get("headers", []))
                present = {k.lower() for k, _ in headers}
                for name, value in SECURITY_HEADERS.items():
                    if name.lower().encode() not in present:
                        headers.append((name.lower().encode(), value.encode()))
                if api_path and b"cache-control" not in present:
                    headers.append((b"cache-control", b"no-store"))
                message = {**message, "headers": headers}
            await send(message)

        await self.app(scope, receive, send_with_headers)


class LocalHost:
    """The desktop app answers only under its own address. A web page whose name was pointed at 127.0.0.1 (DNS
    rebinding) sends another host name and gets nothing."""

    HOSTS = ("127.0.0.1", "localhost")

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http" and Request(scope).headers.get("host", "").rsplit(":", 1)[0] not in self.HOSTS:
            await NOT_FOUND()(scope, receive, send)
            return
        await self.app(scope, receive, send)


def NOT_FOUND() -> JSONResponse:  # noqa: N802 - reads like the constant answer it is
    return JSONResponse({"detail": "Not found.", "code": "not_found"}, status_code=404)


class HelpStatic(StaticFiles):
    """The help pages, only where the administration answers (VPN/LAN, administration site). A page address that
    names no page leads to the start of the help in its language; a missing file (style, picture) is a plain 404."""

    async def __call__(self, scope, receive, send) -> None:
        if scope["type"] == "http" and not api.admin_reachable(Request(scope)):
            await NOT_FOUND()(scope, receive, send)
            return
        await super().__call__(scope, receive, send)

    async def get_response(self, path: str, scope) -> Response:
        try:
            return await super().get_response(path, scope)
        except StarletteHTTPException as exc:
            last = path.rstrip("/").rsplit("/", 1)[-1]
            if exc.status_code != 404 or "." in last:
                raise
            start = "/help/de/" if path == "de" or path.startswith("de/") else "/help/"
            return RedirectResponse(start, status_code=302)


class ImmutableStatic(StaticFiles):
    def file_response(self, *args, **kwargs) -> Response:
        response = super().file_response(*args, **kwargs)
        response.headers["Cache-Control"] = "public, max-age=31536000, immutable"
        return response
