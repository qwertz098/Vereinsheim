"""Evaluations of competitions: a member's history with personal bests, a season per club, department or group
(competitions, starts, medals, a ranking of members), the club records per discipline and age class, and the files
(CSV, Excel through `sheets.py`).

Counting rules (decisions 2026-12-21): a start is an entry with the state "started"; a medal is a started entry on
place 1 to 3 (shared places count for each); a team's medal counts once for the team and for each of its members in
the ranking; personal bests are individual (rules.personal_bests); a club record is the best started value of a
member (or a team in a team discipline) per discipline and age class (entries without age class count as "open"); an
equal value later is listed beside it ("equalled"); deleted people stay as "(deleted person)"."""

import hashlib
from collections import defaultdict
from datetime import date
from typing import Literal

from pydantic import Field
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from .. import modules, money, sheets
from .. import settings as club_settings
from ..commands import Context, FileResult, NotFound, command
from ..i18n import message
from ..members import group_current
from ..models import Member, MemberGroup, SportGroup
from ..schemas import In, Out
from . import core, rules
from .admin import TAG, season_bounds
from .models import CompDiscipline, CompEntry, CompEvent, CompTeam, CompTeamMember


def _require(ctx: Context) -> Session:
    modules.require(ctx, "competitions")
    return ctx.session


# --- a member's history ----------------------------------------------------------------------------------------------

class HistoryRow(core.EntryOut):
    event_name: str
    start_date: str
    via_team: bool  # the member started in this team


class Best(Out):
    discipline_id: int
    discipline_name: str
    result: str
    value: int
    start_date: str
    event_name: str
    starts: int


class History(Out):
    member_id: int
    name: str
    starts: int
    medals: list[int]
    items: list[HistoryRow]  # the newest first
    bests: list[Best]  # personal best per discipline


def history(s: Session, member_id: int, lang: str) -> History:
    m = s.get(Member, member_id)
    if m is None:
        raise NotFound()
    teams = set(s.scalars(select(CompTeamMember.team_id).where(CompTeamMember.member_id == member_id)))
    entries = list(s.scalars(select(CompEntry).join(CompEvent).where(or_(
        CompEntry.member_id == member_id, CompEntry.team_id.in_(teams))).order_by(CompEvent.start_date.desc(),
                                                                             CompEntry.id.desc())))
    events = {e.id: e for e in s.scalars(select(CompEvent).where(CompEvent.id.in_({x.event_id for x in entries})))}
    outs = core.entry_outs(s, entries, lang)
    medals = [0, 0, 0]
    starts = 0
    items = []
    for x in outs:
        ev = events[x.event_id]
        if x.state == "started":
            starts += 1
        if x.medal:
            medals[x.medal - 1] += 1
        items.append(HistoryRow(**x.model_dump(), event_name=ev.name, start_date=ev.start_date,
                                via_team=x.team_id is not None))
    bests: dict[int, Best] = {}
    for x in reversed(items):  # oldest first: the first of equal values keeps it
        if x.via_team or x.value is None or x.discipline_id is None or x.state != "started":
            continue
        b = bests.get(x.discipline_id)
        if b is None or rules.is_better(x.value, b.value, x.better):
            bests[x.discipline_id] = Best(discipline_id=x.discipline_id, discipline_name=x.discipline_name,
                                          result=x.result, value=x.value, start_date=x.start_date,
                                          event_name=x.event_name, starts=(b.starts if b else 0) + 1)
        else:
            b.starts += 1
    return History(member_id=m.id, name=core.name_of(m), starts=starts, medals=medals, items=items,
                   bests=sorted(bests.values(), key=lambda b: b.discipline_name.casefold()))


class MemberIn(In):
    member_id: int


@command("competition_member_history", "A member's competitions (also in teams), the newest first, with medals and "
         "personal bests per discipline.", input=MemberIn, output=History, method="GET",
         path="/competitions/members/{member_id}", tag=TAG)
def competition_member_history(ctx: Context, p: MemberIn) -> History:
    return history(_require(ctx), p.member_id, ctx.lang)


# --- a season --------------------------------------------------------------------------------------------------------

class Ranked(Out):
    member_id: int | None
    name: str
    starts: int
    medals: list[int]
    pbs: int


class Evaluation(Out):
    season: int
    season_name: str
    first: str
    last: str
    events: list[core.EventOut]
    competitions: int
    starts: int
    people: int  # different members who started (alone or in a team)
    medals: list[int]
    pbs: int
    ranking: list[Ranked]  # by gold, silver, bronze, then starts


def evaluate(s: Session, first: date, last: date, *, department_id: int | None = None,
             group_ids: list[int] | None = None, member_ids: set[int] | None = None) -> tuple[
                 list[CompEvent], list[Ranked], list[int], int, int, int]:
    """Competitions of the period (of a department or of groups), and per member starts, medals and personal bests.
    With `member_ids` only these members are ranked (a coach's groups today)."""
    query = select(CompEvent).where(CompEvent.start_date >= first.isoformat(), CompEvent.start_date <= last.isoformat())
    if department_id is not None:
        query = query.where(or_(CompEvent.department_id == department_id, CompEvent.group_id.in_(
            select(SportGroup.id).where(SportGroup.department_id == department_id))))
    if group_ids is not None:
        query = query.where(CompEvent.group_id.in_(group_ids))
    events = list(s.scalars(query.order_by(CompEvent.start_date.desc(), CompEvent.id.desc())))
    ids = [e.id for e in events]
    entries = list(s.scalars(select(CompEntry).where(CompEntry.event_id.in_(ids)))) if ids else []
    team_people: dict[int, list[int]] = defaultdict(list)
    tids = {x.team_id for x in entries if x.team_id}
    if tids:
        for tid, mid in s.execute(select(CompTeamMember.team_id, CompTeamMember.member_id).where(
                CompTeamMember.team_id.in_(tids))):
            team_people[tid].append(mid)
    pbs = core.personal_bests(s, {(x.member_id, x.discipline_id) for x in entries
                                  if x.member_id and x.discipline_id}, until=last.isoformat())
    in_period = {x.id for x in entries}
    per: dict[int | None, list[int]] = {}  # member -> starts, gold, silver, bronze, pbs
    forgotten = [0, 0, 0, 0, 0]
    medals = [0, 0, 0]
    starts = 0
    for x in entries:
        if x.state != "started":
            continue
        starts += 1
        medal = rules.medal(x.state, x.place)
        if medal:
            medals[medal - 1] += 1
        starters: list[int | None] = [x.member_id] if x.member_id else \
            list(team_people.get(x.team_id, [])) if x.team_id else [None]
        for who in starters:
            row = per.setdefault(who, [0, 0, 0, 0, 0]) if who is not None else forgotten
            row[0] += 1
            if medal:
                row[medal] += 1
            if x.id in pbs and x.id in in_period and who == x.member_id:
                row[4] += 1
    names = {m.id: core.name_of(m) for m in s.scalars(select(Member).where(Member.id.in_(
        [k for k in per if k is not None])))}
    ranking = [Ranked(member_id=mid, name=names.get(mid, ""), starts=r[0], medals=r[1:4], pbs=r[4])
               for mid, r in per.items() if mid is not None and (member_ids is None or mid in member_ids)]
    ranking.sort(key=lambda r: (-r.medals[0], -r.medals[1], -r.medals[2], -r.starts, r.name.casefold()))
    total_pbs = sum(1 for x in entries if x.id in pbs)
    return events, ranking, medals, starts, len([k for k in per if k is not None]), total_pbs


class EvaluationIn(In):
    season: int | None = Field(default=None, ge=1900, le=2200)
    department_id: int | None = None
    group_id: int | None = None


@command("competition_evaluation", "A season of the club, a department or a group: competitions, starts, members "
         "who started, medals, personal bests and a ranking of members (by medals, then starts).", input=EvaluationIn,
         output=Evaluation, method="GET", path="/competitions/evaluation", tag=TAG)
def competition_evaluation(ctx: Context, p: EvaluationIn) -> Evaluation:
    s = _require(ctx)
    year, first, last, label = season_bounds(s, p.season)
    events, ranking, medals, starts, people, pbs = evaluate(
        s, first, last, department_id=p.department_id, group_ids=[p.group_id] if p.group_id is not None else None)
    return Evaluation(season=year, season_name=label, first=first.isoformat(), last=last.isoformat(),
                      events=core.event_outs(s, events), competitions=len(events), starts=starts, people=people,
                      medals=medals, pbs=pbs, ranking=ranking)


# --- club records ----------------------------------------------------------------------------------------------------

class Holder(Out):
    entry_id: int
    name: str  # "" for a deleted person
    forgotten: bool
    team: bool
    event_name: str
    start_date: str
    first: bool  # set it (the others equalled it later)


class Record(Out):
    discipline_id: int
    discipline_name: str
    unit: str
    measure: str
    age_class: str  # "" open
    category: str
    result: str
    value: int
    holders: list[Holder]


class Records(Out):
    items: list[Record]


def records(s: Session, lang: str, discipline_id: int | None = None) -> list[Record]:
    query = (select(CompEntry, CompEvent, CompDiscipline).join(CompEvent, CompEvent.id == CompEntry.event_id)
             .join(CompDiscipline, CompDiscipline.id == CompEntry.discipline_id)
             .where(CompEntry.state == "started", CompEntry.value.is_not(None), CompDiscipline.measure != "place"))
    if discipline_id is not None:
        query = query.where(CompEntry.discipline_id == discipline_id)
    best: dict[tuple[int, str, str], list[tuple[CompEntry, CompEvent, CompDiscipline]]] = {}
    for entry, event, d in s.execute(query):
        key = (d.id, entry.age_class, entry.category)
        found = best.get(key)
        assert entry.value is not None  # noqa: S101 - filtered above
        if found is None or rules.is_better(entry.value, found[0][0].value or 0, d.better):
            best[key] = [(entry, event, d)]
        elif entry.value == found[0][0].value:
            found.append((entry, event, d))
    members = {m.id: core.name_of(m) for m in s.scalars(select(Member).where(Member.id.in_(
        {e.member_id for rows in best.values() for e, _, _ in rows if e.member_id})))}
    teams = {t.id: t.name for t in s.scalars(select(CompTeam).where(CompTeam.id.in_(
        {e.team_id for rows in best.values() for e, _, _ in rows if e.team_id})))}
    out = []
    for (_, age_class, category), rows in best.items():
        rows.sort(key=lambda r: (r[1].start_date, r[0].id))
        e0, _, d = rows[0]
        out.append(Record(
            discipline_id=d.id, discipline_name=d.name, unit=d.unit, measure=d.measure, age_class=age_class,
            category=category, result=rules.format_value(e0.value, d.measure, d.decimals, lang), value=e0.value or 0,
            holders=[Holder(entry_id=e.id, name=members.get(e.member_id, "") if e.member_id else
                            teams.get(e.team_id, "") if e.team_id else "", forgotten=e.forgotten,
                            team=e.team_id is not None, event_name=ev.name, start_date=ev.start_date, first=i == 0)
                     for i, (e, ev, _) in enumerate(rows)]))
    order = {name.casefold(): i for i, name in enumerate(_class_order(s))}
    out.sort(key=lambda r: (r.discipline_name.casefold(), order.get(r.age_class.casefold(), len(order)),
                            r.age_class.casefold(), r.category.casefold()))
    return out


def _class_order(s: Session) -> list[str]:
    from .settings import load

    return [c.name for c in load(s).age_classes]


class RecordsIn(In):
    discipline_id: int | None = None


@command("competition_records", "The club records: the best result per discipline, age class and category, with "
         "who set it (and who equalled it later).", input=RecordsIn, output=Records, method="GET",
         path="/competitions/records", tag=TAG)
def competition_records(ctx: Context, p: RecordsIn) -> Records:
    return Records(items=records(_require(ctx), ctx.lang, p.discipline_id))


# --- files -----------------------------------------------------------------------------------------------------------

class ExportIn(In):
    what: Literal["results", "records", "ranking"] = "results"
    season: int | None = Field(default=None, ge=1900, le=2200)
    department_id: int | None = None
    group_id: int | None = None
    format: Literal["xlsx", "csv"] = "xlsx"
    encoding: sheets.Encoding = "utf-8"
    delimiter: sheets.Delimiter = ";"


def _label(kind: str, value: str, lang: str) -> str:
    """A shipped kind, level or state in the reader's language; the club's own names as they are."""
    text = message(f"comp_{kind}_{value}", lang)
    return value if text == f"comp_{kind}_{value}" else text


def _deleted(lang: str) -> str:
    return message("comp_deleted_person", lang)


@command("competition_export", "Results of a season, its ranking of members, or the club records as Excel or CSV.",
         input=ExportIn, output=None, method="GET", path="/competitions/export", tag=TAG, write=False, audit=True)
def competition_export(ctx: Context, p: ExportIn) -> FileResult:
    s = _require(ctx)
    lang = ctx.lang
    year, first, last, label = season_bounds(s, p.season)
    t = lambda code: message(code, lang)  # noqa: E731
    rows: list[list[object]] = []
    if p.what == "records":
        head = [t("comp_col_discipline"), t("comp_col_age_class"), t("comp_col_category"), t("comp_col_result"),
                t("comp_col_unit"), t("comp_col_name"), t("comp_col_competition"), t("comp_col_date")]
        for rec in records(s, lang):
            for h in rec.holders:
                rows.append([rec.discipline_name, rec.age_class, rec.category, rec.result, rec.unit,
                             h.name or _deleted(lang), h.event_name, date.fromisoformat(h.start_date)])
        title, name = t("comp_sheet_records"), "club-records"
    elif p.what == "ranking":
        _, ranking, _, _, _, _ = evaluate(s, first, last, department_id=p.department_id,
                                          group_ids=[p.group_id] if p.group_id is not None else None)
        head = [t("comp_col_name"), t("comp_col_starts"), t("comp_col_gold"), t("comp_col_silver"),
                t("comp_col_bronze"),
                t("comp_col_pbs")]
        rows = [[x.name, x.starts, *x.medals, x.pbs] for x in ranking]
        title, name = t("comp_sheet_ranking"), f"ranking-{label.replace('/', '-')}"
    else:
        currency = club_settings.currency(s)
        events, _, _, _, _, _ = evaluate(s, first, last, department_id=p.department_id,
                                         group_ids=[p.group_id] if p.group_id is not None else None)
        head = [t("comp_col_date"), t("comp_col_competition"), t("comp_col_place_of"), t("comp_col_kind"),
                t("comp_col_level"), t("comp_col_name"), t("comp_col_discipline"), t("comp_col_category"),
                t("comp_col_age_class"), t("comp_col_state"), t("comp_col_rank"), t("comp_col_result"),
                t("comp_col_unit"),
                t("comp_col_pb"), f"{t('comp_col_fee')} ({currency})", t("comp_col_note")]
        for ev in sorted(events, key=lambda e: (e.start_date, e.id)):
            for o in core.entry_outs(s, core.sorted_entries(s, ev.id), lang):
                rows.append([date.fromisoformat(ev.start_date), ev.name, ev.place, _label("kind", ev.kind, lang),
                             _label("level", ev.level, lang), o.name or _deleted(lang), o.discipline_name,
                             o.category, o.age_class, _label("state", o.state, lang), o.place, o.result, o.unit,
                             t("comp_yes") if o.pb else "",
                             None if o.fee is None else float(money.to_decimal(o.fee, currency)), o.note])
        title, name = t("comp_sheet_results"), f"results-{label.replace('/', '-')}"
    if p.format == "csv":
        w = sheets.CsvWriter(p.encoding, p.delimiter)
        w.row(head)
        for line in rows:
            w.row(line)
        content, media, ext = w.bytes(), "text/csv; charset=" + p.encoding, "csv"
    else:
        book = sheets.XlsxWriter(lang)
        book.add_sheet(title, head)
        for line in rows:
            book.row(line)
        content, media, ext = book.bytes(), sheets.XLSX_MEDIA, "xlsx"
    return FileResult(content, media, hashlib.sha256(content).hexdigest()[:16], filename=f"{name}.{ext}")


# --- the coach's groups ----------------------------------------------------------------------------------------------

def group_members_today(s: Session, group_ids: list[int], day: str) -> set[int]:
    return set(s.scalars(select(MemberGroup.member_id).where(MemberGroup.group_id.in_(group_ids),
                                                             group_current(day))))
