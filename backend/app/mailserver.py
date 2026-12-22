"""The club's own mail server (optional module "mail"): Stalwart in its own container (compose.mail.yaml), whose
addresses, mailboxes and lists come from Vereinsheim (Kristian, 2026-12-20: "E-Mail-Server mit auf, dessen Postfächer
und Konfiguration dann aus Vereinsheim kommt"). This file holds the settings, what Vereinsheim wants on the server
(`desired`), the sync and what other modules use (`mail_transport`, `mail_backup_note`); the commands are in
mailcommands.py, the pure rules in mailrules.py, the server's API in stalwart.py.

- function addresses (vorstand@, kasse@, tennis@, u12@) forward to whoever is the contact person (or deputy) of the
  club, a department or a group today, or to the members holding a board function. Only today's members count; a
  mailbox of their own is used where they have one (and it is not locked). They ignore the opt-out from information
  messages: whoever holds a role gets its mail.
- distribution lists reach today's members of a group, department or the club and their contacts who receive club
  messages. Lists are information: members and contacts who opted out of information messages (messages module) are
  left out, unless the list is marked as obligatory ("duty"). Only allowed senders may write.
- mailboxes for volunteers: created, locked, unlocked, deleted from here (mailcommands.py).

The sync reads the database in a short read session, talks to the server without any transaction open, and writes
its result in a short write session (SQLite has one writer). Automatic syncs run after changes (checked every minute
by a fingerprint of the wanted state) and hourly, and wait 5, 15, then 60 minutes after failures. Everything is stored
as settings (few rows, no schema change).

Secrets (the password of Vereinsheim's account on the mail server, the relay password, the password of Vereinsheim's
sending account) are stored encrypted with VH_DATA_KEY and never returned or logged.
"""

import logging
import os
import secrets
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any, Literal

from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from . import crypto, db, mailrules, modules, stalwart
from . import settings as club_settings
from .commands import CommandError
from .dates import today
from .members import department_current, group_current, member_current
from .models import Department, Member, MemberContact, MemberDepartment, MemberGroup, SportGroup, utcnow
from .structure import Resolver

log = logging.getLogger("vereinsheim.mail")

LOG_KEEP = 50
SYNC_EVERY = 3600  # seconds: a full automatic sync at least hourly
CHECK_EVERY = 60  # seconds: look for changes in Vereinsheim's data
MIN_SECRET = 24  # the recovery administrator's password from .env must be at least this long
API_LOCAL = "vereinsheim-api"  # Vereinsheim's own administrator account on the mail server (mail_connect)


# --- stored settings -------------------------------------------------------------------------------------------------

class MailConfig(BaseModel):
    domain: str = ""  # as typed in the app; VH_MAIL_DOMAIN wins when set (Caddy and the container use it)
    hostname: str = ""  # as typed; VH_MAIL_HOST wins when set
    api_user: str = ""  # Vereinsheim's own account on the mail server (made by mail_connect); "" = recovery admin
    api_secret_enc: str = ""
    api_rights: str = ""  # fingerprint of the rights that account was given (rights_current)
    outgoing: Literal["relay", "direct"] = "relay"
    relay_host: str = ""
    relay_port: int = 587
    relay_tls: Literal["starttls", "tls"] = "starttls"
    relay_user: str = ""
    relay_secret_enc: str = ""
    send_via_own: bool = False  # Vereinsheim sends its own mail through this server
    sender_local: str = "vereinsheim"
    sender_secret_enc: str = ""  # password of Vereinsheim's sending account, generated here
    default_quota_mb: int = 2048
    lock_when_left: bool = True  # mailboxes of members who left (or were deleted) are locked
    auto_sync: bool = True
    setup_at: str = ""  # when the first set-up was handed to the server (a restart is due until it answers)


class FunctionAddress(BaseModel):
    id: int
    local: str
    kind: Literal["club", "department", "group", "function"]
    ref_id: int | None = None  # department or group id
    who: Literal["contact", "deputy", "both"] = "contact"
    member_ids: list[int] = []  # kind "function": the members holding it (e.g. the treasurer)
    board: bool = False  # these people count as the board (may write to every list)
    description: str = ""


class MailList(BaseModel):
    id: int
    local: str
    kind: Literal["club", "department", "group"]
    ref_id: int | None = None
    roles: list[Literal["participant", "coach", "helper"]] = ["participant", "coach", "helper"]  # groups only
    include_contacts: bool = True  # contacts of the members who receive club messages (parents)
    duty: bool = False  # obligatory: also reaches people who opted out of information messages
    allow_contacts: bool = True  # contact persons of the level may write
    allow_board: bool = True
    allow_members: bool = False  # everyone on the list may write
    extra_senders: list[str] = []
    description: str = ""


class Mailbox(BaseModel):
    member_id: int
    local: str
    quota_mb: int
    locked: bool = False
    created_at: str = ""


class MailData(BaseModel):
    next_id: int = 1
    addresses: list[FunctionAddress] = []
    lists: list[MailList] = []
    mailboxes: list[Mailbox] = []


class ChangeRec(BaseModel):
    area: str
    action: str
    name: str
    detail: str = ""
    error: str = ""  # for failed changes: the server's reason (JMAP type and description)


class SyncEntry(BaseModel):
    at: str
    until: str = ""  # the same failure repeated: the last time
    repeats: int = 1
    actor: str
    ok: bool
    changes: list[ChangeRec] = []
    failed: list[ChangeRec] = []
    error: str = ""  # i18n code when the whole sync failed
    error_detail: str = ""


class MailState(BaseModel):
    """What the syncs did (not settings a person changes)."""

    relay_fingerprint: str = ""
    wanted_fingerprint: str = ""
    last_sync_at: str = ""
    failures: int = 0  # syncs that failed in a row
    log: list[SyncEntry] = []


def env_domain() -> tuple[str, str]:
    return (os.environ.get("VH_MAIL_DOMAIN", "").strip().lower(), os.environ.get("VH_MAIL_HOST", "").strip().lower())


def load_config(s: Session) -> MailConfig:
    return club_settings.load(s, "mail", MailConfig)


def domain_of(cfg: MailConfig) -> tuple[str, str]:
    """(domain, server name) in effect: the environment wins over what was typed in the app."""
    d, h = env_domain()
    return d or cfg.domain, h or cfg.hostname


def load_data(s: Session) -> MailData:
    return club_settings.load(s, "mail_data", MailData)


def store_data(s: Session, data: MailData) -> None:
    club_settings.store(s, "mail_data", data)


def forget_member(s: Session, member_id: int) -> None:
    """A member is deleted for good (archive.py): out of the function addresses that name them. A mailbox stays
    listed as "deleted" and locked until the board deletes it on the mail server (that needs the server)."""
    data = load_data(s)
    changed = False
    for a in data.addresses:
        if member_id in a.member_ids:
            a.member_ids = [i for i in a.member_ids if i != member_id]
            changed = True
    if changed:
        store_data(s, data)


def load_state(s: Session) -> MailState:
    return club_settings.load(s, "mail_state", MailState)


def api_url() -> str:
    """Only from the environment: the address the credentials are sent to cannot be changed in the app."""
    return os.environ.get("VH_MAIL_API_URL", "").strip() or "http://mail:8080"


def credentials(cfg: MailConfig) -> tuple[str, str, bool]:
    """(user, secret, own account) for the management API: Vereinsheim's own account once made, else the recovery
    administrator from .env (which must be long)."""
    if cfg.api_user and cfg.api_secret_enc:
        return cfg.api_user, crypto.decrypt(cfg.api_secret_enc), True
    secret = os.environ.get("VH_MAIL_ADMIN_PASSWORD", "")
    if not secret:
        raise CommandError("mail_no_credentials", 409)
    if len(secret) < MIN_SECRET and not secret.startswith("API_"):
        raise CommandError("mail_weak_secret", 409, MIN_SECRET)
    return os.environ.get("VH_MAIL_ADMIN_USER", "").strip() or "admin", secret, False


def client_for(cfg: MailConfig, timeout: float = 20.0) -> stalwart.Client:
    user, secret, own = credentials(cfg)
    return stalwart.Client(api_url(), user, secret, timeout, own)


def recovery_client(cfg: MailConfig) -> stalwart.Client:
    """The recovery administrator from .env: only it may make roles, also when Vereinsheim's own account needs new
    rights later. The errors name this access, because the own account may work well."""
    if cfg.api_user and not os.environ.get("VH_MAIL_ADMIN_PASSWORD", ""):
        raise CommandError("mail_recovery_refused", 409)
    client = client_for(cfg.model_copy(update={"api_user": "", "api_secret_enc": ""}))
    try:
        client.all("Domain")
    except stalwart.MailServerError as exc:
        if exc.code == "mail_unauthorized":
            raise CommandError("mail_recovery_refused", 502) from None
        raise
    return client


def rights_fingerprint() -> str:
    return mailrules.fingerprint(stalwart.API_PERMISSIONS)


def rights_current(cfg: MailConfig) -> bool:
    """False when Vereinsheim's own account was made by a version that needed other rights."""
    return not cfg.api_user or cfg.api_rights == rights_fingerprint()


def ready(cfg: MailConfig) -> tuple[str, str]:
    domain, host = domain_of(cfg)
    if not domain or not host:
        raise CommandError("mail_not_configured", 409)
    return domain, host


def server_error(exc: stalwart.MailServerError) -> CommandError:
    if exc.code == "mail_password_weak":  # not the server's failure: the person chooses another one
        return CommandError(exc.code, 422)
    return CommandError(exc.code, 502, exc.detail)


# --- what Vereinsheim wants ------------------------------------------------------------------------------------------

Warn = tuple[str, tuple[Any, ...]]


@dataclass
class Resolved:
    recipients: dict[str, set[str]] = field(default_factory=dict)  # local -> addresses
    senders: dict[str, set[str] | None] = field(default_factory=dict)
    warnings: dict[str, list[Warn]] = field(default_factory=dict)  # local -> warnings about it
    external: dict[str, list[str]] = field(default_factory=dict)  # function address -> forwards outside the domain

    def warn(self, local: str, code: str, *args: Any) -> None:
        self.warnings.setdefault(local, []).append((code, args))


def effectively_locked(b: Mailbox, m: Member | None, cfg: MailConfig, day: str) -> bool:
    gone = m is None or m.withdrawn_on is not None or (m.left_on is not None and m.left_on < day)
    return b.locked or (gone and cfg.lock_when_left)


def resolve(s: Session, cfg: MailConfig, data: MailData) -> Resolved:
    """Who gets the mail of each function address and list, and who may write to each list."""
    domain, _ = domain_of(cfg)
    day = today().isoformat()
    departments = {d.id: d for d in s.scalars(select(Department))}
    groups = {g.id: g for g in s.scalars(select(SportGroup))}
    resolver = Resolver(s, list(departments.values()), list(groups.values()))
    current = {m.id: m for m in s.scalars(select(Member).where(member_current(day), Member.archived_on.is_(None)))}
    boxes = {b.member_id: b for b in data.mailboxes
             if not effectively_locked(b, current.get(b.member_id) or s.get(Member, b.member_id), cfg, day)}
    r = Resolved()

    def address_of(m: Member) -> str:
        box = boxes.get(m.id)
        return f"{box.local}@{domain}" if box else m.email.strip().lower()

    def add(local: str, found: set[str], m: Member, address: str) -> None:
        name = f"{m.first_name} {m.last_name}"
        if not address:
            r.warn(local, "mail_warn_no_address", name)
        elif not mailrules.valid_address(address):
            r.warn(local, "mail_warn_bad_address", name, address)
        else:
            found.add(address)

    def level_people(kind: str, ref_id: int | None, who: str) -> list[int]:
        if kind == "club":
            contacts = resolver.club_contacts()
        elif kind == "department":
            if (d := departments.get(ref_id or 0)) is None:
                return []
            contacts = resolver.department(d)
        else:
            if (g := groups.get(ref_id or 0)) is None:
                return []
            contacts = resolver.group(g)
        ids = []
        if who in ("contact", "both") and contacts.contact:
            ids.append(contacts.contact.member_id)
        if who in ("deputy", "both") and contacts.deputy:
            ids.append(contacts.deputy.member_id)
        return ids

    board: set[str] = set()
    for a in data.addresses:
        ids = a.member_ids if a.kind == "function" else level_people(a.kind, a.ref_id, a.who)
        found: set[str] = set()
        for i in ids:
            m = current.get(i)
            if m is None:
                other = s.get(Member, i)
                r.warn(a.local, "mail_warn_not_current", f"{other.first_name} {other.last_name}" if other else f"#{i}")
                continue
            add(a.local, found, m, address_of(m))
            if a.board:
                board |= {x for x in (m.email.strip().lower(), address_of(m)) if mailrules.valid_address(x)}
        r.recipients[a.local] = found
        r.senders[a.local] = None
        r.external[a.local] = sorted(x for x in found if not x.endswith(f"@{domain}"))

    for lst in data.lists:
        if lst.kind == "group":
            ids = [i for i in s.scalars(select(MemberGroup.member_id).where(
                MemberGroup.group_id == (lst.ref_id or 0), MemberGroup.role.in_(lst.roles), group_current(day)))
                   if i in current]
        elif lst.kind == "department":
            ids = [i for i in s.scalars(select(MemberDepartment.member_id).where(
                MemberDepartment.department_id == (lst.ref_id or 0), department_current(day))) if i in current]
        else:
            ids = list(current)
        found = set()
        for i in sorted(set(ids)):
            m = current[i]
            if m.info_opt_out and not lst.duty:
                continue
            address = address_of(m)
            if address or not lst.include_contacts:  # a child without e-mail is reached through the parents
                add(lst.local, found, m, address)
        if lst.include_contacts and ids:
            for c in s.scalars(select(MemberContact).where(MemberContact.member_id.in_(ids),
                                                           MemberContact.receives_messages.is_(True))):
                address = c.email.strip().lower()
                if not address or (c.info_opt_out and not lst.duty):
                    continue
                if mailrules.valid_address(address):
                    found.add(address)
                else:
                    r.warn(lst.local, "mail_warn_bad_address", c.name, address)
        r.recipients[lst.local] = found
        allowed: set[str] = {x.lower() for x in lst.extra_senders if mailrules.valid_address(x)}
        if lst.allow_contacts:
            for i in level_people(lst.kind, lst.ref_id, "both"):
                if (m := current.get(i)) is not None:
                    allowed |= {x for x in (m.email.strip().lower(), address_of(m)) if mailrules.valid_address(x)}
        if lst.allow_board:
            allowed |= board
        if lst.allow_members:
            allowed |= found
        if cfg.send_via_own:
            allowed.add(f"{cfg.sender_local}@{domain}")
        r.senders[lst.local] = allowed
    return r


def _relay(cfg: MailConfig) -> stalwart.RelaySpec | None:
    if cfg.outgoing != "relay" or not cfg.relay_host:
        return None
    secret = crypto.decrypt(cfg.relay_secret_enc) if cfg.relay_secret_enc else ""
    implicit = cfg.relay_tls == "tls"
    return stalwart.RelaySpec(cfg.relay_host, cfg.relay_port, implicit, cfg.relay_user, secret,
                              mailrules.fingerprint(cfg.relay_host, cfg.relay_port, implicit, cfg.relay_user,
                                                    mailrules.fingerprint(secret)))


def desired(s: Session, cfg: MailConfig, data: MailData) -> stalwart.Desired:
    domain, _ = domain_of(cfg)
    r = resolve(s, cfg, data)
    want = stalwart.Desired(domain=domain, relay=_relay(cfg))
    if cfg.outgoing == "relay" and not cfg.relay_host:
        want.warnings.append(("mail_warn_no_relay", ()))
    for local, items in sorted(r.warnings.items()):
        want.warnings += [(code, (f"{local}@{domain}", *args)) for code, args in items]
    for a in data.addresses:
        if not r.recipients[a.local]:
            # without anyone to receive it the address does not exist (mail bounces instead of vanishing)
            want.warnings.append(("mail_warn_nobody", (f"{a.local}@{domain}",)))
            continue
        want.lists[a.local] = stalwart.ListSpec(r.recipients[a.local],
                                                f"{stalwart.MARKER} function: {a.description or a.local}")
    restricted: dict[str, set[str]] = {}
    for lst in data.lists:
        if not r.recipients[lst.local]:
            want.warnings.append(("mail_warn_nobody", (f"{lst.local}@{domain}",)))
            continue
        senders = r.senders[lst.local] or set()
        restricted[lst.local] = senders
        want.lists[lst.local] = stalwart.ListSpec(r.recipients[lst.local],
                                                  f"{stalwart.MARKER} list: {lst.description or lst.local}", senders)
    want.script = mailrules.list_script(domain, restricted)
    day = today().isoformat()
    for b in data.mailboxes:
        m = s.get(Member, b.member_id)
        lock = effectively_locked(b, m, cfg, day)
        if lock and not b.locked:
            want.warnings.append(("mail_warn_left_locked", (f"{b.local}@{domain}",)))
        want.accounts[b.local] = stalwart.AccountSpec(b.quota_mb * 1024 * 1024, lock,
                                                      f"{stalwart.MARKER} member {b.member_id}")
    if cfg.send_via_own and cfg.sender_secret_enc:
        want.accounts[cfg.sender_local] = stalwart.AccountSpec(
            0, False, f"{stalwart.MARKER} Vereinsheim sends with this account", crypto.decrypt(cfg.sender_secret_enc))
    return want


def wanted_fingerprint(want: stalwart.Desired) -> str:
    return mailrules.fingerprint(
        want.domain, want.script,
        sorted((k, sorted(v.recipients), v.description, sorted(v.senders or [])) for k, v in want.lists.items()),
        sorted((k, v.quota_bytes, v.locked, v.description) for k, v in want.accounts.items()),
        want.relay.fingerprint if want.relay else "")


# --- sync ------------------------------------------------------------------------------------------------------------

_SYNC_LOCK = threading.Lock()


class SyncBusy(Exception):
    pass


def _rec(c: stalwart.Change, error: str = "") -> ChangeRec:
    return ChangeRec(area=c.area, action=c.action, name=c.name, detail=c.detail, error=error)


@dataclass
class Snapshot:
    cfg: MailConfig
    want: stalwart.Desired
    state: MailState


def snapshot() -> Snapshot:
    """What the sync needs from the database, read in a short read session."""
    with db.session() as s:
        cfg = load_config(s)
        ready(cfg)
        return Snapshot(cfg, desired(s, cfg, load_data(s)), load_state(s))


def preview(snap: Snapshot) -> stalwart.Plan:
    client = client_for(snap.cfg)
    return stalwart.plan(stalwart.read(client, snap.want.domain), snap.want, snap.state.relay_fingerprint)


def run_sync(actor: str, on_total: Callable[[int], None] | None = None,
             progress: Callable[[stalwart.Change, bool], None] | None = None) -> SyncEntry:
    """One sync: read, compare, apply, record. Raises SyncBusy when another sync runs."""
    if not _SYNC_LOCK.acquire(blocking=False):
        raise SyncBusy()
    try:
        return _sync(actor, on_total, progress)
    finally:
        _SYNC_LOCK.release()


def _sync(actor: str, on_total: Callable[[int], None] | None,
          progress: Callable[[stalwart.Change, bool], None] | None) -> SyncEntry:
    entry = SyncEntry(at=utcnow(), actor=actor, ok=True)
    relay_fp: str | None = None
    wanted: str | None = None
    try:
        snap = snapshot()  # the state is read inside the lock
        client = client_for(snap.cfg)
        for _ in range(2):
            p = stalwart.plan(stalwart.read(client, snap.want.domain), snap.want, snap.state.relay_fingerprint)
            if on_total is not None:
                on_total(len(p.visible))
            res = stalwart.apply(client, p, progress)
            entry.changes += [_rec(c) for c in res.done]
            entry.failed += [_rec(c, why) for c, why in res.failed]
            if res.failed or not any(c.area == "domain" for c in res.done):
                break
        if not entry.failed:
            relay_fp, wanted = p.relay_fingerprint, wanted_fingerprint(snap.want)
        elif not any(c.area == "route" for c in entry.failed):
            relay_fp = p.relay_fingerprint
    except stalwart.MailServerError as exc:
        entry.error, entry.error_detail = exc.code, exc.detail
    except CommandError as exc:
        entry.error, entry.error_detail = exc.code, " ".join(str(a) for a in exc.args_)
    if entry.failed and not rights_current(snap.cfg):
        entry.error = "mail_rights_old"
    entry.ok = not entry.failed and not entry.error

    def record(s: Session) -> None:
        state = load_state(s)
        if relay_fp is not None:
            state.relay_fingerprint = relay_fp
        if wanted is not None:
            state.wanted_fingerprint = wanted
        state.last_sync_at = entry.at
        state.failures = 0 if entry.ok else state.failures + 1
        last = state.log[0] if state.log else None
        if last is not None and not entry.ok and not last.ok and not entry.changes and not last.changes and \
                (last.error, last.error_detail, last.failed) == (entry.error, entry.error_detail, entry.failed):
            last.repeats += 1  # the same failure again: one line with a count instead of fifty
            last.until = entry.at
        else:
            state.log = [entry, *state.log][:LOG_KEEP]
        club_settings.store(s, "mail_state", state)

    from . import worker

    worker.write(record)
    return entry


def _due(state: MailState, now: datetime) -> bool:
    if not state.failures or not state.last_sync_at:
        return True
    last = datetime.fromisoformat(state.last_sync_at)
    return now >= last + timedelta(seconds=mailrules.backoff_seconds(state.failures))


def tick(last_full: float) -> float:
    """One check of the automatic sync; returns when the last full sync ran (time.monotonic)."""
    with db.session() as s:
        if not modules.enabled(s).get("mail"):
            return last_full
        cfg = load_config(s)
        state = load_state(s)
        if not cfg.auto_sync or not all(domain_of(cfg)) or not _due(state, datetime.now(UTC)):
            return last_full
        try:
            credentials(cfg)
        except CommandError:
            return last_full
        hourly = time.monotonic() - last_full > SYNC_EVERY
        if not hourly and wanted_fingerprint(desired(s, cfg, load_data(s))) == state.wanted_fingerprint:
            return last_full
    try:
        entry = run_sync("system:mail-sync")
    except SyncBusy:
        return last_full
    if not entry.ok:
        log.warning("mail sync: %s, %d changes failed", entry.error or "partly", len(entry.failed))
    return time.monotonic()


def _worker() -> None:
    last_full = 0.0
    while True:
        time.sleep(CHECK_EVERY)
        if os.environ.get("VH_MAIL_WORKER", "1").strip() == "0":
            continue
        try:
            last_full = tick(last_full)
        except Exception:
            log.exception("mail sync worker")


_started = False


def start_background() -> None:
    """Start the automatic sync once per process (VH_MAIL_WORKER=0 switches it off, e.g. for a second instance)."""
    global _started
    if _started or os.environ.get("VH_MAIL_WORKER", "1").strip() == "0":
        return
    _started = True
    threading.Thread(target=_worker, name="mail-sync", daemon=True).start()


# --- for other modules -----------------------------------------------------------------------------------------------

@dataclass(frozen=True)
class SmtpTransport:
    host: str
    port: int
    implicit_tls: bool
    user: str
    password: str
    sender: str


def mail_transport(s: Session) -> SmtpTransport | None:
    """How Vereinsheim sends through its own mail server, or None (module off, not switched on, not set up yet):
    then the messages module uses its own SMTP settings. Submission with implicit TLS on port 465; the host is the
    mail server's name, which compose.mail.yaml gives the container on the internal network as well, so the
    certificate fits.

    How the messages module (app/messages.py, outbox.py) is to use it, before its own SMTP settings:

        t = mailserver.mail_transport(session)
        if t is not None:
            with smtplib.SMTP_SSL(t.host, t.port, context=ssl.create_default_context(), timeout=30) as smtp:
                smtp.login(t.user, t.password)
                smtp.send_message(msg, from_addr=t.sender)   # envelope sender; the From header may name the club
        else:
            ...  # the SMTP account of the messages settings, as before

    Call it per send (or per batch), never cache the password beyond that."""
    if not modules.enabled(s).get("mail"):
        return None
    cfg = load_config(s)
    domain, host = domain_of(cfg)
    if not cfg.send_via_own or not cfg.sender_secret_enc or not domain or not host:
        return None
    address = f"{cfg.sender_local}@{domain}"
    return SmtpTransport(host, 465, True, address, crypto.decrypt(cfg.sender_secret_enc), address)


def new_sender_secret() -> str:
    return crypto.encrypt(secrets.token_urlsafe(24))


MAIL_VOLUMES = ("mail-data", "mail-etc")


def mail_backup_note(s: Session) -> dict[str, Any] | None:
    """For the backup: with the module on, the mail is not in Vereinsheim's backup. Returns the i18n code of the
    note and the Docker volumes to back up separately (show `i18n.message(code, lang, ", ".join(volumes))`), or None
    when the module is off."""
    if not modules.enabled(s).get("mail"):
        return None
    return {"code": "mail_backup_note", "volumes": list(MAIL_VOLUMES)}
