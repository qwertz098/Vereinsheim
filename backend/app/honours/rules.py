"""Pure rules of honours (no database; tests/test_honours.py checks them alone).

- **Anniversaries** count every membership together (Kristian, 2026-12-21, statistics: "Alle Zeiten zusammen"): the
  day of the n-th anniversary is the first joining day plus n calendar years, moved on by the days of every break
  before it (a member away for a year celebrates a year later). Without breaks it is the calendar day of joining.
  The membership must still run on that day.
- **29 February** (a joining day or a birthday) falls on 28 February in years without it (decisions 2026-12-21).
- **Birthdays:** the ages of the settings (50, 60 …), and from `yearly_from` on every year.
"""

from datetime import date, timedelta

Periods = tuple[tuple[date, date | None], ...]


def same_day(day: date, year: int) -> date:
    """`day` in `year`; 29 February becomes 28 February in a year without it."""
    try:
        return day.replace(year=year)
    except ValueError:
        return date(year, 2, 28)


def without(periods: Periods, pauses: list[tuple[date, date | None]]) -> Periods:
    """The memberships less the days on which they rested (setting `count_paused` off): a pause then moves an
    anniversary on like a break between two memberships."""
    out = list(periods)
    for first, last in pauses:
        parts: list[tuple[date, date | None]] = []
        for start, until in out:
            if (until is not None and until < first) or (last is not None and last < start):
                parts.append((start, until))
                continue
            if start < first:
                parts.append((start, first - timedelta(days=1)))
            if last is not None and (until is None or until > last):
                parts.append((last + timedelta(days=1), until))
        out = parts
    return tuple(sorted(out))


def anniversary(periods: Periods, years: int) -> date | None:
    """The day membership reaches `years` years, all periods together; None when it ends before."""
    ordered = sorted(periods)
    if not ordered or years < 1:
        return None
    first = ordered[0][0]
    day = same_day(first, first.year + years)
    for (_, until), (start, _) in zip(ordered, ordered[1:], strict=False):
        if until is None:
            break
        gap = (start - until).days - 1
        if gap > 0 and until < day:
            day += timedelta(days=gap)
    for start, until in ordered:
        if start <= day and (until is None or day <= until):
            return day
    return None


def anniversaries_in(periods: Periods, milestones: list[int], year: int) -> list[tuple[int, date]]:
    """The milestones reached within `year`, with their day."""
    out = []
    for n in sorted(set(milestones)):
        day = anniversary(periods, n)
        if day is not None and day.year == year:
            out.append((n, day))
    return out


def years_on(periods: Periods, day: date) -> int:
    """Whole years of membership on `day` (all periods together): the highest n whose anniversary is on or before."""
    n = 0
    while n < 150:
        d = anniversary(periods, n + 1)
        if d is None or d > day:
            break
        n += 1
    return n


def birthday_in(birth: date, year: int, ages: list[int], yearly_from: int | None) -> tuple[int, date] | None:
    """The round birthday in `year` (the age and the day), or None."""
    age = year - birth.year
    if age <= 0:
        return None
    if age in set(ages) or (yearly_from is not None and age >= yearly_from):
        return age, same_day(birth, year)
    return None
