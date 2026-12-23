"""The year of the work hours: balances per account, closing it (the board's alone, right "workhours.charge": further
claims for missing hours, charged by the payers' next fee run), opening it again while no run has charged them,
statements as PDF, the year as Excel or CSV, the shift list of a task for printing."""

import hashlib
import json
from datetime import date
from typing import Annotated, Literal

from pydantic import StringConstraints
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .. import letterhead, modules, money, owntexts, pdfs, sheets
from .. import settings as club_settings
from ..commands import CommandError, Context, FileResult, NotFound, command
from ..dates import local, shown, today
from ..db import fold
from ..i18n import message
from ..models import Family, Member, utcnow
from ..schemas import ById, In, Ok, Out
from . import core, rules
from .admin import TAG, Year, YearIn, _names, bookings_out, tasks_out
from .models import WhBooking, WhCharge, WhChargePerson, WhClose, WhTask

CHARGE = "workhours.charge"


class PersonLine(Out):
    member_id: int | None  # a closed year: None once the person is deleted
    name: str
    owed: int
    why: str  # set | none | paused | paused_part | fee_exempt | age | category | prorated | full
    months: int
    done: int
    no_birth_date: bool  # the age rule took them as within the range


class AccountOut(Out):
    key: str  # f<family id> | m<member id> | c<charge id> (a closed year)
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
    minor_units: int  # digits of the currency
    closed: bool
    closed_on: str | None  # the club's day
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


def _titles(s: Session, accounts: list[rules.Account]) -> dict[str, str]:
    """The name of each account by its key: the family's, or the one member's."""
    families = {f.id: f.name for f in s.scalars(select(Family).where(Family.id.in_(
        [a.family_id for a in accounts if a.family_id is not None])))}
    return {a.key: families.get(a.family_id, "") if a.family_id is not None else a.lines[0].person.name
            for a in accounts}


def balances(s: Session, year: int, lang: str) -> Balances:
    """The year's accounts. Archived former members are in a closed year only (as in every list), and without their
    name: it shows again when they are taken out of the archive."""
    cfg = core.load(s)
    done_close = core.closed(s, year)
    proposed = s.scalar(select(func.sum(WhBooking.minutes)).where(WhBooking.year == year,
                                                                  WhBooking.state == "proposed")) or 0
    if done_close is not None:
        charges = list(s.scalars(select(WhCharge).where(WhCharge.year == year).order_by(WhCharge.name)))
        from ..payments.models import FeeClaim

        claims = {c.id: c for c in s.scalars(select(FeeClaim).where(FeeClaim.id.in_(
            [c.claim_id for c in charges if c.claim_id])))}
        people = list(s.scalars(select(WhChargePerson).join(WhCharge).where(WhCharge.year == year)
                                .order_by(WhChargePerson.id)))
        names = _names(s, {c.member_id or 0 for c in charges} | {x.member_id or 0 for x in people}, archived=False)
        former = message("wh_former", lang)

        def hidden(member_id: int | None) -> bool:
            return member_id is not None and member_id not in names

        def title(c: WhCharge) -> str:
            """A family's name stays as long as one of its people is no archived former member."""
            ids = {x.member_id for x in people if x.charge_id == c.id} or {c.member_id}
            return former if any(hidden(i) for i in ids) and not ids & names.keys() else c.name

        lines: dict[int, list[PersonLine]] = {}
        for x in people:
            lines.setdefault(x.charge_id, []).append(PersonLine(
                member_id=x.member_id, name=former if hidden(x.member_id) else x.name, owed=x.owed, why=x.why,
                months=x.months, done=x.done, no_birth_date=x.no_birth_date))
        accounts = [AccountOut(key=f"c{c.id}", family_id=c.family_id, name=title(c), payer_id=c.member_id,
                               payer_name=former if hidden(c.member_id) else names.get(c.member_id or 0, ""),
                               owed=c.owed,
                               done=c.done, missing=c.missing, amount=c.amount, capped=c.capped,
                               people=lines.get(c.id, []),
                               charged=c.claim_id is not None,
                               claim_run_id=claims[c.claim_id].run_id if c.claim_id in claims else None)
                    for c in charges]
        return Balances(year=year, rate=done_close.rate, currency=done_close.currency,
                        minor_units=money.minor_units(done_close.currency), closed=True,
                        closed_on=local(done_close.closed_at).date().isoformat(), closed_by=done_close.closed_by,
                        owed=sum(a.owed for a in accounts), done=sum(a.done for a in accounts),
                        missing=sum(a.missing for a in accounts), total=done_close.total, proposed=proposed,
                        check="", accounts=accounts)
    found = core.accounts(s, year)
    names = _names(s, {a.payer_id or 0 for a in found})
    titles = _titles(s, found)
    out = [AccountOut(key=a.key, family_id=a.family_id, name=titles[a.key], payer_id=a.payer_id,
                      payer_name=names.get(a.payer_id or 0, ""), owed=a.owed, done=a.done, missing=a.missing,
                      amount=a.amount, capped=a.capped, charged=False, claim_run_id=None,
                      people=[PersonLine(member_id=x.person.id, name=x.person.name, owed=x.owed.minutes,
                                         why=x.owed.why, months=x.owed.months, done=x.done,
                                         no_birth_date=x.person.birth_date is None) for x in a.lines])
           for a in found]
    out.sort(key=lambda x: fold(x.name))
    currency = club_settings.currency(s)
    return Balances(year=year, rate=cfg.rate, currency=currency, minor_units=money.minor_units(currency), closed=False,
                    closed_on=None, closed_by="", owed=sum(a.owed for a in found), done=sum(a.done for a in found),
                    missing=sum(a.missing for a in found), total=sum(a.amount for a in found), proposed=proposed,
                    check=_check(year, cfg.rate, found), accounts=out)


@command("workhours_balances", "The year's accounts: what each member or family owes, did and misses, and what the "
         "missing hours cost; for a closed year what was charged.", input=YearIn, output=Balances, method="GET",
         path="/workhours/balances", tag=TAG)
def workhours_balances(ctx: Context, p: YearIn) -> Balances:
    core.require(ctx)
    return balances(ctx.session, p.year, ctx.lang)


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
    ctx.audit_target = str(p.year)
    cfg = core.load(s)
    found = core.accounts(s, p.year)
    if _check(p.year, cfg.rate, found) != p.check:
        raise CommandError("wh_balances_changed", 409)
    from ..payments.models import FeeClaim

    titles = _titles(s, found)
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
        charge = WhCharge(year=p.year, member_id=a.payer_id, family_id=a.family_id, name=titles[a.key], owed=a.owed,
                          done=a.done, missing=a.missing, amount=a.amount if claim_id else 0, capped=a.capped,
                          claim_id=claim_id)
        s.add(charge)
        s.flush()
        s.add_all(WhChargePerson(charge_id=charge.id, member_id=x.person.id, name=x.person.name,
                                 owed=x.owed.minutes, why=x.owed.why, months=x.owed.months, done=x.done,
                                 no_birth_date=x.person.birth_date is None) for x in a.lines)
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
    ctx.audit_target = str(p.year)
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


def statement(s: Session, b: Balances, account: AccountOut, lang: str, head: pdfs.Letterhead,
              own: owntexts.Texts) -> pdfs.Document:
    """One account's statement: per person what they owe and why, the hours done (each booking), what is missing and
    what it costs; a closed year as it was closed, in the currency of then."""
    year = b.year
    rows: list[pdfs.Row] = [(message("wh_pdf_name", lang), account.name or message("wh_deleted", lang)),
                            (message("wh_pdf_year", lang), str(year)),
                            (message("wh_pdf_owed", lang), f"{core.hours(account.owed)} h"),
                            (message("wh_pdf_done", lang), f"{core.hours(account.done)} h"),
                            (message("wh_pdf_missing", lang), f"{core.hours(account.missing)} h")]
    if account.missing:
        rows.append((message("wh_pdf_amount", lang),
                     message("wh_pdf_amount_of", lang, money.format_amount(account.amount, b.currency, lang),
                             money.format_amount(b.rate, b.currency, lang))))
    if account.capped:
        rows.append(("", message("wh_pdf_capped", lang)))
    sections = [pdfs.Section(message("wh_pdf_head", lang), rows)]
    if account.people:
        people: list[pdfs.Row] = [
                 (p.name or message("wh_deleted", lang), f"{core.hours(p.owed)} h · {_why(p.why, lang)}")
                  for p in account.people]
        sections.append(pdfs.Section(message("wh_pdf_people", lang), people))
    ids = [p.member_id for p in account.people if p.member_id is not None]
    rows_b = list(s.scalars(select(WhBooking).where(WhBooking.year == year, WhBooking.state == "booked",
                                                    WhBooking.member_id.in_(ids)).order_by(WhBooking.day)))
    table = pdfs.Table(_columns(), [message(f"wh_pdf_col_{c}", lang) for c in ("day", "who", "what", "time")])
    whose = {p.member_id: p.name for p in account.people}
    for bk in bookings_out(s, rows_b):
        what = " · ".join(x for x in (bk.task_name, bk.note) if x) or "–"
        table.rows.append(pdfs.TableRow([shown(bk.day, lang), whose[bk.member_id], what, core.hours(bk.minutes)]))
    # a closed year: hours of people deleted since are gone, their sum was kept
    table.rows += [pdfs.TableRow(["", message("wh_deleted", lang), "–", core.hours(p.done)])
                   for p in account.people if p.member_id is None and p.done]
    table.rows.append(pdfs.TableRow(["", message("wh_pdf_total", lang), "", core.hours(account.done)], bold=True))
    sections.append(pdfs.Section(message("wh_pdf_bookings", lang), table=table))
    doc = letterhead.document(None, lang, message("wh_pdf_title", lang, year), head_=head, own=own,
                              transliteration_note=message("doc_transliterated", lang))
    doc.sections = sections
    letterhead.add_to_footer(doc, message("wh_pdf_footer", lang))
    return doc


class StatementIn(In):
    year: Year
    account: Annotated[str, StringConstraints(pattern=r"^[fmc][0-9]{1,18}$")] | None = None  # its key in the balances
    member_id: int | None = None  # the account this member belongs to or pays; neither: every account


@command("workhours_statement", "Statements of a year as PDF: one account (its key in workhours_balances, or a member "
         "who belongs to it or pays it), or every account one per page. Written to the audit log.",
         input=StatementIn, output=None, method="GET", path="/workhours/statement", tag=TAG, audit=True, write=True)
def workhours_statement(ctx: Context, p: StatementIn) -> FileResult:
    core.require(ctx)
    s = ctx.session
    b = balances(s, p.year, ctx.lang)
    accounts = b.accounts
    one = p.account or p.member_id
    ctx.audit_target = f"{p.year}/{one}" if one is not None else str(p.year)
    if p.account is not None:
        accounts = [a for a in accounts if a.key == p.account]
    if p.member_id is not None:
        accounts = [a for a in accounts if p.member_id in {a.payer_id, *(x.member_id for x in a.people)}]
    if one is not None and not accounts:
        raise NotFound()
    if not accounts:
        raise CommandError("wh_nothing_owed", 409, p.year)
    head, own = letterhead.head(s), owntexts.load(s)  # read once for every statement
    data = pdfs.render_all([statement(s, b, a, ctx.lang, head, own) for a in accounts]).data
    return FileResult(data, "application/pdf", "", filename=f"{message('wh_file_statement', ctx.lang)}-{p.year}.pdf")


def _decimal(minutes: int) -> float:
    """Hours as a number a spreadsheet adds up (1.5 for 1:30); not rounded, so its sums are the app's."""
    return minutes / 60


class ExportIn(In):
    year: Year
    format: Literal["xlsx", "csv"] = "xlsx"


@command("workhours_export", "The year as Excel (accounts and hours, as numbers) or CSV (accounts); texts a "
         "spreadsheet would run as a formula are made harmless. Written to the audit log.",
         input=ExportIn, output=None, method="GET", path="/workhours/export", tag=TAG, audit=True, write=True)
def workhours_export(ctx: Context, p: ExportIn) -> FileResult:
    core.require(ctx)
    s = ctx.session
    lang = ctx.lang
    ctx.audit_target = str(p.year)
    b = balances(s, p.year, ctx.lang)
    head = [message(f"wh_col_{c}", lang) for c in ("name", "payer", "owed", "done", "missing", "amount")]
    stem = f"{message('wh_file_year', lang)}-{p.year}"
    if p.format == "csv":
        w = sheets.CsvWriter()
        w.row(head)
        for a in b.accounts:
            w.row([a.name, a.payer_name, core.hours(a.owed), core.hours(a.done), core.hours(a.missing),
                   money.format_amount(a.amount, b.currency, lang)])
        return FileResult(w.bytes(), "text/csv; charset=utf-8", "", filename=f"{stem}.csv")
    x = sheets.XlsxWriter(lang)
    x.add_sheet(message("wh_sheet_accounts", lang), [*head[:-1], f"{head[-1]} ({b.currency})"])
    for a in b.accounts:
        x.row([a.name, a.payer_name, _decimal(a.owed), _decimal(a.done), _decimal(a.missing),
               float(money.to_decimal(a.amount, b.currency))])
    x.add_sheet(message("wh_sheet_hours", lang),
                [message(f"wh_col_{c}", lang) for c in ("day", "name", "task", "note", "time", "state")])
    q = select(WhBooking).join(Member, Member.id == WhBooking.member_id).where(
        WhBooking.year == p.year, Member.archived_on.is_(None)).order_by(WhBooking.day, WhBooking.id)
    for bk in bookings_out(s, list(s.scalars(q))):
        x.row([date.fromisoformat(bk.day), bk.name, bk.task_name, bk.note, _decimal(bk.minutes),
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
    doc = letterhead.document(s, lang, message("wh_pdf_shifts", lang, task.name),
                              transliteration_note=message("doc_transliterated", lang))
    doc.sections = sections
    letterhead.add_to_footer(doc, message("wh_pdf_footer", lang))
    return FileResult(pdfs.render(doc).data, "application/pdf", "",
                      filename=f"{message('wh_file_shifts', lang)}-{t.id}.pdf")
