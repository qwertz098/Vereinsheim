"""Signing in to and out of the members' area: routes, not commands, because they set the browser's cookie (as
`api.auth_router` does for the administration). They live under /public/my/ and need the web app's header
`X-Vereinsheim: 1`, so another site can neither sign somebody in nor out.

Three ways in, each opening the same kind of session (`access.open_session`): a personal link (again and again), a
link that works once, login and password. Wrong passwords count per login and per address (`auth.check_password`),
wrong links per address (`links.resolve`).
"""

from typing import Annotated

from fastapi import APIRouter, Depends, Request, Response
from fastapi.concurrency import run_in_threadpool
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import api, auth, db, demoguard, links, modules
from ..commands import CommandError, Context, NotFound, audit
from ..config import settings as app_settings
from ..models import PersonalLink
from ..schemas import In, Name, Ok, Out, Password
from . import access
from .demo import demo_account
from .models import MaAccount


class LoginIn(In):
    login: Name
    password: Password
    stay: bool = False  # stay signed in on this device


class SignedInOut(Out):
    first_name: str


def _set_cookie(response: Response, token: str, stay: bool) -> None:
    response.set_cookie(api.member_cookie_name(), token, max_age=access.SESSION_DAYS * 86400 if stay else None,
                        httponly=True, secure=app_settings().secure_cookies, samesite="strict", path="/")


def _gate(request: Request) -> str:
    """The client's address, if the module is on and the request comes from the web app."""
    with db.session() as s:
        if not modules.enabled(s).get(access.MODULE):
            raise NotFound()
    if request.headers.get(api.CSRF_HEADER) != "1":
        raise CommandError("csrf", 403)
    return api.client_ip(request)


Ip = Annotated[str, Depends(_gate)]


def _enter(s: Session, account: MaAccount, via: str, *, link: PersonalLink | None = None,
           stay: bool = True) -> tuple[SignedInOut, str]:
    """Open the session of an account that shows something today, with its entry in the audit log."""
    holder = access.holder_of(s, account)
    if holder is None:
        raise CommandError("ma_nothing_to_see", 403)
    token = access.open_session(s, account, via, link=link, stay=stay)
    audit(Context(session=s, actor=f"member:{account.id}"), "my_sign_in", str(account.id), [via])
    return SignedInOut(first_name=holder.first_name), token


def _open(token: str, ip: str) -> tuple[SignedInOut, str]:
    with db.session(write=True) as s:
        found = links.find(s, token)
        once = found is not None and found.kind == access.ONCE_KIND
        link = links.resolve(s, access.ONCE_KIND if once else access.LINK_KIND, token, ip)
        if not once and not access.load(s).link:
            raise CommandError("ma_link_off", 403)
        account = access.link_account(s, link)
        if account is None or account.disabled:
            raise CommandError("link_invalid", 404)
        if once:
            links.use(link)
            return _enter(s, account, "mail")
        return _enter(s, account, "link", link=link)


def _login(p: LoginIn, ip: str) -> tuple[SignedInOut, str]:
    with db.session() as s:
        if not access.load(s).login:
            raise CommandError("ma_login_off", 403)
        account = s.scalar(select(MaAccount).where(MaAccount.login == p.login))
        found = account.id if account is not None and account.password_hash and not account.disabled else None
        stored = account.password_hash if account is not None and found else auth.DUMMY_HASH
    # outside of any transaction: scrypt takes its time, and strangers can ask for it
    ok = auth.check_password(p.password, stored, f"member:{p.login}", ip)
    with db.session(write=True) as s:
        account = s.get(MaAccount, found) if found and ok else None
        # blocked, or another password, while this one was being checked
        if account is not None and account.password_hash == stored and not account.disabled:
            return _enter(s, account, "password", stay=p.stay)
        audit(Context(session=s, actor=f"ip:{ip}"), "my_sign_in_failed")
    raise CommandError("ma_bad_login", 401)


def _demo() -> tuple[SignedInOut, str]:
    with db.session(write=True) as s:
        account = demo_account(s)
        if account is None:
            raise NotFound()
        return _enter(s, account, "mail", stay=False)


def router() -> APIRouter:
    r = APIRouter(prefix=api.PREFIX + "/public/my", tags=[access.TAG])

    @r.post("/open", response_model=SignedInOut,
            summary="Sign in to the members' area with a personal link or a sign-in link; sets the session cookie.")
    async def my_open(response: Response, body: links.TokenIn, ip: Ip) -> SignedInOut:
        out, token = await run_in_threadpool(_open, body.token, ip)
        _set_cookie(response, token, True)
        return out

    @r.post("/login", response_model=SignedInOut,
            summary="Sign in to the members' area with login and password; sets the session cookie.")
    async def my_login(response: Response, body: LoginIn, ip: Ip) -> SignedInOut:
        out, token = await run_in_threadpool(_login, body, ip)
        _set_cookie(response, token, body.stay)
        return out

    @r.post("/demo", response_model=SignedInOut, summary="Public demo only: look around as one of its members.")
    async def my_demo(response: Response, ip: Ip) -> SignedInOut:
        if not demoguard.serving():
            raise NotFound()
        out, token = await run_in_threadpool(_demo)
        _set_cookie(response, token, False)
        return out

    @r.post("/logout", response_model=Ok, summary="Sign out of the members' area on this device.")
    async def my_logout(request: Request, response: Response, ip: Ip) -> Ok:
        cookie = request.cookies.get(api.member_cookie_name(), "")

        def work() -> None:
            with db.session(write=True) as s:
                access.end_session(s, cookie)

        if cookie:
            await run_in_threadpool(work)
        response.delete_cookie(api.member_cookie_name(), path="/", httponly=True,
                               secure=app_settings().secure_cookies, samesite="strict")
        return Ok()

    return r
