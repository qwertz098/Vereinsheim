"""Pure rules of qualifications (no database): validity of a licence from its type, a renewal's validity, the state
of a day against a valid-until day (traffic light), when an extended police certificate is due again, and which proof
a person needs for the groups they lead.

Days are `date`s; "valid until" is inclusive (valid on that day, expired the day after)."""

from dataclasses import dataclass
from datetime import date, timedelta
from typing import Literal

State = Literal["valid", "due", "expired", "missing"]
Level = Literal["none", "declaration", "certificate"]
LEVELS: tuple[Level, ...] = ("none", "declaration", "certificate")  # weakest first
LICENCE_EARLY_DAYS = 92  # DOSB licence system: a renewed licence ends at most its years and a quarter after the renewal
ADULT = 18  # § 72a SGB VIII protects children and young people: under 18


def add_years(day: date, years: int) -> date:
    """The same day `years` later; 29 February becomes 28 February in a year without it (and nothing goes past the
    calendar's last year)."""
    if day.year + years > date.max.year:
        return date.max
    try:
        return day.replace(year=day.year + years)
    except ValueError:
        return day.replace(year=day.year + years, day=28)


def add_days(day: date, days: int) -> date:
    """So many days later, at most the calendar's last day."""
    return day + timedelta(days=min(days, (date.max - day).days))


def valid_until(obtained: date, years: int | None) -> date | None:
    """The last valid day of a qualification obtained on `obtained` that is valid for `years` (None: unlimited):
    obtained 2024-03-01 for 4 years is valid until 2028-02-29."""
    if not years:
        return None
    return add_years(obtained, years) - timedelta(days=1)


def renewal_until(renewed: date, previous_until: date | None, years: int | None,
                  early_days: int | None = None) -> date | None:
    """The validity of a renewal made on `renewed`: in time (on or before the last valid day of the previous one) it
    continues from the previous end, so renewing early loses nothing; late it starts on the day of the renewal.
    `early_days` caps it at the years and so many days from the renewal (coaching licences)."""
    if not years:
        return None
    if previous_until is not None and renewed <= previous_until:
        until = add_years(add_days(previous_until, 1), years) - timedelta(days=1)
        if early_days is not None:
            until = min(until, add_days(add_years(renewed, years), early_days - 1))
        return until
    return valid_until(renewed, years)


def state(until: date | None, today: date, days_ahead: int) -> State:
    """Green while valid and not due, amber from `days_ahead` days before the last valid day (inclusive) to that day,
    red from the day after it."""
    if until is None:
        return "valid"
    if until < today:
        return "expired"
    if until <= today + timedelta(days=days_ahead):
        return "due"
    return "valid"


def certificate_until(issued: date, recheck_years: int) -> date:
    """The last day an extended police certificate counts: `recheck_years` after its date of issue (the agreements
    with the youth welfare offices ask for a new one at most every five years)."""
    return add_years(issued, recheck_years) - timedelta(days=1)


def add_months(day: date, months: int) -> date:
    """The same day `months` later, or the last day of that month when it is shorter (30 November + 3: 28/29 Feb)."""
    year, index = divmod(day.month - 1 + months, 12)
    first_next = date(day.year + year + (index == 11), (index + 1) % 12 + 1, 1)
    return min(day.replace(year=day.year + year, month=index + 1, day=1) + timedelta(days=day.day - 1),
               first_next - timedelta(days=1))


def too_old(issued: date, seen: date, max_months: int) -> bool:
    """A certificate shown more than `max_months` after its date of issue is too old (the agreements: at most three
    months)."""
    return seen > add_months(issued, max_months)


def is_minor(birth: date | None, today: date) -> bool:
    if birth is None:
        return False
    return add_years(birth, ADULT) > today


def stronger(a: Level, b: Level) -> Level:
    return a if LEVELS.index(a) >= LEVELS.index(b) else b


@dataclass(frozen=True)
class Lead:
    group_id: int
    role: str  # coach | helper
    minors: bool  # the group has participants under 18 today


def needed(leads: list[Lead], coach: Level, helper: Level, override: str = "auto") -> Level:
    """The proof a person needs: the strongest their roles in groups with minors ask for (settings per role), or the
    person's own setting when it is not "auto"."""
    if override in LEVELS:
        return override
    out: Level = "none"
    for lead in leads:
        if lead.minors:
            out = stronger(out, coach if lead.role == "coach" else helper)
    return out
