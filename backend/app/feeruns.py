"""Fees module: settings, categories, rates, the fee details of members, and fee runs with their SEPA file.

A fee run is made for one period as a draft (nothing leaves the house); the board checks it, then makes it final with
a collection date, which writes the pain.008 file to the file store. A draft can be made again at any time (after
corrections); a final run can be deleted (e.g. when the bank refused the file) and made again.
"""

import json
from datetime import date, datetime
from typing import Annotated, Literal

from pydantic import BaseModel, Field, StringConstraints, model_validator
from sqlalchemy import func, select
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
    remittance: str = "{club} {period} {names}"  # {club} {period} {names} {member_no}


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
    if "remittance" in changes:
        try:
            changes["remittance"].format(club="", period="", names="", member_no="")
        except (KeyError, IndexError, ValueError) as exc:
            raise CommandError("bad_remittance", 400) from exc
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


def _check_rate(s: Session, p: RateIn) -> None:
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
         "later start replaces the older one from that day.", input=RateIn, output=RateOut, method="POST",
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
    _check_rate(ctx.session, p)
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
    category_id: int | None = None
    by_age: bool = False  # back to "by age" (no category by hand)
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
    if p.by_age:
        row.category_id = None
    elif p.category_id is not None:
        if s.get(FeeCategory, p.category_id) is None:
            raise CommandError("unknown_category", 400, p.category_id)
        row.category_id = p.category_id
    if p.exempt is not None:
        row.exempt = p.exempt
    s.add(row)
    s.flush()
    return _member_fee_out(s, m)


# --- fee runs --------------------------------------------------------------------------------------------------------

class Line(BaseModel):
    member_id: int
    name: str
    department: str  # "" = base fee
    kind: Literal["person", "family"]
    months: int
    amount_cents: int


class ItemOut(Out):
    id: int
    payer_member_id: int | None
    payer_name: str
    amount_cents: int
    problem: str
    lines: list[Line]


class RunOut(Out):
    id: int
    period_start: date
    period_end: date
    status: Literal["draft", "final"]
    collection_date: date | None
    total_cents: int
    collectable_cents: int
    payers: int
    problems: int
    has_file: bool
    created_at: str
    finalized_at: str | None


class RunDetail(RunOut):
    items: list[ItemOut]


class RunList(Out):
    items: list[RunOut]


def _run_out(s: Session, r: FeeRun) -> RunOut:
    items = list(s.scalars(select(FeeItem).where(FeeItem.run_id == r.id)))
    return RunOut(id=r.id, period_start=date.fromisoformat(r.period_start), period_end=date.fromisoformat(r.period_end),
                  status=r.status, collection_date=parse(r.collection_date),
                  total_cents=r.total_cents, collectable_cents=sum(i.amount_cents for i in items if not i.problem),
                  payers=len(items), problems=sum(1 for i in items if i.problem), has_file=r.file_id is not None,
                  created_at=r.created_at, finalized_at=r.finalized_at)


def _run_detail(s: Session, r: FeeRun) -> RunDetail:
    items = s.scalars(select(FeeItem).where(FeeItem.run_id == r.id)
                      .order_by(FeeItem.problem.desc(), FeeItem.payer_name))
    return RunDetail(**_run_out(s, r).model_dump(), items=[
        ItemOut(id=i.id, payer_member_id=i.payer_member_id, payer_name=i.payer_name, amount_cents=i.amount_cents,
                problem=i.problem, lines=[Line(**x) for x in json.loads(i.lines)]) for i in items])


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


def _fill(s: Session, run: FeeRun, f: FeeSettings) -> None:
    """(Re)compute the items of a draft run."""
    period = fees.Period(date.fromisoformat(run.period_start), date.fromisoformat(run.period_end))
    facts, members = _facts(s, period)
    payers = {fam.id: fam.payer_member_id for fam in s.scalars(select(Family))}
    names = dict(s.execute(select(Department.id, Department.name)).all())
    result = fees.charges(facts, _rates(s), _categories(s), payers, period, f.proration)
    s.query(FeeItem).filter(FeeItem.run_id == run.id).delete()
    grouped: dict[int | None, list[fees.Charge]] = {}
    for c in result:
        grouped.setdefault(c.payer_id, []).append(c)
    total = 0
    for payer_id, charges in grouped.items():
        lines = [Line(member_id=mid, name=members[mid].first_name + " " + members[mid].last_name if mid in members
                      else str(mid), department=names.get(c.department_id, "") if c.department_id else "",
                      kind=c.kind, months=c.months, amount_cents=c.amount_cents if i == 0 else 0)
                 for c in charges for i, mid in enumerate(c.member_ids)]
        amount = sum(c.amount_cents for c in charges)
        payer = s.get(Member, payer_id) if payer_id else None
        problem = "no_payer" if payer is None else ("no_mandate" if not (
            payer.iban_enc and payer.mandate_ref and payer.mandate_signed_on) else "")
        name = (payer.account_holder or f"{payer.first_name} {payer.last_name}") if payer else lines[0].name
        s.add(FeeItem(run_id=run.id, payer_member_id=payer_id, payer_name=name, amount_cents=amount, problem=problem,
                      lines=json.dumps([x.model_dump() for x in lines], ensure_ascii=False)))
        total += amount
    run.total_cents = total


class RunCreate(In):
    period_start: date  # any day of the period


@command("fee_run_create", "Make a draft fee run for the period that contains the given day. Nothing is collected "
         "yet; check it, then make it final.", input=RunCreate, output=RunDetail, method="POST", path="/fees/runs",
         tag="fees")
def fee_run_create(ctx: Context, p: RunCreate) -> RunDetail:
    modules.require(ctx, MODULE)
    s = ctx.session
    f = fee_settings(s)
    period = fees.period_of(p.period_start, f.period_months, f.year_start_month)
    overlapping = s.scalar(select(FeeRun).where(FeeRun.period_start <= period.end.isoformat(),
                                                FeeRun.period_end >= period.start.isoformat()))
    if overlapping is not None:
        raise CommandError("period_has_run", 409, overlapping.id, id=overlapping.id)
    run = FeeRun(period_start=period.start.isoformat(), period_end=period.end.isoformat())
    s.add(run)
    s.flush()
    _fill(s, run, f)
    s.flush()
    return _run_detail(s, run)


@command("fee_run_list", "All fee runs, the newest period first.", input=Empty, output=RunList, method="GET",
         path="/fees/runs", tag="fees")
def fee_run_list(ctx: Context, _: Empty) -> RunList:
    modules.require(ctx, MODULE)
    runs = ctx.session.scalars(select(FeeRun).order_by(FeeRun.period_start.desc()))
    return RunList(items=[_run_out(ctx.session, r) for r in runs])


def _load(s: Session, run_id: int) -> FeeRun:
    run = s.get(FeeRun, run_id)
    if run is None:
        raise NotFound()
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
    run = _load(ctx.session, p.id)
    if run.status != "draft":
        raise CommandError("run_final", 409)
    _fill(ctx.session, run, fee_settings(ctx.session))
    ctx.session.flush()
    return _run_detail(ctx.session, run)


class FinalizeIn(In):
    id: int
    collection_date: date


@command("fee_run_finalize", "Make a draft final: writes the SEPA direct debit file (pain.008) for the collection "
         "date. Payers without mandate stay in the run, marked, and are not in the file.", input=FinalizeIn,
         output=RunDetail, method="POST", path="/fees/runs/{id}/finalize", tag="fees")
def fee_run_finalize(ctx: Context, p: FinalizeIn) -> RunDetail:
    modules.require(ctx, MODULE)
    s = ctx.session
    run = _load(s, p.id)
    if run.status != "draft":
        raise CommandError("run_final", 409)
    if p.collection_date <= today():
        raise CommandError("collection_date_past", 400)
    f = fee_settings(s)
    if not (f.creditor_name and f.creditor_iban and f.creditor_id):
        raise CommandError("creditor_missing", 409)
    _fill(s, run, f)  # what is collected is what the data says now
    s.flush()
    look = club_settings.load(s, "look", club_settings.ClubLook)
    debits = []
    for item in s.scalars(select(FeeItem).where(FeeItem.run_id == run.id, FeeItem.problem == "")):
        payer = s.get(Member, item.payer_member_id) if item.payer_member_id else None
        if payer is None or not payer.mandate_signed_on or not payer.mandate_ref:
            continue
        lines = [Line(**x) for x in json.loads(item.lines)]
        names = ", ".join(dict.fromkeys(x.name for x in lines))
        try:
            debtor_iban = crypto.decrypt(payer.iban_enc)
        except crypto.InvalidToken as exc:
            raise CommandError("data_key_wrong", 500) from exc
        debits.append(sepa.Debit(
            end_to_end_id=f"VH{run.id}-{item.id}", amount_cents=item.amount_cents, mandate_id=payer.mandate_ref,
            mandate_signed_on=date.fromisoformat(payer.mandate_signed_on),
            debtor_name=payer.account_holder or f"{payer.first_name} {payer.last_name}", debtor_iban=debtor_iban,
            debtor_bic=payer.bic,
            remittance=f.remittance.format(club=look.short_name or look.name,
                                           period=f"{run.period_start[:7]}/{run.period_end[:7]}", names=names,
                                           member_no=payer.member_no or "")))
    if not debits:
        raise CommandError("nothing_to_collect", 409)
    message_id = f"VH-{run.id}-{datetime.now().strftime('%Y%m%d%H%M%S')}"
    xml = sepa.pain008(message_id, sepa.Creditor(f.creditor_name, f.creditor_iban, f.creditor_bic, f.creditor_id),
                       p.collection_date, debits)
    stored = filestore.store().save(s, f"sepa-{run.period_start}-{run.period_end}.xml", "application/xml", xml,
                                    encrypt=True)
    run.status, run.collection_date, run.message_id = "final", p.collection_date.isoformat(), message_id
    run.file_id, run.finalized_at = stored.id, utcnow()
    s.flush()
    return _run_detail(s, run)


@command("fee_run_file", "The SEPA file of a final run, for the upload to online banking. Every download is written "
         "to the audit log.", input=ById, output=None, method="GET", path="/fees/runs/{id}/file", tag="fees",
         audit=True)
def fee_run_file(ctx: Context, p: ById) -> FileResult:
    modules.require(ctx, MODULE)
    run = _load(ctx.session, p.id)
    row = ctx.session.get(StoredFile, run.file_id) if run.file_id else None
    if row is None:
        raise NotFound()
    return FileResult(filestore.store().read(row), row.media_type, row.sha256[:16], filename=row.name)


@command("fee_run_delete", "Delete a fee run with its SEPA file (a draft, or a final run the bank did not take); "
         "then it can be made again.", input=ById, output=Ok, method="DELETE", path="/fees/runs/{id}", tag="fees")
def fee_run_delete(ctx: Context, p: ById) -> Ok:
    modules.require(ctx, MODULE)
    s = ctx.session
    run = _load(s, p.id)
    row = s.get(StoredFile, run.file_id) if run.file_id else None
    s.delete(run)
    s.flush()
    if row is not None:
        filestore.store().delete(s, row)
    return Ok()
