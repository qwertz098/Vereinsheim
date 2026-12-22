"""Settings › Docs: connecting to Docs, choosing which kinds of documents get a readable copy there, disconnecting."""

from typing import Annotated

from pydantic import BaseModel, Field, StringConstraints
from sqlalchemy import func, select

from .. import auth, commands, crypto, demoguard, modules, worker
from ..commands import CommandError, Context, command
from ..i18n import MESSAGES, message
from ..models import StoredFile
from ..schemas import Empty, In, Ok, Out
from . import ask, core, sync
from .client import Client, DocsError, Refused, url_problem
from .kinds import KINDS
from .models import DocsCopy

TAG = "docs"
SHOWN = 50  # refused documents listed

Address = Annotated[str, StringConstraints(min_length=1, max_length=300)]
Secret = Annotated[str, StringConstraints(max_length=500, pattern=r"^[!-~]*$")]  # goes into an HTTP header


class KindOut(Out):
    kind: str  # the web app names it
    module: str  # "" the core; else the module it belongs to
    module_on: bool
    on: bool
    stored: int
    waiting: int
    refused: int


class RefusedOut(Out):
    kind: str
    name: str
    reason: str


class LinkOut(Out):
    connected: bool
    url: str
    own_url: str
    web_url: str
    paused: bool  # after a restore: nothing happens until the board continues (docs_link_run)
    leaving: bool  # disconnecting: `copies` are still to be removed from Docs
    kinds: list[KindOut]
    copies: int
    refused: list[RefusedOut]
    last_ok_at: str
    error: str  # why the last run failed ("" it did not)
    next_try_at: str
    asked_at: str  # when Docs last asked who may read ("" not since the server started)


def _out(ctx: Context) -> LinkOut:
    s = ctx.session
    cfg, state = core.load(s), core.load_state(s)
    counts: dict[tuple[str, str], int] = {(k, st): n for k, st, n in s.execute(
        select(DocsCopy.kind, DocsCopy.state, func.count()).group_by(DocsCopy.kind, DocsCopy.state))}
    on = modules.enabled(s)
    kinds = [KindOut(kind=k.key, module=k.module, module_on=not k.module or on.get(k.module, False), on=cfg.on(k.key),
                     stored=counts.get((k.key, "stored"), 0), refused=counts.get((k.key, "refused"), 0),
                     waiting=counts.get((k.key, "waiting"), 0) + counts.get((k.key, "sent"), 0))
             for k in KINDS.values()]
    refused = [RefusedOut(kind=kind, name=name,
                          reason=message(reason, ctx.lang, name) if reason in MESSAGES else reason)
               for kind, reason, name in s.execute(
                   select(DocsCopy.kind, DocsCopy.reason, StoredFile.name)
                   .join(StoredFile, StoredFile.id == DocsCopy.file_id).where(DocsCopy.state == "refused")
                   .order_by(DocsCopy.id.desc()).limit(SHOWN))]
    error = message(state.error, ctx.lang, state.detail) if state.error else ""
    return LinkOut(connected=bool(cfg.url), url=cfg.url, own_url=cfg.own_url, web_url=cfg.web_url, paused=cfg.paused,
                   leaving=cfg.leaving, kinds=kinds, copies=sum(counts.values()), refused=refused,
                   last_ok_at=state.last_ok_at, error=error, next_try_at=state.next_try_at if error else "",
                   asked_at=ask.last_asked[0].isoformat() if ask.last_asked else "")


@command("docs_link", "The link to Docs: whether the club is connected, which kinds of documents get a readable copy "
         "there, how many are stored, waiting or refused, and how the last run went.", input=Empty, output=LinkOut,
         method="GET", path="/docs/link", tag=TAG)
def docs_link(ctx: Context, _: Empty) -> LinkOut:
    return _out(ctx)


class ConnectIn(In):
    url: Address  # Docs, as this server reaches it
    own_url: Address  # this server, as Docs reaches it
    web_url: Annotated[str, StringConstraints(max_length=300)] = Field(
        default="", description="Docs as people open it in the browser, for a link in Settings; may stay empty.")
    token: Secret = Field(default="", description="The service token made in Docs for the app “vereinsheim”; left out, "
                                                  "the stored one stays (same address only).")
    read_token: Secret = Field(default="", description="Only when Docs' server sets the link in its environment: "
                               "the value of DOCS_APP_VEREINSHEIM_CAN_READ_TOKEN there.")
    kinds: dict[str, bool] = Field(default={}, description="The kinds of documents to send, chosen before anything "
                                   "goes; left out, they stay as they are.")
    remove_unknown: bool = Field(default=False, description="Docs holds documents of the app “vereinsheim” that this "
                                 "database does not know: connect anyway and move them to Docs' trash.")


def _clean(url: str) -> str:
    url = url.rstrip("/")
    if problem := url_problem(url):
        raise CommandError(problem, 422, url)
    return url


def _failed(exc: DocsError | Refused) -> CommandError:
    if isinstance(exc, DocsError):
        # a wrong token or address is the input's fault, not a failing server
        return CommandError(exc.code, 502 if exc.code == "docs_unreachable" else 409, exc.detail)
    if exc.code in ("app_scope", "owner_app", "links_by_app", "people_only"):
        return CommandError("docs_wrong_app", 409)
    if exc.code == "env_link":
        return CommandError("docs_env_link", 409)
    return CommandError("docs_refused", 409, exc.reason or f"HTTP {exc.status}")


def _check_unknown(docs: Client, agreed: bool) -> None:
    if not agreed and (found := len(sync.unknown(docs))):
        raise CommandError("docs_unknown_documents", 409, found, count=found)


@command("docs_link_connect", "Connect to Docs, or change the addresses or the token: checks the service token, gives "
         "Docs a token of its own to ask who may read a document, and starts sending the kinds switched on. The "
         "address of Docs changes only by disconnecting first while copies are there.",
         input=ConnectIn, output=Ok, method="POST", path="/docs/link", write=False, audit=False, tag=TAG)
def docs_link_connect(ctx: Context, p: ConnectIn) -> Ok:
    # a read session: Docs may take its time, and no write lock is held meanwhile (like message_settings_test)
    if demoguard.active():
        raise CommandError("demo_blocked", 403)
    s = ctx.session
    url, own_url = _clean(p.url), _clean(p.own_url)
    web_url = p.web_url.strip().rstrip("/")
    if web_url and url_problem(web_url) == "docs_bad_url":
        raise CommandError("docs_bad_url", 422, web_url)
    _check_kinds(p.kinds)
    if p.read_token and len(p.read_token) < 20:  # Docs' own limit
        raise CommandError("docs_read_token_short", 422)
    before = core.load(s)
    if before.leaving:
        raise CommandError("docs_leaving", 409)
    same = before.url == url
    if before.url and not same and s.scalar(select(func.count()).select_from(DocsCopy)) and not before.paused:
        raise CommandError("docs_other_address", 409)
    if not p.token and not (same and before.token_enc):
        raise CommandError("docs_token_missing", 422)
    try:
        docs = Client(url, p.token, ctx.lang) if p.token else core.client(before)
        _check_unknown(docs, p.remove_unknown)
        read_token = p.read_token
        if not read_token:
            read_token = auth.new_token()
            try:
                docs.set_link(own_url, read_token)
            except Refused as exc:
                if exc.status in (404, 405):
                    raise CommandError("docs_too_old", 409) from exc
                raise
    except (DocsError, Refused) as exc:
        raise _failed(exc) from exc
    token_enc = crypto.encrypt(p.token) if p.token else before.token_enc
    fields = sorted(p.model_fields_set)

    def save(w) -> None:
        cfg = core.load(w).model_copy(update={
            "url": url, "own_url": own_url, "web_url": web_url, "token_enc": token_enc,
            "read_token_hash": auth.token_hash(read_token), "kinds": {**before.kinds, **p.kinds},
            "lang": before.lang if before.url else ctx.lang, "paused": False})
        core.store(w, cfg)
        sync.try_again(w)
        commands.audit(Context(session=w, actor=ctx.actor), "docs_link_connect", "", fields)

    worker.write(save)
    sync.wake()
    return Ok()


def _check_kinds(kinds: dict[str, bool]) -> None:
    if unknown := sorted(set(kinds) - set(KINDS)):
        raise CommandError("docs_unknown_kind", 422, ", ".join(unknown))


class KindsIn(In):
    kinds: dict[str, bool]


@command("docs_link_update", "Choose the kinds of documents that get a readable copy in Docs. A kind switched on takes "
         "in the documents that are there; one switched off removes its copies from Docs. The documents here stay.",
         input=KindsIn, output=LinkOut, method="PATCH", path="/docs/link", tag=TAG)
def docs_link_update(ctx: Context, p: KindsIn) -> LinkOut:
    cfg = _connected(ctx)
    _check_kinds(p.kinds)
    core.store(ctx.session, cfg.model_copy(update={"kinds": {**cfg.kinds, **p.kinds}}))
    _wake_after_commit(ctx)
    return _out(ctx)


def _connected(ctx: Context) -> core.DocsConfig:
    cfg = core.load(ctx.session)
    if not cfg.url:
        raise CommandError("docs_not_connected", 409)
    if cfg.leaving:
        raise CommandError("docs_leaving", 409)
    return cfg


def _wake_after_commit(ctx: Context) -> None:
    from sqlalchemy import event

    event.listen(ctx.session, "after_commit", lambda _s: sync.wake(), once=True)


class RunIn(In):
    remove_unknown: bool = Field(default=False, description="After a restore: move documents Docs has but this "
                                 "database does not know to Docs' trash.")


@command("docs_link_run", "Look now: compare both sides, send what is waiting, try refused documents again. After a "
         "backup was restored this also continues the paused link; documents in Docs the restored database does not "
         "know are named first (409) and removed only with `remove_unknown`.",
         input=RunIn, output=Ok, method="POST", path="/docs/link/run", write=False, audit=False, tag=TAG)
def docs_link_run(ctx: Context, p: RunIn) -> Ok:
    if demoguard.active():
        raise CommandError("demo_blocked", 403)
    cfg = core.load(ctx.session)
    if not cfg.url:
        raise CommandError("docs_not_connected", 409)
    if cfg.paused:
        try:
            _check_unknown(core.client(cfg), p.remove_unknown)
        except (DocsError, Refused) as exc:
            raise _failed(exc) from exc

    def save(w) -> None:
        core.store(w, core.load(w).model_copy(update={"paused": False}))
        sync.try_again(w)
        commands.audit(Context(session=w, actor=ctx.actor), "docs_link_run", "", sorted(p.model_fields_set))

    worker.write(save)
    sync.wake()
    return Ok()


class DisconnectIn(In):
    leave_copies: bool = Field(default=False, description="Forget the link at once without removing the copies: only "
                               "when Docs no longer exists. Nobody can read copies left in Docs.")


@command("docs_link_disconnect", "Disconnect from Docs: the copies go to Docs' trash (emptied after 30 days), then the "
         "link is forgotten. The documents here stay.", input=DisconnectIn, output=LinkOut, method="POST",
         path="/docs/link/disconnect", tag=TAG)
def docs_link_disconnect(ctx: Context, p: DisconnectIn) -> BaseModel:
    s = ctx.session
    cfg = core.load(s)
    if not cfg.url:
        raise CommandError("docs_not_connected", 409)
    if cfg.paused and not p.leave_copies:  # perhaps a trial copy of the club: it must not clear the club's documents
        raise CommandError("docs_paused", 409)
    if p.leave_copies or not s.scalar(select(func.count()).select_from(DocsCopy)):
        sync.forget(s)
    else:
        core.store(s, cfg.model_copy(update={"leaving": True}))
        core.store_state(s, core.load_state(s).model_copy(update={"next_try_at": "", "failures": 0,
                                                                 "error": "", "detail": ""}))
        _wake_after_commit(ctx)
    s.flush()
    s.expire_all()
    return _out(ctx)
