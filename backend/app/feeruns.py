"""Fees module: settings, categories, rates, the fee details of members, and fee runs with their SEPA file.

A fee run is made for one period as a draft (nothing leaves the house); the board checks it, then makes it final with
a collection date, which writes the pain.008 file to the file store. A draft can be computed again at any time (after
corrections) or deleted. A final run is never deleted: if the bank refused its file, it is cancelled (rows and file
stay, for the record) and the period can be run again. Who joins after the main run of a period is collected by a
supplementary run, which takes only what the final runs of the period have not collected yet.
"""

import json
import re
from dataclasses import dataclass
from datetime import date
from typing import Annotated, Literal

from pydantic import BaseModel, Field, StringConstraints, model_validator
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from . import crypto, fees, filestore, iban, modules, sepa
from . import settings as club_settings
from .commands import CommandError, Context, FileResult, NotFound, command
from .dates import parse, today
from .models import (
    Department,
    Family,
    FeeCategory,
    FeeItem,
    FeeRate,
    FeeRun,
    Member,
    MemberDepartment,
    MemberFee,
    StoredFile,
    utcnow,
)
from .schemas import ById, Empty, In, Name, Ok, Out

MODULE = "fees"
Cents = Annotated[int, Field(ge=0, le=100_000_00)]


# --- settings --------------------------------------------------------------------------------------------------------

class FeeSettings(BaseModel):
    period_months: Literal[1, 3, 6, 12] = 6
    year_start_month: int = Field(default=1, ge=1, le=12)
    notice_weeks: int = Field(default=6, ge=0, le=52)
    proration: fees.Proration = "month"
    creditor_name: str = ""
    creditor_iban: str = ""
    creditor_bic: str = ""
    creditor_id: str = ""  # Gläubiger-Identifikationsnummer
    remittance: str = "{club} {period} {names}"  # placeholders: see PLACEHOLDERS


class FeeSettingsOut(Out, FeeSettings):
    ready: bool  # creditor data complete: a SEPA file can be made


class FeeSettingsUpdate(In):
    period_months: Literal[1, 3, 6, 12] | None = None
    year_start_month: int | None = Field(default=None, ge=1, le=12)
    notice_weeks: int | None = Field(default=None, ge=0, le=52)
    proration: fees.Proration | None = None
    creditor_name: Annotated[str, StringConstraints(max_length=70)] | None = None
    creditor_iban: Annotated[str, StringConstraints(max_length=42)] | None = None
    creditor_bic: Annotated[str, StringConstraints(max_length=11)] | None = None
    creditor_id: Annotated[str, StringConstraints(max_length=35)] | None = None
    remittance: Annotated[str, StringConstraints(min_length=1, max_length=140)] | None = None


PLACEHOLDERS = ("club", "period", "names", "member_no")
_PLACEHOLDER = re.compile(r"\{([^{}]*)\}")


def remittance_text(template: str, values: dict[str, str]) -> str:
    """The purpose with its placeholders filled in (plain replacement, no format language)."""
    return _PLACEHOLDER.sub(lambda m: values.get(m.group(1), m.group(0)), template)


def remittance_problem(template: str) -> bool:
    return any(name not in PLACEHOLDERS for name in _PLACEHOLDER.findall(template))


def fee_settings(s: Session) -> FeeSettings:
    return club_settings.load(s, "fees", FeeSettings)


def _settings_out(f: FeeSettings) -> FeeSettingsOut:
    ready = bool(f.creditor_name and f.creditor_iban and f.creditor_id)
    return FeeSettingsOut(**f.model_dump(), ready=ready)


@command("fee_settings", "Fee periods, notice, proration and the club's creditor data for SEPA.", input=Empty,
         output=FeeSettingsOut, method="GET", path="/fees/settings", tag="fees")
def fee_settings_get(ctx: Context, _: Empty) -> FeeSettingsOut:
    modules.require(ctx, MODULE)
    return _settings_out(fee_settings(ctx.session))


@command("fee_settings_update", "Change fee settings. Fields left out stay.", input=FeeSettingsUpdate,
         output=FeeSettingsOut, method="PATCH", path="/fees/settings", tag="fees")
def fee_settings_update(ctx: Context, p: FeeSettingsUpdate) -> FeeSettingsOut:
    modules.require(ctx, MODULE)
    changes = p.model_dump(exclude_none=True)
    if "creditor_iban" in changes:
        value = iban.normalise(changes["creditor_iban"])
        if value and (problem := iban.problem(value)):
            raise CommandError(f"bad_iban_{problem}", 400, iban.grouped(value))
        changes["creditor_iban"] = value
    if "creditor_bic" in changes:
        value = iban.normalise_bic(changes["creditor_bic"])
        if value and not iban.bic_ok(value):
            raise CommandError("bad_bic", 400, value)
        changes["creditor_bic"] = value
    if changes.get("creditor_id"):
        changes["creditor_id"] = changes["creditor_id"].replace(" ", "").upper()
        if sepa.creditor_id_problem(changes["creditor_id"]):
            raise CommandError("bad_creditor_id", 400, changes["creditor_id"])
    if "remittance" in changes and remittance_problem(changes["remittance"]):
        raise CommandError("bad_remittance", 400)
    updated = fee_settings(ctx.session).model_copy(update=changes)
    club_settings.store(ctx.session, "fees", updated)
    return _settings_out(updated)


class LeavingIn(In):
    notice_on: date


class LeavingOut(Out):
    left_on: date


@command("fee_leaving_date", "The last day of membership for a notice received on a day (notice period and fee "
         "periods from the settings).", input=LeavingIn, output=LeavingOut, method="GET", path="/fees/leaving-date",
         tag="fees")
def fee_leaving_date(ctx: Context, p: LeavingIn) -> LeavingOut:
    modules.require(ctx, MODULE)
    f = fee_settings(ctx.session)
    return LeavingOut(left_on=fees.earliest_leaving(p.notice_on, f.period_months, f.notice_weeks, f.year_start_month))


# --- categories ------------------------------------------------------------------------------------------------------

class CategoryOut(Out):
    id: int
    name: str
    age_from: int | None
    age_to: int | None
    sort: int


class CategoryList(Out):
    items: list[CategoryOut]


class CategoryIn(In):
    name: Name
    age_from: int | None = Field(default=None, ge=0, le=120)
    age_to: int | None = Field(default=None, ge=0, le=120)
    sort: int = 0

    @model_validator(mode="after")
    def _range(self) -> "CategoryIn":
        if self.age_from is not None and self.age_to is not None and self.age_to < self.age_from:
            raise ValueError("age_to is below age_from")
        return self


class CategoryUpdate(CategoryIn):
    id: int


def _category_out(c: FeeCategory) -> CategoryOut:
    return CategoryOut(id=c.id, name=c.name, age_from=c.age_from, age_to=c.age_to, sort=c.sort)


@command("fee_category_list", "Fee categories (reduced fees), in their order.", input=Empty, output=CategoryList,
         method="GET", path="/fees/categories", tag="fees")
def fee_category_list(ctx: Context, _: Empty) -> CategoryList:
    modules.require(ctx, MODULE)
    rows = ctx.session.scalars(select(FeeCategory).order_by(FeeCategory.sort, func.lower(FeeCategory.name)))
    return CategoryList(items=[_category_out(c) for c in rows])


def _unique_category(s: Session, name: str, own: int | None) -> None:
    found = s.scalar(select(FeeCategory).where(FeeCategory.name == name))
    if found is not None and found.id != own:
        raise CommandError("name_taken", 409, name)


@command("fee_category_create", "Add a fee category; with an age range members get it by age, else by hand.",
         input=CategoryIn, output=CategoryOut, method="POST", path="/fees/categories", tag="fees")
def fee_category_create(ctx: Context, p: CategoryIn) -> CategoryOut:
    modules.require(ctx, MODULE)
    _unique_category(ctx.session, p.name, None)
    c = FeeCategory(**p.model_dump())
    ctx.session.add(c)
    ctx.session.flush()
    return _category_out(c)


@command("fee_category_update", "Change a fee category (all fields).", input=CategoryUpdate, output=CategoryOut,
         method="PUT", path="/fees/categories/{id}", tag="fees")
def fee_category_update(ctx: Context, p: CategoryUpdate) -> CategoryOut:
    modules.require(ctx, MODULE)
    c = ctx.session.get(FeeCategory, p.id)
    if c is None:
        raise NotFound()
    _unique_category(ctx.session, p.name, c.id)
    c.name, c.age_from, c.age_to, c.sort = p.name, p.age_from, p.age_to, p.sort
    return _category_out(c)


@command("fee_category_delete", "Delete a fee category with its rates; members who had it pay the standard rate.",
         input=ById, output=Ok, method="DELETE", path="/fees/categories/{id}", tag="fees")
def fee_category_delete(ctx: Context, p: ById) -> Ok:
    modules.require(ctx, MODULE)
    c = ctx.session.get(FeeCategory, p.id)
    if c is None:
        raise NotFound()
    ctx.session.delete(c)
    return Ok()


# --- rates -----------------------------------------------------------------------------------------------------------

class RateOut(Out):
    id: int
    kind: Literal["person", "family"]
    department_id: int | None
    category_id: int | None
    amount_cents: int
    valid_from: date


class RateList(Out):
    items: list[RateOut]


class RateIn(In):
    kind: Literal["person", "family"] = "person"
    department_id: int | None = None  # None: the club's base fee
    category_id: int | None = None  # person rates only; None: the standard rate
    amount_cents: Cents
    valid_from: date


class RateUpdate(RateIn):
    id: int


def _rate_out(r: FeeRate) -> RateOut:
    return RateOut(id=r.id, kind=r.kind, department_id=r.department_id,
                   category_id=r.category_id, amount_cents=r.amount_cents, valid_from=date.fromisoformat(r.valid_from))


def _check_rate(s: Session, p: RateIn, own: int | None = None) -> None:
    same = s.scalar(select(FeeRate.id).where(
        FeeRate.kind == p.kind, FeeRate.valid_from == p.valid_from.isoformat(),
        FeeRate.department_id.is_(None) if p.department_id is None else FeeRate.department_id == p.department_id,
        FeeRate.category_id.is_(None) if p.category_id is None else FeeRate.category_id == p.category_id))
    if same is not None and same != own:
        raise CommandError("rate_exists", 409, p.valid_from.isoformat(), id=same)
    if p.department_id is not None and s.get(Department, p.department_id) is None:
        raise CommandError("unknown_department", 400, p.department_id)
    if p.category_id is not None:
        if p.kind == "family":
            raise CommandError("family_rate_category", 400)
        if s.get(FeeCategory, p.category_id) is None:
            raise CommandError("unknown_category", 400, p.category_id)


@command("fee_rate_list", "All fee rates (per period), the newest first.", input=Empty, output=RateList, method="GET",
         path="/fees/rates", tag="fees")
def fee_rate_list(ctx: Context, _: Empty) -> RateList:
    modules.require(ctx, MODULE)
    rows = ctx.session.scalars(select(FeeRate).order_by(FeeRate.valid_from.desc(), FeeRate.id))
    return RateList(items=[_rate_out(r) for r in rows])


@command("fee_rate_create", "Add a fee rate per period. A rate for the same department, category and kind with a "
         "later start replaces the older one; a run uses the rates in force on the first day of its period.",
         input=RateIn, output=RateOut, method="POST",
         path="/fees/rates", tag="fees")
def fee_rate_create(ctx: Context, p: RateIn) -> RateOut:
    modules.require(ctx, MODULE)
    _check_rate(ctx.session, p)
    r = FeeRate(kind=p.kind, department_id=p.department_id, category_id=p.category_id, amount_cents=p.amount_cents,
                valid_from=p.valid_from.isoformat())
    ctx.session.add(r)
    ctx.session.flush()
    return _rate_out(r)


@command("fee_rate_update", "Change a fee rate (all fields).", input=RateUpdate, output=RateOut, method="PUT",
         path="/fees/rates/{id}", tag="fees")
def fee_rate_update(ctx: Context, p: RateUpdate) -> RateOut:
    modules.require(ctx, MODULE)
    r = ctx.session.get(FeeRate, p.id)
    if r is None:
        raise NotFound()
    _check_rate(ctx.session, p, r.id)
    r.kind, r.department_id, r.category_id = p.kind, p.department_id, p.category_id
    r.amount_cents, r.valid_from = p.amount_cents, p.valid_from.isoformat()
    return _rate_out(r)


@command("fee_rate_delete", "Delete a fee rate.", input=ById, output=Ok, method="DELETE", path="/fees/rates/{id}",
         tag="fees")
def fee_rate_delete(ctx: Context, p: ById) -> Ok:
    modules.require(ctx, MODULE)
    r = ctx.session.get(FeeRate, p.id)
    if r is None:
        raise NotFound()
    ctx.session.delete(r)
    return Ok()


# --- fee details of a member -----------------------------------------------------------------------------------------

class MemberFeeOut(Out):
    id: int  # the member
    category_id: int | None  # set by hand
    exempt: bool
    category_now: int | None  # in effect today (by hand or by age)


class MemberFeeUpdate(In):
    id: int
    category_id: int | None = None  # null: by age (or the standard rate); left out: unchanged
    exempt: bool | None = None


def _categories(s: Session) -> list[fees.Category]:
    return [fees.Category(c.id, c.name, c.age_from, c.age_to)
            for c in s.scalars(select(FeeCategory).order_by(FeeCategory.sort, FeeCategory.id))]


def _member_fee_out(s: Session, m: Member) -> MemberFeeOut:
    row = s.get(MemberFee, m.id)
    facts = fees.MemberFacts(id=m.id, name="", joined_on=today(), left_on=None, birth_date=parse(m.birth_date),
                             category_id=row.category_id if row else None)
    return MemberFeeOut(id=m.id, category_id=row.category_id if row else None, exempt=bool(row and row.exempt),
                        category_now=fees.category_of(facts, _categories(s), today()))


@command("member_fee_get", "Fee category and exemption of a member.", input=ById, output=MemberFeeOut, method="GET",
         path="/members/{id}/fee", tag="fees")
def member_fee_get(ctx: Context, p: ById) -> MemberFeeOut:
    modules.require(ctx, MODULE)
    m = ctx.session.get(Member, p.id)
    if m is None:
        raise NotFound()
    return _member_fee_out(ctx.session, m)


@command("member_fee_update", "Set a member's fee category by hand (or back to by age) or exempt them from fees.",
         input=MemberFeeUpdate, output=MemberFeeOut, method="PATCH", path="/members/{id}/fee", tag="fees")
def member_fee_update(ctx: Context, p: MemberFeeUpdate) -> MemberFeeOut:
    modules.require(ctx, MODULE)
    s = ctx.session
    m = s.get(Member, p.id)
    if m is None:
        raise NotFound()
    row = s.get(MemberFee, m.id) or MemberFee(member_id=m.id)
    if "category_id" in p.model_fields_set:
        if p.category_id is not None and s.get(FeeCategory, p.category_id) is None:
            raise CommandError("unknown_category", 400, p.category_id)
        row.category_id = p.category_id
    if p.exempt is not None:
        row.exempt = p.exempt
    s.add(row)
    s.flush()
    return _member_fee_out(s, m)


# --- fee runs --------------------------------------------------------------------------------------------------------

# Why an item is not in the SEPA file. Payers with these problems stay in the run, marked, so the board sees them.
PROBLEMS = ("no_payer", "no_mandate", "mandate_future", "mandate_expired", "needs_address", "bad_name")
Problem = Literal["", "no_payer", "no_mandate", "mandate_future", "mandate_expired", "needs_address", "bad_name"]
MANDATE_MONTHS = 36  # a mandate not used for 36 months lapses (SEPA rulebook)


class Line(BaseModel):
    key: str  # what is charged: p:<member>:<department or 0> or f:<family>:<department or 0>
    member_id: int
    name: str
    department_id: int | None
    department: str  # "" = base fee
    kind: Literal["person", "family"]
    months: int
    amount_cents: int  # a family fee is shown on its first line, the others have 0


class ItemOut(Out):
    id: int
    payer_member_id: int | None
    family_id: int | None
    payer_name: str
    amount_cents: int
    problem: Problem
    lines: list[Line]
    end_to_end_id: str  # set when the item is in the SEPA file
    mandate_ref: str
    iban_hint: str


class RunOut(Out):
    id: int
    period_start: date
    period_end: date
    kind: Literal["main", "supplement"]
    status: Literal["draft", "final", "cancelled"]
    collection_date: date | None
    total_cents: int
    collectable_cents: int  # draft: what would go into the file now; final: what the file collects
    payers: int
    problems: int
    has_file: bool
    file_cents: int
    file_count: int
    created_at: str
    finalized_at: str | None
    downloaded_at: str | None
    cancelled_at: str | None
    cancel_reason: str


class RunDetail(RunOut):
    items: list[ItemOut]


class RunList(Out):
    items: list[RunOut]


def _run_out(s: Session, r: FeeRun) -> RunOut:
    items = list(s.scalars(select(FeeItem).where(FeeItem.run_id == r.id)))
    collectable = r.file_cents if r.status != "draft" else sum(i.amount_cents for i in items if not i.problem)
    return RunOut(id=r.id, period_start=date.fromisoformat(r.period_start), period_end=date.fromisoformat(r.period_end),
                  kind=r.kind, status=r.status, collection_date=parse(r.collection_date),
                  total_cents=r.total_cents, collectable_cents=collectable, payers=len(items),
                  problems=sum(1 for i in items if i.problem), has_file=r.file_id is not None,
                  file_cents=r.file_cents, file_count=r.file_count, created_at=r.created_at,
                  finalized_at=r.finalized_at, downloaded_at=r.downloaded_at, cancelled_at=r.cancelled_at,
                  cancel_reason=r.cancel_reason)


def _run_detail(s: Session, r: FeeRun) -> RunDetail:
    items = s.scalars(select(FeeItem).where(FeeItem.run_id == r.id)
                      .order_by(FeeItem.problem.desc(), FeeItem.payer_name.collate("vh_fold"), FeeItem.id))
    return RunDetail(**_run_out(s, r).model_dump(), items=[
        ItemOut(id=i.id, payer_member_id=i.payer_member_id, family_id=i.family_id, payer_name=i.payer_name,
                amount_cents=i.amount_cents, problem=i.problem,
                lines=[Line(**x) for x in json.loads(i.lines)], end_to_end_id=i.end_to_end_id,
                mandate_ref=i.mandate_ref, iban_hint=i.iban_hint) for i in items])


def _facts(s: Session, period: fees.Period) -> tuple[list[fees.MemberFacts], dict[int, Member]]:
    start, end = period.start.isoformat(), period.end.isoformat()
    members = list(s.scalars(select(Member).where(Member.joined_on <= end)
                             .where((Member.left_on.is_(None)) | (Member.left_on >= start))))
    ids = [m.id for m in members]
    deps: dict[int, list[tuple[int, date, date | None]]] = {}
    for md in s.scalars(select(MemberDepartment).where(MemberDepartment.member_id.in_(ids))):
        deps.setdefault(md.member_id, []).append(
            (md.department_id, date.fromisoformat(md.joined_on), parse(md.left_on)))
    extra = {row.member_id: row for row in s.scalars(select(MemberFee).where(MemberFee.member_id.in_(ids)))}
    facts = [fees.MemberFacts(
        id=m.id, name=f"{m.first_name} {m.last_name}", joined_on=date.fromisoformat(m.joined_on),
        left_on=parse(m.left_on), birth_date=parse(m.birth_date),
        category_id=extra[m.id].category_id if m.id in extra else None,
        exempt=bool(m.id in extra and extra[m.id].exempt), family_id=m.family_id,
        departments=tuple(deps.get(m.id, []))) for m in members]
    return facts, {m.id: m for m in members}


def _rates(s: Session) -> list[fees.Rate]:
    return [fees.Rate(r.kind, r.department_id, r.category_id, r.amount_cents,  # type: ignore[arg-type]
                      date.fromisoformat(r.valid_from)) for r in s.scalars(select(FeeRate))]


def _key(c: fees.Charge, member_id: int) -> str:
    owner = f"f:{c.family_id}" if c.kind == "family" else f"p:{member_id}"
    return f"{owner}:{c.department_id or 0}"


def _collected(s: Session, run: FeeRun) -> dict[str, int]:
    """What the final runs of the run's period have charged so far, per key (for a supplementary run)."""
    out: dict[str, int] = {}
    rows = s.scalars(select(FeeItem).join(FeeRun).where(
        FeeRun.period_start == run.period_start, FeeRun.period_end == run.period_end,
        FeeRun.status == "final", FeeRun.id != run.id))
    for item in rows:
        for x in json.loads(item.lines):
            out[x["key"]] = out.get(x["key"], 0) + x["amount_cents"]
    return out


def _months_before(day: date, months: int) -> str:
    year, month = divmod(day.year * 12 + day.month - 1 - months, 12)
    return date(year, month + 1, min(day.day, 28)).isoformat()


def mandate_lapsed(s: Session, payer: Member) -> bool:
    """True if the mandate was signed and last used more than 36 months ago."""
    limit = _months_before(today(), MANDATE_MONTHS)
    if (payer.mandate_signed_on or "") >= limit:
        return False
    used = s.scalar(select(func.max(FeeRun.collection_date)).join(FeeItem).where(
        FeeItem.payer_member_id == payer.id, FeeItem.mandate_ref == payer.mandate_ref, FeeItem.end_to_end_id != "",
        FeeRun.status == "final"))
    return used is None or used < limit


def payer_problem(s: Session, payer: Member | None) -> str:
    """Why fees cannot be collected from this payer by direct debit ("" if they can)."""
    if payer is None:
        return "no_payer"
    if not (payer.iban_enc and payer.mandate_ref and payer.mandate_signed_on):
        return "no_mandate"
    if payer.mandate_signed_on > today().isoformat():
        return "mandate_future"
    if mandate_lapsed(s, payer):
        return "mandate_expired"
    if not sepa.sepa_text(payer.account_holder or f"{payer.first_name} {payer.last_name}", 70):
        return "bad_name"
    if sepa.outside_eea(payer.iban_hint) and not (payer.bic and payer.city and payer.country):
        return "needs_address"
    return ""


@dataclass(frozen=True)
class _Item:
    payer_id: int | None
    family_id: int | None
    payer_name: str
    amount_cents: int
    problem: str
    lines: str  # JSON


def _compute(s: Session, run: FeeRun, f: FeeSettings) -> list[_Item]:
    """The items of a run as the data says now."""
    period = fees.Period(date.fromisoformat(run.period_start), date.fromisoformat(run.period_end))
    facts, members = _facts(s, period)
    payers = {fam.id: fam.payer_member_id for fam in s.scalars(select(Family))}
    names = dict(s.execute(select(Department.id, Department.name)).all())
    collected = _collected(s, run) if run.kind == "supplement" else {}
    grouped: dict[tuple[int | None, int | None], list[Line]] = {}
    for c in fees.charges(facts, _rates(s), _categories(s), payers, period, f.proration):
        key = _key(c, c.member_ids[0])
        amount = c.amount_cents - collected.get(key, 0)
        if amount <= 0:
            continue  # already collected (a lower amount now is not paid back by a run)
        # one item per payer; a family without payer gets its own item, never merged with another
        group = (c.payer_id, None) if c.payer_id is not None else (None, c.family_id)
        grouped.setdefault(group, []).extend(
            Line(key=key, member_id=mid, name=f"{members[mid].first_name} {members[mid].last_name}",
                 department_id=c.department_id, department=names.get(c.department_id, "") if c.department_id else "",
                 kind=c.kind, months=c.months, amount_cents=amount if i == 0 else 0)
            for i, mid in enumerate(c.member_ids))
    out = []
    for (payer_id, family_id), lines in grouped.items():
        payer = s.get(Member, payer_id) if payer_id else None
        name = (payer.account_holder or f"{payer.first_name} {payer.last_name}") if payer else lines[0].name
        fam = family_id if payer is None else payer.family_id
        out.append(_Item(payer_id, fam, name, sum(x.amount_cents for x in lines), payer_problem(s, payer),
                         json.dumps([x.model_dump() for x in lines], ensure_ascii=False)))
    return out


def _stored(s: Session, run: FeeRun) -> list[_Item]:
    return [_Item(i.payer_member_id, i.family_id, i.payer_name, i.amount_cents, i.problem, i.lines)
            for i in s.scalars(select(FeeItem).where(FeeItem.run_id == run.id))]


def _fingerprint(items: list[_Item]) -> list[tuple]:
    return sorted((i.payer_id or 0, i.family_id or 0, i.amount_cents, i.problem, i.lines) for i in items)


def _write(s: Session, run: FeeRun, items: list[_Item]) -> None:
    s.execute(delete(FeeItem).where(FeeItem.run_id == run.id))
    for i in items:
        s.add(FeeItem(run_id=run.id, payer_member_id=i.payer_id, family_id=i.family_id, payer_name=i.payer_name,
                      amount_cents=i.amount_cents, problem=i.problem, lines=i.lines))
    run.total_cents = sum(i.amount_cents for i in items)
    s.flush()


def _open_runs(s: Session, period: fees.Period) -> list[FeeRun]:
    """Runs (not cancelled) whose period meets `period`."""
    return list(s.scalars(select(FeeRun).where(
        FeeRun.status != "cancelled", FeeRun.period_start <= period.end.isoformat(),
        FeeRun.period_end >= period.start.isoformat()).order_by(FeeRun.id)))


class RunCreate(In):
    period_start: date  # any day of the period
    kind: Literal["main", "supplement"] = "main"
    unfinished_ok: bool = False  # the period has not ended yet and the board knows it


@command("fee_run_create", "Make a draft fee run for the period that contains the given day. Nothing is collected "
         "yet; check it, then make it final. A period that has not ended needs unfinished_ok (who joins later is "
         "collected by a supplementary run). A supplementary run takes what the final runs of the period have not "
         "collected.", input=RunCreate, output=RunDetail, method="POST", path="/fees/runs", tag="fees")
def fee_run_create(ctx: Context, p: RunCreate) -> RunDetail:
    modules.require(ctx, MODULE)
    s = ctx.session
    f = fee_settings(s)
    period = fees.period_of(p.period_start, f.period_months, f.year_start_month)
    if period.end >= today() and not p.unfinished_ok:
        raise CommandError("period_not_ended", 409, period.end.isoformat())
    runs = _open_runs(s, period)
    same = [r for r in runs if (r.period_start, r.period_end) == (period.start.isoformat(), period.end.isoformat())]
    if len(same) != len(runs):  # a run with other period bounds (the period settings changed)
        other = next(r for r in runs if r not in same)
        raise CommandError("period_has_run", 409, other.id, id=other.id)
    if draft := next((r for r in same if r.status == "draft"), None):
        raise CommandError("period_has_run", 409, draft.id, id=draft.id)
    main = next((r for r in same if r.kind == "main"), None)
    if p.kind == "main" and main is not None:
        raise CommandError("period_has_run", 409, main.id, id=main.id)
    if p.kind == "supplement" and main is None:
        raise CommandError("supplement_needs_main", 409)
    run = FeeRun(period_start=period.start.isoformat(), period_end=period.end.isoformat(), kind=p.kind)
    s.add(run)
    s.flush()
    _write(s, run, _compute(s, run, f))
    return _run_detail(s, run)


@command("fee_run_list", "All fee runs, the newest period first.", input=Empty, output=RunList, method="GET",
         path="/fees/runs", tag="fees")
def fee_run_list(ctx: Context, _: Empty) -> RunList:
    modules.require(ctx, MODULE)
    runs = ctx.session.scalars(select(FeeRun).order_by(FeeRun.period_start.desc(), FeeRun.id.desc()))
    return RunList(items=[_run_out(ctx.session, r) for r in runs])


def _load(s: Session, run_id: int) -> FeeRun:
    run = s.get(FeeRun, run_id)
    if run is None:
        raise NotFound()
    return run


def _draft(s: Session, run_id: int) -> FeeRun:
    run = _load(s, run_id)
    if run.status != "draft":
        raise CommandError("run_not_draft", 409)
    return run


@command("fee_run_get", "One fee run with what each payer owes and for whom.", input=ById, output=RunDetail,
         method="GET", path="/fees/runs/{id}", tag="fees")
def fee_run_get(ctx: Context, p: ById) -> RunDetail:
    modules.require(ctx, MODULE)
    return _run_detail(ctx.session, _load(ctx.session, p.id))


@command("fee_run_recalculate", "Compute a draft again, after corrections to members, rates or bank data.",
         input=ById, output=RunDetail, method="POST", path="/fees/runs/{id}/recalculate", tag="fees")
def fee_run_recalculate(ctx: Context, p: ById) -> RunDetail:
    modules.require(ctx, MODULE)
    run = _draft(ctx.session, p.id)
    _write(ctx.session, run, _compute(ctx.session, run, fee_settings(ctx.session)))
    return _run_detail(ctx.session, run)


class FinalizeIn(In):
    id: int
    collection_date: date


def _debit(run: FeeRun, item: FeeItem, payer: Member, f: FeeSettings, club: str) -> sepa.Debit:
    lines = [Line(**x) for x in json.loads(item.lines)]
    try:
        debtor_iban = crypto.decrypt(payer.iban_enc)
    except crypto.InvalidToken as exc:
        raise CommandError("data_key_wrong", 500) from exc
    period = f"{run.period_start[:7]}/{run.period_end[:7]}"
    purpose = remittance_text(f.remittance, {
        "club": club, "period": period, "names": ", ".join(dict.fromkeys(x.name for x in lines)),
        "member_no": payer.member_no or ""})
    if not sepa.sepa_text(purpose, 140):
        purpose = f"{club} {period}"
    outside = sepa.outside_eea(debtor_iban)
    return sepa.Debit(
        end_to_end_id=f"VH{run.id}-{item.id}", amount_cents=item.amount_cents, mandate_id=payer.mandate_ref or "",
        mandate_signed_on=date.fromisoformat(payer.mandate_signed_on or ""),
        debtor_name=payer.account_holder or f"{payer.first_name} {payer.last_name}", debtor_iban=debtor_iban,
        debtor_bic=payer.bic, remittance=purpose,
        debtor_country=payer.country if outside else "", debtor_town=payer.city if outside else "",
        debtor_street=payer.street if outside else "", debtor_postcode=payer.postcode if outside else "")


@command("fee_run_finalize", "Make a draft final: writes the SEPA direct debit file (pain.008) for the collection "
         "date, a TARGET business day at least two business days ahead. Payers with a problem stay in the run, "
         "marked, and are not in the file. Refused if the data changed since the draft was computed.",
         input=FinalizeIn, output=RunDetail, method="POST", path="/fees/runs/{id}/finalize", tag="fees")
def fee_run_finalize(ctx: Context, p: FinalizeIn) -> RunDetail:
    modules.require(ctx, MODULE)
    s = ctx.session
    run = _draft(s, p.id)
    earliest = sepa.earliest_collection(today())
    if p.collection_date < earliest:
        raise CommandError("collection_date_too_early", 400, earliest.isoformat(), earliest=earliest.isoformat())
    if not sepa.target_day(p.collection_date):
        later = sepa.add_target_days(p.collection_date, 1)
        raise CommandError("collection_date_not_business_day", 400, later.isoformat(), next=later.isoformat())
    f = fee_settings(s)
    if not (f.creditor_name and f.creditor_iban and f.creditor_id):
        raise CommandError("creditor_missing", 409)
    if _fingerprint(_compute(s, run, f)) != _fingerprint(_stored(s, run)):
        raise CommandError("run_changed", 409)  # the board finalizes what it has seen, nothing else
    look = club_settings.load(s, "look", club_settings.ClubLook)
    club = look.short_name or look.name
    debits = []
    for item in s.scalars(select(FeeItem).where(FeeItem.run_id == run.id, FeeItem.problem == "")
                          .order_by(FeeItem.id)):
        payer = s.get(Member, item.payer_member_id) if item.payer_member_id else None
        if payer is None:
            continue
        debit = _debit(run, item, payer, f, club)
        item.end_to_end_id, item.mandate_ref, item.iban_hint = debit.end_to_end_id, debit.mandate_id, payer.iban_hint
        debits.append(debit)
    if not debits:
        raise CommandError("nothing_to_collect", 409)
    message_id = f"VH-{run.id}-{utcnow()[:19].replace('-', '').replace(':', '').replace('T', '')}"
    xml = sepa.pain008(message_id, sepa.Creditor(f.creditor_name, f.creditor_iban, f.creditor_bic, f.creditor_id),
                       p.collection_date, debits)
    stored = filestore.store().save(s, f"sepa-{run.period_start}-{run.period_end}-{run.id}.xml", "application/xml",
                                    xml, encrypt=True, owner=f"fee_run:{run.id}")
    run.status, run.collection_date, run.message_id = "final", p.collection_date.isoformat(), message_id
    run.file_id, run.finalized_at = stored.id, utcnow()
    run.file_cents, run.file_count = sum(d.amount_cents for d in debits), len(debits)
    s.flush()
    return _run_detail(s, run)


@command("fee_run_file", "The SEPA file of a final run, for the upload to online banking. Every download is written "
         "to the audit log.", input=ById, output=None, method="GET", path="/fees/runs/{id}/file", tag="fees",
         audit=True, write=True)
def fee_run_file(ctx: Context, p: ById) -> FileResult:
    modules.require(ctx, MODULE)
    run = _load(ctx.session, p.id)
    row = ctx.session.get(StoredFile, run.file_id) if run.file_id else None
    if row is None:
        raise NotFound()
    try:
        data = filestore.read(row)
    except crypto.InvalidToken as exc:
        raise CommandError("data_key_wrong", 500) from exc
    except FileNotFoundError as exc:
        raise CommandError("file_missing", 500, row.name) from exc
    if run.downloaded_at is None:
        run.downloaded_at = utcnow()
    return FileResult(data, row.media_type, row.sha256[:16], filename=row.name)


class CancelIn(In):
    id: int
    reason: Annotated[str, StringConstraints(min_length=1, max_length=500)]


@command("fee_run_cancel", "Cancel a final run whose file the bank did not take (or that must not be collected). "
         "Its items and file stay for the record; afterwards the period can be run again.", input=CancelIn,
         output=RunDetail, method="POST", path="/fees/runs/{id}/cancel", tag="fees")
def fee_run_cancel(ctx: Context, p: CancelIn) -> RunDetail:
    modules.require(ctx, MODULE)
    run = _load(ctx.session, p.id)
    if run.status != "final":
        raise CommandError("run_not_final", 409)
    run.status, run.cancelled_at, run.cancel_reason = "cancelled", utcnow(), p.reason
    ctx.session.flush()
    return _run_detail(ctx.session, run)


@command("fee_run_delete", "Delete a draft. Final runs are cancelled instead, never deleted.", input=ById, output=Ok,
         method="DELETE", path="/fees/runs/{id}", tag="fees")
def fee_run_delete(ctx: Context, p: ById) -> Ok:
    modules.require(ctx, MODULE)
    ctx.session.delete(_draft(ctx.session, p.id))
    return Ok()
