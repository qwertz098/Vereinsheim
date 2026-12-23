"""Fees module: settings, categories, rates, the fee details of members, and fee runs with their SEPA file.

Direct debit is optional (Kristian, 2026-12-21: "sepa ist ja nicht immer aktiv in jedem verein"): it needs the euro
and the setting `direct_debit`. Without it (or for members who pay by transfer or in cash) a final run asks for
payment with payment requests (payrequests.py) instead of a SEPA file.

A fee run is made for one period as a draft (nothing leaves the house); the board checks it, then makes it final with
a collection date, which writes the pain.008 file to the file store. A draft can be computed again at any time (after
corrections) or deleted. A final run is never deleted: if the bank refused its file, it is cancelled (rows and file
stay, for the record) and the period can be run again. Who joins after the main run of a period is collected by a
supplementary run, which takes only what the final runs of the period have not collected yet.
"""

import json
import re
from dataclasses import dataclass, field, replace
from datetime import date, timedelta
from typing import Annotated, Literal

from pydantic import BaseModel, Field, StringConstraints, model_validator
from sqlalchemy import ColumnElement, delete, func, or_, select
from sqlalchemy.orm import Session, selectinload

from . import amendments, commands, crypto, demoguard, fees, filestore, iban, modules, money, qrpay, releases, sepa
from . import settings as club_settings
from .archive import check_not_archived
from .commands import CommandError, Context, FileResult, NotFound, command
from .dates import local, parse, today
from .i18n import message
from .models import (
    AdmissionFee,
    Department,
    Family,
    FeeCategory,
    FeeItem,
    FeeRate,
    FeeRun,
    Member,
    MemberDepartment,
    MemberFee,
    MemberPeriod,
    ReleaseHold,
    StoredFile,
    utcnow,
)
from .schemas import ById, Empty, In, Name, Ok, Out

MODULE = "fees"
Cents = Annotated[int, Field(ge=0, le=100_000_00)]  # in the currency's minor unit (cents, yen …)
PaymentMethod = Literal["sepa", "transfer", "cash"]


# --- settings --------------------------------------------------------------------------------------------------------

class FeeSettings(BaseModel):
    period_months: Literal[1, 3, 6, 12] = 6
    year_start_month: int = Field(default=1, ge=1, le=12)
    notice_weeks: int = Field(default=6, ge=0, le=52)
    proration: fees.Proration = "month"
    # a family pays at most what its members would pay alone, per scope (decisions 2026-12-21: "Familienbeitrag zur
    # deckelung vorschlagen"; fees.charges); off by default, a draft run proposes it where a family fee is higher
    family_cap: bool = False
    # what a month costs in which the membership rests, in percent (Kristian, 2026-12-22: nothing; fees.charges)
    paused_percent: int = Field(default=0, ge=0, le=100)
    creditor_name: str = ""
    creditor_iban: str = ""
    creditor_bic: str = ""
    creditor_id: str = ""  # Gläubiger-Identifikationsnummer
    # the creditor's address: printed on the mandate in the signed application
    creditor_street: str = ""
    creditor_postcode: str = ""
    creditor_city: str = ""
    creditor_country: str = "DE"
    remittance: str = "{club} {period} {names}"  # placeholders: see PLACEHOLDERS
    # admission fees are charged for joinings from this day on (None: no admission fees); earlier ones were settled
    # before Vereinsheim
    admission_from: date | None = None
    # fee runs automatic or by hand (Kristian, 2026-12-20: "Lasse den Admin entscheiden automatische oder manuelle
    # zahlläufe"): automatic means after a period has ended Vereinsheim makes the draft run itself, for periods
    # starting on or after runs_from; checking and finalizing stay with the board. A new install runs by hand.
    auto_draft: bool = False
    runs_from: date | None = None  # automatic drafts only for periods from this day on (None: none yet)
    # SEPA direct debit (only in euros): off, members pay by transfer or in cash after a payment request
    direct_debit: bool = True
    payment_days: int = Field(default=14, ge=0, le=365)  # payment requests: pay within this many days of finalizing
    # the club's account for transfers when it has no IBAN (a US account with routing number …); else creditor_iban
    account_details: str = ""
    # the customer id a Swiss bank gave with a QR-IBAN; QR references start with it (digits, "" for none)
    qr_reference_prefix: str = ""


class FeeSettingsOut(Out, FeeSettings):
    ready: bool  # creditor data complete: a SEPA file can be made
    currency: str  # the club's currency (settings: club_currency_update)
    sepa: bool  # direct debit in use: euro and direct_debit on
    can_change_currency: bool  # no fee run has been made final yet
    warnings: list[str]  # hints in the reader's language (the club's address in another country than its IBAN)


class FeeSettingsUpdate(In):
    period_months: Literal[1, 3, 6, 12] | None = None
    year_start_month: int | None = Field(default=None, ge=1, le=12)
    notice_weeks: int | None = Field(default=None, ge=0, le=52)
    proration: fees.Proration | None = None
    family_cap: bool | None = None
    paused_percent: int | None = Field(default=None, ge=0, le=100)
    creditor_name: Annotated[str, StringConstraints(max_length=70)] | None = None
    creditor_iban: Annotated[str, StringConstraints(max_length=42)] | None = None
    creditor_bic: Annotated[str, StringConstraints(max_length=11)] | None = None
    creditor_id: Annotated[str, StringConstraints(max_length=35)] | None = None
    creditor_street: Annotated[str, StringConstraints(max_length=200)] | None = None
    creditor_postcode: Annotated[str, StringConstraints(max_length=12)] | None = None
    creditor_city: Annotated[str, StringConstraints(max_length=200)] | None = None
    creditor_country: Annotated[str, StringConstraints(pattern=r"^[A-Za-z]{2}$")] | None = None
    remittance: Annotated[str, StringConstraints(min_length=1, max_length=140)] | None = None
    admission_from: date | None = None  # null: no admission fees
    auto_draft: bool | None = None
    runs_from: date | None = None  # null: no automatic drafts until set
    direct_debit: bool | None = None  # refused for another currency than the euro
    payment_days: int | None = Field(default=None, ge=0, le=365)
    account_details: Annotated[str, StringConstraints(max_length=200)] | None = None
    qr_reference_prefix: Annotated[str, StringConstraints(max_length=40)] | None = None


PLACEHOLDERS = ("club", "period", "names", "member_no")
_PLACEHOLDER = re.compile(r"\{([^{}]*)\}")


def remittance_text(template: str, values: dict[str, str]) -> str:
    """The purpose with its placeholders filled in (plain replacement, no format language)."""
    return _PLACEHOLDER.sub(lambda m: values.get(m.group(1), m.group(0)), template)


def remittance_problem(template: str) -> bool:
    return any(name not in PLACEHOLDERS for name in _PLACEHOLDER.findall(template))


def fee_settings(s: Session) -> FeeSettings:
    return club_settings.load(s, "fees", FeeSettings)


def uses_sepa(s: Session, f: FeeSettings | None = None) -> bool:
    """Whether the club collects by SEPA direct debit: only in euros, and only with the setting on."""
    return money.is_sepa_currency(club_settings.currency(s)) and (f or fee_settings(s)).direct_debit


def payment_method(stored: str, sepa_on: bool) -> PaymentMethod:
    """How a member pays: cash or transfer as set; else (and for "sepa" when the club does not collect) the club's
    way: direct debit where it collects, transfer otherwise."""
    if stored in ("cash", "transfer"):
        return stored  # type: ignore[return-value]
    return "sepa" if sepa_on else "transfer"


def _finalized(s: Session) -> bool:
    return s.scalar(select(FeeRun.id).where(FeeRun.status != "draft").limit(1)) is not None


def _settings_out(s: Session, f: FeeSettings, lang: str = "en") -> FeeSettingsOut:
    ready = bool(f.creditor_name and f.creditor_iban and f.creditor_id)
    warnings = []
    country = f.creditor_iban[:2]
    if f.creditor_iban and (f.creditor_street or f.creditor_city) and f.creditor_country != country:
        warnings.append(message("iban_country_differs", lang, f.creditor_country, country))
    return FeeSettingsOut(**f.model_dump(), ready=ready, currency=club_settings.currency(s), sepa=uses_sepa(s, f),
                          can_change_currency=not _finalized(s), warnings=warnings)


@command("fee_settings", "Fee periods, notice, proration and the club's creditor data for SEPA.", input=Empty,
         output=FeeSettingsOut, method="GET", path="/fees/settings", tag="fees")
def fee_settings_get(ctx: Context, _: Empty) -> FeeSettingsOut:
    modules.require(ctx, MODULE)
    return _settings_out(ctx.session, fee_settings(ctx.session), ctx.lang)


@command("fee_settings_update", "Change fee settings. Fields left out stay.", input=FeeSettingsUpdate,
         output=FeeSettingsOut, method="PATCH", path="/fees/settings", tag="fees")
def fee_settings_update(ctx: Context, p: FeeSettingsUpdate) -> FeeSettingsOut:
    modules.require(ctx, MODULE)
    changes = p.model_dump(exclude_none=True)
    for name in ("admission_from", "runs_from"):  # null clears these
        if name in p.model_fields_set:
            changes[name] = getattr(p, name)
    if changes.get("direct_debit") and not money.is_sepa_currency(club_settings.currency(ctx.session)):
        raise CommandError("sepa_needs_euro", 409, club_settings.currency(ctx.session))
    current = fee_settings(ctx.session)
    if changes.get("direct_debit") and not current.direct_debit and "creditor_iban" not in changes:
        # switched on: the stored IBAN may be one only a club without SEPA could take
        value = current.creditor_iban
        if value and (problem := iban.problem(value, sepa_only=True)):
            raise CommandError(f"bad_iban_{problem}", 400, iban.grouped(value))
    if "qr_reference_prefix" in changes:
        prefix = changes["qr_reference_prefix"].replace(" ", "")
        if prefix and (not prefix.isdigit() or len(prefix) > qrpay.QRR_PREFIX_MAX):
            raise CommandError("bad_qr_prefix", 400, qrpay.QRR_PREFIX_MAX)
        changes["qr_reference_prefix"] = prefix
    if "account_details" in changes:
        changes["account_details"] = " ".join(changes["account_details"].split())
    if "creditor_iban" in changes:
        value = iban.normalise(changes["creditor_iban"])
        sepa_after = money.is_sepa_currency(club_settings.currency(ctx.session)) and changes.get(
            "direct_debit", current.direct_debit)
        if value and (problem := iban.problem(value, sepa_only=sepa_after)):
            raise CommandError(f"bad_iban_{problem}", 400, iban.grouped(value))
        if not demoguard.iban_allowed(value):
            raise CommandError("demo_iban", 400, demoguard.TEST_IBANS[0])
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
    if "creditor_country" in changes:
        changes["creditor_country"] = changes["creditor_country"].upper()
    if "remittance" in changes and remittance_problem(changes["remittance"]):
        raise CommandError("bad_remittance", 400)
    updated = current.model_copy(update=changes)
    # mandates the bank saw learn the change with their next debit
    amendments.creditor_changed(ctx.session, current.creditor_id, current.creditor_name, updated.creditor_id,
                                updated.creditor_name)
    club_settings.store(ctx.session, "fees", updated)
    return _settings_out(ctx.session, updated, ctx.lang)


class CurrencyIn(In):
    currency: Annotated[str, StringConstraints(pattern=r"^[A-Za-z]{3}$")]


class CurrencyOut(Out):
    currency: str
    minor_units: int
    sepa: bool  # direct debit in use afterwards
    converted_rates: int  # rates whose amounts were moved to the new minor unit (other number of digits)


@command("club_currency_update", "Set the club's currency (ISO 4217, e.g. EUR, CHF, GBP, USD). Refused once a fee "
         "run has been made final (its amounts are in the old currency). Amounts keep their value in major units: "
         "60.00 EUR becomes 60 JPY; drafts are computed again. Another currency than the euro switches SEPA direct "
         "debit off.", input=CurrencyIn, output=CurrencyOut, method="PUT", path="/club/currency", tag="settings")
def club_currency_update(ctx: Context, p: CurrencyIn) -> CurrencyOut:
    s = ctx.session
    new = p.currency.upper()
    if not money.valid(new):
        raise CommandError("unknown_currency", 400, new)
    old = club_settings.currency(s)
    converted = 0
    if new != old:
        if _finalized(s):
            raise CommandError("currency_locked", 409, old)
        club_settings.currency_changing(s, old, new)  # other modules: convert their amounts or refuse
        if money.minor_units(new) != money.minor_units(old):
            for r in s.scalars(select(FeeRate)):
                r.amount_cents = money.convert(r.amount_cents, old, new)
                converted += 1
            for a in s.scalars(select(AdmissionFee).where(AdmissionFee.run_id.is_(None))):
                a.waived_cents = money.convert(a.waived_cents, old, new)
        club_settings.store(s, "money", club_settings.ClubMoney(currency=new))
        f = fee_settings(s)
        if not money.is_sepa_currency(new) and f.direct_debit:
            club_settings.store(s, "fees", f.model_copy(update={"direct_debit": False}))
        s.flush()
        for run in s.scalars(select(FeeRun).where(FeeRun.status == "draft")):
            _not_waiting(s, run)
            run.currency = new
            _write(s, run, _compute(s, run, fee_settings(s)))
    return CurrencyOut(currency=new, minor_units=money.minor_units(new), sepa=uses_sepa(s), converted_rates=converted)


def leaving_day(s: Session, notice_on: date) -> date:
    """The last day of membership for a notice received on `notice_on`: by the notice period and fee periods when the
    fees module is on, else the end of that month."""
    if modules.enabled(s).get(MODULE):
        f = fee_settings(s)
        return fees.earliest_leaving(notice_on, f.period_months, f.notice_weeks, f.year_start_month)
    first_next = (notice_on.replace(day=1) + timedelta(days=32)).replace(day=1)
    return first_next - timedelta(days=1)


def creditor_address(f: FeeSettings) -> str:
    return ", ".join(x for x in (f.creditor_street, f"{f.creditor_postcode} {f.creditor_city}".strip(),
                                 f.creditor_country if f.creditor_street or f.creditor_city else "") if x)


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

RateKind = Literal["person", "family", "admission"]


class RateOut(Out):
    id: int
    kind: RateKind
    department_id: int | None
    category_id: int | None
    amount_cents: int
    valid_from: date


class RateList(Out):
    items: list[RateOut]


class RateIn(In):
    kind: RateKind = "person"  # admission: a one-off fee on joining the club or a department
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
    payment_method: PaymentMethod  # in effect: as set, else the club's way (direct debit if it collects, else transfer)
    payment_method_set: bool  # set for this member (else the club's way)
    category_now: int | None  # in effect today (by hand or by age)
    fee_clause: bool  # the signed mandate allows passing on the fee of a return the payer caused


class MemberFeeUpdate(In):
    id: int
    category_id: int | None = None  # null: by age (or the standard rate); left out: unchanged
    exempt: bool | None = None
    # sepa (direct debit; only where the club collects by direct debit), transfer or cash; null: the club's way
    payment_method: PaymentMethod | None = None
    fee_clause: bool | None = None  # the mandate signed holds the clause on return fees (set by the sign-up)


def _categories(s: Session) -> list[fees.Category]:
    return [fees.Category(c.id, c.name, c.age_from, c.age_to)
            for c in s.scalars(select(FeeCategory).order_by(FeeCategory.sort, FeeCategory.id))]


def _member_fee_out(s: Session, m: Member) -> MemberFeeOut:
    row = s.get(MemberFee, m.id)
    facts = fees.MemberFacts(id=m.id, name="", joined_on=today(), left_on=None, birth_date=parse(m.birth_date),
                             category_id=row.category_id if row else None)
    stored = row.payment_method if row else ""
    return MemberFeeOut(id=m.id, category_id=row.category_id if row else None, exempt=bool(row and row.exempt),
                        payment_method=payment_method(stored, uses_sepa(s)), payment_method_set=bool(stored),
                        category_now=fees.category_of(facts, _categories(s), today()),
                        fee_clause=bool(row and row.fee_clause))


@command("member_fee_get", "Fee category and exemption of a member.", input=ById, output=MemberFeeOut, method="GET",
         path="/members/{id}/fee", tag="fees")
def member_fee_get(ctx: Context, p: ById) -> MemberFeeOut:
    modules.require(ctx, MODULE)
    m = ctx.session.get(Member, p.id)
    if m is None:
        raise NotFound()
    return _member_fee_out(ctx.session, m)


@command("member_fee_update", "Set a member's fee category by hand (or back to by age), exempt them from fees, or "
         "set how they pay: SEPA direct debit (only where the club collects by direct debit), transfer or cash.",
         input=MemberFeeUpdate, output=MemberFeeOut, method="PATCH", path="/members/{id}/fee", tag="fees")
def member_fee_update(ctx: Context, p: MemberFeeUpdate) -> MemberFeeOut:
    modules.require(ctx, MODULE)
    s = ctx.session
    m = s.get(Member, p.id)
    if m is None:
        raise NotFound()
    check_not_archived(m)
    row = s.get(MemberFee, m.id) or MemberFee(member_id=m.id)
    if "category_id" in p.model_fields_set:
        if p.category_id is not None and s.get(FeeCategory, p.category_id) is None:
            raise CommandError("unknown_category", 400, p.category_id)
        row.category_id = p.category_id
    if p.exempt is not None:
        row.exempt = p.exempt
    if p.fee_clause is not None:
        row.fee_clause = p.fee_clause
    if "payment_method" in p.model_fields_set:
        if p.payment_method == "sepa" and not uses_sepa(s):
            raise CommandError("sepa_off", 409)
        row.payment_method = p.payment_method or ""
    s.add(row)
    s.flush()
    return _member_fee_out(s, m)


# --- admission fees --------------------------------------------------------------------------------------------------

OPEN_END = "9999-12-31"  # the end of a membership that has not ended (compares after every ISO day)


@dataclass(frozen=True)
class AdmissionDue:
    """An admission fee that follows from a joining (of the club or a department), with what is settled about it."""

    member: Member
    department_id: int | None
    due_on: date
    amount_cents: int  # gross: by the rates on due_on, or as stored when charged
    waived_all: bool
    waived_cents: int
    waive_reason: str
    charged_run_id: int | None
    charged_cents: int = 0  # what the final run charged (gross less the waiver then)
    row_id: int | None = None  # the admission_fee row holding the waiver or the charge

    @property
    def key(self) -> str:
        return f"a:{self.member.id}:{self.department_id or 0}:{self.due_on.isoformat()}"

    @property
    def to_pay(self) -> int:
        if self.charged_run_id is not None:
            return self.charged_cents
        return 0 if self.waived_all else max(0, self.amount_cents - self.waived_cents)


def _spans(m: Member) -> list[tuple[str, str]]:
    """The memberships of a member, oldest first: the earlier ones and the current one (ISO days, inclusive). A
    membership withdrawn before it began never took effect and is left out."""
    current = [] if m.withdrawn_on is not None else [(m.joined_on, m.left_on or OPEN_END)]
    return [(e.joined_on, e.left_on) for e in m.earlier] + current


def _span_of(spans: list[tuple[str, str]], day: str) -> int | None:
    return next((i for i, (a, b) in enumerate(spans) if a <= day <= b), None)


def _joinings(m: Member) -> list[tuple[int | None, int, date]]:
    """Every joining that makes an admission fee due, as (department or None, membership index, day): each membership
    of the club (it is due again on joining again) and the first joining of each department within a membership
    (coming back to a department within the same membership is no new admission; Kristian, 2026-12-20: "nur einmal
    je Mitgliedschaft")."""
    spans = _spans(m)
    first: dict[tuple[int | None, int], str] = {(None, i): a for i, (a, _) in enumerate(spans)}
    for d in m.departments:
        which = _span_of(spans, d.joined_on)
        if which is None and m.withdrawn_on is not None:
            continue  # a department of the withdrawn membership: it never began
        key = (d.department_id, len(spans) - 1 if which is None else which)
        if key not in first or d.joined_on < first[key]:
            first[key] = d.joined_on
    out = [(department_id, i, date.fromisoformat(day)) for (department_id, i), day in first.items()]
    return sorted(out, key=lambda x: (x[2], x[0] or 0))


def admissions_due(s: Session, f: FeeSettings, rates: list[fees.Rate], *, until: date | None = None,
                   member_ids: list[int] | None = None) -> list[AdmissionDue]:
    """Admission fees from joinings on or after `admission_from` (and up to `until`), plus every one a final run has
    charged (whatever the settings say now: that is history). A row in admission_fee holds a waiver or the charge;
    without a row nothing is settled yet. Exempt members owe none (what was charged before stays).

    Settled is decided per member, department and membership, not per day: a charge (or a waiver) anywhere in the
    same membership covers the department's admission there, so correcting, re-entering or deleting stints of a
    department never makes it due twice."""
    start = f.admission_from
    charged = select(AdmissionFee.member_id).where(AdmissionFee.run_id.is_not(None))
    wanted: list[ColumnElement[bool]] = [Member.id.in_(charged)]
    if start is not None:
        wanted += [Member.joined_on >= start.isoformat(),
                   Member.id.in_(select(MemberPeriod.member_id).where(MemberPeriod.joined_on >= start.isoformat())),
                   Member.id.in_(select(MemberDepartment.member_id)
                                 .where(MemberDepartment.joined_on >= start.isoformat()))]
    query = select(Member).where(or_(*wanted)).options(selectinload(Member.earlier), selectinload(Member.departments))
    if member_ids is not None:
        query = query.where(Member.id.in_(member_ids))
    members = list(s.scalars(query))
    ids = [m.id for m in members]
    rows: dict[int, list[AdmissionFee]] = {}
    for r in s.scalars(select(AdmissionFee).where(AdmissionFee.member_id.in_(ids)).order_by(AdmissionFee.id)):
        rows.setdefault(r.member_id, []).append(r)
    extra = {r.member_id: r for r in s.scalars(select(MemberFee).where(MemberFee.member_id.in_(ids)))}
    categories = _categories(s)
    out = []
    for m in members:
        spans = _spans(m)
        groups: dict[tuple[int | None, int | None], list[AdmissionFee]] = {}
        for r in rows.get(m.id, []):
            groups.setdefault((r.department_id, _span_of(spans, r.due_on)), []).append(r)
        fee = extra.get(m.id)
        used: set[int] = set()
        for department_id, which, day in _joinings(m):
            group = groups.get((department_id, which), [])
            used |= {r.id for r in group}
            done = next((r for r in group if r.run_id is not None), None)
            if done is not None:  # charged in this membership: that is the admission, whatever the days say now
                out.append(_due(m, department_id, date.fromisoformat(done.due_on), done.amount_cents, done))
                continue
            if start is None or day < start or (until is not None and day > until) or (fee and fee.exempt):
                continue
            # the waiver: the row of that day, else one kept from a day that has since been corrected
            row = next((r for r in group if r.due_on == day.isoformat()), None) or next(
                (r for r in group if r.waived_all or r.waived_cents), None)
            # the category on the joining day: by hand, else by the age on that day
            facts = fees.MemberFacts(id=m.id, name="", joined_on=day, left_on=None,
                                     birth_date=parse(m.birth_date), category_id=fee.category_id if fee else None)
            amount = fees.admission_amount(rates, department_id, fees.category_of(facts, categories, day), day)
            if amount:
                out.append(_due(m, department_id, day, amount, row))
        # charged for a joining that is no longer in the data (a department membership deleted): still history
        for r in rows.get(m.id, []):
            if r.id not in used and r.run_id is not None:
                out.append(_due(m, r.department_id, date.fromisoformat(r.due_on), r.amount_cents, r))
    return out


def _due(m: Member, department_id: int | None, day: date, amount: int, row: AdmissionFee | None) -> AdmissionDue:
    return AdmissionDue(m, department_id, day, amount, bool(row and row.waived_all), row.waived_cents if row else 0,
                        row.waive_reason if row else "", row.run_id if row else None,
                        row.charged_cents if row else 0, row.id if row else None)


def _admission_row(s: Session, due: AdmissionDue) -> AdmissionFee:
    """The row of an admission fee (made if there is none); a row kept from a corrected day moves to the day due."""
    row = s.get(AdmissionFee, due.row_id) if due.row_id is not None else None
    if row is None:
        row = AdmissionFee(member_id=due.member.id, department_id=due.department_id, due_on=due.due_on.isoformat())
        s.add(row)
    row.due_on = due.due_on.isoformat()
    return row


def department_names(s: Session) -> dict[int, str]:
    return {i: name for i, name in s.execute(select(Department.id, Department.name))}


def _department_name(names: dict[int, str], department_id: int | None) -> str:
    return names.get(department_id, "") if department_id else ""


class AdmissionOut(Out):
    member_id: int
    name: str
    department_id: int | None  # None: joining the club
    department: str
    due_on: date
    amount_cents: int
    waived_all: bool
    waived_cents: int
    waive_reason: str
    to_pay_cents: int
    charged_run_id: int | None  # the final fee run that charged it


class AdmissionList(Out):
    items: list[AdmissionOut]


class AdmissionFilter(In):
    member_id: int | None = None
    open: bool = False  # only those still to be charged


def _admission_out(due: AdmissionDue, names: dict[int, str]) -> AdmissionOut:
    m = due.member
    return AdmissionOut(member_id=m.id, name=f"{m.first_name} {m.last_name}", department_id=due.department_id,
                        department=_department_name(names, due.department_id), due_on=due.due_on,
                        amount_cents=due.amount_cents, waived_all=due.waived_all, waived_cents=due.waived_cents,
                        waive_reason=due.waive_reason, to_pay_cents=due.to_pay, charged_run_id=due.charged_run_id)


@command("admission_list", "Admission fees from joinings since the start day in the fee settings: of one member, or "
         "all those still to be charged (open). They are charged by the next fee run of the payer.",
         input=AdmissionFilter, output=AdmissionList, method="GET", path="/fees/admissions", tag="fees")
def admission_list(ctx: Context, p: AdmissionFilter) -> AdmissionList:
    modules.require(ctx, MODULE)
    s = ctx.session
    items = admissions_due(s, fee_settings(s), _rates(s), member_ids=[p.member_id] if p.member_id else None)
    if p.open:
        items = [d for d in items if d.charged_run_id is None and d.to_pay > 0]
    items.sort(key=lambda d: (d.due_on, d.member.last_name.casefold(), d.department_id or 0))
    names = department_names(s)
    return AdmissionList(items=[_admission_out(d, names) for d in items])


class WaiveIn(In):
    member_id: int
    department_id: int | None = None
    due_on: date
    waived_all: bool = False
    waived_cents: Cents = 0
    reason: Annotated[str, StringConstraints(max_length=500)] = ""

    @model_validator(mode="after")
    def _reason(self) -> "WaiveIn":
        if (self.waived_all or self.waived_cents) and not self.reason:
            raise ValueError("a waiver needs a reason")
        return self


@command("admission_waive", "Waive an admission fee in full or in part, with the reason; waived_all false and "
         "waived_cents 0 take the waiver back. Not for a fee already charged by a final run.", input=WaiveIn,
         output=AdmissionOut, method="PUT", path="/fees/admissions/waiver", tag="fees")
def admission_waive(ctx: Context, p: WaiveIn) -> AdmissionOut:
    modules.require(ctx, MODULE)
    s = ctx.session
    check_not_archived(s.get(Member, p.member_id))
    due = next((d for d in admissions_due(s, fee_settings(s), _rates(s), member_ids=[p.member_id])
                if d.department_id == p.department_id and d.due_on == p.due_on), None)
    if due is None:
        raise NotFound()
    if due.charged_run_id is not None:
        raise CommandError("admission_charged", 409, due.charged_run_id)
    if not p.waived_all and p.waived_cents > due.amount_cents:
        raise CommandError("waiver_too_high", 400)
    row = _admission_row(s, due)
    row.waived_all, row.waived_cents = p.waived_all, 0 if p.waived_all else p.waived_cents
    row.waive_reason = p.reason if (p.waived_all or p.waived_cents) else ""
    s.flush()
    fresh = replace(due, waived_all=row.waived_all, waived_cents=row.waived_cents, waive_reason=row.waive_reason,
                    row_id=row.id)
    return _admission_out(fresh, department_names(s))


# --- fee runs --------------------------------------------------------------------------------------------------------

# Why an item is not in the SEPA file. Payers with these problems stay in the run, marked, so the board sees them.
# "cash" and "transfer" are no problems: the payer pays in cash or by transfer after a payment request (also every
# payer of a club that does not collect by direct debit), so the item is not in the file either.
# "return_stop": the payer's last debit came back for a reason that forbids collecting again (MD06 refund, AC04
# account closed …) until a new mandate is given (payments/core.py RETURN_REASONS).
PROBLEMS = ("no_payer", "cash", "transfer", "no_mandate", "iban_not_sepa", "mandate_future", "mandate_expired",
            "needs_address", "bad_name", "return_stop")
Problem = Literal["", "no_payer", "cash", "transfer", "no_mandate", "iban_not_sepa", "mandate_future",
                  "mandate_expired", "needs_address", "bad_name", "return_stop"]
NOT_PROBLEMS = ("cash", "transfer")
MANDATE_MONTHS = 36  # a mandate not used for 36 months lapses (SEPA rulebook)


class Line(BaseModel):
    # what is charged: p:<member>:<department or 0>, f:<family>:<department or 0>,
    # a:<member>:<department or 0>:<due day> (admission fee), o:<item> (the open amount of an earlier claim, carried
    # over), x:<further claim> (a return debit fee …), c:<item> (a credit of an earlier claim used; negative)
    # (payments/claims.py)
    key: str
    member_id: int
    name: str
    department_id: int | None
    department: str  # "" = base fee
    kind: Literal["person", "family", "admission", "carry", "claim", "credit"]
    months: int
    amount_cents: int  # a family fee is shown on its first line, the others have 0
    due_on: date | None = None  # admission fees: the joining day that made it due
    # carry: the period of the earlier run ("2026-01-01/2026-06-30"); claim: its kind and note ("return_fee|AM04")
    note: str = ""
    # family fees higher than the members' individual fees together (first line only): the family fee for the
    # months, the individual sum, and whether the cap made it the amount (setting family_cap)
    family_cents: int | None = None
    individual_cents: int | None = None
    capped: bool = False
    # the family fee differs from the previous period's because of the family cap (first capped run of the family, or
    # capped then and another amount now): the debit changes, so its payer gets a pre-notification
    cap_changed: bool = False
    # how many of the months the membership rested (charged at the lower rate), and how many more it rested and cost
    # nothing (a family fee says so on its first line)
    resting: int | None = None
    rest_free: int | None = None


# Line fields stored only when set (older lines keep the same text, so a draft does not count as changed)
_OPTIONAL = ("due_on", "note", "family_cents", "individual_cents", "capped", "cap_changed", "resting",
             "rest_free")
# line kinds that make a debit differ from the fees alone (payments/claims.py); a cap_changed line does too
CHANGES_DEBIT = ("carry", "credit", "claim")


def changes_debit(line: dict) -> bool:
    """Whether a stored line makes its debit differ from what the payer expects: carried amounts, credits, further
    claims, or a family fee changed by the family cap."""
    return line.get("kind") in CHANGES_DEBIT or bool(line.get("cap_changed"))


def _stored_line(x: Line) -> dict:
    unset = {k for k in _OPTIONAL if (v := getattr(x, k)) is None or v is False or v == ""}
    return x.model_dump(mode="json", exclude=unset)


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
    # SEPA amendment details the debit carries (final: carried; draft: would carry now; amendments.KINDS)
    amendment: list[Literal["mandate_ref", "iban", "account", "creditor_id", "creditor_name"]] = []


class RunOut(Out):
    id: int
    period_start: date
    period_end: date
    kind: Literal["main", "supplement", "extra"]
    status: Literal["draft", "final", "cancelled"]
    collection_date: date | None
    total_cents: int
    collectable_cents: int  # draft: what would go into the file now; final: what the file collects
    payers: int
    problems: int  # payers who cannot be collected by direct debit (cash and transfer payers not counted)
    cash: int  # payers who pay in cash
    cash_cents: int  # what they owe (outside the SEPA file)
    transfer: int  # payers who pay by transfer (a payment request)
    transfer_cents: int
    currency: str  # of the amounts (the club's currency when the run was made)
    due_on: date | None  # final: by when payment requests ask to pay
    requests: int  # final: payers who get a payment request (not in the SEPA file, with a payer)
    amended: int  # debits that carry SEPA amendment details (a changed mandate or creditor data)
    changed_debits: int  # debits that differ from the fees alone (carried amounts, credits, further claims, the cap)
    family_over: int  # family fees higher than the members' fees alone, not capped (a draft proposes the cap)
    family_capped: int  # family fees lowered to the members' fees alone (setting family_cap)
    family_free: int  # of those, family fees capped to nothing (no line in the run)
    auto: bool  # made by Vereinsheim itself after the period ended (automatic draft)
    has_file: bool
    file_cents: int
    file_count: int
    created_at: str
    finalized_at: str | None
    downloaded_at: str | None
    cancelled_at: str | None
    cancel_reason: str
    # a draft that waits to be made final (releases.py), or why its last release failed
    release: releases.ReleaseOut | None


class CancelledFile(Out):
    """A cancelled run of the same period whose SEPA file was downloaded: collected too, everybody pays twice."""

    run_id: int
    collection_date: date | None
    downloaded_at: str


class RunDetail(RunOut):
    items: list[ItemOut]
    release_way: releases.Way  # a draft with direct debits: what finalizing leads to
    release_minutes: int
    cancelled_files: list[CancelledFile]  # a draft


class RunList(Out):
    items: list[RunOut]


def _draft_amendments(s: Session, r: FeeRun, items: list[FeeItem]) -> dict[int, list[str]]:
    """Per item of a draft, the amendment details its debit would carry if the run were made final now."""
    if r.status != "draft":
        return {i.id: [k for k in i.amendment.split(",") if k] for i in items if i.amendment}
    payer_ids = [i.payer_member_id for i in items if not i.problem and i.payer_member_id is not None]
    if not payer_ids:
        return {}
    payers = {m.id: m for m in s.scalars(select(Member).where(
        Member.id.in_(payer_ids), or_(Member.prev_mandate_ref.is_not(None), Member.prev_creditor_id.is_not(None),
                                      Member.prev_creditor_name.is_not(None))))}
    if not payers:
        return {}
    f = fee_settings(s)
    known = amendments.known_refs(s, list(payers))
    out = {}
    for i in items:
        m = payers.get(i.payer_member_id or 0)
        if m is not None and not i.problem and (kinds := amendments.kinds(
                amendments.pending(s, m, f.creditor_id, f.creditor_name, known))):
            out[i.id] = kinds
    return out


def _run_out(ctx: Context, r: FeeRun, amended: dict[int, list[str]] | None = None) -> RunOut:
    s = ctx.session
    items = list(s.scalars(select(FeeItem).where(FeeItem.run_id == r.id)))
    if amended is None:
        amended = _draft_amendments(s, r, items)
    family = [x for i in items for x in json.loads(i.lines) if x.get("individual_cents") is not None]
    collectable = r.file_cents if r.status != "draft" else sum(i.amount_cents for i in items if not i.problem)
    return RunOut(id=r.id, period_start=date.fromisoformat(r.period_start), period_end=date.fromisoformat(r.period_end),
                  kind=r.kind, status=r.status, collection_date=parse(r.collection_date),
                  total_cents=r.total_cents, collectable_cents=collectable, payers=len(items),
                  problems=sum(1 for i in items if i.problem and i.problem not in NOT_PROBLEMS),
                  cash=sum(1 for i in items if i.problem == "cash"),
                  cash_cents=sum(i.amount_cents for i in items if i.problem == "cash"),
                  transfer=sum(1 for i in items if i.problem == "transfer"),
                  transfer_cents=sum(i.amount_cents for i in items if i.problem == "transfer"),
                  currency=r.currency, due_on=parse(r.due_on),
                  requests=sum(1 for i in items if needs_request(i)) if r.status != "draft" else 0, auto=r.auto,
                  amended=len(amended),
                  changed_debits=sum(1 for i in items if (i.end_to_end_id or (r.status == "draft" and not i.problem))
                                     and any(changes_debit(x) for x in json.loads(i.lines))),
                  family_over=sum(1 for x in family if not x.get("capped")),
                  family_capped=sum(1 for x in family if x.get("capped")) + len(json.loads(r.capped_free)),
                  family_free=len(json.loads(r.capped_free)),
                  has_file=r.file_id is not None,
                  file_cents=r.file_cents, file_count=r.file_count, created_at=r.created_at,
                  finalized_at=r.finalized_at, downloaded_at=r.downloaded_at, cancelled_at=r.cancelled_at,
                  cancel_reason=r.cancel_reason,
                  release=releases.out(ctx, releases.latest(s, run_id=r.id)) if r.status == "draft" else None)


def needs_request(item: FeeItem) -> bool:
    """Whether a payer of a final run is asked to pay with a payment request: everyone not in the SEPA file who has a
    payer (transfer and cash payers, and those direct debit could not reach)."""
    return not item.end_to_end_id and item.payer_member_id is not None and item.problem != "no_payer"


def _cancelled_files(s: Session, r: FeeRun) -> list[CancelledFile]:
    if r.status != "draft":
        return []
    rows = s.scalars(select(FeeRun).where(
        FeeRun.status == "cancelled", FeeRun.kind != "extra", FeeRun.downloaded_at.is_not(None),
        FeeRun.period_start <= r.period_end, FeeRun.period_end >= r.period_start).order_by(FeeRun.id))
    return [CancelledFile(run_id=x.id, collection_date=parse(x.collection_date), downloaded_at=x.downloaded_at or "")
            for x in rows]


def _run_detail(ctx: Context, r: FeeRun) -> RunDetail:
    s = ctx.session
    items = list(s.scalars(select(FeeItem).where(FeeItem.run_id == r.id)
                           .order_by(FeeItem.problem.desc(), FeeItem.payer_name.collate("vh_fold"), FeeItem.id)))
    amended = _draft_amendments(s, r, items)
    cfg = releases.load(s)
    waits = r.status == "draft" and any(not i.problem for i in items)
    return RunDetail(**_run_out(ctx, r, amended).model_dump(), release_way=cfg.runs if waits else "none",
                     release_minutes=cfg.runs_minutes, cancelled_files=_cancelled_files(s, r), items=[
        ItemOut(id=i.id, payer_member_id=i.payer_member_id, family_id=i.family_id, payer_name=i.payer_name,
                amount_cents=i.amount_cents, problem=i.problem,
                lines=[Line(**x) for x in json.loads(i.lines)], end_to_end_id=i.end_to_end_id,
                mandate_ref=i.mandate_ref, iban_hint=i.iban_hint, amendment=amended.get(i.id, []))
        for i in items])


def _facts(s: Session, period: fees.Period) -> tuple[list[fees.MemberFacts], dict[int, Member]]:
    start, end = period.start.isoformat(), period.end.isoformat()
    earlier = select(MemberPeriod.member_id).where(MemberPeriod.joined_on <= end, MemberPeriod.left_on >= start)
    members = list(s.scalars(select(Member).where(
        ((Member.joined_on <= end) & ((Member.left_on.is_(None)) | (Member.left_on >= start)))
        | Member.id.in_(earlier))
        # an archived member counts only in periods begun before the archiving (they had left by then anyway)
        .where(or_(Member.archived_on.is_(None), Member.archived_on > start))
        .options(selectinload(Member.earlier), selectinload(Member.pauses))))
    ids = [m.id for m in members]
    deps: dict[int, list[tuple[int, date, date | None]]] = {}
    for md in s.scalars(select(MemberDepartment).where(MemberDepartment.member_id.in_(ids))):
        deps.setdefault(md.member_id, []).append(
            (md.department_id, date.fromisoformat(md.joined_on), parse(md.left_on)))
    extra = {row.member_id: row for row in s.scalars(select(MemberFee).where(MemberFee.member_id.in_(ids)))}
    facts = [fees.MemberFacts(
        id=m.id, name=f"{m.first_name} {m.last_name}", joined_on=date.fromisoformat(m.joined_on),
        # withdrawn before it began: the current membership is empty (it ends the day before it starts)
        left_on=date.fromisoformat(m.joined_on) - timedelta(days=1) if m.withdrawn_on else parse(m.left_on),
        birth_date=parse(m.birth_date),
        category_id=extra[m.id].category_id if m.id in extra else None,
        exempt=bool(m.id in extra and extra[m.id].exempt), family_id=m.family_id,
        departments=tuple(deps.get(m.id, [])),
        earlier=tuple((date.fromisoformat(e.joined_on), date.fromisoformat(e.left_on)) for e in m.earlier),
        pauses=tuple((date.fromisoformat(x.first_day), parse(x.last_day)) for x in m.pauses))
        for m in members]
    return facts, {m.id: m for m in members}


def _rates(s: Session) -> list[fees.Rate]:
    return [fees.Rate(r.kind, r.department_id, r.category_id, r.amount_cents,  # type: ignore[arg-type]
                      date.fromisoformat(r.valid_from)) for r in s.scalars(select(FeeRate))]


def _key(c: fees.Charge, member_id: int) -> str:
    owner = f"f:{c.family_id}" if c.kind == "family" else f"p:{member_id}"
    return f"{owner}:{c.department_id or 0}"


@dataclass
class _Collected:
    """What the final runs of a period have charged so far."""

    amounts: dict[str, int] = field(default_factory=dict)  # per key of a charge (`_key`)
    capped: set[str] = field(default_factory=set)  # keys of family fees they capped (to the single sum, or nothing)
    # whom a fee covered: key -> (department, members); after a change of families a fee has another key
    covers: dict[str, tuple[int | None, set[int]]] = field(default_factory=dict)

    def still_due(self, key: str, c: fees.Charge, amount: int, current: set[str]) -> int:
        """What of a charge is not collected yet. Somebody the period's runs charged as a family is not charged again
        alone (or the other way round) because the family was formed or dissolved since; a fee that is no longer due
        in its old form counts for whoever joined them."""
        due = amount - self.amounts.get(key, 0)
        if due <= 0:
            return due
        others = [k for k, (dep, mids) in self.covers.items()
                  if k != key and dep == c.department_id and mids & set(c.member_ids)]
        if key not in self.covers and set(c.member_ids) <= {m for k in others for m in self.covers[k][1]}:
            return 0
        for k in others:
            if k not in current:
                used = min(due, self.amounts.get(k, 0))
                self.amounts[k] = self.amounts.get(k, 0) - used  # counts once
                due -= used
        return due


def _collected(s: Session, run: FeeRun) -> _Collected:
    """What the other final runs of the run's period have charged. An item of a family without payer asked nobody:
    it does not count, unless the board booked something on it, so the next run asks the payer chosen since."""
    from .payments import claims as further  # imports this module

    out = _Collected()
    finals = list(s.scalars(select(FeeRun).where(
        FeeRun.period_start == run.period_start, FeeRun.period_end == run.period_end,
        FeeRun.status == "final", FeeRun.id != run.id)))
    if not finals:
        return out
    for r in finals:
        out.capped.update(json.loads(r.capped_free))
    items = list(s.scalars(select(FeeItem).where(FeeItem.run_id.in_([r.id for r in finals]))))
    unasked = further.unasked(s, items)
    for item in items:
        if item.id in unasked:
            continue
        for x in json.loads(item.lines):
            key = x["key"]
            out.amounts[key] = out.amounts.get(key, 0) + x["amount_cents"]
            if x.get("capped"):
                out.capped.add(key)
            if x["kind"] in ("person", "family"):
                out.covers.setdefault(key, (x["department_id"], set()))[1].add(x["member_id"])
    return out


def _previous_family_fees(s: Session, run: FeeRun) -> dict[str, tuple[int, bool]]:
    """The family fees of the latest earlier period with final runs, per key: amount and whether it was capped (to
    tell a debit the family cap changed)."""
    start = s.scalar(select(func.max(FeeRun.period_start)).where(
        FeeRun.status == "final", FeeRun.kind != "extra", FeeRun.period_end < run.period_start))
    if start is None:
        return {}
    out: dict[str, tuple[int, bool]] = {}
    finals = select(FeeRun.id).where(FeeRun.status == "final", FeeRun.kind != "extra", FeeRun.period_start == start)
    for item in s.scalars(select(FeeItem).where(FeeItem.run_id.in_(finals))):
        for x in json.loads(item.lines):
            if x.get("kind") == "family":
                amount, capped = out.get(x["key"], (0, False))
                out[x["key"]] = (amount + x["amount_cents"], capped or bool(x.get("capped")))
    for r in s.scalars(select(FeeRun).where(FeeRun.status == "final", FeeRun.kind != "extra",
                                            FeeRun.period_start == start)):
        for key in json.loads(r.capped_free):
            out[key] = (out.get(key, (0, False))[0], True)
    return out


def _months_before(day: date, months: int) -> str:
    year, month = divmod(day.year * 12 + day.month - 1 - months, 12)
    return date(year, month + 1, min(day.day, 28)).isoformat()


def mandate_lapsed(s: Session, payer: Member, last_used: dict[tuple[int, str], str] | None = None) -> bool:
    """True if the mandate was signed and last used more than 36 months ago (`last_used`: preloaded last collection
    days per payer and mandate, see `_last_used`)."""
    limit = _months_before(today(), MANDATE_MONTHS)
    if (payer.mandate_signed_on or "") >= limit:
        return False
    if last_used is not None:
        used = last_used.get((payer.id, payer.mandate_ref or ""))
    else:
        used = s.scalar(select(func.max(FeeRun.collection_date)).join(FeeItem).where(
            FeeItem.payer_member_id == payer.id, FeeItem.mandate_ref == payer.mandate_ref, FeeItem.end_to_end_id != "",
            FeeRun.status == "final"))
    return used is None or used < limit


def _last_used(s: Session, payer_ids: list[int]) -> dict[tuple[int, str], str]:
    rows = s.execute(select(FeeItem.payer_member_id, FeeItem.mandate_ref, func.max(FeeRun.collection_date))
                     .join(FeeRun).where(FeeItem.payer_member_id.in_(payer_ids), FeeItem.end_to_end_id != "",
                                         FeeRun.status == "final")
                     .group_by(FeeItem.payer_member_id, FeeItem.mandate_ref))
    return {(pid, ref): day for pid, ref, day in rows if pid is not None and day is not None}


class _Unset:
    """Marks "not preloaded" in payer_problem."""


UNSET = _Unset()


def payer_problem(s: Session, payer: Member | None, fee: MemberFee | None | _Unset = UNSET,
                  last_used: dict[tuple[int, str], str] | None = None, sepa_on: bool | None = None,
                  stopped: set[int] | None = None) -> str:
    """Why fees cannot be collected from this payer by direct debit ("" if they can; "cash" and "transfer" are the
    other ways of paying). `fee`, `last_used`, `sepa_on` and `stopped` (payers whose last return forbids another
    debit) may be preloaded (a fee run looks at many payers)."""
    if payer is None:
        return "no_payer"
    if isinstance(fee, _Unset):
        fee = s.get(MemberFee, payer.id)
    method = payment_method(fee.payment_method if fee else "", uses_sepa(s) if sepa_on is None else sepa_on)
    if method != "sepa":
        return method
    if not (payer.iban_enc and payer.mandate_ref and payer.mandate_signed_on):
        return "no_mandate"
    if payer.iban_hint[:2] not in iban.SEPA_LENGTHS:  # entered while the club did not collect by direct debit
        return "iban_not_sepa"
    if payer.mandate_signed_on > today().isoformat():
        return "mandate_future"
    if mandate_lapsed(s, payer, last_used):
        return "mandate_expired"
    if not sepa.sepa_text(payer.account_holder or f"{payer.first_name} {payer.last_name}", 70):
        return "bad_name"
    if sepa.outside_eea(payer.iban_hint) and not (payer.bic and payer.city and payer.country):
        return "needs_address"
    if stopped is None:
        from .payments.claims import stopped_payers

        stopped = stopped_payers(s, [payer])
    if payer.id in stopped:
        return "return_stop"
    return ""


@dataclass(frozen=True)
class _Item:
    payer_id: int | None
    family_id: int | None
    payer_name: str
    amount_cents: int
    problem: str
    lines: str  # JSON


def _compute(s: Session, run: FeeRun, f: FeeSettings) -> tuple[list[_Item], list[str]]:
    """The items of a run as the data says now, and the keys of family fees capped to nothing. A fixed number of
    queries, however many members (preloaded)."""
    period = fees.Period(date.fromisoformat(run.period_start), date.fromisoformat(run.period_end))
    facts, members = _facts(s, period)
    payers = {fam.id: fam.payer_member_id for fam in s.scalars(select(Family))}
    names = department_names(s)
    # also for a main run: one made again after the first was cancelled, while its supplementary run stands
    collected = _collected(s, run)
    previous = _previous_family_fees(s, run) if run.kind == "main" else {}
    free: list[str] = []
    grouped: dict[tuple[int | None, int | None], list[Line]] = {}
    rates = _rates(s)
    for due in admissions_due(s, f, rates, until=period.end):
        if due.charged_run_id is not None or due.to_pay <= 0:
            continue
        m = due.member
        payer_id = payers.get(m.family_id) if m.family_id is not None else m.id
        group = (payer_id, None) if payer_id is not None else (None, m.family_id)
        grouped.setdefault(group, []).append(Line(
            key=due.key, member_id=m.id, name=f"{m.first_name} {m.last_name}", department_id=due.department_id,
            department=_department_name(names, due.department_id), kind="admission", months=0,
            amount_cents=due.to_pay, due_on=due.due_on))
        members.setdefault(m.id, m)
    charges = fees.charges(facts, rates, _categories(s), payers, period, f.proration, f.family_cap, f.paused_percent)
    current = {_key(c, c.member_ids[0]) for c in charges}
    for c in charges:
        key = _key(c, c.member_ids[0])
        amount = c.amount_cents
        if key in collected.capped and c.individual_cents is not None:
            # the period's final run capped this family fee: a supplementary run bills only what the individual sum
            # grew by (a new member), never the rest of the family fee, even with the cap off now
            amount = min(amount, c.individual_cents)
        amount = collected.still_due(key, c, amount, current)
        if c.capped and c.amount_cents == 0:
            free.append(key)  # capped to nothing: no line, the run counts it
        # the family cap changes the debit against the previous period: first capped, or another capped amount
        before = previous.get(key)
        cap_changed = c.kind == "family" and (c.capped or bool(before and before[1])) and (
            before is None or before[1] != c.capped or before[0] != c.amount_cents)
        if amount <= 0:
            continue  # already collected (a lower amount now is not paid back by a run)
        # one item per payer; a family without payer gets its own item, never merged with another
        group = (c.payer_id, None) if c.payer_id is not None else (None, c.family_id)
        grouped.setdefault(group, []).extend(
            Line(key=key, member_id=mid, name=f"{members[mid].first_name} {members[mid].last_name}",
                 department_id=c.department_id, department=_department_name(names, c.department_id),
                 kind=c.kind, months=c.months, amount_cents=amount if i == 0 else 0,
                 **({"family_cents": c.family_cents, "individual_cents": c.individual_cents, "capped": c.capped}
                    if i == 0 and c.over_individual else {}),
                 cap_changed=i == 0 and cap_changed, resting=(c.resting or None) if i == 0 else None,
                 rest_free=(c.free or None) if i == 0 else None)
            for i, mid in enumerate(c.member_ids))
    from .payments import claims as further  # imports this module

    totals: dict[int, int] = {}
    for (pid, _), group_lines in grouped.items():
        if pid is not None:
            totals[pid] = totals.get(pid, 0) + sum(x.amount_cents for x in group_lines)
    # pending further claims, open amounts carried over, credits used
    for payer_id, line in further.run_lines(s, run, totals):
        grouped.setdefault((payer_id, None), []).append(line)
    # the payers in one go: a family payer need not be a member in the period himself
    payer_ids = sorted({pid for pid, _ in grouped if pid is not None})
    missing = [pid for pid in payer_ids if pid not in members]
    if missing:
        members.update({m.id: m for m in s.scalars(select(Member).where(Member.id.in_(missing)))})
    payer_fees = {r.member_id: r for r in s.scalars(select(MemberFee).where(MemberFee.member_id.in_(payer_ids)))}
    last_used = _last_used(s, payer_ids)
    sepa_on = uses_sepa(s, f)
    stopped = further.stopped_payers(s, [members[pid] for pid in payer_ids if pid in members])
    out = []
    for (payer_id, family_id), lines in grouped.items():
        if sum(x.amount_cents for x in lines) <= 0:
            continue  # a credit covered everything (it stays, lowered, with the earlier claim)
        payer = members.get(payer_id) if payer_id else None
        name = (payer.account_holder or f"{payer.first_name} {payer.last_name}") if payer else lines[0].name
        fam = family_id if payer is None else payer.family_id
        problem = payer_problem(s, payer, payer_fees.get(payer.id) if payer else None, last_used, sepa_on, stopped)
        stored = [_stored_line(x) for x in lines]
        out.append(_Item(payer_id, fam, name, sum(x.amount_cents for x in lines), problem,
                         json.dumps(stored, ensure_ascii=False)))
    return out, sorted(set(free))


def _stored(s: Session, run: FeeRun) -> list[_Item]:
    return [_Item(i.payer_member_id, i.family_id, i.payer_name, i.amount_cents, i.problem, i.lines)
            for i in s.scalars(select(FeeItem).where(FeeItem.run_id == run.id))]


def _fingerprint(items: list[_Item]) -> list[tuple]:
    return sorted((i.payer_id or 0, i.family_id or 0, i.amount_cents, i.problem, i.lines) for i in items)


def _write(s: Session, run: FeeRun, computed: tuple[list[_Item], list[str]]) -> None:
    items, free = computed
    run.capped_free = json.dumps(free)
    s.execute(delete(FeeItem).where(FeeItem.run_id == run.id))
    for i in items:
        s.add(FeeItem(run_id=run.id, payer_member_id=i.payer_id, family_id=i.family_id, payer_name=i.payer_name,
                      amount_cents=i.amount_cents, problem=i.problem, lines=i.lines))
    run.total_cents = sum(i.amount_cents for i in items)
    s.flush()


def _open_runs(s: Session, period: fees.Period) -> list[FeeRun]:
    """Runs (not cancelled, not extra runs of further claims) whose period meets `period`."""
    return list(s.scalars(select(FeeRun).where(
        FeeRun.status != "cancelled", FeeRun.kind != "extra", FeeRun.period_start <= period.end.isoformat(),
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
    run = FeeRun(period_start=period.start.isoformat(), period_end=period.end.isoformat(), kind=p.kind,
                 currency=club_settings.currency(s))
    s.add(run)
    s.flush()
    _write(s, run, _compute(s, run, f))
    return _run_detail(ctx, run)


@command("fee_run_list", "All fee runs, the newest period first.", input=Empty, output=RunList, method="GET",
         path="/fees/runs", tag="fees")
def fee_run_list(ctx: Context, _: Empty) -> RunList:
    modules.require(ctx, MODULE)
    runs = ctx.session.scalars(select(FeeRun).order_by(FeeRun.period_start.desc(), FeeRun.id.desc()))
    return RunList(items=[_run_out(ctx, r) for r in runs])


def _load(s: Session, run_id: int) -> FeeRun:
    run = s.get(FeeRun, run_id)
    if run is None:
        raise NotFound()
    return run


def _draft(s: Session, run_id: int) -> FeeRun:
    run = _load(s, run_id)
    if run.status != "draft":
        raise CommandError("run_not_draft", 409)
    _not_waiting(s, run)
    return run


def _not_waiting(s: Session, run: FeeRun) -> None:
    """What somebody is to release stays as it is; taken back, it is a plain draft again."""
    if releases.active(s, run_id=run.id) is not None:
        raise CommandError("run_waiting", 409)


@command("fee_run_get", "One fee run with what each payer owes and for whom.", input=ById, output=RunDetail,
         method="GET", path="/fees/runs/{id}", tag="fees")
def fee_run_get(ctx: Context, p: ById) -> RunDetail:
    modules.require(ctx, MODULE)
    return _run_detail(ctx, _load(ctx.session, p.id))


@command("fee_run_recalculate", "Compute a draft again, after corrections to members, rates or bank data.",
         input=ById, output=RunDetail, method="POST", path="/fees/runs/{id}/recalculate", tag="fees")
def fee_run_recalculate(ctx: Context, p: ById) -> RunDetail:
    modules.require(ctx, MODULE)
    run = _draft(ctx.session, p.id)
    _write(ctx.session, run, _compute(ctx.session, run, fee_settings(ctx.session)))
    return _run_detail(ctx, run)


class FinalizeIn(In):
    id: int
    collection_date: date | None = None  # needed when something goes into the SEPA file (not for cash payers only)
    due_on: date | None = None  # payment requests: pay by this day (default: today + payment_days of the settings)


def _debit(s: Session, run: FeeRun, item: FeeItem, payer: Member, f: FeeSettings, club: str,
           known: dict[int, set[str]]) -> sepa.Debit:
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
    amendment = amendments.pending(s, payer, f.creditor_id, f.creditor_name, known)
    return sepa.Debit(
        end_to_end_id=f"VH{run.id}-{item.id}", amount_cents=item.amount_cents, mandate_id=payer.mandate_ref or "",
        mandate_signed_on=date.fromisoformat(payer.mandate_signed_on or ""),
        debtor_name=payer.account_holder or f"{payer.first_name} {payer.last_name}", debtor_iban=debtor_iban,
        debtor_bic=payer.bic, remittance=purpose,
        debtor_country=payer.country if outside else "", debtor_town=payer.city if outside else "",
        debtor_street=payer.street if outside else "", debtor_postcode=payer.postcode if outside else "",
        amendment=amendment)


@command("fee_run_finalize", "Make a draft final: writes the SEPA direct debit file (pain.008) for the collection "
         "date, a TARGET business day at least two business days ahead. Payers with a problem stay in the run, "
         "marked, and are not in the file; they, cash and transfer payers get payment requests (due_on). A run "
         "without direct debits (a club without SEPA, or only cash and transfer payers) is made final without a "
         "file and without a collection date. Refused if the data changed since the draft was computed. If the club "
         "releases direct debits first (release_settings), the run stays a draft that waits: its release "
         "(fee_run_approve, or the end of the grace period) makes it final.",
         input=FinalizeIn, output=RunDetail, method="POST", path="/fees/runs/{id}/finalize", tag="fees")
def fee_run_finalize(ctx: Context, p: FinalizeIn) -> RunDetail:
    modules.require(ctx, MODULE)
    s = ctx.session
    run = _draft(s, p.id)
    cfg, f = releases.load(s), fee_settings(s)
    # the file is made after the grace period: the collection date must still be possible then
    wait = cfg.runs_minutes if cfg.runs in ("delay", "both") else 0
    ready = _check(s, run, f, p, local(releases.later(wait)).date())
    if ready.collectable:  # payment requests go out by a step of their own: nothing to wait for
        plan = releases.RunPlan(collection_date=p.collection_date.isoformat() if p.collection_date else None,
                                due_on=p.due_on.isoformat() if p.due_on else None, creditor=_creditor(f))
        if releases.hold_run(ctx, run.id, plan):
            return _run_detail(ctx, run)
        ready = _check(s, run, f, p, today()) if wait else ready
    return _finalize(ctx, run, p, f, ready)


def _creditor(f: FeeSettings) -> list[str]:
    return [f.creditor_name, f.creditor_iban, f.creditor_bic, f.creditor_id]


def finalize_released(ctx: Context, run_id: int, plan: releases.RunPlan) -> None:
    """A run that waited is released: made final as it was planned, with every check again."""
    s = ctx.session
    run, f = _draft(s, run_id), fee_settings(s)
    if plan.creditor != _creditor(f):
        raise CommandError("run_creditor_changed", 409)
    p = FinalizeIn(id=run_id, collection_date=parse(plan.collection_date), due_on=parse(plan.due_on))
    _finalize(ctx, run, p, f, _check(s, run, f, p, today()), released=True)


@command("fee_run_approve", "Release a fee run that waits (release_settings): it is made final now, or once the grace "
         "period after the release has ended. Not with an API token, and by somebody else than who asked for it if "
         "the club wants that.", input=releases.ApproveIn, output=RunDetail, method="POST",
         path="/fees/runs/{id}/approve", tag="fees")
def fee_run_approve(ctx: Context, p: releases.ApproveIn) -> RunDetail:
    modules.require(ctx, MODULE)
    run = _load(ctx.session, p.id)
    releases.approve(ctx, releases.active(ctx.session, run_id=run.id), p.release_id)
    return _run_detail(ctx, run)


@command("fee_run_withdraw", "Take back a fee run that waits for its release or its grace period: a plain draft again, "
         "to change, make final with another date, or delete. Nothing has gone out.", input=ById, output=RunDetail,
         method="POST", path="/fees/runs/{id}/withdraw", tag="fees")
def fee_run_withdraw(ctx: Context, p: ById) -> RunDetail:
    modules.require(ctx, MODULE)
    run = _load(ctx.session, p.id)
    releases.withdraw(ctx, releases.active(ctx.session, run_id=run.id))
    return _run_detail(ctx, run)


@dataclass(frozen=True)
class _Ready:
    collectable: list[FeeItem]  # what goes into the SEPA file
    others: int  # who gets a payment request
    due_on: date


def _check(s: Session, run: FeeRun, f: FeeSettings, p: FinalizeIn, day: date) -> _Ready:
    """Whether the draft can be made final on `day` with these dates; refuses with the reason."""
    fresh, free = _compute(s, run, f)
    if _fingerprint(fresh) != _fingerprint(_stored(s, run)) or json.dumps(free) != run.capped_free:
        raise CommandError("run_changed", 409)  # the board finalizes what it has seen, nothing else
    collectable = list(s.scalars(select(FeeItem).where(FeeItem.run_id == run.id, FeeItem.problem == "")
                                 .order_by(FeeItem.id)))
    if collectable and not uses_sepa(s, f):  # direct debit switched off after the draft was computed
        raise CommandError("run_changed", 409)
    others = s.scalar(select(func.count()).select_from(FeeItem).where(
        FeeItem.run_id == run.id, FeeItem.problem != "", FeeItem.problem != "no_payer"))
    if not collectable and not others:
        raise CommandError("nothing_to_collect", 409)
    due_on = p.due_on or day + timedelta(days=f.payment_days)
    if due_on < day:
        raise CommandError("due_date_past", 400, day.isoformat())
    if collectable:  # a run without direct debits needs neither creditor data nor a collection date
        if not (f.creditor_name and f.creditor_iban and f.creditor_id):
            raise CommandError("creditor_missing", 409)
        earliest = sepa.earliest_collection(day)
        if p.collection_date is None:
            raise CommandError("collection_date_missing", 400, earliest.isoformat(), earliest=earliest.isoformat())
        if p.collection_date < earliest:
            raise CommandError("collection_date_too_early", 400, earliest.isoformat(), earliest=earliest.isoformat())
        if not sepa.target_day(p.collection_date):
            later = sepa.add_target_days(p.collection_date, 1)
            raise CommandError("collection_date_not_business_day", 400, later.isoformat(), next=later.isoformat())
    return _Ready(collectable, others or 0, due_on)


def _finalize(ctx: Context, run: FeeRun, p: FinalizeIn, f: FeeSettings, ready: _Ready, *,
              released: bool = False) -> RunDetail:
    s = ctx.session
    collectable, others, due_on = ready.collectable, ready.others, ready.due_on
    look = club_settings.load(s, "look", club_settings.ClubLook)
    club = look.short_name or look.name
    debits = []
    known = amendments.known_refs(s, [i.payer_member_id for i in collectable if i.payer_member_id])
    for item in collectable:
        payer = s.get(Member, item.payer_member_id) if item.payer_member_id else None
        if payer is None:  # deleted since the draft was made: the run must be made again, never a silent gap
            raise CommandError("payer_missing", 409, item.payer_name)
        debit = _debit(s, run, item, payer, f, club, known)
        item.end_to_end_id, item.mandate_ref, item.iban_hint = debit.end_to_end_id, debit.mandate_id, payer.iban_hint
        item.amendment = ",".join(amendments.kinds(debit.amendment))
        amendments.finalizing(s, payer, run, debit.amendment)  # delivered with this run (pending again if cancelled)
        debits.append(debit)
    run.status, run.finalized_at = "final", utcnow()
    run.due_on = due_on.isoformat() if others else None
    run.collection_date = p.collection_date.isoformat() if debits and p.collection_date else None
    if debits and p.collection_date:  # only cash payers: final without a file (what they owe stays in the run)
        message_id = f"VH-{run.id}-{utcnow()[:19].replace('-', '').replace(':', '').replace('T', '')}"
        xml = sepa.pain008(message_id, sepa.Creditor(f.creditor_name, f.creditor_iban, f.creditor_bic,
                                                     f.creditor_id), p.collection_date, debits)
        stored = filestore.store().save(s, f"sepa-{run.period_start}-{run.period_end}-{run.id}.xml",
                                        "application/xml", xml, owner=f"fee_run:{run.id}")
        run.message_id, run.file_id = message_id, stored.id
    run.file_cents, run.file_count = sum(d.amount_cents for d in debits), len(debits)
    _charge_admissions(s, run, f)
    from .payments import claims as further

    further.on_finalize(s, run)  # carried open amounts are settled by this run, further claims charged by it
    s.flush()
    from .payments import papers

    # debits whose amount differs from the fees alone: told by e-mail before collection
    papers.prenotify(ctx, run, released=released)
    from . import archive

    archive.mark_due(s)  # a final run can move the retention of archived members it charged
    return _run_detail(ctx, run)


def _charge_admissions(s: Session, run: FeeRun, f: FeeSettings) -> None:
    """Mark the admission fees of a final run as charged by it: those in the SEPA file and those of everyone who gets
    a payment request (cash and transfer payers, and payers direct debit could not reach: since 2026-12-21 the
    request asks them for the whole amount). Only a family without payer keeps them due."""
    wanted: dict[tuple[int, int | None, str], int] = {}
    for item in s.scalars(select(FeeItem).where(FeeItem.run_id == run.id)):
        if not (item.end_to_end_id or needs_request(item)):
            continue
        for x in json.loads(item.lines):
            if x["kind"] == "admission":
                line = Line(**x)
                if line.due_on is not None:
                    wanted[(line.member_id, line.department_id, line.due_on.isoformat())] = line.amount_cents
    if not wanted:
        return
    member_ids = sorted({k[0] for k in wanted})
    for due in admissions_due(s, f, _rates(s), member_ids=member_ids):
        charged = wanted.get((due.member.id, due.department_id, due.due_on.isoformat()))
        if charged is None or due.charged_run_id is not None:
            continue
        row = _admission_row(s, due)
        row.run_id, row.amount_cents, row.charged_cents = run.id, due.amount_cents, charged


@command("fee_run_file", "The SEPA file of a final run, for the upload to online banking. Every download is written "
         "to the audit log.", input=ById, output=None, method="GET", path="/fees/runs/{id}/file", tag="fees",
         audit=True, write=True)
def fee_run_file(ctx: Context, p: ById) -> FileResult:
    modules.require(ctx, MODULE)
    run = _load(ctx.session, p.id)
    row = ctx.session.get(StoredFile, run.file_id) if run.file_id else None
    if row is None:
        raise NotFound()
    if run.status == "cancelled":  # sent to the bank after all, it would collect a second time
        raise CommandError("run_file_cancelled", 409)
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
    # debits the daily job took as collected are reversed too (asked again with "run_cancel_collected" without it)
    confirm: bool = False
    # the file was downloaded and may be at the bank: whoever cancels has made sure that it is not collected (asked for
    # with "run_cancel_downloaded" without it)
    not_at_bank: bool = False


@command("fee_run_cancel", "Cancel a final run whose file the bank did not take (or that must not be collected). "
         "Its items and file stay for the record (the file cannot be downloaded any more); afterwards the period can "
         "be run again. Once the file was downloaded it needs not_at_bank: the bank has not got the file, refused it "
         "or deleted the order. Else the next run would collect everything a second time.", input=CancelIn,
         output=RunDetail, method="POST", path="/fees/runs/{id}/cancel", tag="fees")
def fee_run_cancel(ctx: Context, p: CancelIn) -> RunDetail:
    modules.require(ctx, MODULE)
    run = _load(ctx.session, p.id)
    if run.status != "final":
        raise CommandError("run_not_final", 409)
    if run.downloaded_at is not None and not p.not_at_bank:
        day = local(run.downloaded_at).date().isoformat()
        raise CommandError("run_cancel_downloaded", 409, day, downloaded=day)
    from .payments import claims as further

    further.on_cancel(ctx.session, run, p.confirm)  # refused once money was booked on it; carried amounts open again
    run.status, run.cancelled_at, run.cancel_reason = "cancelled", utcnow(), p.reason
    ctx.session.flush()
    amendments.run_cancelled(ctx.session, run)  # what the bank knows is the state before the run again
    from .payrequests import cancel_pending  # imports this module

    cancel_pending(ctx.session, run.id)  # queued payment requests of the run do not go out
    for row in ctx.session.scalars(select(AdmissionFee).where(AdmissionFee.run_id == run.id)):
        row.run_id, row.amount_cents, row.charged_cents = None, 0, 0  # due again; a waiver stays
    ctx.session.flush()
    return _run_detail(ctx, run)


@command("fee_run_delete", "Delete a draft. Final runs are cancelled instead, never deleted.", input=ById, output=Ok,
         method="DELETE", path="/fees/runs/{id}", tag="fees")
def fee_run_delete(ctx: Context, p: ById) -> Ok:
    modules.require(ctx, MODULE)
    ctx.session.delete(_draft(ctx.session, p.id))
    return Ok()


# --- automatic drafts ------------------------------------------------------------------------------------------------

class AutoDraftState(BaseModel):
    """Up to which period end the automatic draft has been looked after: a draft the board deleted is not made again."""

    done_until: date | None = None


AUTO_MAX_PERIODS = 4  # how many ended periods one look goes through (after a long pause the newest ones)


def auto_draft(s: Session) -> list[int]:
    """Make the draft main runs of the periods that have ended since the last look, if the club wants it (setting
    auto_draft with a start period runs_from, module on, rates set) and a period has no run yet. Never for a period
    that starts before runs_from (Kristian, 2026-12-20: "Erst ab Start-Zeitraum"). Runs at start and once a day
    (`jobs.py`); the audit log names the actor "system". A period counts as looked after once it has a run (a draft
    the board deleted stays deleted); one where nobody owes anything is looked at again. Returns the new runs' ids."""
    if not modules.enabled(s).get(MODULE, False):
        return []
    f = fee_settings(s)
    if not f.auto_draft or f.runs_from is None or s.scalar(select(FeeRate.id).limit(1)) is None:
        return []
    day = today()
    state = club_settings.load(s, "fees_auto", AutoDraftState)
    ended: list[fees.Period] = []
    p = fees.period_of(day, f.period_months, f.year_start_month)
    while True:  # the ended periods, newest first, back to runs_from or the last one looked after
        p = fees.period_of(p.start - timedelta(days=1), f.period_months, f.year_start_month)
        if p.start < f.runs_from or (state.done_until is not None and p.end <= state.done_until):
            break
        ended.append(p)
        if len(ended) == AUTO_MAX_PERIODS:
            break
    made = []
    for period in reversed(ended):
        if not _open_runs(s, period):
            run_id = _auto_run(s, period)
            if run_id is None:
                continue  # nobody owes anything (yet): not marked, looked at again
            made.append(run_id)
        state = AutoDraftState(done_until=period.end)
        club_settings.store(s, "fees_auto", state)
    return made


def _auto_run(s: Session, period: fees.Period) -> int | None:
    """The draft main run of an ended period, made by "system"; undone (savepoint) when it would be empty."""
    ctx = Context(session=s, actor="system", via="system")
    savepoint = s.begin_nested()
    detail = commands.run(ctx, "fee_run_create", RunCreate(period_start=period.start))
    if not detail.items:
        savepoint.rollback()
        return None
    savepoint.commit()
    run = _load(s, detail.id)
    run.auto = True
    s.flush()
    return run.id


class FeeNotices(Out):
    drafts: int  # draft runs of ended periods waiting to be checked
    auto_drafts: int  # of them made automatically
    draft_ids: list[int]  # their ids (the web app lets the board put a notice off until later)


@command("fee_notices", "What waits for the board in the fees: draft runs of ended periods to check (also those "
         "Vereinsheim made itself).", input=Empty, output=FeeNotices, method="GET", path="/fees/notices", tag="fees")
def fee_notices(ctx: Context, _: Empty) -> FeeNotices:
    modules.require(ctx, MODULE)
    rows = list(ctx.session.execute(select(FeeRun.id, FeeRun.auto).where(
        FeeRun.status == "draft", FeeRun.period_end < today().isoformat(),
        FeeRun.id.not_in(select(ReleaseHold.run_id).where(
            ReleaseHold.run_id.is_not(None), ReleaseHold.state.in_(releases.ACTIVE)))).order_by(FeeRun.id)))
    return FeeNotices(drafts=len(rows), auto_drafts=sum(1 for _, a in rows if a), draft_ids=[i for i, _ in rows])
