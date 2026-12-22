"""The administration's side of the members' area (right "memberarea": board and membership role): who has an access,
inviting by e-mail, links to hand out, blocking, settings."""

from collections import Counter
from typing import Annotated, Literal

from pydantic import Field, StringConstraints
from sqlalchemy.orm import Session

from .. import settings as club_settings
from ..commands import CommandError, Context, NotFound, command
from ..db import fold
from ..models import utcnow
from ..schemas import ById, Email, Empty, In, Ok, Out
from . import access, mails
from .access import TAG
from .models import MaAccount

State = Literal["none", "invited", "active", "blocked"]


# --- settings --------------------------------------------------------------------------------------------------------

class SettingsOut(Out):
    link: bool
    login: bool
    self_service: bool
    min_age: int
    link_days: int
    proof: bool
    contact_email: str
    mail_ready: bool  # links can go out by e-mail


def _settings_out(s: Session) -> SettingsOut:
    return SettingsOut(**access.load(s).model_dump(), mail_ready=access.mail_ready(s))


@command("memberarea_settings", "Settings of the members' area: the ways in, from which age, how long links work.",
         input=Empty, output=SettingsOut, method="GET", path="/memberarea/settings", tag=TAG)
def memberarea_settings(ctx: Context, _: Empty) -> SettingsOut:
    access.require(ctx)
    return _settings_out(ctx.session)


class SettingsUpdate(In):
    link: bool | None = None
    login: bool | None = None
    self_service: bool | None = None
    min_age: Annotated[int, Field(ge=7, le=18)] | None = None
    link_days: Annotated[int, Field(ge=1, le=5 * 365)] | None = None
    proof: bool | None = None
    contact_email: Email | None = None


@command("memberarea_settings_update", "Change the settings of the members' area. Switching a way in off signs out who "
         "came in by it; their links and passwords work again once it is back on. At least one way stays.",
         input=SettingsUpdate, output=SettingsOut, method="PATCH", path="/memberarea/settings", tag=TAG)
def memberarea_settings_update(ctx: Context, p: SettingsUpdate) -> SettingsOut:
    access.require(ctx)
    s = ctx.session
    cfg = access.load(s).model_copy(update=p.model_dump(exclude_none=True))
    if not (cfg.link or cfg.login):
        raise CommandError("ma_no_way_in", 400)
    club_settings.store(s, access.MODULE, cfg)
    return _settings_out(s)


# --- who has an access -----------------------------------------------------------------------------------------------

class AccessRow(Out):
    key: str  # "m<member>" or "c<contact>": whom the other commands name
    account_id: int | None
    member_id: int  # the member, or the guardian's first child
    name: str
    guardian: bool  # a parent who is no member
    children: list[str]  # first names of the children under 18 whose data they see
    email: str
    state: State
    password: bool  # chose a password
    last_used_at: str | None


class AccessQuery(In):
    q: Annotated[str, StringConstraints(max_length=100)] = ""  # part of a name (also a child's) or e-mail address
    state: State | None = None
    offset: Annotated[int, Field(ge=0)] = 0
    limit: Annotated[int, Field(ge=1, le=200)] = 50


class AccessPage(Out):
    total: int  # with the search and the state
    items: list[AccessRow]
    counts: dict[State, int]  # everybody, by state
    invitable: int  # without an access so far and with an e-mail address


def _state(account: MaAccount | None) -> State:
    if account is None:
        return "none"
    if account.disabled:
        return "blocked"
    return "active" if account.last_used_at else "invited" if account.invited_at else "none"


def _row(h: access.Holder, account: MaAccount | None) -> AccessRow:
    return AccessRow(key=h.key, account_id=account.id if account else None,
                     member_id=h.member.id if h.member else h.children[0].id, name=h.name, guardian=h.member is None,
                     children=[c.first_name for c in h.children], email=h.email, state=_state(account),
                     password=bool(account and account.password_hash),
                     last_used_at=account.last_used_at if account else None)


def _sort_name(h: access.Holder) -> tuple[str, str]:
    first, _, last = h.name.rpartition(" ")
    return (fold(h.member.last_name), fold(h.member.first_name)) if h.member else (fold(last), fold(first))


@command("memberarea_access", "Everybody who may use the members' area today (members from the age set, and parents of "
         "members under 18), with the state of their access.", input=AccessQuery, output=AccessPage, method="GET",
         path="/memberarea/access", tag=TAG)
def memberarea_access(ctx: Context, p: AccessQuery) -> AccessPage:
    access.require(ctx)
    s = ctx.session
    club = access.Club(s)
    rows = [_row(h, club.account(h)) for h in sorted(club.holders(), key=_sort_name)]
    words = fold(p.q).split()
    found = [r for r in rows if (p.state is None or r.state == p.state)
             and all(w in fold(" ".join([r.name, r.email, *r.children])) for w in words)]
    return AccessPage(total=len(found), items=found[p.offset:p.offset + p.limit],
                      counts={"none": 0, "invited": 0, "active": 0, "blocked": 0} | Counter(r.state for r in rows),
                      invitable=sum(r.state == "none" and bool(r.email) for r in rows))


# --- inviting and links ----------------------------------------------------------------------------------------------

Key = Annotated[str, StringConstraints(pattern=r"^[mc][0-9]{1,18}$")]


class InviteIn(In):
    keys: Annotated[list[Key], Field(max_length=2000)] = []
    everybody: bool = False  # everybody who has no access so far, instead of `keys`


class Invited(Out):
    sent: int
    skipped: list[str]  # names from `keys` without an address, or blocked


@command("memberarea_invite", "Invite people by e-mail: each gets their own link (the personal one, or with links "
         "switched off one that works once to choose a password). Links they have keep working.",
         input=InviteIn, output=Invited, method="POST", path="/memberarea/invite", tag=TAG)
def memberarea_invite(ctx: Context, p: InviteIn) -> Invited:
    access.require(ctx)
    s = ctx.session
    if not access.mail_ready(s):
        raise CommandError("ma_mail_off", 409)
    club = access.Club(s)
    wanted = set(p.keys)
    chosen: list[tuple[access.Holder, MaAccount]] = []
    skipped = []
    for h in club.holders():
        account = club.account(h)
        if (_state(account) != "none") if p.everybody else (h.key not in wanted):
            continue
        if not h.email or (account is not None and account.disabled):
            skipped.append(h.name)
            continue
        account = access.account_for(s, club, h)
        account.invited_at = utcnow()
        chosen.append((h, account))
    if not chosen:
        raise CommandError("ma_nobody_to_invite", 409)
    return Invited(sent=mails.queue(ctx, mails.INVITE, chosen, ctx.lang), skipped=[] if p.everybody else skipped)


class LinkIn(In):
    key: Key


class LinkMade(Out):
    name: str
    path: str  # /my#<token>, shown once
    expires_at: str | None
    once: bool  # works once, to choose a password (personal links are switched off)


@command("memberarea_link", "Make a person's link to hand out (paper, WhatsApp); shown once. The links they had stop "
         "working, every device is signed out and the password is gone.", input=LinkIn, output=LinkMade, method="POST",
         path="/memberarea/link", tag=TAG)
def memberarea_link(ctx: Context, p: LinkIn) -> LinkMade:
    access.require(ctx)
    s = ctx.session
    club, h = access.by_key(s, p.key)
    if h is None:
        raise CommandError("ma_not_possible", 409)
    account = access.account_for(s, club, h)
    if account.disabled:
        raise CommandError("ma_blocked", 409)
    ctx.audit_target = str(account.id)
    access.shut_out(s, account)
    account.invited_at = utcnow()
    once = not access.load(s).link
    link, path = access.make_link(s, account, once=once)
    return LinkMade(name=h.name, path=path, expires_at=link.expires_at, once=once)


# --- blocking --------------------------------------------------------------------------------------------------------

def _account(s: Session, account_id: int) -> MaAccount:
    account = s.get(MaAccount, account_id)
    if account is None:
        raise NotFound()
    return account


@command("memberarea_block", "Block an access: every device is signed out, links and the password stop for good, and "
         "the person cannot ask for a new link.", input=ById, output=Ok, method="POST",
         path="/memberarea/accounts/{id}/block", tag=TAG)
def memberarea_block(ctx: Context, p: ById) -> Ok:
    access.require(ctx)
    s = ctx.session
    account = _account(s, p.id)
    club = access.club_of(s, account)
    h = club.holder(account)
    access.close(s, (access.settle(s, club, h) if h else None) or account)
    return Ok()


@command("memberarea_unblock", "Allow a blocked access again; the person needs a new link or invitation.", input=ById,
         output=Ok, method="POST", path="/memberarea/accounts/{id}/unblock", tag=TAG)
def memberarea_unblock(ctx: Context, p: ById) -> Ok:
    access.require(ctx)
    _account(ctx.session, p.id).disabled = False
    return Ok()
