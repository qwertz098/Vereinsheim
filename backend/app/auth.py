"""Administrators: passwords, sign-in sessions and API tokens.

What an administrator may do comes from their roles (`roles.py`); the first one gets every role.
Passwords are hashed with scrypt; sessions and API tokens are random and stored as SHA-256 only, so a copy of the
database lets nobody sign in. Sign-in and sign-out are routes in `api.py`, not commands: they set or clear the
cookie of the browser, which a command cannot do.
"""

import base64
import hashlib
import hmac
import ipaddress
import json
import secrets
import threading
import time
from datetime import UTC, datetime, timedelta
from typing import Annotated

from pydantic import Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from . import config, roles
from .commands import CommandError, Context, NotFound, command
from .models import AdminSession, AdminUser, ApiToken, AuditLog, Setting, utcnow
from .schemas import ById, Email, Empty, In, Language, Name, Ok, Out, Password, ShortText

MIN_PASSWORD = config.MIN_PASSWORD
SESSION_DAYS = 30
TOKEN_PREFIX = "vh_"  # noqa: S105 (a prefix that marks API tokens, not a secret)

_SCRYPT = {"n": 2**15, "r": 8, "p": 1}
# scrypt takes 32 MB per run: at most this many at once, so a burst of sign-ins cannot exhaust the container.
_SCRYPT_SLOTS = threading.BoundedSemaphore(4)


# --- passwords -------------------------------------------------------------------------------------------------------

def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    with _SCRYPT_SLOTS:
        digest = hashlib.scrypt(password.encode(), salt=salt, maxmem=64 * 1024 * 1024, **_SCRYPT)
    return "scrypt${n}${r}${p}${salt}${hash}".format(
        **_SCRYPT, salt=base64.b64encode(salt).decode(), hash=base64.b64encode(digest).decode())


def verify_password(password: str, stored: str) -> bool:
    try:
        kind, n, r, p, salt, digest = stored.split("$")
        if kind != "scrypt":
            return False
        got = hashlib.scrypt(password.encode(), salt=base64.b64decode(salt), n=int(n), r=int(r), p=int(p),
                             maxmem=64 * 1024 * 1024)
    except ValueError:
        return False
    return hmac.compare_digest(got, base64.b64decode(digest))


# Checked against when the login does not exist, so a wrong login takes as long as a wrong password.
DUMMY_HASH = hash_password(secrets.token_urlsafe(16))


def check_new_password(password: str) -> None:
    if len(password) < MIN_PASSWORD:
        raise CommandError("weak_password", 400, MIN_PASSWORD)


# --- tokens ----------------------------------------------------------------------------------------------------------

def new_token(prefix: str = "") -> str:
    return prefix + secrets.token_urlsafe(32)


def token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


# --- throttling of failed sign-ins -----------------------------------------------------------------------------------

class Throttle:
    """Counts failed attempts per key within `window` seconds; a key over its limit waits until its oldest attempt
    leaves the window. Each attempt is counted *before* the password check and taken back on success, under one
    lock, so parallel guesses cannot all slip through. Kept in memory: a restart forgives, which is fine for one
    process on a club server."""

    def __init__(self, window: float = 900.0):
        self.window = window
        self._hits: dict[str, list[float]] = {}
        self._lock = threading.Lock()

    def _recent(self, key: str, now: float) -> list[float]:
        recent = [t for t in self._hits.get(key, []) if now - t < self.window]
        if recent:
            self._hits[key] = recent
        else:
            self._hits.pop(key, None)
        return recent

    MAX_KEYS = 50_000  # strangers reach the link pages: the table must not grow without end

    def _sweep(self, now: float) -> None:
        for key in list(self._hits):
            self._recent(key, now)
        if len(self._hits) > self.MAX_KEYS:  # still too many: forget the oldest
            for key in sorted(self._hits, key=lambda k: self._hits[k][-1])[: len(self._hits) - self.MAX_KEYS]:
                del self._hits[key]

    def attempt(self, limits: dict[str, int]) -> int:
        """Count an attempt for every key; returns 0, or the seconds to wait if a key is over its limit (then
        nothing is counted)."""
        now = time.monotonic()
        with self._lock:
            if len(self._hits) > self.MAX_KEYS:
                self._sweep(now)
            waits = [int(self.window - (now - recent[0])) + 1
                     for key, limit in limits.items() if len(recent := self._recent(key, now)) >= limit]
            if waits:
                return max(waits)
            for key in limits:
                self._hits.setdefault(key, []).append(now)
            return 0

    def blocked(self, key: str, limit: int) -> int:
        """0, or the seconds `key` must wait, without counting anything."""
        now = time.monotonic()
        with self._lock:
            recent = self._recent(key, now)
            return int(self.window - (now - recent[0])) + 1 if len(recent) >= limit else 0

    def forgive(self, *keys: str) -> None:
        """Take back the last attempt of each key (it succeeded)."""
        with self._lock:
            for key in keys:
                hits = self._hits.get(key)
                if hits:
                    hits.pop()
                    if not hits:
                        self._hits.pop(key, None)

    def clear(self) -> None:
        with self._lock:
            self._hits.clear()


THROTTLE = Throttle()
# Per login few, per address more: several administrators may share one address (WireGuard masquerading, Docker
# Desktop), and one of them typing wrong must not lock out the others.
LOGIN_LIMIT, ADDRESS_LIMIT = 5, 30


# On the public site anybody can type a member's sign-in name: there a login is counted per network, so a stranger does
# not lock the member out, and over all networks with a wider limit, so many of them cannot go on guessing.
PUBLIC_LOGIN_LIMIT = 100
# Per login from one IPv6 /48 as well: one customer may have thousands of /64. Neighbours in one /48 (mobile phones)
# share it; the sign-in link by e-mail still works for them.
WIDE_LOGIN_LIMIT = 20


def network(client_ip: str) -> str:
    """The client as limits count it: an IPv6 customer has a whole /64 of addresses."""
    try:
        address = ipaddress.ip_address(client_ip)
    except ValueError:
        return client_ip
    if address.version == 6:
        return str(ipaddress.ip_network(f"{address}/64", strict=False))
    return str(address)


def check_password(password: str, stored: str, throttle_key: str, client_ip: str, *, public: bool = False) -> bool:
    """A throttled password check (sign-in, confirming the own password). Raises CommandError 429 when over limit."""
    login, net = throttle_key.lower()[:200], network(client_ip)
    keys = {f"login:{login}": LOGIN_LIMIT, f"ip:{net}": ADDRESS_LIMIT} if not public else {
        f"login:{login}|{net}": LOGIN_LIMIT, f"login:{login}": PUBLIC_LOGIN_LIMIT, f"ip:{net}": ADDRESS_LIMIT}
    if public and "/" in net:
        keys[f"login:{login}|{ipaddress.ip_network(net).supernet(new_prefix=48)}"] = WIDE_LOGIN_LIMIT
    wait = THROTTLE.attempt(keys)
    if wait:
        raise CommandError("too_many_attempts", 429, (wait + 59) // 60, retry_after=wait)
    with _SCRYPT_SLOTS:
        ok = verify_password(password, stored)
    if ok:
        THROTTLE.forgive(*keys)
    return ok


# --- sign-in ---------------------------------------------------------------------------------------------------------

def sign_in(s: Session, login: str, password: str, client_ip: str) -> tuple[AdminUser, str]:
    """Check login and password and open a session; returns the user and the session token for the cookie."""
    user = s.scalar(select(AdminUser).where(AdminUser.login == login))
    ok = check_password(password, user.password_hash if user else DUMMY_HASH, login, client_ip)
    if not user or not ok or user.disabled:
        raise CommandError("bad_login", 401)
    return user, open_session(s, user)


def open_session(s: Session, user: AdminUser) -> str:
    now = datetime.now(UTC)
    s.query(AdminSession).filter(AdminSession.expires_at < now.isoformat()).delete()
    token = new_token()
    s.add(AdminSession(token_hash=token_hash(token), user_id=user.id,
                       expires_at=(now + timedelta(days=SESSION_DAYS)).replace(microsecond=0).isoformat()))
    return token


def end_sessions(s: Session, user_id: int, keep_hash: str | None = None) -> None:
    """End the sign-ins of a user, except the one with `keep_hash` (the caller's own)."""
    query = s.query(AdminSession).filter(AdminSession.user_id == user_id)
    if keep_hash:
        query = query.filter(AdminSession.token_hash != keep_hash)
    query.delete()


def has_admin(s: Session) -> bool:
    return bool(s.scalar(select(func.count()).select_from(AdminUser)))


def create_first_admin(s: Session, login: str, name: str, password: str) -> AdminUser:
    """The first administrator (first-run page or VH_ADMIN_LOGIN/VH_ADMIN_PASSWORD); refused once there is one."""
    if has_admin(s):
        raise CommandError("already_set_up", 409)
    check_new_password(password)
    user = AdminUser(login=login, name=name or login, password_hash=hash_password(password),
                     roles=roles.dump(roles.ROLES))
    s.add(user)
    s.flush()
    forget_sample(s)
    return user


def forget_sample(s: Session) -> None:
    """A real administrator makes the database the club's own: whatever came from the demo seed (`python -m app.demo
    seed`, to try things out) is real data from now on, and demo mode will not open it without a password."""
    if not config.settings().demo:
        s.query(Setting).filter(Setting.key == "demo").delete()


def sign_out(s: Session, token: str) -> None:
    s.query(AdminSession).filter(AdminSession.token_hash == token_hash(token)).delete()


def user_of_session(s: Session, token: str) -> AdminUser | None:
    row = s.scalar(select(AdminSession).where(AdminSession.token_hash == token_hash(token)))
    if row is None or row.expires_at < utcnow():
        return None
    user = s.get(AdminUser, row.user_id)
    return None if user is None or user.disabled else user


def user_of_api_token(s: Session, token: str) -> tuple[AdminUser, ApiToken] | None:
    if not token.startswith(TOKEN_PREFIX):
        return None
    row = s.scalar(select(ApiToken).where(ApiToken.token_hash == token_hash(token)))
    if row is None:
        return None
    user = s.get(AdminUser, row.user_id)
    if user is None or user.disabled:
        return None
    return user, row


DEMO_LOGIN = "demo"


def demo_user(s: Session) -> AdminUser | None:
    """The demo board of the public demo (VH_DEMO=1), made by the demo seed."""
    user = s.scalar(select(AdminUser).where(AdminUser.login == DEMO_LOGIN))
    return None if user is None or user.disabled else user


def ensure_first_admin(s: Session, login: str, password: str) -> bool:
    """Create the first administrator from VH_ADMIN_LOGIN / VH_ADMIN_PASSWORD when there is none yet (for set-ups
    by script; otherwise the first-run page of the administration does it)."""
    if not login or not password or has_admin(s):
        return False
    create_first_admin(s, login, login, password)
    return True


def _active_board(s: Session) -> list[int]:
    """Ids of the enabled accounts with the board role (someone must always be able to manage the accounts)."""
    users = s.scalars(select(AdminUser).where(AdminUser.disabled.is_(False)))
    return [u.id for u in users if "board" in roles.parse(u.roles)]


def _keep_board(s: Session, user: AdminUser) -> None:
    """Refuse when `user` is the last enabled board member (call before disabling, deleting or taking the role)."""
    if _active_board(s) == [user.id]:
        raise CommandError("last_board", 409)


def _actor_user(ctx: Context) -> AdminUser:
    user = ctx.session.get(AdminUser, ctx.user_id) if ctx.user_id else None
    if user is None:
        raise CommandError("unauthenticated", 401)
    return user


# --- commands --------------------------------------------------------------------------------------------------------

RoleList = Annotated[list[roles.Role], Field(max_length=len(roles.ROLES))]


class UserOut(Out):
    id: int
    login: str
    name: str
    email: str
    language: str
    disabled: bool
    created_at: str
    roles: list[str]


def user_out(u: AdminUser) -> UserOut:
    return UserOut(id=u.id, login=u.login, name=u.name, email=u.email, language=u.language, disabled=u.disabled,
                   created_at=u.created_at, roles=roles.parse(u.roles))


class MeOut(UserOut):
    rights: list[str]  # what this sign-in (or token) may; the web app hides the rest, the server checks anyway


class UserList(Out):
    items: list[UserOut]


def _me_out(ctx: Context, user: AdminUser) -> MeOut:
    from .docslink import reading, search

    rights = sorted([*(ctx.rights if ctx.rights is not None else roles.RIGHTS), *search.rights(ctx),
                     *reading.rights(ctx)])
    return MeOut(**user_out(user).model_dump(), rights=rights)


@command("me", "The signed-in administrator, with their roles and the rights of this sign-in.", input=Empty,
         output=MeOut, method="GET", path="/me", tag="admins", right=roles.ANY)
def me(ctx: Context, _: Empty) -> MeOut:
    return _me_out(ctx, _actor_user(ctx))


class MeUpdate(In):
    name: ShortText | None = None
    email: Email | None = None
    language: Language | None = None
    current_password: Password | None = None
    new_password: Password | None = None


@command("me_update", "Change your own name, e-mail, language or password. A new password needs the current one "
         "and ends your sign-ins on other devices.",
         input=MeUpdate, output=MeOut, method="PATCH", path="/me", tag="admins", right=roles.ANY)
def me_update(ctx: Context, p: MeUpdate) -> MeOut:
    user = _actor_user(ctx)
    if p.new_password is not None:
        if not check_password(p.current_password or "", user.password_hash, user.login, ctx.client_ip):
            raise CommandError("wrong_password", 400)
        check_new_password(p.new_password)
        user.password_hash = hash_password(p.new_password)
        end_sessions(ctx.session, user.id, keep_hash=ctx.session_hash)
    for name in ("name", "email", "language"):
        value = getattr(p, name)
        if value is not None:
            setattr(user, name, value)
    return _me_out(ctx, user)


@command("admin_user_list", "All administrators.", input=Empty, output=UserList, method="GET", path="/admin-users",
         tag="admins")
def admin_user_list(ctx: Context, _: Empty) -> UserList:
    users = ctx.session.scalars(select(AdminUser).order_by(func.lower(AdminUser.login)))
    return UserList(items=[user_out(u) for u in users])


class UserCreate(In):
    login: Name
    name: ShortText = ""
    email: Email = ""
    password: Password
    roles: RoleList = []


def _audit_roles(ctx: Context, user: AdminUser) -> None:
    """Role changes get an entry of their own that names the roles: who may what is what the log is for (role
    names are no personal data, unlike the values the log otherwise leaves out)."""
    ctx.session.add(AuditLog(actor=ctx.actor, command="admin_roles", target=str(user.id),
                             detail=json.dumps({"fields": ["roles"], "roles": roles.parse(user.roles)})))


@command("admin_user_create", "Add an administrator with their roles (board, treasurer, members, messages, backup).",
         input=UserCreate, output=UserOut, method="POST", path="/admin-users", tag="admins")
def admin_user_create(ctx: Context, p: UserCreate) -> UserOut:
    check_new_password(p.password)
    if ctx.session.scalar(select(AdminUser).where(AdminUser.login == p.login)):
        raise CommandError("login_taken", 409, p.login)
    user = AdminUser(login=p.login, name=p.name or p.login, email=p.email, password_hash=hash_password(p.password),
                     roles=roles.dump(p.roles))
    ctx.session.add(user)
    ctx.session.flush()
    forget_sample(ctx.session)
    _audit_roles(ctx, user)
    return user_out(user)


class UserUpdate(In):
    id: int
    name: ShortText | None = None
    email: Email | None = None
    disabled: bool | None = None
    password: Password | None = None
    roles: RoleList | None = None


@command("admin_user_update", "Change an administrator: name, e-mail, roles, disable or enable, set a new password. "
         "Disabling or a new password ends their sign-ins; their API tokens work only while they are enabled. "
         "The last enabled board member keeps the board role.",
         input=UserUpdate, output=UserOut, method="PATCH", path="/admin-users/{id}", tag="admins")
def admin_user_update(ctx: Context, p: UserUpdate) -> UserOut:
    user = ctx.session.get(AdminUser, p.id)
    if user is None:
        raise NotFound()
    if user.id == ctx.user_id and (p.password is not None or p.disabled):
        # Own password only with the current one (me_update), and nobody disables themselves by accident.
        raise CommandError("use_own_account", 409)
    if (p.disabled and not user.disabled) or (p.roles is not None and "board" not in p.roles):
        _keep_board(ctx.session, user)
    if p.roles is not None and roles.dump(p.roles) != roles.dump(roles.parse(user.roles)):
        user.roles = roles.dump(p.roles)
        _audit_roles(ctx, user)
    if p.password is not None:
        check_new_password(p.password)
        user.password_hash = hash_password(p.password)
    if p.name is not None:
        user.name = p.name
    if p.email is not None:
        user.email = p.email
    if p.disabled is not None:
        user.disabled = p.disabled
    if p.password is not None or p.disabled:
        end_sessions(ctx.session, user.id)
    return user_out(user)


@command("admin_user_delete", "Remove an administrator with their sign-ins and API tokens.", input=ById, output=Ok,
         method="DELETE", path="/admin-users/{id}", tag="admins")
def admin_user_delete(ctx: Context, p: ById) -> Ok:
    user = ctx.session.get(AdminUser, p.id)
    if user is None:
        raise NotFound()
    if user.id == ctx.user_id:
        raise CommandError("use_own_account", 409)
    if not user.disabled:
        _keep_board(ctx.session, user)
    ctx.session.delete(user)
    return Ok()


class TokenOut(Out):
    id: int
    name: str
    user_login: str
    roles: list[str]
    created_at: str
    last_used_at: str | None


class TokenList(Out):
    items: list[TokenOut]


class TokenCreated(TokenOut):
    token: str


def _is_board(ctx: Context) -> bool:
    return ctx.rights is None or "club" in ctx.rights


def _token_out(t: ApiToken, login: str) -> TokenOut:
    return TokenOut(id=t.id, name=t.name, user_login=login, roles=roles.parse(t.roles), created_at=t.created_at,
                    last_used_at=t.last_used_at)


@command("api_token_list", "API tokens (for scripts and AI agents): the board sees all, everybody else their own.",
         input=Empty, output=TokenList, method="GET", path="/api-tokens", tag="admins", right=roles.ANY)
def api_token_list(ctx: Context, _: Empty) -> TokenList:
    query = select(ApiToken, AdminUser.login).join(AdminUser).order_by(ApiToken.id)
    if not _is_board(ctx):
        query = query.where(ApiToken.user_id == ctx.user_id)
    return TokenList(items=[_token_out(t, login) for t, login in ctx.session.execute(query)])


class TokenCreate(In):
    name: Name
    roles: RoleList | None = None  # left out: all of your roles; never more than yours


@command("api_token_create", "Create an API token that acts as you, with your roles or some of them. The token is "
         "shown only in this answer.", input=TokenCreate, output=TokenCreated, method="POST", path="/api-tokens",
         tag="admins", right=roles.ANY)
def api_token_create(ctx: Context, p: TokenCreate) -> TokenCreated:
    user = _actor_user(ctx)
    own = roles.parse(user.roles)
    if ctx.rights is not None and ctx.via == "api":  # a token makes a token: not beyond its own rights
        own = [r for r in own if roles.RIGHTS_OF_ROLE[r] <= set(ctx.rights)]
    wanted = own if p.roles is None else roles.clean(p.roles)
    if not set(wanted) <= set(own):
        raise CommandError("roles_not_yours", 403)
    token = new_token(TOKEN_PREFIX)
    row = ApiToken(name=p.name, token_hash=token_hash(token), user_id=user.id, roles=roles.dump(wanted))
    ctx.session.add(row)
    ctx.session.flush()
    return TokenCreated(**_token_out(row, user.login).model_dump(), token=token)


@command("api_token_delete", "Delete an API token; it stops working at once. Your own, or any for the board.",
         input=ById, output=Ok, method="DELETE", path="/api-tokens/{id}", tag="admins", right=roles.ANY)
def api_token_delete(ctx: Context, p: ById) -> Ok:
    row = ctx.session.get(ApiToken, p.id)
    if row is None or (not _is_board(ctx) and row.user_id != ctx.user_id):
        raise NotFound()
    ctx.session.delete(row)
    return Ok()
