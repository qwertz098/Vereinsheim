"""Command registry: every feature is a command (conventions, section 5). The HTTP API (with its OpenAPI description)
is generated from it in `api.py`, and the web app only calls these routes, so people, scripts and AI agents always
use the same functions.

Who may run a command is declared on it (`access`) and checked by the caller's transport before the handler runs:
- `public`: anyone (the club's look, later the website)
- `admin`: a signed-in administrator or an API token, and only from the administration site (VPN, LAN)
- `link`: the handler checks a personal link token itself (sign-up portal, attendance lists)
- `member`: somebody signed in to the members' area (their cookie is checked first); the handler asks
  `memberarea.access.viewer` whose data they may see

Public, link and member commands live under `/public/`, administration commands never do (checked at registration).

The audit log records who ran which command on what, and the names of the fields given, never their values: they
hold addresses, bank data and passwords, which must neither sit in a second place nor outlive a deleted member.
"""

import json
from collections.abc import Callable, Collection
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ValidationError
from sqlalchemy.orm import Session

from . import db, roles
from .i18n import ADDRESS, FORMS, message
from .models import AuditLog, Setting

Access = Literal["public", "admin", "link", "member"]


class CommandError(Exception):
    """An error for the caller: HTTP status, a machine-readable `code` and the arguments of its text. The text is
    made from `i18n.MESSAGES` in the caller's language; the web app shows it as it comes."""

    def __init__(self, code: str, status: int = 400, *args: Any, **extra: Any):
        super().__init__(message(code, "en", *args))
        self.code = code
        self.status = status
        self.args_ = args
        self.extra = extra
        self.form = ADDRESS.get()  # the text is made after the command ran: keep the club's address form

    def text(self, lang: str) -> str:
        return message(self.code, lang, *self.args_, form=self.form)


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
    actor: str  # who acts, for the audit log: "admin:<login>", "token:<name>@<login>", "link:<kind>:<id>",
    # "member:<account>", "system"
    via: str = "api"  # api | ui | cli | system
    user_id: int | None = None  # the administrator, if one acts
    lang: str = "en"
    client_ip: str = ""
    session_hash: str | None = None  # the caller's own sign-in session (cookie; administration or members' area)
    audit_target: str | None = None  # set by a handler whose target is not the input's or answer's id
    rights: Collection[str] | None = None  # what the caller may (roles.py); None: every right (CLI, system)


@dataclass
class FileResult:
    """A command answer that is a file (the logo, later SEPA files): the HTTP layer sends the bytes as they are."""

    content: bytes
    media_type: str
    etag: str
    cache_seconds: int = 0
    filename: str = ""  # set: the browser saves it under this name instead of showing it
    headers: dict[str, str] = field(default_factory=dict)  # extra answer headers (they win over the defaults)
    path: Path | None = None  # set: send this file instead of `content` (large files, streamed from disk)
    delete_after: bool = False  # remove `path` once it is sent (a temporary file)
    load: Callable[[], bytes] | None = None  # read the bytes only when needed (not for a 304), instead of `content`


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
    right: str = "club"  # what an administrator needs to run it (roles.py)
    cache: int = 0  # public JSON answers browsers may keep this many seconds (with an ETag)


REGISTRY: dict[str, Command] = {}

# Refuses a change while this computer may only read (app/shared/core.py sets it).
write_guard: Callable[[Command], None] | None = None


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
    right: str | None = None,
    cache: int = 0,
):
    """Register the decorated function `handler(ctx, payload) -> output` as a command. `write` defaults to every
    method but GET; `audit` (an entry in the audit log) to `write`. Set `audit=True` on reads of sensitive data.
    `right` (roles.RIGHTS) defaults to the one of the tag, for reading or changing."""

    def deco(fn: Callable[[Context, Any], Any]) -> Callable[[Context, Any], Any]:
        if name in REGISTRY:
            raise RuntimeError(f"duplicate command {name}")
        m = method.upper()
        # The public web site passes only /api/v1/public/* to the server (caddy/Caddyfile), so whatever strangers may
        # call lives there and nothing else does.
        if (access != "admin") != path.startswith("/public/"):
            raise RuntimeError(f"{name}: public, link and member commands go under /public/, administration ones never")
        writes = m != "GET" if write is None else write
        needs = right or roles.COMMAND_RIGHTS.get(name) or roles.right_for(tag, m != "GET")
        if needs not in roles.RIGHTS:
            raise RuntimeError(f"{name}: unknown right {needs}")
        REGISTRY[name] = Command(name, summary, input, output, fn, m, path, access, writes,
                                 writes if audit is None else audit, [tag], needs, cache)
        return fn

    return deco


# The address form of the open database: read once in a short session of its own (never in the caller's, which must
# not have a connection or the write lock before its handler asks for one, see coachlinks.check_pin, and may hold a
# form that is not committed yet), and renewed after a commit that changed it (owntexts.set_address).
_address_cache: tuple[object, str] | None = None
_address_changes = 0  # counts the changes, so a form read before one is not kept after it


def _stored_form(s: Session) -> str:
    row = s.get(Setting, "address")
    form = json.loads(row.value).get("form") if row else None
    return form if form in FORMS else FORMS[0]


def address_form(s: Session) -> str:
    """The club's address form for German texts as committed (owntexts.ClubAddress, stored under "address"): "sie" or
    "du". A session of another database (the demo club built aside, a restore's copy) is asked itself."""
    global _address_cache
    engine = db.engine()
    if getattr(s.get_bind(), "pool", None) is not engine.pool:  # sessions that write have an engine of their own
        return _stored_form(s)
    if _address_cache is not None and _address_cache[0] is engine:
        return _address_cache[1]
    seen = _address_changes
    with db.session() as own:
        form = _stored_form(own)
    if seen == _address_changes:
        _address_cache = (engine, form)
    return form


def forget_address_form() -> None:
    global _address_cache, _address_changes
    _address_cache = None
    _address_changes += 1


def run(ctx: Context, name: str, payload: BaseModel | dict[str, Any], *,
        audit_later: list[tuple[str, str, str, list[str]]] | None = None) -> Any:
    """Run a command in the caller's session; an audit entry goes into the same transaction (or, with `audit_later`,
    is handed back to be written by the caller: run_new's audited reads). Texts made meanwhile address members in the
    club's form (i18n.ADDRESS)."""
    token = ADDRESS.set(address_form(ctx.session))
    try:
        return _run(ctx, name, payload, audit_later)
    finally:
        ADDRESS.reset(token)


def _run(ctx: Context, name: str, payload: BaseModel | dict[str, Any],
         audit_later: list[tuple[str, str, str, list[str]]] | None) -> Any:
    cmd = REGISTRY[name]
    if cmd.access == "admin" and ctx.rights is not None and not roles.allows(ctx.rights, cmd.right):
        raise CommandError("forbidden", 403)
    if cmd.write and write_guard is not None:
        write_guard(cmd)
    if isinstance(payload, cmd.input):
        data = payload
    else:
        try:
            data = cmd.input.model_validate(payload)
        except ValidationError as exc:
            raise input_error(exc) from exc
    result = cmd.handler(ctx, data)
    if cmd.audit:
        target, fields = ctx.audit_target or _target(data, result), sorted(data.model_fields_set - {"id"})
        if audit_later is not None:
            audit_later.append((ctx.actor, name, target, fields))
        else:
            audit(ctx, name, target, fields)
    return result


def run_new(name: str, payload: BaseModel | dict[str, Any], **ctx_fields: Any) -> Any:
    """Run a command in a session of its own (commit at the end): what the HTTP layer and the CLI call."""
    cmd = REGISTRY[name]
    if cmd.audit and not cmd.write:
        # An audited read (a coach's address book, an export): read without the write lock, then write the audit
        # entry in a short transaction of its own. Holding the write lock for the whole read made every writer wait,
        # and 40 coach requests at once ran into "database is locked". The answer goes out only once the entry is
        # written.
        later: list[tuple[str, str, str, list[str]]] = []
        with db.session() as s:
            result = run(Context(session=s, **ctx_fields), name, payload, audit_later=later)
        with db.session(write=True) as s:
            for actor, command_name, target, fields in later:
                s.add(AuditLog(actor=actor, command=command_name, target=target,
                               detail=json.dumps({"fields": fields})))
        return result
    with db.session(write=cmd.write) as s:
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
