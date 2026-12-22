"""Pure rules of the halls (tested without a database): which parts a facility takes up and so which facilities
overlap, the days of a booking, times and opening hours.

Times are the club's wall-clock times ("HH:MM"), never instants, as in the training plan (`attendance/plan.py`): a
booking on Saturdays at 10:00 stays at 10:00 when summer time begins or ends. A training past midnight counts until
24:00 of its day here (bookings themselves end on their day).
"""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from datetime import date, timedelta

STEP = {"weekly": 7, "biweekly": 14}
MAX_SPAN_DAYS = 2 * 366  # a recurring booking ends within about two years; a single one lasts at most 31 days
MAX_SINGLE_DAYS = 31


@dataclass(frozen=True)
class Node:
    """A facility as the rules need it: its parent and, for a part spanning others, the sibling parts it covers."""

    id: int
    parent_id: int | None = None
    covers: tuple[int, ...] = ()
    hours: Mapping[str, list[list[str]]] = field(default_factory=dict)
    holiday_closed: bool = False


def children(fid: int, nodes: Mapping[int, Node]) -> list[Node]:
    return [n for n in nodes.values() if n.parent_id == fid]


def footprint(fid: int, nodes: Mapping[int, Node], _seen: frozenset[int] = frozenset()) -> frozenset[int]:
    """The smallest parts a facility takes up: itself when it has no parts; its plain parts (those that do not span
    others) when it has some; the parts it covers when it spans siblings (the left two thirds of a hall)."""
    if fid in _seen or fid not in nodes:
        return frozenset({fid})
    seen = _seen | {fid}
    node = nodes[fid]
    if node.covers:
        return frozenset().union(*(footprint(c, nodes, seen) for c in node.covers))
    plain = [c for c in children(fid, nodes) if not c.covers]
    if plain:
        return frozenset().union(*(footprint(c.id, nodes, seen) for c in plain))
    return frozenset({fid})


def footprints(nodes: Mapping[int, Node]) -> dict[int, frozenset[int]]:
    """Every facility's footprint, for callers that compare many (one lookup instead of a walk per pair)."""
    return {fid: footprint(fid, nodes) for fid in nodes}


def overlap(a: int, b: int, nodes: Mapping[int, Node]) -> bool:
    """Two facilities share a part: the same one, a hall and any of its parts, two parts spanning a common third."""
    return bool(footprint(a, nodes) & footprint(b, nodes))


def related(fid: int, nodes: Mapping[int, Node]) -> list[int]:
    """Every facility that overlaps `fid` (itself included), in id order."""
    feet = footprints(nodes)
    return sorted(n for n in nodes if feet[n] & feet[fid])


def root(fid: int, nodes: Mapping[int, Node]) -> int:
    seen: set[int] = set()
    while fid in nodes and nodes[fid].parent_id is not None and fid not in seen:
        seen.add(fid)
        fid = nodes[fid].parent_id  # type: ignore[assignment]
    return fid


def hours_of(fid: int, nodes: Mapping[int, Node]) -> Mapping[str, list[list[str]]]:
    """Opening hours: the facility's own, else those of the nearest parent that has some; empty: always open."""
    seen: set[int] = set()
    current: int | None = fid
    while current is not None and current in nodes and current not in seen:
        seen.add(current)
        if nodes[current].hours:
            return nodes[current].hours
        current = nodes[current].parent_id
    return {}


# --- times -----------------------------------------------------------------------------------------------------------

def minutes(clock: str) -> int:
    return int(clock[:2]) * 60 + int(clock[3:5])


def span(start: str, end: str) -> tuple[int, int]:
    """Minutes of the day from `start` to `end`; an end before the start (a training past midnight) runs to 24:00."""
    a, b = minutes(start), minutes(end)
    return (a, b if b > a else 24 * 60)


def times_overlap(a: tuple[str, str], b: tuple[str, str]) -> bool:
    (a0, a1), (b0, b1) = span(*a), span(*b)
    return a0 < b1 and b0 < a1


def within_hours(day: date, start: str, end: str, hours: Mapping[str, list[list[str]]]) -> bool:
    """Inside one opening window of that weekday; without hours always open, a weekday without windows closed."""
    if not hours:
        return True
    a, b = span(start, end)
    return any(minutes(o) <= a and b <= span(o, c)[1] for o, c in hours.get(str(day.weekday()), []))


def valid_hours(hours: Mapping[str, list[list[str]]]) -> bool:
    """Weekdays "0" to "6", each a list of [open, close] windows with open before close, not overlapping."""
    for key, windows in hours.items():
        if key not in {str(i) for i in range(7)}:
            return False
        ordered = sorted((minutes(o), minutes(c)) for o, c in windows)
        if any(o >= c for o, c in ordered) or any(ordered[i][1] > ordered[i + 1][0] for i in range(len(ordered) - 1)):
            return False
    return True


# --- days of a booking -----------------------------------------------------------------------------------------------

def days(first: date, last: date, repeat: str, window: tuple[date, date] | None = None,
         skips: Iterable[date] = ()) -> list[date]:
    """The days a booking takes place, within `window` if given: every day from `first` to `last` for a single
    booking, else every (other) week on the weekday of `first` up to `last`. Days in `skips` are left out."""
    lo, hi = (first, last) if window is None else (max(first, window[0]), min(last, window[1]))
    if lo > hi:
        return []
    left_out = set(skips)
    step = STEP.get(repeat, 1)
    offset = (lo - first).days % step
    day = lo + timedelta(days=(step - offset) % step)
    out = []
    while day <= hi:
        if day not in left_out:
            out.append(day)
        day += timedelta(days=step)
    return out


def closed(day: date, closures: Iterable[tuple[date, date]]) -> bool:
    return any(first <= day <= last for first, last in closures)
