"""Statistics of the membership (module "exports"): counts on a chosen day by department, group, fee category,
gender and age band; joins and leaves per year; age distribution; length of membership; the federation report
(members by age band and gender per department, as of 1 January, like the Bestandserhebung of the
Landessportbund). Plan, "Exporte und Statistik".

Everything is counted in SQL (GROUP BY over the membership periods), never member by member in Python, so a club with
thousands of members gets its page at once on a small server.

Counting rules:
- A member on a day: one of their membership periods covers it (the current one on `member`, earlier ones in
  `member_period`); withdrawn memberships (cancelled before they began) never count. So counts on an earlier day are
  right for people who left and joined again.
- A membership that rests is one: those members count everywhere, and apart as `paused`. The federation report leaves
  them out only with the setting `report_paused` off.
- Departments and groups by their own dates (member_department, member_group since/until).
- Years of membership with all periods together (Kristian, 2026-12-21: "Alle Zeiten zusammen"), and apart the years of
  the current period.
- Age on the day (`day`) or as "year of the day minus year of birth" (`year`, the federations' way: everyone born in
  2020 counts as 7 in the report of 2027). Fee categories as in the fee run: set by hand, else by age on the day.
- Joins and leaves per year: a period counts as a join in the year it began and as a leave in the year of its last
  day, up to the chosen day.
"""

import hashlib
import json
from datetime import date
from typing import Annotated, Any, Literal

from pydantic import AfterValidator, BaseModel, Field
from sqlalchemy import ColumnElement, Integer, Subquery, and_, case, cast, func, literal, or_, select, union_all
from sqlalchemy.orm import Session

from . import modules
from . import settings as club_settings
from .commands import Context, FileResult, command
from .dates import today
from .i18n import message
from .members import Day, department_current, group_current, member_paused
from .models import (
    Department,
    FeeCategory,
    Member,
    MemberDepartment,
    MemberFee,
    MemberGroup,
    MemberPeriod,
    SportGroup,
)
from .schemas import Empty, In, Out
from .sheets import XLSX_MEDIA, CsvWriter, Delimiter, Encoding, XlsxWriter

MODULE = "exports"
GENDERS = ("f", "m", "d", "")
DSB_BANDS = [0, 7, 15, 19, 27, 41, 61]  # the age groups of the DOSB/LSB Bestandserhebung: up to 6, 7–14, … 61+
DURATION_BANDS = [0, 1, 5, 10, 25, 40, 50]  # years of membership, by the usual jubilees
DISTRIBUTION_STEP = 5  # age distribution in steps of five years, the last from 85 on
DISTRIBUTION_TOP = 85


def _bands(value: list[int]) -> list[int]:
    if not value or value[0] != 0:
        raise ValueError("age bands start at 0")
    if any(b <= a for a, b in zip(value, value[1:], strict=False)) or value[-1] > 120:
        raise ValueError("age bands go up, at most 120")
    return value


Bands = Annotated[list[int], Field(min_length=1, max_length=20), AfterValidator(_bands)]
AgeBasis = Literal["day", "year"]


class StatsSettings(BaseModel):
    """Stored setting "statistics": the age bands of the statistics page and of the federation report (lower bounds,
    starting at 0) and how the report counts age."""

    age_bands: Bands = DSB_BANDS
    report_bands: Bands = DSB_BANDS
    report_age_basis: AgeBasis = "year"
    report_paused: bool = True  # members whose membership rests are reported too


def load_settings(s: Session) -> StatsSettings:
    return club_settings.load(s, "statistics", StatsSettings)


# --- SQL building blocks (also used by the exports' filters) ----------------------------------------------------------


def age_expr(day: date, basis: AgeBasis = "day") -> ColumnElement[Any]:
    """A member's age on `day` in SQL; NULL without a birthday. Birthdays are ISO dates, so the parts are cut out."""
    by_year = literal(day.year) - cast(func.substr(Member.birth_date, 1, 4), Integer)
    if basis == "year":
        return by_year
    not_yet = case((func.substr(Member.birth_date, 6, 5) > f"{day.month:02d}-{day.day:02d}", 1), else_=0)
    return by_year - not_yet


def band_expr(value: ColumnElement[Any], bands: list[int]) -> ColumnElement[Any]:
    """The index of the band a value falls in (bands are lower bounds); NULL for NULL."""
    whens = [(value >= low, i) for i, low in reversed(list(enumerate(bands))) if i > 0]
    return case((value.is_(None), None), *whens, else_=0)


def band_labels(bands: list[int], last_open: bool = True) -> list[str]:
    out = []
    for i, low in enumerate(bands):
        if i + 1 < len(bands):
            high = bands[i + 1] - 1
            out.append(str(low) if high == low else f"{low}–{high}")
        else:
            out.append(f"{low}+" if last_open else str(low))
    return out


def category_expr(s: Session, day: date) -> ColumnElement[Any]:
    """The fee category of a member on `day`, as the fee run takes it (fees.category_of): the one set by hand, else
    the first category (by sort) whose age range holds the age on the day; NULL is the standard rate."""
    age = age_expr(day)
    whens = []
    for c in s.scalars(select(FeeCategory).order_by(FeeCategory.sort, FeeCategory.id)):
        if c.age_from is None and c.age_to is None:
            continue
        parts = []
        if c.age_from is not None:
            parts.append(age >= c.age_from)
        if c.age_to is not None:
            parts.append(age <= c.age_to)
        whens.append((and_(*parts), c.id))
    by_age = case(*whens, else_=None) if whens else literal(None)
    by_hand = select(MemberFee.category_id).where(MemberFee.member_id == Member.id).scalar_subquery()
    return func.coalesce(by_hand, by_age)


def periods() -> Subquery:
    """Every membership period (member_id, joined_on, left_on): the current one of each member (unless withdrawn) and
    the earlier ones."""
    current = select(
        Member.id.label("member_id"), Member.joined_on.label("joined_on"), Member.left_on.label("left_on")
    ).where(Member.withdrawn_on.is_(None))
    earlier = select(MemberPeriod.member_id, MemberPeriod.joined_on, MemberPeriod.left_on)
    return union_all(current, earlier).subquery("period")


def on_day(day: date) -> Subquery:
    """The members on `day` (member_id) with the start of the period that covers it."""
    p = periods()
    d = day.isoformat()
    return (
        select(p.c.member_id, p.c.joined_on)
        .where(p.c.joined_on <= d, or_(p.c.left_on.is_(None), p.c.left_on >= d))
        .subquery("on_day")
    )


def all_years(day: date) -> Subquery:
    """Per member, the years of membership up to `day` with all periods together (member_id, exact, years): the days
    of every period up to the day, inclusive, in years of 365.2425 days; `years` is the whole part."""
    p = periods()
    d = day.isoformat()
    end = func.min(func.coalesce(p.c.left_on, d), d)
    days = func.sum(func.julianday(end) - func.julianday(p.c.joined_on) + 1)
    exact = days / 365.2425
    return (
        select(p.c.member_id, exact.label("exact"), cast(exact, Integer).label("years"))
        .where(p.c.joined_on <= d)
        .group_by(p.c.member_id)
        .subquery("all_years")
    )


# --- outputs ----------------------------------------------------------------------------------------------------------


class Count(Out):
    key: str
    label: str
    count: int


class YearRow(Out):
    year: int
    joined: int
    left: int
    on_january_1: int  # members on 1 January of the year


class StatsOut(Out):
    as_of: date
    total: int
    paused: int  # of them, whose membership rests on the day
    by_gender: list[Count]
    by_department: list[Count]  # a member in two departments counts in both; "none": without department
    by_group: list[Count]  # members on the day who were in the group that day
    by_category: list[Count]  # empty when the club has no fee categories
    by_age_band: list[Count]
    age_distribution: list[Count]
    by_duration: list[Count]  # years of membership, all periods together (Kristian: "Alle Zeiten zusammen")
    by_duration_current: list[Count]  # years of the current membership period alone
    average_age: float | None
    average_years: float | None  # average years of membership, all periods together
    average_years_current: float | None  # average length of the current membership period, in years
    years: list[YearRow]  # oldest first


class StatsQuery(In):
    as_of: Day | None = None  # default today
    years: int = Field(default=10, ge=1, le=50)  # how many years of joins and leaves


def _gender_label(key: str, lang: str) -> str:
    return message(f"gender_{key or 'unknown'}", lang)


def _counts(
    rows: list[tuple[Any, int]], labels: dict[Any, str], none_label: str, none_key: str = "none"
) -> list[Count]:
    got = dict(rows)
    out = [Count(key=str(k), label=label, count=int(got.get(k, 0))) for k, label in labels.items()]
    if got.get(None):
        out.append(Count(key=none_key, label=none_label, count=int(got[None])))
    return out


def compute(s: Session, as_of: date, years: int, lang: str) -> StatsOut:
    cfg = load_settings(s)
    on = on_day(as_of)
    base = select(on.c.member_id).subquery()
    total = s.scalar(select(func.count()).select_from(base)) or 0
    paused = s.scalar(select(func.count()).select_from(on).join(Member, Member.id == on.c.member_id)
                      .where(member_paused(as_of.isoformat()))) or 0

    def grouped(dim: Any) -> list[tuple[Any, int]]:
        q = select(dim, func.count()).select_from(on).join(Member, Member.id == on.c.member_id).group_by(dim)
        return [(k, int(n)) for k, n in s.execute(q).all()]

    genders = dict(grouped(Member.gender))
    by_gender = [
        Count(key=g or "unknown", label=_gender_label(g, lang), count=genders.get(g, 0))
        for g in GENDERS
        if genders.get(g, 0) or g in ("f", "m")
    ]

    dep_names = {
        i: n
        for i, n in s.execute(
            select(Department.id, Department.name).order_by(Department.sort, Department.name.collate("vh_fold"))
        ).all()
    }
    dep_rows = dict(
        s.execute(
            select(MemberDepartment.department_id, func.count(func.distinct(MemberDepartment.member_id)))
            .join(on, on.c.member_id == MemberDepartment.member_id)
            .where(department_current(as_of.isoformat()))
            .group_by(MemberDepartment.department_id)
        ).all()
    )
    with_dep = (
        s.scalar(
            select(func.count(func.distinct(MemberDepartment.member_id)))
            .join(on, on.c.member_id == MemberDepartment.member_id)
            .where(department_current(as_of.isoformat()))
        )
        or 0
    )
    by_department = [Count(key=str(i), label=n, count=int(dep_rows.get(i, 0))) for i, n in dep_names.items()]
    if total - with_dep:
        by_department.append(Count(key="none", label=message("stats_no_department", lang), count=total - with_dep))

    group_names = {
        i: n
        for i, n in s.execute(
            select(SportGroup.id, SportGroup.name).order_by(SportGroup.sort, SportGroup.name.collate("vh_fold"))
        ).all()
    }
    group_rows = dict(
        s.execute(
            select(MemberGroup.group_id, func.count(func.distinct(MemberGroup.member_id)))
            .join(on, on.c.member_id == MemberGroup.member_id)
            .where(group_current(as_of.isoformat()))
            .group_by(MemberGroup.group_id)
        ).all()
    )
    by_group = [Count(key=str(i), label=n, count=int(group_rows.get(i, 0))) for i, n in group_names.items()]

    categories = {c.id: c.name for c in s.scalars(select(FeeCategory).order_by(FeeCategory.sort, FeeCategory.id))}
    by_category: list[Count] = []
    if categories:
        by_category = _counts(
            grouped(category_expr(s, as_of)),
            {i: n for i, n in categories.items()},
            message("stats_standard_rate", lang),
            "standard",
        )

    labels = band_labels(cfg.age_bands)
    by_age_band = _counts(
        grouped(band_expr(age_expr(as_of), cfg.age_bands)),
        dict(enumerate(labels)),
        message("stats_no_birthday", lang),
        "unknown",
    )
    for c, label in zip(by_age_band, labels, strict=False):
        c.key = label

    steps = list(range(0, DISTRIBUTION_TOP + 1, DISTRIBUTION_STEP))
    dist_labels = band_labels(steps)
    age_distribution = _counts(
        grouped(band_expr(age_expr(as_of), steps)),
        dict(enumerate(dist_labels)),
        message("stats_no_birthday", lang),
        "unknown",
    )
    for c, label in zip(age_distribution, dist_labels, strict=False):
        c.key = label

    member_years = (
        literal(as_of.year)
        - cast(func.substr(on.c.joined_on, 1, 4), Integer)
        - case((func.substr(on.c.joined_on, 6, 5) > f"{as_of.month:02d}-{as_of.day:02d}", 1), else_=0)
    )
    duration_labels = band_labels(DURATION_BANDS)
    duration_labels[0] = message("stats_under_one_year", lang)
    by_duration_current = _counts(
        grouped(band_expr(member_years, DURATION_BANDS)), dict(enumerate(duration_labels)), ""
    )
    total_years = all_years(as_of)
    by_duration = _counts(
        [
            (k, int(n))
            for k, n in s.execute(
                select(band_expr(total_years.c.years, DURATION_BANDS), func.count())
                .select_from(on)
                .join(total_years, total_years.c.member_id == on.c.member_id)
                .group_by(band_expr(total_years.c.years, DURATION_BANDS))
            ).all()
        ],
        dict(enumerate(duration_labels)),
        "",
    )
    average_age = s.scalar(select(func.avg(age_expr(as_of))).select_from(on).join(Member, Member.id == on.c.member_id))
    average_current = s.scalar(select(func.avg(member_years)).select_from(on))
    average_years = s.scalar(
        select(func.avg(total_years.c.exact))
        .select_from(on)
        .join(total_years, total_years.c.member_id == on.c.member_id)
    )

    return StatsOut(
        as_of=as_of,
        total=total,
        paused=paused,
        by_gender=by_gender,
        by_department=by_department,
        by_group=by_group,
        by_category=by_category,
        by_age_band=by_age_band,
        age_distribution=age_distribution,
        by_duration=by_duration,
        by_duration_current=by_duration_current,
        average_age=round(float(average_age), 1) if average_age is not None else None,
        average_years=round(float(average_years), 1) if average_years is not None else None,
        average_years_current=round(float(average_current), 1) if average_current is not None else None,
        years=year_rows(s, as_of, years),
    )


def year_rows(s: Session, as_of: date, years: int) -> list[YearRow]:
    """Joins and leaves per year up to `as_of`, and the members on 1 January of each year (one query each)."""
    p = periods()
    d = as_of.isoformat()
    first = s.scalar(select(func.min(p.c.joined_on)))
    if first is None:
        return []
    start = max(int(first[:4]), as_of.year - years + 1)
    if start > as_of.year:  # the day lies before the first joining
        return []
    joined = dict(
        s.execute(
            select(cast(func.substr(p.c.joined_on, 1, 4), Integer), func.count())
            .where(p.c.joined_on <= d)
            .group_by(func.substr(p.c.joined_on, 1, 4))
        ).all()
    )
    left = dict(
        s.execute(
            select(cast(func.substr(p.c.left_on, 1, 4), Integer), func.count())
            .where(p.c.left_on <= d)
            .group_by(func.substr(p.c.left_on, 1, 4))
        ).all()
    )
    span = range(start, as_of.year + 1)
    jan = [
        func.sum(
            case(
                (and_(p.c.joined_on <= f"{y}-01-01", or_(p.c.left_on.is_(None), p.c.left_on >= f"{y}-01-01")), 1),
                else_=0,
            )
        )
        for y in span
    ]
    counts = s.execute(select(*jan)).one()
    return [
        YearRow(year=y, joined=int(joined.get(y, 0)), left=int(left.get(y, 0)), on_january_1=int(counts[i] or 0))
        for i, y in enumerate(span)
    ]


# --- federation report ------------------------------------------------------------------------------------------------


class ReportRow(Out):
    band: str
    f: int
    m: int
    d: int
    unknown: int
    total: int


class ReportSection(Out):
    key: str  # "club" or the department id
    label: str
    rows: list[ReportRow]  # one per age band, then "without birthday" if there are such members
    total: ReportRow


class ReportOut(Out):
    as_of: date
    age_basis: AgeBasis
    bands: list[str]
    sections: list[ReportSection]  # the whole club first, then each department


class ReportQuery(In):
    as_of: Day | None = None  # default: 1 January of this year


def report(s: Session, as_of: date, lang: str) -> ReportOut:
    cfg = load_settings(s)
    on = on_day(as_of)
    if not cfg.report_paused:
        on = (select(on).join(Member, Member.id == on.c.member_id).where(~member_paused(as_of.isoformat()))
              .subquery("reported"))
    band = band_expr(age_expr(as_of, cfg.report_age_basis), cfg.report_bands)
    labels = band_labels(cfg.report_bands)

    def section(key: str, label: str, rows: list[tuple[Any, str, int]]) -> ReportSection:
        cells: dict[Any, dict[str, int]] = {}
        for b, gender, n in rows:
            column = gender if gender in ("f", "m", "d") else "unknown"
            cell = cells.setdefault(b, {})
            cell[column] = cell.get(column, 0) + int(n)

        def row(name: str, c: dict[str, int]) -> ReportRow:
            return ReportRow(
                band=name,
                f=c.get("f", 0),
                m=c.get("m", 0),
                d=c.get("d", 0),
                unknown=c.get("unknown", 0),
                total=sum(c.values()),
            )

        out = [row(lab, cells.get(i, {})) for i, lab in enumerate(labels)]
        if None in cells:
            out.append(row(message("stats_no_birthday", lang), cells[None]))
        totals: dict[str, int] = {}
        for c in cells.values():
            for k, v in c.items():
                totals[k] = totals.get(k, 0) + v
        return ReportSection(key=key, label=label, rows=out, total=row(message("stats_total", lang), totals))

    club = s.execute(
        select(band, Member.gender, func.count())
        .select_from(on)
        .join(Member, Member.id == on.c.member_id)
        .group_by(band, Member.gender)
    ).all()
    sections = [section("club", message("stats_whole_club", lang), [(b, g, n) for b, g, n in club])]
    per_dep: dict[int, list[tuple[Any, str, int]]] = {}
    for dep, b, g, n in s.execute(
        select(MemberDepartment.department_id, band, Member.gender, func.count(func.distinct(Member.id)))
        .select_from(on)
        .join(Member, Member.id == on.c.member_id)
        .join(MemberDepartment, MemberDepartment.member_id == Member.id)
        .where(department_current(as_of.isoformat()))
        .group_by(MemberDepartment.department_id, band, Member.gender)
    ).all():
        per_dep.setdefault(dep, []).append((b, g, n))
    for dep_id, name in s.execute(
        select(Department.id, Department.name).order_by(Department.sort, Department.name.collate("vh_fold"))
    ).all():
        sections.append(section(str(dep_id), name, per_dep.get(dep_id, [])))
    return ReportOut(as_of=as_of, age_basis=cfg.report_age_basis, bands=labels, sections=sections)


# --- files ------------------------------------------------------------------------------------------------------------


class FileQuery(In):
    format: Literal["csv", "xlsx"] = "xlsx"
    encoding: Encoding = "utf-8"
    delimiter: Delimiter = ";"


class StatsFileQuery(StatsQuery, FileQuery):
    pass


class ReportFileQuery(ReportQuery, FileQuery):
    pass


def _tables_of_stats(st: StatsOut, lang: str) -> list[tuple[str, list[str], list[list[Any]]]]:
    count = message("stats_count", lang)

    def table(code: str, items: list[Count]) -> tuple[str, list[str], list[list[Any]]]:
        return message(code, lang), [message(code, lang), count], [[c.label, c.count] for c in items]

    Table = tuple[str, list[str], list[list[Any]]]
    out: list[Table] = [
        (
            message("stats_overview", lang),
            [message("stats_overview", lang), ""],
            [
                [message("stats_as_of", lang), st.as_of],
                [message("stats_total", lang), st.total],
                [message("stats_paused", lang), st.paused],
                [message("stats_average_age", lang), st.average_age],
                [message("stats_average_years", lang), st.average_years],
                [message("stats_average_years_current", lang), st.average_years_current],
            ],
        ),
        table("stats_by_department", st.by_department),
        table("stats_by_group", st.by_group),
        table("stats_by_gender", st.by_gender),
        table("stats_by_age_band", st.by_age_band),
        table("stats_age_distribution", st.age_distribution),
        table("stats_by_duration", st.by_duration),
        table("stats_by_duration_current", st.by_duration_current),
    ]
    if st.by_category:
        out.insert(3, table("stats_by_category", st.by_category))
    out.append(
        (
            message("stats_years", lang),
            [
                message("stats_year", lang),
                message("stats_joined", lang),
                message("stats_left", lang),
                message("stats_on_january_1", lang),
            ],
            [[y.year, y.joined, y.left, y.on_january_1] for y in st.years],
        )
    )
    return out


def _tables_of_report(r: ReportOut, lang: str) -> list[tuple[str, list[str], list[list[Any]]]]:
    head = [message("stats_age_band", lang), *(_gender_label(g, lang) for g in GENDERS), message("stats_total", lang)]
    return [
        (sec.label, head, [[row.band, row.f, row.m, row.d, row.unknown, row.total] for row in [*sec.rows, sec.total]])
        for sec in r.sections
    ]


def tables_file(
    tables: list[tuple[str, list[str], list[list[Any]]]], q: FileQuery, lang: str, name: str, title: str
) -> FileResult:
    """Several small tables as one file: an XLSX sheet each, or one CSV with the tables one below the other."""
    if q.format == "xlsx":
        x = XlsxWriter(lang)
        for sheet, head, rows in tables:
            x.add_sheet(
                sheet,
                head,
                [max(14, min(40, max((len(str(r[0])) for r in rows), default=10) + 2)), *([16] * (len(head) - 1))],
            )
            for r in rows:
                x.row(r)
        content, media = x.bytes(), XLSX_MEDIA
    else:
        w = CsvWriter(q.encoding, q.delimiter)
        w.row([title])
        for sheet, head, rows in tables:
            w.row([])
            w.row([sheet])
            w.row(head)
            for r in rows:
                w.row(r)
        content = w.bytes()
        media = f"text/csv; charset={q.encoding}"
    return FileResult(content, media, hashlib.sha256(content).hexdigest()[:16], filename=f"{name}.{q.format}")


# --- commands ---------------------------------------------------------------------------------------------------------


@command(
    "statistics_get",
    "Statistics of the membership on a day (default today): counts by department, group, fee "
    "category, gender and age band, age distribution, length of membership, joins and leaves per year with the "
    "members on 1 January. Counted from the membership periods, so earlier days are right too.",
    input=StatsQuery,
    output=StatsOut,
    method="GET",
    path="/statistics",
    tag="statistics",
)
def statistics_get(ctx: Context, p: StatsQuery) -> StatsOut:
    modules.require(ctx, MODULE)
    return compute(ctx.session, p.as_of or today(), p.years, ctx.lang)


@command(
    "statistics_file",
    "The statistics as a file: XLSX (one sheet per table) or CSV (tables one below the "
    "other). Counts only, no personal data.",
    input=StatsFileQuery,
    output=None,
    method="GET",
    path="/statistics/file",
    tag="statistics",
)
def statistics_file(ctx: Context, p: StatsFileQuery) -> FileResult:
    modules.require(ctx, MODULE)
    st = compute(ctx.session, p.as_of or today(), p.years, ctx.lang)
    name = f"{message('stats_file', ctx.lang)}-{st.as_of.isoformat()}"
    return tables_file(
        _tables_of_stats(st, ctx.lang), p, ctx.lang, name, f"{message('stats_title', ctx.lang)} {st.as_of.isoformat()}"
    )


@command(
    "federation_report",
    "The federation report (Bestandserhebung): members on a day (default 1 January of "
    "this year) by age band and gender, for the whole club and per department. Age bands and how age is "
    "counted are in the statistics settings.",
    input=ReportQuery,
    output=ReportOut,
    method="GET",
    path="/statistics/report",
    tag="statistics",
)
def federation_report(ctx: Context, p: ReportQuery) -> ReportOut:
    modules.require(ctx, MODULE)
    return report(ctx.session, p.as_of or date(today().year, 1, 1), ctx.lang)


@command(
    "federation_report_file",
    "The federation report as a file: XLSX (one sheet per department) or CSV.",
    input=ReportFileQuery,
    output=None,
    method="GET",
    path="/statistics/report/file",
    tag="statistics",
)
def federation_report_file(ctx: Context, p: ReportFileQuery) -> FileResult:
    modules.require(ctx, MODULE)
    r = report(ctx.session, p.as_of or date(today().year, 1, 1), ctx.lang)
    name = f"{message('report_file', ctx.lang)}-{r.as_of.isoformat()}"
    return tables_file(
        _tables_of_report(r, ctx.lang), p, ctx.lang, name, f"{message('report_title', ctx.lang)} {r.as_of.isoformat()}"
    )


class StatsSettingsOut(StatsSettings, Out):
    age_band_labels: list[str]
    report_band_labels: list[str]


class StatsSettingsUpdate(In):
    age_bands: Bands | None = None
    report_bands: Bands | None = None
    report_age_basis: AgeBasis | None = None
    report_paused: bool | None = None


def _settings_out(cfg: StatsSettings) -> StatsSettingsOut:
    return StatsSettingsOut(
        **cfg.model_dump(), age_band_labels=band_labels(cfg.age_bands), report_band_labels=band_labels(cfg.report_bands)
    )


@command(
    "statistics_settings",
    "Age bands of the statistics and of the federation report, and how the report "
    'counts age ("year": year of the day minus year of birth, as the federations do; "day": exact age).',
    input=Empty,
    output=StatsSettingsOut,
    method="GET",
    path="/statistics/settings",
    tag="statistics",
)
def statistics_settings(ctx: Context, _: Empty) -> StatsSettingsOut:
    modules.require(ctx, MODULE)
    return _settings_out(load_settings(ctx.session))


@command(
    "statistics_settings_update",
    "Change the age bands (lower bounds, starting at 0, going up) or the age counting of the report.",
    input=StatsSettingsUpdate,
    output=StatsSettingsOut,
    method="PATCH",
    path="/statistics/settings",
    tag="statistics",
)
def statistics_settings_update(ctx: Context, p: StatsSettingsUpdate) -> StatsSettingsOut:
    modules.require(ctx, MODULE)
    cfg = load_settings(ctx.session).model_copy(update=p.model_dump(exclude_none=True))
    club_settings.store(ctx.session, "statistics", StatsSettings.model_validate(json.loads(cfg.model_dump_json())))
    return _settings_out(cfg)
