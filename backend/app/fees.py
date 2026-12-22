"""Fee calculation: pure functions, no database. `feeruns.py` loads the data, calls `charges` and stores the result.

Rules (plan, "Beiträge und SEPA"; settings in `FeeSettings`):
- The fee year is split into periods of `period_months` (ours: 6), starting in `year_start_month`.
- Rates are per period: a base rate of the club (department None) and a rate per department, each per fee category
  (standard, children, pensioners …). A rate applies from its `valid_from` until a newer one of the same kind.
- Joining or leaving within a period: with `proration = "month"` the member pays for each month they belong, a
  started month in full; with `"period"` every started period is paid in full.
- A family rate (per department or for the base fee) replaces the individual rates of the family's members there,
  for every month in which at least one of them belongs (a family rate of 0 makes it free); all fees of a family are
  collected from its payer.
- Family cap (setting `family_cap`, off by default; decisions 2026-12-21, Kristian: "Familienbeitrag zur deckelung
  vorschlagen"): per family and scope (base fee, each department) the family fee is compared with what its members
  would pay alone there: each member's own rate (category first, else the standard rate) for their own months. Whether
  the family fee is higher is decided before rounding (no one-cent artefacts); the capped amount is the sum of the
  rounded individual fees. Exempt members are not in the family's fee at all (neither its months nor the sum). With
  the cap on, the family pays the lower of the two, possibly nothing (the charge stays with amount 0, so the run can
  count it); off, it pays the family fee and the run shows the difference. Without any person rate in that scope
  (base fee or department) there is nothing to compare (no cap, no hint). Admission fees are apart.
- A member who leaves a department and comes back within a period pays each month once.
- Members marked as exempt (honorary members) pay nothing.
- While a membership rests (`MemberFacts.pauses`) a month costs `paused_percent` of the fee (setting, default 0: free;
  Kristian, 2026-12-22). A month rests only when every day of membership in it does; a month begun or ended by a pause
  is paid in full. With `proration = "period"` the lower rate applies only when all months of the period rest. In a
  family a month rests only when it does for everybody who belongs then. Admission fees do not change.
- Who left and joined again pays for the months of every membership in the period, each month once.
- Admission fees (rates of kind "admission") are due once on joining the club or a department; their amount comes
  from the rates in force on that day (`admission_amount`), by the category on that day.
"""

from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Literal

from .dates import age_on

Proration = Literal["month", "period"]


@dataclass(frozen=True)
class Period:
    start: date
    end: date  # inclusive

    @property
    def months(self) -> int:
        return (self.end.year - self.start.year) * 12 + self.end.month - self.start.month + 1

    def label(self) -> str:
        return f"{self.start.isoformat()} – {self.end.isoformat()}"


def _month_start(year: int, month: int) -> date:
    year += (month - 1) // 12
    return date(year, (month - 1) % 12 + 1, 1)


def period_of(day: date, months: int, year_start_month: int = 1) -> Period:
    """The fee period that contains `day`."""
    offset = (day.year * 12 + day.month - 1 - (year_start_month - 1)) % months
    start = _month_start(day.year, day.month - offset)
    end = _month_start(start.year, start.month + months) - timedelta(days=1)
    return Period(start, end)


def next_period(p: Period, months: int, year_start_month: int = 1) -> Period:
    return period_of(p.end + timedelta(days=1), months, year_start_month)


def month_set(p: Period, start: date | None, end: date | None) -> frozenset[int]:
    """The months of `p` (as year * 12 + month - 1) that touch [start, end]; a started month counts in full."""
    first = max(p.start, start or p.start)
    last = min(p.end, end or p.end)
    if first > last:
        return frozenset()
    return frozenset(range(first.year * 12 + first.month - 1, last.year * 12 + last.month))


def months_in(p: Period, start: date | None, end: date | None) -> int:
    """How many months of `p` touch [start, end]; 0 when they do not meet."""
    return len(month_set(p, start, end))


Span = tuple[date, date | None]  # first and last day, inclusive; None: open


def merged(spans: Iterable[Span]) -> list[Span]:
    """The spans in order, those that overlap or follow each other without a gap joined."""
    out: list[Span] = []
    for start, end in sorted(spans, key=lambda x: x[0]):
        if out:
            first, last = out[-1]
            if last is None or start <= last + timedelta(days=1):
                out[-1] = (first, None if last is None or end is None else max(last, end))
                continue
        out.append((start, end))
    return out


def resting_months(p: Period, memberships: Iterable[Span], pauses: Iterable[Span]) -> frozenset[int]:
    """The months of `p` (as in `month_set`) in which every day of membership lies in a pause."""
    rests = merged(pauses)
    if not rests:
        return frozenset()
    resting: set[int] = set()
    awake: set[int] = set()
    for start, end in memberships:
        for month in month_set(p, start, end):
            first = _month_start(month // 12, month % 12 + 1)
            last = _month_start(month // 12, month % 12 + 2) - timedelta(days=1)
            a, b = max(first, start or first), min(last, end or last)
            covered = any(x <= a and (y is None or y >= b) for x, y in rests)
            (resting if covered else awake).add(month)
    return frozenset(resting - awake)


def earliest_leaving(notice_on: date, months: int, notice_weeks: int, year_start_month: int = 1) -> date:
    """The last day of membership for a notice received on `notice_on`: the end of the period if the notice came
    at least `notice_weeks` before it, else the end of the next period (plan: 6 weeks before the half year's end)."""
    p = period_of(notice_on, months, year_start_month)
    if notice_on <= p.end - timedelta(weeks=notice_weeks):
        return p.end
    return next_period(p, months, year_start_month).end


@dataclass(frozen=True)
class Category:
    id: int
    name: str
    age_from: int | None = None  # with age_to: given automatically by the age on the first day of the period
    age_to: int | None = None


@dataclass(frozen=True)
class Rate:
    kind: Literal["person", "family", "admission"]
    department_id: int | None  # None: the club's base fee
    category_id: int | None  # person rates: None is the standard rate
    amount_cents: int
    valid_from: date


@dataclass(frozen=True)
class MemberFacts:
    id: int
    name: str
    joined_on: date
    left_on: date | None
    birth_date: date | None = None
    category_id: int | None = None  # set by hand; else by age
    exempt: bool = False
    family_id: int | None = None
    departments: tuple[tuple[int, date, date | None], ...] = ()  # (department, from, until)
    earlier: tuple[tuple[date, date], ...] = ()  # earlier memberships (from, until) of someone who joined again
    pauses: tuple[tuple[date, date | None], ...] = ()  # when the membership rests (from, until; None: open)


@dataclass(frozen=True)
class Charge:
    payer_id: int | None  # who is debited; None: a family without payer (cannot be collected)
    family_id: int | None  # set when the fee is collected for a family
    member_ids: tuple[int, ...]  # whose fee it is
    department_id: int | None
    kind: Literal["person", "family"]
    category_id: int | None
    months: int  # those charged, with the resting ones when these cost something
    amount_cents: int
    # family charges: the family fee for its months, and what the members would pay alone (None: no person rate in
    # that scope); amount_cents is the lower one when `capped`
    family_cents: int = 0
    individual_cents: int | None = None
    capped: bool = False  # amount_cents is the individual sum (may be 0: a family capped to nothing)
    # the family fee is higher than the individual fees together, decided before rounding (capped or not)
    over_individual: bool = False
    resting: int = 0  # how many of `months` rest and are charged at the lower rate
    free: int = 0  # how many more months rest and cost nothing (not in `months`)


@dataclass
class Rates:
    """The rates in force on a day, for quick lookup."""

    person: dict[tuple[int | None, int | None], int] = field(default_factory=dict)
    family: dict[int | None, int] = field(default_factory=dict)

    @classmethod
    def on(cls, rates: list[Rate], day: date) -> "Rates":
        out = cls()
        for r in sorted((r for r in rates if r.valid_from <= day), key=lambda r: r.valid_from):
            if r.kind == "person":
                out.person[(r.department_id, r.category_id)] = r.amount_cents
            elif r.kind == "family":
                out.family[r.department_id] = r.amount_cents
        return out

    def for_person(self, department_id: int | None, category_id: int | None) -> int | None:
        """The category's rate, else the standard rate of that department (or base)."""
        if (department_id, category_id) in self.person:
            return self.person[(department_id, category_id)]
        return self.person.get((department_id, None))


def admission_amount(rates: list[Rate], department_id: int | None, category_id: int | None, day: date) -> int | None:
    """The admission fee for joining the club (None) or a department on `day`: the category's rate, else the
    standard one; None if the club has no such admission fee."""
    held: dict[int | None, Rate] = {}
    for r in rates:
        if r.kind == "admission" and r.department_id == department_id and r.valid_from <= day:
            if r.category_id in (category_id, None) and (r.category_id not in held
                                                          or held[r.category_id].valid_from < r.valid_from):
                held[r.category_id] = r
    rate = held.get(category_id) if category_id is not None and category_id in held else held.get(None)
    return rate.amount_cents if rate else None


def category_of(m: MemberFacts, categories: list[Category], day: date) -> int | None:
    if m.category_id is not None:
        return m.category_id
    if m.birth_date is None:
        return None
    age = age_on(m.birth_date, day)
    for c in categories:
        if c.age_from is None and c.age_to is None:
            continue
        if (c.age_from is None or age >= c.age_from) and (c.age_to is None or age <= c.age_to):
            return c.id
    return None


@dataclass(frozen=True)
class _Months:
    """The months somebody pays for: in full, and those that rest (charged at `percent`; when that is 0 they are
    `free` and only counted)."""

    full: frozenset[int] = frozenset()
    resting: frozenset[int] = frozenset()
    free: frozenset[int] = frozenset()

    def __or__(self, other: "_Months") -> "_Months":
        full = self.full | other.full
        return _Months(full, (self.resting | other.resting) - full, (self.free | other.free) - full)

    def rested(self, proration: Proration) -> tuple[int, int]:
        """What a charge says of its months: how many rest at the lower rate and how many for nothing. None of them
        when one month awake makes the whole period cost in full."""
        return (0, 0) if proration == "period" and self.full else (len(self.resting), len(self.free))

    def __len__(self) -> int:
        return len(self.full) + len(self.resting)

    def weight(self, proration: Proration, percent: int) -> int:
        """What they weigh, in hundredths of a month ("month") or of the period ("period")."""
        if proration == "period":
            return 100 if self.full else percent if self.resting else 0
        return len(self.full) * 100 + len(self.resting) * percent


def _prorated(rate: int, weight: int, period: Period, proration: Proration) -> int:
    whole = 100 if proration == "period" else period.months * 100
    return (rate * weight * 2 + whole) // (whole * 2)  # round half up, in cents


def charges(members: list[MemberFacts], rates: list[Rate], categories: list[Category],
            payers: dict[int, int | None], period: Period, proration: Proration,
            family_cap: bool = False, paused_percent: int = 0) -> list[Charge]:
    """Every fee of the period. `payers` maps a family to its paying member (None if not set). With `family_cap` a
    family pays at most what its members would pay alone in each scope. Resting months cost `paused_percent`.

    The rates in force on the first day of the period apply to the whole period."""
    table = Rates.on(rates, period.start)
    out: list[Charge] = []
    family_months: dict[tuple[int, int | None], tuple[_Months, list[int]]] = {}
    # per family and scope: each member's own rate there (None: no person rate) and what their months weigh
    alone: dict[tuple[int, int | None], list[tuple[int | None, int]]] = {}

    for m in members:
        if m.exempt:
            continue
        memberships: list[Span] = [(m.joined_on, m.left_on), *m.earlier]
        club = frozenset[int]().union(*(month_set(period, began, ended) for began, ended in memberships))
        if not club:
            continue
        rests = resting_months(period, memberships, m.pauses) if paused_percent < 100 else frozenset()
        category = category_of(m, categories, period.start)
        scopes: dict[int | None, frozenset[int]] = {None: club}
        for department, start, end in m.departments:
            stint = month_set(period, start, end) & club
            scopes[department] = scopes.get(department, frozenset()) | stint
        for dep, belongs in scopes.items():
            asleep = belongs & rests
            months = _Months(belongs - rests, asleep) if paused_percent else _Months(belongs - rests, free=asleep)
            if not len(months):
                continue
            weight = months.weight(proration, paused_percent)
            resting, free = months.rested(proration)
            if m.family_id is not None and dep in table.family:
                held, ids = family_months.get((m.family_id, dep), (_Months(), []))
                family_months[(m.family_id, dep)] = (held | months, [*ids, m.id])
                alone.setdefault((m.family_id, dep), []).append((table.for_person(dep, category), weight))
                continue
            rate = table.for_person(dep, category)
            if not rate:
                continue
            payer: int | None = payers.get(m.family_id) if m.family_id is not None else m.id
            out.append(Charge(payer, m.family_id, (m.id,), dep, "person", category, len(months),
                              _prorated(rate, weight, period, proration), resting=resting, free=free))

    for (family_id, scope), (months, ids) in sorted(family_months.items(), key=lambda kv: (kv[0][0], kv[0][1] or 0)):
        rate = table.family[scope]
        weight = months.weight(proration, paused_percent)
        resting, free = months.rested(proration)
        full = _prorated(rate, weight, period, proration)
        each = alone.get((family_id, scope), [])
        individual: int | None = None
        over = False
        if any(own is not None for own, _ in each):
            individual = sum(_prorated(own or 0, w, period, proration) for own, w in each)
            # compared before rounding (a family fee of 16.67 is not over 8.33 + 8.33 when both are a third of 50.00),
            # and only where the rounded amounts differ too
            over = sum((own or 0) * w for own, w in each) < rate * weight and individual < full
        capped = family_cap and over
        out.append(Charge(payers.get(family_id), family_id, tuple(ids), scope, "family", None, len(months),
                          individual if capped and individual is not None else full, full, individual, capped, over,
                          resting, free))
    # a family capped to nothing stays in the list (amount 0), so the run can say so
    return [c for c in out if c.amount_cents > 0 or c.capped]
