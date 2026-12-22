"""The archive of former members (Kristian, 2026-12-21: "Mitglieder löschen, auch mit Mitglieder archivieren.
Optional immer archivieren.").

Archiving hides a member who has left (after the leaving day) or withdrawn before the start: from lists, counts,
searches, pickers, families, messages, contact persons and exports (except the export filter "archived"). The data
stays, with documents and fee history; statistics and the federation report of earlier days still count the person,
who was a member then. Unarchiving brings everything back; joining again unarchives too (same record and number).

Deleting: with the setting "always archive" the delete command archives instead; otherwise the board deletes for
good after typing the member's name. Archived members can be deleted for good from the archive view.

Retention: from the end of the calendar year of the last day of membership (or of the withdrawal), or of the last
final fee run that charged the member if that is later (fees are collected after the period: the bookkeeping record
is younger than the leaving day), the setting's years. Default 10: German law asks to keep books and records 10 years
and booking vouchers 8 years since 2025 (§ 147 Abs. 3 AO); member and fee records count as records. No legal advice:
clubs check with their tax adviser. The daily job marks archived members whose period is over; the archive view and
the start page show a notice. Nothing is ever deleted by itself.

Final deletion runs every forget hook: documents and their files (documents.py), the club's contact persons
(structure.py), the message log (messages.py), function addresses of the mail server (mailserver.py), prepared
exports (exports.py), fee runs (feeforget.py: kept as bookkeeping, anonymised once their own retention period is
over), and hooks of modules from other branches (`on_forget`). Tables that point at the member clear
by their foreign keys (consents, sign-ups, links, contacts, departments, groups, earlier memberships, times of rest,
fee details, admission fees; payer of a family, contact persons of departments and groups, recipients of messages).
"""

import logging
from collections.abc import Callable
from datetime import date
from typing import Annotated, Any, Literal

from pydantic import BaseModel, Field, StringConstraints
from sqlalchemy import ColumnElement, func, select, text
from sqlalchemy.orm import Session

from . import amendments, jobs
from . import settings as club_settings
from .commands import CommandError, Context, NotFound, command
from .dates import parse, today
from .db import fold
from .models import Department, Family, FeeItem, FeeRun, Member, MemberDepartment, MemberFee
from .schemas import ById, Empty, In, Ok, Out

log = logging.getLogger("vereinsheim.archive")

KEY = "member_archive"


class ArchiveSettings(BaseModel):
    always_archive: bool = False  # the delete command archives instead
    retention_years: int = 10  # from the end of the year the membership (or its last fee) ended


class ArchiveSettingsIn(In):
    always_archive: bool | None = None
    retention_years: int | None = Field(default=None, ge=1, le=30)


class ArchiveSettingsOut(Out):
    always_archive: bool
    retention_years: int


def load(s: Session) -> ArchiveSettings:
    return club_settings.load(s, KEY, ArchiveSettings)


# --- who can be archived ---------------------------------------------------------------------------------------------

def not_archived() -> ColumnElement[bool]:
    return Member.archived_on.is_(None)


def check_not_archived(m: Member | None) -> None:
    """The one guard of every command that changes a member: an archived record stays as it is (read only) until it
    is taken out of the archive or the person joins again."""
    if m is not None and m.archived_on is not None:
        raise CommandError("member_archived", 409, m.archived_on)


def may_read_archived(ctx: Context) -> bool:
    """An archived record is read by those who look after members or fees (Kristian: the treasurer, "Ja, nur
    lesen"), not by the messages role, who has nothing to send them."""
    return ctx.rights is None or "members" in ctx.rights or "fees" in ctx.rights


def check_may_read(ctx: Context, m: Member | None) -> None:
    if m is not None and m.archived_on is not None and not may_read_archived(ctx):
        raise CommandError("forbidden", 403)


def archivable(m: Member, day: date) -> bool:
    """Former members only: left before `day` (not on the leaving day itself, they are still a member), or withdrawn
    before the membership began (it never took effect)."""
    return m.withdrawn_on is not None or (m.left_on is not None and m.left_on < day.isoformat())


def _family_paid(s: Session, m: Member) -> str | None:
    return s.scalar(select(Family.name).where(Family.payer_member_id == m.id).limit(1))


def archive_member(s: Session, m: Member) -> None:
    if m.archived_on is not None:
        raise CommandError("already_archived", 409, m.archived_on)
    day = today()
    if not archivable(m, day):
        raise CommandError("archive_current", 409)
    if (family := _family_paid(s, m)) is not None:  # the family's fees would go to nobody
        raise CommandError("archive_family_payer", 409, family)
    m.archived_on = day.isoformat()
    amendments.drop_iban(m)  # an earlier IBAN is no longer needed
    for hook in _ARCHIVED:
        hook(s, m.id)
    mark_due(s, [m])


def unarchive_member(m: Member) -> None:
    m.archived_on = None
    m.retention_due_on = None


# --- retention -------------------------------------------------------------------------------------------------------

def _last_charged(s: Session, ids: list[int]) -> dict[int, str]:
    """The day of the last final (or later cancelled) fee run that charged each member: as payer or in a line."""
    if not ids:
        return {}
    found: dict[int, str] = {}
    stamp = func.substr(FeeRun.finalized_at, 1, 10)
    for mid, day in s.execute(select(FeeItem.payer_member_id, func.max(stamp)).join(FeeRun).where(
            FeeRun.finalized_at.is_not(None), FeeItem.payer_member_id.in_(ids)).group_by(FeeItem.payer_member_id)):
        if mid is not None:
            found[mid] = day
    # members in the lines of an item someone else paid (a family); json_each reads the stored JSON
    rows = s.execute(text(
        "SELECT CAST(json_extract(j.value, '$.member_id') AS INTEGER) AS mid, MAX(substr(r.finalized_at, 1, 10)) "
        "FROM fee_item i JOIN fee_run r ON r.id = i.run_id, json_each(i.lines) j "
        "WHERE r.finalized_at IS NOT NULL AND json_extract(j.value, '$.member_id') IN (SELECT value FROM "
        "json_each(:ids)) GROUP BY mid"), {"ids": "[" + ",".join(str(i) for i in ids) + "]"})
    for mid, day in rows:
        if day and (mid not in found or day > found[mid]):
            found[mid] = day
    return found


def retention_until(m: Member, years: int, last_charged: str | None) -> date | None:
    """The last day of the retention period: 31 December of the year the membership ended (or its last fee was
    charged, if later) plus `years`. None for a member who has not ended."""
    end = m.withdrawn_on or m.left_on
    if end is None:
        return None
    if last_charged and last_charged > end:
        end = last_charged
    return date(int(end[:4]) + years, 12, 31)


def mark_due(s: Session, members: list[Member] | None = None) -> int:
    """Mark archived members whose retention period is over (from the day after its last day on), unmark those
    whose period runs again (the setting was raised). Returns how many are marked now."""
    cfg = load(s)
    day = today()
    if members is None:
        members = list(s.scalars(select(Member).where(Member.archived_on.is_not(None))))
    charged = _last_charged(s, [m.id for m in members])
    for m in members:
        until = retention_until(m, cfg.retention_years, charged.get(m.id))
        due = m.archived_on is not None and until is not None and until < day
        if due and m.retention_due_on is None:
            m.retention_due_on = day.isoformat()
        elif not due:
            m.retention_due_on = None
    return s.scalar(select(func.count()).select_from(Member).where(Member.retention_due_on.is_not(None))) or 0


def run_daily(failed: set[str] | None = None) -> int:
    """The daily job's part of the archive (jobs.py): marks archived members past retention (never deletes them),
    anonymises fee runs past their own retention that still hold members deleted for good (feeforget.py), and runs the
    modules' daily hooks (`on_daily`: coach payments …). Each in its own transaction: a failing one is logged, its
    part added to `failed`, and the others still run. Returns how many are marked."""
    from . import feeforget

    failed = set() if failed is None else failed
    due = jobs.step(failed, "archive", "retention marks", mark_due) or 0
    hooks: list[DailyHook] = [feeforget.anonymise_due, *_DAILY]
    for hook in hooks:
        def work(s: Session, hook: DailyHook = hook) -> None:
            hook(s, load(s).retention_years, today())

        module = hook.__module__.split(".")[1]  # app.coachpay.core -> coachpay
        jobs.step(failed, "fees" if hook is feeforget.anonymise_due else module, "daily work", work)
    return due


# What a module anonymises past its own retention (`on_daily`): called with the session, the archive's retention
# years and today (the coach payments: app/coachpay/core.py).
DailyHook = Callable[[Session, int, date], Any]
_DAILY: list[DailyHook] = []


def on_daily(hook: DailyHook) -> DailyHook:
    _DAILY.append(hook)
    return hook


# --- final deletion --------------------------------------------------------------------------------------------------

ForgetHook = Callable[[Session, int], None]
_EXTRA: list[ForgetHook] = []


def on_forget(hook: ForgetHook) -> ForgetHook:
    """Register what a module from another branch must forget of a deleted member (the website's photo tags become
    "unknown person"); called before the member's row goes."""
    _EXTRA.append(hook)
    return hook


_ARCHIVED: list[ForgetHook] = []


def on_archive(hook: ForgetHook) -> ForgetHook:
    """Register what a module must close when a member is archived (the coach's link stops and the website's choice
    of departments goes: app/coachlinks.py); unarchiving does not bring it back."""
    _ARCHIVED.append(hook)
    return hook


# What a module must see settled before a member goes for good (`on_deletable`): raises CommandError to refuse;
# called by check_deletable after the fee checks, before any forget hook changes anything.
_DELETABLE: list[ForgetHook] = []


def on_deletable(hook: ForgetHook) -> ForgetHook:
    _DELETABLE.append(hook)
    return hook


def hooks() -> list[ForgetHook]:
    from . import documents, exports, feeforget, mailserver, messages, structure

    return [documents.forget_member, structure.forget_contact, messages.forget_member, mailserver.forget_member,
            exports.forget_member, feeforget.forget_member, *_EXTRA]


def check_deletable(s: Session, m: Member) -> None:
    """What must be settled before a member goes for good: they pay for a family; a draft fee run holds them; claims
    they pay are not settled (owed, a debit not yet confirmed, a credit) or a further claim waits for a run; for a
    former member, a fee period of their membership that has no final run yet (the fees are not collected)."""
    from . import modules
    from .feeruns import fee_settings
    from .fees import next_period, period_of

    if (family := _family_paid(s, m)) is not None:
        raise CommandError("delete_family_payer", 409, family)
    in_lines = text("EXISTS (SELECT 1 FROM json_each(fee_item.lines) j "
                    "WHERE json_extract(j.value, '$.member_id') = :mid)").bindparams(mid=m.id)
    draft = s.scalar(select(FeeRun.id).join(FeeItem).where(
        FeeRun.status == "draft", (FeeItem.payer_member_id == m.id) | in_lines).limit(1))
    if draft is not None:
        raise CommandError("delete_in_draft", 409, draft)
    from .payments import core as payments
    from .payments.models import FeeClaim

    mine = payments.claims(s, payer_ids=[m.id])
    unsettled = [c for c in mine if c.state in (*payments.OWED, "credit")]
    pending = s.scalar(select(func.count()).select_from(FeeClaim).where(FeeClaim.member_id == m.id,
                                                                         FeeClaim.run_id.is_(None)))
    if unsettled or pending:
        raise CommandError("delete_open_items", 409, len(unsettled) + (pending or 0))
    days = payments.payment_settings(s).assume_paid_days
    waiting = [d for c in mine if c.state == "expected" and (d := payments.assumed_day(c.run, days)) is not None]
    if waiting:  # a debit not confirmed yet may still come back (decisions 2026-12-21: names the day)
        raise CommandError("delete_debit_unconfirmed", 409, max(waiting).isoformat())
    for check in _DELETABLE:  # the modules' own guards (a draft of the coach payments), before any hook runs
        check(s, m.id)
    if not archivable(m, today()) and m.archived_on is None:
        return  # a current member deleted by the board: entered by mistake
    fee_row = s.get(MemberFee, m.id)
    if not modules.enabled(s).get("fees") or (fee_row is not None and fee_row.exempt):
        return
    finals = set(s.execute(select(FeeRun.period_start, FeeRun.period_end).where(
        FeeRun.status == "final", FeeRun.kind == "main")).all())
    if not finals:
        return  # the club does not collect fees with Vereinsheim (yet)
    first = min(start for start, _ in finals)
    cfg = fee_settings(s)
    spans = [(e.joined_on, e.left_on) for e in m.earlier]
    if m.withdrawn_on is None:
        spans.append((m.joined_on, m.left_on or today().isoformat()))
    for joined, left in spans:
        start = max(joined, first)
        if start > left:
            continue
        period = period_of(date.fromisoformat(start), cfg.period_months, cfg.year_start_month)
        while period.start.isoformat() <= left:
            if (period.start.isoformat(), period.end.isoformat()) not in finals:
                raise CommandError("delete_fees_open", 409, period.start.isoformat(), period.end.isoformat())
            period = next_period(period, cfg.period_months, cfg.year_start_month)


def delete_for_good(s: Session, m: Member) -> None:
    check_deletable(s, m)
    for hook in hooks():
        hook(s, m.id)
    s.delete(m)


def name_matches(m: Member, typed: str) -> bool:
    """The typed confirmation: the member's first and last name (case, accents and spaces do not count)."""
    want = " ".join(fold(f"{m.first_name} {m.last_name}").split())
    return bool(typed) and " ".join(fold(typed).split()) == want


def may_delete(ctx: Context) -> bool:
    return ctx.rights is None or "members.delete" in ctx.rights


# --- commands --------------------------------------------------------------------------------------------------------

def _load(s: Session, member_id: int) -> Member:
    m = s.get(Member, member_id)
    if m is None:
        raise NotFound()
    return m


class ArchivedOut(Out):
    id: int
    archived_on: date


@command("member_archive", "Archive a former member (left before today, or withdrawn before the start): hidden from "
         "lists, searches, pickers, messages and exports; the data stays and counts in statistics of earlier days. "
         "Current members are refused.", input=ById, output=ArchivedOut, method="POST",
         path="/members/{id}/archive", tag="members")
def member_archive(ctx: Context, p: ById) -> ArchivedOut:
    m = _load(ctx.session, p.id)
    archive_member(ctx.session, m)
    return ArchivedOut(id=m.id, archived_on=date.fromisoformat(m.archived_on or ""))


@command("member_unarchive", "Bring an archived member back into the lists (still a former member; joining again "
         "is member_rejoin).", input=ById, output=Ok, method="POST", path="/members/{id}/unarchive", tag="members")
def member_unarchive(ctx: Context, p: ById) -> Ok:
    m = _load(ctx.session, p.id)
    if m.archived_on is None:
        raise CommandError("not_archived", 409)
    unarchive_member(m)
    return Ok()


class Confirmed(In):
    id: int
    confirm: Annotated[str, StringConstraints(max_length=420)] = Field(
        default="", description="The member's first and last name, typed again.")


@command("member_purge", "Delete an archived member for good, with documents, files, consents and contacts; the "
         "message log and the website forget them. Board only; `confirm` is the member's name. Allowed before the "
         "retention period is over too (the archive view warns).", input=Confirmed, output=Ok, method="POST",
         path="/members/{id}/purge", tag="members", right="members.delete")
def member_purge(ctx: Context, p: Confirmed) -> Ok:
    s = ctx.session
    m = _load(s, p.id)
    if m.archived_on is None:
        raise CommandError("not_archived", 409)
    if not name_matches(m, p.confirm):
        raise CommandError("delete_confirm", 400)
    delete_for_good(s, m)
    return Ok()


class ArchiveQuery(In):
    q: Annotated[str, StringConstraints(max_length=100)] = ""
    kind: Literal["all", "left", "withdrawn"] = "all"
    due: bool = False  # only those whose retention period is over
    left_from: date | None = None  # last day of membership (or withdrawal) between
    left_to: date | None = None
    sort: Literal["name", "left_on", "archived_on", "member_no"] = "name"
    limit: int = Field(default=100, ge=1, le=1000)
    offset: int = Field(default=0, ge=0)


class ArchiveRow(Out):
    id: int
    member_no: str | None
    first_name: str
    last_name: str
    birth_date: date | None
    city: str
    joined_on: date
    left_on: date | None
    withdrawn_on: date | None
    archived_on: date
    retention_until: date | None
    due: bool  # the retention period is over (marked by the daily job)
    departments: list[str]  # those of the last membership
    mailbox: str  # the member's mailbox on the club's mail server ("" without one): it stays until deleted there


class ArchivePage(Out):
    total: int
    due: int  # archived members whose retention period is over (all, not only this page)
    retention_years: int
    items: list[ArchiveRow]


def _ended() -> ColumnElement[str]:
    return func.coalesce(Member.withdrawn_on, Member.left_on)


@command("member_archive_list", "The archive: archived members with search and filters, the end of their retention "
         "period and whether it is over.", input=ArchiveQuery, output=ArchivePage, method="GET",
         path="/members/archive", tag="members", right="members")
def member_archive_list(ctx: Context, p: ArchiveQuery) -> ArchivePage:
    from .members import search_condition

    s = ctx.session
    cfg = load(s)
    query = select(Member).where(Member.archived_on.is_not(None))
    condition = search_condition(p.q)
    if condition is not None:
        query = query.where(condition)
    if p.kind == "left":
        query = query.where(Member.withdrawn_on.is_(None))
    elif p.kind == "withdrawn":
        query = query.where(Member.withdrawn_on.is_not(None))
    if p.due:
        query = query.where(Member.retention_due_on.is_not(None))
    if p.left_from:
        query = query.where(_ended() >= p.left_from.isoformat())
    if p.left_to:
        query = query.where(_ended() <= p.left_to.isoformat())
    total = s.scalar(select(func.count()).select_from(query.subquery())) or 0
    order: tuple[Any, ...] = {"name": (Member.last_name.collate("vh_fold"), Member.first_name.collate("vh_fold")),
             "left_on": (_ended().desc(),), "archived_on": (Member.archived_on.desc(),),
             "member_no": (func.length(Member.member_no), Member.member_no)}[p.sort]
    members = list(s.scalars(query.order_by(*order, Member.id).limit(p.limit).offset(p.offset)))
    charged = _last_charged(s, [m.id for m in members])
    deps: dict[int, list[str]] = {}
    joined = {m.id: m.joined_on for m in members}
    for mid, name, since in s.execute(  # one query for the page: departments of each last membership
            select(MemberDepartment.member_id, Department.name, MemberDepartment.joined_on).join(Department)
            .where(MemberDepartment.member_id.in_(list(joined)))
            .order_by(Department.sort, Department.name.collate("vh_fold"))):
        if since >= joined[mid] and name not in deps.setdefault(mid, []):
            deps[mid].append(name)
    from . import mailserver

    mail = mailserver.load_data(s)
    domain = mailserver.domain_of(mailserver.load_config(s))[0] if mail.mailboxes else ""
    boxes = {b.member_id: f"{b.local}@{domain}" for b in mail.mailboxes}
    due = s.scalar(select(func.count()).select_from(Member).where(Member.retention_due_on.is_not(None))) or 0
    return ArchivePage(total=total, due=due, retention_years=cfg.retention_years, items=[ArchiveRow(
        id=m.id, member_no=m.member_no, first_name=m.first_name, last_name=m.last_name,
        birth_date=parse(m.birth_date), city=m.city, joined_on=date.fromisoformat(m.joined_on),
        left_on=parse(m.left_on), withdrawn_on=parse(m.withdrawn_on),
        archived_on=date.fromisoformat(m.archived_on or ""),
        retention_until=retention_until(m, cfg.retention_years, charged.get(m.id)),
        due=m.retention_due_on is not None, departments=deps.get(m.id, []), mailbox=boxes.get(m.id, ""))
        for m in members])


class DueOut(Out):
    due: int  # archived members whose retention period is over
    # for the board: parts of the nightly job that failed at the last run (a module's key, or "archive") -> since when
    failed_jobs: dict[str, date]


@command("member_archive_due", "The notices on the start page: how many archived members can be deleted for good "
         "(their retention period is over), and for the board which parts of the nightly job failed.",
         input=Empty, output=DueOut, method="GET", path="/members/archive/due",
         tag="members", right="members")
def member_archive_due(ctx: Context, _: Empty) -> DueOut:
    board = ctx.rights is None or "club" in ctx.rights
    return DueOut(due=ctx.session.scalar(select(func.count()).select_from(Member).where(
        Member.retention_due_on.is_not(None))) or 0, failed_jobs=jobs.failures(ctx.session) if board else {})


@command("archive_settings", "The archive settings: always archive instead of deleting, retention years.",
         input=Empty, output=ArchiveSettingsOut, method="GET", path="/members/archive/settings", tag="members")
def archive_settings(ctx: Context, _: Empty) -> ArchiveSettingsOut:
    return ArchiveSettingsOut(**load(ctx.session).model_dump())


@command("archive_settings_update", "Change the archive settings (board). Changing the retention years marks or "
         "unmarks archived members at once.", input=ArchiveSettingsIn, output=ArchiveSettingsOut, method="PATCH",
         path="/members/archive/settings", tag="members", right="club")
def archive_settings_update(ctx: Context, p: ArchiveSettingsIn) -> ArchiveSettingsOut:
    s = ctx.session
    cfg = load(s).model_copy(update=p.model_dump(exclude_none=True))
    club_settings.store(s, KEY, cfg)
    mark_due(s)
    return ArchiveSettingsOut(**cfg.model_dump())
