"""Pure rules of the training plan (tested without a database): which days a schedule has a session, which breaks
take them out, how long a session lasts.

Times are the club's wall-clock times ("HH:MM"), never instants: a session on Tuesdays at 18:00 stays at 18:00 when
summer time begins or ends, and lasts as long as its clock says (a night session past midnight wraps).
"""

from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from datetime import date, timedelta


@dataclass(frozen=True)
class Rule:
    """A weekly schedule as the rules need it."""

    id: int
    weekday: int  # 0 Monday … 6 Sunday
    valid_from: date
    valid_until: date | None


@dataclass(frozen=True)
class Pause:
    """Days without scheduled sessions, for one group (group_id) or all (None)."""

    group_id: int | None
    first: date
    last: date


def days(rule: Rule, first: date, last: date) -> Iterator[date]:
    """The days from `first` to `last` (inclusive) on which `rule` has a session."""
    start = max(first, rule.valid_from)
    end = min(last, rule.valid_until) if rule.valid_until else last
    if start > end:
        return
    day = start + timedelta(days=(rule.weekday - start.weekday()) % 7)
    while day <= end:
        yield day
        day += timedelta(days=7)


def paused(day: date, group_id: int, pauses: Iterable[Pause]) -> bool:
    return any(p.first <= day <= p.last and p.group_id in (None, group_id) for p in pauses)


def minutes(start: str, end: str) -> int:
    """Length of a session from its wall-clock times; an end before the start is on the next day."""
    a = int(start[:2]) * 60 + int(start[3:5])
    b = int(end[:2]) * 60 + int(end[3:5])
    return (b - a) % (24 * 60) or 24 * 60


def month_bounds(month: str) -> tuple[date, date]:
    """First and last day of "YYYY-MM"."""
    first = date.fromisoformat(f"{month}-01")
    nxt = (first.replace(day=28) + timedelta(days=4)).replace(day=1)
    return first, nxt - timedelta(days=1)


def overnight(start: str, end: str) -> bool:
    """A session that ends after midnight (its end is before its start on the clock)."""
    return end < start


def editable(day: date, today: date, back_days: int, overnight: bool = False) -> bool:
    """A coach may enter attendance for today and `back_days` days back, never ahead; a session past midnight also
    the next morning (with `back_days` 0 the evening's session would otherwise close at midnight)."""
    return today - timedelta(days=back_days) <= day <= today or (overnight and day == today - timedelta(days=1))
