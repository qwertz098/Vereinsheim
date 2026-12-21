"""Pure rules of competitions (no database; tested on their own in tests/test_competitions.py):

- age classes: the age on the competition's first day, by the federations' usual "year of the competition minus year
  of birth" (an U12 athlete is under 12 for the whole year) or by the exact age on that day; the first class of the
  club's list that fits (decisions 2026-12-21);
- measured values: typed as people write them ("1:02,35", "5.43") and kept as an integer in thousandths of the unit
  (milliseconds for times), never as a float, so equal results compare equal; more digits than the discipline uses are
  refused, never rounded (like amounts of money);
- which result is better (lower times, higher points), the order of a result list, medals, personal bests (a result
  strictly better than every earlier one of the member in that discipline; an equal one is no new best);
- seasons: a calendar year, or from a month of the club's choice ("2026/27").
"""

import re
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import date
from typing import Literal

from ..dates import age_on

Measure = Literal["time", "distance", "points", "number", "place"]
Better = Literal["lower", "higher"]
Basis = Literal["year", "day"]
State = Literal["planned", "registered", "started", "dns", "dsq"]
STATES: tuple[str, ...] = ("planned", "registered", "started", "dns", "dsq")
SCALE = 1000  # values are kept in thousandths of the unit
MAX_VALUE = 10**12  # a sanity bound (about 31 years in milliseconds)


# --- age classes -----------------------------------------------------------------------------------------------------

@dataclass(frozen=True)
class AgeClass:
    name: str
    min_age: int | None  # None: no lower bound
    max_age: int | None  # None: no upper bound


# The usual youth classes ("U8" = under 8 in the year of the competition, so 7 at most), seniors and masters. The club
# changes the list in the settings; a federation with other classes is one list away.
DEFAULT_CLASSES: tuple[AgeClass, ...] = (
    AgeClass("U8", None, 7), AgeClass("U10", 8, 9), AgeClass("U12", 10, 11), AgeClass("U14", 12, 13),
    AgeClass("U16", 14, 15), AgeClass("U18", 16, 17), AgeClass("U20", 18, 19), AgeClass("Senior", 20, 34),
    AgeClass("Masters", 35, None),
)


def age(birth: date, day: date, basis: Basis) -> int:
    """The age that decides the class: year minus year of birth ("year"), or the exact age on `day` ("day")."""
    return day.year - birth.year if basis == "year" else age_on(birth, day)


def age_class(classes: Iterable[AgeClass], birth_date: str | None, day: date, basis: Basis) -> str:
    """The first class that fits the age on `day`; "" without a birth date or when none fits."""
    if not birth_date:
        return ""
    years = age(date.fromisoformat(birth_date), day, basis)
    for c in classes:
        if (c.min_age is None or years >= c.min_age) and (c.max_age is None or years <= c.max_age):
            return c.name
    return ""


# --- values ----------------------------------------------------------------------------------------------------------

_NUMBER = re.compile(r"^(-?)(\d{1,12})(?:([.,])(\d{1,3}))?$")
# after a colon always two digits ("1:02.35", "1:02:03"); the first part may be longer ("75:00" minutes)
_TIME = re.compile(r"^(?:(\d{1,3}):(?=\d{2}:))?(?:(\d{1,3}):)?(\d{1,5})(?:([.,])(\d{1,3}))?$")
THOUSANDS = {"en": ",", "de": "."}  # the language's thousands separator: "1,234" in English is not 1.234


def parse(text: str, measure: Measure, decimals: int, lang: str = "en", negative: bool = False) -> int:
    """A typed result as thousandths of the unit. Times: "12.34", "1:02.35", "1:02:03" (hours, minutes, seconds; two
    digits after each colon, below 60); other measures a number with "." or "," as decimal mark, no thousands
    separators, below zero only with `negative` (points of a discipline that allows it). Raises ValueError (a text the
    caller shows): "format"; "decimals" for more decimals than allowed (never rounded); "ambiguous" for the language's
    thousands separator followed by exactly three digits ("1,234" in English, "1.234" in German), which could mean a
    thousand; "zero" for a time of nothing."""
    raw = text.strip().replace(" ", "")
    if measure == "place":
        raise ValueError("place_only")
    if measure == "time":
        m = _TIME.match(raw)
        if not m:
            raise ValueError("format")
        hours, minutes, seconds, mark, fraction = m.groups()
        if minutes is not None and (len(seconds) != 2 or int(seconds) >= 60):
            raise ValueError("format")
        if hours is not None and (minutes is None or len(minutes) != 2 or int(minutes) >= 60):
            raise ValueError("format")
        whole = int(hours or 0) * 3600 + int(minutes or 0) * 60 + int(seconds)
        sign = 1
    else:
        m = _NUMBER.match(raw)
        if not m:
            raise ValueError("format")
        minus, digits, mark, fraction = m.groups()
        if minus and not negative:
            raise ValueError("format")
        whole, sign = int(digits), -1 if minus else 1
    if fraction is not None and len(fraction) > decimals:
        raise ValueError("decimals")
    if fraction is not None and len(fraction) == 3 and mark == THOUSANDS.get(lang):
        raise ValueError("ambiguous")
    value = whole * SCALE + int((fraction or "").ljust(3, "0"))
    if value > MAX_VALUE:
        raise ValueError("format")
    if measure == "time" and value == 0:
        raise ValueError("zero")
    return sign * value


def _fraction(value: int, decimals: int, mark: str) -> str:
    if decimals == 0:
        return ""
    return mark + f"{value % SCALE:03d}"[:decimals]


def format_value(value: int | None, measure: str, decimals: int, lang: str = "en") -> str:
    """A value as typed back: times as h:mm:ss.cc, m:ss.cc or ss.cc; numbers with the decimals of the discipline (German
    with a decimal comma)."""
    if value is None or measure == "place":
        return ""
    mark = "," if lang == "de" else "."
    if value < 0:
        return "-" + format_value(-value, measure, decimals, lang)
    whole = value // SCALE
    if measure == "time":
        hours, rest = divmod(whole, 3600)
        minutes, seconds = divmod(rest, 60)
        if hours:
            head = f"{hours}:{minutes:02d}:{seconds:02d}"
        elif minutes:
            head = f"{minutes}:{seconds:02d}"
        else:
            head = str(seconds)
        return head + _fraction(value, decimals, mark)
    return str(whole) + _fraction(value, decimals, mark)


def is_better(a: int, b: int, better: str) -> bool:
    """`a` is strictly better than `b`."""
    return a < b if better == "lower" else a > b


def best(values: Iterable[int], better: str) -> int | None:
    found: int | None = None
    for v in values:
        if found is None or is_better(v, found, better):
            found = v
    return found


# --- result lists ----------------------------------------------------------------------------------------------------

STATE_ORDER = {"started": 0, "dsq": 1, "dns": 2, "registered": 3, "planned": 4}


def result_key(state: str, place: int | None, value: int | None, better: str) -> tuple[int, int, int, int]:
    """Order of a result list: who started first (by place, then by value, the better first), then disqualified, did
    not start, registered, planned. Equal places or values stay next to each other (ties)."""
    by_value = 0 if value is None else (value if better == "lower" else -value)
    return (STATE_ORDER.get(state, 9), 0 if place is not None else 1, place or 0,
            (0 if value is not None else 1) * MAX_VALUE * 2 + by_value)


def medal(state: str, place: int | None) -> int:
    """1, 2 or 3 for a podium place of a started entry (shared places count for each), else 0."""
    return place if state == "started" and place is not None and place <= 3 else 0


@dataclass(frozen=True)
class Result:
    """One measured result of a member in a discipline, for personal bests: in the order they happened."""

    entry_id: int
    day: str
    value: int


def personal_bests(results: Sequence[Result], better: str) -> set[int]:
    """The entries that were a personal best when they happened: the first result, then each one strictly better
    than all before it (by day, then by entry id). An equal result is no new best."""
    out: set[int] = set()
    current: int | None = None
    for r in sorted(results, key=lambda r: (r.day, r.entry_id)):
        if current is None or is_better(r.value, current, better):
            current = r.value
            out.add(r.entry_id)
    return out


# --- seasons ---------------------------------------------------------------------------------------------------------

def season(year: int, start_month: int) -> tuple[date, date, str]:
    """First day, last day and name of the season that begins in `year`: the calendar year ("2026") when it starts in
    January, else "2026/27" from the first of `start_month`."""
    first = date(year, start_month, 1)
    if start_month == 1:
        return first, date(year, 12, 31), str(year)
    nxt = date(year + 1, start_month, 1)
    return first, date.fromordinal(nxt.toordinal() - 1), f"{year}/{(year + 1) % 100:02d}"


def season_of(day: date, start_month: int) -> int:
    """The year in which the season of `day` begins."""
    return day.year if day.month >= start_month else day.year - 1
