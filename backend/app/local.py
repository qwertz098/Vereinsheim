"""Who gets into the desktop app (app/desktop.py: one computer, one person, no server).

127.0.0.1 is reachable by every program and user of the computer. The window's address therefore carries a ticket that
works once and gives it a session (`redeem`). With a password switched on (Settings › Password) the ticket gives
nothing and the page asks for it. Sessions live in memory and end with the app. There is one account, "local", with
every right (Kristian, 2026-12-22: „Nutzer darf alles“); a restored backup of a server gets it at the first request.
"""

import threading
import time

from sqlalchemy import select

from . import auth, db, localdata, roles
from .commands import CommandError, Context, NotFound, audit, command
from .config import settings
from .guides.models import GuideRun
from .models import AdminUser, Member
from .schemas import Empty, In, Out, Password

LOGIN = "local"
NAME = "Desktop"  # who booked or wrote something, where the app names it
OPEN_PATH = "/local/open"
TICKET_SECONDS = 120

_LOCK = threading.Lock()
_TICKETS: dict[str, float] = {}  # hash -> valid until (monotonic)
_SESSIONS: set[str] = set()  # hashes


# --- who gets in ------------------------------------------------------------------------------------------------------

def new_ticket() -> str:
    ticket = auth.new_token()
    with _LOCK:
        _TICKETS[auth.token_hash(ticket)] = time.monotonic() + TICKET_SECONDS
    return ticket


def _new_session() -> str:
    token = auth.new_token()
    with _LOCK:
        _SESSIONS.add(auth.token_hash(token))
    return token


def valid(ticket: str) -> bool:
    with _LOCK:
        return _TICKETS.get(auth.token_hash(ticket), 0.0) >= time.monotonic()


def redeem(ticket: str) -> str | None:
    """A session for the window's ticket; None if it is wrong, used or old, or if a password is asked for."""
    with _LOCK:
        until = _TICKETS.pop(auth.token_hash(ticket), 0.0)
    if until < time.monotonic() or localdata.password_hash(settings().data_dir):
        return None
    return _new_session()


def first_page() -> str:
    """Where the window opens. An empty club starts with the guided procedures, the first set-up among them; nothing is
    stored for that, so a computer that is about to join a shared folder has no changes of its own."""
    with db.session() as s:
        empty = s.scalar(select(Member.id).limit(1)) is None and s.scalar(select(GuideRun.id).limit(1)) is None
    return "/admin/guides" if empty else "/admin"


def signed_in(token: str) -> bool:
    return bool(token) and auth.token_hash(token) in _SESSIONS


def sign_out(token: str) -> None:
    with _LOCK:
        _SESSIONS.discard(auth.token_hash(token))


def account() -> int:
    """The id of the one account; made when it is not there (first start, or a restored backup of a server)."""
    query = select(AdminUser.id).where(AdminUser.login == LOGIN)
    with db.session() as s:
        found = s.scalar(query.where(AdminUser.name != ""))
    if found is not None:
        return found
    with db.session(write=True) as s:
        found = s.scalar(query)
        if found is None:
            user = AdminUser(login=LOGIN, name=NAME, password_hash=localdata.NO_PASSWORD, roles=roles.dump(roles.ROLES))
            s.add(user)
            s.flush()
            auth.forget_sample(s)
            found = user.id
        else:  # made before it had a name
            s.get_one(AdminUser, found).name = NAME
        return found


def sign_in(password: str, client_ip: str) -> tuple[auth.UserOut, str]:
    """With the password, while one is switched on. Without one only the window's ticket opens the app."""
    stored = localdata.password_hash(settings().data_dir)
    ok = bool(stored) and auth.check_password(password, stored, LOGIN, client_ip)
    user_id = account()
    with db.session(write=True) as s:
        audit(Context(session=s, actor=f"admin:{LOGIN}"), "sign_in" if ok else "sign_in_failed", str(user_id))
        out = auth.user_out(s.get_one(AdminUser, user_id))
    if not ok:
        raise CommandError("wrong_password", 401)
    return out, _new_session()


class LocalOut(Out):
    password: bool  # the app asks for a password when it opens
    data_dir: str  # where everything is stored on this computer


class LocalPasswordIn(In):
    current_password: Password | None = None
    new_password: Password | None = None  # none: open without a password from now on


def _state() -> LocalOut:
    folder = settings().data_dir
    return LocalOut(password=bool(localdata.password_hash(folder)), data_dir=str(folder))


@command("local_state", "Desktop app: whether it asks for a password, and its data folder (empty on a server).",
         input=Empty, output=LocalOut, method="GET", path="/local", tag="admins")
def local_state(ctx: Context, _: Empty) -> LocalOut:
    return _state() if settings().local else LocalOut(password=False, data_dir="")


@command("local_password", "Desktop app only: switch the password on, change it, or switch it off (no new password). "
         "Once one is set, every change needs it.", input=LocalPasswordIn, output=LocalOut, method="PUT",
         path="/local/password", tag="admins")
def local_password(ctx: Context, p: LocalPasswordIn) -> LocalOut:
    if not settings().local:
        raise NotFound()
    folder = settings().data_dir
    stored = localdata.password_hash(folder)
    if stored and not auth.check_password(p.current_password or "", stored, LOGIN, ctx.client_ip):
        raise CommandError("wrong_password", 400)
    if p.new_password is not None:
        auth.check_new_password(p.new_password)
    localdata.set_password_hash(folder, auth.hash_password(p.new_password) if p.new_password else "")
    return _state()
