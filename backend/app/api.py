"""HTTP API under /api/v1, generated from the command registry (one route per command, described in
/api/openapi.json and in the app under Settings › API).

Every command route checks the command's `access` before its input is even read:
- `admin`: the request must come through Caddy's administration site and from an administration network
  (VH_ADMIN_NETS: LAN, WireGuard), else the route does not exist for it (404). Then a session cookie or an API
  token (`Authorization: Bearer vh_…`). With the cookie, changing requests need the header `X-Vereinsheim: 1`,
  which another site cannot send (CSRF).
- `member`: the cookie of the members' area (`memberarea/access.py`), a cookie of its own that opens nothing of the
  administration; changing requests need the header `X-Vereinsheim: 1` as above.
- `public` and `link`: nothing here; `link` handlers check their personal token themselves.
"""

import hashlib
import inspect
import ipaddress
import logging
from datetime import UTC, datetime, timedelta
from enum import Enum
from typing import Annotated, Any

from fastapi import APIRouter, Body, Depends, FastAPI, Path, Query, Request, Response
from fastapi.concurrency import run_in_threadpool
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse
from pydantic import BaseModel, ConfigDict, create_model
from starlette.background import BackgroundTask
from starlette.exceptions import HTTPException as StarletteHTTPException

from . import auth, db, demoguard, local, localdata, modules, roles
from .commands import REGISTRY, Command, CommandError, FileResult, audit, run_new
from .commands import Context as CmdContext
from .config import settings
from .i18n import lang_of
from .models import ApiToken, utcnow
from .schemas import In, Name, Ok, Password, ShortText

log = logging.getLogger("vereinsheim")

PREFIX = "/api/v1"
CSRF_HEADER = "x-vereinsheim"
SITE_HEADER = "x-vereinsheim-site"
LAST_USED_EVERY = timedelta(hours=1)


def cookie_name() -> str:
    # __Host-: the browser takes this cookie only from this exact host over https, so the public site on the same
    # host name cannot plant or overwrite it. Plain http in development cannot use the prefix.
    return "__Host-vh_session" if settings().secure_cookies else "vh_session"


def member_cookie_name() -> str:
    return "__Host-vh_member" if settings().secure_cookies else "vh_member"


def client_ip(request: Request) -> str:
    return request.client.host if request.client else ""


def in_admin_nets(ip: str) -> bool:
    try:
        addr = ipaddress.ip_address(ip)
    except ValueError:
        return False
    if isinstance(addr, ipaddress.IPv6Address) and addr.ipv4_mapped:
        addr = addr.ipv4_mapped
    cfg = settings()
    return any(addr in net for net in cfg.admin_nets) and not any(addr in net for net in cfg.untrusted_nets)


def admin_reachable(request: Request) -> bool:
    """The administration answers only on Caddy's administration site (VPN/LAN port) and only to clients from the
    administration networks. Caddy sets X-Vereinsheim-Site on every request it passes on (a client's own value is
    replaced). A request without it did not come through Caddy: refused, except in development (VH_DEV=1) and in the
    desktop app (VH_LOCAL=1), which listens on 127.0.0.1 only."""
    site = request.headers.get(SITE_HEADER)
    if site is None and (settings().dev or settings().local):
        site = "admin"
    return site == "admin" and in_admin_nets(client_ip(request))


def _bearer(request: Request) -> str:
    header = request.headers.get("authorization", "")
    return header[7:].strip() if header[:7].lower() == "bearer " else ""


class Caller(BaseModel):
    """Who sends a request, as far as the transport knows: becomes the command Context."""

    actor: str
    via: str
    user_id: int | None = None
    lang: str
    client_ip: str
    session_hash: str | None = None
    rights: list[str] | None = None


def _caller(request: Request, cmd_access: str, write: bool) -> Caller:
    lang = lang_of(request.headers.get("accept-language"))
    ip = client_ip(request)
    if cmd_access == "member":
        return _member_caller(request, write, lang, ip)
    if cmd_access != "admin":
        return Caller(actor="public", via="api", lang=lang, client_ip=ip)
    if not admin_reachable(request):
        raise CommandError("not_found", 404)
    if settings().demo:
        return _demo_caller(request, write, lang, ip)
    if settings().local:  # no API tokens here: they would get past the password
        return _local_caller(request, write, lang, ip)
    token = _bearer(request)
    touch: int | None = None
    with db.session() as s:
        if token:
            found = auth.user_of_api_token(s, token)
            if found is None:
                raise CommandError("unauthenticated", 401)
            user, row = found
            if row.last_used_at is None or row.last_used_at < (datetime.now(UTC) - LAST_USED_EVERY).isoformat():
                touch = row.id
            # a token never may more than its owner (roles taken away later count at once)
            token_roles = set(roles.parse(row.roles)) & set(roles.parse(user.roles))
            caller = Caller(actor=f"token:{row.name}@{user.login}", via="api", user_id=user.id,
                            lang=user.language or lang, client_ip=ip, rights=roles.rights_of(token_roles))
        else:
            cookie = request.cookies.get(cookie_name(), "")
            session_user = auth.user_of_session(s, cookie) if cookie else None
            if session_user is None:
                raise CommandError("unauthenticated", 401)
            if write and request.headers.get(CSRF_HEADER) != "1":
                raise CommandError("csrf", 403)
            caller = Caller(actor=f"admin:{session_user.login}", via="ui", user_id=session_user.id,
                            lang=lang, client_ip=ip, session_hash=auth.token_hash(cookie),
                            rights=roles.rights_of(roles.parse(session_user.roles)))
    if touch is not None:
        with db.session(write=True) as s:
            used = s.get(ApiToken, touch)
            if used is not None:
                used.last_used_at = utcnow()
    return caller


def _member_caller(request: Request, write: bool, lang: str, ip: str) -> Caller:
    """Somebody signed in to the members' area. While its module is off the routes do not exist for anybody."""
    from .memberarea import access

    with db.session() as s:
        if not modules.enabled(s).get(access.MODULE):
            raise CommandError("not_found", 404)
        found = access.signed_in(s, request.cookies.get(member_cookie_name(), ""))
    if found is None:
        raise CommandError("ma_sign_in", 401)
    if write and request.headers.get(CSRF_HEADER) != "1":
        raise CommandError("csrf", 403)
    if found.touch:
        with db.session(write=True) as s:
            access.touch(s, found.account_id)
    return Caller(actor=found.actor, via="ui", lang=lang, client_ip=ip, session_hash=found.session_hash)


def _demo_caller(request: Request, write: bool, lang: str, ip: str) -> Caller:
    """The public demo (a database with the demo club only, demo.prepare): every visitor is the demo board with every
    right, whatever its account row says; cookies and tokens are not looked at (the demo has no other accounts, and
    commands that would change accounts are refused). Writes still need the header of the web app."""
    if write and request.headers.get(CSRF_HEADER) != "1":
        raise CommandError("csrf", 403)
    with db.session() as s:
        user = auth.demo_user(s)
        if user is None:
            raise CommandError("unauthenticated", 401)
        return Caller(actor=f"admin:{user.login}", via="ui", user_id=user.id, lang=lang, client_ip=ip, rights=None)


def _local_caller(request: Request, write: bool, lang: str, ip: str) -> Caller:
    """The desktop app: one person with every right (Kristian, 2026-12-22: „Nutzer darf alles“), once its window has
    been let in (app/local.py)."""
    if not local.signed_in(request.cookies.get(cookie_name(), "")):
        raise CommandError("unauthenticated", 401)
    if write and request.headers.get(CSRF_HEADER) != "1":
        raise CommandError("csrf", 403)
    return Caller(actor=f"admin:{local.LOGIN}", via="ui", user_id=local.account(), lang=lang, client_ip=ip, rights=None)


def _path_params(path: str) -> list[str]:
    return [p[1:-1] for p in path.split("/") if p.startswith("{") and p.endswith("}")]


def _model_without(model: type[BaseModel], names: list[str], suffix: str) -> type[BaseModel]:
    fields: dict[str, Any] = {n: (f.annotation, f) for n, f in model.model_fields.items() if n not in names}
    return create_model(f"{model.__name__}{suffix}", __config__=ConfigDict(extra="forbid", str_strip_whitespace=True),
                        **fields)


def _endpoint(cmd: Command):
    """A FastAPI endpoint for `cmd` whose signature shows the path parameters, and the input as query (GET) or JSON
    body (others), so the OpenAPI description is exact. The command itself validates the input again (run)."""
    path_names = _path_params(cmd.path)
    rest = _model_without(cmd.input, path_names, "Body" if cmd.method != "GET" else "Query")

    def who(request: Request) -> Caller:
        # A dependency, so FastAPI runs it before it validates the input: a stranger learns nothing about the input.
        # A GET never needs the CSRF header: the few that write (audit entries, download times, clean-up of old
        # sign-ups) change nothing a forged request could use. Rights are checked here too, before the input
        # (commands.run checks them again for every other way in).
        caller = _caller(request, cmd.access, cmd.method != "GET")
        if cmd.access == "admin" and caller.rights is not None and not roles.allows(caller.rights, cmd.right):
            raise CommandError("forbidden", 403)
        return caller

    async def endpoint(request: Request, caller_: Caller, **kwargs: Any) -> Any:
        payload: dict[str, Any] = {}
        given = kwargs.pop("input_", None)
        if isinstance(given, BaseModel):
            payload.update(given.model_dump(exclude_unset=True))
        payload.update(kwargs)
        if demoguard.refused(cmd.name, payload):
            raise CommandError("demo_blocked", 403)
        result = await run_in_threadpool(run_new, cmd.name, payload, **caller_.model_dump())
        if isinstance(result, FileResult):
            return await run_in_threadpool(_file_response, request, result)
        if cmd.cache and isinstance(result, BaseModel):
            return _cached_json(request, result, cmd.cache)
        return result

    params = [inspect.Parameter("request", inspect.Parameter.POSITIONAL_OR_KEYWORD, annotation=Request),
              inspect.Parameter("caller_", inspect.Parameter.POSITIONAL_OR_KEYWORD,
                                annotation=Annotated[Caller, Depends(who)])]
    for name in path_names:
        annotation = cmd.input.model_fields[name].annotation
        params.append(inspect.Parameter(name, inspect.Parameter.KEYWORD_ONLY,
                                        annotation=Annotated[annotation, Path()]))
    if rest.model_fields:
        marker = Query() if cmd.method == "GET" else Body()
        required = any(f.is_required() for f in rest.model_fields.values())
        params.append(inspect.Parameter("input_", inspect.Parameter.KEYWORD_ONLY,
                                        default=inspect.Parameter.empty if required else None,
                                        annotation=Annotated[rest if required else rest | None, marker]))
    endpoint.__signature__ = inspect.Signature(params)  # type: ignore[attr-defined]
    endpoint.__name__ = cmd.name
    return endpoint


def _file_response(request: Request, f: FileResult) -> Response:
    etag = f'"{f.etag}"'
    headers = {"ETag": etag, "Cache-Control": f"public, max-age={f.cache_seconds}" if f.cache_seconds else "no-store"}
    if f.filename:
        safe = "".join(c if c.isalnum() or c in "._-" else "_" for c in f.filename)
        headers["Content-Disposition"] = f'attachment; filename="{safe}"'
    headers.update(f.headers)

    if request.headers.get("if-none-match") == etag and f.path is None:
        return Response(status_code=304, headers=headers)
    if f.path is not None:
        path = f.path
        cleanup = BackgroundTask(path.unlink, missing_ok=True) if f.delete_after else None
        return FileResponse(path, media_type=f.media_type, headers=headers, background=cleanup)
    return Response(f.load() if f.load else f.content, media_type=f.media_type, headers=headers)


def _cached_json(request: Request, result: BaseModel, seconds: int) -> Response:
    """A public answer browsers may keep for a while and ask again with its ETag."""
    body = result.model_dump_json().encode()
    etag = f'"{hashlib.sha256(body).hexdigest()[:20]}"'
    headers = {"ETag": etag, "Cache-Control": f"public, max-age={seconds}"}
    if request.headers.get("if-none-match") == etag:
        return Response(status_code=304, headers=headers)
    return Response(body, media_type="application/json", headers=headers)


def command_router() -> APIRouter:
    router = APIRouter(prefix=PREFIX)
    # Fixed paths before paths with parameters, so /members/search is not taken for /members/{id}.
    for cmd in sorted(REGISTRY.values(), key=lambda c: (c.path.count("{"), c.path, c.method)):
        extra: dict[str, Any] = {}
        if cmd.output is None:
            extra["response_class"] = Response
        router.add_api_route(cmd.path, _endpoint(cmd), methods=[cmd.method], response_model=cmd.output,
                             summary=cmd.summary, operation_id=cmd.name, tags=list[str | Enum](cmd.tags),
                             name=cmd.name, **extra)
    return router


# --- sign-in, sign-out and first run (not commands: they set the browser's cookie) ------------------------------------

class LoginIn(In):
    login: Name
    password: Password


class SetupIn(In):
    login: Name
    name: ShortText = ""
    password: Password


class SetupState(BaseModel):
    needs_setup: bool
    reopen: bool = False  # the desktop app without a password: only its window gets in, when it is opened


def _set_cookie(response: Response, token: str) -> None:
    # the desktop app's sessions end with the program, however long it is open
    max_age = None if settings().local else auth.SESSION_DAYS * 86400
    response.set_cookie(cookie_name(), token, max_age=max_age, httponly=True,
                        secure=settings().secure_cookies, samesite="strict", path="/")


def _gate(request: Request) -> str:
    if not admin_reachable(request):
        raise CommandError("not_found", 404)
    if settings().demo:  # nobody signs in to the demo, and nobody makes an account there
        raise CommandError("demo_blocked", 403)
    return client_ip(request)


def local_router() -> APIRouter:
    router = APIRouter(include_in_schema=False)

    @router.get(local.OPEN_PATH)
    def open_window(request: Request, ticket: str = "") -> Response:
        """The app's window comes here with its one-time ticket. With a password switched on it still has to sign in."""
        if not admin_reachable(request):
            raise CommandError("not_found", 404)
        page = local.first_page() if local.valid(ticket) else "/admin"  # with a password the sign-in leads there
        token = local.redeem(ticket)
        response = RedirectResponse(page, status_code=303)
        if token:
            _set_cookie(response, token)
        return response

    return router


def auth_router() -> APIRouter:
    router = APIRouter(prefix=PREFIX + "/auth", tags=["admins"])

    @router.post("/login", response_model=auth.UserOut, summary="Sign in; sets the session cookie.")
    async def login(response: Response, body: LoginIn, ip: Annotated[str, Depends(_gate)]) -> auth.UserOut:
        def work() -> tuple[auth.UserOut, str]:
            if settings().local:
                return local.sign_in(body.password, ip)
            try:
                with db.session(write=True) as s:
                    user, token = auth.sign_in(s, body.login, body.password, ip)
                    audit(CmdContext(session=s, actor=f"admin:{user.login}"), "sign_in", str(user.id))
                    return auth.user_out(user), token
            except CommandError as exc:
                if exc.code == "bad_login":
                    with db.session(write=True) as s:
                        audit(CmdContext(session=s, actor=f"ip:{ip}"), "sign_in_failed", body.login[:60])
                raise

        user, token = await run_in_threadpool(work)
        _set_cookie(response, token)
        return user

    @router.post("/logout", response_model=Ok, summary="Sign out; ends this session.")
    async def logout(request: Request, response: Response) -> Ok:
        token = request.cookies.get(cookie_name(), "")
        if token:
            def work() -> None:
                if settings().local:
                    local.sign_out(token)
                    return
                with db.session(write=True) as s:
                    auth.sign_out(s, token)

            await run_in_threadpool(work)
        response.delete_cookie(cookie_name(), path="/", httponly=True, secure=settings().secure_cookies,
                               samesite="strict")
        return Ok()

    @router.get("/setup", response_model=SetupState, response_model_exclude_unset=True,
                summary="Whether the first administrator still has to be made.")
    async def setup_state(_: Annotated[str, Depends(_gate)]) -> SetupState:
        def work() -> SetupState:
            if settings().local:
                return SetupState(needs_setup=False, reopen=not localdata.password_hash(settings().data_dir))
            with db.session() as s:
                return SetupState(needs_setup=not auth.has_admin(s))

        return await run_in_threadpool(work)

    @router.post("/setup", response_model=auth.UserOut,
                 summary="Create the first administrator and sign in. Only while there is none.")
    async def setup(response: Response, body: SetupIn, ip: Annotated[str, Depends(_gate)]) -> auth.UserOut:
        def work() -> tuple[auth.UserOut, str]:
            with db.session(write=True) as s:
                user = auth.create_first_admin(s, body.login, body.name, body.password)
                audit(CmdContext(session=s, actor=f"admin:{user.login}"), "first_admin", str(user.id))
                return auth.user_out(user), auth.open_session(s, user)

        user, token = await run_in_threadpool(work)
        _set_cookie(response, token)
        return user

    return router


# --- errors ----------------------------------------------------------------------------------------------------------

def error_response(request: Request, exc: CommandError) -> JSONResponse:
    lang = lang_of(request.headers.get("accept-language"))
    extra = {k: v for k, v in exc.extra.items() if k != "retry_after"}
    body = {"detail": exc.text(lang), "code": exc.code, "args": [str(a) for a in exc.args_], **extra}
    headers = {"Retry-After": str(exc.extra["retry_after"])} if "retry_after" in exc.extra else None
    return JSONResponse(body, status_code=exc.status, headers=headers)


def install_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(CommandError)
    async def command_error(request: Request, exc: CommandError) -> JSONResponse:
        return error_response(request, exc)

    @app.exception_handler(RequestValidationError)
    async def validation_error(request: Request, exc: RequestValidationError) -> JSONResponse:
        # Errors of the route's own input; FastAPI puts the location ("body", "query", "path") first.
        errors = [tuple(e.get("loc", ()))[1:] for e in exc.errors()]
        problems = "; ".join(f"{'.'.join(str(x) for x in loc) or 'input'}: {e.get('msg')}"
                             for loc, e in zip(errors, exc.errors(), strict=True))
        fields = sorted({str(loc[0]) for loc in errors if loc})
        paths = sorted({".".join(str(x) for x in loc) for loc in errors if loc})
        return error_response(request, CommandError("invalid_input", 422, problems, fields=fields, paths=paths))

    @app.exception_handler(StarletteHTTPException)
    async def http_error(request: Request, exc: StarletteHTTPException) -> JSONResponse:
        return error_response(request, CommandError("not_found" if exc.status_code in (404, 405) else "internal",
                                            exc.status_code))

    @app.exception_handler(Exception)
    async def internal_error(request: Request, exc: Exception) -> JSONResponse:
        log.exception("unexpected error in %s %s", request.method, request.url.path)
        return error_response(request, CommandError("internal", 500))
