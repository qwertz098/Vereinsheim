"""Commands of the module "mail" (mailserver.py): settings and status, set-up, DNS, function addresses, lists,
mailboxes, the sync. Every command checks the module first.

Commands that talk to the mail server run in a read session (write=False) and write their result afterwards in a
short write session of their own (`_commit`, with the audit entry), so the SQLite write lock is never held while the
network is waited for.
"""

import os
import secrets
import time
from collections.abc import Callable, Iterator
from typing import Annotated, Any, Literal

from pydantic import AfterValidator, BaseModel, BeforeValidator, Field, StringConstraints
from sqlalchemy import select
from sqlalchemy.orm import Session

from . import commands, crypto, links, mailrules, modules, stalwart, worker
from . import mailserver as ms
from . import settings as club_settings
from .archive import check_not_archived
from .commands import CommandError, Context, FileResult, NotFound, command
from .dates import today
from .i18n import MESSAGES, message
from .models import Department, Job, Member, SportGroup, utcnow
from .schemas import ById, Empty, In, Ok, Out, Password, ShortText

worker.MODULE_OF["mail_sync"] = "mail"


def _lower(v: Any) -> Any:
    return v.strip().lower() if isinstance(v, str) else v


def _email(v: str) -> str:
    if not mailrules.valid_address(v):
        raise ValueError("not an e-mail address")
    return v


Local = Annotated[str, BeforeValidator(_lower),
                  StringConstraints(min_length=1, max_length=64, pattern=mailrules.LOCAL_RE.pattern)]
Host = Annotated[str, BeforeValidator(_lower),
                 StringConstraints(max_length=253, pattern=r"^$|^[a-z0-9.-]+\.[a-z]{2,}$")]
Secret = Annotated[str, StringConstraints(strip_whitespace=False, max_length=1024)]
Address = Annotated[str, BeforeValidator(_lower), StringConstraints(min_length=3, max_length=254),
                    AfterValidator(_email)]
STATUS_TTL = 30.0  # seconds the server's state is kept for the status page


def _require(ctx: Context) -> None:
    modules.require(ctx, "mail")


def _commit(ctx: Context, name: str, target: str, fields: list[str], fn: Callable[[Session], Any]) -> Any:
    """Write after talking to the server: a short write session of its own, with the audit entry."""
    def work(s: Session) -> Any:
        result = fn(s)
        commands.audit(Context(session=s, actor=ctx.actor), name, target, fields)
        return result

    return worker.write(work)


def _texts(warnings: list[ms.Warn], lang: str) -> list[str]:
    return [message(code, lang, *args) for code, args in warnings]


# --- settings --------------------------------------------------------------------------------------------------------

class MailSettingsOut(Out):
    domain: str
    hostname: str
    domain_from_env: bool  # VH_MAIL_DOMAIN / VH_MAIL_HOST set: changed in .env, not here
    api_url: str
    api_account: str  # Vereinsheim's own account on the mail server; "" = still the recovery administrator
    outgoing: Literal["relay", "direct"]
    relay_host: str
    relay_port: int
    relay_tls: Literal["starttls", "tls"]
    relay_user: str
    relay_secret_set: bool
    send_via_own: bool
    sender_local: str
    default_quota_mb: int
    lock_when_left: bool
    auto_sync: bool


def _settings_out(cfg: ms.MailConfig) -> MailSettingsOut:
    domain, host = ms.domain_of(cfg)
    env_d, env_h = ms.env_domain()
    return MailSettingsOut(**cfg.model_dump(include={"outgoing", "relay_host", "relay_port", "relay_tls", "relay_user",
                                                     "send_via_own", "sender_local", "default_quota_mb",
                                                     "lock_when_left", "auto_sync"}),
                           domain=domain, hostname=host, domain_from_env=bool(env_d or env_h), api_url=ms.api_url(),
                           api_account=cfg.api_user, relay_secret_set=bool(cfg.relay_secret_enc))


class MailSettingsUpdate(In):
    """Fields left out stay; the relay password given as "" is removed."""

    domain: Host | None = None
    hostname: Host | None = None
    outgoing: Literal["relay", "direct"] | None = None
    relay_host: Host | None = None
    relay_port: Annotated[int, Field(ge=1, le=65535)] | None = None
    relay_tls: Literal["starttls", "tls"] | None = None
    relay_user: ShortText | None = None
    relay_secret: Secret | None = None
    send_via_own: bool | None = None
    sender_local: Local | None = None
    default_quota_mb: Annotated[int, Field(ge=0, le=1_000_000)] | None = None
    lock_when_left: bool | None = None
    auto_sync: bool | None = None


@command("mail_settings", "Settings of the club's mail server (module mail); secrets are only shown as set or not.",
         input=Empty, output=MailSettingsOut, method="GET", path="/mail/settings", tag="mail")
def mail_settings(ctx: Context, _: Empty) -> MailSettingsOut:
    _require(ctx)
    return _settings_out(ms.load_config(ctx.session))


def _site_host() -> str:
    return os.environ.get("VH_SITE", "").strip().lower()


@command("mail_settings_update", "Change the mail server settings: domain and server name (unless set in .env), "
         "outgoing mail (relay through the provider or direct), sending for Vereinsheim.",
         input=MailSettingsUpdate, output=MailSettingsOut, method="PATCH", path="/mail/settings", tag="mail")
def mail_settings_update(ctx: Context, p: MailSettingsUpdate) -> MailSettingsOut:
    _require(ctx)
    s = ctx.session
    cfg = ms.load_config(s)
    env_d, env_h = ms.env_domain()
    if (p.domain is not None and env_d and p.domain != env_d) or (p.hostname is not None and env_h
                                                                  and p.hostname != env_h):
        raise CommandError("mail_domain_from_env", 409)
    changes = p.model_dump(exclude_none=True, exclude={"relay_secret"})
    if env_d:
        changes.pop("domain", None)
    if env_h:
        changes.pop("hostname", None)
    cfg = cfg.model_copy(update=changes)
    host = ms.domain_of(cfg)[1]
    if host and host == _site_host():
        raise CommandError("mail_host_is_site", 409, host)
    if cfg.send_via_own:
        data = ms.load_data(s)
        if _taken(data, cfg.sender_local) or cfg.sender_local in (*mailrules.RESERVED, ms.API_LOCAL):
            raise CommandError("mail_address_taken", 409, cfg.sender_local)
        if not cfg.sender_secret_enc:
            cfg.sender_secret_enc = ms.new_sender_secret()
    if p.relay_secret is not None:
        cfg.relay_secret_enc = crypto.encrypt(p.relay_secret)
    club_settings.store(s, "mail", cfg)
    _STATUS.clear()
    return _settings_out(cfg)


# --- status ----------------------------------------------------------------------------------------------------------

ServerState = Literal["ready", "rights_old", "setup", "restart", "unreachable", "unauthorized", "no_credentials",
                      "weak_secret", "not_configured"]
_STATUS: dict[str, tuple[float, str, str]] = {}  # key -> (expires, state, version)


def _server_state(cfg: ms.MailConfig) -> tuple[str, str]:
    """(state, version) of the server, asked with a short timeout and kept for 30 seconds."""
    domain, host = ms.domain_of(cfg)
    if not domain or not host:
        return "not_configured", ""
    key = f"{domain}|{cfg.api_user}|{cfg.setup_at}"
    hit = _STATUS.get(key)
    if hit and hit[0] > time.monotonic():
        return hit[1], hit[2]
    version = ""
    try:
        client = ms.client_for(cfg, timeout=3.0)
        try:
            client.all("Domain")
            state, version = "ready" if ms.rights_current(cfg) else "rights_old", client.version()
        except stalwart.MailServerError as exc:
            if exc.code != "mail_refused":
                raise
            client.singleton("Bootstrap")  # only answers in bootstrap mode
            state = "restart" if cfg.setup_at else "setup"
    except stalwart.MailServerError as exc:
        state = "unauthorized" if exc.code == "mail_unauthorized" else "unreachable"
    except CommandError as exc:
        state = "weak_secret" if exc.code == "mail_weak_secret" else "no_credentials"
    _STATUS.clear()
    _STATUS[key] = (time.monotonic() + STATUS_TTL, state, version)
    return state, version


class MailStatus(Out):
    configured: bool
    server: ServerState
    server_text: str  # the state in the reader's language
    own_account: bool  # Vereinsheim uses its own account (VH_MAIL_ADMIN_PASSWORD can be removed)
    stalwart_version: str  # the version this module was built for
    server_version: str  # what the server names ("" if it does not)
    version_warning: str
    addresses: int
    lists: int
    mailboxes: int
    last_sync_at: str
    last_sync_ok: bool | None
    failures: int
    pending_changes: bool  # Vereinsheim's data changed since the last sync


@command("mail_status", "Whether the mail server answers, how much is set up, and the last sync.", input=Empty,
         output=MailStatus, method="GET", path="/mail/status", tag="mail")
def mail_status(ctx: Context, _: Empty) -> MailStatus:
    _require(ctx)
    s = ctx.session
    cfg, data, st = ms.load_config(s), ms.load_data(s), ms.load_state(s)
    state, version = _server_state(cfg)
    warning = ""
    if version and not version.startswith(f"{stalwart.STALWART_MAJOR}."):
        warning = message("mail_version_other", ctx.lang, version, stalwart.STALWART_VERSION)
    configured = all(ms.domain_of(cfg))
    pending = configured and ms.wanted_fingerprint(ms.desired(s, cfg, data)) != st.wanted_fingerprint
    return MailStatus(configured=configured, server=state,
                      server_text=message(f"mail_state_{state}", ctx.lang, ms.MIN_SECRET),
                      own_account=bool(cfg.api_user), stalwart_version=stalwart.STALWART_VERSION,
                      server_version=version, version_warning=warning, addresses=len(data.addresses),
                      lists=len(data.lists), mailboxes=len(data.mailboxes), last_sync_at=st.last_sync_at,
                      last_sync_ok=st.log[0].ok if st.log else None, failures=st.failures, pending_changes=pending)


# --- first set-up and Vereinsheim's own account ----------------------------------------------------------------------

@command("mail_server_setup", "First start of a new mail server: hand it the domain and server name (Stalwart's "
         "bootstrap). Afterwards restart the mail container once.", input=Empty, output=Ok, method="POST",
         path="/mail/setup", tag="mail", write=False, audit=False)
def mail_server_setup(ctx: Context, _: Empty) -> Ok:
    _require(ctx)
    cfg = ms.load_config(ctx.session)
    domain, host = ms.ready(cfg)
    if host == _site_host():
        raise CommandError("mail_host_is_site", 409, host)
    try:
        # No certificate request yet: the first sync makes the ACME provider with HTTP-01 (Caddy holds port 443).
        ms.client_for(cfg).set("Bootstrap", update={"singleton": {
            "defaultHostname": host, "defaultDomain": domain, "requestTlsCertificate": False,
            "generateDkimKeys": True, "tracer": {"@type": "Stdout"}}})
    except stalwart.MailServerError as exc:
        raise ms.server_error(exc) from None

    def mark(s: Session) -> None:
        c = ms.load_config(s)
        c.setup_at = utcnow()
        club_settings.store(s, "mail", c)

    _commit(ctx, "mail_server_setup", "", [], mark)
    _STATUS.clear()
    return Ok()


@command("mail_connect", "Give Vereinsheim its own administrator account on the mail server with only the rights it "
         "needs; afterwards VH_MAIL_ADMIN_PASSWORD can be removed from .env.", input=Empty,
         output=MailSettingsOut, method="POST", path="/mail/connect", tag="mail", write=False, audit=False)
def mail_connect(ctx: Context, _: Empty) -> MailSettingsOut:
    _require(ctx)
    cfg = ms.load_config(ctx.session)
    domain, _host = ms.ready(cfg)
    password = secrets.token_urlsafe(30)
    login = f"{ms.API_LOCAL}@{domain}"
    try:
        client = ms.recovery_client(cfg)
        remote = stalwart.read(client, domain)
        if remote.domain is None:
            raise CommandError("mail_sync_first", 409)
        users = stalwart.ids_on(client.singleton("Authentication").get("defaultUserRoleIds"))
        roles = [r for r in client.all("Role") if str(r.get("description", "")).startswith(stalwart.MARKER)]
        perms = stalwart.jset(stalwart.API_PERMISSIONS)
        if roles:
            role_id = str(roles[0]["id"])
            client.set("Role", update={role_id: {"enabledPermissions": perms}})
        else:
            role_id = client.create("Role", {"description": f"{stalwart.MARKER} Vereinsheim API",
                                             "enabledPermissions": perms, "disabledPermissions": {}, "roleIds": {}})
        fields = {"roles": {"@type": "Custom", "roleIds": stalwart.jset({role_id, *users})},
                  "credentials": stalwart.jlist([{"@type": "Password", "secret": password}]),
                  "description": f"{stalwart.MARKER} Vereinsheim api", "permissions": {"@type": "Inherit"}}
        have = remote.accounts.get(ms.API_LOCAL)
        if have is not None and not stalwart.ours(have):
            raise CommandError("mail_address_taken", 409, ms.API_LOCAL)
        if have is None:
            client.create("Account", {"@type": "User", "name": ms.API_LOCAL, "domainId": str(remote.domain["id"]),
                                      **fields})
        else:
            client.set("Account", update={str(have["id"]): fields})
        stalwart.Client(ms.api_url(), login, password, 10.0).all("Domain")  # the new access works
    except stalwart.MailServerError as exc:
        raise ms.server_error(exc) from None

    def save(s: Session) -> ms.MailConfig:
        c = ms.load_config(s)
        c.api_user, c.api_secret_enc, c.api_rights = login, crypto.encrypt(password), ms.rights_fingerprint()
        club_settings.store(s, "mail", c)
        state = ms.load_state(s)
        state.wanted_fingerprint, state.failures = "", 0  # the next check syncs what the account could not do before
        club_settings.store(s, "mail_state", state)
        return c

    _STATUS.clear()
    return _settings_out(_commit(ctx, "mail_connect", "", [], save))


# --- DNS and autoconfig ----------------------------------------------------------------------------------------------

class DnsRecord(Out):
    type: str
    name: str
    value: str  # may hold {ip} or {provider}: the web app names them in the reader's language
    note: str  # i18n key of the web app explaining it ("" none)
    from_server: bool = False  # read from the mail server (DKIM)


class DnsOut(Out):
    records: list[DnsRecord]
    zone_file: str  # the mail server's own view of the zone ("" when it cannot be reached)
    server_error: str  # text in the reader's language when the mail server could not be asked


@command("mail_dns", "The DNS records the club has to set at its domain provider for the mail server (MX, SPF, "
         "DKIM, DMARC, PTR, autoconfig).", input=Empty, output=DnsOut, method="GET", path="/mail/dns", tag="mail")
def mail_dns(ctx: Context, _: Empty) -> DnsOut:
    _require(ctx)
    cfg = ms.load_config(ctx.session)
    domain, host = ms.ready(cfg)
    records = [DnsRecord(**r.__dict__) for r in mailrules.dns_records(domain, host, cfg.outgoing == "direct")]
    error, zone = "", ""
    try:
        client = ms.client_for(cfg, timeout=5.0)
        dom = next((d for d in client.all("Domain") if str(d.get("name", "")).lower() == domain), None)
        if dom is not None:
            zone = str(dom.get("dnsZoneFile") or "")
            records += [DnsRecord(type="TXT", name=n, value=v, note="mail.dns.notes.dkim", from_server=True)
                        for n, v in stalwart.dkim_records(client, str(dom["id"]), domain)]
    except stalwart.MailServerError as exc:
        error = message(exc.code, ctx.lang, exc.detail)
    except CommandError as exc:
        error = exc.text(ctx.lang)
    return DnsOut(records=records, zone_file=zone, server_error=error)


class AutoconfigQuery(In):
    emailaddress: Annotated[str, StringConstraints(max_length=254)] = ""  # sent by Thunderbird, not used


@command("mail_autoconfig", "Mail client settings in the autoconfig format (Thunderbird, K-9, many phone apps); "
         "Caddy serves it at autoconfig.<domain>/mail/config-v1.1.xml.", input=AutoconfigQuery, output=None,
         method="GET", path="/public/mail/autoconfig", access="public", tag="mail")
def mail_autoconfig(ctx: Context, _: AutoconfigQuery) -> FileResult:
    cfg = ms.load_config(ctx.session)
    domain, host = ms.domain_of(cfg)
    if not modules.enabled(ctx.session).get("mail") or not domain or not host:
        raise NotFound()
    look = club_settings.load(ctx.session, "look", club_settings.ClubLook)
    xml = mailrules.autoconfig_xml(domain, host, look.name).encode()
    return FileResult(xml, "application/xml", mailrules.fingerprint(xml)[:16], 3600)


# --- names -----------------------------------------------------------------------------------------------------------

def _taken(data: ms.MailData, local: str, own: tuple[str, int] | None = None) -> bool:
    names = [("address", a.id, a.local) for a in data.addresses] + [("list", x.id, x.local) for x in data.lists] + \
            [("mailbox", b.member_id, b.local) for b in data.mailboxes]
    return any(n == local and (kind, i) != own for kind, i, n in names)


def _check_local(s: Session, data: ms.MailData, local: str, own: tuple[str, int] | None = None,
                 reserved_ok: bool = False) -> None:
    cfg = ms.load_config(s)
    if local in mailrules.RESERVED and not reserved_ok:
        raise CommandError("mail_reserved", 409, local)
    if _taken(data, local, own) or local == ms.API_LOCAL or (cfg.send_via_own and local == cfg.sender_local):
        raise CommandError("mail_address_taken", 409, local)


def _check_ref(s: Session, kind: str, ref_id: int | None) -> None:
    model = {"department": Department, "group": SportGroup}.get(kind)
    if model is not None and (ref_id is None or s.get(model, ref_id) is None):
        raise CommandError("mail_unknown_ref", 400)


def _ref_names(s: Session) -> dict[tuple[str, int], str]:
    return {("department", d.id): d.name for d in s.scalars(select(Department))} | \
           {("group", g.id): g.name for g in s.scalars(select(SportGroup))}


# --- function addresses ----------------------------------------------------------------------------------------------

class AddressIn(In):
    local: Local
    kind: Literal["club", "department", "group", "function"]
    ref_id: int | None = None
    who: Literal["contact", "deputy", "both"] = "contact"
    member_ids: Annotated[list[int], Field(max_length=20)] = []
    board: bool = False
    description: ShortText = ""


class AddressUpdate(In):
    id: int
    local: Local | None = None
    who: Literal["contact", "deputy", "both"] | None = None
    member_ids: Annotated[list[int], Field(max_length=20)] | None = None
    board: bool | None = None
    description: ShortText | None = None


class AddressOut(Out):
    id: int
    address: str
    local: str
    kind: str
    ref_id: int | None
    ref_name: str
    who: str
    member_ids: list[int]
    member_names: list[str]  # names of member_ids, in the same order ("" for a deleted member)
    board: bool
    description: str
    recipients: list[str]  # where mail goes today
    external: list[str]  # of these, addresses outside the club's domain (forwarding may be refused, see guide)
    warnings: list[str]  # in the reader's language


class AddressList(Out):
    items: list[AddressOut]


def _addresses_out(s: Session, lang: str) -> AddressList:
    cfg, data = ms.load_config(s), ms.load_data(s)
    domain, _ = ms.domain_of(cfg)
    r = ms.resolve(s, cfg, data)
    names = _ref_names(s)
    ids = {i for a in data.addresses for i in a.member_ids}
    people = {m.id: f"{m.first_name} {m.last_name}" for m in s.scalars(select(Member).where(Member.id.in_(ids)))}
    items = []
    for a in sorted(data.addresses, key=lambda a: a.local):
        warnings = [message(code, lang, f"{a.local}@{domain}", *args) for code, args in r.warnings.get(a.local, [])]
        if not r.recipients[a.local]:
            warnings.append(message("mail_warn_nobody", lang, f"{a.local}@{domain}"))
        if r.external[a.local]:
            warnings.append(message("mail_warn_external", lang, ", ".join(r.external[a.local])))
        items.append(AddressOut(**a.model_dump(), address=f"{a.local}@{domain}",
                                ref_name=names.get((a.kind, a.ref_id or 0), ""),
                                member_names=[people.get(i, "") for i in a.member_ids],
                                recipients=sorted(r.recipients[a.local]), external=r.external[a.local],
                                warnings=warnings))
    return AddressList(items=items)


@command("mail_address_list", "Function addresses (vorstand@, kasse@, tennis@ …) and where their mail goes today.",
         input=Empty, output=AddressList, method="GET", path="/mail/addresses", tag="mail")
def mail_address_list(ctx: Context, _: Empty) -> AddressList:
    _require(ctx)
    return _addresses_out(ctx.session, ctx.lang)


def _check_members(s: Session, ids: list[int]) -> None:
    for i in ids:
        if s.get(Member, i) is None:
            raise CommandError("unknown_member", 400, i)


@command("mail_address_create", "Add a function address: to the contact person (or deputy) of the club, a "
         "department or group, or to members holding a function.", input=AddressIn, output=AddressList,
         method="POST", path="/mail/addresses", tag="mail")
def mail_address_create(ctx: Context, p: AddressIn) -> AddressList:
    _require(ctx)
    s = ctx.session
    data = ms.load_data(s)
    _check_local(s, data, p.local, reserved_ok=True)
    _check_ref(s, p.kind, p.ref_id)
    _check_members(s, p.member_ids)
    data.addresses.append(ms.FunctionAddress(id=data.next_id, **p.model_dump(exclude={"ref_id"}),
                                             ref_id=p.ref_id if p.kind in ("department", "group") else None))
    data.next_id += 1
    ms.store_data(s, data)
    return _addresses_out(s, ctx.lang)


@command("mail_address_update", "Change a function address (address, whom it reaches, board, description).",
         input=AddressUpdate, output=AddressList, method="PATCH", path="/mail/addresses/{id}", tag="mail")
def mail_address_update(ctx: Context, p: AddressUpdate) -> AddressList:
    _require(ctx)
    s = ctx.session
    data = ms.load_data(s)
    a = next((x for x in data.addresses if x.id == p.id), None)
    if a is None:
        raise NotFound()
    if p.local is not None:
        _check_local(s, data, p.local, ("address", a.id), reserved_ok=True)
    if p.member_ids is not None:
        _check_members(s, p.member_ids)
    for k, v in p.model_dump(exclude_none=True, exclude={"id"}).items():
        setattr(a, k, v)
    ms.store_data(s, data)
    return _addresses_out(s, ctx.lang)


@command("mail_address_delete", "Remove a function address (the next sync removes it from the server).",
         input=ById, output=AddressList, method="DELETE", path="/mail/addresses/{id}", tag="mail")
def mail_address_delete(ctx: Context, p: ById) -> AddressList:
    _require(ctx)
    data = ms.load_data(ctx.session)
    if not any(a.id == p.id for a in data.addresses):
        raise NotFound()
    data.addresses = [a for a in data.addresses if a.id != p.id]
    ms.store_data(ctx.session, data)
    return _addresses_out(ctx.session, ctx.lang)


@command("mail_addresses_generate", "Add the addresses every domain needs (postmaster@, abuse@, to the club's "
         "contact person) and one for every department and group that has none yet (its name, e.g. tennis@, u12@), "
         "to its contact person.", input=Empty, output=AddressList, method="POST", path="/mail/addresses/generate",
         tag="mail")
def mail_addresses_generate(ctx: Context, _: Empty) -> AddressList:
    _require(ctx)
    s = ctx.session
    data = ms.load_data(s)
    have = {(a.kind, a.ref_id) for a in data.addresses}
    for local in mailrules.RESERVED:
        if not _taken(data, local):
            data.addresses.append(ms.FunctionAddress(id=data.next_id, local=local, kind="club", description=local))
            data.next_id += 1
    levels: list[tuple[Literal["department", "group"], int, str]] = \
        [("department", d.id, d.name) for d in s.scalars(select(Department).order_by(Department.sort))] + \
        [("group", g.id, g.name) for g in s.scalars(select(SportGroup).order_by(SportGroup.sort))]
    for kind, ref_id, name in levels:
        if (kind, ref_id) in have:
            continue
        base = mailrules.slug(name)
        local, n = base, 2
        while _taken(data, local) or local in mailrules.RESERVED:
            local, n = f"{base}-{n}", n + 1
        data.addresses.append(ms.FunctionAddress(id=data.next_id, local=local, kind=kind, ref_id=ref_id,
                                                 description=name))
        data.next_id += 1
    ms.store_data(s, data)
    return _addresses_out(s, ctx.lang)


# --- distribution lists ----------------------------------------------------------------------------------------------

Role = Literal["participant", "coach", "helper"]


class ListIn(In):
    local: Local
    kind: Literal["club", "department", "group"]
    ref_id: int | None = None
    roles: Annotated[list[Role], Field(min_length=1)] = ["participant", "coach", "helper"]
    include_contacts: bool = True
    duty: bool = False
    allow_contacts: bool = True
    allow_board: bool = True
    allow_members: bool = False
    extra_senders: Annotated[list[Address], Field(max_length=50)] = []
    description: ShortText = ""


class ListUpdate(In):
    id: int
    local: Local | None = None
    roles: Annotated[list[Role], Field(min_length=1)] | None = None
    include_contacts: bool | None = None
    duty: bool | None = None
    allow_contacts: bool | None = None
    allow_board: bool | None = None
    allow_members: bool | None = None
    extra_senders: Annotated[list[Address], Field(max_length=50)] | None = None
    description: ShortText | None = None


class ListOut(Out):
    id: int
    address: str
    local: str
    kind: str
    ref_id: int | None
    ref_name: str
    roles: list[str]
    include_contacts: bool
    duty: bool
    allow_contacts: bool
    allow_board: bool
    allow_members: bool
    extra_senders: list[str]
    description: str
    recipients: int
    senders: list[str]
    warnings: list[str]


class ListList(Out):
    items: list[ListOut]


def _lists_out(s: Session, lang: str) -> ListList:
    cfg, data = ms.load_config(s), ms.load_data(s)
    domain, _ = ms.domain_of(cfg)
    r = ms.resolve(s, cfg, data)
    names = _ref_names(s)
    return ListList(items=[ListOut(
        **x.model_dump(), address=f"{x.local}@{domain}", ref_name=names.get((x.kind, x.ref_id or 0), ""),
        recipients=len(r.recipients[x.local]), senders=sorted(r.senders[x.local] or []),
        warnings=[message(c, lang, f"{x.local}@{domain}", *a) for c, a in r.warnings.get(x.local, [])])
        for x in sorted(data.lists, key=lambda x: x.local)])


@command("mail_list_list", "Distribution lists: how many they reach and who may write to them.", input=Empty,
         output=ListList, method="GET", path="/mail/lists", tag="mail")
def mail_list_list(ctx: Context, _: Empty) -> ListList:
    _require(ctx)
    return _lists_out(ctx.session, ctx.lang)


@command("mail_list_create", "Add a distribution list for the club, a department or a group.", input=ListIn,
         output=ListList, method="POST", path="/mail/lists", tag="mail")
def mail_list_create(ctx: Context, p: ListIn) -> ListList:
    _require(ctx)
    s = ctx.session
    data = ms.load_data(s)
    _check_local(s, data, p.local)
    _check_ref(s, p.kind, p.ref_id)
    data.lists.append(ms.MailList(id=data.next_id, **p.model_dump(exclude={"ref_id"}),
                                  ref_id=p.ref_id if p.kind != "club" else None))
    data.next_id += 1
    ms.store_data(s, data)
    return _lists_out(s, ctx.lang)


@command("mail_list_update", "Change a distribution list (address, who is on it, who may write).", input=ListUpdate,
         output=ListList, method="PATCH", path="/mail/lists/{id}", tag="mail")
def mail_list_update(ctx: Context, p: ListUpdate) -> ListList:
    _require(ctx)
    s = ctx.session
    data = ms.load_data(s)
    x = next((y for y in data.lists if y.id == p.id), None)
    if x is None:
        raise NotFound()
    if p.local is not None:
        _check_local(s, data, p.local, ("list", x.id))
    for k, v in p.model_dump(exclude_none=True, exclude={"id"}).items():
        setattr(x, k, v)
    ms.store_data(s, data)
    return _lists_out(s, ctx.lang)


@command("mail_list_delete", "Remove a distribution list (the next sync removes it from the server).", input=ById,
         output=ListList, method="DELETE", path="/mail/lists/{id}", tag="mail")
def mail_list_delete(ctx: Context, p: ById) -> ListList:
    _require(ctx)
    data = ms.load_data(ctx.session)
    if not any(x.id == p.id for x in data.lists):
        raise NotFound()
    data.lists = [x for x in data.lists if x.id != p.id]
    ms.store_data(ctx.session, data)
    return _lists_out(ctx.session, ctx.lang)


# --- mailboxes -------------------------------------------------------------------------------------------------------

class MailboxOut(Out):
    member_id: int
    member_name: str  # "" when the member was deleted
    member_status: Literal["current", "left", "deleted"]
    address: str
    local: str
    quota_mb: int
    locked: bool  # locked by hand
    locked_effective: bool  # also locked because the member left (unlock: not possible while they are gone)
    on_server: Literal["active", "locked", "missing", "unknown"]  # what the mail server has
    created_at: str


class MailboxList(Out):
    items: list[MailboxOut]
    orphans: list[str]  # mailboxes on the server made by Vereinsheim that it no longer lists
    server_error: str  # in the reader's language, when the mail server could not be asked or refused a change
    host: str  # IMAP and SMTP server for phones


def _mailboxes_out(s: Session, lang: str, error: str = "", remote: stalwart.Remote | None = None) -> MailboxList:
    cfg, data = ms.load_config(s), ms.load_data(s)
    domain, host = ms.domain_of(cfg)
    if remote is None and not error and domain:
        try:
            remote = stalwart.read(ms.client_for(cfg, timeout=5.0), domain)
        except stalwart.MailServerError as exc:
            error = message(exc.code, lang, exc.detail)
        except CommandError as exc:
            error = exc.text(lang)
    day = today().isoformat()
    items = []
    for b in sorted(data.mailboxes, key=lambda b: b.local):
        m = s.get(Member, b.member_id)
        status: Literal["current", "left", "deleted"] = "deleted" if m is None else \
            ("left" if m.left_on is not None and m.left_on < day else "current")
        acc = remote.accounts.get(b.local) if remote is not None else None
        on_server: Literal["active", "locked", "missing", "unknown"] = "unknown" if remote is None else \
            "missing" if acc is None else ("locked" if stalwart.locked(acc) else "active")
        items.append(MailboxOut(**b.model_dump(), member_name=f"{m.first_name} {m.last_name}" if m else "",
                                member_status=status, address=f"{b.local}@{domain}",
                                locked_effective=ms.effectively_locked(b, m, cfg, day), on_server=on_server))
    known = {b.local for b in data.mailboxes} | {ms.API_LOCAL, cfg.sender_local}
    orphans = sorted(f"{n}@{domain}" for n, a in (remote.accounts.items() if remote else [])
                     if stalwart.ours(a) and n not in known)
    return MailboxList(items=items, orphans=orphans, server_error=error, host=host)


class MailboxIn(In):
    member_id: int
    local: Local
    quota_mb: Annotated[int, Field(ge=0, le=1_000_000)] | None = None  # None: the default quota


class MailboxUpdate(In):
    member_id: int
    quota_mb: Annotated[int, Field(ge=0, le=1_000_000)] | None = None
    locked: bool | None = None


class MailboxRef(In):
    member_id: int


class MailboxCreated(Out):
    mailbox: MailboxOut
    password: str  # shown once; Vereinsheim does not keep it


class MailboxDelete(In):
    member_id: int
    confirm: Annotated[str, StringConstraints(max_length=320)]  # the full address, typed again


class OrphanDelete(In):
    local: Local
    confirm: Annotated[str, StringConstraints(max_length=320)]


@command("mail_mailbox_list", "Mailboxes of volunteers (IMAP), their state on the mail server, and mailboxes there "
         "that Vereinsheim no longer lists.", input=Empty, output=MailboxList, method="GET", path="/mail/mailboxes",
         tag="mail")
def mail_mailbox_list(ctx: Context, _: Empty) -> MailboxList:
    _require(ctx)
    return _mailboxes_out(ctx.session, ctx.lang)


def new_password() -> str:
    # 4 groups of 5 letters and digits without look-alikes: easy to type on a phone, about 100 bits
    alphabet = "abcdefghjkmnpqrstuvwxyz23456789"
    return "-".join("".join(secrets.choice(alphabet) for _ in range(5)) for _ in range(4))


def _mailbox(data: ms.MailData, member_id: int) -> ms.Mailbox:
    b = next((x for x in data.mailboxes if x.member_id == member_id), None)
    if b is None:
        raise NotFound()
    return b


def _set_password(cfg: ms.MailConfig, local: str, password: str) -> None:
    domain, _ = ms.ready(cfg)
    client = ms.client_for(cfg)
    acc = stalwart.read(client, domain).accounts.get(local)
    if acc is None:
        raise CommandError("mail_sync_first", 409)
    client.set("Account", update={str(acc["id"]): {
        "credentials": stalwart.jlist([{"@type": "Password", "secret": password}])}})


@command("mail_mailbox_create", "Create a mailbox for a member on the mail server (or take over a mailbox Vereinsheim "
         "made earlier under that address). The answer holds the first password once; Vereinsheim does not keep it.",
         input=MailboxIn, output=MailboxCreated, method="POST", path="/mail/mailboxes", tag="mail", write=False,
         audit=False)
def mail_mailbox_create(ctx: Context, p: MailboxIn) -> MailboxCreated:
    _require(ctx)
    s = ctx.session
    cfg, data = ms.load_config(s), ms.load_data(s)
    domain, _ = ms.ready(cfg)
    if (owner := s.get(Member, p.member_id)) is None:
        raise CommandError("unknown_member", 400, p.member_id)
    check_not_archived(owner)
    if any(b.member_id == p.member_id for b in data.mailboxes):
        raise CommandError("mail_has_mailbox", 409)
    _check_local(s, data, p.local)
    quota = cfg.default_quota_mb if p.quota_mb is None else p.quota_mb
    password = new_password()
    fields: dict[str, Any] = {
        "description": f"{stalwart.MARKER} member {p.member_id}", "quotas": stalwart.quotas(quota * 1024 * 1024),
        "permissions": stalwart.lock_permissions(False),
        "credentials": stalwart.jlist([{"@type": "Password", "secret": password}])}
    try:
        client = ms.client_for(cfg)
        remote = stalwart.read(client, domain)
        if remote.domain is None:
            raise CommandError("mail_sync_first", 409)
        have = remote.accounts.get(p.local)
        if have is not None and stalwart.ours(have):
            client.set("Account", update={str(have["id"]): fields})  # adopt what an earlier attempt made
        elif have is not None or p.local in remote.taken():
            raise CommandError("mail_address_taken", 409, p.local)
        else:
            client.create("Account", {"@type": "User", "name": p.local, "domainId": str(remote.domain["id"]),
                                      "roles": {"@type": "User"}, **fields})
    except stalwart.MailServerError as exc:
        raise ms.server_error(exc) from None

    def save(s2: Session) -> None:
        d = ms.load_data(s2)
        d.mailboxes.append(ms.Mailbox(member_id=p.member_id, local=p.local, quota_mb=quota, created_at=utcnow()))
        ms.store_data(s2, d)

    _commit(ctx, "mail_mailbox_create", str(p.member_id), ["local", "member_id", "quota_mb"], save)
    from . import db

    with db.session() as s3:
        out = next(x for x in _mailboxes_out(s3, ctx.lang).items if x.member_id == p.member_id)
    return MailboxCreated(mailbox=out, password=password)


@command("mail_mailbox_update", "Lock a mailbox (no sign-in, mail is kept), unlock it, or change its quota: at once "
         "on the mail server; the answer says what the server has.", input=MailboxUpdate, output=MailboxList,
         method="PATCH", path="/mail/mailboxes/{member_id}", tag="mail", write=False, audit=False)
def mail_mailbox_update(ctx: Context, p: MailboxUpdate) -> MailboxList:
    _require(ctx)
    s = ctx.session
    cfg, data = ms.load_config(s), ms.load_data(s)
    b = _mailbox(data, p.member_id)
    for k, v in p.model_dump(exclude_none=True, exclude={"member_id"}).items():
        setattr(b, k, v)

    def save(s2: Session) -> None:
        d = ms.load_data(s2)
        box = _mailbox(d, p.member_id)
        box.locked, box.quota_mb = b.locked, b.quota_mb
        ms.store_data(s2, d)

    _commit(ctx, "mail_mailbox_update", str(p.member_id), sorted(p.model_fields_set - {"member_id"}), save)
    error = ""
    remote = None
    try:
        domain, _ = ms.ready(cfg)
        client = ms.client_for(cfg)
        acc = stalwart.read(client, domain).accounts.get(b.local)
        if acc is not None and stalwart.ours(acc):
            lock = ms.effectively_locked(b, s.get(Member, b.member_id), cfg, today().isoformat())
            client.set("Account", update={str(acc["id"]): {"permissions": stalwart.lock_permissions(lock),
                                                           "quotas": stalwart.quotas(b.quota_mb * 1024 * 1024)}})
        remote = stalwart.read(client, domain)
    except stalwart.MailServerError as exc:
        error = message(exc.code, ctx.lang, exc.detail)
    except CommandError as exc:
        error = exc.text(ctx.lang)
    from . import db

    with db.session() as s3:
        return _mailboxes_out(s3, ctx.lang, error, remote)


class PasswordOut(Out):
    address: str
    password: str  # shown once


@command("mail_mailbox_password", "Give a mailbox a new password (shown once; other passwords of the account, also "
         "app passwords, end).", input=MailboxRef, output=PasswordOut, method="POST",
         path="/mail/mailboxes/{member_id}/password", tag="mail", write=False, audit=False)
def mail_mailbox_password(ctx: Context, p: MailboxRef) -> PasswordOut:
    _require(ctx)
    cfg, data = ms.load_config(ctx.session), ms.load_data(ctx.session)
    b = _mailbox(data, p.member_id)
    password = new_password()
    try:
        _set_password(cfg, b.local, password)
    except stalwart.MailServerError as exc:
        raise ms.server_error(exc) from None
    _commit(ctx, "mail_mailbox_password", str(p.member_id), [], lambda _s: None)
    return PasswordOut(address=f"{b.local}@{ms.domain_of(cfg)[0]}", password=password)


class LinkOut(Out):
    address: str
    path: str  # /mail-password#<token>, shown once; valid 7 days, once
    expires_at: str | None


@command("mail_mailbox_link", "A personal link (7 days, once) with which the volunteer chooses the mailbox's "
         "password; Vereinsheim never sees it stored.", input=MailboxRef, output=LinkOut, method="POST",
         path="/mail/mailboxes/{member_id}/link", tag="mail")
def mail_mailbox_link(ctx: Context, p: MailboxRef) -> LinkOut:
    _require(ctx)
    s = ctx.session
    b = _mailbox(ms.load_data(s), p.member_id)
    links.revoke_open(s, "mail_password", [p.member_id])
    made = links.make(s, "mail_password", member_id=p.member_id, days=7)
    return LinkOut(address=f"{b.local}@{ms.domain_of(ms.load_config(s))[0]}", path=f"/mail-password#{made.token}",
                   expires_at=made.link.expires_at)


@command("mail_mailbox_delete", "Delete a mailbox with all its mail on the server. Cannot be undone; `confirm` must "
         "be the mailbox's address.", input=MailboxDelete, output=MailboxList, method="DELETE",
         path="/mail/mailboxes/{member_id}", tag="mail", write=False, audit=False)
def mail_mailbox_delete(ctx: Context, p: MailboxDelete) -> MailboxList:
    _require(ctx)
    cfg, data = ms.load_config(ctx.session), ms.load_data(ctx.session)
    b = _mailbox(data, p.member_id)
    _destroy(cfg, b.local, p.confirm)

    def save(s2: Session) -> None:
        d = ms.load_data(s2)
        d.mailboxes = [x for x in d.mailboxes if x.member_id != p.member_id]
        ms.store_data(s2, d)

    _commit(ctx, "mail_mailbox_delete", str(p.member_id), ["confirm"], save)
    from . import db

    with db.session() as s3:
        return _mailboxes_out(s3, ctx.lang)


def _destroy(cfg: ms.MailConfig, local: str, confirm: str) -> None:
    domain, _ = ms.ready(cfg)
    if confirm.strip().lower() != f"{local}@{domain}":
        raise CommandError("mail_confirm_delete", 400, f"{local}@{domain}")
    try:
        client = ms.client_for(cfg)
        acc = stalwart.read(client, domain).accounts.get(local)
        if acc is not None:
            if not stalwart.ours(acc):
                raise CommandError("mail_not_ours", 409, f"{local}@{domain}")
            client.set("Account", destroy=[str(acc["id"])])
    except stalwart.MailServerError as exc:
        raise ms.server_error(exc) from None


@command("mail_orphan_delete", "Delete a mailbox on the server that Vereinsheim made but no longer lists, with all its "
         "mail. `confirm` must be its address.", input=OrphanDelete, output=MailboxList, method="DELETE",
         path="/mail/orphans", tag="mail", write=False, audit=False)
def mail_orphan_delete(ctx: Context, p: OrphanDelete) -> MailboxList:
    _require(ctx)
    cfg, data = ms.load_config(ctx.session), ms.load_data(ctx.session)
    if any(b.local == p.local for b in data.mailboxes) or p.local in (ms.API_LOCAL, cfg.sender_local):
        raise CommandError("mail_not_orphan", 409, p.local)
    _destroy(cfg, p.local, p.confirm)
    _commit(ctx, "mail_orphan_delete", p.local, ["confirm", "local"], lambda _s: None)
    from . import db

    with db.session() as s3:
        return _mailboxes_out(s3, ctx.lang)


# --- the volunteer chooses the password (personal link) --------------------------------------------------------------

class PasswordPage(Out):
    address: str
    min_length: int
    max_length: int


class PasswordSet(links.TokenIn):
    password: Annotated[Password, Field(max_length=stalwart.MAX_PASSWORD)]


MIN_MAILBOX_PASSWORD = 12


def _link_box(ctx: Context, token: str) -> tuple[Any, ms.Mailbox, ms.MailConfig]:
    s = ctx.session
    link = links.resolve(s, "mail_password", token, ctx.client_ip)
    if not modules.enabled(s).get("mail"):
        raise CommandError("link_invalid", 404)
    box = next((b for b in ms.load_data(s).mailboxes if b.member_id == link.member_id), None)
    if box is None:
        raise CommandError("link_invalid", 404)
    return link, box, ms.load_config(s)


@command("mail_password_page", "The address a password link is for.", input=links.TokenIn, output=PasswordPage,
         method="POST", path="/public/mail/password/page", access="link", tag="mail", write=False)
def mail_password_page(ctx: Context, p: links.TokenIn) -> PasswordPage:
    _, box, cfg = _link_box(ctx, p.token)
    return PasswordPage(address=f"{box.local}@{ms.domain_of(cfg)[0]}", min_length=MIN_MAILBOX_PASSWORD,
                        max_length=stalwart.MAX_PASSWORD)


@command("mail_password_set", "Choose the mailbox's password with a personal link (once).", input=PasswordSet,
         output=Ok, method="POST", path="/public/mail/password", access="link", tag="mail", write=False, audit=False)
def mail_password_set(ctx: Context, p: PasswordSet) -> Ok:
    link, box, cfg = _link_box(ctx, p.token)
    if len(p.password) < MIN_MAILBOX_PASSWORD:
        raise CommandError("weak_password", 422, MIN_MAILBOX_PASSWORD)
    link_id = link.id
    try:
        _set_password(cfg, box.local, p.password)
    except stalwart.MailServerError as exc:
        raise ms.server_error(exc) from None

    def used(s2: Session) -> None:
        from .models import PersonalLink

        row = s2.get(PersonalLink, link_id)
        if row is not None:
            links.use(row)
            commands.audit(Context(session=s2, actor=links.actor(row)), "mail_password_set", str(box.member_id), [])

    worker.write(used)
    return Ok()


# --- sync ------------------------------------------------------------------------------------------------------------

class ChangeOut(Out):
    area: str
    action: str
    name: str
    detail: str


class PreviewOut(Out):
    changes: list[ChangeOut]
    warnings: list[str]  # texts in the reader's language


@command("mail_sync_preview", "What a sync would change on the mail server (dry run), with warnings.", input=Empty,
         output=PreviewOut, method="GET", path="/mail/sync/preview", tag="mail")
def mail_sync_preview(ctx: Context, _: Empty) -> PreviewOut:
    _require(ctx)
    try:
        p = ms.preview(ms.snapshot())
    except stalwart.MailServerError as exc:
        raise ms.server_error(exc) from None
    return PreviewOut(changes=[ChangeOut(area=c.area, action=c.action, name=c.name, detail=c.detail)
                               for c in p.visible], warnings=_texts(p.warnings, ctx.lang))


@command("mail_sync", "Bring the mail server in line with Vereinsheim now, in the background (also runs by itself "
         "after changes and hourly). Never deletes a mailbox. Answers the job to follow (job_get).", input=Empty,
         output=worker.JobOut, method="POST", path="/mail/sync", tag="mail")
def mail_sync(ctx: Context, _: Empty) -> BaseModel:
    _require(ctx)
    ms.ready(ms.load_config(ctx.session))
    running = ctx.session.scalar(select(Job).where(Job.kind == "mail_sync", Job.status.in_(worker.ACTIVE)))
    if running is not None:
        return worker.job_out(running, ctx.lang)
    return worker.job_out(worker.create(ctx, "mail_sync", None, 0), ctx.lang)


@worker.handler("mail_sync")
def _sync_job(run: worker.Run) -> Iterator[worker.Step]:
    yield worker.Step("mail", 0.0)
    from . import db

    with db.session() as s:
        actor = s.get(Job, run.job_id).actor  # type: ignore[union-attr]

    def total(n: int) -> None:
        def save(s: Session) -> None:
            job = s.get(Job, run.job_id)
            if job is not None:
                job.total = (job.done + job.failed) + n
        worker.write(save)

    def progress(_change: stalwart.Change, ok: bool) -> None:
        def save(s: Session) -> None:
            job = s.get(Job, run.job_id)
            if job is not None:
                if ok:
                    job.done += 1
                else:
                    job.failed += 1
        worker.write(save)

    try:
        entry = ms.run_sync(actor, total, progress)
    except ms.SyncBusy:
        raise worker.JobFailed("mail_sync_busy") from None
    if entry.error:
        raise worker.JobFailed(entry.error, entry.error_detail)


class ChangeRecOut(Out):
    area: str
    action: str
    name: str
    detail: str
    error: str


class SyncEntryOut(Out):
    at: str
    until: str
    repeats: int
    actor: str
    ok: bool
    changes: list[ChangeRecOut]
    failed: list[ChangeRecOut]
    error: str  # the reason in the reader's language ("" none)


def _why(error: str, lang: str) -> str:
    """Why a change failed: the server's own words, or a text of Vereinsheim stored as its code."""
    return message(error, lang, "–") if error in MESSAGES else error


class SyncLog(Out):
    items: list[SyncEntryOut]


@command("mail_sync_log", "The last syncs with the mail server and what they changed.", input=Empty, output=SyncLog,
         method="GET", path="/mail/sync/log", tag="mail")
def mail_sync_log(ctx: Context, _: Empty) -> SyncLog:
    _require(ctx)
    return SyncLog(items=[SyncEntryOut(
        **e.model_dump(exclude={"error", "error_detail", "changes", "failed"}),
        changes=[ChangeRecOut(**c.model_dump()) for c in e.changes],
        failed=[ChangeRecOut(**c.model_dump(exclude={"error"}), error=_why(c.error, ctx.lang)) for c in e.failed],
        error=message(e.error, ctx.lang, e.error_detail) if e.error else "")
        for e in ms.load_state(ctx.session).log])
