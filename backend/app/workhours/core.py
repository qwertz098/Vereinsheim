"""Rules of the work hours with the database: settings, who owes what in a year (`rules.py` does the counting),
closed years, the shifts' places and waiting lists, the archive's and the currency's hooks."""

from collections.abc import Collection, Mapping
from datetime import date, datetime, timedelta

from pydantic import BaseModel, Field
from sqlalchemy import delete, func, select, update
from sqlalchemy.orm import Session

from .. import archive, fees, links, modules, money
from .. import settings as club_settings
from ..commands import CommandError, Context
from ..dates import parse, today, wall_clock
from ..models import Family, FeeCategory, Member, MemberFee, MemberPause, MemberPeriod
from . import rules
from .models import WhBooking, WhCharge, WhChargePerson, WhClose, WhExemption, WhSignup, WhSlot, WhTask

MODULE = "workhours"
KEY = "workhours"
LINK_KIND = "helper"
LINK_PATH = "/helper"


class WorkSettings(BaseModel):
    minutes: int = Field(default=600, ge=0, le=100 * 60)  # owed per member and year
    age_from: int | None = 18
    age_to: int | None = None
    category_minutes: dict[str, int] = Field(default_factory=dict)  # fee category id -> minutes per year
    fee_exempt_free: bool = True  # members exempt from fees (honorary members) owe no hours
    family: bool = True  # a family does its hours together
    family_cap: int | None = None  # minutes a family owes at most
    paused_free: bool = True  # no hours for months in which the membership rests
    prorate: bool = True  # who joins or leaves within the year owes for their months
    rate: int = 1500  # per missing hour, minor units of the club's currency
    cancel_hours: int = 24  # members cancel through their link until this many hours before a shift
    report_hours: bool = True  # members report hours they did through their link (the board or the lead confirms)
    link_days: int = 365  # how long a new helper link works


def load(s: Session) -> WorkSettings:
    return club_settings.load(s, KEY, WorkSettings)


def require(ctx: Context) -> None:
    modules.require(ctx, MODULE)


def rules_of(cfg: WorkSettings) -> rules.Rules:
    return rules.Rules(minutes=cfg.minutes, age_from=cfg.age_from, age_to=cfg.age_to,
                       category_minutes={int(k): v for k, v in cfg.category_minutes.items() if k.isdigit()},
                       fee_exempt_free=cfg.fee_exempt_free, family=cfg.family, family_cap=cfg.family_cap,
                       prorate=cfg.prorate, paused_free=cfg.paused_free)


def name(m: Member | None) -> str:
    return f"{m.first_name} {m.last_name}" if m is not None else ""


def hours(minutes: int) -> str:
    """Minutes as h:mm (the PDFs and files; the web app shows its own)."""
    sign = "-" if minutes < 0 else ""
    minutes = abs(minutes)
    return f"{sign}{minutes // 60}:{minutes % 60:02d}"


# --- who owes what ----------------------------------------------------------------------------------------------------

def people(s: Session, year: int, ids: Collection[int] | None = None) -> list[rules.Person]:
    """Everyone who was a member on a day of `year`, not archived (archived former members are hidden everywhere);
    with `ids` only those of them (the helper link asks for one family, not for the club)."""
    first, last = f"{year}-01-01", f"{year}-12-31"
    earlier: dict[int, list[tuple[date, date | None]]] = {}
    past = select(MemberPeriod.member_id, MemberPeriod.joined_on, MemberPeriod.left_on).where(
        MemberPeriod.joined_on <= last, MemberPeriod.left_on >= first)
    now = select(Member).where(Member.archived_on.is_(None), Member.withdrawn_on.is_(None), Member.joined_on <= last,
                               (Member.left_on.is_(None)) | (Member.left_on >= first))
    if ids is not None:
        past, now = past.where(MemberPeriod.member_id.in_(ids)), now.where(Member.id.in_(ids))
    for mid, joined, left in s.execute(past):
        earlier.setdefault(mid, []).append((date.fromisoformat(joined), date.fromisoformat(left)))
    current = list(s.scalars(now))
    in_year = {m.id for m in current}
    found = in_year | set(earlier)
    extra = list(s.scalars(select(Member).where(Member.id.in_(found - in_year), Member.archived_on.is_(None))))
    fee_rows = {r.member_id: r for r in s.scalars(select(MemberFee).where(MemberFee.member_id.in_(found)))}
    categories = [fees.Category(c.id, c.name, c.age_from, c.age_to)
                  for c in s.scalars(select(FeeCategory).order_by(FeeCategory.sort, FeeCategory.id))]
    exemptions = {e.member_id: e.minutes for e in s.scalars(select(WhExemption).where(
        WhExemption.year == year, WhExemption.member_id.in_(found)))}
    pauses: dict[int, list[tuple[date, date | None]]] = {}
    for mid, first_day, last_day in s.execute(select(MemberPause.member_id, MemberPause.first_day, MemberPause.last_day)
                                              .where(MemberPause.member_id.in_(found))):
        pauses.setdefault(mid, []).append((date.fromisoformat(first_day), parse(last_day)))
    out = []
    for m in [*current, *extra]:
        periods = list(earlier.get(m.id, []))
        if m.id in in_year:
            periods.append((date.fromisoformat(m.joined_on), parse(m.left_on)))
        row = fee_rows.get(m.id)
        birth = parse(m.birth_date)
        start = max(date(year, 1, 1), min(p[0] for p in periods))
        facts = fees.MemberFacts(id=m.id, name="", joined_on=start, left_on=None, birth_date=birth,
                                 category_id=row.category_id if row else None)
        out.append(rules.Person(id=m.id, name=name(m), birth_date=birth, family_id=m.family_id,
                                periods=tuple(sorted(periods)), category_id=fees.category_of(facts, categories, start),
                                pauses=tuple(pauses.get(m.id, [])), fee_exempt=bool(row and row.exempt),
                                exemption=exemptions.get(m.id)))
    return sorted(out, key=lambda p: p.id)


def done_by_member(s: Session, year: int, ids: list[int] | None = None) -> dict[int, int]:
    q = select(WhBooking.member_id, func.sum(WhBooking.minutes)).where(
        WhBooking.year == year, WhBooking.state == "booked").group_by(WhBooking.member_id)
    if ids is not None:
        q = q.where(WhBooking.member_id.in_(ids))
    return {mid: int(total or 0) for mid, total in s.execute(q)}


def accounts(s: Session, year: int, ids: Collection[int] | None = None) -> list[rules.Account]:
    """The year's accounts of the club, or only those of the members `ids` (with their families where a family does
    its hours together)."""
    cfg = load(s)
    if ids is not None and cfg.family:
        families = select(Member.family_id).where(Member.id.in_(ids), Member.family_id.is_not(None))
        ids = {*ids, *s.scalars(select(Member.id).where(Member.family_id.in_(families)))}
    found = people(s, year, ids)
    payers = {f: payer for f, payer in s.execute(select(Family.id, Family.payer_member_id).where(
        Family.id.in_({p.family_id for p in found if p.family_id is not None})))}
    # hours of members who are no longer in the year's list (a former member archived later) are not counted
    done = done_by_member(s, year, [p.id for p in found])
    return rules.balances(found, done, year, rules_of(cfg), cfg.rate, payers)


# --- closed years -----------------------------------------------------------------------------------------------------

def closed(s: Session, year: int) -> WhClose | None:
    return s.get(WhClose, year)


def check_open(s: Session, day: str) -> int:
    """The year of `day`, refused when the board has closed it (its hours are charged already)."""
    year = int(day[:4])
    if closed(s, year) is not None:
        raise CommandError("wh_year_closed", 409, year)
    return year


def book(s: Session, member_id: int, day: str, minutes: int, actor: str, *, task_id: int | None = None,
         signup_id: int | None = None, note: str = "", state: str = "booked", confirmed_by: str = "") -> WhBooking:
    year = check_open(s, day)
    b = WhBooking(member_id=member_id, day=day, year=year, minutes=minutes, task_id=task_id, signup_id=signup_id,
                  note=note, state=state, created_by=actor, confirmed_by=confirmed_by)
    s.add(b)
    s.flush()
    return b


# --- shifts ----------------------------------------------------------------------------------------------------------

def slot_minutes(start: str, end: str) -> int:
    """The length of a shift; one that ends at or before its start runs past midnight."""
    a = datetime.strptime(start, "%H:%M")
    b = datetime.strptime(end, "%H:%M")
    if b <= a:
        b += timedelta(days=1)
    return int((b - a).total_seconds() // 60)


def ahead(day: str, start_time: str, hours: int = 0) -> bool:
    """Whether a shift begins more than `hours` from now (the club's wall clock)."""
    return datetime.fromisoformat(f"{day}T{start_time}") - timedelta(hours=hours) > wall_clock()


def signed(s: Session, slot_id: int) -> int:
    return s.scalar(select(func.count()).select_from(WhSignup).where(WhSignup.slot_id == slot_id,
                                                                    WhSignup.state == "signed")) or 0


def promote(s: Session, slot: WhSlot) -> list[int]:
    """Move people up from the waiting list (in the order they came) while the shift has free places; returns the
    members moved up. Nobody moves up once the shift has begun: who helped is settled by its confirmation."""
    s.flush()
    if not ahead(slot.day, slot.start_time):
        return []
    free = slot.needed - signed(s, slot.id)
    moved: list[int] = []
    if free <= 0:
        return moved
    for w in s.scalars(select(WhSignup).where(WhSignup.slot_id == slot.id, WhSignup.state == "waiting")
                       .order_by(WhSignup.created_at, WhSignup.id).limit(free)):
        w.state = "signed"
        moved.append(w.member_id)
    s.flush()
    return moved


def sign_up(s: Session, slot: WhSlot, member_id: int, actor: str, via: str, over: bool = False) -> WhSignup:
    """Put a member on a shift, or on its waiting list when it is full (`over`: the board adds beyond the places)."""
    if s.scalar(select(WhSignup.id).where(WhSignup.slot_id == slot.id, WhSignup.member_id == member_id)):
        raise CommandError("wh_signed_already", 409)
    state = "signed" if over or signed(s, slot.id) < slot.needed else "waiting"
    row = WhSignup(slot_id=slot.id, member_id=member_id, state=state, via=via, created_by=actor)
    s.add(row)
    s.flush()
    return row


def withdraw(s: Session, row: WhSignup) -> None:
    """Take a member off a shift (a booking made for it stays: hours done are not undone by this)."""
    if row.outcome:
        raise CommandError("wh_signup_settled", 409)
    slot = s.get(WhSlot, row.slot_id)
    was_signed = row.state == "signed"
    s.delete(row)
    if was_signed and slot is not None:
        promote(s, slot)


def leads(s: Session, member_id: int) -> list[WhSlot]:
    """Shifts this member confirms: of tasks they lead (where the shift has no lead of its own) or with them as the
    shift's lead; from 60 days back until now, once they have begun (hours are confirmed after the shift)."""
    day = today()
    since = (day - timedelta(days=60)).isoformat()
    q = (select(WhSlot).join(WhTask, WhTask.id == WhSlot.task_id)
         .where(WhSlot.day >= since, WhSlot.day <= day.isoformat(),
                (WhSlot.lead_member_id == member_id)
                | (WhSlot.lead_member_id.is_(None) & (WhTask.lead_member_id == member_id)))
         .order_by(WhSlot.day.desc(), WhSlot.start_time))
    return [x for x in s.scalars(q) if not ahead(x.day, x.start_time)]


def confirm(s: Session, slot: WhSlot, outcomes: Mapping[int, str], actor: str) -> int:
    """Record who did a past shift (`done`: their hours are booked with the shift's day, once) and who did not come
    (`absent`); "" takes an outcome back (and its booking, unless its year is closed). Returns how many changed."""
    if ahead(slot.day, slot.start_time):
        raise CommandError("wh_shift_ahead", 409)
    task = s.get(WhTask, slot.task_id)
    rows = {r.id: r for r in s.scalars(select(WhSignup).where(WhSignup.slot_id == slot.id))}
    changed = 0
    for sid, outcome in outcomes.items():
        row = rows.get(sid)
        if row is None or row.state != "signed":
            raise CommandError("wh_unknown_signup", 400)
        if row.outcome == outcome:
            continue
        booking = s.scalar(select(WhBooking).where(WhBooking.signup_id == row.id))
        if booking is not None:
            check_open(s, booking.day)
            s.delete(booking)
            s.flush()
        if outcome == "done":
            book(s, row.member_id, slot.day, slot.minutes, actor, task_id=task.id if task else None,
                 signup_id=row.id, note=slot.label, confirmed_by=actor)
        row.outcome = outcome
        changed += 1
    return changed


# --- helper links ----------------------------------------------------------------------------------------------------

def family_of(s: Session, m: Member) -> list[Member]:
    """The member and the current members of their family, for whom their link signs up and whose hours it shows."""
    day = today().isoformat()
    if m.family_id is None:
        return [m]
    from ..members import member_current

    rows = list(s.scalars(select(Member).where(Member.family_id == m.family_id, Member.archived_on.is_(None),
                                               member_current(day)).order_by(Member.birth_date, Member.id)))
    return rows if any(r.id == m.id for r in rows) else [m, *rows]


def _leave_shifts_ahead(s: Session, member_id: int, after: str = "") -> None:
    """Take a member off every shift that has not begun (and lies after the day `after`); the first one waiting moves
    up."""
    for row, slot in s.execute(select(WhSignup, WhSlot).join(WhSlot).where(
            WhSignup.member_id == member_id, WhSignup.outcome == "", WhSlot.day >= today().isoformat(),
            WhSlot.day > after)).all():
        if ahead(slot.day, slot.start_time):
            withdraw(s, row)


@archive.on_archive
def on_archived(s: Session, member_id: int) -> None:
    """A former member is archived: their helper link stops, they leave shifts still ahead."""
    links.revoke_open(s, LINK_KIND, [member_id])  # helper links are never "used up", so this stops them all
    _leave_shifts_ahead(s, member_id)


@archive.on_daily
def daily(s: Session, years: int, day: date) -> None:
    """Every night: who leaves the club gives up the shifts after the last day, so their places are free again."""
    del years
    for member_id, left_on in s.execute(select(Member.id, Member.left_on).where(
            Member.left_on.is_not(None), Member.id.in_(select(WhSignup.member_id).join(WhSlot).where(
                WhSignup.outcome == "", WhSlot.day >= day.isoformat(), WhSlot.day > Member.left_on)))).all():
        _leave_shifts_ahead(s, member_id, left_on or "")


@archive.on_forget
def forget_member(s: Session, member_id: int) -> None:
    """A member deleted for good: shifts, hours and exemptions go with the person (by their foreign keys); the
    closed years keep the amounts charged without the name (the further claim keeps its own until the fee run's
    retention ends)."""
    # the member's account, or the family's they paid for
    s.execute(update(WhCharge).where(WhCharge.member_id == member_id).values(name=""))
    s.execute(update(WhChargePerson).where(WhChargePerson.member_id == member_id).values(name=""))
    _leave_shifts_ahead(s, member_id)
    s.execute(delete(WhSignup).where(WhSignup.member_id == member_id))
    s.execute(delete(WhBooking).where(WhBooking.member_id == member_id))


@club_settings.on_currency_change
def currency_changing(s: Session, old: str, new: str) -> None:
    """The rate follows the new currency's minor unit; closed years keep theirs (charged in the old one)."""
    if money.minor_units(old) != money.minor_units(new):
        cfg = load(s)
        club_settings.store(s, KEY, cfg.model_copy(update={"rate": money.convert(cfg.rate, old, new)}))
