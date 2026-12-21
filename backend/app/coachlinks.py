"""The coach's personal link (kind "coach", /coach#<token>): one link per member for everything a coach does without
an account (plan, "Anwesenheitslisten"; decisions 2026-12-21):

- the attendance lists, address book, messages and statistics of the groups they lead (module "attendance",
  `app/attendance/coach.py`),
- their contributions to the website (module "homepage", `app/homepage/coach.py`), for the departments the editors
  chose (`HpCoach`, kept per member).

What a link covers is worked out again on every use: the groups where the member is coach or helper today
(`group_current`), and the website departments still held. A member who left the club, or holds none of these roles
any more, finds the link invalid; a role that comes back makes it work again (blocking is the board's tool).

An optional short PIN is asked on every request: a lost phone with the link in its history is not enough then. It
is stored salted with SHA-256 (a 4- to 8-digit PIN is found by trying in seconds whatever the hash, so the
protection is the throttle: 5 wrong PINs per link in 15 minutes, then it waits).

The board (and the membership role) makes, renews and blocks links; with the attendance module off the website's
editors may too, because then a link only reaches the website.
"""

import hashlib
import hmac
import secrets
from dataclasses import dataclass
from typing import Annotated

from pydantic import Field, StringConstraints
from sqlalchemy import select
from sqlalchemy.orm import Session

from . import links, modules, roles
from .auth import Throttle
from .commands import CommandError, Context, NotFound, command
from .dates import today
from .members import group_current, member_current
from .models import Member, MemberGroup, PersonalLink, SportGroup
from .schemas import Empty, In, Ok, Out

KIND = "coach"
PATH = "/coach"
COACH_ROLES = ("coach", "helper")
TAG = "coaches"
PIN_LIMIT = 5  # wrong PINs per link within the throttle's window (15 minutes)
PIN_THROTTLE = Throttle(window=900.0)
Pin = Annotated[str, StringConstraints(pattern=r"^[0-9]{4,8}$")]


class CoachIn(links.TokenIn):
    """The body of every coach link request: the token from the address's fragment and, if the link has one, the
    PIN."""

    pin: Annotated[str, StringConstraints(max_length=12)] = ""


# --- what a member leads ---------------------------------------------------------------------------------------------

def led_groups(s: Session, member_id: int, day: str) -> dict[int, str]:
    """Group id -> role (coach before helper) of the groups the member leads on `day`."""
    out: dict[int, str] = {}
    for gid, role in s.execute(select(MemberGroup.group_id, MemberGroup.role).where(
            MemberGroup.member_id == member_id, MemberGroup.role.in_(COACH_ROLES), group_current(day))).all():
        if out.get(gid) != "coach":
            out[gid] = role
    return out


def leaders(s: Session, day: str) -> dict[int, dict[int, str]]:
    """Member id -> their led groups (as `led_groups`), for every member who leads a group on `day`."""
    out: dict[int, dict[int, str]] = {}
    for mid, gid, role in s.execute(select(MemberGroup.member_id, MemberGroup.group_id, MemberGroup.role).where(
            MemberGroup.role.in_(COACH_ROLES), group_current(day))).all():
        mine = out.setdefault(mid, {})
        if mine.get(gid) != "coach":
            mine[gid] = role
    return out


def _website(s: Session, member_id: int) -> bool:
    from .homepage.coach import website_scope

    return website_scope(s, member_id) is not None


# --- PIN -------------------------------------------------------------------------------------------------------------

def hash_pin(pin: str) -> str:
    salt = secrets.token_hex(16)
    return f"{salt}${hashlib.sha256((salt + pin).encode()).hexdigest()}"


def pin_ok(stored: str, pin: str) -> bool:
    salt, _, digest = stored.partition("$")
    return hmac.compare_digest(hashlib.sha256((salt + pin).encode()).hexdigest(), digest)


def _check_pin(link: PersonalLink, pin: str) -> None:
    if not link.pin_hash:
        return
    key = f"coach-pin:{link.id}"
    wait = PIN_THROTTLE.blocked(key, PIN_LIMIT)
    if wait:
        raise CommandError("too_many_attempts", 429, (wait + 59) // 60, retry_after=wait)
    if not pin:
        raise CommandError("coach_pin_required", 401)
    if not pin_ok(link.pin_hash, pin):
        PIN_THROTTLE.attempt({key: PIN_LIMIT})
        raise CommandError("coach_pin_wrong", 401)


# --- resolving a link ------------------------------------------------------------------------------------------------

@dataclass
class Coach:
    link: PersonalLink
    member: Member
    groups: dict[int, str]  # led today (only with the attendance module on): group id -> coach | helper
    website: bool  # may write for the website (module on, departments chosen and still held)


def _modules_on(ctx: Context) -> dict[str, bool]:
    on = modules.enabled(ctx.session)
    if not (on.get("attendance") or on.get("homepage")):
        raise CommandError("module_off", 409, "attendance")
    return on


def resolve(ctx: Context, token: str, pin: str) -> Coach:
    """The coach behind a link, or 404 `link_invalid` (unknown, blocked, expired; member gone; no role any more);
    401 when the PIN is missing or wrong; 429 after too many wrong guesses."""
    s = ctx.session
    on = _modules_on(ctx)
    link = links.resolve(s, KIND, token, ctx.client_ip)
    day = today().isoformat()
    member = s.scalar(select(Member).where(Member.id == link.member_id, member_current(day))) \
        if link.member_id else None
    if member is None:
        raise CommandError("link_invalid", 404)
    _check_pin(link, pin)
    groups = led_groups(s, member.id, day) if on.get("attendance") else {}
    website = bool(on.get("homepage")) and _website(s, member.id)
    if not groups and not website:
        raise CommandError("link_invalid", 404)
    ctx.actor = links.actor(link)
    return Coach(link, member, groups, website)


# --- the coach's start ----------------------------------------------------------------------------------------------

class GroupRef(Out):
    id: int
    name: str
    role: str  # coach | helper


class CoachStart(Out):
    first_name: str
    expires_at: str | None
    today: str  # the club's today (ISO)
    attendance: bool  # the attendance part (groups led today)
    messages: bool  # sending to the own groups (module "messages" on too)
    website: bool  # the website part
    groups: list[GroupRef]
    back_days: int  # attendance may be entered for today and this many days back
    own_sessions: bool  # the coach may add sessions that are not in the plan


def group_refs(s: Session, groups: dict[int, str]) -> list[GroupRef]:
    if not groups:
        return []
    rows = s.scalars(select(SportGroup).where(SportGroup.id.in_(list(groups))).order_by(SportGroup.sort,
                                                                                         SportGroup.name))
    return [GroupRef(id=g.id, name=g.name, role=groups[g.id]) for g in rows]


@command("coach_start", "A coach's link: who it is for and which parts it opens (attendance of the groups led today, "
         "messages, the website).", input=CoachIn, output=CoachStart, method="POST", path="/public/coach/start",
         access="link", tag=TAG, write=False, audit=True)
def coach_start(ctx: Context, p: CoachIn) -> CoachStart:
    from .attendance.settings import load as attendance_settings

    coach = resolve(ctx, p.token, p.pin)
    on = modules.enabled(ctx.session)
    cfg = attendance_settings(ctx.session)
    return CoachStart(first_name=coach.member.first_name, expires_at=coach.link.expires_at,
                      today=today().isoformat(), attendance=bool(coach.groups),
                      messages=bool(coach.groups) and bool(on.get("messages")), website=coach.website,
                      groups=group_refs(ctx.session, coach.groups),
                      back_days=cfg.back_days, own_sessions=cfg.coach_sessions)


# --- the board makes, renews and blocks links ------------------------------------------------------------------------

class LinkState(Out):
    id: int
    state: str  # active | blocked | expired
    created_at: str
    expires_at: str | None
    pin: bool


class CoachRow(Out):
    member_id: int
    name: str
    groups: list[GroupRef]  # led today
    website: bool  # has website departments (whether the module is on or not)
    candidate: bool  # may get a link now
    link: LinkState | None  # the newest link


class CoachRows(Out):
    items: list[CoachRow]


def _state(link: PersonalLink) -> str:
    if link.revoked_at is not None:
        return "blocked"
    return "active" if links.usable(link, KIND) else "expired"


def _rows(s: Session, on: dict[str, bool]) -> list[CoachRow]:
    from .homepage.models import HpCoach

    day = today().isoformat()
    lead = leaders(s, day)
    site = set(s.scalars(select(HpCoach.member_id)))
    newest: dict[int, PersonalLink] = {}
    for made in s.scalars(select(PersonalLink).where(PersonalLink.kind == KIND).order_by(PersonalLink.id)):
        if made.member_id is not None:
            newest[made.member_id] = made
    ids = set(lead) | site | set(newest)
    members = s.scalars(select(Member).where(Member.id.in_(ids), member_current(day))
                        .order_by(Member.last_name.collate("vh_fold"), Member.first_name.collate("vh_fold")))
    out = []
    for m in members:
        groups = lead.get(m.id, {})
        website = m.id in site and _website(s, m.id)
        link = newest.get(m.id)
        out.append(CoachRow(
            member_id=m.id, name=f"{m.first_name} {m.last_name}", groups=group_refs(s, groups), website=m.id in site,
            candidate=bool(groups and on.get("attendance")) or bool(website and on.get("homepage")),
            link=LinkState(id=link.id, state=_state(link), created_at=link.created_at, expires_at=link.expires_at,
                           pin=bool(link.pin_hash)) if link else None))
    return out


@command("coach_links", "Coaches and helpers of today (and members who write for the website) with the state of "
         "their personal coach link.", input=Empty, output=CoachRows, method="GET", path="/coaches", tag=TAG)
def coach_links(ctx: Context, _: Empty) -> CoachRows:
    return CoachRows(items=_rows(ctx.session, _modules_on(ctx)))


def _may_manage(ctx: Context, on: dict[str, bool]) -> None:
    """With the attendance module on a link opens names and contact details of whole groups: only who manages
    attendance (board, membership) makes, renews or blocks links then; the website's editors only without it."""
    if on.get("attendance") and ctx.rights is not None and not roles.allows(ctx.rights, "attendance"):
        raise CommandError("forbidden", 403)


class LinkIn(In):
    member_id: int
    days: int | None = Field(default=365, ge=1, le=5 * 365)  # None: no end
    pin: Pin | None = None


class LinkMade(Out):
    id: int
    member_id: int
    name: str
    path: str  # /coach#<token>: shown once
    expires_at: str | None
    pin: bool


@command("coach_link_create", "Make a coach's personal link (or a new one: the earlier link of the member stops "
         "working). Optional PIN of 4 to 8 digits, asked on every use.", input=LinkIn, output=LinkMade, method="POST",
         path="/coaches", tag=TAG)
def coach_link_create(ctx: Context, p: LinkIn) -> LinkMade:
    s = ctx.session
    on = _modules_on(ctx)
    _may_manage(ctx, on)
    row = next((r for r in _rows(s, on) if r.member_id == p.member_id), None)
    if row is None or not row.candidate:
        raise CommandError("coach_not_candidate", 400)
    links.revoke_open(s, KIND, [p.member_id])
    made = links.make(s, KIND, member_id=p.member_id, days=p.days, single_use=False)
    if p.pin:
        made.link.pin_hash = hash_pin(p.pin)
    return LinkMade(id=made.link.id, member_id=p.member_id, name=row.name, path=f"{PATH}#{made.token}",
                    expires_at=made.link.expires_at, pin=bool(p.pin))


class LinkId(In):
    id: int


def _link(s: Session, link_id: int) -> PersonalLink:
    link = s.get(PersonalLink, link_id)
    if link is None or link.kind != KIND:
        raise NotFound()
    return link


@command("coach_link_block", "Block a coach's link at once (make a new one to let the coach in again). Entered "
         "attendance and contributions stay.", input=LinkId, output=Ok, method="DELETE", path="/coaches/links/{id}",
         tag=TAG)
def coach_link_block(ctx: Context, p: LinkId) -> Ok:
    on = _modules_on(ctx)
    link = _link(ctx.session, p.id)
    _may_manage(ctx, on)
    links.revoke(link)
    return Ok()


class PinIn(In):
    id: int
    pin: Pin | None = None  # None: no PIN any more


@command("coach_link_pin", "Set, change or remove the PIN of a coach's link; the link itself stays.", input=PinIn,
         output=Ok, method="PUT", path="/coaches/links/{id}/pin", tag=TAG)
def coach_link_pin(ctx: Context, p: PinIn) -> Ok:
    on = _modules_on(ctx)
    link = _link(ctx.session, p.id)
    _may_manage(ctx, on)
    link.pin_hash = hash_pin(p.pin) if p.pin else ""
    PIN_THROTTLE.forgive(f"coach-pin:{link.id}")
    return Ok()
