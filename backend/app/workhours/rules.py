"""Pure rules of the work hours (no database; tests/test_workhours.py checks them alone).

What a member owes in a year (`obligation`), in this order:
1. Set by the board for the year (`exemption`, 0 = exempt): that, as it is (never prorated).
2. Not a member on any day of the year: nothing.
3. Exempt from fees (honorary members), with `fee_exempt_free` on: nothing.
4. Age outside `age_from`..`age_to`: nothing. The age is the one reached in the year (year minus year of birth, the
   federations' way), so a person owes for the whole year in which they turn `age_from`, or for none of it; without a
   birth date the rule takes them as within the range (the overview marks them).
5. With `paused_free`, months in which the membership rests (every day of it, `fees.resting_months`) do not count as
   months of membership: who rests all their months of the year owes nothing, else they count in 7.
6. The minutes of their fee category (`category_minutes`, 0 = none), else the club's `minutes`.
7. With `prorate`, only for the months of the year they were a member (5: and it did not rest): each begun month
   counts, like the fees (who pays for a month helps for it), rounded down to whole minutes.

Accounts (`balances`): with `family` on, the members of a family do their hours together: the family owes the sum of
its members' obligations (at most `family_cap`), and every hour any of them did counts. Without a family (or with
`family` off) each member is an account of their own. Missing minutes times the rate per hour, rounded half up to the
minor unit, is what the account pays; more hours than owed carry nothing over (decisions 2026-12-21).
"""

from dataclasses import dataclass, field
from datetime import date

from .. import fees


@dataclass(frozen=True)
class Rules:
    minutes: int = 600  # per member and year (10 hours)
    age_from: int | None = 18
    age_to: int | None = None
    category_minutes: dict[int, int] = field(default_factory=dict)  # fee category id -> minutes per year
    fee_exempt_free: bool = True
    family: bool = True
    family_cap: int | None = None  # minutes a family owes at most
    prorate: bool = True
    paused_free: bool = True


@dataclass(frozen=True)
class Person:
    id: int
    name: str
    birth_date: date | None = None
    family_id: int | None = None
    periods: tuple[tuple[date, date | None], ...] = ()  # memberships (from, until inclusive; None: open)
    category_id: int | None = None
    pauses: tuple[tuple[date, date | None], ...] = ()  # when the membership rests
    fee_exempt: bool = False
    exemption: int | None = None  # minutes set by the board for the year


@dataclass(frozen=True)
class Owed:
    minutes: int
    why: str  # set | none | paused | paused_part | fee_exempt | age | category | prorated | full
    months: int  # months of the year as a member


def months_in_year(periods: tuple[tuple[date, date | None], ...], year: int) -> int:
    """How many months of `year` the member belonged to on at least one day (each month once)."""
    months: set[int] = set()
    first, last = date(year, 1, 1), date(year, 12, 31)
    for start, until in periods:
        a = max(start, first)
        b = min(until or last, last)
        if a > b:
            continue
        months.update(range(a.month, b.month + 1))
    return len(months)


def age_in(birth: date, year: int) -> int:
    return year - birth.year


def obligation(p: Person, year: int, r: Rules) -> Owed:
    months = months_in_year(p.periods, year)
    if p.exemption is not None:
        return Owed(p.exemption, "set", months)
    if months == 0:
        return Owed(0, "none", 0)
    if r.fee_exempt_free and p.fee_exempt:
        return Owed(0, "fee_exempt", months)
    if p.birth_date is not None:
        age = age_in(p.birth_date, year)
        if (r.age_from is not None and age < r.age_from) or (r.age_to is not None and age > r.age_to):
            return Owed(0, "age", months)
    rested = 0
    if r.paused_free:
        rested = len(fees.resting_months(fees.Period(date(year, 1, 1), date(year, 12, 31)), p.periods, p.pauses))
        months -= rested
        if months == 0:
            return Owed(0, "paused", 0)
    base = r.category_minutes.get(p.category_id, r.minutes) if p.category_id is not None else r.minutes
    if base <= 0:
        return Owed(0, "category", months)
    if r.prorate and months < 12:
        return Owed(base * months // 12, "paused_part" if rested else "prorated", months)
    return Owed(base, "full", months)


def amount_for(missing: int, rate: int) -> int:
    """Missing minutes at `rate` per hour, rounded half up to the minor unit."""
    return (missing * rate * 2 + 60) // 120


@dataclass(frozen=True)
class Line:
    """One person of an account: what they owe and did."""

    person: Person
    owed: Owed
    done: int


@dataclass
class Account:
    key: str  # "f<family id>" or "m<member id>"
    family_id: int | None
    lines: list[Line]  # by member id
    owed: int
    done: int
    missing: int
    amount: int
    payer_id: int | None  # who the further claim goes to
    capped: bool = False  # the family's sum was above the cap

    @property
    def member_ids(self) -> list[int]:
        return [x.person.id for x in self.lines]


def balances(people: list[Person], done: dict[int, int], year: int, r: Rules, rate: int,
             payers: dict[int, int | None] | None = None) -> list[Account]:
    """One account per member, or per family with `family` on; `done` holds booked minutes per member in the year,
    `payers` the payer of each family (None: none set; then the member who owes most, the lowest id on a tie).
    Accounts that owe nothing and did nothing are left out."""
    groups: dict[str, list[Line]] = {}
    for p in sorted(people, key=lambda x: x.id):
        key = f"f{p.family_id}" if r.family and p.family_id is not None else f"m{p.id}"
        groups.setdefault(key, []).append(Line(p, obligation(p, year, r), done.get(p.id, 0)))
    out: list[Account] = []
    for key, lines in groups.items():
        total = sum(x.owed.minutes for x in lines)
        capped = False
        family_id = lines[0].person.family_id if key.startswith("f") else None
        if family_id is not None and r.family_cap is not None and total > r.family_cap:
            total, capped = r.family_cap, True
        did = sum(x.done for x in lines)
        if total == 0 and did == 0:
            continue
        missing = max(0, total - did)
        payer: int | None = lines[0].person.id
        if family_id is not None:
            chosen = (payers or {}).get(family_id)
            payer = chosen if chosen is not None else min(
                lines, key=lambda x: (-x.owed.minutes, x.person.id)).person.id
        out.append(Account(key, family_id, lines, total, did, missing, amount_for(missing, rate), payer, capped))
    return out
