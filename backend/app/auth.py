"""Administrators: passwords, sign-in sessions and API tokens.

For now every administrator may do everything (plan: "vorerst sind alle Verwaltungsnutzer gleichberechtigt").
Passwords are hashed with scrypt; sessions and API tokens are random and stored as SHA-256 only, so a copy of the
database lets nobody sign in. Sign-in and sign-out are routes in `api.py`, not commands: they set or clear the
cookie of the browser, which a command cannot do.
"""

import base64
import hashlib
import hmac
import secrets
import threading
import time
from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .commands import CommandError, Context, NotFound, command
from .models import AdminSession, AdminUser, ApiToken, utcnow
from .schemas import ById, Email, Empty, In, Language, Name, Ok, Out, ShortText

MIN_PASSWORD = 10
SESSION_DAYS = 30
TOKEN_PREFIX = "vh_"  # noqa: S105 (a prefix that marks API tokens, not a secret)

_SCRYPT = {"n": 2**15, "r": 8, "p": 1}


# --- passwords -------------------------------------------------------------------------------------------------------

def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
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
_DUMMY_HASH = hash_password(secrets.token_urlsafe(16))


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
    """At most `limit` failures per key within `window` seconds; then the key waits until the oldest one expires.
    Kept in memory: a restart forgives, which is fine for a club server with one process."""

    def __init__(self, limit: int = 5, window: float = 900.0):
        self.limit, self.window = limit, window
        self._fails: dict[str, list[float]] = {}
        self._lock = threading.Lock()

    def _recent(self, key: str, now: float) -> list[float]:
        recent = [t for t in self._fails.get(key, []) if now - t < self.window]
        if recent:
            self._fails[key] = recent
        else:
            self._fails.pop(key, None)
        return recent

    def blocked(self, *keys: str) -> bool:
        now = time.monotonic()
        with self._lock:
            return any(len(self._recent(k, now)) >= self.limit for k in keys)

    def fail(self, *keys: str) -> None:
        now = time.monotonic()
        with self._lock:
            for k in keys:
                self._fails.setdefault(k, []).append(now)

    def clear(self, *keys: str) -> None:
        with self._lock:
            for k in keys:
                self._fails.pop(k, None)


THROTTLE = Throttle()


# --- sign-in ---------------------------------------------------------------------------------------------------------

def sign_in(s: Session, login: str, password: str, client_ip: str) -> tuple[AdminUser, str]:
    """Check login and password and open a session; returns the user and the session token for the cookie."""
    keys = (f"ip:{client_ip}", f"login:{login.lower()}")
    if THROTTLE.blocked(*keys):
        raise CommandError("too_many_attempts", 429)
    user = s.scalar(select(AdminUser).where(AdminUser.login == login))
    ok = verify_password(password, user.password_hash if user else _DUMMY_HASH)
    if not user or not ok or user.disabled:
        THROTTLE.fail(*keys)
        raise CommandError("bad_login", 401)
    THROTTLE.clear(*keys)
    now = datetime.now(UTC)
    s.query(AdminSession).filter(AdminSession.expires_at < now.isoformat()).delete()
    token = new_token()
    s.add(AdminSession(token_hash=token_hash(token), user_id=user.id,
                       expires_at=(now + timedelta(days=SESSION_DAYS)).replace(microsecond=0).isoformat()))
    return user, token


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


def ensure_first_admin(s: Session, login: str, password: str) -> bool:
    """Create the first administrator from VH_ADMIN_LOGIN / VH_ADMIN_PASSWORD when there is none yet."""
    if not login or not password or s.scalar(select(func.count()).select_from(AdminUser)):
        return False
    check_new_password(password)
    s.add(AdminUser(login=login, name=login, password_hash=hash_password(password)))
    return True


def _active_admins(s: Session) -> int:
    return s.scalar(select(func.count()).select_from(AdminUser).where(AdminUser.disabled.is_(False))) or 0


def _actor_user(ctx: Context) -> AdminUser:
    user = ctx.session.get(AdminUser, ctx.user_id) if ctx.user_id else None
    if user is None:
        raise CommandError("unauthenticated", 401)
    return user


# --- commands --------------------------------------------------------------------------------------------------------

class UserOut(Out):
    id: int
    login: str
    name: str
    email: str
    language: str
    disabled: bool
    created_at: str


def user_out(u: AdminUser) -> UserOut:
    return UserOut(id=u.id, login=u.login, name=u.name, email=u.email, language=u.language, disabled=u.disabled,
                   created_at=u.created_at)


class UserList(Out):
    items: list[UserOut]


@command("me", "The signed-in administrator.", input=Empty, output=UserOut, method="GET", path="/me", tag="admins")
def me(ctx: Context, _: Empty) -> UserOut:
    return user_out(_actor_user(ctx))


class MeUpdate(In):
    name: ShortText | None = None
    email: Email | None = None
    language: Language | None = None
    current_password: str | None = None
    new_password: str | None = None


@command("me_update", "Change your own name, e-mail, language or password (the password needs the current one).",
         input=MeUpdate, output=UserOut, method="PATCH", path="/me", tag="admins")
def me_update(ctx: Context, p: MeUpdate) -> UserOut:
    user = _actor_user(ctx)
    if p.new_password is not None:
        if not verify_password(p.current_password or "", user.password_hash):
            raise CommandError("bad_login", 400)
        check_new_password(p.new_password)
        user.password_hash = hash_password(p.new_password)
    for name in ("name", "email", "language"):
        value = getattr(p, name)
        if value is not None:
            setattr(user, name, value)
    return user_out(user)


@command("admin_user_list", "All administrators.", input=Empty, output=UserList, method="GET", path="/admin-users",
         tag="admins")
def admin_user_list(ctx: Context, _: Empty) -> UserList:
    users = ctx.session.scalars(select(AdminUser).order_by(func.lower(AdminUser.login)))
    return UserList(items=[user_out(u) for u in users])


class UserCreate(In):
    login: Name
    name: ShortText = ""
    email: Email = ""
    password: str


@command("admin_user_create", "Add an administrator.", input=UserCreate, output=UserOut, method="POST",
         path="/admin-users", tag="admins")
def admin_user_create(ctx: Context, p: UserCreate) -> UserOut:
    check_new_password(p.password)
    if ctx.session.scalar(select(AdminUser).where(AdminUser.login == p.login)):
        raise CommandError("login_taken", 409, p.login)
    user = AdminUser(login=p.login, name=p.name or p.login, email=p.email, password_hash=hash_password(p.password))
    ctx.session.add(user)
    ctx.session.flush()
    return user_out(user)


class UserUpdate(In):
    id: int
    name: ShortText | None = None
    email: Email | None = None
    disabled: bool | None = None
    password: str | None = None


@command("admin_user_update", "Change an administrator: name, e-mail, disable or enable, set a new password. "
         "Disabling or a new password ends their sign-ins; their API tokens work only while they are enabled.",
         input=UserUpdate, output=UserOut, method="PATCH", path="/admin-users/{id}", tag="admins")
def admin_user_update(ctx: Context, p: UserUpdate) -> UserOut:
    user = ctx.session.get(AdminUser, p.id)
    if user is None:
        raise NotFound()
    if p.disabled and not user.disabled and _active_admins(ctx.session) <= 1:
        raise CommandError("last_admin", 409)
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
        ctx.session.query(AdminSession).filter(AdminSession.user_id == user.id).delete()
    return user_out(user)


@command("admin_user_delete", "Remove an administrator with their sign-ins and API tokens.", input=ById, output=Ok,
         method="DELETE", path="/admin-users/{id}", tag="admins")
def admin_user_delete(ctx: Context, p: ById) -> Ok:
    user = ctx.session.get(AdminUser, p.id)
    if user is None:
        raise NotFound()
    if not user.disabled and _active_admins(ctx.session) <= 1:
        raise CommandError("last_admin", 409)
    ctx.session.delete(user)
    return Ok()


class TokenOut(Out):
    id: int
    name: str
    user_login: str
    created_at: str
    last_used_at: str | None


class TokenList(Out):
    items: list[TokenOut]


class TokenCreated(TokenOut):
    token: str


@command("api_token_list", "API tokens of all administrators (for scripts and AI agents).", input=Empty,
         output=TokenList, method="GET", path="/api-tokens", tag="admins")
def api_token_list(ctx: Context, _: Empty) -> TokenList:
    rows = ctx.session.execute(select(ApiToken, AdminUser.login).join(AdminUser).order_by(ApiToken.id))
    return TokenList(items=[TokenOut(id=t.id, name=t.name, user_login=login, created_at=t.created_at,
                                     last_used_at=t.last_used_at) for t, login in rows])


class TokenCreate(In):
    name: Name


@command("api_token_create", "Create an API token that acts as you. The token is shown only in this answer.",
         input=TokenCreate, output=TokenCreated, method="POST", path="/api-tokens", tag="admins")
def api_token_create(ctx: Context, p: TokenCreate) -> TokenCreated:
    user = _actor_user(ctx)
    token = new_token(TOKEN_PREFIX)
    row = ApiToken(name=p.name, token_hash=token_hash(token), user_id=user.id)
    ctx.session.add(row)
    ctx.session.flush()
    return TokenCreated(id=row.id, name=row.name, user_login=user.login, created_at=row.created_at,
                        last_used_at=None, token=token)


@command("api_token_delete", "Delete an API token; it stops working at once.", input=ById, output=Ok,
         method="DELETE", path="/api-tokens/{id}", tag="admins")
def api_token_delete(ctx: Context, p: ById) -> Ok:
    row = ctx.session.get(ApiToken, p.id)
    if row is None:
        raise NotFound()
    ctx.session.delete(row)
    return Ok()
