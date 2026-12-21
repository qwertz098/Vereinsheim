"""Settlement runs of the coach payments: a draft per period computed from the attendance lists (computed again on
request, always to the same result), corrections by hand with a reason, the board's confirmation of sessions coaches
added, then final (locked, with the SEPA credit transfer file pain.001.001.09 for euro clubs, a list as CSV or Excel in
every currency) or cancelled as a whole with a reason. A statement per person as PDF with the club's letterhead,
downloaded or sent by e-mail (kind "duty") through the club's outbox. Right "coachpay" (board, treasurer)."""

import hashlib
import json
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from decimal import Decimal
from typing import Annotated, Any, Literal

from pydantic import Field, StringConstraints
from reportlab.lib.units import mm
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .. import (
    crypto,
    filestore,
    iban,
    letterhead,
    messages,
    modules,
    money,
    owntexts,
    pdfs,
    roles,
    sepa_transfer,
    sheets,
)
from .. import settings as club_settings
from ..attendance.models import AttEntry, AttSession
from ..commands import CommandError, Context, FileResult, NotFound, command
from ..dates import shown, today
from ..i18n import LANGUAGES, message
from ..models import Member, Message, MessageRecipient, SportGroup, StoredFile, utcnow
from ..schemas import ById, Empty, In, Ok, Out
from . import core
from .models import CpConfirmation, CpCorrection, CpItem, CpRun
from .rates import payer

TAG = "coachpay"
SignedAmount = Annotated[int, Field(ge=-100_000_00, le=100_000_00)]
Reason = Annotated[str, StringConstraints(min_length=1, max_length=500)]


# --- answers ---------------------------------------------------------------------------------------------------------

class LineOut(Out):
    session_id: int
    day: str
    group: str
    start_time: str
    end_time: str
    role: str
    minutes: int
    unit: str  # session | hour | "" (no rate)
    rate: int
    amount: int
    added_by_coach: bool
    late: bool = False  # of an earlier, settled period


class CorrectionOut(Out):
    id: int
    amount: int
    reason: str  # "" once anonymised
    created_at: str


class ItemOut(Out):
    id: int
    member_id: int | None
    name: str  # "" once anonymised (a person deleted for good, after the retention)
    sessions: int
    minutes: int
    earned: int
    corrections: int
    amount: int
    allowance: str
    allowance_year: int | None
    allowance_limit: int | None
    allowance_before: int  # paid in that year by other final runs
    allowance_after: int
    account: str  # masked IBAN or account ("" none)
    warnings: list[str]  # no_account, iban_not_sepa, address_missing, bic_missing, negative, no_rate,
    # over_allowance, near_allowance, no_declaration
    lines: list[LineOut]
    correction_items: list[CorrectionOut]
    sent: int  # statements sent or waiting to be sent by e-mail


class RunOut(Out):
    id: int
    period_start: str
    period_end: str
    period: str  # short label (2026-Q2)
    status: str
    currency: str
    total: int
    people: int
    computed_at: str | None
    created_at: str
    finalized_at: str | None
    pay_on: str | None
    has_file: bool
    downloaded_at: str | None  # the last download of the transfer file
    downloaded_by: str  # who (the account's login)
    cancelled_at: str | None
    cancel_reason: str


class Unpaid(Out):
    name: str
    day: str


class Notices(Out):
    waiting: int  # sessions added by coaches, not confirmed yet (or changed since): not paid
    rejected: int
    deleted: int  # sessions of people deleted for good
    outside: list[Unpaid]  # sessions on days the person was no member: not paid
    no_rate: int  # sessions without a rate (paid 0)
    late: int  # sessions of earlier, settled periods carried into this run
    stale: bool  # the attendance or rates changed since the draft was computed: compute again
    period_open: bool  # the period has not ended yet: it cannot be made final


class RunDetail(RunOut):
    items: list[ItemOut]
    notices: Notices
    sepa: bool  # a SEPA transfer file (euros) or a list
    may_send: bool  # the caller may send statements (right "messages" too) and e-mail is set up
    check: str  # who gets what, hashed: finalizing gives it back
    pay_on_default: str  # the next TARGET business day
    allowance_years: list[int]  # the years the allowance may count for (the period's, the pay day's)
    allowance_year: int  # the year the figures are shown for


class Runs(Out):
    items: list[RunOut]
    period: str  # the setting
    next_start: str  # the period a new run would cover (the last ended one without a run, else today's); "" none
    next_end: str


def _login(actor: str) -> str:
    return actor.split(":", 1)[1] if actor.startswith("admin:") else actor


def _run_out(s: Session, run: CpRun) -> RunOut:
    n = s.scalar(select(func.count()).select_from(CpItem).where(CpItem.run_id == run.id)) or 0
    return RunOut(id=run.id, period_start=run.period_start, period_end=run.period_end,
                  period=core.period_label(run.period_start, run.period_end), status=run.status,
                  currency=run.currency, total=run.total, people=n, computed_at=run.computed_at,
                  created_at=run.created_at, finalized_at=run.finalized_at, pay_on=run.pay_on,
                  has_file=run.file_id is not None, downloaded_at=run.downloaded_at,
                  downloaded_by=_login(run.downloaded_by), cancelled_at=run.cancelled_at,
                  cancel_reason=run.cancel_reason)


def account_of(m: Member | None) -> tuple[str, str]:
    """The member's IBAN (decrypted) and other account details ("" when none)."""
    if m is None:
        return "", ""
    return crypto.decrypt(m.iban_enc), crypto.decrypt(m.account_enc)


def _masked(m: Member | None) -> str:
    if m is None:
        return ""
    return m.iban_hint or m.account_hint


@dataclass
class Payee:
    """Where a person's money goes: the member's data for a draft, the snapshot of finalizing for a final run."""

    holder: str
    account: str  # IBAN, or other account details
    is_iban: bool
    bic: str


def payee(run: CpRun, item: CpItem, m: Member | None) -> Payee:
    if run.status != "draft":
        account = crypto.decrypt(item.account_enc)
        return Payee(item.payee_name, account, iban.problem(account, sepa_only=False) is None if account else False,
                     item.bic)
    account, other = account_of(m)
    return Payee((m.account_holder or item.name) if m else item.name, account or other, bool(account),
                 m.bic if m else "")


SENT_STATES = ("sent", "sending", "pending", "demo")


def _sent(s: Session, item_ids: list[int]) -> dict[int, int]:
    out: dict[int, int] = {}
    refs = {f"coachpay:{i}": i for i in item_ids}
    if not refs:
        return out
    for ref in s.scalars(select(MessageRecipient.mail_ref).where(MessageRecipient.mail_ref.in_(list(refs)),
                                                                 MessageRecipient.status.in_(SENT_STATES))):
        out[refs[ref]] = out.get(refs[ref], 0) + 1
    return out


def _payee_problems(run: CpRun, item: CpItem, m: Member | None) -> list[str]:
    """What stops paying this item (drafts): no account; for euros an IBAN outside SEPA; outside the EEA no address
    (town and country) or no BIC."""
    if run.status != "draft" or item.amount <= 0:
        return []
    account, other = account_of(m)
    if not money.is_sepa_currency(run.currency):
        return [] if account or other else ["no_account"]
    if not account:
        return ["no_account"]
    if iban.problem(account):
        return ["iban_not_sepa"]
    out = []
    if sepa_transfer.needs_address(account):
        if not (m and m.city and m.country):
            out.append("address_missing")
        if not (m and m.bic):
            out.append("bic_missing")
    return out


def _warnings(run: CpRun, item: CpItem, m: Member | None, warn_percent: int, declared: set[int],
              figures: tuple[int, int | None, int]) -> list[str]:
    before, limit, _year = figures
    out = []
    if item.amount < 0:
        out.append("negative")
    out += _payee_problems(run, item, m)
    if any(x.get("unit") == "" for x in json.loads(item.lines)):
        out.append("no_rate")
    if item.allowance in ("uel", "ehrenamt") and limit is not None:
        after = before + item.amount
        if after > limit and item.amount > 0:
            out.append("over_allowance")
        elif limit and 100 * after >= warn_percent * limit:
            out.append("near_allowance")
        if item.member_id is not None and item.member_id not in declared and item.amount > 0:
            out.append("no_declaration")
    return out


def allowance_years(run: CpRun, pay_on: date) -> list[int]:
    """The years a run's payments may count for: the pay day's (when it flows), and the period's when that differs
    (a December paid in January: § 11 (1) EStG short period, § 38a (1) EStG for employees). The treasurer chooses."""
    return sorted({pay_on.year, int(run.period_end[:4])})


def _figures(s: Session, run: CpRun, items: list[CpItem], year: int | None) -> tuple[int, dict[int, tuple[int,
                                                                                                         int | None,
                                                                                                         int]]]:
    """(year, item id -> (paid before in the year, the year's limit, year)): stored for final runs; for a draft
    worked out for `year` without changing anything."""
    if run.status != "draft" or year is None:
        y = year or next((i.allowance_year for i in items if i.allowance_year), core.planned_pay_day(run).year)
        return y, {i.id: (i.allowance_before, i.allowance_limit, i.allowance_year or y) for i in items}
    used = core.used_in_year(s, [i.member_id for i in items if i.member_id is not None], year, but_run=run.id)
    return year, {i.id: (used.get(i.member_id or 0, 0), core.allowance_limit(s, year, i.allowance), year)
                  for i in items}


def _detail(ctx: Context, run: CpRun, pay_on: date | None = None, year: int | None = None) -> RunDetail:
    s = ctx.session
    items = list(s.scalars(select(CpItem).where(CpItem.run_id == run.id).order_by(CpItem.name.collate("vh_fold"),
                                                                                    CpItem.id)))
    members = {m.id: m for m in s.scalars(select(Member).where(Member.id.in_(
        [i.member_id for i in items if i.member_id is not None])))}
    cfg = core.load_settings(s)
    default_day = core.next_pay_day()
    day = pay_on or (date.fromisoformat(run.pay_on) if run.pay_on else default_day)
    years = allowance_years(run, day)
    if run.status == "draft" and (year is None or year not in years):
        year = day.year
    shown_year, figures = _figures(s, run, items, year)
    declared: set[int] = set()
    for y in {f[2] for f in figures.values()}:
        declared |= core.declared(s, members, y)
    sent = _sent(s, [i.id for i in items])
    out_items = []
    for i in items:
        m = members.get(i.member_id or 0)
        before, limit, _y = figures[i.id]
        out_items.append(ItemOut(
            id=i.id, member_id=i.member_id, name=i.name, sessions=i.sessions, minutes=i.minutes, earned=i.earned,
            corrections=i.corrections, amount=i.amount, allowance=i.allowance, allowance_year=figures[i.id][2],
            allowance_limit=limit, allowance_before=before, allowance_after=before + i.amount,
            account=i.iban_hint if run.status != "draft" else _masked(m),
            warnings=_warnings(run, i, m, cfg.warn_percent, declared, figures[i.id]),
            lines=[LineOut(**{k: x[k] for k in LineOut.model_fields if k in x}) for x in json.loads(i.lines)],
            correction_items=[CorrectionOut(**{k: f[k] for k in CorrectionOut.model_fields})
                              for f in json.loads(i.fixes or "[]")],
            sent=sent.get(i.id, 0)))
    stale = False
    notices = Notices(waiting=0, rejected=0, deleted=0, outside=[], no_rate=0, late=0, stale=False,
                      period_open=today() <= date.fromisoformat(run.period_end))
    if run.status == "draft":  # a final run is what it is: nothing is computed for it
        draft = core.compute(s, run.period_start, run.period_end, run.id)
        fresh = {mid: (sum(x.amount for x in p.lines) + p.corrections, len(p.lines)) for mid, p in draft.people.items()}
        stored = {i.member_id: (i.amount, i.sessions) for i in items}
        stale = fresh != stored or run.currency != club_settings.currency(s)
        notices = Notices(waiting=draft.waiting, rejected=draft.rejected, deleted=draft.deleted,
                          outside=[Unpaid(name=n, day=d) for n, d in draft.outside], no_rate=draft.no_rate,
                          late=draft.late, stale=stale, period_open=notices.period_open)
    on = modules.enabled(s).get("messages", False)
    may_send = (ctx.rights is None or roles.allows(ctx.rights, "messages")) and bool(
        on and messages.email_ready(messages.sending_settings(s)))
    base = _run_out(s, run)
    return RunDetail(**base.model_dump(), items=out_items, notices=notices, sepa=money.is_sepa_currency(run.currency),
                     may_send=may_send, check=core.check_of(items), pay_on_default=default_day.isoformat(),
                     allowance_years=years, allowance_year=shown_year)


def _run(s: Session, run_id: int) -> CpRun:
    run = s.get(CpRun, run_id)
    if run is None:
        raise NotFound()
    return run


def _draft(s: Session, run_id: int) -> CpRun:
    run = _run(s, run_id)
    if run.status != "draft":
        raise CommandError("cp_run_not_draft", 409)
    return run


# --- runs ------------------------------------------------------------------------------------------------------------

@command("coachpay_runs", "The settlement runs, newest first, and the period a new run would cover.",
         input=Empty, output=Runs, method="GET", path="/coachpay/runs", tag=TAG)
def coachpay_runs(ctx: Context, _: Empty) -> Runs:
    core.require(ctx)
    s = ctx.session
    cfg = core.load_settings(s)
    start, end = _offered(s, cfg.period)
    runs = list(s.scalars(select(CpRun).order_by(CpRun.period_start.desc(), CpRun.id.desc())))
    return Runs(items=[_run_out(s, r) for r in runs], period=cfg.period, next_start=start, next_end=end)


def _next_period(s: Session, kind: str) -> tuple[date, date]:
    """The latest period that has ended and has no run yet, else today's period."""
    from datetime import timedelta

    start, end = core.period_of(today(), kind)
    before = core.period_of(start - timedelta(days=1), kind)
    if core.overlapping(s, before[0].isoformat(), before[1].isoformat()) is None:
        return before
    return start, end


def _offered(s: Session, kind: str) -> tuple[str, str]:
    """The period a new run would cover, or ("", "") when it has one already."""
    start, end = _next_period(s, kind)
    if core.overlapping(s, start.isoformat(), end.isoformat()) is not None:
        return "", ""
    return start.isoformat(), end.isoformat()


class CreateIn(In):
    day: date | None = None  # a day in the period (left out: the period core suggests)


@command("coachpay_run_create", "Make the draft run of a period (the club's period that holds `day`) from the "
         "attendance lists. One run per period (a cancelled one does not count); not for periods that have not begun.",
         input=CreateIn, output=RunDetail, method="POST", path="/coachpay/runs", tag=TAG)
def coachpay_run_create(ctx: Context, p: CreateIn) -> RunDetail:
    core.require(ctx)
    s = ctx.session
    kind = core.load_settings(s).period
    start, end = core.period_of(p.day, kind) if p.day else _next_period(s, kind)
    if start > today():
        raise CommandError("cp_period_future", 400)
    if (other := core.overlapping(s, start.isoformat(), end.isoformat())) is not None:
        raise CommandError("cp_period_taken", 409, other.period_start, other.period_end)
    run = CpRun(period_start=start.isoformat(), period_end=end.isoformat(), currency=club_settings.currency(s),
                created_by=ctx.actor)
    s.add(run)
    s.flush()
    core.write_draft(s, run)
    ctx.audit_target = str(run.id)
    return _detail(ctx, run)


class RunQuery(In):
    id: int
    pay_on: date | None = None  # a draft's allowance figures for this pay day …
    allowance_year: int | None = None  # … and this year (one of allowance_years)


@command("coachpay_run", "One run with each person's sessions, rates, corrections, allowance and warnings, and what "
         "the period leaves unpaid (sessions waiting for confirmation, of deleted people, without a rate, on days "
         "without membership). For a draft, the allowance figures for a chosen pay day and year.",
         input=RunQuery, output=RunDetail, method="GET", path="/coachpay/runs/{id}", tag=TAG)
def coachpay_run(ctx: Context, p: RunQuery) -> RunDetail:
    core.require(ctx)
    return _detail(ctx, _run(ctx.session, p.id), p.pay_on, p.allowance_year)


@command("coachpay_run_recompute", "Compute a draft again from the attendance lists, confirmations, rates and its "
         "corrections (the same input always gives the same draft).", input=ById, output=RunDetail, method="POST",
         path="/coachpay/runs/{id}/recompute", tag=TAG)
def coachpay_run_recompute(ctx: Context, p: ById) -> RunDetail:
    core.require(ctx)
    run = _draft(ctx.session, p.id)
    core.write_draft(ctx.session, run)
    return _detail(ctx, run)


@command("coachpay_run_delete", "Delete a draft run with its corrections (a final run is cancelled instead).",
         input=ById, output=Ok, method="DELETE", path="/coachpay/runs/{id}", tag=TAG)
def coachpay_run_delete(ctx: Context, p: ById) -> Ok:
    core.require(ctx)
    run = _draft(ctx.session, p.id)
    ctx.session.delete(run)
    return Ok()


class CorrectionIn(In):
    id: int  # the run
    member_id: int
    amount: SignedAmount  # plus or minus, minor units, not 0
    reason: Reason


@command("coachpay_correction_add", "Correct what a person gets in a draft by hand, plus or minus, with the reason "
         "(kept when the draft is computed again).", input=CorrectionIn, output=RunDetail, method="POST",
         path="/coachpay/runs/{id}/corrections", tag=TAG)
def coachpay_correction_add(ctx: Context, p: CorrectionIn) -> RunDetail:
    core.require(ctx)
    s = ctx.session
    run = _draft(s, p.id)
    if p.amount == 0:
        raise CommandError("cp_correction_zero", 400)
    if s.get(Member, p.member_id) is None:
        raise CommandError("cp_unknown_member", 400, p.member_id)
    s.add(CpCorrection(run_id=run.id, member_id=p.member_id, amount=p.amount, reason=p.reason, created_by=ctx.actor))
    s.flush()
    core.write_draft(s, run)
    return _detail(ctx, run)


@command("coachpay_correction_delete", "Remove a correction of a draft.", input=ById, output=RunDetail,
         method="DELETE", path="/coachpay/corrections/{id}", tag=TAG)
def coachpay_correction_delete(ctx: Context, p: ById) -> RunDetail:
    core.require(ctx)
    s = ctx.session
    c = s.get(CpCorrection, p.id)
    if c is None:
        raise NotFound()
    run = _draft(s, c.run_id)
    s.delete(c)
    s.flush()
    core.write_draft(s, run)
    return _detail(ctx, run)


# --- finalizing and cancelling ---------------------------------------------------------------------------------------

class FinalizeIn(In):
    id: int
    check: str  # the run's `check` as the caller saw it: refused if who gets what changed meanwhile
    pay_on: date | None = None  # the transfers' execution day (left out: the next TARGET business day)
    allowance_year: int | None = None  # which year the payments count for (one of allowance_years; default pay day's)
    accept_over_allowance: list[int] = Field(default_factory=list, max_length=500)  # members paid beyond it anyway
    accept_unpaid: bool = False  # finalize although sessions wait for confirmation or have no rate


PAY_DAYS_AHEAD = 15  # banks keep a transfer order at most a few weeks; a far day is more likely a typing mistake


def _remittance(s: Session, run: CpRun, name: str) -> str:
    look = club_settings.load(s, "look", club_settings.ClubLook)
    template = core.load_settings(s).remittance
    values = {"club": look.short_name or look.name, "period": core.period_label(run.period_start, run.period_end),
              "name": name}
    for key, value in values.items():
        template = template.replace("{" + key + "}", value)
    return template


@command("coachpay_run_finalize", "Make a draft final, once its period has ended: computed once more (refused if who "
         "gets what is no longer what was shown: `check`), sessions waiting for confirmation or without a rate need "
         "accept_unpaid, everyone paid needs an account (euros: an IBAN in SEPA; outside the EEA with address and "
         "BIC), each person beyond the yearly allowance needs to be named in accept_over_allowance, the pay day is a "
         "TARGET business day within 15 days. Locks the run, keeps a snapshot of each account and makes the SEPA "
         "transfer file (euros).", input=FinalizeIn, output=RunDetail, method="POST",
         path="/coachpay/runs/{id}/finalize", tag=TAG)
def coachpay_run_finalize(ctx: Context, p: FinalizeIn) -> RunDetail:
    from ..feeruns import fee_settings
    from ..sepa import target_day

    core.require(ctx)
    s = ctx.session
    run = _draft(s, p.id)
    if today() <= date.fromisoformat(run.period_end):
        raise CommandError("cp_period_open", 409, run.period_end)
    draft = core.write_draft(s, run)
    items = list(s.scalars(select(CpItem).where(CpItem.run_id == run.id).order_by(CpItem.name, CpItem.id)))
    if core.check_of(items) != p.check:
        raise CommandError("cp_changed", 409, money.format_amount(run.total, run.currency, ctx.lang))
    if (draft.waiting or draft.no_rate) and not p.accept_unpaid:
        raise CommandError("cp_unpaid_sessions", 409, draft.waiting, draft.no_rate)
    sepa = money.is_sepa_currency(run.currency)
    pay_on = p.pay_on or core.next_pay_day()
    if pay_on < today():
        raise CommandError("cp_pay_day_past", 400)
    if pay_on > today() + timedelta(days=PAY_DAYS_AHEAD):
        raise CommandError("cp_pay_day_far", 400, PAY_DAYS_AHEAD)
    if sepa and not target_day(pay_on):
        raise CommandError("cp_pay_day_not_target", 400, pay_on.isoformat())
    years = allowance_years(run, pay_on)
    year = p.allowance_year or pay_on.year
    if year not in years:
        raise CommandError("cp_bad_allowance_year", 400, " / ".join(str(y) for y in years))
    members = {m.id: m for m in s.scalars(select(Member).where(Member.id.in_(
        [i.member_id for i in items if i.member_id is not None])))}
    if negative := [i.name for i in items if i.amount < 0]:
        raise CommandError("cp_negative_item", 409, ", ".join(negative))
    problems: dict[str, list[str]] = {}
    for i in items:
        for code in _payee_problems(run, i, members.get(i.member_id or 0)):
            problems.setdefault(code, []).append(i.name)
    for code in ("no_account", "iban_not_sepa", "address_missing", "bic_missing"):
        if code in problems:
            raise CommandError(f"cp_{code}", 409, ", ".join(problems[code]))
    core.set_allowance(s, run, items, year)
    if over := [i.name for i in items if core.over_allowance(i) and i.member_id not in p.accept_over_allowance]:
        raise CommandError("cp_over_allowance", 409, ", ".join(over))
    for i in items:  # the snapshot: lists and files of the final run use only this
        m = members.get(i.member_id or 0)
        account, other = account_of(m)
        i.payee_name = (m.account_holder or i.name) if m else i.name
        i.account_enc = crypto.encrypt(account or other)
        i.bic = m.bic if m else ""
        i.iban_hint = _masked(m)
        if i.amount > 0:
            i.end_to_end_id = f"VHCP{run.id}-{i.id}"
    payable = [i for i in items if i.amount > 0]
    if sepa and payable:
        name, account, bic = payer(s)
        if not account or iban.problem(account):
            raise CommandError("cp_no_payer", 409)
        f = fee_settings(s)
        club_address = sepa_transfer.Address(f.creditor_country, f.creditor_city, f.creditor_street,
                                             f.creditor_postcode)
        transfers = []
        for i in payable:
            m = members[i.member_id or 0]
            to = crypto.decrypt(i.account_enc)
            far = sepa_transfer.needs_address(to)
            if far and not (club_address.town and club_address.country):
                raise CommandError("cp_payer_address_missing", 409)
            transfers.append(sepa_transfer.Transfer(
                i.end_to_end_id, i.amount, i.payee_name, to, i.bic, _remittance(s, run, i.name),
                sepa_transfer.Address(m.country, m.city, m.street, m.postcode) if far else sepa_transfer.Address()))
        message_id = f"VH-CP-{run.id}-{datetime.now().strftime('%Y%m%d%H%M%S')}"
        look = club_settings.load(s, "look", club_settings.ClubLook)
        xml = sepa_transfer.pain001(message_id, sepa_transfer.Payer(name or look.name, account, bic, club_address),
                                    pay_on, transfers)
        label = core.period_label(run.period_start, run.period_end)
        stored = filestore.store().save(s, f"coach-payments-{label}-{run.id}.xml", "application/xml", xml, True,
                                        f"cp_run:{run.id}")
        run.file_id, run.message_id = stored.id, message_id
    run.status, run.pay_on = "final", pay_on.isoformat()
    run.finalized_at, run.finalized_by = utcnow(), ctx.actor
    s.flush()
    return _detail(ctx, run)


class CancelIn(In):
    id: int
    reason: Reason


@command("coachpay_run_cancel", "Cancel a final run (only if its transfers were not made, or were taken back): it "
         "no longer counts for allowances or sessions, its statements not sent yet do not go out; its file stays. "
         "A new draft of the period can be made then.", input=CancelIn, output=RunDetail, method="POST",
         path="/coachpay/runs/{id}/cancel", tag=TAG)
def coachpay_run_cancel(ctx: Context, p: CancelIn) -> RunDetail:
    core.require(ctx)
    s = ctx.session
    run = _run(s, p.id)
    if run.status != "final":
        raise CommandError("cp_run_not_final", 409)
    run.status, run.cancelled_at, run.cancelled_by, run.cancel_reason = "cancelled", utcnow(), ctx.actor, p.reason
    for r in s.scalars(select(MessageRecipient).where(
            MessageRecipient.mail_ref.in_([f"coachpay:{i}" for i in s.scalars(
                select(CpItem.id).where(CpItem.run_id == run.id))]),
            MessageRecipient.status.in_(("pending", "failed")))):
        r.status, r.error = "skipped", "cp_run_cancelled"
    s.flush()
    return _detail(ctx, run)


# --- confirming sessions coaches added -------------------------------------------------------------------------------

class ConfirmQuery(In):
    state: Literal["open", "decided", "all"] = "open"


class ConfirmRow(Out):
    session_id: int
    day: str
    group: str
    start_time: str
    end_time: str
    minutes: int
    place: str
    note: str
    added_by: str  # the coach whose link added it
    leaders: list[str]  # coaches and helpers entered as present
    state: str  # open | confirmed | rejected | changed (length or leaders changed since the decision: decide again)
    decision_note: str
    paid: bool  # a final run paid it: the decision stays


class ConfirmList(Out):
    items: list[ConfirmRow]


def _link_member_names(s: Session, actors: set[str]) -> dict[str, str]:
    from ..models import PersonalLink

    ids = {int(a.rsplit(":", 1)[1]) for a in actors if a.rsplit(":", 1)[-1].isdigit()}
    out: dict[str, str] = {}
    for link, m in s.execute(select(PersonalLink, Member).join(Member, PersonalLink.member_id == Member.id)
                             .where(PersonalLink.id.in_(ids))).all():
        out[f"{core.COACH_ACTOR}{link.id}"] = f"{m.first_name} {m.last_name}"
    return out


@command("coachpay_confirmations", "Sessions coaches added on their phone (not in the plan): paid only once "
         "confirmed. Open ones, decided ones or all, with who led them.", input=ConfirmQuery, output=ConfirmList,
         method="GET", path="/coachpay/confirmations", tag=TAG)
def coachpay_confirmations(ctx: Context, p: ConfirmQuery) -> ConfirmList:
    core.require(ctx)
    s = ctx.session
    recs = [r for r in s.scalars(select(AttSession).where(
        AttSession.schedule_id.is_(None), AttSession.created_by.startswith(core.COACH_ACTOR),
        AttSession.cancelled.is_(False)).order_by(AttSession.day.desc(), AttSession.start_time))]
    ids = [r.id for r in recs]
    decided = {c.session_id: c for c in s.scalars(select(CpConfirmation).where(CpConfirmation.session_id.in_(ids)))}
    leaders: dict[int, list[str]] = {}
    for sid, first, last in s.execute(select(AttEntry.session_id, Member.first_name, Member.last_name)
                                      .join(Member, AttEntry.member_id == Member.id)
                                      .where(AttEntry.session_id.in_(ids), AttEntry.role.in_(core.LEAD),
                                             AttEntry.status == "present")).all():
        leaders.setdefault(sid, []).append(f"{first} {last}")
    groups = {g.id: g.name for g in s.scalars(select(SportGroup))}
    names = _link_member_names(s, {r.created_by for r in recs})
    paid = core.paid_session_ids(s, ids)
    led = core.session_leaders(s, ids)
    items = []
    for r in recs:
        c = decided.get(r.id)
        state = core.confirmation_state(c, r, led.get(r.id, []))  # "changed": decided on other times or leaders
        if (p.state == "open" and state not in ("open", "changed")) or (p.state == "decided" and state == "open"):
            continue
        if r.id not in leaders and c is None:
            continue  # nobody led it (yet): nothing to pay
        items.append(ConfirmRow(session_id=r.id, day=r.day, group=groups.get(r.group_id, ""), start_time=r.start_time,
                                end_time=r.end_time, minutes=core.length(r), place=r.place,
                                note=r.note, added_by=names.get(r.created_by, ""), leaders=leaders.get(r.id, []),
                                state=state, decision_note=c.note if c else "", paid=r.id in paid))
    return ConfirmList(items=items)


class DecideIn(In):
    session_ids: list[int] = Field(min_length=1, max_length=500)
    state: Literal["confirmed", "rejected", "open"]  # open: take the decision back
    note: Annotated[str, StringConstraints(max_length=500)] = ""


@command("coachpay_confirm", "Confirm or reject sessions coaches added (or take the decision back while no final "
         "run paid them); right coachpay.confirm (the board). A decision holds for the session's length and leaders "
         "as they were; a change opens it again. Drafts are computed again.", input=DecideIn, output=ConfirmList,
         method="POST", path="/coachpay/confirmations", tag=TAG, right="coachpay.confirm")
def coachpay_confirm(ctx: Context, p: DecideIn) -> ConfirmList:
    core.require(ctx)
    s = ctx.session
    recs = {r.id: r for r in s.scalars(select(AttSession).where(AttSession.id.in_(p.session_ids)))}
    if set(recs) != set(p.session_ids) or not all(core.needs_confirmation(r) for r in recs.values()):
        raise NotFound()
    # a session a final run paid keeps its decision (it was confirmed then)
    changing = {sid for sid in p.session_ids if (c := s.get(CpConfirmation, sid)) is not None and c.state != p.state}
    if core.paid_session_ids(s, changing):
        raise CommandError("cp_session_paid", 409)
    led = core.session_leaders(s, p.session_ids)
    for sid in p.session_ids:
        row = s.get(CpConfirmation, sid)
        if p.state == "open":
            if row is not None:
                s.delete(row)
            continue
        if row is None:
            row = CpConfirmation(session_id=sid, state=p.state, decided_by=ctx.actor)
            s.add(row)
        # what is decided on: a later change of the times or of who led it opens the session again
        row.state, row.note, row.decided_by, row.decided_at = p.state, p.note, ctx.actor, utcnow()
        row.minutes, row.leaders = core.length(recs[sid]), json.dumps(led.get(sid, []))
    s.flush()
    core.recompute_drafts(s)
    ctx.audit_target = ",".join(str(x) for x in p.session_ids)[:200]
    return coachpay_confirmations(ctx, ConfirmQuery(state="all"))


# --- files -----------------------------------------------------------------------------------------------------------

class FileIn(In):
    id: int
    cancelled: bool = False  # a cancelled run's file only when asked for on purpose (it must not go to the bank)


@command("coachpay_transfer_file", "The SEPA credit transfer file (pain.001.001.09) of a final run, for online "
         "banking; of a cancelled run only with cancelled=true (named so). Each download is noted on the run and "
         "written to the audit log.", input=FileIn, output=None, method="GET", path="/coachpay/runs/{id}/sepa",
         tag=TAG, audit=True, write=True)
def coachpay_transfer_file(ctx: Context, p: FileIn) -> FileResult:
    core.require(ctx)
    s = ctx.session
    run = _run(s, p.id)
    f = s.get(StoredFile, run.file_id) if run.file_id else None
    if f is None:
        raise NotFound()
    if run.status == "cancelled" and not p.cancelled:
        raise CommandError("cp_file_cancelled", 409)
    data = filestore.read(f)
    run.downloaded_at, run.downloaded_by = utcnow(), ctx.actor
    name = f"CANCELLED-{f.name}" if run.status == "cancelled" else f.name
    return FileResult(data, "application/xml", hashlib.sha256(data).hexdigest()[:16], filename=name)


class ListIn(In):
    id: int
    format: Literal["csv", "xlsx"] = "xlsx"


@command("coachpay_list", "A run as a list (CSV or Excel) for paying by hand or the books: per person the account, "
         "amount, purpose, sessions and hours (every currency; a draft marked as such, with today's bank data; a "
         "final run with the accounts as they were when it was made final). Written to the audit log.",
         input=ListIn, output=None, method="GET", path="/coachpay/runs/{id}/list", tag=TAG, audit=True, write=True)
def coachpay_list(ctx: Context, p: ListIn) -> FileResult:
    core.require(ctx)
    s, lang = ctx.session, ctx.lang
    run = _run(s, p.id)
    cols = ("name", "member_no", "payee", "account", "bic", "amount", "currency", "purpose", "pay_on", "sessions",
            "hours", "state")
    head = [message(f"cp_col_{c}", lang) for c in cols]
    items = list(s.scalars(select(CpItem).where(CpItem.run_id == run.id).order_by(CpItem.name, CpItem.id)))
    members = {m.id: m for m in s.scalars(select(Member).where(Member.id.in_(
        [i.member_id for i in items if i.member_id is not None])))}
    state = message(f"cp_state_{run.status}", lang)
    rows = []
    for i in items:
        m = members.get(i.member_id or 0)
        to = payee(run, i, m)  # a final run: the snapshot of finalizing, never today's bank data
        amount: Any = money.to_decimal(i.amount, run.currency)
        hours: Any = round(Decimal(i.minutes) / 60, 2)
        if p.format == "csv":
            amount = money.plain(i.amount, run.currency)
            hours = f"{hours:.2f}"
            if lang == "de":
                amount, hours = amount.replace(".", ","), hours.replace(".", ",")
        rows.append([i.name, m.member_no if m else "", to.holder,
                     iban.grouped(to.account) if to.is_iban else to.account, to.bic, amount, run.currency,
                     _remittance(s, run, i.name), run.pay_on or "", i.sessions, hours, state])
    stem = f"{message('cp_file_list', lang)}-{core.period_label(run.period_start, run.period_end)}-{run.id}"
    if p.format == "csv":
        w = sheets.CsvWriter(delimiter=";" if lang == "de" else ",")
        w.row(head)
        for r in rows:
            w.row(r)
        return FileResult(w.bytes(), "text/csv; charset=utf-8", "", filename=f"{stem}.csv")
    x = sheets.XlsxWriter(lang)
    x.add_sheet(message("cp_file_list", lang), head, [24, 10, 24, 30, 12, 12, 8, 36, 12, 8, 8, 12])
    for r in rows:
        x.row([float(v) if isinstance(v, Decimal) else v for v in r])
    return FileResult(x.bytes(), sheets.XLSX_MEDIA, "", filename=f"{stem}.xlsx")


# --- statements ------------------------------------------------------------------------------------------------------

COLUMNS: list[tuple[float, str]] = [(22 * mm, "l"), (52 * mm, "l"), (24 * mm, "l"), (22 * mm, "r"), (24 * mm, "r"),
                                    (22 * mm, "r")]


def statement(s: Session, run: CpRun, item: CpItem, lang: str) -> pdfs.Document:
    """One person's statement: the sessions with rate and amount, corrections, total, the allowance of the year and
    how it is paid; the club's letterhead."""
    cur = run.currency

    def m(v: int) -> str:
        return money.format_amount(v, cur, lang)

    look = club_settings.load(s, "look", club_settings.ClubLook)
    period = f"{shown(run.period_start, lang)} – {shown(run.period_end, lang)}"
    rows: list[pdfs.Row] = [(message("cp_pdf_name", lang), item.name or message("cp_deleted", lang)),
                            (message("cp_pdf_period", lang), period),
                            (message("cp_pdf_state", lang), message(f"cp_state_{run.status}", lang))]
    if run.pay_on:
        rows.append((message("cp_pdf_pay_on", lang), shown(run.pay_on, lang)))
    if item.iban_hint and run.status != "draft":
        rows.append((message("cp_pdf_account", lang), item.iban_hint))
    table = pdfs.Table(COLUMNS, [message(f"cp_pdf_col_{c}", lang) for c in ("day", "group", "role", "length", "rate",
                                                                              "amount")])
    for x in json.loads(item.lines):
        if x["unit"] == "hour":
            rate = message("cp_pdf_per_hour", lang, m(x["rate"]))
        elif x["unit"] == "session":
            rate = message("cp_pdf_per_session", lang, m(x["rate"]))
        else:
            rate = message("cp_pdf_no_rate", lang)
        extra = f"\n{message('cp_pdf_added', lang)}" if x.get("added_by_coach") else ""
        if x.get("late"):
            extra += f"\n{message('cp_pdf_late', lang)}"
        table.rows.append(pdfs.TableRow([shown(x["day"], lang), f"{x['group']}\n{x['start_time']}–{x['end_time']}"
                                         + extra, message(f"cp_role_{x['role']}", lang),
                                         f"{x['minutes'] // 60}:{x['minutes'] % 60:02d} h", rate, m(x["amount"])]))
    table.rows.append(pdfs.TableRow(["", message("cp_pdf_earned", lang), "", f"{item.minutes // 60}:"
                                     f"{item.minutes % 60:02d} h", "", m(item.earned)], bold=True))
    for c in json.loads(item.fixes or "[]"):
        table.rows.append(pdfs.TableRow([shown(c["created_at"][:10], lang),
                                         message("cp_pdf_correction", lang, c["reason"] or "–"), "", "", "",
                                         m(c["amount"])]))
    table.rows.append(pdfs.TableRow(["", message("cp_pdf_total", lang), "", "", "", m(item.amount)], bold=True))
    sections = [pdfs.Section(message("cp_pdf_head", lang), rows),
                pdfs.Section(message("cp_pdf_sessions", lang), table=table)]
    if item.allowance in ("uel", "ehrenamt") and item.allowance_year:
        limit = item.allowance_limit
        after = item.allowance_before + item.amount
        allowance_rows: list[pdfs.Row] = [
            (message("cp_pdf_allowance", lang), message(f"cp_allowance_{item.allowance}", lang)),
            (message("cp_pdf_year", lang), str(item.allowance_year)),
            (message("cp_pdf_limit", lang), m(limit) if limit is not None else "–"),
            (message("cp_pdf_before", lang), m(item.allowance_before)),
            (message("cp_pdf_after", lang), m(after))]
        if limit is not None:
            allowance_rows.append((message("cp_pdf_remaining", lang), m(max(0, limit - after))))
            if after > limit:
                allowance_rows.append(("", message("cp_pdf_over", lang, m(after - limit))))
        allowance_rows.append(("", message("cp_pdf_allowance_note", lang)))
        sections.append(pdfs.Section(message("cp_pdf_allowance_head", lang), allowance_rows))
    title = message("cp_pdf_title", lang, core.period_label(run.period_start, run.period_end))
    doc = letterhead.document(s, lang, title, transliteration_note=message("doc_transliterated", lang))
    doc.sections = sections
    doc.footer = message("cp_pdf_footer", lang, look.name, shown(today(), lang))
    return doc


class StatementIn(In):
    id: int
    item_id: int


def _item(s: Session, run: CpRun, item_id: int) -> CpItem:
    item = s.get(CpItem, item_id)
    if item is None or item.run_id != run.id:
        raise NotFound()
    return item


@command("coachpay_statement", "One person's statement of a run as PDF (sessions, rates, corrections, allowance). "
         "Written to the audit log.", input=StatementIn, output=None, method="GET",
         path="/coachpay/runs/{id}/statements/{item_id}", tag=TAG, audit=True, write=True)
def coachpay_statement(ctx: Context, p: StatementIn) -> FileResult:
    core.require(ctx)
    s = ctx.session
    run = _run(s, p.id)
    item = _item(s, run, p.item_id)
    data = pdfs.render(statement(s, run, item, ctx.lang)).data
    name = f"{message('cp_file_statement', ctx.lang)}-{core.period_label(run.period_start, run.period_end)}-{item.id}"
    return FileResult(data, "application/pdf", "", filename=f"{name}.pdf")


@command("coachpay_statements", "Every statement of a run as one PDF (one person per page, for printing). Written to "
         "the audit log.", input=ById, output=None, method="GET", path="/coachpay/runs/{id}/statements", tag=TAG,
         audit=True, write=True)
def coachpay_statements(ctx: Context, p: ById) -> FileResult:
    core.require(ctx)
    s = ctx.session
    run = _run(s, p.id)
    items = list(s.scalars(select(CpItem).where(CpItem.run_id == run.id).order_by(CpItem.name, CpItem.id)))
    if not items:
        raise CommandError("cp_run_empty", 409)
    data = pdfs.render_all([statement(s, run, i, ctx.lang) for i in items]).data
    name = f"{message('cp_file_statement', ctx.lang)}-{core.period_label(run.period_start, run.period_end)}-{run.id}"
    return FileResult(data, "application/pdf", "", filename=f"{name}.pdf")


def mail(s: Session, item_id: int, lang: str, name: str) -> tuple[str, str, list[tuple[str, str, bytes]]]:
    """The e-mail of one statement in the recipient's language (messages.MAIL_BUILDERS)."""
    item = s.get(CpItem, item_id)
    run = s.get(CpRun, item.run_id) if item else None
    if item is None or run is None:
        raise NotFound()
    lang = lang if lang in LANGUAGES else "en"
    look = club_settings.load(s, "look", club_settings.ClubLook)
    period = f"{shown(run.period_start, lang)} – {shown(run.period_end, lang)}"
    # the amount only in the PDF: an e-mail passes servers that a bank statement does not
    own = owntexts.load(s)
    body = "\n".join([own("cp_mail_hello", lang, name=name), "",
                      own("cp_mail_body", lang, period=period, pay_day=shown(run.pay_on or "", lang)), "",
                      message("cp_mail_attached", lang)])
    file = (f"{message('cp_file_statement', lang)}-{core.period_label(run.period_start, run.period_end)}.pdf",
            "application/pdf", pdfs.render(statement(s, run, item, lang)).data)
    return own("cp_mail_subject", lang, club=look.short_name or look.name, period=period), body, [file]


def withdrawn(s: Session, item_id: int) -> str:
    item = s.get(CpItem, item_id)
    run = s.get(CpRun, item.run_id) if item else None
    return "" if run is not None and run.status == "final" else "cp_run_cancelled"


messages.MAIL_BUILDERS["coachpay"] = (mail, withdrawn)


class SendIn(In):
    id: int
    item_ids: list[int] | None = None  # left out: everyone in the run
    again: bool = False  # also to those already sent one


class SendOut(Out):
    message_id: int
    emails: int
    without_email: int
    skipped_sent: int


@command("coachpay_send", "Send the statements of a final run by e-mail in the background (kind \"duty\": also to "
         "those who opted out of information), each person their own PDF. Already sent ones are left out unless "
         "again is true. Needs the module \"Messages\" with a mail server and the right to send messages.",
         input=SendIn, output=SendOut, method="POST", path="/coachpay/runs/{id}/send", tag=TAG)
def coachpay_send(ctx: Context, p: SendIn) -> SendOut:
    core.require(ctx)
    if ctx.rights is not None and not roles.allows(ctx.rights, "messages"):
        raise CommandError("forbidden", 403)
    s = ctx.session
    run = _run(s, p.id)
    if run.status != "final":
        raise CommandError("cp_run_not_final", 409)
    cfg = messages.sending_settings(s)
    if not modules.enabled(s).get("messages") or not messages.email_ready(cfg):
        raise CommandError("cp_need_messages", 409)
    items = list(s.scalars(select(CpItem).where(CpItem.run_id == run.id, CpItem.member_id.is_not(None))))
    if p.item_ids is not None:
        wanted = set(p.item_ids)
        items = [i for i in items if i.id in wanted]
        if len(items) != len(wanted):
            raise NotFound()
    skipped = 0
    if not p.again:
        sent = _sent(s, [i.id for i in items])
        skipped = sum(1 for i in items if sent.get(i.id))
        items = [i for i in items if not sent.get(i.id)]
    if not items:
        raise CommandError("cp_all_sent", 409)
    look = club_settings.load(s, "look", club_settings.ClubLook)
    period = f"{shown(run.period_start, ctx.lang)} – {shown(run.period_end, ctx.lang)}"
    m = Message(created_by=ctx.actor, audience_kind="members",
                audience_names=json.dumps([i.name for i in items], ensure_ascii=False), channels="email",
                subject=message("cp_mail_subject", ctx.lang, look.short_name or look.name, period),
                body=message("cp_mail_log", ctx.lang, run.id, period), reply_to=cfg.reply_to, lang=ctx.lang,
                kind="duty", route="email")
    s.add(m)
    s.flush()
    emails = without = 0
    for item in items:
        people, _ = messages.resolve(s, messages.Audience(kind="members", ids=[item.member_id or 0]), "email", "duty",
                                     ctx.lang)
        own = [x for x in people if x.email and x.contact_id is None]  # the statement goes to the person only
        if not own:
            without += 1
            continue
        x = own[0]
        s.add(MessageRecipient(message_id=m.id, member_id=x.member_id, name=x.name, channel="email",
                               address=x.email, lang=x.lang, status="pending", people=json.dumps([x.key]),
                               as_member=True, mail_ref=f"coachpay:{item.id}"))
        emails += 1
    if not emails:
        raise CommandError("cp_all_sent", 409) if skipped else CommandError("no_recipients", 400)
    s.flush()
    messages.start_job(ctx, m)
    return SendOut(message_id=m.id, emails=emails, without_email=without, skipped_sent=skipped)

