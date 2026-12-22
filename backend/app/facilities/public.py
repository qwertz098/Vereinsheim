"""What the halls show outside the administration: the calendar link of a facility (iCalendar with the titles of
bookings and the groups' trainings, made by the facility managers and kept as SHA-256 only), and, with the website
on, the occupancy of the facilities marked public: when they are occupied, never by whom (no names, no titles), as a
week on the website and as a calendar feed.

Times are converted from the club's wall-clock times in its time zone to UTC per day, so a weekly booking stays at
18:00 local time across the change to and from summer time (the UTC time moves by an hour)."""

import hashlib
import time
from collections.abc import Callable
from datetime import date, timedelta
from typing import Annotated
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

from pydantic import Field, StringConstraints
from sqlalchemy import select

from .. import db, modules
from .. import settings as club_settings
from ..commands import CommandError, Context, FileResult, NotFound, command
from ..config import settings
from ..dates import today
from ..homepage.ics import escape_text, fold_line, utc_time
from ..i18n import message
from ..schemas import In, Out
from . import core
from .admin import TAG, ordered
from .models import FacFacility

BACK_DAYS, AHEAD_DAYS = 30, 365  # what a feed holds


def calendar(slots: list[core.SlotOut], rows: dict[int, FacFacility], *, name: str, titles: bool,
             occupied: str, closed: str) -> str:
    """An iCalendar of the slots (held ones and closures; requests and cancelled trainings are left out). It is stamped
    with the start of the day, when its window moves: unchanged, it keeps its ETag and a second request gets 304."""
    zone = ZoneInfo(settings().timezone)
    host = urlsplit(settings().public_url).hostname or "vereinsheim.local"
    stamp = utc_time(today().isoformat(), "00:00", zone)
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Vereinsheim//Facilities//EN", "CALSCALE:GREGORIAN",
             "METHOD:PUBLISH", f"X-WR-CALNAME:{escape_text(name)}", f"X-WR-TIMEZONE:{settings().timezone}",
             "REFRESH-INTERVAL;VALUE=DURATION:PT6H", "X-PUBLISHED-TTL:PT6H"]
    for x in slots:
        if x.kind != "closure" and not x.occupies:
            continue
        where = core.full_name(x.facility_id, rows)
        lines += ["BEGIN:VEVENT", f"UID:{x.key}-{x.facility_id}@{host}", f"DTSTAMP:{stamp}"]
        if x.kind == "closure":
            after = (date.fromisoformat(x.end_day) + timedelta(days=1)).isoformat()
            lines += [f"DTSTART;VALUE=DATE:{x.day.replace('-', '')}", f"DTEND;VALUE=DATE:{after.replace('-', '')}",
                      f"SUMMARY:{escape_text(f'{closed}: {x.title}' if titles and x.title else closed)}",
                      "TRANSP:TRANSPARENT"]
        else:
            night = x.end_time <= x.start_time  # a training past midnight ends the next day
            end_day = (date.fromisoformat(x.day) + timedelta(days=1)).isoformat() if night else x.day
            lines += [f"DTSTART:{utc_time(x.day, x.start_time, zone)}", f"DTEND:{utc_time(end_day, x.end_time, zone)}",
                      f"SUMMARY:{escape_text(x.title if titles and x.title else occupied)}"]
        lines += [f"LOCATION:{escape_text(where)}", "END:VEVENT"]
    lines.append("END:VCALENDAR")
    return "".join(fold_line(line) + "\r\n" for line in lines)


KEEP_SECONDS = 300
_kept: dict[tuple[object, ...], tuple[float, str]] = {}


def _keep(key: tuple[object, ...], make: Callable[[], str]) -> str:
    """The text made for `key` (of this database and day), made again after five minutes: strangers may fetch the
    website's feed, and calendar programs ask often. Who may read it is checked before, every time."""
    now = time.monotonic()
    key = (db.engine(), today(), *key)
    hit = _kept.get(key)
    if hit is not None and hit[0] > now:
        return hit[1]
    text = make()
    for old in [k for k, (until, _) in list(_kept.items()) if until <= now]:
        _kept.pop(old, None)
    _kept[key] = (now + KEEP_SECONDS, text)
    return text


def _ics(text: str, filename: str) -> FileResult:
    return FileResult(text.encode(), "text/calendar; charset=utf-8", hashlib.sha256(text.encode()).hexdigest()[:16],
                      cache_seconds=900, headers={"Content-Disposition": f'inline; filename="{filename}"'})


def _window() -> tuple[date, date]:
    t = today()
    return t - timedelta(days=BACK_DAYS), t + timedelta(days=AHEAD_DAYS)


class FeedIn(In):
    token: Annotated[str, StringConstraints(min_length=20, max_length=100)]


@command("facility_feed", "The calendar of a facility through its calendar link (bookings and trainings with their "
         "titles, closures), from 30 days back to a year ahead.", input=FeedIn, output=None, method="GET",
         path="/public/facilities/feeds/{token}", access="link", tag=TAG)
def facility_feed(ctx: Context, p: FeedIn) -> FileResult:
    s = ctx.session
    if not modules.enabled(s).get("facilities"):
        raise CommandError("link_invalid", 404)  # a calendar program learns nothing about the module's state
    digest = hashlib.sha256(p.token.encode()).hexdigest()
    f = s.scalar(select(FacFacility).where(FacFacility.feed_hash == digest))
    if f is None or not f.active:
        raise CommandError("link_invalid", 404)
    return _ics(_keep(("link", f.id, f.feed_hash, ctx.lang), lambda: _link_calendar(ctx, f.id)), "facility.ics")


def _link_calendar(ctx: Context, fid: int) -> str:
    s = ctx.session
    first, last = _window()
    rows, slots = core.occupancy(s, [fid], first, last, with_requests=False, conflicts=False,
                                 holiday_label=message("fac_school_holidays", ctx.lang))
    club = club_settings.load(s, "look", club_settings.ClubLook).name
    return calendar(slots, rows, name=f"{club} – {core.full_name(fid, rows)}", titles=True,
                    occupied=message("fac_occupied", ctx.lang), closed=message("fac_closed", ctx.lang))


# --- the website -----------------------------------------------------------------------------------------------------

def _public_require(ctx: Context) -> None:
    on = modules.enabled(ctx.session)
    if not (on.get("facilities") and on.get("homepage")):
        raise NotFound()  # strangers learn nothing about a module that is off


class PublicFacility(Out):
    id: int
    name: str


class PublicSlot(Out):
    facility_id: int
    day: str
    end_day: str
    start_time: str  # "" for a whole day closed
    end_time: str
    closed: bool


class PublicWeek(Out):
    first: str
    last: str
    facilities: list[PublicFacility]
    facility_id: int | None  # whose slots these are (None: no facility is public)
    slots: list[PublicSlot]


class PublicQuery(In):
    first: date | None = None  # the Monday of the week (None: this week)
    facility_id: int | None = None  # None: the first facility shown
    days: int = Field(default=7, ge=1, le=31)


def _public_rows(s_rows: dict[int, FacFacility]) -> list[FacFacility]:
    return [f for f in ordered(s_rows) if f.active and (f.public or (f.parent_id in s_rows
                                                                     and s_rows[f.parent_id].public))]


def _public_slots(fid: int, shown: set[int], slots: list[core.SlotOut]) -> list[core.SlotOut]:
    """What occupies or closes `fid`: slots of its own or of a facility shown as they are, those of a facility that is
    not shown (the hall of a public part, a part switched off) as its own, so no other name appears."""
    return [x if x.facility_id in shown else x.model_copy(update={"facility_id": fid})
            for x in slots if x.occupies or x.kind == "closure"]


@command("facility_public_occupancy", "When the facilities shown on the website are occupied (no names, no titles), "
         "for a week or up to 31 days: those of one facility (the first when none is given) with the list of all "
         "shown.", input=PublicQuery, output=PublicWeek, method="GET",
         path="/public/facilities/occupancy", access="public", tag=TAG)
def facility_public_occupancy(ctx: Context, p: PublicQuery) -> PublicWeek:
    _public_require(ctx)
    s = ctx.session
    first = p.first or core.week_of(today())[0]
    if abs((first - today()).days) > 2 * 366:
        raise NotFound()
    last = first + timedelta(days=p.days - 1)
    rows = core.facilities(s)
    public = _public_rows(rows)
    shown = {f.id for f in public}
    if p.facility_id is not None and p.facility_id not in shown:
        raise NotFound()
    fid = p.facility_id if p.facility_id is not None else next((f.id for f in public), None)
    slots: list[core.SlotOut] = []
    if fid is not None:
        _, found = core.occupancy(s, [fid], first, last, with_requests=False, conflicts=False)
        slots = _public_slots(fid, shown, found)
    return PublicWeek(first=first.isoformat(), last=last.isoformat(), facility_id=fid,
                      facilities=[PublicFacility(id=f.id, name=core.full_name(f.id, rows)) for f in public],
                      slots=[PublicSlot(facility_id=x.facility_id, day=x.day, end_day=x.end_day,
                                        start_time=x.start_time, end_time=x.end_time, closed=x.kind == "closure")
                             for x in slots])


class PublicId(In):
    id: int


@command("facility_public_ics", "When a facility shown on the website is occupied, as a calendar feed (no names, no "
         "titles), from 30 days back to a year ahead.", input=PublicId, output=None, method="GET",
         path="/public/facilities/{id}/occupancy.ics", access="public", tag=TAG)
def facility_public_ics(ctx: Context, p: PublicId) -> FileResult:
    _public_require(ctx)
    s = ctx.session
    rows = core.facilities(s)
    shown = {f.id for f in _public_rows(rows)}
    if p.id not in shown:
        raise NotFound()
    return _ics(_keep(("public", p.id, frozenset(shown), ctx.lang), lambda: _public_calendar(ctx, p.id, shown)),
                "occupancy.ics")


def _public_calendar(ctx: Context, fid: int, shown: set[int]) -> str:
    s = ctx.session
    first, last = _window()
    rows, slots = core.occupancy(s, [fid], first, last, with_requests=False, conflicts=False)
    club = club_settings.load(s, "look", club_settings.ClubLook).name
    return calendar(_public_slots(fid, shown, slots), rows, name=f"{club} – {core.full_name(fid, rows)}",
                    titles=False, occupied=message("fac_occupied", ctx.lang), closed=message("fac_closed", ctx.lang))
