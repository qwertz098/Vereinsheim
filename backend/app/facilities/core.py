"""What the parts of the module share: the settings and amounts, the facilities as a tree (`rules.Node`), closures,
and the occupancy of a span of days: the groups' trainings from the attendance lists, bookings and closures, with
conflicts.

Trainings come from the attendance plan (`attendance.core.sessions`: planned and recorded sessions, cancelled ones
and breaks included), only while the attendance module is on. Their facility is the schedule's link
(`fac_schedule_link`); without one, or for a session whose place was changed by hand, the place text is matched to
a facility's name (case and accents do not count, "Hall – Third A" or the part's own name when it is unique), so a
club that typed its places before switching the module on sees its plan at once.

A slot occupies its facility while it is held: a training not cancelled, an approved booking. Two occupying slots
conflict when their facilities share a part (`rules.overlap`) and their times overlap on the same day; a slot on a
closed day or outside the opening hours is in conflict too. Requests are shown with the conflicts they would make,
but take nothing until they are approved.
"""

import json
from collections import defaultdict
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Annotated, Literal

from pydantic import BaseModel, Field, StringConstraints
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import modules, money
from .. import settings as club_settings
from ..commands import CommandError, Context, NotFound
from ..dates import today
from ..db import fold
from ..models import SportGroup
from ..schemas import Out
from . import rules
from .models import FacBooking, FacBookingSkip, FacClosure, FacFacility, FacItem, FacKey, FacKeyIssue, FacScheduleLink

KEY = "facilities"
MAX_VIEW_DAYS = 62  # a month view with its edges
Time = Annotated[str, StringConstraints(pattern=r"^([01][0-9]|2[0-3]):[0-5][0-9]$")]
Clock = Annotated[str, StringConstraints(pattern=r"^(([01][0-9]|2[0-3]):[0-5][0-9]|24:00)$")]  # opening hours
FEDERAL_STATES = ("BW", "BY", "BE", "BB", "HB", "HH", "HE", "MV", "NI", "NW", "RP", "SL", "SN", "ST", "SH", "TH")


class FacilitySettings(BaseModel):
    state: str = ""  # the federal state whose school holidays close facilities marked so ("" none)
    lending_days: int = 14  # a lending is due back after this many days unless another day is given
    coach_requests: bool = True  # coaches may ask for bookings through their link
    request_days: int = 180  # how far ahead a coach may ask
    key_deposit: int | None = None  # the usual deposit a new key's form starts with (information only)


def load_settings(s: Session) -> FacilitySettings:
    return club_settings.load(s, KEY, FacilitySettings)


def require(ctx: Context) -> Session:
    modules.require(ctx, "facilities")
    return ctx.session


# --- amounts (values of items, key deposits: information only) --------------------------------------------------------

MAX_AMOUNT = 10**9  # minor units


def check_amount(new: int | None, stored: int | None = None) -> None:
    """Refuse an amount above the limit, unless it is the one stored: a currency change may have raised it."""
    if new is not None and new > MAX_AMOUNT and new != stored:
        raise CommandError("fac_amount_too_high", 400)


@club_settings.on_currency_change
def currency_changing(s: Session, old: str, new: str) -> None:
    """Values of items and key deposits are informational (nothing is booked): they keep their value in the new
    currency's minor unit, like the competitions' entry fees."""
    if money.minor_units(old) == money.minor_units(new):
        return
    cfg = load_settings(s)
    if cfg.key_deposit is not None:
        club_settings.store(s, KEY, cfg.model_copy(update={"key_deposit": money.convert(cfg.key_deposit, old, new)}))
    for item in s.scalars(select(FacItem).where(FacItem.value.is_not(None))):
        item.value = money.convert(item.value or 0, old, new)
    for key in s.scalars(select(FacKey).where(FacKey.deposit.is_not(None))):
        key.deposit = money.convert(key.deposit or 0, old, new)
    for issue in s.scalars(select(FacKeyIssue).where(FacKeyIssue.deposit.is_not(None))):
        issue.deposit = money.convert(issue.deposit or 0, old, new)


def check_not_future(day: date) -> None:
    """Lending, returning and losing are noted once they happened: never on a day after today."""
    if day > today():
        raise CommandError("fac_future_day", 400)


# --- the tree --------------------------------------------------------------------------------------------------------

def node(f: FacFacility) -> rules.Node:
    return rules.Node(f.id, f.parent_id, tuple(json.loads(f.covers or "[]")), json.loads(f.hours or "{}"),
                      f.holiday_closed)


def facilities(s: Session) -> dict[int, FacFacility]:
    return {f.id: f for f in s.scalars(select(FacFacility).order_by(FacFacility.sort, FacFacility.name,
                                                                     FacFacility.id))}


def nodes_of(rows: dict[int, FacFacility]) -> dict[int, rules.Node]:
    return {i: node(f) for i, f in rows.items()}


def full_name(fid: int, rows: dict[int, FacFacility]) -> str:
    f = rows.get(fid)
    if f is None:
        return ""
    if f.parent_id is not None and f.parent_id in rows:
        return f"{full_name(f.parent_id, rows)} – {f.name}"
    return f.name


def facility_or_404(s: Session, fid: int) -> FacFacility:
    f = s.get(FacFacility, fid)
    if f is None:
        raise NotFound()
    return f


def group_names(s: Session) -> dict[int, str]:
    return dict(s.execute(select(SportGroup.id, SportGroup.name)).all())


# --- closures --------------------------------------------------------------------------------------------------------

@dataclass(frozen=True)
class Closed:
    first: date
    last: date
    label: str
    closure_id: int
    holiday: bool
    facility_id: int | None  # the facility closed; None: all of them


def closures(s: Session, rows: dict[int, FacFacility], first: date, last: date) -> dict[int, list[Closed]]:
    """Facility id -> the closures touching it in [first, last]: its own and its parts' and parents' (a part closed
    closes the whole hall's bookings too), the ones for all facilities, and the school holidays of the club's state
    for facilities whose main facility is marked `holiday_closed`."""
    state = load_settings(s).state
    nodes = nodes_of(rows)
    feet = rules.footprints(nodes)
    found = list(s.scalars(select(FacClosure).where(FacClosure.first_day <= last.isoformat(),
                                                    FacClosure.last_day >= first.isoformat())))
    out: dict[int, list[Closed]] = {fid: [] for fid in rows}
    for c in found:
        item = Closed(date.fromisoformat(c.first_day), date.fromisoformat(c.last_day), c.label, c.id,
                      c.kind == "holiday", c.facility_id)
        for fid in rows:
            hit = c.facility_id is None or bool(feet[c.facility_id] & feet[fid])
            if c.kind == "holiday":
                hit = hit and bool(state) and c.state == state and nodes[rules.root(fid, nodes)].holiday_closed
            if hit:
                out[fid].append(item)
    return out


def closed_on(day: date, closed: list[Closed]) -> Closed | None:
    return next((c for c in closed if c.first <= day <= c.last), None)


# --- slots -----------------------------------------------------------------------------------------------------------

Kind = Literal["training", "booking", "closure"]


class SlotOut(Out):
    key: str  # "t<attendance key>", "b<booking>-<day>", "c<closure>-<facility>"
    kind: Kind
    facility_id: int
    day: str
    end_day: str  # a closure's last day; else the same day
    start_time: str  # "" for a closure (whole days)
    end_time: str
    title: str  # group, booking title or closure label
    booking_id: int | None = None
    booking_kind: str = ""
    status: str = ""  # a booking's: requested | approved; a training's: held | cancelled
    group_id: int | None = None
    repeat: str = "none"
    occupies: bool  # held: an approved booking or a training not cancelled
    conflict: bool = False
    conflict_with: list[str] = Field(default_factory=list)  # keys of the slots in conflict ("closed", "hours")


def place_matcher(rows: dict[int, FacFacility]) -> dict[str, int]:
    """Folded name -> facility, for place texts: the full name ("Hall – Third A") always, the own name when no other
    facility has it."""
    out: dict[str, int] = {}
    count: dict[str, int] = defaultdict(int)
    for f in rows.values():
        count[fold(f.name).strip()] += 1
    for fid, f in rows.items():
        out[fold(full_name(fid, rows)).strip()] = fid
        if count[fold(f.name).strip()] == 1:
            out.setdefault(fold(f.name).strip(), fid)
    return out


def trainings(s: Session, rows: dict[int, FacFacility], first: date, last: date) -> list[SlotOut]:
    """The groups' sessions from the attendance plan at a facility (see the module's docstring)."""
    if not modules.enabled(s).get("attendance"):
        return []
    from ..attendance import core as attendance
    from ..attendance.models import AttSchedule

    groups = group_names(s)
    links = dict(s.execute(select(FacScheduleLink.schedule_id, FacScheduleLink.facility_id)).all())
    places = dict(s.execute(select(AttSchedule.id, AttSchedule.place)).all())
    match = place_matcher(rows)
    by_text: dict[str, int | None] = {"": None}  # a year of sessions names the same few places
    out = []
    for x in attendance.sessions(s, list(groups), first, last):
        fid = None
        if x.schedule_id is not None and x.schedule_id in links and x.place == places.get(x.schedule_id, x.place):
            fid = links[x.schedule_id]
        if fid is None:
            if x.place not in by_text:
                by_text[x.place] = match.get(fold(x.place).strip())
            fid = by_text[x.place]
        if fid is None or fid not in rows:
            continue
        out.append(SlotOut(key=f"t{x.key}", kind="training", facility_id=fid, day=x.day, end_day=x.day,
                           start_time=x.start_time, end_time=x.end_time, title=groups.get(x.group_id, ""),
                           group_id=x.group_id, status="cancelled" if x.cancelled else "held",
                           repeat="weekly" if x.schedule_id else "none", occupies=not x.cancelled))
    return out


def skips(s: Session, booking_ids: list[int]) -> dict[int, set[date]]:
    out: dict[int, set[date]] = defaultdict(set)
    if booking_ids:
        for bid, day in s.execute(select(FacBookingSkip.booking_id, FacBookingSkip.day)
                                  .where(FacBookingSkip.booking_id.in_(booking_ids))):
            out[bid].add(date.fromisoformat(day))
    return out


def booking_days(b: FacBooking, closed: list[Closed], window: tuple[date, date] | None,
                 skipped: set[date]) -> list[date]:
    """The days a booking takes place in `window`: a recurring booking that leaves out closed days skips them."""
    found = rules.days(date.fromisoformat(b.first_day), date.fromisoformat(b.last_day), b.repeat, window, skipped)
    if b.repeat != "none" and b.skip_closed:
        found = [d for d in found if closed_on(d, closed) is None]
    return found


def bookings(s: Session, rows: dict[int, FacFacility], first: date, last: date,
             closed: dict[int, list[Closed]], statuses: tuple[str, ...] = ("approved", "requested"),
             exclude: int | None = None) -> list[SlotOut]:
    found = [b for b in s.scalars(select(FacBooking).where(
        FacBooking.status.in_(statuses), FacBooking.first_day <= last.isoformat(),
        FacBooking.last_day >= first.isoformat())) if b.id != exclude and b.facility_id in rows]
    left_out = skips(s, [b.id for b in found])
    out = []
    for b in found:
        for day in booking_days(b, closed.get(b.facility_id, []), (first, last), left_out.get(b.id, set())):
            out.append(SlotOut(key=f"b{b.id}-{day.isoformat()}", kind="booking", facility_id=b.facility_id,
                               day=day.isoformat(), end_day=day.isoformat(), start_time=b.start_time,
                               end_time=b.end_time, title=b.title, booking_id=b.id, booking_kind=b.kind,
                               status=b.status, group_id=b.group_id, repeat=b.repeat,
                               occupies=b.status == "approved"))
    return out


def closure_slots(rows: dict[int, FacFacility], fids: list[int], closed: dict[int, list[Closed]],
                  lang_holiday: str) -> list[SlotOut]:
    """Each closure once: at the facility it closes, or (one for all facilities) at each facility asked for, without
    the parts of those (a closed hall is one entry, not one more per third)."""
    out: dict[str, SlotOut] = {}
    for fid in fids:
        if rows[fid].parent_id in fids:
            continue
        for c in closed.get(fid, []):
            at = fid if c.facility_id is None else c.facility_id
            key = f"c{c.closure_id}-{at}"
            out[key] = SlotOut(key=key, kind="closure", facility_id=at, day=c.first.isoformat(),
                               end_day=c.last.isoformat(), start_time="", end_time="",
                               title=c.label or (lang_holiday if c.holiday else ""), occupies=False,
                               status="holiday" if c.holiday else "closed")
    return list(out.values())


def mark_conflicts(slots: list[SlotOut], rows: dict[int, FacFacility], closed: dict[int, list[Closed]]) -> None:
    """Set `conflict` on occupying slots and requests that meet another occupying slot on a shared part, fall on a
    closed day or lie outside the opening hours (see the module's docstring)."""
    nodes = nodes_of(rows)
    feet = rules.footprints(nodes)
    by_day: dict[str, list[SlotOut]] = defaultdict(list)
    for x in slots:
        if x.kind != "closure" and (x.occupies or x.status == "requested"):
            by_day[x.day].append(x)
    for day, items in by_day.items():
        d = date.fromisoformat(day)
        for x in items:
            if closed_on(d, closed.get(x.facility_id, [])) is not None:
                x.conflict_with.append("closed")
            if not rules.within_hours(d, x.start_time, x.end_time, rules.hours_of(x.facility_id, nodes)):
                x.conflict_with.append("hours")
        for i, a in enumerate(items):
            for b in items[i + 1:]:
                if not (a.occupies or b.occupies):
                    continue
                if a.booking_id is not None and a.booking_id == b.booking_id:
                    continue
                if feet[a.facility_id] & feet[b.facility_id] \
                        and rules.times_overlap((a.start_time, a.end_time), (b.start_time, b.end_time)):
                    # a request conflicts with what is held; two requests do not block each other
                    if b.occupies:
                        a.conflict_with.append(b.key)
                    if a.occupies:
                        b.conflict_with.append(a.key)
    for x in slots:
        x.conflict = bool(x.conflict_with)


def occupancy(s: Session, fids: list[int] | None, first: date, last: date, *, with_requests: bool = True,
              conflicts: bool = True, holiday_label: str = "") -> tuple[dict[int, FacFacility], list[SlotOut]]:
    """Every slot from `first` to `last` of the facilities `fids` and those overlapping them (all when None), with
    conflicts (left out for the feeds, which do not show them), sorted by day and time."""
    rows = facilities(s)
    nodes = nodes_of(rows)
    wanted = set(rows) if fids is None else {r for fid in fids if fid in rows for r in rules.related(fid, nodes)}
    closed = closures(s, rows, first, last)
    statuses = ("approved", "requested") if with_requests else ("approved",)
    slots = [x for x in trainings(s, rows, first, last) + bookings(s, rows, first, last, closed, statuses)
             if x.facility_id in wanted]
    if conflicts:
        mark_conflicts(slots, rows, closed)
    slots += closure_slots(rows, sorted(rows) if fids is None else [f for f in fids if f in rows], closed,
                           holiday_label)
    slots.sort(key=lambda x: (x.day, x.start_time, x.facility_id, x.key))
    return rows, slots


# --- checking a booking ----------------------------------------------------------------------------------------------

class ConflictOut(Out):
    day: str
    reason: Literal["closed", "hours", "booking", "training"]
    title: str  # what is there already (or the closure's label)
    facility_id: int | None = None
    start_time: str = ""
    end_time: str = ""


@dataclass
class Candidate:
    facility_id: int
    first: date
    last: date
    start_time: str
    end_time: str
    repeat: str
    skip_closed: bool
    skipped: set[date]


LIMIT = 50  # conflicts listed at most


def check(s: Session, c: Candidate, exclude: int | None = None) -> tuple[list[date], list[ConflictOut]]:
    """The days a booking would take place and what stands in its way: closed days (unless a recurring booking
    leaves them out), outside the opening hours, held bookings and trainings on a shared part at the same time."""
    rows = facilities(s)
    nodes = nodes_of(rows)
    closed = closures(s, rows, c.first, c.last)
    mine = closed.get(c.facility_id, [])
    found = rules.days(c.first, c.last, c.repeat, None, c.skipped)
    if c.repeat != "none" and c.skip_closed:
        found = [d for d in found if closed_on(d, mine) is None]
    out: list[ConflictOut] = []
    hours = rules.hours_of(c.facility_id, nodes)
    for d in found:
        if (hit := closed_on(d, mine)) is not None:
            out.append(ConflictOut(day=d.isoformat(), reason="closed", title=hit.label))
        if not rules.within_hours(d, c.start_time, c.end_time, hours):
            out.append(ConflictOut(day=d.isoformat(), reason="hours", title=""))
    if found:
        days = {d.isoformat() for d in found}
        lo, hi = min(found), max(found)
        near = set(rules.related(c.facility_id, nodes))
        held = [x for x in trainings(s, rows, lo, hi) + bookings(s, rows, lo, hi, closed, ("approved",), exclude)
                if x.occupies and x.facility_id in near and x.day in days]
        for x in held:
            if rules.times_overlap((c.start_time, c.end_time), (x.start_time, x.end_time)):
                out.append(ConflictOut(day=x.day, reason=x.kind, title=x.title, facility_id=x.facility_id,
                                       start_time=x.start_time, end_time=x.end_time))
    out.sort(key=lambda x: (x.day, x.start_time))
    return found, out[:LIMIT]


def span_ok(first: date, last: date, repeat: str) -> None:
    if last < first:
        raise CommandError("fac_bad_days", 400)
    limit = rules.MAX_SINGLE_DAYS if repeat == "none" else rules.MAX_SPAN_DAYS
    if (last - first).days > limit:
        raise CommandError("fac_too_long", 400, limit)


def week_of(day: date) -> tuple[date, date]:
    monday = day - timedelta(days=day.weekday())
    return monday, monday + timedelta(days=6)
