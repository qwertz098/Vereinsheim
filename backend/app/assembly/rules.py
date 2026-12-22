"""Pure rules of assemblies (no database; tested on their own): the latest day for an invitation, who may vote on
the meeting's day, quorum, majorities and elections. The statutes of the club decide; these rules carry out what the
board set in a body (no legal advice, decisions 2026-12-21).

- **Invitation deadline:** "at least N days before the meeting" is read the cautious way: N full days lie between
  the day the invitation goes out and the meeting's day, neither counted (§§ 187, 188 BGB by analogy); by post the
  days the letter travels come on top. Counted in calendar days of the club's time zone, so summer time does not
  shift a day. When the last day is a Saturday, Sunday or holiday, it moves to the working day before (setting).
- **Majorities:** of the votes cast; abstentions and invalid votes are not cast (§ 32 BGB as the courts read it),
  unless the body or the item says they count. "Absolute" is more than half of the votes present at the vote. A tie
  is no majority. Two thirds and three quarters are "at least".
"""

import math
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Literal

from ..dates import age_on

Majority = Literal["simple", "absolute", "two_thirds", "three_quarters"]
Outcome = Literal["adopted", "rejected"]


# --- the invitation's deadline ---------------------------------------------------------------------------------------

def easter(year: int) -> date:
    """Easter Sunday (Gregorian, anonymous algorithm)."""
    a, b, c = year % 19, year // 100, year % 100
    d, e = b // 4, b % 4
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = c // 4, c % 4
    m = (32 + 2 * e + 2 * i - h - k) % 7
    n = (a + 11 * h + 22 * m) // 451
    month, day = divmod(h + m - 7 * n + 114, 31)
    return date(year, month, day + 1)


def holidays_de(year: int) -> set[date]:
    """Public holidays in all of Germany."""
    e = easter(year)
    return {date(year, 1, 1), e - timedelta(days=2), e + timedelta(days=1), date(year, 5, 1), e + timedelta(days=39),
            e + timedelta(days=50), date(year, 10, 3), date(year, 12, 25), date(year, 12, 26)}


State = Literal["", "BW", "BY", "BE", "BB", "HB", "HH", "HE", "MV", "NI", "NW", "RP", "SL", "SN", "ST", "SH", "TH"]
# holidays in the whole of a state beside the nationwide ones: fixed days (month, day), Corpus Christi, the Day of
# Repentance; those of single municipalities (Assumption in parts of Bavaria) are the club's own days
_FIXED: dict[tuple[int, int], frozenset[str]] = {
    (1, 6): frozenset({"BW", "BY", "ST"}), (3, 8): frozenset({"BE", "MV"}), (8, 15): frozenset({"SL"}),
    (9, 20): frozenset({"TH"}), (11, 1): frozenset({"BW", "BY", "NW", "RP", "SL"}),
    (10, 31): frozenset({"BB", "HB", "HH", "MV", "NI", "SN", "ST", "SH", "TH"})}
_CORPUS_CHRISTI = frozenset({"BW", "BY", "HE", "NW", "RP", "SL"})


def holidays_state(year: int, state: str) -> set[date]:
    """The holidays of one German state that are not nationwide."""
    out = {date(year, *day) for day, states in _FIXED.items() if state in states}
    if state in _CORPUS_CHRISTI:
        out.add(easter(year) + timedelta(days=60))
    if state == "SN":  # the Wednesday before 23 November
        out.add(date(year, 11, 22) - timedelta(days=(date(year, 11, 22).weekday() - 2) % 7))
    return out


def is_workday(day: date, extra: set[date], national: bool, state: str = "") -> bool:
    return day.weekday() < 5 and day not in extra and not (national and day in holidays_de(day.year)) \
        and day not in holidays_state(day.year, state)


def latest_invite_day(meeting: date, days: int, *, post_days: int = 0, workday: bool = True,
                      extra_holidays: set[date] | None = None, national_holidays: bool = True,
                      state: str = "") -> date:
    """The last day an invitation may go out: `days` full days (plus `post_days` for a letter) between it and the
    meeting; moved to the working day before when it falls on a weekend or holiday (`workday`)."""
    last = meeting - timedelta(days=days + post_days + (1 if days or post_days else 0))
    if workday:
        extra = extra_holidays or set()
        while not is_workday(last, extra, national_holidays, state):
            last -= timedelta(days=1)
    return last


def motion_deadline(meeting: date, days: int) -> date | None:
    """Motions must be in by this day (inclusive); none without a deadline."""
    return meeting - timedelta(days=days) if days else None


# --- who may vote ----------------------------------------------------------------------------------------------------

Right = Literal["vote", "guardian", "too_young", "too_old", "too_new", "inactive", "paused"]


@dataclass(frozen=True)
class Rules:
    min_age: int | None = None
    max_age: int | None = None
    min_months: int = 0
    active_only: bool = False
    paused_vote: bool = False
    minors: Literal["none", "guardians_invited", "guardians_vote"] = "none"


def months_between(start: date, day: date) -> int:
    """Whole months from `start` to `day` (a member who joined on 31 January has one month on 28/29 February)."""
    months = (day.year - start.year) * 12 + day.month - start.month
    if day.day < start.day and not _last_of_month(day):
        months -= 1
    return max(months, 0)


def _last_of_month(day: date) -> bool:
    return (day + timedelta(days=1)).month != day.month


def voting_right(rules: Rules, day: date, *, birth: date | None, joined: date, active: bool,
                 paused: bool = False) -> Right:
    """The right of one member of the body's circle on the meeting's day. Without a birth date the age is unknown:
    the member counts as old enough (and too young for nothing); the list shows who lacks one. "paused": only the
    resting membership keeps them from voting (they are invited all the same, Kristian 2026-12-22)."""
    if rules.active_only and not active:
        return "inactive"
    if rules.min_months and months_between(joined, day) < rules.min_months:
        return "too_new"
    age = age_on(birth, day) if birth else None
    if age is not None and rules.max_age is not None and age > rules.max_age:
        return "too_old"
    if age is not None and rules.min_age is not None and age < rules.min_age:
        if rules.minors != "guardians_vote":
            return "too_young"
        return "paused" if paused and not rules.paused_vote else "guardian"
    return "paused" if paused and not rules.paused_vote else "vote"


def guardians_invited(rules: Rules, day: date, birth: date | None) -> bool:
    """Guardians get the invitation too (no vote of their own): members under 18 with "guardians_invited"."""
    return rules.minors == "guardians_invited" and birth is not None and age_on(birth, day) < 18


# --- quorum ----------------------------------------------------------------------------------------------------------

def quorum_needed(kind: str, value: int, entitled: int) -> int:
    """Votes that must be present: none, a fixed number, or a share in percent of those entitled (rounded up)."""
    if kind == "count":
        return value
    if kind == "percent":
        return math.ceil(entitled * value / 100)
    return 0


# --- majorities ------------------------------------------------------------------------------------------------------

def cast(yes: int, no: int, abstain: int, abstentions_count: bool) -> int:
    return yes + no + (abstain if abstentions_count else 0)


def passes(majority: str, votes: int, cast_votes: int, present: int) -> bool:
    """Whether `votes` (for a motion or a candidate) reach the majority of `cast_votes` (or of `present` for the
    absolute majority). No votes cast: nothing passes."""
    if votes <= 0:
        return False
    if majority == "absolute":
        return votes * 2 > (present or cast_votes)
    if majority == "two_thirds":
        return votes * 3 >= cast_votes * 2
    if majority == "three_quarters":
        return votes * 4 >= cast_votes * 3
    return votes * 2 > cast_votes


def decide(majority: str, yes: int, no: int, abstain: int, *, present: int = 0,
           abstentions_count: bool = False) -> Outcome:
    """A motion: adopted when the yes votes reach the majority; a tie is rejected."""
    return "adopted" if passes(majority, yes, cast(yes, no, abstain, abstentions_count), present) else "rejected"


@dataclass(frozen=True)
class Election:
    elected: list[int]  # candidates' ids, best first
    tied: list[int]  # tied for the last seat(s): a further ballot decides
    outcome: Literal["elected", "tie", "none"]


def elect(votes: dict[int, int], seats: int, majority: str, *, no: int = 0, abstain: int = 0,
          ballots: int | None = None, present: int = 0, abstentions_count: bool = False) -> Election:
    """An election for `seats` places. `votes` per candidate id; `no` the votes against a single candidate;
    `ballots` the valid ballots (with abstentions; left out: one vote per ballot, so the sum of all). A candidate
    needs more votes than `no` (simple) or the majority of the votes cast (`ballots` without abstentions unless they
    count), and must be among the first `seats`; equal votes at the last seat elect nobody for it."""
    total = ballots if ballots is not None else sum(votes.values()) + no + abstain
    cast_votes = total - (0 if abstentions_count else abstain)
    if majority == "simple":
        ok = {c: v for c, v in votes.items() if v > 0 and v > no}
    else:
        ok = {c: v for c, v in votes.items() if passes(majority, v, cast_votes, present)}
    ranked = sorted(ok, key=lambda c: (-ok[c], c))
    if not ranked:
        return Election([], [], "none")
    if len(ranked) <= seats:
        return Election(ranked, [], "elected")
    cut = ok[ranked[seats - 1]]
    if ok[ranked[seats]] != cut:
        return Election(ranked[:seats], [], "elected")
    above = [c for c in ranked if ok[c] > cut]
    tied = [c for c in ranked if ok[c] == cut]
    return Election(above, tied, "tie")


def term_end(start: date, years: int) -> date | None:
    """The planned end of a term of `years` (the day before the same date `years` later); None: open-ended."""
    if years <= 0:
        return None
    try:
        same = start.replace(year=start.year + years)
    except ValueError:  # 29 February
        same = start.replace(year=start.year + years, day=28) + timedelta(days=1)
    return same - timedelta(days=1)
