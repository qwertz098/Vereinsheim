"""Command registry: every feature is a command (conventions, section 5). The HTTP API (with its OpenAPI description)
is generated from it in `api.py`, and the web app only calls these routes, so people, scripts and AI agents always
use the same functions.

Who may run a command is declared on it (`access`) and checked by the caller's transport before the handler runs:
- `public`: anyone (the club's look, later the website)
- `admin`: a signed-in administrator or an API token, and only from the administration site (VPN, LAN)
- `link`: the handler checks a personal link token itself (sign-up portal, attendance lists)

Public and link commands live under `/public/`, administration commands never do (checked at registration).

The audit log records who ran which command on what, and the names of the fields given, never their values: they
hold addresses, bank data and passwords, which must neither sit in a second place nor outlive a deleted member.
"""

import json
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any, Literal

from pydantic import BaseModel, ValidationError
from sqlalchemy.orm import Session

from . import db
from .i18n import message
from .models import AuditLog

Access = Literal["public", "admin", "link"]


class CommandError(Exception):
    """An error for the caller: HTTP status, a machine-readable `code` and the arguments of its text. The text is
    made from `i18n.MESSAGES` in the caller's language; the web app shows it as it comes."""

    def __init__(self, code: str, status: int = 400, *args: Any, **extra: Any):
        super().__init__(message(code, "en", *args))
        self.code = code
        self.status = status
        self.args_ = args
        self.extra = extra

    def text(self, lang: str) -> str:
        return message(self.code, lang, *self.args_)


class NotFound(CommandError):
    def __init__(self) -> None:
        super().__init__("not_found", 404)


def input_error(exc: ValidationError) -> CommandError:
    """A pydantic error of a command's input, as a CommandError that names the fields."""
    problems = "; ".join(f"{'.'.join(str(x) for x in e.get('loc', ())) or 'input'}: {e.get('msg')}"
                         for e in exc.errors())
    fields = sorted({str(e["loc"][0]) for e in exc.errors() if e.get("loc")})
    paths = sorted({".".join(str(x) for x in e["loc"]) for e in exc.errors() if e.get("loc")})
    return CommandError("invalid_input", 422, problems, fields=fields, paths=paths)


@dataclass
class Context:
    session: Session
    actor: str  # who acts, for the audit log: "admin:<login>", "token:<name>@<login>", "link:<kind>:<id>", "system"
    via: str = "api"  # api | ui | cli | system
    user_id: int | None = None  # the administrator, if one acts
    lang: str = "en"
    client_ip: str = ""
    session_hash: str | None = None  # the caller's own sign-in session (cookie), kept when others are ended
    audit_target: str | None = None  # set by a handler whose target is not the input's or answer's id


@dataclass
class FileResult:
    """A command answer that is a file (the logo, later SEPA files): the HTTP layer sends the bytes as they are."""

    content: bytes
    media_type: str
    etag: str
    cache_seconds: int = 0
    filename: str = ""  # set: the browser saves it under this name instead of showing it
    headers: dict[str, str] = field(default_factory=dict)  # extra answer headers (they win over the defaults)


@dataclass
class Command:
    name: str
    summary: str
    input: type[BaseModel]
    output: type[BaseModel] | None  # None: the answer is a FileResult
    handler: Callable[[Context, Any], Any]
    method: str
    path: str
    access: Access
    write: bool
    audit: bool
    tags: list[str] = field(default_factory=list)


REGISTRY: dict[str, Command] = {}


def command(
    name: str,
    summary: str,
    *,
    input: type[BaseModel],
    output: type[BaseModel] | None,
    method: str,
    path: str,
    access: Access = "admin",
    write: bool | None = None,
    audit: bool | None = None,
    tag: str = "general",
):
    """Register the decorated function `handler(ctx, payload) -> output` as a command. `write` defaults to every
    method but GET; `audit` (an entry in the audit log) to `write`. Set `audit=True` on reads of sensitive data."""

    def deco(fn: Callable[[Context, Any], Any]) -> Callable[[Context, Any], Any]:
        if name in REGISTRY:
            raise RuntimeError(f"duplicate command {name}")
        m = method.upper()
        # The public web site passes only /api/v1/public/* to the server (caddy/Caddyfile), so whatever strangers may
        # call lives there and nothing else does.
        if (access != "admin") != path.startswith("/public/"):
            raise RuntimeError(f"{name}: public and link commands go under /public/, administration ones never")
        writes = m != "GET" if write is None else write
        REGISTRY[name] = Command(name, summary, input, output, fn, m, path, access, writes,
                                 writes if audit is None else audit, [tag])
        return fn

    return deco


def run(ctx: Context, name: str, payload: BaseModel | dict[str, Any]) -> Any:
    """Run a command in the caller's session; an audit entry goes into the same transaction."""
    cmd = REGISTRY[name]
    if isinstance(payload, cmd.input):
        data = payload
    else:
        try:
            data = cmd.input.model_validate(payload)
        except ValidationError as exc:
            raise input_error(exc) from exc
    result = cmd.handler(ctx, data)
    if cmd.audit:
        audit(ctx, name, ctx.audit_target or _target(data, result), sorted(data.model_fields_set - {"id"}))
    return result


def run_new(name: str, payload: BaseModel | dict[str, Any], **ctx_fields: Any) -> Any:
    """Run a command in a session of its own (commit at the end): what the HTTP layer and the CLI call."""
    cmd = REGISTRY[name]
    with db.session(write=cmd.write or cmd.audit) as s:
        return run(Context(session=s, **ctx_fields), name, payload)


def audit(ctx: Context, name: str, target: str = "", fields: list[str] | None = None) -> None:
    ctx.session.add(AuditLog(actor=ctx.actor, command=name, target=target,
                             detail=json.dumps({"fields": fields or []})))


def _target(data: BaseModel, result: Any) -> str:
    value = getattr(data, "id", None)
    if value is None:
        value = getattr(result, "id", None)
    if value is None:  # commands about a member's record without an id of their own (an admission waiver)
        value = getattr(data, "member_id", None)
    return "" if value is None else str(value)
