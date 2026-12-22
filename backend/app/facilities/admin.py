"""Halls in the administration (right "facilities": board and the role "facilities"): facilities with their parts,
opening hours and closures, school holidays, settings, which facility a group trains in, the occupancy of a week
or month, bookings with conflict checks, coaches' requests to decide, and what waits (requests, items overdue, keys
of members who leave)."""

import hashlib
import json
import secrets
from datetime import date
from typing import Annotated, Literal

from pydantic import Field, StringConstraints, model_validator
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from .. import settings as club_settings
from ..commands import CommandError, Context, NotFound, command
from ..config import settings
from ..dates import today
from ..db import fold
from ..i18n import message
from ..members import member_current
from ..models import Department, Member, SportGroup, utcnow
from ..schemas import ById, Empty, In, Line, Ok, Out
from . import core, rules
from .models import FacBooking, FacBookingSkip, FacClosure, FacFacility, FacKeyIssue, FacLending, FacScheduleLink

TAG = "facilities"
Text = Annotated[str, StringConstraints(max_length=2000)]
Name = Annotated[str, StringConstraints(min_length=1, max_length=120)]
BookingKind = Literal["match", "event", "rental", "training", "other"]
Repeat = Literal["none", "weekly", "biweekly"]


def member_names(s: Session, ids: set[int]) -> dict[int, str]:
    ids = {i for i in ids if i}
    if not ids:
        return {}
    return {i: f"{a} {b}" for i, a, b in s.execute(select(Member.id, Member.first_name, Member.last_name)
                                                   .where(Member.id.in_(ids)))}


# --- facilities ------------------------------------------------------------------------------------------------------

class FacilityOut(Out):
    id: int
    parent_id: int | None
    name: str
    full_name: str
    kind: str
    owner: str
    capacity: int | None
    address: str
    covers: list[int]
    hours: dict[str, list[list[str]]]
    holiday_closed: bool
    public: bool
    note: str
    sort: int
    active: bool
    feed: bool  # a calendar link exists


class Facilities(Out):
    items: list[FacilityOut]


def facility_out(f: FacFacility, rows: dict[int, FacFacility]) -> FacilityOut:
    return FacilityOut(id=f.id, parent_id=f.parent_id, name=f.name, full_name=core.full_name(f.id, rows), kind=f.kind,
                       owner=f.owner, capacity=f.capacity, address=f.address, covers=json.loads(f.covers or "[]"),
                       hours=json.loads(f.hours or "{}"), holiday_closed=f.holiday_closed, public=f.public,
                       note=f.note, sort=f.sort, active=f.active, feed=f.feed_hash is not None)


def ordered(rows: dict[int, FacFacility]) -> list[FacFacility]:
    """Main facilities in their order, each followed by its parts."""
    out: list[FacFacility] = []
    for f in rows.values():
        if f.parent_id is None or f.parent_id not in rows:
            out.append(f)
            out.extend(p for p in rows.values() if p.parent_id == f.id)
    return out


@command("facility_list", "Facilities (halls, pitches, rooms, lanes) with their parts, opening hours and settings for "
         "the website.", input=Empty, output=Facilities, method="GET", path="/facilities", tag=TAG)
def facility_list(ctx: Context, _: Empty) -> Facilities:
    s = core.require(ctx)
    rows = core.facilities(s)
    return Facilities(items=[facility_out(f, rows) for f in ordered(rows)])


class FacilityIn(In):
    id: int | None = None
    parent_id: int | None = None
    name: Name
    kind: Literal["hall", "pitch", "room", "lane", "part", "other"] = "hall"
    owner: Literal["own", "municipal", "other"] = "own"
    capacity: int | None = Field(default=None, ge=0, le=1_000_000)
    address: Annotated[str, StringConstraints(max_length=300)] = ""
    covers: list[int] = Field(default_factory=list, max_length=50)
    hours: dict[str, list[tuple[core.Clock, core.Clock]]] = Field(default_factory=dict)
    holiday_closed: bool = False
    public: bool = False
    note: Text = ""
    sort: int = Field(default=0, ge=-10000, le=10000)
    active: bool = True


@command("facility_save", "Add a facility or a part of one (a third of a hall: parent), or change one. A part that "
         "spans other parts of the same facility lists them in covers. Opening hours per weekday (0 Monday) as "
         "[open, close] windows; none: always open (parts follow their facility).", input=FacilityIn,
         output=FacilityOut, method="POST", path="/facilities", tag=TAG)
def facility_save(ctx: Context, p: FacilityIn) -> FacilityOut:
    s = core.require(ctx)
    rows = core.facilities(s)
    hours = {k: [list(w) for w in v] for k, v in p.hours.items()}
    if not rules.valid_hours(hours):
        raise CommandError("fac_bad_hours", 400)
    if p.parent_id is not None:
        parent = rows.get(p.parent_id)
        if parent is None:
            raise CommandError("fac_unknown_facility", 400)
        if parent.parent_id is not None or p.parent_id == p.id:
            raise CommandError("fac_parts_one_level", 400)  # parts of parts would make the overlap hard to see
        if p.id is not None and any(f.parent_id == p.id for f in rows.values()):
            raise CommandError("fac_parts_one_level", 400)
    covers = sorted(set(p.covers))
    if covers:
        if p.parent_id is None or any(c == p.id or c not in rows or rows[c].parent_id != p.parent_id
                                      or json.loads(rows[c].covers or "[]") for c in covers):
            raise CommandError("fac_bad_covers", 400)
    if p.id is None:
        f = FacFacility(name=p.name)
        s.add(f)
    else:
        found = rows.get(p.id)
        if found is None:
            raise NotFound()
        f = found
        if covers and any(f.id in json.loads(o.covers or "[]") for o in rows.values()):
            raise CommandError("fac_bad_covers", 400)  # a part others span cannot span parts itself
        if f.parent_id != p.parent_id and any(f.id in json.loads(o.covers or "[]") for o in rows.values()):
            raise CommandError("fac_bad_covers", 400)  # nor leave the facility whose part spans it
    f.parent_id, f.name, f.kind, f.owner, f.capacity = p.parent_id, p.name, p.kind, p.owner, p.capacity
    f.address, f.covers, f.hours = p.address, json.dumps(covers), json.dumps(hours, sort_keys=True)
    f.holiday_closed, f.public, f.note, f.sort, f.active = p.holiday_closed, p.public, p.note, p.sort, p.active
    s.flush()
    rows[f.id] = f
    return facility_out(f, rows)


@command("facility_delete", "Delete a facility that has no parts and no bookings (else switch it off: active false). "
         "Trainings linked to it keep their place text; items and keys keep their data without it.", input=ById,
         output=Ok, method="DELETE", path="/facilities/{id}", tag=TAG)
def facility_delete(ctx: Context, p: ById) -> Ok:
    s = core.require(ctx)
    f = core.facility_or_404(s, p.id)
    parts = s.scalar(select(func.count()).select_from(FacFacility).where(FacFacility.parent_id == f.id))
    used = s.scalar(select(func.count()).select_from(FacBooking).where(FacBooking.facility_id == f.id))
    if parts or used:
        raise CommandError("fac_in_use", 409)
    for o in s.scalars(select(FacFacility).where(FacFacility.parent_id == f.parent_id, FacFacility.id != f.id)):
        spans = json.loads(o.covers or "[]")
        if f.id in spans:
            o.covers = json.dumps([c for c in spans if c != f.id])
    s.delete(f)
    return Ok()


class FeedOut(Out):
    path: str  # shown once: /api/v1/public/facilities/feeds/<token>


@command("facility_feed_link", "Make the calendar link of a facility (iCalendar with titles of bookings and groups, "
         "for phones and calendar programs); an earlier link stops working. Shown once.", input=ById,
         output=FeedOut, method="POST", path="/facilities/{id}/feed", tag=TAG)
def facility_feed_link(ctx: Context, p: ById) -> FeedOut:
    s = core.require(ctx)
    if settings().local:  # the desktop app: no calendar program outside could reach it (links.make does the same)
        raise CommandError("needs_server", 409)
    f = core.facility_or_404(s, p.id)
    token = secrets.token_urlsafe(32)
    f.feed_hash = hashlib.sha256(token.encode()).hexdigest()
    return FeedOut(path=f"/api/v1/public/facilities/feeds/{token}")


@command("facility_feed_stop", "Stop the calendar link of a facility.", input=ById, output=Ok, method="DELETE",
         path="/facilities/{id}/feed", tag=TAG)
def facility_feed_stop(ctx: Context, p: ById) -> Ok:
    s = core.require(ctx)
    core.facility_or_404(s, p.id).feed_hash = None
    return Ok()


# --- closures and school holidays ------------------------------------------------------------------------------------

class ClosureOut(Out):
    id: int
    facility_id: int | None
    kind: str
    state: str
    first_day: date
    last_day: date
    label: str


class Closures(Out):
    items: list[ClosureOut]
    state: str  # the club's state (settings)


class ClosureQuery(In):
    kind: Literal["closure", "holiday"] | None = None
    year: int | None = Field(default=None, ge=1900, le=2200)


@command("facility_closures", "Closures (a facility or all closed on some days) and the school holidays per federal "
         "state, an editable list.", input=ClosureQuery, output=Closures, method="GET", path="/facilities/closures",
         tag=TAG)
def facility_closures(ctx: Context, p: ClosureQuery) -> Closures:
    s = core.require(ctx)
    q = select(FacClosure).order_by(FacClosure.first_day, FacClosure.id)
    if p.kind:
        q = q.where(FacClosure.kind == p.kind)
    if p.year:
        q = q.where(FacClosure.first_day <= f"{p.year}-12-31", FacClosure.last_day >= f"{p.year}-01-01")
    return Closures(items=[ClosureOut(id=c.id, facility_id=c.facility_id, kind=c.kind, state=c.state,
                                      first_day=date.fromisoformat(c.first_day),
                                      last_day=date.fromisoformat(c.last_day), label=c.label)
                           for c in s.scalars(q)], state=core.load_settings(s).state)


class ClosureIn(In):
    id: int | None = None
    facility_id: int | None = None
    kind: Literal["closure", "holiday"] = "closure"
    state: Annotated[str, StringConstraints(max_length=20)] = ""
    first_day: date
    last_day: date
    label: Line = ""

    @model_validator(mode="after")
    def _days(self) -> "ClosureIn":
        if self.last_day < self.first_day:
            raise ValueError("last day before first day")
        return self


@command("facility_closure_save", "Add or change a closure (a facility, or all when none is given) or school holidays "
         "of a federal state (kind holiday; they close the facilities marked so while the club's state is that "
         "one).", input=ClosureIn, output=ClosureOut, method="POST", path="/facilities/closures", tag=TAG)
def facility_closure_save(ctx: Context, p: ClosureIn) -> ClosureOut:
    s = core.require(ctx)
    if p.facility_id is not None:
        core.facility_or_404(s, p.facility_id)
    if p.kind == "holiday" and not p.state:
        raise CommandError("fac_state_needed", 400)
    if p.id is None:
        c = FacClosure(first_day="", last_day="")
        s.add(c)
    else:
        found = s.get(FacClosure, p.id)
        if found is None:
            raise NotFound()
        c = found
    c.facility_id, c.kind, c.state = p.facility_id, p.kind, p.state.upper() if p.kind == "holiday" else ""
    c.first_day, c.last_day, c.label = p.first_day.isoformat(), p.last_day.isoformat(), p.label
    s.flush()
    return ClosureOut(id=c.id, facility_id=c.facility_id, kind=c.kind, state=c.state, first_day=p.first_day,
                      last_day=p.last_day, label=c.label)


@command("facility_closure_delete", "Remove a closure or school holidays.", input=ById, output=Ok, method="DELETE",
         path="/facilities/closures/{id}", tag=TAG)
def facility_closure_delete(ctx: Context, p: ById) -> Ok:
    s = core.require(ctx)
    c = s.get(FacClosure, p.id)
    if c is None:
        raise NotFound()
    s.delete(c)
    return Ok()


# --- settings --------------------------------------------------------------------------------------------------------

class SettingsOut(Out):
    state: str
    lending_days: int
    coach_requests: bool
    request_days: int
    key_deposit: int | None
    states: list[str]  # the German federal states (any other code may be typed)
    currency: str


def _settings_out(s: Session) -> SettingsOut:
    cfg = core.load_settings(s)
    return SettingsOut(**cfg.model_dump(), states=list(core.FEDERAL_STATES), currency=club_settings.currency(s))


@command("facility_settings", "Settings of the halls: the federal state of the school holidays, lending days, coaches' "
         "requests, the usual key deposit.", input=Empty, output=SettingsOut, method="GET",
         path="/facilities/settings", tag=TAG)
def facility_settings(ctx: Context, _: Empty) -> SettingsOut:
    return _settings_out(core.require(ctx))


class SettingsIn(In):
    state: Annotated[str, StringConstraints(max_length=20)] | None = None
    lending_days: int | None = Field(default=None, ge=1, le=366)
    coach_requests: bool | None = None
    request_days: int | None = Field(default=None, ge=1, le=730)
    key_deposit: int | None = Field(default=None, ge=0)  # core.check_amount
    clear_deposit: bool = False


@command("facility_settings_update", "Change the settings of the halls (fields left out stay).", input=SettingsIn,
         output=SettingsOut, method="PATCH", path="/facilities/settings", tag=TAG)
def facility_settings_update(ctx: Context, p: SettingsIn) -> SettingsOut:
    s = core.require(ctx)
    current = core.load_settings(s)
    core.check_amount(p.key_deposit, current.key_deposit)
    update = p.model_dump(exclude_none=True, exclude={"clear_deposit"})
    if "state" in update:
        update["state"] = update["state"].upper()
    if p.clear_deposit:
        update["key_deposit"] = None
    club_settings.store(s, core.KEY, current.model_copy(update=update))
    return _settings_out(s)


# --- trainings: which facility a schedule uses -----------------------------------------------------------------------

class ScheduleRow(Out):
    schedule_id: int
    group_id: int
    group_name: str
    weekday: int
    start_time: str
    end_time: str
    place: str
    facility_id: int | None  # linked
    matched_id: int | None  # found by the place text (used while there is no link)


class ScheduleRows(Out):
    items: list[ScheduleRow]
    attendance: bool  # the attendance module is on (else there are no trainings to show)


@command("facility_schedules", "The groups' weekly trainings (attendance plan) with their facility: linked, or found "
         "by the place text.", input=Empty, output=ScheduleRows, method="GET", path="/facilities/schedules", tag=TAG)
def facility_schedules(ctx: Context, _: Empty) -> ScheduleRows:
    s = core.require(ctx)
    from .. import modules
    from ..attendance.models import AttSchedule

    on = bool(modules.enabled(s).get("attendance"))
    rows = core.facilities(s)
    match = core.place_matcher(rows)
    links = dict(s.execute(select(FacScheduleLink.schedule_id, FacScheduleLink.facility_id)).all())
    groups = core.group_names(s)
    day = today().isoformat()
    items = [ScheduleRow(schedule_id=r.id, group_id=r.group_id, group_name=groups.get(r.group_id, ""),
                         weekday=r.weekday, start_time=r.start_time, end_time=r.end_time, place=r.place,
                         facility_id=links.get(r.id), matched_id=match.get(fold(r.place).strip()) if r.place else None)
             for r in s.scalars(select(AttSchedule).where(or_(AttSchedule.valid_until.is_(None),
                                                              AttSchedule.valid_until >= day))
                                .order_by(AttSchedule.weekday, AttSchedule.start_time, AttSchedule.group_id))]
    return ScheduleRows(items=items, attendance=on)


class LinkIn(In):
    id: int  # the schedule
    facility_id: int | None = None  # None: no link (the place text counts again)


@command("facility_schedule_link", "Link a group's weekly training to a facility (its place text stays for the "
         "attendance lists), or remove the link.", input=LinkIn, output=Ok, method="PUT",
         path="/facilities/schedules/{id}", tag=TAG)
def facility_schedule_link(ctx: Context, p: LinkIn) -> Ok:
    s = core.require(ctx)
    from ..attendance.models import AttSchedule

    if s.get(AttSchedule, p.id) is None:
        raise NotFound()
    row = s.get(FacScheduleLink, p.id)
    if p.facility_id is None:
        if row is not None:
            s.delete(row)
        return Ok()
    core.facility_or_404(s, p.facility_id)
    if row is None:
        s.add(FacScheduleLink(schedule_id=p.id, facility_id=p.facility_id))
    else:
        row.facility_id = p.facility_id
    return Ok()


class Counted(Out):
    linked: int
    unmatched: int  # trainings with a place text that names no facility


@command("facility_schedules_match", "Link every training without a link whose place text names a facility (once, "
         "when the module is new); the others are counted.", input=Empty, output=Counted, method="POST",
         path="/facilities/schedules/match", tag=TAG)
def facility_schedules_match(ctx: Context, _: Empty) -> Counted:
    s = core.require(ctx)
    from ..attendance.models import AttSchedule

    match = core.place_matcher(core.facilities(s))
    links = set(s.scalars(select(FacScheduleLink.schedule_id)))
    linked = unmatched = 0
    for r in s.scalars(select(AttSchedule)):
        if r.id in links or not r.place:
            continue
        fid = match.get(fold(r.place).strip())
        if fid is None:
            unmatched += 1
            continue
        s.add(FacScheduleLink(schedule_id=r.id, facility_id=fid))
        linked += 1
    return Counted(linked=linked, unmatched=unmatched)


# --- occupancy -------------------------------------------------------------------------------------------------------

class OccupancyQuery(In):
    facility_id: int | None = None  # None: every facility
    first: date
    last: date


class Occupancy(Out):
    first: str
    last: str
    facilities: list[FacilityOut]  # the facility asked for and those sharing a part with it
    slots: list[core.SlotOut]


def check_span(first: date, last: date) -> None:
    if last < first or (last - first).days > core.MAX_VIEW_DAYS:
        raise CommandError("fac_bad_span", 400, core.MAX_VIEW_DAYS)


@command("facility_occupancy", "Who uses a facility (and the parts or halls overlapping it) from first to last (at "
         "most 62 days): trainings of the groups, bookings, requests and closures, with conflicts.",
         input=OccupancyQuery, output=Occupancy, method="GET", path="/facilities/occupancy", tag=TAG)
def facility_occupancy(ctx: Context, p: OccupancyQuery) -> Occupancy:
    s = core.require(ctx)
    check_span(p.first, p.last)
    if p.facility_id is not None:
        core.facility_or_404(s, p.facility_id)
    rows, slots = core.occupancy(s, [p.facility_id] if p.facility_id else None, p.first, p.last,
                                 holiday_label=message("fac_school_holidays", ctx.lang))
    shown = {x.facility_id for x in slots} | ({p.facility_id} if p.facility_id else set(rows))
    if p.facility_id:
        shown |= set(rules.related(p.facility_id, core.nodes_of(rows)))
    return Occupancy(first=p.first.isoformat(), last=p.last.isoformat(),
                     facilities=[facility_out(f, rows) for f in ordered(rows) if f.id in shown], slots=slots)


# --- bookings --------------------------------------------------------------------------------------------------------

class BookingOut(Out):
    id: int
    facility_id: int
    facility_name: str
    title: str
    kind: str
    group_id: int | None
    group_name: str
    renter: str
    contact: str
    first_day: date
    last_day: date
    start_time: str
    end_time: str
    repeat: str
    skip_closed: bool
    status: str
    requested_by: str  # the coach's name for a request through the link ("" otherwise)
    decided_at: str | None
    reason: str
    note: str
    skipped: list[date]


class Bookings(Out):
    items: list[BookingOut]


def booking_out(s: Session, b: FacBooking, rows: dict[int, FacFacility] | None = None,
                names: dict[int, str] | None = None, left_out: dict[int, set[date]] | None = None) -> BookingOut:
    rows = rows if rows is not None else core.facilities(s)
    names = names if names is not None else member_names(s, {b.member_id or 0})
    group = s.get(SportGroup, b.group_id) if b.group_id else None
    skipped = sorted((left_out if left_out is not None else core.skips(s, [b.id])).get(b.id, set()))
    return BookingOut(id=b.id, facility_id=b.facility_id, facility_name=core.full_name(b.facility_id, rows),
                      title=b.title, kind=b.kind, group_id=b.group_id, group_name=group.name if group else "",
                      renter=b.renter, contact=b.contact, first_day=date.fromisoformat(b.first_day),
                      last_day=date.fromisoformat(b.last_day), start_time=b.start_time, end_time=b.end_time,
                      repeat=b.repeat, skip_closed=b.skip_closed, status=b.status,
                      requested_by=names.get(b.member_id or 0, ""), decided_at=b.decided_at, reason=b.reason,
                      note=b.note, skipped=skipped)


class BookingQuery(In):
    status: Literal["requested", "approved", "declined", "cancelled"] | None = None
    facility_id: int | None = None
    past: bool = False  # also bookings that ended before today


@command("facility_bookings", "Bookings and requests (those still to come unless past is set), the next first.",
         input=BookingQuery, output=Bookings, method="GET", path="/facilities/bookings", tag=TAG)
def facility_bookings(ctx: Context, p: BookingQuery) -> Bookings:
    s = core.require(ctx)
    q = select(FacBooking).order_by(FacBooking.first_day, FacBooking.start_time, FacBooking.id)
    if p.status:
        q = q.where(FacBooking.status == p.status)
    if p.facility_id is not None:
        q = q.where(FacBooking.facility_id == p.facility_id)
    if not p.past:
        q = q.where(FacBooking.last_day >= today().isoformat())
    found = list(s.scalars(q.limit(1000)))
    rows = core.facilities(s)
    names = member_names(s, {b.member_id or 0 for b in found})
    left_out = core.skips(s, [b.id for b in found])
    return Bookings(items=[booking_out(s, b, rows, names, left_out) for b in found])


class BookingIn(In):
    id: int | None = None
    facility_id: int
    title: Name
    kind: BookingKind = "event"
    group_id: int | None = None
    renter: Line = ""
    contact: Annotated[str, StringConstraints(max_length=300)] = ""
    first_day: date
    last_day: date | None = None  # None: the first day (a single booking) – a recurring one needs it
    start_time: core.Time
    end_time: core.Time
    repeat: Repeat = "none"
    skip_closed: bool = True
    note: Text = ""
    allow_conflicts: bool = False  # save although something is in the way (a shared use agreed on)


class CheckOut(Out):
    days: int  # how many days it takes place
    first: str | None
    last: str | None
    conflicts: list[core.ConflictOut]


def candidate(s: Session, p: BookingIn, skipped: set[date] | None = None) -> core.Candidate:
    last = p.last_day or p.first_day
    core.span_ok(p.first_day, last, p.repeat)
    if p.repeat != "none" and p.last_day is None:
        raise CommandError("fac_repeat_needs_end", 400)
    if p.start_time >= p.end_time:
        raise CommandError("fac_bad_times", 400)
    f = core.facility_or_404(s, p.facility_id)
    stored = s.get(FacBooking, p.id) if p.id is not None else None
    if not f.active and (stored is None or stored.facility_id != f.id):
        raise CommandError("fac_not_in_use", 400)  # what is booked there already can still be changed
    if p.group_id is not None and s.get(SportGroup, p.group_id) is None:
        raise CommandError("fac_unknown_group", 400)
    return core.Candidate(p.facility_id, p.first_day, last, p.start_time, p.end_time, p.repeat, p.skip_closed,
                          skipped or set())


def check_out(found: list[date], conflicts: list[core.ConflictOut]) -> CheckOut:
    return CheckOut(days=len(found), first=found[0].isoformat() if found else None,
                    last=found[-1].isoformat() if found else None, conflicts=conflicts)


@command("facility_booking_check", "Check a booking before saving it: on which days it takes place and what is in the "
         "way (closed days, opening hours, bookings and trainings on a shared part at the same time).",
         input=BookingIn, output=CheckOut, method="POST", path="/facilities/bookings/check", tag=TAG, write=False,
         audit=False)
def facility_booking_check(ctx: Context, p: BookingIn) -> CheckOut:
    s = core.require(ctx)
    skipped = core.skips(s, [p.id]).get(p.id, set()) if p.id else set()
    return check_out(*core.check(s, candidate(s, p, skipped), exclude=p.id))


def refuse_conflicts(found: list[date], conflicts: list[core.ConflictOut], allow: bool) -> None:
    if not found:
        raise CommandError("fac_no_days", 400)
    if conflicts and not allow:
        first = conflicts[0]
        raise CommandError("fac_conflict", 409, first.day, len(conflicts))


@command("facility_booking_save", "Book a facility (a match, an event, an external renter, an extra training), once "
         "or every (other) week until the last day; or change a booking. Refused when something is in the way, "
         "unless allow_conflicts.", input=BookingIn, output=BookingOut, method="POST", path="/facilities/bookings",
         tag=TAG)
def facility_booking_save(ctx: Context, p: BookingIn) -> BookingOut:
    s = core.require(ctx)
    skipped = core.skips(s, [p.id]).get(p.id, set()) if p.id else set()
    c = candidate(s, p, skipped)
    if p.id is not None:
        found_row = s.get(FacBooking, p.id)
        if found_row is None or found_row.status in ("declined", "cancelled"):
            raise NotFound()
        b = found_row
    else:
        b = FacBooking(facility_id=p.facility_id, title=p.title, first_day="", last_day="", start_time="",
                       end_time="", created_by=ctx.actor, status="approved")
    if b.status == "approved" or p.id is None:
        refuse_conflicts(*core.check(s, c, exclude=p.id), p.allow_conflicts)
    b.facility_id, b.title, b.kind, b.group_id = p.facility_id, p.title, p.kind, p.group_id
    b.renter, b.contact, b.note = p.renter, p.contact, p.note
    b.first_day, b.last_day = c.first.isoformat(), c.last.isoformat()
    b.start_time, b.end_time, b.repeat, b.skip_closed = p.start_time, p.end_time, p.repeat, p.skip_closed
    if p.id is None:
        s.add(b)
    s.flush()
    return booking_out(s, b)


def refuse_ended(b: FacBooking) -> None:
    if b.status not in ("requested", "approved"):
        raise CommandError("fac_booking_ended", 409)


@command("facility_booking_cancel", "Cancel a booking or a request (it stays in the list as cancelled).",
         input=ById, output=Ok, method="DELETE", path="/facilities/bookings/{id}", tag=TAG)
def facility_booking_cancel(ctx: Context, p: ById) -> Ok:
    s = core.require(ctx)
    b = s.get(FacBooking, p.id)
    if b is None:
        raise NotFound()
    refuse_ended(b)
    b.status = "cancelled"
    b.decided_by, b.decided_at = ctx.actor, utcnow()
    return Ok()


class SkipIn(In):
    id: int
    day: date
    undo: bool = False  # take the day back in


@command("facility_booking_skip", "Take one day out of a recurring booking (the hall is free then), or back in.",
         input=SkipIn, output=BookingOut, method="POST", path="/facilities/bookings/{id}/skip", tag=TAG)
def facility_booking_skip(ctx: Context, p: SkipIn) -> BookingOut:
    s = core.require(ctx)
    b = s.get(FacBooking, p.id)
    if b is None:
        raise NotFound()
    refuse_ended(b)  # a request may get a day taken out before it is approved
    day = p.day.isoformat()
    row = s.get(FacBookingSkip, (b.id, day))
    if p.undo:
        if row is not None:
            s.delete(row)
    elif row is None:
        if p.day not in rules.days(date.fromisoformat(b.first_day), date.fromisoformat(b.last_day), b.repeat):
            raise CommandError("fac_not_a_day", 400)
        s.add(FacBookingSkip(booking_id=b.id, day=day))
    s.flush()
    return booking_out(s, b)


class DecideIn(In):
    id: int
    approve: bool
    reason: Line = ""  # told to the coach when declined
    allow_conflicts: bool = False


@command("facility_booking_decide", "Approve or decline a coach's request (approving is refused when something is in "
         "the way, unless allow_conflicts).", input=DecideIn, output=BookingOut, method="POST",
         path="/facilities/bookings/{id}/decide", tag=TAG)
def facility_booking_decide(ctx: Context, p: DecideIn) -> BookingOut:
    s = core.require(ctx)
    b = s.get(FacBooking, p.id)
    if b is None:
        raise NotFound()
    if b.status != "requested":
        raise CommandError("fac_not_requested", 409)
    if p.approve:
        if not core.facility_or_404(s, b.facility_id).active:
            raise CommandError("fac_not_in_use", 400)
        c = core.Candidate(b.facility_id, date.fromisoformat(b.first_day), date.fromisoformat(b.last_day),
                           b.start_time, b.end_time, b.repeat, b.skip_closed, core.skips(s, [b.id]).get(b.id, set()))
        refuse_conflicts(*core.check(s, c, exclude=b.id), p.allow_conflicts)
    b.status = "approved" if p.approve else "declined"
    b.reason = "" if p.approve else p.reason
    b.decided_by, b.decided_at = ctx.actor, utcnow()
    s.flush()
    return booking_out(s, b)


# --- pickers and notices ---------------------------------------------------------------------------------------------

class Option(Out):
    id: int
    name: str


class Options(Out):
    groups: list[Option]
    departments: list[Option]
    categories: list[str]  # of the inventory, as used so far


@command("facility_options", "Groups, departments and the inventory's categories, for the pickers of the halls.",
         input=Empty, output=Options, method="GET", path="/facilities/options", tag=TAG)
def facility_options(ctx: Context, _: Empty) -> Options:
    s = core.require(ctx)
    from .models import FacItem

    groups = [Option(id=i, name=n) for i, n in s.execute(select(SportGroup.id, SportGroup.name)
                                                          .order_by(SportGroup.sort, SportGroup.name))]
    departments = [Option(id=i, name=n) for i, n in s.execute(select(Department.id, Department.name)
                                                               .order_by(Department.sort, Department.name))]
    categories = sorted({c for c in s.scalars(select(FacItem.category).distinct()) if c}, key=fold)
    return Options(groups=groups, departments=departments, categories=categories)


class MemberHit(Out):
    id: int
    member_no: str | None
    first_name: str
    last_name: str
    city: str
    status: str
    family: None = None


class MemberHits(Out):
    items: list[MemberHit]


class SearchIn(In):
    q: Annotated[str, StringConstraints(max_length=100)] = ""
    limit: int = Field(default=8, ge=1, le=20)


@command("facility_member_search", "Members of today (not archived) by name or number, to lend items or hand out keys "
         "(names only).", input=SearchIn, output=MemberHits, method="GET", path="/facilities/members", tag=TAG)
def facility_member_search(ctx: Context, p: SearchIn) -> MemberHits:
    s = core.require(ctx)
    words = [fold(w) for w in p.q.split() if w]
    if not words:
        return MemberHits(items=[])
    day = today().isoformat()
    q = select(Member).where(member_current(day), Member.archived_on.is_(None))
    for w in words:
        like = "%" + w.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
        q = q.where(or_(func.vh_fold(Member.first_name).like(like, escape="\\"),
                        func.vh_fold(Member.last_name).like(like, escape="\\"), Member.member_no == w))
    rows = s.scalars(q.order_by(Member.last_name.collate("vh_fold"), Member.first_name.collate("vh_fold"))
                     .limit(p.limit))
    return MemberHits(items=[MemberHit(id=m.id, member_no=m.member_no, first_name=m.first_name, last_name=m.last_name,
                                       city="", status="active") for m in rows])


class Notices(Out):
    requests: int  # coaches' requests to decide
    overdue: int  # lendings past their due day
    keys_to_collect: int  # keys held by members who have given notice or left


def keys_to_collect(s: Session) -> list[FacKeyIssue]:
    """Open key issues of members with a leaving day (given notice, left or archived)."""
    return list(s.scalars(select(FacKeyIssue).join(Member, Member.id == FacKeyIssue.member_id).where(
        FacKeyIssue.returned_on.is_(None), FacKeyIssue.lost_on.is_(None),
        or_(Member.left_on.is_not(None), Member.withdrawn_on.is_not(None), Member.archived_on.is_not(None)))
        .order_by(FacKeyIssue.issued_on)))


@command("facility_notices", "What waits in the halls: coaches' requests, items overdue, keys of members who leave.",
         input=Empty, output=Notices, method="GET", path="/facilities/notices", tag=TAG)
def facility_notices(ctx: Context, _: Empty) -> Notices:
    s = core.require(ctx)
    requests = s.scalar(select(func.count()).select_from(FacBooking).where(
        FacBooking.status == "requested", FacBooking.last_day >= today().isoformat())) or 0
    overdue = s.scalar(select(func.count()).select_from(FacLending).where(
        FacLending.returned_on.is_(None), FacLending.due_on < today().isoformat())) or 0
    return Notices(requests=requests, overdue=overdue, keys_to_collect=len(keys_to_collect(s)))
