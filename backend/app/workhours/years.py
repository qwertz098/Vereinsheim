"""The year of the work hours: balances per account, closing it (the board's alone, right "workhours.charge": further
claims for missing hours, charged by the payers' next fee run), opening it again while no run has charged them,
statements as PDF, the year as Excel or CSV, the shift list of a task for printing."""

import hashlib
import json
from datetime import date
from typing import Literal

from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import modules, pdfs, sheets
from .. import settings as club_settings
from ..commands import CommandError, Context, FileResult, NotFound, command
from ..dates import shown, today
from ..documents import letterhead_logo
from ..i18n import message
from ..models import Family, Member, utcnow
from ..schemas import ById, In, Ok, Out
from . import core, rules
from .admin import TAG, Year, YearIn, _names, bookings_out, money_shown, tasks_out
from .models import WhBooking, WhCharge, WhClose, WhTask

CHARGE = "workhours.charge"


class PersonLine(Out):
    member_id: int
    name: str
    owed: int
    why: str  # set | none | fee_exempt | age | category | prorated | full
    months: int
    done: int
    no_birth_date: bool  # the age rule took them as within the range


class AccountOut(Out):
    key: str  # f<family id> | m<member id>
    family_id: int | None
    name: str  # the family's or the member's
    payer_id: int | None
    payer_name: str
    owed: int
    done: int
    missing: int
    amount: int
    capped: bool
    people: list[PersonLine]
    charged: bool  # closed: a further claim was made
    claim_run_id: int | None  # the fee run that charged it


class Balances(Out):
    year: int
    rate: int
    currency: str
    closed: bool
    closed_at: str | None
    closed_by: str
    owed: int
    done: int
    missing: int
    total: int  # what the missing hours cost together
    proposed: int  # reported minutes still to confirm
    check: str  # closing needs this: the balances seen are the ones charged
    accounts: list[AccountOut]


def _check(year: int, rate: int, accounts: list[rules.Account]) -> str:
    blob = json.dumps([year, rate, [(a.key, a.payer_id, a.owed, a.done, a.amount) for a in accounts]])
    return hashlib.sha256(blob.encode()).hexdigest()[:16]


def balances(s: Session, year: int) -> Balances:
    cfg = core.load(s)
    done_close = core.closed(s, year)
    proposed = sum(b.minutes for b in s.scalars(select(WhBooking).where(WhBooking.year == year,
                                                                       WhBooking.state == "proposed")))
    if done_close is not None:
        charges = list(s.scalars(select(WhCharge).where(WhCharge.year == year).order_by(WhCharge.name)))
        from ..payments.models import FeeClaim

        claims = {c.id: c for c in s.scalars(select(FeeClaim).where(FeeClaim.id.in_(
            [c.claim_id for c in charges if c.claim_id])))}
        names = _names(s, {c.member_id or 0 for c in charges})
        accounts = [AccountOut(key=f"c{c.id}", family_id=c.family_id, name=c.name,
                               payer_id=c.member_id, payer_name=names.get(c.member_id or 0, ""), owed=c.owed,
                               done=c.done, missing=c.missing, amount=c.amount, capped=False, people=[],
                               charged=c.claim_id is not None,
                               claim_run_id=claims[c.claim_id].run_id if c.claim_id in claims else None)
                    for c in charges]
        return Balances(year=year, rate=done_close.rate, currency=done_close.currency, closed=True,
                        closed_at=done_close.closed_at, closed_by=done_close.closed_by,
                        owed=sum(a.owed for a in accounts), done=sum(a.done for a in accounts),
                        missing=sum(a.missing for a in accounts), total=done_close.total, proposed=proposed,
                        check="", accounts=accounts)
    people, found = core.accounts(s, year)
    by_id = {p.id: p for p in people}
    r = core.rules_of(cfg)
    done = core.done_by_member(s, year, list(by_id))
    families = {f.id: f.name for f in s.scalars(select(Family))}
    out = []
    for a in found:
        lines = []
        for mid in a.member_ids:
            p = by_id[mid]
            o = rules.obligation(p, year, r)
            lines.append(PersonLine(member_id=mid, name=p.name, owed=o.minutes, why=o.why, months=o.months,
                                    done=done.get(mid, 0), no_birth_date=p.birth_date is None))
        payer = by_id.get(a.payer_id or 0)
        payer_name = payer.name if payer else (_names(s, {a.payer_id or 0}).get(a.payer_id or 0, ""))
        title = families.get(a.family_id or 0, "") if a.family_id is not None else lines[0].name
        out.append(AccountOut(key=a.key, family_id=a.family_id, name=title, payer_id=a.payer_id,
                              payer_name=payer_name, owed=a.owed, done=a.done, missing=a.missing, amount=a.amount,
                              capped=a.capped, people=lines, charged=False, claim_run_id=None))
    from ..db import fold

    out.sort(key=lambda x: fold(x.name))
    return Balances(year=year, rate=cfg.rate, currency=club_settings.currency(s), closed=False, closed_at=None,
                    closed_by="", owed=sum(a.owed for a in found), done=sum(a.done for a in found),
                    missing=sum(a.missing for a in found), total=sum(a.amount for a in found), proposed=proposed,
                    check=_check(year, cfg.rate, found), accounts=out)


@command("workhours_balances", "The year's accounts: what each member or family owes, did and misses, and what the "
         "missing hours cost; for a closed year what was charged.", input=YearIn, output=Balances, method="GET",
         path="/workhours/balances", tag=TAG)
def workhours_balances(ctx: Context, p: YearIn) -> Balances:
    core.require(ctx)
    return balances(ctx.session, p.year)


class CloseIn(In):
    year: Year
    check: str  # from workhours_balances: the balances seen are the ones charged


class CloseOut(Out):
    year: int
    claims: int
    total: int


@command("workhours_close", "Close a year (once, after it ended): each account that misses hours gets a further claim "
         "(missing hours × rate) that its payer's next fee run charges. Needs the module \"Fees\"; refused when the "
         "balances changed since they were looked at. The board only.", input=CloseIn, output=CloseOut,
         method="POST", path="/workhours/close", tag=TAG, right=CHARGE)
def workhours_close(ctx: Context, p: CloseIn) -> CloseOut:
    core.require(ctx)
    s = ctx.session
    if not modules.enabled(s).get("fees"):
        raise CommandError("wh_need_fees", 409)
    if p.year >= today().year:
        raise CommandError("wh_year_running", 409, p.year)
    if core.closed(s, p.year) is not None:
        raise CommandError("wh_year_closed", 409, p.year)
    cfg = core.load(s)
    people, found = core.accounts(s, p.year)
    if _check(p.year, cfg.rate, found) != p.check:
        raise CommandError("wh_balances_changed", 409)
    from ..payments.models import FeeClaim

    names = {x.id: x.name for x in people}
    families = {f.id: f.name for f in s.scalars(select(Family))}
    close = WhClose(year=p.year, rate=cfg.rate, currency=club_settings.currency(s), closed_by=ctx.actor,
                    closed_at=utcnow())
    s.add(close)
    s.flush()
    made = total = 0
    for a in found:
        claim_id = None
        if a.amount > 0 and a.payer_id is not None:
            payer = s.get(Member, a.payer_id)
            if payer is None:
                raise CommandError("claim_without_payer", 409)
            note = message("wh_claim_note", ctx.lang, p.year, core.hours(a.missing))
            claim = FeeClaim(member_id=payer.id, payer_name=payer.account_holder or core.name(payer), kind="charge",
                             amount_cents=a.amount, note=note, created_by=ctx.actor)
            s.add(claim)
            s.flush()
            claim_id = claim.id
            made += 1
            total += a.amount
        title = families.get(a.family_id or 0, "") if a.family_id is not None else names.get(a.member_ids[0], "")
        s.add(WhCharge(year=p.year, member_id=a.payer_id, family_id=a.family_id, name=title, owed=a.owed,
                       done=a.done, missing=a.missing, amount=a.amount if claim_id else 0, claim_id=claim_id))
    close.total = total
    # reported hours nobody confirmed stay reported: they do not count in a closed year
    return CloseOut(year=p.year, claims=made, total=total)


@command("workhours_reopen", "Open a closed year again: its further claims go, as long as no fee run has charged "
         "them. The board only.", input=YearIn, output=Ok, method="POST", path="/workhours/reopen", tag=TAG,
         right=CHARGE)
def workhours_reopen(ctx: Context, p: YearIn) -> Ok:
    core.require(ctx)
    s = ctx.session
    close = core.closed(s, p.year)
    if close is None:
        raise CommandError("wh_year_not_closed", 409, p.year)
    from ..payments.models import FeeClaim

    charges = list(s.scalars(select(WhCharge).where(WhCharge.year == p.year)))
    claims = list(s.scalars(select(FeeClaim).where(FeeClaim.id.in_([c.claim_id for c in charges if c.claim_id]))))
    if any(c.run_id is not None for c in claims):
        raise CommandError("wh_claims_charged", 409)
    for c in claims:
        s.delete(c)
    s.flush()
    s.delete(close)
    return Ok()


# --- statements -------------------------------------------------------------------------------------------------------

def _columns() -> list[tuple[float, str]]:
    from reportlab.lib.units import mm

    return [(24 * mm, "l"), (48 * mm, "l"), (74 * mm, "l"), (20 * mm, "r")]


def _why(why: str, lang: str) -> str:
    return message(f"wh_why_{why}", lang)


def statement(s: Session, year: int, account: AccountOut, lang: str) -> pdfs.Document:
    """One account's statement: per person what they owe and why, the hours done (each booking), what is missing and
    what it costs."""
    look = club_settings.load(s, "look", club_settings.ClubLook)
    rate = balances_rate(s, year)
    rows: list[pdfs.Row] = [(message("wh_pdf_name", lang), account.name or message("wh_deleted", lang)),
                            (message("wh_pdf_year", lang), str(year)),
                            (message("wh_pdf_owed", lang), f"{core.hours(account.owed)} h"),
                            (message("wh_pdf_done", lang), f"{core.hours(account.done)} h"),
                            (message("wh_pdf_missing", lang), f"{core.hours(account.missing)} h")]
    if account.missing:
        rows.append((message("wh_pdf_amount", lang),
                     message("wh_pdf_amount_of", lang, money_shown(s, account.amount, lang),
                             money_shown(s, rate, lang))))
    if account.capped:
        rows.append(("", message("wh_pdf_capped", lang)))
    sections = [pdfs.Section(message("wh_pdf_head", lang), rows)]
    if account.people:
        people = [(p.name, f"{core.hours(p.owed)} h · {_why(p.why, lang)}") for p in account.people]
        sections.append(pdfs.Section(message("wh_pdf_people", lang), people))
    ids = [p.member_id for p in account.people] or ([account.payer_id] if account.payer_id else [])
    rows_b = list(s.scalars(select(WhBooking).where(WhBooking.year == year, WhBooking.state == "booked",
                                                    WhBooking.member_id.in_(ids)).order_by(WhBooking.day)))
    table = pdfs.Table(_columns(), [message(f"wh_pdf_col_{c}", lang) for c in ("day", "who", "what", "time")])
    for b in bookings_out(s, rows_b):
        table.rows.append(pdfs.TableRow([shown(b.day, lang), b.name, " · ".join(x for x in (b.task_name, b.note) if x)
                                         or "–", core.hours(b.minutes)]))
    table.rows.append(pdfs.TableRow(["", message("wh_pdf_total", lang), "", core.hours(sum(b.minutes
                                                                                         for b in rows_b))],
                                    bold=True))
    sections.append(pdfs.Section(message("wh_pdf_bookings", lang), table=table))
    return pdfs.Document(title=message("wh_pdf_title", lang, year), club=look.name, logo=letterhead_logo(s),
                         sections=sections, footer=message("wh_pdf_footer", lang, look.name, shown(today(), lang)),
                         transliteration_note=message("doc_transliterated", lang))


def balances_rate(s: Session, year: int) -> int:
    close = core.closed(s, year)
    return close.rate if close is not None else core.load(s).rate


class StatementIn(In):
    year: Year
    member_id: int | None = None  # the account this member belongs to; left out: every account (one per page)


@command("workhours_statement", "Statements of a year as PDF: the account of one member (with their family), or every "
         "account one per page. Written to the audit log.", input=StatementIn, output=None, method="GET",
         path="/workhours/statement", tag=TAG, audit=True, write=True)
def workhours_statement(ctx: Context, p: StatementIn) -> FileResult:
    core.require(ctx)
    s = ctx.session
    b = balances(s, p.year)
    accounts = b.accounts
    if p.member_id is not None:
        accounts = [a for a in accounts if p.member_id in {x.member_id for x in a.people}
                    or (b.closed and a.payer_id == p.member_id)]
        if not accounts:
            raise NotFound()
    if not accounts:
        raise CommandError("wh_nothing_owed", 409, p.year)
    data = pdfs.render_all([statement(s, p.year, a, ctx.lang) for a in accounts]).data
    return FileResult(data, "application/pdf", "", filename=f"{message('wh_file_statement', ctx.lang)}-{p.year}.pdf")


class ExportIn(In):
    year: Year
    format: Literal["xlsx", "csv"] = "xlsx"


@command("workhours_export", "The year as Excel (accounts and hours) or CSV (accounts); texts a spreadsheet would run "
         "as a formula are made harmless. Written to the audit log.", input=ExportIn, output=None, method="GET",
         path="/workhours/export", tag=TAG, audit=True, write=True)
def workhours_export(ctx: Context, p: ExportIn) -> FileResult:
    core.require(ctx)
    s = ctx.session
    lang = ctx.lang
    b = balances(s, p.year)
    head = [message(f"wh_col_{c}", lang) for c in ("name", "payer", "owed", "done", "missing", "amount")]
    rows = [[a.name, a.payer_name, core.hours(a.owed), core.hours(a.done), core.hours(a.missing),
             money_shown(s, a.amount, lang)] for a in b.accounts]
    stem = f"{message('wh_file_year', lang)}-{p.year}"
    if p.format == "csv":
        w = sheets.CsvWriter()
        w.row(head)
        for r in rows:
            w.row(r)
        return FileResult(w.bytes(), "text/csv; charset=utf-8", "", filename=f"{stem}.csv")
    x = sheets.XlsxWriter(lang)
    x.add_sheet(message("wh_sheet_accounts", lang), head)
    for r in rows:
        x.row(r)
    x.add_sheet(message("wh_sheet_hours", lang),
                [message(f"wh_col_{c}", lang) for c in ("day", "name", "task", "note", "time", "state")])
    q = select(WhBooking).join(Member, Member.id == WhBooking.member_id).where(
        WhBooking.year == p.year, Member.archived_on.is_(None)).order_by(WhBooking.day, WhBooking.id)
    for bk in bookings_out(s, list(s.scalars(q))):
        x.row([date.fromisoformat(bk.day), bk.name, bk.task_name, bk.note, core.hours(bk.minutes),
               message(f"wh_state_{bk.state}", lang)])
    return FileResult(x.bytes(), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", "",
                      filename=f"{stem}.xlsx")


@command("workhours_task_pdf", "The shift list of a task as PDF, for printing and hanging up: each shift with its "
         "time, places and who signed up (and free lines).", input=ById, output=None, method="GET",
         path="/workhours/tasks/{id}/pdf", tag=TAG, audit=True, write=True)
def workhours_task_pdf(ctx: Context, p: ById) -> FileResult:
    core.require(ctx)
    s = ctx.session
    lang = ctx.lang
    t = s.get(WhTask, p.id)
    if t is None:
        raise NotFound()
    task = tasks_out(s, [t])[0]
    look = club_settings.load(s, "look", club_settings.ClubLook)
    days = shown(task.day, lang) + (f" – {shown(task.end_day, lang)}" if task.end_day else "")
    head_rows: list[pdfs.Row] = [(message("wh_pdf_when", lang), days)]
    if task.place:
        head_rows.append((message("wh_pdf_where", lang), task.place))
    if task.lead_name:
        head_rows.append((message("wh_pdf_lead", lang), task.lead_name))
    if task.note:
        head_rows.append(("", task.note))
    sections = [pdfs.Section(task.name, head_rows)]
    for sl in task.slots:
        names = [x.name for x in sl.signups if x.state == "signed"]
        lines = names + ["______________________"] * max(0, sl.needed - len(names))
        waiting = [x.name for x in sl.signups if x.state == "waiting"]
        rows: list[pdfs.Row] = [(f"{i + 1}.", n) for i, n in enumerate(lines)]
        if waiting:
            rows.append((message("wh_pdf_waiting", lang), ", ".join(waiting)))
        title = f"{shown(sl.day, lang)} {sl.start_time}–{sl.end_time}" + (f" · {sl.label}" if sl.label else "")
        sections.append(pdfs.Section(title, rows, keep_together=True))
    doc = pdfs.Document(title=message("wh_pdf_shifts", lang, task.name), club=look.name, logo=letterhead_logo(s),
                        sections=sections, footer=message("wh_pdf_footer", lang, look.name, shown(today(), lang)),
                        transliteration_note=message("doc_transliterated", lang))
    return FileResult(pdfs.render(doc).data, "application/pdf", "",
                      filename=f"{message('wh_file_shifts', lang)}-{t.id}.pdf")
