"""Rules of the coach payments, shared by the commands: settings, periods, rates with their inheritance, the draft of a
period computed from the attendance lists, the yearly allowances, and what happens on a currency change, a final
deletion and the daily job.

What is paid (decisions 2026-12-21): every session of the period that was held (not cancelled), for each person
entered as present in the role coach or helper (the role of the day's entry: one entry per person and session, so a
person who is coach and helper of a group is paid once, as coach), on a day the person was a member of the club. A
session a coach added on the phone (not in the plan) counts only once the board has confirmed it. Sessions of
people deleted for good are not paid (they have no account any more); the draft says how many there are.

Rates: per session or per hour, for coaches and helpers apart, valid from a day on; the club's, overridden by the
department's, the group's and the person's (the most specific one that has a rate on the day wins). Per hour the
amount of a session is its wall-clock length times the rate, rounded half up to the currency's minor unit, per
session."""

import json
import xml.etree.ElementTree as ET
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Literal

from pydantic import BaseModel, Field
from sqlalchemy import or_, select, text
from sqlalchemy.orm import Session

from .. import archive, filestore, modules, money
from .. import settings as club_settings
from ..attendance import plan
from ..attendance.core import COACH_ACTOR
from ..attendance.models import AttEntry, AttSession
from ..commands import CommandError, Context
from ..dates import today
from ..models import Member, SportGroup, StoredFile, utcnow
from .models import CpConfirmation, CpCorrection, CpDeclaration, CpItem, CpPerson, CpRate, CpRun

MODULE = "coachpay"
KEY = "coachpay"
LEAD = ("coach", "helper")

# What other modules show with a person here (qualifications: their valid coaching licences, so a "licensed" rate can
# be checked): each hook maps member ids to short labels; registered on import, read only, nothing else depends on it.
PERSON_LABELS: list[Callable[[Session, set[int]], dict[int, list[str]]]] = []


def labels_of(s: Session, ids: set[int]) -> dict[int, list[str]]:
    out: dict[int, list[str]] = {}
    for hook in PERSON_LABELS:
        for mid, labels in hook(s, ids).items():
            out.setdefault(mid, []).extend(labels)
    return out
Period = Literal["month", "quarter", "half", "year"]
MONTHS: dict[str, int] = {"month": 1, "quarter": 3, "half": 6, "year": 12}
Allowance = Literal["uel", "ehrenamt", "none"]

# The yearly allowances of German tax law as shipped defaults (euros, in cents), by the first year they apply: § 3
# Nr. 26 EStG (Übungsleiterpauschale) and Nr. 26a (Ehrenamtspauschale). 2026: Steueränderungsgesetz 2025 (Bundesrat
# 19.12.2025). Clubs enter other years or corrections in the table (cp_allowance); other currencies get no defaults.
DEFAULT_ALLOWANCES: list[tuple[int, dict[str, int]]] = [
    (2013, {"uel": 240000, "ehrenamt": 72000}),
    (2021, {"uel": 300000, "ehrenamt": 84000}),
    (2026, {"uel": 330000, "ehrenamt": 96000}),
]


class CoachPaySettings(BaseModel):
    period: Period = "quarter"
    # the account the club pays from; empty: the club's account of the fee settings
    payer_name: str = ""
    payer_iban: str = ""
    payer_bic: str = ""
    remittance: str = "{club} {period}"  # placeholders: club, period, name
    warn_percent: int = Field(default=90, ge=1, le=100)  # warn when a payment reaches this share of the allowance


def load_settings(s: Session) -> CoachPaySettings:
    return club_settings.load(s, KEY, CoachPaySettings)


def require(ctx: Context) -> None:
    modules.require(ctx, MODULE)


# --- periods ---------------------------------------------------------------------------------------------------------

def period_of(day: date, kind: str) -> tuple[date, date]:
    """The calendar period (month, quarter, half-year, year) that holds `day`."""
    months = MONTHS[kind]
    first_month = (day.month - 1) // months * months + 1
    start = date(day.year, first_month, 1)
    end_month = first_month + months
    end = date(day.year + 1, 1, 1) if end_month > 12 else date(day.year, end_month, 1)
    return start, end - timedelta(days=1)


def period_label(start: str, end: str) -> str:
    """A short, language-free name of a period for the bank statement: 2026-05, 2026-Q2, 2026-H1, 2026, or the days."""
    a, b = date.fromisoformat(start), date.fromisoformat(end)
    months = (b.year - a.year) * 12 + b.month - a.month + 1
    if a.day != 1 or (b + timedelta(days=1)).day != 1:
        return f"{start}..{end}"
    if months == 1:
        return start[:7]
    if months == 3 and a.month in (1, 4, 7, 10):
        return f"{a.year}-Q{(a.month - 1) // 3 + 1}"
    if months == 6 and a.month in (1, 7):
        return f"{a.year}-H{1 if a.month == 1 else 2}"
    if months == 12 and a.month == 1:
        return str(a.year)
    return f"{start}..{end}"


# --- rates -----------------------------------------------------------------------------------------------------------

RateKey = tuple[str, int, str]  # scope, scope_id, role


def rate_book(s: Session) -> dict[RateKey, list[CpRate]]:
    book: dict[RateKey, list[CpRate]] = {}
    for r in s.scalars(select(CpRate).order_by(CpRate.valid_from)):
        book.setdefault((r.scope, r.scope_id, r.role), []).append(r)
    return book


def resolve_rate(book: dict[RateKey, list[CpRate]], role: str, day: str, member_id: int, group_id: int,
                 department_id: int | None) -> CpRate | None:
    """The rate of a person in a role on a day: the person's, else the group's, the department's, the club's; within
    a scope the newest that is valid on the day."""
    for scope, sid in (("member", member_id), ("group", group_id), ("department", department_id), ("club", 0)):
        if sid is None:
            continue
        valid = [r for r in book.get((scope, sid, role), []) if r.valid_from <= day]
        if valid:
            return valid[-1]
    return None


def session_amount(unit: str, rate: int, minutes: int) -> int:
    """Per session the rate; per hour the rate times the session's length, rounded half up (per session)."""
    if unit == "session":
        return rate
    return (2 * rate * minutes + 60) // 120


# --- the allowances --------------------------------------------------------------------------------------------------

def default_allowance(year: int, kind: str, currency: str) -> int | None:
    if currency != "EUR":
        return None
    found = None
    for first, amounts in DEFAULT_ALLOWANCES:
        if year >= first:
            found = amounts.get(kind)
    return found


def allowance_limit(s: Session, year: int, kind: str) -> int | None:
    """The yearly amount of an allowance: as entered in the table, else the shipped default (euro clubs only)."""
    if kind not in ("uel", "ehrenamt"):
        return None
    from .models import CpAllowance

    row = s.get(CpAllowance, (year, kind))
    if row is not None:
        return row.amount
    return default_allowance(year, kind, club_settings.currency(s))


def allowance_of(s: Session, member_ids: Iterable[int]) -> dict[int, str]:
    ids = list(member_ids)
    chosen = {p.member_id: p.allowance for p in s.scalars(select(CpPerson).where(CpPerson.member_id.in_(ids)))}
    return {mid: chosen.get(mid, "uel") for mid in ids}


def used_in_year(s: Session, member_ids: Iterable[int], year: int, but_run: int | None = None) -> dict[int, int]:
    """What final runs paid each person in `year` (the year of the runs' pay day), without run `but_run`."""
    ids = list(member_ids)
    out = dict.fromkeys(ids, 0)
    q = select(CpItem.member_id, CpItem.amount).join(CpRun).where(
        CpRun.status == "final", CpItem.allowance_year == year, CpItem.member_id.in_(ids))
    if but_run is not None:
        q = q.where(CpRun.id != but_run)
    for mid, amount in s.execute(q).all():
        if mid is not None:
            out[mid] = out.get(mid, 0) + amount
    return out


def declared(s: Session, member_ids: Iterable[int], year: int) -> set[int]:
    return set(s.scalars(select(CpDeclaration.member_id).where(CpDeclaration.member_id.in_(list(member_ids)),
                                                               CpDeclaration.year == year)))


def next_pay_day(day: date | None = None) -> date:
    """The default pay day: the next TARGET business day after `day` (today), when banks execute transfers."""
    from ..sepa import add_target_days

    return add_target_days(day or today(), 1)


def planned_pay_day(run: CpRun) -> date:
    """The day a run is paid: its pay day once final; for a draft the next TARGET day after the period's end (or
    after today, if later)."""
    if run.pay_on:
        return date.fromisoformat(run.pay_on)
    return next_pay_day(max(today(), date.fromisoformat(run.period_end)))


# --- membership on a day ---------------------------------------------------------------------------------------------

def has_own_payments(s: Session, member_id: int, since_year: int) -> bool:
    """Sessions led (present as coach or helper) or settlements from `since_year` on: a former coach still sees
    their payments on the coach link."""
    first = f"{since_year}-01-01"
    led = s.scalar(select(AttEntry.id).join(AttSession).where(
        AttEntry.member_id == member_id, AttEntry.role.in_(LEAD), AttEntry.status == "present",
        AttSession.day >= first).limit(1))
    paid = s.scalar(select(CpItem.id).join(CpRun).where(CpItem.member_id == member_id, CpRun.status != "draft",
                                                        CpRun.period_end >= first).limit(1))
    return led is not None or paid is not None


def member_on(m: Member, day: str) -> bool:
    """A member on `day`, in the current membership or an earlier one (someone who joined again)."""
    if m.withdrawn_on is None and m.joined_on <= day and (m.left_on is None or m.left_on >= day):
        return True
    return any(e.joined_on <= day <= e.left_on for e in m.earlier)


# --- the draft of a period -------------------------------------------------------------------------------------------

def needs_confirmation(rec: AttSession) -> bool:
    """Added on a coach's phone, not in the plan (decisions 2026-12-21, attendance review finding 8)."""
    return rec.schedule_id is None and rec.created_by.startswith(COACH_ACTOR)


def length(rec: AttSession) -> int:
    """The session's minutes; equal start and end (refused when saving, but never trusted) count 0, not 24 hours."""
    if rec.start_time == rec.end_time:
        return 0
    return plan.minutes(rec.start_time, rec.end_time)


def session_leaders(s: Session, session_ids: Iterable[int]) -> dict[int, list[int]]:
    """Member ids entered as present coach or helper, per session (sorted)."""
    out: dict[int, list[int]] = {}
    for sid, mid in s.execute(select(AttEntry.session_id, AttEntry.member_id).where(
            AttEntry.session_id.in_(list(session_ids)), AttEntry.role.in_(LEAD), AttEntry.status == "present",
            AttEntry.member_id.is_not(None))).all():
        if mid is not None:
            out.setdefault(sid, []).append(mid)
    return {k: sorted(v) for k, v in out.items()}


def confirmation_state(c: CpConfirmation | None, rec: AttSession, leaders: list[int]) -> str:
    """open | confirmed | rejected | changed (confirmed or rejected for another length or other leaders: decide
    again)."""
    if c is None:
        return "open"
    if c.minutes != length(rec) or json.loads(c.leaders or "[]") != leaders:
        return "changed"
    return c.state


@dataclass
class Line:
    session_id: int
    day: str
    group_id: int
    group: str
    start_time: str
    end_time: str
    role: str
    minutes: int
    unit: str  # session | hour | "" (no rate)
    rate: int
    rate_id: int | None
    amount: int
    added_by_coach: bool
    late: bool  # of an earlier, settled period: entered or confirmed after its run was final

    def dump(self) -> dict[str, object]:
        return dict(self.__dict__)


@dataclass
class Person:
    member_id: int
    name: str
    lines: list[Line] = field(default_factory=list)
    corrections: int = 0
    fixes: list[dict[str, object]] = field(default_factory=list)


@dataclass
class Draft:
    people: dict[int, Person]
    waiting: int = 0  # sessions added by coaches not confirmed yet (or changed since)
    rejected: int = 0
    deleted: int = 0  # sessions of people deleted for good (not paid)
    outside: list[tuple[str, str]] = field(default_factory=list)  # (person, day): no member that day, not paid
    no_rate: int = 0
    late: int = 0  # lines carried from settled periods


def paid_pairs(s: Session) -> set[tuple[int, int]]:
    """(session, member) that final runs paid."""
    out: set[tuple[int, int]] = set()
    for mid, lines in s.execute(select(CpItem.member_id, CpItem.lines).join(CpRun).where(
            CpRun.status == "final", CpItem.member_id.is_not(None))).all():
        if mid is not None:
            out |= {(int(x["session_id"]), mid) for x in json.loads(lines)}
    return out


def _closed(s: Session, before: str) -> list[tuple[str, str]]:
    """Periods before `before` that a final run settled."""
    return [(a, min(b, before)) for a, b in s.execute(select(CpRun.period_start, CpRun.period_end).where(
        CpRun.status == "final", CpRun.period_start < before)).all()]


def compute(s: Session, start: str, end: str, run_id: int | None) -> Draft:
    """What the period pays, person by person, from the attendance lists, the confirmations and the rates, plus the
    corrections of run `run_id`. Sessions of earlier periods that a final run settled but did not pay (entered or
    confirmed later, sent late by a phone's queue) come along as lines of their own with their date. Reads only; the
    same input gives the same draft."""
    closed = _closed(s, start)
    in_period = (AttSession.day >= start) & (AttSession.day <= end)
    late_days = [(AttSession.day >= a) & (AttSession.day <= b) & (AttSession.day < start) for a, b in closed]
    rows = s.execute(
        select(AttEntry.member_id, AttEntry.role, AttSession)
        .join(AttSession, AttEntry.session_id == AttSession.id)
        .where(AttEntry.role.in_(LEAD), AttEntry.status == "present", AttSession.cancelled.is_(False),
               or_(in_period, *late_days))
        .order_by(AttSession.day, AttSession.start_time, AttSession.id)).all()
    paid = paid_pairs(s) if closed else set()
    rows = [r for r in rows if r[2].day >= start or (r[0] is not None and (r[2].id, r[0]) not in paid)]
    added = {r[2].id: r[2] for r in rows if needs_confirmation(r[2])}
    decided = {c.session_id: c for c in s.scalars(select(CpConfirmation).where(
        CpConfirmation.session_id.in_(list(added))))}
    leaders = session_leaders(s, added)
    states = {sid: confirmation_state(decided.get(sid), rec, leaders.get(sid, [])) for sid, rec in added.items()}
    member_ids = {r[0] for r in rows if r[0] is not None}
    corrections: list[CpCorrection] = list(s.scalars(select(CpCorrection).where(CpCorrection.run_id == run_id)
                                                     .order_by(CpCorrection.id))) if run_id is not None else []
    member_ids |= {c.member_id for c in corrections if c.member_id is not None}
    members = {m.id: m for m in s.scalars(select(Member).where(Member.id.in_(member_ids)))}
    groups = {g.id: g for g in s.scalars(select(SportGroup))}
    book = rate_book(s)
    draft = Draft(people={})
    waiting: set[int] = set()
    rejected: set[int] = set()
    for member_id, role, rec in rows:
        if rec.id in states and states[rec.id] != "confirmed":
            (rejected if states[rec.id] == "rejected" else waiting).add(rec.id)
            continue
        if member_id is None:
            draft.deleted += 1
            continue
        m = members[member_id]
        if not member_on(m, rec.day):
            draft.outside.append((f"{m.first_name} {m.last_name}", rec.day))
            continue
        g = groups.get(rec.group_id)
        minutes = length(rec)
        rate = resolve_rate(book, role, rec.day, member_id, rec.group_id, g.department_id if g else None)
        if rate is None:
            draft.no_rate += 1
        late = rec.day < start
        draft.late += late
        line = Line(session_id=rec.id, day=rec.day, group_id=rec.group_id, group=g.name if g else "",
                    start_time=rec.start_time, end_time=rec.end_time, role=role, minutes=minutes,
                    unit=rate.unit if rate else "", rate=rate.amount if rate else 0, rate_id=rate.id if rate else None,
                    amount=session_amount(rate.unit, rate.amount, minutes) if rate else 0,
                    added_by_coach=needs_confirmation(rec), late=late)
        person = draft.people.setdefault(member_id, Person(member_id, f"{m.first_name} {m.last_name}"))
        person.lines.append(line)
    for c in corrections:
        if c.member_id is None or c.member_id not in members:
            continue
        m = members[c.member_id]
        person = draft.people.setdefault(c.member_id, Person(c.member_id, f"{m.first_name} {m.last_name}"))
        person.corrections += c.amount
        person.fixes.append({"id": c.id, "amount": c.amount, "reason": c.reason, "created_at": c.created_at})
    draft.waiting, draft.rejected = len(waiting), len(rejected)
    return draft


def write_draft(s: Session, run: CpRun) -> Draft:
    """Compute the run again and replace its items (idempotent: the same attendance gives the same items)."""
    if run.status != "draft":
        raise CommandError("cp_run_not_draft", 409)
    draft = compute(s, run.period_start, run.period_end, run.id)
    for old in s.scalars(select(CpItem).where(CpItem.run_id == run.id)):
        s.delete(old)
    s.flush()
    year = planned_pay_day(run).year
    kinds = allowance_of(s, draft.people)
    used = used_in_year(s, draft.people, year, but_run=run.id)
    total = 0
    for mid, p in sorted(draft.people.items(), key=lambda kv: kv[1].name.casefold()):
        earned = sum(x.amount for x in p.lines)
        kind = kinds[mid]
        item = CpItem(run_id=run.id, member_id=mid, name=p.name, sessions=len(p.lines),
                      minutes=sum(x.minutes for x in p.lines), earned=earned, corrections=p.corrections,
                      amount=earned + p.corrections, allowance=kind, allowance_year=year,
                      allowance_limit=allowance_limit(s, year, kind), allowance_before=used.get(mid, 0),
                      lines=json.dumps([x.dump() for x in p.lines], ensure_ascii=False),
                      fixes=json.dumps(p.fixes, ensure_ascii=False))
        s.add(item)
        total += item.amount
    run.total = total
    run.computed_at = utcnow()
    run.currency = club_settings.currency(s)
    s.flush()
    return draft


def check_of(items: Iterable[CpItem]) -> str:
    """A short hash of who gets what: finalizing refuses when it is not the one the caller saw."""
    import hashlib

    pairs = sorted((i.member_id or 0, i.amount) for i in items)
    return hashlib.sha256(json.dumps(pairs).encode()).hexdigest()[:16]


def set_allowance(s: Session, run: CpRun, items: list[CpItem], year: int) -> None:
    """The allowance figures of the items for `year` (what other final runs paid then, the year's amount)."""
    used = used_in_year(s, [i.member_id for i in items if i.member_id is not None], year, but_run=run.id)
    for i in items:
        i.allowance_year = year
        i.allowance_before = used.get(i.member_id or 0, 0)
        i.allowance_limit = allowance_limit(s, year, i.allowance)


def over_allowance(i: CpItem) -> bool:
    return i.allowance in ("uel", "ehrenamt") and i.allowance_limit is not None and i.amount > 0 \
        and i.allowance_before + i.amount > i.allowance_limit


def paid_session_ids(s: Session, session_ids: Iterable[int]) -> set[int]:
    """Sessions that a final run paid (their confirmation can no longer change)."""
    ids = list(session_ids)
    if not ids:
        return set()
    rows = s.execute(text(
        "SELECT DISTINCT CAST(json_extract(j.value, '$.session_id') AS INTEGER) FROM cp_item i "
        "JOIN cp_run r ON r.id = i.run_id, json_each(i.lines) j WHERE r.status = 'final' "
        "AND json_extract(j.value, '$.session_id') IN (SELECT value FROM json_each(:ids))"),
        {"ids": json.dumps(ids)})
    return {int(r[0]) for r in rows}


def used_rate_ids(s: Session) -> set[int]:
    """Rates that final runs used: they stay as they are (history). A cancelled run paid nothing."""
    rows = s.execute(text(
        "SELECT DISTINCT CAST(json_extract(j.value, '$.rate_id') AS INTEGER) FROM cp_item i "
        "JOIN cp_run r ON r.id = i.run_id, json_each(i.lines) j WHERE r.status = 'final' "
        "AND json_extract(j.value, '$.rate_id') IS NOT NULL"))
    return {int(r[0]) for r in rows}


def overlapping(s: Session, start: str, end: str, but: int | None = None) -> CpRun | None:
    q = select(CpRun).where(CpRun.status != "cancelled", CpRun.period_start <= end, CpRun.period_end >= start)
    if but is not None:
        q = q.where(CpRun.id != but)
    return s.scalar(q.limit(1))


def recompute_drafts(s: Session) -> None:
    for run in s.scalars(select(CpRun).where(CpRun.status == "draft")):
        write_draft(s, run)


# --- currency, deletion, retention -----------------------------------------------------------------------------------

@club_settings.on_currency_change
def currency_changing(s: Session, old: str, new: str) -> None:
    """The club's currency changes: refused once a run was made final (paid in the old one); otherwise rates and the
    allowance table move to the new minor unit and drafts are computed again."""
    from .models import CpAllowance

    if s.scalar(select(CpRun.id).where(CpRun.status != "draft").limit(1)) is not None:
        raise CommandError("cp_currency_locked", 409, old)
    if money.minor_units(old) != money.minor_units(new):
        for r in s.scalars(select(CpRate)):
            r.amount = money.convert(r.amount, old, new)
        for a in s.scalars(select(CpAllowance)):
            a.amount = money.convert(a.amount, old, new)
    for run in s.scalars(select(CpRun).where(CpRun.status == "draft")):
        run.currency = new  # computed again by the next look (the stored setting changes after the hooks)


@archive.on_deletable
def check_deletable(s: Session, member_id: int) -> None:
    """Refused while a draft run holds the member (settle or delete the draft first)."""
    held = s.scalar(select(CpRun.id).join(CpItem).where(CpRun.status == "draft", CpItem.member_id == member_id)
                    .limit(1)) or s.scalar(select(CpRun.id).join(CpCorrection).where(
                        CpRun.status == "draft", CpCorrection.member_id == member_id).limit(1))
    if held is not None:
        raise CommandError("cp_delete_in_draft", 409, held)


@archive.on_forget
def forget_member(s: Session, member_id: int) -> None:
    """A member is deleted for good: refused while a draft run holds them (settle or correct it first); in final and
    cancelled runs the items keep the name until the run's own retention ends (bookkeeping, like fee runs); the
    person's rates go. A declaration a final run relied on stays as a voucher (without the person) until that run's
    retention ends; others go with their file."""
    check_deletable(s, member_id)  # also checked by archive.check_deletable first
    for item in s.scalars(select(CpItem).where(CpItem.member_id == member_id)):
        item.forgotten = json.dumps({"member": True})
    for r in s.scalars(select(CpRate).where(CpRate.scope == "member", CpRate.scope_id == member_id)):
        s.delete(r)
    years = archive.load(s).retention_years
    for d in s.scalars(select(CpDeclaration).where(CpDeclaration.member_id == member_id)):
        until = [retention_until(run, years) for run in relying_runs(s, member_id, d.year)]
        if until:
            d.keep_until = max(until).isoformat()
        else:
            _drop_declaration(s, d)


def relying_runs(s: Session, member_id: int, year: int) -> list[CpRun]:
    """Final runs that paid the person under an allowance in `year`: they relied on the year's declaration."""
    return list(s.scalars(select(CpRun).join(CpItem).where(
        CpRun.status == "final", CpItem.member_id == member_id, CpItem.allowance_year == year,
        CpItem.allowance.in_(("uel", "ehrenamt")), CpItem.amount > 0)))


def _drop_declaration(s: Session, d: CpDeclaration) -> None:
    f = s.get(StoredFile, d.file_id) if d.file_id else None
    s.delete(d)
    s.flush()
    if f is not None:
        filestore.delete(s, f)


DELETED_NAME = "(geloeschte Person / deleted person)"


def retention_until(run: CpRun, years: int) -> date:
    end = max(run.period_end, (run.finalized_at or "")[:10])
    return date(int(end[:4]) + years, 12, 31)


def anonymise_due(s: Session, years: int, day: date) -> int:
    """Items of people deleted for good, in runs whose retention is over: name, payee, account snapshot, IBAN hint and
    the reasons of their corrections go, and the run's cancel reason; in the transfer file the payee's name, IBAN
    (country and zeros: the file stays valid) and purpose. Amounts stay. Declarations kept as vouchers go once their
    day has passed."""
    done = 0
    by_run: dict[int, list[CpItem]] = {}
    for item in s.scalars(select(CpItem).where(CpItem.forgotten != "{}")):
        by_run.setdefault(item.run_id, []).append(item)
    for run_id, items in by_run.items():
        run = s.get(CpRun, run_id)
        if run is None or retention_until(run, years) >= day:
            continue
        ids = {i.end_to_end_id for i in items if i.end_to_end_id}
        if ids and run.file_id is not None:
            _anonymise_file(s, run, ids)
        for item in items:
            fixes = json.loads(item.fixes or "[]")
            for c in s.scalars(select(CpCorrection).where(CpCorrection.id.in_([f["id"] for f in fixes]))):
                c.reason = "-"
            item.fixes = json.dumps([{**f, "reason": ""} for f in fixes])
            item.name, item.payee_name, item.iban_hint, item.forgotten = "", "", "", "{}"
            item.account_enc, item.bic = "", ""
            done += 1
        run.cancel_reason = ""
    for d in s.scalars(select(CpDeclaration).where(CpDeclaration.member_id.is_(None),
                                                   CpDeclaration.keep_until < day.isoformat())):
        _drop_declaration(s, d)
    return done


def _anonymise_file(s: Session, run: CpRun, end_to_end: set[str]) -> None:
    from ..sepa_transfer import NS

    row = s.get(StoredFile, run.file_id)
    if row is None:
        return
    ET.register_namespace("", NS)
    root = ET.fromstring(filestore.read(row))  # noqa: S314 - our own file, written by sepa_transfer.py
    q = f"{{{NS}}}"
    for tx in root.iter(f"{q}CdtTrfTxInf"):
        e2e = tx.find(f"{q}PmtId/{q}EndToEndId")
        if e2e is None or e2e.text not in end_to_end:
            continue
        creditor = tx.find(f"{q}Cdtr")
        if creditor is not None:
            name = creditor.find(f"{q}Nm")
            if name is not None:
                name.text = DELETED_NAME
            address = creditor.find(f"{q}PstlAdr")
            if address is not None:
                creditor.remove(address)
        account = tx.find(f"{q}CdtrAcct/{q}Id/{q}IBAN")
        if account is not None and account.text:
            account.text = account.text[:2] + "0" * (len(account.text) - 2)
        purpose = tx.find(f"{q}RmtInf/{q}Ustrd")
        if purpose is not None:
            purpose.text = DELETED_NAME
    ET.indent(root)
    data = ET.tostring(root, encoding="UTF-8", xml_declaration=True)
    new = filestore.store().save(s, row.name, row.media_type, data, encrypt=row.encrypted, owner=row.owner)
    run.file_id = new.id
    s.flush()
    filestore.delete(s, row)


@archive.on_daily
def daily(s: Session, years: int, day: date) -> None:
    anonymise_due(s, years, day)
