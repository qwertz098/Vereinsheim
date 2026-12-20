"""HTTP API under /api/v1, generated from the command registry (one route per command, described in /api/docs).

Every command route checks the command's `access` before its handler runs:
- `admin`: the request must come through Caddy's administration site and from an administration network
  (VH_ADMIN_NETS: LAN, WireGuard), else the route does not exist for it (404). Then a session cookie or an API
  token (`Authorization: Bearer vh_…`). With the cookie, changing requests need the header `X-Vereinsheim: 1`,
  which another site cannot send (CSRF).
- `public` and `link`: nothing here; `link` handlers check their personal token themselves.
"""

import inspect
import ipaddress
import logging
from datetime import UTC, datetime, timedelta
from enum import Enum
from typing import Annotated, Any

from fastapi import APIRouter, Body, Depends, FastAPI, Path, Query, Request, Response
from fastapi.concurrency import run_in_threadpool
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, ValidationError, create_model

from . import auth, db
from .commands import REGISTRY, Command, CommandError, run
from .commands import Context as CmdContext
from .config import settings
from .i18n import lang_of, message
from .schemas import In, Ok

log = logging.getLogger("vereinsheim")

PREFIX = "/api/v1"
COOKIE = "vh_session"
CSRF_HEADER = "x-vereinsheim"
SITE_HEADER = "x-vereinsheim-site"
LAST_USED_EVERY = timedelta(hours=1)


def client_ip(request: Request) -> str:
    return request.client.host if request.client else ""


def in_admin_nets(ip: str) -> bool:
    try:
        addr = ipaddress.ip_address(ip)
    except ValueError:
        return False
    if isinstance(addr, ipaddress.IPv6Address) and addr.ipv4_mapped:
        addr = addr.ipv4_mapped
    return any(addr in net for net in settings().admin_nets)


def admin_reachable(request: Request) -> bool:
    """The administration answers only on Caddy's administration site (VPN/LAN port) and only to clients from the
    administration networks. Caddy sets X-Vereinsheim-Site on every request it passes on (a client's own value is
    replaced); without Caddy (development) only the network counts."""
    return request.headers.get(SITE_HEADER, "admin") == "admin" and in_admin_nets(client_ip(request))


def _bearer(request: Request) -> str:
    header = request.headers.get("authorization", "")
    return header[7:].strip() if header[:7].lower() == "bearer " else ""


class Caller(BaseModel):
    """Who sends a request, as far as the transport knows: becomes the command Context."""

    actor: str
    via: str
    user_id: int | None = None
    lang: str


def _caller(request: Request, cmd_access: str, write: bool) -> Caller:
    lang = lang_of(request.headers.get("accept-language"))
    if cmd_access != "admin":
        return Caller(actor="public", via="api", lang=lang)
    if not admin_reachable(request):
        raise CommandError("not_found", 404)
    token = _bearer(request)
    with db.session() as s:
        if token:
            found = auth.user_of_api_token(s, token)
            if found is None:
                raise CommandError("unauthenticated", 401)
            user, row = found
            stale = row.last_used_at is None or row.last_used_at < (
                datetime.now(UTC) - LAST_USED_EVERY).isoformat()
            caller = Caller(actor=f"token:{row.name}@{user.login}", via="api", user_id=user.id,
                            lang=user.language or lang)
            token_id = row.id if stale else None
        else:
            cookie = request.cookies.get(COOKIE, "")
            session_user = auth.user_of_session(s, cookie) if cookie else None
            if session_user is None:
                raise CommandError("unauthenticated", 401)
            if write and request.headers.get(CSRF_HEADER) != "1":
                raise CommandError("csrf", 403)
            caller = Caller(actor=f"admin:{session_user.login}", via="ui", user_id=session_user.id,
                            lang=session_user.language or lang)
            token_id = None
    if token_id is not None:
        _touch_token(token_id)
    return caller


def _touch_token(token_id: int) -> None:
    from .models import ApiToken, utcnow

    with db.session(write=True) as s:
        row = s.get(ApiToken, token_id)
        if row is not None:
            row.last_used_at = utcnow()


def _path_params(path: str) -> list[str]:
    return [p[1:-1] for p in path.split("/") if p.startswith("{") and p.endswith("}")]


def _model_without(model: type[BaseModel], names: list[str], suffix: str) -> type[BaseModel]:
    fields: dict[str, Any] = {n: (f.annotation, f) for n, f in model.model_fields.items() if n not in names}
    return create_model(f"{model.__name__}{suffix}", __config__=ConfigDict(extra="forbid", str_strip_whitespace=True),
                        **fields)


def _endpoint(cmd: Command):
    """A FastAPI endpoint for `cmd` whose signature shows the path parameters, and the input as query (GET) or JSON
    body (others), so the OpenAPI description is exact."""
    path_names = _path_params(cmd.path)
    rest = _model_without(cmd.input, path_names, "Body" if cmd.method != "GET" else "Query")
    has_rest = bool(rest.model_fields)

    def who(request: Request) -> Caller:
        # A dependency, so FastAPI runs it before it validates the input: a stranger learns nothing about the input.
        return _caller(request, cmd.access, cmd.write)

    async def endpoint(request: Request, _caller_: Caller, **kwargs: Any) -> Any:
        caller = _caller_
        payload: dict[str, Any] = {}
        extra = kwargs.pop("_input", None)
        if isinstance(extra, BaseModel):
            payload.update(extra.model_dump(exclude_unset=True))
        payload.update(kwargs)
        return await run_in_threadpool(_run, cmd, caller, client_ip(request), payload)

    params = [inspect.Parameter("request", inspect.Parameter.POSITIONAL_OR_KEYWORD, annotation=Request),
              inspect.Parameter("_caller_", inspect.Parameter.POSITIONAL_OR_KEYWORD,
                                annotation=Annotated[Caller, Depends(who)])]
    for name in path_names:
        annotation = cmd.input.model_fields[name].annotation
        params.append(inspect.Parameter(name, inspect.Parameter.KEYWORD_ONLY,
                                        annotation=Annotated[annotation, Path()]))
    if has_rest:
        marker = Query() if cmd.method == "GET" else Body()
        default = inspect.Parameter.empty if any(f.is_required() for f in rest.model_fields.values()) else None
        params.append(inspect.Parameter("_input", inspect.Parameter.KEYWORD_ONLY, default=default,
                                        annotation=Annotated[rest | None if default is None else rest, marker]))
    endpoint.__signature__ = inspect.Signature(params)  # type: ignore[attr-defined]
    endpoint.__name__ = cmd.name
    return endpoint


def _run(cmd: Command, caller: Caller, ip: str, payload: dict[str, Any]) -> BaseModel:
    with db.session(write=cmd.write) as s:
        ctx = CmdContext(session=s, actor=caller.actor, via=caller.via, user_id=caller.user_id, lang=caller.lang,
                         client_ip=ip)
        return run(ctx, cmd.name, payload)


def command_router() -> APIRouter:
    router = APIRouter(prefix=PREFIX)
    for cmd in sorted(REGISTRY.values(), key=lambda c: c.name):
        router.add_api_route(cmd.path, _endpoint(cmd), methods=[cmd.method], response_model=cmd.output,
                             summary=cmd.summary, operation_id=cmd.name, tags=list[str | Enum](cmd.tags), name=cmd.name)
    return router


# --- sign-in and sign-out (not commands: they set the browser's cookie) -----------------------------------------------

class LoginIn(In):
    login: str
    password: str


def auth_router() -> APIRouter:
    router = APIRouter(prefix=PREFIX + "/auth", tags=["admins"])

    @router.post("/login", response_model=auth.UserOut, summary="Sign in; sets the session cookie.")
    async def login(request: Request, response: Response, body: LoginIn) -> auth.UserOut:
        ip = client_ip(request)
        if not admin_reachable(request):
            raise CommandError("not_found", 404)

        def work() -> tuple[auth.UserOut, str]:
            with db.session(write=True) as s:
                user, token = auth.sign_in(s, body.login, body.password, ip)
                return auth.user_out(user), token

        user, token = await run_in_threadpool(work)
        response.set_cookie(COOKIE, token, max_age=auth.SESSION_DAYS * 86400, httponly=True,
                            secure=settings().secure_cookies, samesite="strict", path="/")
        return user

    @router.post("/logout", response_model=Ok, summary="Sign out; ends this session.")
    async def logout(request: Request, response: Response) -> Ok:
        token = request.cookies.get(COOKIE, "")
        if token:
            def work() -> None:
                with db.session(write=True) as s:
                    auth.sign_out(s, token)

            await run_in_threadpool(work)
        response.delete_cookie(COOKIE, path="/", httponly=True, secure=settings().secure_cookies, samesite="strict")
        return Ok()

    return router


# --- errors ----------------------------------------------------------------------------------------------------------

def install_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(CommandError)
    async def command_error(request: Request, exc: CommandError) -> JSONResponse:
        lang = lang_of(request.headers.get("accept-language"))
        body = {"detail": exc.text(lang), "code": exc.code, "args": [str(a) for a in exc.args_], **exc.extra}
        headers = {"Retry-After": "300"} if exc.status == 429 else None
        return JSONResponse(body, status_code=exc.status, headers=headers)

    @app.exception_handler(RequestValidationError)
    async def validation_error(request: Request, exc: RequestValidationError) -> JSONResponse:
        lang = lang_of(request.headers.get("accept-language"))
        problems = "; ".join(f"{'.'.join(str(x) for x in e.get('loc', ())[1:])}: {e.get('msg')}" for e in exc.errors())
        return JSONResponse({"detail": message("invalid_input", lang, problems), "code": "invalid_input",
                             "errors": jsonable(exc.errors())}, status_code=422)

    @app.exception_handler(ValidationError)
    async def model_error(request: Request, exc: ValidationError) -> JSONResponse:
        lang = lang_of(request.headers.get("accept-language"))
        problems = "; ".join(f"{'.'.join(str(x) for x in e.get('loc', ()))}: {e.get('msg')}" for e in exc.errors())
        return JSONResponse({"detail": message("invalid_input", lang, problems), "code": "invalid_input",
                             "errors": jsonable(exc.errors())}, status_code=422)

    @app.exception_handler(Exception)
    async def internal_error(request: Request, exc: Exception) -> JSONResponse:
        log.exception("unexpected error in %s %s", request.method, request.url.path)
        lang = lang_of(request.headers.get("accept-language"))
        return JSONResponse({"detail": message("internal", lang), "code": "internal"}, status_code=500)


def jsonable(errors: Any) -> Any:
    from fastapi.encoders import jsonable_encoder

    return jsonable_encoder(errors, custom_encoder={Exception: str})
