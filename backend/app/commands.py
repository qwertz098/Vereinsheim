"""Command registry: every feature is a command (conventions, section 5). The HTTP API (with its OpenAPI description)
is generated from it in `api.py`, and the web app only calls these routes, so people, scripts and AI agents always
use the same functions.

Who may run a command is declared on it (`access`) and checked by the caller's transport before the handler runs:
- `public`: anyone (health, the sign-in itself)
- `admin`: a signed-in administrator or an API token, and only from the administration networks (VPN, LAN)
- `link`: the handler checks a personal link token itself (sign-up portal, attendance lists)

Public and link commands live under `/public/`, administration commands never do (checked at registration).
"""

import json
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any, Literal

from pydantic import BaseModel
from sqlalchemy.orm import Session

from . import db
from .i18n import message
from .models import AuditLog

Access = Literal["public", "admin", "link"]

# Input fields that never go into the audit log, at any depth.
SECRET_FIELDS = frozenset({"password", "new_password", "iban", "token", "pin", "secret"})


class CommandError(Exception):
    """An error for the caller: HTTP status, a machine-readable `code` (the web app translates by it) and the
    arguments of its text. The English text is made from `i18n.MESSAGES`."""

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


@dataclass
class Context:
    session: Session
    actor: str  # who acts, for the audit log: "admin:<login>", "token:<name>", "link:<kind>:<id>", "system"
    via: str = "api"  # api | ui | cli | system
    user_id: int | None = None  # the administrator, if one acts
    lang: str = "en"
    client_ip: str = ""


@dataclass
class Command:
    name: str
    summary: str
    input: type[BaseModel]
    output: type[BaseModel]
    handler: Callable[[Context, Any], BaseModel]
    method: str
    path: str
    access: Access
    write: bool
    tags: list[str] = field(default_factory=list)


REGISTRY: dict[str, Command] = {}


def command(
    name: str,
    summary: str,
    *,
    input: type[BaseModel],
    output: type[BaseModel],
    method: str,
    path: str,
    access: Access = "admin",
    write: bool | None = None,
    tag: str = "general",
):
    """Register the decorated function `handler(ctx, payload) -> output` as a command. `write` defaults to every
    method but GET."""

    def deco(fn: Callable[[Context, Any], BaseModel]) -> Callable[[Context, Any], BaseModel]:
        if name in REGISTRY:
            raise RuntimeError(f"duplicate command {name}")
        m = method.upper()
        # The public web site passes only /api/v1/public/* to the server (caddy/Caddyfile), so whatever strangers may
        # call lives there and nothing else does.
        if (access != "admin") != path.startswith("/public/"):
            raise RuntimeError(f"{name}: public and link commands go under /public/, administration ones never")
        REGISTRY[name] = Command(name, summary, input, output, fn, m, path, access,
                                 m != "GET" if write is None else write, [tag])
        return fn

    return deco


def run(ctx: Context, name: str, payload: BaseModel | dict[str, Any]) -> BaseModel:
    """Run a command in the caller's session. Write commands get an audit log entry in the same transaction."""
    cmd = REGISTRY[name]
    data = payload if isinstance(payload, cmd.input) else cmd.input.model_validate(payload)
    result = cmd.handler(ctx, data)
    if cmd.write:
        ctx.session.add(AuditLog(actor=ctx.actor, command=name, target=_target(result),
                                 detail=json.dumps(_without_secrets(data.model_dump(mode="json")), ensure_ascii=False)))
    return result


def run_new(ctx_fields: dict[str, Any], name: str, payload: BaseModel | dict[str, Any]) -> BaseModel:
    """Run a command in a session of its own (commit at the end): what the HTTP layer and the CLI call."""
    cmd = REGISTRY[name]
    with db.session(write=cmd.write) as s:
        return run(Context(session=s, **ctx_fields), name, payload)


def _target(result: BaseModel) -> str:
    value = getattr(result, "id", None)
    return "" if value is None else str(value)


def _without_secrets(value: Any) -> Any:
    if isinstance(value, dict):
        return {k: "***" if k in SECRET_FIELDS and v else _without_secrets(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_without_secrets(v) for v in value]
    return value
