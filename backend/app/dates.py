"""The club's calendar: "today" is the date in the club's time zone (VH_TIMEZONE, default Europe/Berlin), not the
server's (containers run in UTC), so a membership that ends on 31 December is still active at 00:30 on that day."""

from datetime import UTC, date, datetime, time
from zoneinfo import ZoneInfo

from .config import settings


def wall_clock() -> datetime:
    """The club's date and time now, without a zone (to compare with stored days and hh:mm times)."""
    return datetime.now(ZoneInfo(settings().timezone)).replace(tzinfo=None)


def today() -> date:
    return wall_clock().date()


def iso(d: date | None) -> str | None:
    return d.isoformat() if d else None


def parse(text: str | None) -> date | None:
    return date.fromisoformat(text) if text else None


def end_of_day(day: date) -> str:
    """The last second of a day of the club as a stored UTC timestamp (as `utcnow` writes them)."""
    return datetime.combine(day, time(23, 59, 59), ZoneInfo(settings().timezone)).astimezone(UTC).isoformat()


def age_on(birth: date, day: date) -> int:
    return day.year - birth.year - ((day.month, day.day) < (birth.month, birth.day))


MONTHS_EN = ("January", "February", "March", "April", "May", "June", "July", "August", "September", "October",
             "November", "December")


def shown(day: str | date | None, lang: str) -> str:
    """A day as people read it, the same everywhere the server writes one (messages, PDFs): German 20.12.2026,
    English 20 December 2026 (no 12/20 vs 20/12 confusion). "–" when there is none."""
    if not day:
        return "–"
    d = day if isinstance(day, date) else date.fromisoformat(str(day)[:10])
    if lang == "de":
        return f"{d.day:02d}.{d.month:02d}.{d.year}"
    return f"{d.day} {MONTHS_EN[d.month - 1]} {d.year}"


def local(stamp: str) -> datetime:
    """A stored UTC timestamp (ISO, as `utcnow` writes it) in the club's time zone."""
    moment = datetime.fromisoformat(stamp)
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=ZoneInfo("UTC"))
    return moment.astimezone(ZoneInfo(settings().timezone))


def shown_time(stamp: str, lang: str) -> str:
    """A stored UTC timestamp as day and time in the club's time zone, with the zone's name."""
    moment = local(stamp)
    return f"{shown(moment.date(), lang)}, {moment:%H:%M} ({settings().timezone})"
