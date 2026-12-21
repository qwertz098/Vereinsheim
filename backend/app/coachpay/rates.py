"""Commands of the coach payments for what runs build on: settings, rates (club, department, group, person; per
session or per hour; for coaches and helpers; valid from a day, history kept), the table of yearly allowances, the
allowance each person uses with what is used and left, and the declarations "I do not claim the allowance elsewhere".
Right "coachpay" (board, treasurer)."""

import hashlib
from datetime import date
from typing import Annotated, Literal

from pydantic import Field, StringConstraints
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .. import demoguard, filestore, iban, money
from .. import settings as club_settings
from ..archive import check_not_archived
from ..attendance.models import AttEntry, AttSession
from ..commands import CommandError, Context, FileResult, NotFound, command
from ..dates import today
from ..models import Department, Member, SportGroup, StoredFile
from ..schemas import ById, Empty, In, Ok, Out
from . import core
from .models import CpAllowance, CpDeclaration, CpItem, CpPerson, CpRate, CpRun

TAG = "coachpay"
Amount = Annotated[int, Field(ge=0, le=100_000_00)]  # minor units
Year = Annotated[int, Field(ge=2000, le=2100)]


# --- settings --------------------------------------------------------------------------------------------------------

class SettingsOut(Out):
    period: str
    payer_name: str
    payer_iban: str
    payer_bic: str
    remittance: str
    warn_percent: int
    currency: str
    sepa: bool  # euros: a SEPA transfer file; other currencies: a list
    payer_shown: str  # the account that pays (own or the fee settings'), masked; "" when none
    payer_ready: bool


def payer(s: Session) -> tuple[str, str, str]:
    """Name, IBAN and BIC the club pays from: the module's own, else the club's account of the fee settings."""
    from ..feeruns import fee_settings

    cfg = core.load_settings(s)
    if cfg.payer_iban:
        return cfg.payer_name or club_settings.load(s, "look", club_settings.ClubLook).name, cfg.payer_iban, \
            cfg.payer_bic
    f = fee_settings(s)
    return f.creditor_name or club_settings.load(s, "look", club_settings.ClubLook).name, f.creditor_iban, \
        f.creditor_bic


def _settings_out(s: Session) -> SettingsOut:
    cfg = core.load_settings(s)
    name, account, _ = payer(s)
    cur = club_settings.currency(s)
    return SettingsOut(**cfg.model_dump(), currency=cur, sepa=money.is_sepa_currency(cur),
                       payer_shown=f"{name}, {iban.masked(account)}" if account else "",
                       payer_ready=bool(account) and iban.problem(account) is None)


@command("coachpay_settings", "Settings of the coach payments: period of the runs, the account the club pays from, "
         "the purpose of the transfers, when to warn about the allowance.", input=Empty, output=SettingsOut,
         method="GET", path="/coachpay/settings", tag=TAG)
def coachpay_settings(ctx: Context, _: Empty) -> SettingsOut:
    core.require(ctx)
    return _settings_out(ctx.session)


class SettingsUpdate(In):
    period: core.Period | None = None
    payer_name: Annotated[str, StringConstraints(max_length=70)] | None = None
    payer_iban: Annotated[str, StringConstraints(max_length=42)] | None = None  # "": the fee settings' account
    payer_bic: Annotated[str, StringConstraints(max_length=11)] | None = None
    remittance: Annotated[str, StringConstraints(min_length=1, max_length=140)] | None = None
    warn_percent: int | None = Field(default=None, ge=1, le=100)


PLACEHOLDERS = ("club", "period", "name")


@command("coachpay_settings_update", "Change the settings of the coach payments; fields left out stay.",
         input=SettingsUpdate, output=SettingsOut, method="PATCH", path="/coachpay/settings", tag=TAG)
def coachpay_settings_update(ctx: Context, p: SettingsUpdate) -> SettingsOut:
    core.require(ctx)
    s = ctx.session
    changes = p.model_dump(exclude_none=True)
    if changes.get("payer_iban"):
        changes["payer_iban"] = iban.normalise(changes["payer_iban"])
        if iban.problem(changes["payer_iban"]):
            raise CommandError("cp_bad_iban", 400)
        if not demoguard.iban_allowed(changes["payer_iban"]):  # no real bank data in the public demo
            raise CommandError("demo_iban", 400, demoguard.TEST_IBANS[0])
    if changes.get("payer_bic"):
        changes["payer_bic"] = iban.normalise_bic(changes["payer_bic"])
        if not iban.bic_ok(changes["payer_bic"]):
            raise CommandError("cp_bad_bic", 400)
    if "remittance" in changes:
        import re

        if any(x not in PLACEHOLDERS for x in re.findall(r"\{([^{}]*)\}", changes["remittance"])):
            raise CommandError("cp_bad_placeholder", 400, ", ".join("{" + x + "}" for x in PLACEHOLDERS))
    club_settings.store(s, core.KEY, core.load_settings(s).model_copy(update=changes))
    return _settings_out(s)


# --- rates -----------------------------------------------------------------------------------------------------------

Scope = Literal["club", "department", "group", "member"]


class RateOut(Out):
    id: int
    scope: str
    scope_id: int
    scope_name: str  # the department's, group's or person's name ("" for the club)
    role: str
    unit: str
    amount: int
    valid_from: date
    used: bool  # a final run paid with it: it stays as it is (add a new rate from a later day)
    licences: list[str] = []  # a person's rate: their valid coaching licences (module "qualifications")


class Rates(Out):
    items: list[RateOut]
    currency: str
    minor_units: int


def _scope_names(s: Session, rows: list[CpRate]) -> dict[tuple[str, int], str]:
    out: dict[tuple[str, int], str] = {}
    for d in s.scalars(select(Department).where(Department.id.in_([r.scope_id for r in rows
                                                                    if r.scope == "department"]))):
        out[("department", d.id)] = d.name
    for g in s.scalars(select(SportGroup).where(SportGroup.id.in_([r.scope_id for r in rows if r.scope == "group"]))):
        out[("group", g.id)] = g.name
    ids = [r.scope_id for r in rows if r.scope == "member"]
    for m in s.scalars(select(Member).where(Member.id.in_(ids))):
        out[("member", m.id)] = f"{m.first_name} {m.last_name}"
    return out


def _rate_out(r: CpRate, names: dict[tuple[str, int], str], used: set[int],
              labels: dict[int, list[str]] | None = None) -> RateOut:
    return RateOut(id=r.id, scope=r.scope, scope_id=r.scope_id, scope_name=names.get((r.scope, r.scope_id), ""),
                   role=r.role, unit=r.unit, amount=r.amount, valid_from=date.fromisoformat(r.valid_from),
                   used=r.id in used, licences=(labels or {}).get(r.scope_id, []) if r.scope == "member" else [])


@command("coachpay_rates", "Every rate with its scope (club, department, group, person), role, unit (per session or "
         "per hour), amount and the day it is valid from; the most specific scope wins.", input=Empty,
         output=Rates, method="GET", path="/coachpay/rates", tag=TAG)
def coachpay_rates(ctx: Context, _: Empty) -> Rates:
    core.require(ctx)
    s = ctx.session
    order = {"club": 0, "department": 1, "group": 2, "member": 3}
    rows = sorted(s.scalars(select(CpRate)), key=lambda r: (order[r.scope], r.scope_id, r.role, r.valid_from))
    names = _scope_names(s, rows)
    used = core.used_rate_ids(s)
    cur = club_settings.currency(s)
    labels = core.labels_of(s, {r.scope_id for r in rows if r.scope == "member"})
    return Rates(items=[_rate_out(r, names, used, labels) for r in rows], currency=cur,
                 minor_units=money.minor_units(cur))


class RateIn(In):
    id: int | None = None  # change a rate no final run used yet
    scope: Scope
    scope_id: int = 0  # the department, group or member (0 for the club)
    role: Literal["coach", "helper"]
    unit: Literal["session", "hour"]
    amount: Amount
    valid_from: date


def _check_scope(s: Session, scope: str, scope_id: int) -> None:
    if scope == "club":
        if scope_id != 0:
            raise CommandError("cp_bad_scope", 400)
        return
    model = {"department": Department, "group": SportGroup, "member": Member}[scope]
    found = s.get(model, scope_id)
    if found is None:
        raise CommandError("cp_bad_scope", 400)
    if isinstance(found, Member):
        check_not_archived(found)


@command("coachpay_rate_save", "Add a rate (or change one no final run used: a used rate stays, add a new one from a "
         "later day). One rate per scope, role and day.", input=RateIn, output=RateOut, method="POST",
         path="/coachpay/rates", tag=TAG)
def coachpay_rate_save(ctx: Context, p: RateIn) -> RateOut:
    core.require(ctx)
    s = ctx.session
    _check_scope(s, p.scope, p.scope_id)
    row: CpRate
    if p.id is None:
        row = CpRate(created_by=ctx.actor)
    else:
        found = s.get(CpRate, p.id)
        if found is None:
            raise NotFound()
        if found.id in core.used_rate_ids(s):
            raise CommandError("cp_rate_used", 409)
        row = found
    clash = s.scalar(select(CpRate.id).where(CpRate.scope == p.scope, CpRate.scope_id == p.scope_id,
                                             CpRate.role == p.role, CpRate.valid_from == p.valid_from.isoformat(),
                                             CpRate.id != (p.id or 0)))
    if clash is not None:
        raise CommandError("cp_rate_exists", 409, p.valid_from.isoformat())
    row.scope, row.scope_id, row.role, row.unit, row.amount = p.scope, p.scope_id, p.role, p.unit, p.amount
    row.valid_from = p.valid_from.isoformat()
    if row.id is None:
        s.add(row)
    s.flush()
    core.recompute_drafts(s)
    return _rate_out(row, _scope_names(s, [row]), set())


@command("coachpay_rate_delete", "Remove a rate that no final run used (drafts are computed again).", input=ById,
         output=Ok, method="DELETE", path="/coachpay/rates/{id}", tag=TAG)
def coachpay_rate_delete(ctx: Context, p: ById) -> Ok:
    core.require(ctx)
    s = ctx.session
    row = s.get(CpRate, p.id)
    if row is None:
        raise NotFound()
    if row.id in core.used_rate_ids(s):
        raise CommandError("cp_rate_used", 409)
    s.delete(row)
    s.flush()
    core.recompute_drafts(s)
    return Ok()


# --- allowances ------------------------------------------------------------------------------------------------------

class AllowanceRow(Out):
    year: int
    uel: int | None  # Übungsleiterpauschale (§ 3 Nr. 26 EStG); None: none known for the year
    ehrenamt: int | None  # Ehrenamtspauschale (§ 3 Nr. 26a EStG)
    uel_default: bool  # the shipped amount (not entered by the club)
    ehrenamt_default: bool


class Allowances(Out):
    items: list[AllowanceRow]
    currency: str


@command("coachpay_allowances", "The yearly tax-free amounts (Übungsleiterpauschale, Ehrenamtspauschale) per year: "
         "as the club entered them, else the shipped defaults for euro clubs.", input=Empty, output=Allowances,
         method="GET", path="/coachpay/allowances", tag=TAG)
def coachpay_allowances(ctx: Context, _: Empty) -> Allowances:
    core.require(ctx)
    s = ctx.session
    stored = {(a.year, a.kind): a.amount for a in s.scalars(select(CpAllowance))}
    this = today().year
    years = sorted({y for y, _ in stored} | {this - 1, this, this + 1}, reverse=True)
    cur = club_settings.currency(s)
    items = []
    for y in years:
        vals = {k: stored.get((y, k), core.default_allowance(y, k, cur)) for k in ("uel", "ehrenamt")}
        items.append(AllowanceRow(year=y, uel=vals["uel"], ehrenamt=vals["ehrenamt"],
                                  uel_default=(y, "uel") not in stored, ehrenamt_default=(y, "ehrenamt") not in stored))
    return Allowances(items=items, currency=cur)


class AllowanceIn(In):
    year: Year
    kind: Literal["uel", "ehrenamt"]
    amount: Amount | None  # None: back to the shipped default


@command("coachpay_allowance_set", "Enter the amount of an allowance for a year (null: back to the default). Drafts "
         "are computed again.", input=AllowanceIn, output=Allowances, method="PUT", path="/coachpay/allowances",
         tag=TAG)
def coachpay_allowance_set(ctx: Context, p: AllowanceIn) -> Allowances:
    core.require(ctx)
    s = ctx.session
    row = s.get(CpAllowance, (p.year, p.kind))
    if p.amount is None:
        if row is not None:
            s.delete(row)
    elif row is None:
        s.add(CpAllowance(year=p.year, kind=p.kind, amount=p.amount))
    else:
        row.amount = p.amount
    s.flush()
    core.recompute_drafts(s)
    return coachpay_allowances(ctx, Empty())


# --- people ----------------------------------------------------------------------------------------------------------

class DeclarationOut(Out):
    id: int
    declared_on: date
    note: str
    file_name: str  # "" without a file


class PersonOut(Out):
    member_id: int
    name: str
    allowance: str  # uel | ehrenamt | none
    limit: int | None
    paid: int  # final runs paid in the year
    planned: int  # in draft runs of the year
    remaining: int | None
    percent: int  # of the limit, paid and planned (0 without a limit)
    declaration: DeclarationOut | None
    account: bool  # the member has an IBAN or other account details
    archived: bool
    licences: list[str] = []  # valid coaching licences (module "qualifications")


class People(Out):
    year: int
    items: list[PersonOut]
    warn_percent: int


class YearIn(In):
    year: Year | None = None  # this year


def people(s: Session, year: int, only: list[int] | None = None) -> list[PersonOut]:
    ids: set[int] = set(s.scalars(select(AttEntry.member_id).join(AttSession).where(
        AttEntry.role.in_(core.LEAD), AttEntry.status == "present", AttSession.day >= f"{year}-01-01",
        AttSession.day <= f"{year}-12-31", AttEntry.member_id.is_not(None))))
    ids |= {mid for mid in s.scalars(select(CpItem.member_id).join(CpRun).where(
        CpRun.status != "cancelled", CpItem.allowance_year == year)) if mid is not None}
    ids |= set(s.scalars(select(CpPerson.member_id)))
    ids |= set(s.scalars(select(CpDeclaration.member_id).where(CpDeclaration.year == year)))
    if only is not None:
        ids &= set(only)
    members = list(s.scalars(select(Member).where(Member.id.in_(ids))
                             .order_by(Member.last_name.collate("vh_fold"), Member.first_name.collate("vh_fold"))))
    kinds = core.allowance_of(s, ids)
    paid = core.used_in_year(s, ids, year)
    planned: dict[int, int] = {}
    for mid, amount in s.execute(select(CpItem.member_id, func.sum(CpItem.amount)).join(CpRun).where(
            CpRun.status == "draft", CpItem.allowance_year == year, CpItem.member_id.in_(ids))
            .group_by(CpItem.member_id)).all():
        if mid is not None:
            planned[mid] = int(amount or 0)
    labels = core.labels_of(s, ids)
    decl = {d.member_id: d for d in s.scalars(select(CpDeclaration).where(
        CpDeclaration.member_id.in_(ids), CpDeclaration.year == year))}
    names = {f.id: f.name for f in s.scalars(select(StoredFile).where(
        StoredFile.id.in_([d.file_id for d in decl.values() if d.file_id])))}
    out = []
    for m in members:
        kind = kinds[m.id]
        limit = core.allowance_limit(s, year, kind)
        total = paid.get(m.id, 0) + planned.get(m.id, 0)
        d = decl.get(m.id)
        out.append(PersonOut(
            member_id=m.id, name=f"{m.first_name} {m.last_name}", allowance=kind, limit=limit,
            paid=paid.get(m.id, 0), planned=planned.get(m.id, 0),
            remaining=None if limit is None else limit - paid.get(m.id, 0),
            percent=round(100 * total / limit) if limit else 0,
            declaration=DeclarationOut(id=d.id, declared_on=date.fromisoformat(d.declared_on), note=d.note,
                                       file_name=names.get(d.file_id or 0, "")) if d else None,
            account=bool(m.iban_enc or m.account_enc), archived=m.archived_on is not None,
            licences=labels.get(m.id, [])))
    return out


@command("coachpay_people", "Everyone paid or leading sessions in a year: the allowance that applies, its amount, "
         "what final runs paid and drafts plan, what is left, and the declaration of the year.", input=YearIn,
         output=People, method="GET", path="/coachpay/people", tag=TAG)
def coachpay_people(ctx: Context, p: YearIn) -> People:
    core.require(ctx)
    year = p.year or today().year
    return People(year=year, items=people(ctx.session, year), warn_percent=core.load_settings(ctx.session).warn_percent)


class PersonIn(In):
    member_id: int
    allowance: core.Allowance


@command("coachpay_person_update", "Choose the allowance that applies to a person's payments (uel: "
         "Übungsleiterpauschale, ehrenamt: Ehrenamtspauschale, none). Drafts are computed again.", input=PersonIn,
         output=Ok, method="PATCH", path="/coachpay/people/{member_id}", tag=TAG)
def coachpay_person_update(ctx: Context, p: PersonIn) -> Ok:
    core.require(ctx)
    s = ctx.session
    m = s.get(Member, p.member_id)
    if m is None:
        raise NotFound()
    check_not_archived(m)
    row = s.get(CpPerson, p.member_id)
    if row is None:
        s.add(CpPerson(member_id=p.member_id, allowance=p.allowance))
    else:
        row.allowance = p.allowance
    s.flush()
    core.recompute_drafts(s)
    return Ok()


class DeclarationIn(In):
    member_id: int
    year: Year
    declared_on: date
    note: Annotated[str, StringConstraints(max_length=500)] = ""
    file: str | None = None  # the signed declaration as a data URL (photo or PDF); left out: only the date
    file_name: Annotated[str, StringConstraints(max_length=200)] = ""


def _parse_file(value: str, name: str):  # noqa: ANN202 - pettycash.core.Receipt
    """A signed paper as photo or PDF: checked like the petty cash's receipts (photos made anew, PDFs strictly)."""
    from ..pettycash.core import parse_receipt

    try:
        return parse_receipt(value, name or "declaration")
    except CommandError as exc:
        raise CommandError("cp_bad_file", 400) from exc


@command("coachpay_declaration_save", "Record the person's declaration for a year that they do not claim the "
         "allowance elsewhere: the day, a note, optionally the signed paper (photo or PDF, stored encrypted).",
         input=DeclarationIn, output=DeclarationOut, method="POST", path="/coachpay/declarations", tag=TAG)
def coachpay_declaration_save(ctx: Context, p: DeclarationIn) -> DeclarationOut:
    core.require(ctx)
    s = ctx.session
    m = s.get(Member, p.member_id)
    if m is None:
        raise NotFound()
    check_not_archived(m)
    if p.declared_on > today():
        raise CommandError("cp_future", 400)
    paper = _parse_file(p.file, p.file_name) if p.file else None
    row = s.scalar(select(CpDeclaration).where(CpDeclaration.member_id == p.member_id, CpDeclaration.year == p.year))
    if row is None:
        row = CpDeclaration(member_id=p.member_id, year=p.year, declared_on="", recorded_by=ctx.actor)
        s.add(row)
    row.declared_on, row.note, row.recorded_by = p.declared_on.isoformat(), p.note, ctx.actor
    s.flush()
    name = ""
    if paper is not None:
        old = s.get(StoredFile, row.file_id) if row.file_id else None
        stored = filestore.store().save(s, paper.name, paper.media_type, paper.data, True, f"cp_declaration:{row.id}")
        row.file_id = stored.id
        s.flush()
        if old is not None:
            filestore.delete(s, old)
        name = stored.name
    elif row.file_id:
        f = s.get(StoredFile, row.file_id)
        name = f.name if f else ""
    return DeclarationOut(id=row.id, declared_on=p.declared_on, note=row.note, file_name=name)


@command("coachpay_declaration_delete", "Remove a declaration recorded by mistake (with its file); refused once a "
         "final run paid under the allowance of its year (it is that run's voucher).", input=ById,
         output=Ok, method="DELETE", path="/coachpay/declarations/{id}", tag=TAG)
def coachpay_declaration_delete(ctx: Context, p: ById) -> Ok:
    core.require(ctx)
    s = ctx.session
    row = s.get(CpDeclaration, p.id)
    if row is None:
        raise NotFound()
    if row.member_id is None or core.relying_runs(s, row.member_id, row.year):
        raise CommandError("cp_declaration_used", 409)  # a voucher of a final run: it stays
    f = s.get(StoredFile, row.file_id) if row.file_id else None
    s.delete(row)
    s.flush()
    if f is not None:
        filestore.delete(s, f)
    return Ok()


@command("coachpay_declaration_file", "The signed declaration as uploaded (written to the audit log).", input=ById,
         output=None, method="GET", path="/coachpay/declarations/{id}/file", tag=TAG, audit=True, write=True)
def coachpay_declaration_file(ctx: Context, p: ById) -> FileResult:
    core.require(ctx)
    s = ctx.session
    row = s.get(CpDeclaration, p.id)
    f = s.get(StoredFile, row.file_id) if row and row.file_id else None
    if f is None:
        raise NotFound()
    data = filestore.read(f)
    return FileResult(data, f.media_type, hashlib.sha256(data).hexdigest()[:16], filename=f.name)
