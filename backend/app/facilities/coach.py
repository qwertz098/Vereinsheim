"""The halls in the coach's link (app/coachlinks.py): the occupancy of the club's facilities week by week (titles of
bookings and groups, never renters' contacts), and booking requests for the groups the coach leads today, which the
board or a facility manager approves or declines (`facility_booking_decide`). A coach sees and withdraws only their
own requests; they may ask from today up to the settings' days ahead, and have at most `OPEN_LIMIT` open at once.
The part is there while the module is on and the club takes requests (setting)."""

from datetime import date, timedelta
from typing import Literal

from pydantic import Field
from sqlalchemy import func, select

from .. import coachlinks, modules
from ..coachlinks import CoachIn
from ..commands import CommandError, Context, NotFound, command
from ..dates import today
from ..i18n import message
from ..models import utcnow
from ..schemas import Ok, Out
from . import core
from .admin import TAG, BookingOut, CheckOut, FacilityOut, Name, Repeat, Text, booking_out, check_out, facility_out
from .admin import ordered as ordered_facilities
from .models import FacBooking

OPEN_LIMIT = 20  # open requests per coach


def _coach(ctx: Context, p: CoachIn) -> coachlinks.Coach:
    modules.require(ctx, "facilities")
    coach = coachlinks.resolve(ctx, p.token, p.pin)
    if not coach.facility_groups:
        raise CommandError("module_off", 409, "facilities")
    return coach


class CoachHalls(Out):
    facilities: list[FacilityOut]
    requests: list[BookingOut]  # the coach's own, still to come
    request_days: int


@command("coach_facilities", "The club's facilities and the coach's own booking requests (still to come).",
         input=CoachIn, output=CoachHalls, method="POST", path="/public/coach/facilities", access="link", tag=TAG,
         write=False, audit=True)
def coach_facilities(ctx: Context, p: CoachIn) -> CoachHalls:
    coach = _coach(ctx, p)
    s = ctx.session
    rows = core.facilities(s)
    mine = list(s.scalars(select(FacBooking).where(FacBooking.member_id == coach.member.id,
                                                   FacBooking.last_day >= today().isoformat())
                          .order_by(FacBooking.first_day, FacBooking.start_time)))
    left_out = core.skips(s, [b.id for b in mine])
    outs = [booking_out(s, b, rows, left_out=left_out).model_copy(update={"contact": "", "renter": ""}) for b in mine]
    return CoachHalls(facilities=[facility_out(f, rows).model_copy(update={"note": "", "feed": False})
                                  for f in ordered_facilities(rows) if f.active],
                      requests=outs, request_days=core.load_settings(s).request_days)


class WeekIn(CoachIn):
    facility_id: int
    first: date
    days: int = Field(default=7, ge=1, le=31)


class CoachSlot(Out):
    key: str
    kind: str
    facility_id: int
    day: str
    end_day: str
    start_time: str
    end_time: str
    title: str
    status: str
    occupies: bool
    conflict: bool
    mine: bool  # the coach's own group or request


class CoachWeek(Out):
    first: str
    last: str
    slots: list[CoachSlot]


@command("coach_facility_week", "Who uses a facility (and the parts overlapping it) in a week: groups, bookings, "
         "closures.", input=WeekIn, output=CoachWeek, method="POST", path="/public/coach/facilities/week",
         access="link", tag=TAG, write=False, audit=True)
def coach_facility_week(ctx: Context, p: WeekIn) -> CoachWeek:
    coach = _coach(ctx, p)
    s = ctx.session
    f = core.facility_or_404(s, p.facility_id)
    if not f.active:
        raise NotFound()
    last = p.first + timedelta(days=p.days - 1)
    own = {b for b in s.scalars(select(FacBooking.id).where(FacBooking.member_id == coach.member.id))}
    _, slots = core.occupancy(s, [f.id], p.first, last, holiday_label=message("fac_school_holidays", ctx.lang))
    out = []
    for x in slots:
        if x.kind == "booking" and x.status == "requested" and x.booking_id not in own:
            continue  # others' requests are not the coach's business
        out.append(CoachSlot(key=x.key, kind=x.kind, facility_id=x.facility_id, day=x.day, end_day=x.end_day,
                             start_time=x.start_time, end_time=x.end_time, title=x.title, status=x.status,
                             occupies=x.occupies, conflict=x.conflict,
                             mine=(x.booking_id in own)
                             or (x.kind == "training" and x.group_id in coach.facility_groups)))
    return CoachWeek(first=p.first.isoformat(), last=last.isoformat(), slots=out)


class RequestIn(CoachIn):
    facility_id: int
    group_id: int
    title: Name
    kind: Literal["match", "event", "training", "other"] = "training"
    first_day: date
    last_day: date | None = None
    start_time: core.Time
    end_time: core.Time
    repeat: Repeat = "none"
    note: Text = ""


def _candidate(ctx: Context, coach: coachlinks.Coach, p: RequestIn) -> core.Candidate:
    s = ctx.session
    if p.group_id not in coach.facility_groups:
        raise CommandError("fac_not_own_group", 403)
    f = core.facility_or_404(s, p.facility_id)
    if not f.active:
        raise NotFound()
    days = core.load_settings(s).request_days
    last = p.last_day or p.first_day
    if p.first_day < today() or max(p.first_day, last) > today() + timedelta(days=days):
        raise CommandError("fac_request_window", 400, days)
    core.span_ok(p.first_day, last, p.repeat)
    if p.repeat != "none" and p.last_day is None:
        raise CommandError("fac_repeat_needs_end", 400)
    if p.start_time >= p.end_time:
        raise CommandError("fac_bad_times", 400)
    return core.Candidate(p.facility_id, p.first_day, last, p.start_time, p.end_time, p.repeat, True, set())


@command("coach_facility_check", "Check a booking request before sending it: its days and what is in the way.",
         input=RequestIn, output=CheckOut, method="POST", path="/public/coach/facilities/check", access="link",
         tag=TAG, write=False, audit=True)
def coach_facility_check(ctx: Context, p: RequestIn) -> CheckOut:
    coach = _coach(ctx, p)
    return check_out(*core.check(ctx.session, _candidate(ctx, coach, p)))


@command("coach_facility_request", "Ask for a facility for one of the own groups (a match, an extra training …); the "
         "board or a facility manager approves or declines it.", input=RequestIn, output=BookingOut, method="POST",
         path="/public/coach/facilities/requests", access="link", tag=TAG)
def coach_facility_request(ctx: Context, p: RequestIn) -> BookingOut:
    coach = _coach(ctx, p)
    s = ctx.session
    c = _candidate(ctx, coach, p)
    found, _ = core.check(s, c)
    if not found:
        raise CommandError("fac_no_days", 400)
    waiting = s.scalar(select(func.count()).select_from(FacBooking).where(
        FacBooking.member_id == coach.member.id, FacBooking.status == "requested",
        FacBooking.last_day >= today().isoformat())) or 0
    if waiting >= OPEN_LIMIT:
        raise CommandError("fac_too_many_requests", 429, OPEN_LIMIT)
    b = FacBooking(facility_id=p.facility_id, title=p.title, kind=p.kind, group_id=p.group_id,
                   first_day=c.first.isoformat(), last_day=c.last.isoformat(), start_time=p.start_time,
                   end_time=p.end_time, repeat=p.repeat, skip_closed=True, status="requested",
                   member_id=coach.member.id, requested_by=ctx.actor, note=p.note, created_by=ctx.actor)
    s.add(b)
    s.flush()
    return booking_out(s, b)


class WithdrawIn(CoachIn):
    id: int


@command("coach_facility_withdraw", "Withdraw an own request that is not decided yet.", input=WithdrawIn, output=Ok,
         method="POST", path="/public/coach/facilities/requests/withdraw", access="link", tag=TAG)
def coach_facility_withdraw(ctx: Context, p: WithdrawIn) -> Ok:
    coach = _coach(ctx, p)
    b = ctx.session.get(FacBooking, p.id)
    if b is None or b.member_id != coach.member.id:
        raise NotFound()
    if b.status != "requested":
        raise CommandError("fac_not_requested", 409)
    b.status = "cancelled"
    b.decided_by, b.decided_at = ctx.actor, utcnow()
    return Ok()
