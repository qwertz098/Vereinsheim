"""The club's calendar: "today" is the date in the club's time zone (VH_TIMEZONE, default Europe/Berlin), not the
server's (containers run in UTC), so a membership that ends on 31 December is still active at 00:30 on that day."""

from datetime import date, datetime
from zoneinfo import ZoneInfo

from .config import settings


def today() -> date:
    return datetime.now(ZoneInfo(settings().timezone)).date()


def iso(d: date | None) -> str | None:
    return d.isoformat() if d else None


def parse(text: str | None) -> date | None:
    return date.fromisoformat(text) if text else None


def age_on(birth: date, day: date) -> int:
    return day.year - birth.year - ((day.month, day.day) < (birth.month, birth.day))
