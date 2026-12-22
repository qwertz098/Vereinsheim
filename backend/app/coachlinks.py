"""The coach's personal link (kind "coach", /coach#<token>): one link per member for everything a coach does without
an account (plan, "Anwesenheitslisten"; decisions 2026-12-21):

- the attendance lists, address book, messages and statistics of the groups they lead (module "attendance",
  `app/attendance/coach.py`),
- their contributions to the website (module "homepage", `app/homepage/coach.py`), for the departments the editors
  chose (`HpCoach`, kept per member),
- the competitions of the groups they lead: entries and results, and their groups' statistics (module
  "competitions", `app/competitions/coach.py`),
- the training plans of the groups they lead: planning, feedback after a session, the participants' link (module
  "training", `app/training/coach.py`),
- the shifts of tasks they lead, to confirm who helped (module "workhours", `app/workhours/link.py`),
- the halls: occupancy of the facilities and booking requests for the groups they lead (module "facilities",
  `app/facilities/coach.py`).

What a link covers is worked out again on every use: the groups where the member is coach or helper today
(`group_current`), and the website departments still held. A member who left the club, or holds none of these roles
any more, finds the link invalid; a role that comes back makes it work again (blocking is the board's tool).

An optional short PIN is asked on every request: a lost phone with the link in its history is not enough then. It
is stored salted with SHA-256 (a 4- to 8-digit PIN is found by trying in seconds whatever the hash, so the
protection is counting: 5 wrong PINs per link in 15 minutes, then it waits; `PIN_BLOCK` wrong PINs in a row in all,
and the link is locked until the board sets a new PIN or makes a new link). Each try is counted on the link's row
before the PIN is compared, in a short transaction of its own, so parallel guesses cannot all slip through before
the count; a right PIN clears it.

Only who manages attendance (board, membership role: right "attendance") makes, renews, locks and sets PINs, whether
the attendance module is on or not: a link made while it was off would open whole groups once it is switched on. The
website's editors choose the departments a member writes about (`homepage_coach_set`, `homepage_coach_remove`).

Archiving a member stops their coach link and drops their website departments (`archive.on_archive`).
"""

import hashlib
import hmac
import secrets
from dataclasses import dataclass, field
from typing import Annotated

from pydantic import Field, StringConstraints
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from . import archive, db, links, modules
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
PIN_BLOCK = 20  # wrong PINs in a row in all: the link is locked (a guesser gets 20 of 10,000 or more tries)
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


def check_pin(token: str, pin: str) -> None:
    """The PIN gate of a coach link (before anything else of the request reads the database: the count is written
    in a transaction of its own and must not wait for the request's). Unknown or unusable links and links without a
    PIN pass here; `resolve` answers for them."""
    if not pin:
        with db.session() as s:
            link = links.find(s, token)
            if usable_with_pin(link):
                assert link is not None  # noqa: S101 - usable_with_pin checked it
                if link.pin_failures >= PIN_BLOCK:
                    raise CommandError("coach_pin_locked", 423)
                raise CommandError("coach_pin_required", 401)
        return
    key = ""
    failed = locked = False
    with db.session(write=True) as s:
        link = links.find(s, token)
        if not usable_with_pin(link):
            return
        assert link is not None  # noqa: S101 - usable_with_pin checked it
        key = f"coach-pin:{link.id}"
        if link.pin_failures >= PIN_BLOCK:
            locked = True
        elif wait := PIN_THROTTLE.blocked(key, PIN_LIMIT):
            raise CommandError("too_many_attempts", 429, (wait + 59) // 60, retry_after=wait)
        else:
            link.pin_failures += 1  # counted before comparing; a right PIN takes it back below
            s.flush()
            if pin_ok(link.pin_hash, pin):
                link.pin_failures = 0
            else:
                failed = True
                locked = link.pin_failures >= PIN_BLOCK
    if locked:
        raise CommandError("coach_pin_locked", 423)
    if failed:
        PIN_THROTTLE.attempt({key: PIN_LIMIT})
        raise CommandError("coach_pin_wrong", 401)


def usable_with_pin(link: PersonalLink | None) -> bool:
    return link is not None and bool(link.pin_hash) and links.usable(link, KIND)


# --- resolving a link ------------------------------------------------------------------------------------------------

@dataclass
class Coach:
    link: PersonalLink
    member: Member
    groups: dict[int, str]  # led today (only with the attendance module on): group id -> coach | helper
    website: bool  # may write for the website (module on, departments chosen and still held)
    payments: bool = False  # the own coach payments (module "coachpay"; also for former coaches, see resolve)
    competition_groups: dict[int, str] = field(default_factory=dict)  # led today, with the module "competitions" on
    training_groups: dict[int, str] = field(default_factory=dict)  # led today, with the module "training" on
    workhours: bool = False  # leads shifts of tasks to confirm (module "workhours")
    # led today, with the module "facilities" on and coaches' requests allowed
    facility_groups: dict[int, str] = field(default_factory=dict)
    qualifications: bool = False  # the own qualifications (module "qualifications", read only)
    # led today, with the module "badges" on and coaches' entries allowed
    badge_groups: dict[int, str] = field(default_factory=dict)

    @property
    def opens(self) -> bool:
        return bool(self.groups or self.website or self.payments or self.competition_groups or self.training_groups
                    or self.workhours or self.facility_groups or self.qualifications or self.badge_groups)


def _modules_on(ctx: Context) -> dict[str, bool]:
    on = modules.enabled(ctx.session)
    if not (on.get("attendance") or on.get("homepage") or on.get("competitions") or on.get("training")
            or on.get("facilities") or on.get("badges")):
        raise CommandError("module_off", 409, "attendance")
    return on


def resolve(ctx: Context, token: str, pin: str) -> Coach:
    """The coach behind a link, or 404 `link_invalid` (unknown, blocked, expired; member gone; no role any more);
    401 when the PIN is missing or wrong; 429 after too many wrong guesses."""
    s = ctx.session
    # The PIN count has a short write transaction of its own (see check_pin). Commands have read by now (is the module
    # on?), and a writing command's session holds the write lock from its first statement: end that transaction, or
    # the count waits for this very request and fails with "database is locked". Nothing is written before this.
    s.commit()
    check_pin(token, pin)
    on = modules.enabled(ctx.session)
    if not (on.get("attendance") or on.get("homepage") or on.get("coachpay") or on.get("competitions")
            or on.get("training") or on.get("workhours") or on.get("facilities")
            or on.get("qualifications") or on.get("badges")):
        raise CommandError("module_off", 409, "attendance")
    link = links.resolve(s, KIND, token, ctx.client_ip)
    member = s.get(Member, link.member_id) if link.member_id else None
    if member is None or member.archived_on is not None:
        raise CommandError("link_invalid", 404)
    coach = opened(s, link, member, on)
    if not coach.opens:
        raise CommandError("link_invalid", 404)
    ctx.actor = links.actor(link)
    return coach


def opened(s: Session, link: PersonalLink, member: Member, on: dict[str, bool]) -> Coach:
    """What a member's link opens today; also asked by the guided change of coach (guides/steps.py)."""
    day = today().isoformat()
    current = s.scalar(select(Member.id).where(Member.id == member.id, member_current(day))) is not None
    led = led_groups(s, member.id, day) if current and (
        on.get("attendance") or on.get("competitions") or on.get("training") or on.get("facilities")
        or on.get("qualifications") or on.get("badges")) else {}
    groups = led if on.get("attendance") else {}
    competition_groups = led if on.get("competitions") else {}
    training_groups = led if on.get("training") else {}
    facility_groups = led if on.get("facilities") and _facility_requests(s) else {}
    badge_groups = led if on.get("badges") and _badge_entries(s) else {}
    website = current and bool(on.get("homepage")) and _website(s, member.id)
    # a former coach (no group any more, or no longer a member) keeps the own payments while there are sessions or
    # runs of this or last year (review of the coach payments): the link then opens that part only
    payments = bool(on.get("coachpay")) and (bool(groups) or _has_payments(s, member.id))
    workhours = current and bool(on.get("workhours")) and _leads_shifts(s, member.id)
    # the own qualifications: whoever leads a group today, or holds one (module "qualifications")
    quals = current and bool(on.get("qualifications")) and (bool(led) or _has_qualifications(s, member.id))
    return Coach(link, member, groups, website, payments, competition_groups, training_groups, workhours,
                 facility_groups, quals, badge_groups)


def _badge_entries(s: Session) -> bool:
    from .badges.core import load_settings

    return load_settings(s).coach_entries


def _leads_shifts(s: Session, member_id: int) -> bool:
    from .workhours.core import leads

    return bool(leads(s, member_id))


def _has_qualifications(s: Session, member_id: int) -> bool:
    from .qualifications.coach import has_own

    return has_own(s, member_id)


def _facility_requests(s: Session) -> bool:
    from .facilities.core import load_settings

    return load_settings(s).coach_requests


def _has_payments(s: Session, member_id: int) -> bool:
    from .coachpay.core import has_own_payments

    return has_own_payments(s, member_id, today().year - 1)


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
    messages: bool  # sending to the own groups (module "messages" on, and groups led as coach or helpers allowed)
    message_groups: list[int]  # the groups the coach may send to (as helper only where the club allows it)
    message_duty: bool  # the club lets coaches send club duty messages too
    website: bool  # the website part
    competitions: bool  # the competitions of the groups led today
    training: bool  # the training plans of the groups led today
    facilities: bool  # the halls: occupancy and booking requests for the groups led today
    groups: list[GroupRef]  # led today (attendance, competitions, training, facilities or the Sports Badge)
    back_days: int  # attendance may be entered for today and this many days back
    own_sessions: bool  # the coach may add sessions that are not in the plan
    payments: bool  # the own coach payments (module "coachpay", read only)
    workhours: bool  # shifts of tasks the coach leads, to confirm who helped (module "workhours")
    qualifications: bool  # the own qualifications and certificate due day (module "qualifications", read only)
    badges: bool  # the Sports Badge of the people in the groups led today (module "badges")


def _competition_entries(s: Session) -> bool:
    """The club takes competition entries through coach links (else the part stays hidden: review of competitions,
    finding 4)."""
    from .competitions.settings import load

    return load(s).coach_entries


def _training_access(s: Session) -> bool:
    """The club takes training plans and feedback through coach links (else the part stays hidden)."""
    from .training.settings import load

    return load(s).coach_access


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
    from .attendance.coach import message_groups
    from .attendance.settings import load as attendance_settings

    coach = resolve(ctx, p.token, p.pin)
    on = modules.enabled(ctx.session)
    cfg = attendance_settings(ctx.session)
    sendable = message_groups(ctx.session, coach) if on.get("messages") else []
    return CoachStart(first_name=coach.member.first_name, expires_at=coach.link.expires_at,
                      today=today().isoformat(), attendance=bool(coach.groups), messages=bool(sendable),
                      message_groups=sendable, message_duty=bool(sendable) and cfg.coach_duty, website=coach.website,
                      competitions=bool(coach.competition_groups) and _competition_entries(ctx.session),
                      training=bool(coach.training_groups) and _training_access(ctx.session),
                      facilities=bool(coach.facility_groups),
                      groups=group_refs(ctx.session, coach.groups or coach.competition_groups
                                        or coach.training_groups or coach.facility_groups or coach.badge_groups),
                      back_days=cfg.back_days, own_sessions=cfg.coach_sessions,
                      payments=coach.payments, workhours=coach.workhours,
                      qualifications=coach.qualifications, badges=bool(coach.badge_groups))


# --- the board makes, renews and blocks links ------------------------------------------------------------------------

class LinkState(Out):
    id: int
    state: str  # active | blocked | expired | locked (too many wrong PINs: set a new PIN or make a new link)
    created_at: str
    expires_at: str | None
    pin: bool
    pin_failures: int  # wrong PINs in a row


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
    if not links.usable(link, KIND):
        return "expired"
    return "locked" if link.pin_hash and link.pin_failures >= PIN_BLOCK else "active"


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
            candidate=bool(groups and (on.get("attendance") or on.get("competitions") or on.get("training")
                                       or on.get("facilities") or on.get("badges")))
            or bool(website and on.get("homepage")),
            link=LinkState(id=link.id, state=_state(link), created_at=link.created_at, expires_at=link.expires_at,
                           pin=bool(link.pin_hash), pin_failures=link.pin_failures) if link else None))
    return out


@command("coach_links", "Coaches and helpers of today (and members who write for the website) with the state of "
         "their personal coach link.", input=Empty, output=CoachRows, method="GET", path="/coaches", tag=TAG)
def coach_links(ctx: Context, _: Empty) -> CoachRows:
    return CoachRows(items=_rows(ctx.session, _modules_on(ctx)))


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


# Making, renewing, locking and PINs need "attendance" (board, membership role) in any case: a link opens whole groups
# once the attendance module is on, also one made while it was off (review of the attendance lists, finding 3).
@command("coach_link_create", "Make a coach's personal link (or a new one: the earlier link of the member stops "
         "working). Optional PIN of 4 to 8 digits, asked on every use. Needs the right to manage attendance.",
         input=LinkIn, output=LinkMade, method="POST", path="/coaches", tag=TAG, right="attendance")
def coach_link_create(ctx: Context, p: LinkIn) -> LinkMade:
    s = ctx.session
    on = _modules_on(ctx)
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
         tag=TAG, right="attendance")
def coach_link_block(ctx: Context, p: LinkId) -> Ok:
    _modules_on(ctx)
    link = _link(ctx.session, p.id)
    links.revoke(link)
    return Ok()


class PinIn(In):
    id: int
    pin: Pin | None = None  # None: no PIN any more


@command("coach_link_pin", "Set, change or remove the PIN of a coach's link; the link itself stays and a link locked "
         "by wrong PINs opens again.", input=PinIn, output=Ok, method="PUT", path="/coaches/links/{id}/pin", tag=TAG,
         right="attendance")
def coach_link_pin(ctx: Context, p: PinIn) -> Ok:
    _modules_on(ctx)
    link = _link(ctx.session, p.id)
    link.pin_hash = hash_pin(p.pin) if p.pin else ""
    link.pin_failures = 0
    PIN_THROTTLE.forgive(f"coach-pin:{link.id}")
    return Ok()


@archive.on_archive
def _archived(s: Session, member_id: int) -> None:
    """An archived member's coach link stops, and the website forgets the departments they wrote about."""
    from .homepage.models import HpCoach

    links.revoke_open(s, KIND, [member_id])
    s.execute(delete(HpCoach).where(HpCoach.member_id == member_id))
