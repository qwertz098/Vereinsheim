"""The rules of the German Sports Badge as pure functions (source: Prüfungswegweiser 2026 of the DOSB and DBS).

Four areas, 1 to 3 points in each (bronze, silver, gold); only the best try of an area counts and no area may stay
without a point. 4 to 7 points together are bronze, 8 to 10 silver, 11 and 12 gold. On top comes the proof of
swimming. What counts is the age reached in the calendar year. The performance tables themselves are not here: the
club reads the points from them."""

from collections.abc import Iterable
from typing import Literal

Area = Literal["endurance", "strength", "speed", "coordination"]
Level = Literal["bronze", "silver", "gold"]
AREAS: tuple[Area, ...] = ("endurance", "strength", "speed", "coordination")
LEVELS: tuple[Level, ...] = ("bronze", "silver", "gold")
NEEDED: dict[Level, int] = {"bronze": 4, "silver": 8, "gold": 11}
MIN_AGE = 6
ADULT = 18
SWIM_YEARS = 5  # an adult's proof counts in its calendar year and the four after


def age_in(birth: str | None, year: int) -> int | None:
    """The age reached in the calendar year."""
    return year - int(birth[:4]) if birth else None


def best(results: Iterable[tuple[str, int]]) -> dict[Area, int | None]:
    """Per area the points that count (None: nothing entered)."""
    out: dict[Area, int | None] = dict.fromkeys(AREAS)
    for area, points in results:
        for a in AREAS:
            if a == area:
                out[a] = max(out[a] or 0, points)
    return out


def level(points: dict[Area, int | None]) -> Level | None:
    """The badge the points are enough for (without looking at the swimming)."""
    if not all(points.values()):
        return None
    total = sum(p or 0 for p in points.values())
    return next((x for x in reversed(LEVELS) if total >= NEEDED[x]), None)


def next_step(points: dict[Area, int | None]) -> tuple[Level, int] | None:
    """The next better badge and how many points are missing for it; None with gold. Without a badge yet every open
    area needs one point, which is bronze already."""
    total = sum(p or 0 for p in points.values())
    reached = level(points)
    if reached is None:
        return "bronze", sum(1 for p in points.values() if not p)
    if reached == "gold":
        return None
    following = LEVELS[LEVELS.index(reached) + 1]
    return following, NEEDED[following] - total


def swim_until(day: str, birth: str | None) -> int:
    """The last calendar year a proof of swimming counts in: made under 18 until the year one turns 17, else its own
    year and the four after. Without a birth date the adults' rule."""
    year = int(day[:4])
    age = age_in(birth, year)
    return year - age + ADULT - 1 if age is not None and age < ADULT else year + SWIM_YEARS - 1


Swim = Literal["valid", "first", "expired", "missing"]


def swim_state(days: Iterable[str], birth: str | None, year: int, awarded_before: bool) -> tuple[Swim, int | None]:
    """How the swimming stands in `year`, and the last year it counts in. "first": a proof counts, but for somebody's
    first badge it has to be from the same year."""
    given = [d for d in days if int(d[:4]) <= year]
    if not given:
        return "missing", None
    until = max(swim_until(d, birth) for d in given)
    if until < year:
        return "expired", until
    if not awarded_before and not any(int(d[:4]) == year for d in given):
        return "first", until
    return "valid", until
