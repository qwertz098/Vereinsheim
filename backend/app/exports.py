"""Member list exports (module "exports"): CSV or Excel, filtered like the member list and more (fee category, age,
joined or left between days, consent topics), with a choice of columns and saved column presets.

- Every export runs as a background job (worker.py) with progress; the file goes into the file store encrypted (it
  holds personal data), is fetched once by whoever asked for it and is deleted then, or after an hour at the latest
  (like the downloads of backups, decisions 2026-12-20).
- Every text cell is defused against formula injection (sheets.py).
- Bank columns need the right "exports.bank" (board and treasurer; the membership role exports without bank data); the
  full IBAN additionally "exports.iban" and an explicit tick, else the IBAN is masked.
- The audit log gets the names of the filters and columns, never their values.
"""

import json
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from typing import Annotated, Any, Literal

from pydantic import BaseModel, Field, StringConstraints, field_validator
from sqlalchemy import Select, func, select
from sqlalchemy.orm import Session

from . import consents, crypto, db, filestore, iban, modules, roles, worker
from . import settings as club_settings
from .commands import CommandError, Context, FileResult, NotFound, audit, command
from .dates import age_on, parse, today
from .i18n import message
from .members import (
    ORDER,
    Day,
    GroupRole,
    MemberQuery,
    department_current,
    group_current,
    member_filter,
    pause_on,
    status_of,
)
from .models import (
    Consent,
    ConsentText,
    Department,
    Family,
    FeeCategory,
    Job,
    Member,
    MemberDepartment,
    MemberExport,
    MemberGroup,
    MemberPause,
    SportGroup,
    StoredFile,
)
from .schemas import Empty, In, Out
from .sheets import XLSX_MEDIA, CsvWriter, Delimiter, Encoding, XlsxWriter
from .statistics import MODULE, age_expr, category_expr

KEEP_MINUTES = 60  # a prepared file not fetched by then is deleted
BATCH = 500  # members per step of the job

worker.MODULE_OF["export"] = MODULE


@dataclass(frozen=True)
class Column:
    kind: Literal["text", "date", "int"] = "text"
    bank: bool = False  # needs the right "exports.bank"
    width: int = 16


# The columns, in the order they are offered and written.
COLUMNS: dict[str, Column] = {
    "member_no": Column(width=10),
    "last_name": Column(width=18),
    "first_name": Column(width=16),
    "birth_date": Column("date", width=12),
    "birth_year": Column("int", width=8),
    "age": Column("int", width=6),
    "gender": Column(width=8),
    "street": Column(width=24),
    "postcode": Column(width=8),
    "city": Column(width=16),
    "country": Column(width=6),
    "phone": Column(width=16),
    "email": Column(width=26),
    "language": Column(width=8),
    "joined_on": Column("date", width=12),
    "notice_on": Column("date", width=12),
    "left_on": Column("date", width=12),
    "status": Column(width=12),
    "paused_from": Column("date", width=12),
    "paused_until": Column("date", width=12),
    "family": Column(width=18),
    "departments": Column(width=24),
    "groups": Column(width=24),
    "category": Column(width=16),
    "account_holder": Column(bank=True, width=20),
    "iban": Column(bank=True, width=28),
    "bic": Column(bank=True, width=12),
    "mandate_ref": Column(bank=True, width=16),
    "mandate_signed_on": Column("date", bank=True, width=12),
}
ColumnKey = Literal[
    "member_no",
    "last_name",
    "first_name",
    "birth_date",
    "birth_year",
    "age",
    "gender",
    "street",
    "postcode",
    "city",
    "country",
    "phone",
    "email",
    "language",
    "joined_on",
    "notice_on",
    "left_on",
    "status",
    "paused_from",
    "paused_until",
    "family",
    "departments",
    "groups",
    "category",
    "account_holder",
    "iban",
    "bic",
    "mandate_ref",
    "mandate_signed_on",
]
Columns = Annotated[list[ColumnKey], Field(min_length=1, max_length=len(COLUMNS))]


def _unique(value: list[str]) -> list[str]:
    return list(dict.fromkeys(value))


# --- presets (stored setting "export_presets") ------------------------------------------------------------------------


class Preset(BaseModel):
    key: str = ""  # built-in presets have a key, their name comes from the texts while `name` is empty
    name: Annotated[str, StringConstraints(max_length=80)] = ""
    columns: list[ColumnKey]


BUILT_IN: dict[str, list[ColumnKey]] = {
    "federation": ["birth_year", "gender", "departments"],  # Meldung an den Landessportbund
    "contacts": ["last_name", "first_name", "phone", "email", "departments", "groups"],
}


class Presets(BaseModel):
    items: list[Preset] = [Preset(key=k, columns=c) for k, c in BUILT_IN.items()]


class PresetIn(In):
    key: Literal["", "federation", "contacts"] = ""
    name: Annotated[str, StringConstraints(max_length=80)] = ""
    columns: Columns

    _uniq = field_validator("columns")(_unique)


class PresetsIn(In):
    items: list[PresetIn] = Field(max_length=50)


class PresetOut(Out):
    key: str
    name: str  # as stored ("" for a built-in one not renamed)
    label: str  # as shown
    columns: list[str]


def _presets_out(p: Presets, lang: str) -> list[PresetOut]:
    return [
        PresetOut(
            key=i.key, name=i.name, label=i.name or message(f"export_preset_{i.key}", lang), columns=list(i.columns)
        )
        for i in p.items
    ]


# --- filters ----------------------------------------------------------------------------------------------------------


class ExportFilter(In):
    q: Annotated[str, StringConstraints(max_length=100)] = ""
    # "archived": archived members only (they show in no other status); needs the right "members"
    status: Literal["current", "active", "leaving", "paused", "left", "upcoming", "withdrawn", "all",
                    "archived"] = "current"
    department_id: int | None = None
    group_id: int | None = None
    role: GroupRole | None = None
    category_id: int | None = None  # fee category (by hand, else by age on `on`)
    gender: Literal["f", "m", "d", "unknown"] | None = None
    age_from: int | None = Field(default=None, ge=0, le=120)
    age_to: int | None = Field(default=None, ge=0, le=120)
    on: Day | None = None  # the day of status, department, group, age and category; default today
    import_batch: Annotated[str, StringConstraints(max_length=40)] = ""  # members of one list import
    joined_from: Day | None = None
    joined_to: Day | None = None
    left_from: Day | None = None
    left_to: Day | None = None
    consent_topic: Annotated[str, StringConstraints(max_length=60)] | None = None
    consent: Literal["agreed", "not_agreed"] = "agreed"  # with consent_topic: a valid yes, or none
    sort: Literal["name", "member_no", "joined_on", "birth_date"] = "name"


def filtered(s: Session, f: ExportFilter) -> Select[Any]:
    """The members of the filter (a select of Member), built on the member list's own filters. Everything is taken on
    one day (`on`, default today): status, department, group, age and category."""
    on = f.on or today()
    query = member_filter(
        MemberQuery(
            q=f.q,
            status="all" if f.status == "archived" else f.status,
            department_id=f.department_id,
            group_id=f.group_id,
            role=f.role,
            import_batch=f.import_batch or None,
        ),
        on.isoformat(),
        archived=f.status == "archived",
    )
    if f.category_id is not None:
        query = query.where(category_expr(s, on) == f.category_id)
    if f.gender is not None:
        query = query.where(Member.gender == ("" if f.gender == "unknown" else f.gender))
    if f.age_from is not None:
        query = query.where(age_expr(on) >= f.age_from)
    if f.age_to is not None:
        query = query.where(age_expr(on) <= f.age_to)
    if f.joined_from is not None:
        query = query.where(Member.joined_on >= f.joined_from.isoformat())
    if f.joined_to is not None:
        query = query.where(Member.joined_on <= f.joined_to.isoformat())
    if f.left_from is not None:
        query = query.where(Member.left_on >= f.left_from.isoformat())
    if f.left_to is not None:
        query = query.where(Member.left_on <= f.left_to.isoformat())
    if f.consent_topic:
        since = consents.valid_from(s).get(f.consent_topic, 1)
        ranked = (
            select(
                Consent.member_id,
                Consent.agreed,
                ConsentText.version,
                func.row_number()
                .over(partition_by=Consent.member_id, order_by=(Consent.at.desc(), Consent.id.desc()))
                .label("n"),
            )
            .join(ConsentText)
            .where(ConsentText.topic == f.consent_topic)
            .subquery()
        )
        yes = select(ranked.c.member_id).where(ranked.c.n == 1, ranked.c.agreed.is_(True), ranked.c.version >= since)
        query = query.where(Member.id.in_(yes) if f.consent == "agreed" else Member.id.not_in(yes))
    return query


# --- the export -------------------------------------------------------------------------------------------------------


class ExportIn(ExportFilter):
    format: Literal["csv", "xlsx"] = "xlsx"
    encoding: Encoding = "utf-8"  # CSV only
    delimiter: Delimiter = ";"  # CSV only
    columns: Columns
    full_iban: bool = False  # the IBAN unmasked (board and treasurer, written to the audit log)

    _uniq = field_validator("columns")(_unique)


def _check_filter_rights(ctx: Context, f: ExportFilter) -> None:
    """Consents are the membership role's business (roles.py: "consents" needs "members"): the treasurer cannot
    filter by them."""
    if f.consent_topic and ctx.rights is not None and not roles.allows(ctx.rights, "members"):
        raise CommandError("forbidden", 403)
    # archived members are hidden; only the membership side may take them out again (decisions 2026-12-21)
    if f.status == "archived" and ctx.rights is not None and not roles.allows(ctx.rights, "members"):
        raise CommandError("forbidden", 403)


def _check_rights(ctx: Context, p: ExportIn) -> None:
    _check_filter_rights(ctx, p)
    if ctx.rights is None:
        return
    if any(COLUMNS[c].bank for c in p.columns) and not roles.allows(ctx.rights, "exports.bank"):
        raise CommandError("forbidden", 403)
    if p.full_iban and not roles.allows(ctx.rights, "exports.iban"):
        raise CommandError("export_iban_forbidden", 403)


def _gender_short(g: str, lang: str) -> str:
    return {"f": "w" if lang == "de" else "f", "m": "m", "d": "d"}.get(g, "")


def _rows(s: Session, ids: list[int], p: ExportIn, lang: str) -> list[list[Any]]:
    """The cells of these members (in this order), a few queries per batch."""
    cols = p.columns
    day = today()
    on = p.on or day
    members = {m.id: m for m in s.scalars(select(Member).where(Member.id.in_(ids)))}
    deps: dict[int, list[str]] = {}
    if "departments" in cols:
        for mid, name in s.execute(
            select(MemberDepartment.member_id, Department.name)
            .join(Department)
            .where(MemberDepartment.member_id.in_(ids), department_current(on.isoformat()))
            .order_by(Department.sort, Department.name.collate("vh_fold"))
        ).all():
            deps.setdefault(mid, []).append(name)
    groups: dict[int, list[str]] = {}
    if "groups" in cols:
        for mid, name in s.execute(
            select(MemberGroup.member_id, SportGroup.name)
            .join(SportGroup)
            .where(MemberGroup.member_id.in_(ids), group_current(on.isoformat()))
            .order_by(SportGroup.sort, SportGroup.name.collate("vh_fold"))
        ).all():
            groups.setdefault(mid, []).append(name)
    families: dict[int, str] = {}
    if "family" in cols:
        families = dict(
            s.execute(
                select(Family.id, Family.name).where(
                    Family.id.in_({m.family_id for m in members.values() if m.family_id})
                )
            ).all()
        )
    categories: dict[int, str] = {}
    if "category" in cols:
        names = dict(s.execute(select(FeeCategory.id, FeeCategory.name)).all())
        categories = {
            mid: names.get(cid, "")
            for mid, cid in s.execute(select(Member.id, category_expr(s, on)).where(Member.id.in_(ids))).all()
            if cid is not None
        }
    pauses: dict[int, tuple[date, date | None]] = {}
    if "paused_from" in cols or "paused_until" in cols:
        pauses = {
            mid: (date.fromisoformat(first), parse(last))
            for mid, first, last in s.execute(
                select(MemberPause.member_id, MemberPause.first_day, MemberPause.last_day).where(
                    MemberPause.member_id.in_(ids), pause_on(on.isoformat())
                )
            ).all()
        }
    out = []
    for mid in ids:
        m = members.get(mid)
        if m is None:  # deleted while the export ran
            continue
        birth = parse(m.birth_date)
        cells: list[Any] = []
        for c in cols:
            if c == "birth_date":
                cells.append(birth)
            elif c == "birth_year":
                cells.append(birth.year if birth else None)
            elif c == "age":
                cells.append(age_on(birth, on) if birth and birth <= on else None)  # never negative
            elif c == "gender":
                cells.append(_gender_short(m.gender, lang))
            elif c in ("joined_on", "notice_on", "left_on", "mandate_signed_on"):
                cells.append(parse(getattr(m, c)))
            elif c == "status":
                cells.append(message(f"member_status_{status_of(m, on)}", lang))
            elif c in ("paused_from", "paused_until"):
                cells.append(pauses.get(mid, (None, None))[0 if c == "paused_from" else 1])
            elif c == "family":
                cells.append(families.get(m.family_id or 0, ""))
            elif c == "departments":
                cells.append(", ".join(deps.get(mid, [])))
            elif c == "groups":
                cells.append(", ".join(groups.get(mid, [])))
            elif c == "category":
                cells.append(categories.get(mid, ""))
            elif c == "iban":
                cells.append(_iban(m) if p.full_iban else (m.iban_hint or m.account_hint))
            else:
                cells.append(getattr(m, c) or "")
        out.append(cells)
    return out


def _iban(m: Member) -> str:
    """The IBAN, else the free-text account details (clubs outside the euro)."""
    try:
        if m.iban_enc:
            return iban.grouped(crypto.decrypt(m.iban_enc))
        return crypto.decrypt(m.account_enc) if m.account_enc else ""
    except crypto.InvalidToken:
        return ""


def _label(c: str, lang: str) -> str:
    return message(f"export_col_{c}", lang)


def _file_name(p: ExportIn, lang: str) -> str:
    return f"{message('export_file', lang)}-{today().isoformat()}.{p.format}"


def _progress(job_id: int, done: int) -> None:
    def save(s: Session) -> None:
        job = s.get(Job, job_id)
        if job is not None:
            job.done = done

    worker.write(save)


@worker.handler("export")
def export_job(run: worker.Run) -> Iterator[worker.Step]:
    """Write the rows in batches (progress after each), then store the file encrypted."""
    with db.session() as s:
        row = s.get(MemberExport, run.target_id)
        if row is None:
            return
        params = json.loads(row.params)
        p = ExportIn.model_validate(params["input"])
        lang = str(params.get("lang", "en"))
        query = filtered(s, p)
        ids = list(s.scalars(query.with_only_columns(Member.id).order_by(*ORDER[p.sort], Member.id)))
    if p.q:  # the search text may hold a name: it is not kept once the members are chosen
        params["input"]["q"] = ""

        def forget(s: Session) -> None:
            export = s.get(MemberExport, run.target_id)
            if export is not None:
                export.params = json.dumps(params)

        worker.write(forget)
    head = [_label(c, lang) for c in p.columns]
    writer: CsvWriter | XlsxWriter
    if p.format == "xlsx":
        writer = XlsxWriter(lang)
        writer.add_sheet(message("export_sheet", lang), head, [COLUMNS[c].width for c in p.columns])
    else:
        writer = CsvWriter(p.encoding, p.delimiter)
        writer.row(head)
    for start in range(0, len(ids), BATCH):
        yield worker.Step("export", 0.0)
        batch = ids[start : start + BATCH]
        with db.session() as s:
            for cells in _rows(s, batch, p, lang):
                writer.row(cells)
        _progress(run.job_id, start + len(batch))
    yield worker.Step("export", 0.0)
    content = writer.bytes()
    media = XLSX_MEDIA if p.format == "xlsx" else f"text/csv; charset={p.encoding}"

    def save(s: Session) -> None:
        export = s.get(MemberExport, run.target_id)
        if export is None:  # cleaned up meanwhile
            return
        f = filestore.store().save(
            s, _file_name(p, lang), media, content, encrypt=True, owner=f"member_export:{export.id}", temporary=True
        )
        export.file_id = f.id
        job = s.get(Job, run.job_id)
        if job is not None:
            job.done = job.total = len(ids)

    worker.write(save)


def _expired(row: MemberExport) -> bool:
    created = datetime.fromisoformat(row.created_at)
    return datetime.now(UTC) - created > timedelta(minutes=KEEP_MINUTES)


def _drop(s: Session, row: MemberExport) -> None:
    if row.file_id is not None:
        f = s.get(StoredFile, row.file_id)
        if f is not None:
            filestore.delete(s, f)
    s.delete(row)


def forget_member(s: Session, member_id: int) -> None:
    """A member is deleted for good (archive.py): prepared files that were not fetched yet may hold them, so they go
    (whoever asked can export again). A file still being written is not touched."""
    busy = select(Job.target_id).where(Job.kind == "export", Job.finished_at.is_(None))
    for row in s.scalars(select(MemberExport).where(MemberExport.id.not_in(busy))):
        _drop(s, row)


@worker.housekeeping
def clean_exports() -> None:
    """Delete prepared exports nobody fetched within the hour (their jobs have ended)."""
    limit = (datetime.now(UTC) - timedelta(minutes=KEEP_MINUTES)).replace(microsecond=0).isoformat()
    with db.session(write=True) as s:
        busy = select(Job.target_id).where(Job.kind == "export", Job.finished_at.is_(None))
        for row in s.scalars(select(MemberExport).where(MemberExport.created_at < limit, MemberExport.id.not_in(busy))):
            _drop(s, row)


# --- commands ---------------------------------------------------------------------------------------------------------


class ColumnOut(Out):
    key: str
    label: str
    bank: bool
    allowed: bool  # the caller may export it


class TopicOut(Out):
    topic: str
    title: str


class CategoryRef(Out):
    id: int
    name: str


class OptionsOut(Out):
    columns: list[ColumnOut]
    full_iban_allowed: bool
    presets: list[PresetOut]
    consent_topics: list[TopicOut]
    categories: list[CategoryRef]


@command(
    "export_options",
    "What a member export can hold: the columns (bank columns need the bank right), the saved "
    "column presets, consent topics and fee categories to filter by.",
    input=Empty,
    output=OptionsOut,
    method="GET",
    path="/exports/options",
    tag="exports",
)
def export_options(ctx: Context, _: Empty) -> OptionsOut:
    modules.require(ctx, MODULE)
    s = ctx.session
    bank = ctx.rights is None or roles.allows(ctx.rights, "exports.bank")
    return OptionsOut(
        columns=[
            ColumnOut(key=k, label=_label(k, ctx.lang), bank=c.bank, allowed=bank or not c.bank)
            for k, c in COLUMNS.items()
        ],
        full_iban_allowed=bank and (ctx.rights is None or roles.allows(ctx.rights, "exports.iban")),
        presets=_presets_out(club_settings.load(s, "export_presets", Presets), ctx.lang),
        consent_topics=[
            TopicOut(topic=t.topic, title=consents.wording(t, ctx.lang).title)
            for t in consents.current_texts(s, retired=True)
        ]
        if ctx.rights is None or roles.allows(ctx.rights, "members")
        else [],
        categories=[
            CategoryRef(id=c.id, name=c.name)
            for c in s.scalars(select(FeeCategory).order_by(FeeCategory.sort, FeeCategory.id))
        ],
    )


class PresetsOut(Out):
    items: list[PresetOut]


@command(
    "export_presets_update",
    "Replace the saved column presets (a built-in one keeps its key; without a name it shows its built-in name).",
    input=PresetsIn,
    output=PresetsOut,
    method="PUT",
    path="/exports/presets",
    tag="exports",
)
def export_presets_update(ctx: Context, p: PresetsIn) -> PresetsOut:
    modules.require(ctx, MODULE)
    for item in p.items:
        if not item.name and not item.key:
            raise CommandError("export_preset_name", 400)
    stored = Presets(items=[Preset(key=i.key, name=i.name, columns=i.columns) for i in p.items])
    labels = [o.label.casefold() for o in _presets_out(stored, ctx.lang)]
    keys = [i.key for i in p.items if i.key]
    if len(set(labels)) != len(labels) or len(set(keys)) != len(keys):
        raise CommandError("export_preset_duplicate", 409)
    club_settings.store(ctx.session, "export_presets", stored)
    return PresetsOut(items=_presets_out(stored, ctx.lang))


class CountOut(Out):
    total: int


@command(
    "member_export_count",
    "How many members a filter of the export holds (before exporting).",
    input=ExportFilter,
    output=CountOut,
    method="GET",
    path="/exports/count",
    tag="exports",
)
def member_export_count(ctx: Context, p: ExportFilter) -> CountOut:
    modules.require(ctx, MODULE)
    _check_filter_rights(ctx, p)
    query = filtered(ctx.session, p)
    return CountOut(total=ctx.session.scalar(select(func.count()).select_from(query.subquery())) or 0)


@command(
    "member_export",
    "Export members as XLSX or CSV (UTF-8 with BOM or Windows-1252; separator ; , or tab) in "
    "the background; follow the job (job_get), then fetch the file once with member_export_file within an hour. "
    "Text cells starting with = + - @ get an apostrophe. Written to the audit log with the names of filters and "
    "columns.",
    input=ExportIn,
    output=worker.JobOut,
    method="POST",
    path="/exports",
    tag="exports",
    audit=False,
)
def member_export(ctx: Context, p: ExportIn) -> BaseModel:
    modules.require(ctx, MODULE)
    _check_rights(ctx, p)
    s = ctx.session
    total = s.scalar(select(func.count()).select_from(filtered(s, p).subquery())) or 0
    row = MemberExport(actor=ctx.actor, params=json.dumps({"input": p.model_dump(mode="json"), "lang": ctx.lang}))
    s.add(row)
    s.flush()
    given = sorted(p.model_fields_set - {"columns", "full_iban", "format", "encoding", "delimiter"})
    fields = [*given, *(f"column:{c}" for c in p.columns), *(["full_iban"] if p.full_iban else [])]
    audit(ctx, "member_export", str(row.id), fields)
    return worker.job_out(worker.create(ctx, "export", row.id, total), ctx.lang)


class MineItem(Out):
    id: int  # the export (fetch: member_export_file)
    job: worker.JobOut
    format: str
    ready: bool  # the file waits to be fetched
    created_at: str


class MineOut(Out):
    items: list[MineItem]


@command(
    "member_export_mine",
    "The caller's own exports of the last hour that were not fetched yet (to save one after reloading the page).",
    input=Empty,
    output=MineOut,
    method="GET",
    path="/exports/mine",
    tag="exports",
)
def member_export_mine(ctx: Context, _: Empty) -> MineOut:
    modules.require(ctx, MODULE)
    s = ctx.session
    limit = (datetime.now(UTC) - timedelta(minutes=KEEP_MINUTES)).replace(microsecond=0).isoformat()
    items = []
    for row, job in s.execute(
        select(MemberExport, Job)
        .join(Job, (Job.kind == "export") & (Job.target_id == MemberExport.id))
        .where(MemberExport.actor == ctx.actor, MemberExport.created_at >= limit)
        .order_by(MemberExport.id.desc())
    ).all():
        fmt = str(json.loads(row.params).get("input", {}).get("format", "xlsx"))
        items.append(
            MineItem(
                id=row.id,
                job=worker.job_out(job, ctx.lang),
                format=fmt,
                ready=row.file_id is not None,
                created_at=row.created_at,
            )
        )
    return MineOut(items=items)


class ExportById(In):
    id: int  # the export (the job's target_id)


@command(
    "member_export_file",
    "Fetch a prepared export once (only who asked for it); it is deleted then. Written to the audit log.",
    input=ExportById,
    output=None,
    method="GET",
    path="/exports/{id}/file",
    tag="exports",
    write=True,
    audit=False,
)
def member_export_file(ctx: Context, p: ExportById) -> FileResult:
    modules.require(ctx, MODULE)
    s = ctx.session
    row = s.get(MemberExport, p.id)
    if row is None or row.actor != ctx.actor:
        raise NotFound()
    if _expired(row):  # housekeeping deletes it within the hour
        raise CommandError("export_gone", 410)
    if row.file_id is None:
        running = s.scalar(
            select(Job.id).where(Job.kind == "export", Job.target_id == row.id, Job.finished_at.is_(None))
        )
        raise CommandError("export_not_ready", 409) if running else NotFound()
    f = s.get(StoredFile, row.file_id)
    if f is None:
        raise NotFound()
    content = filestore.read(f)
    name, media, etag = f.name, f.media_type, f.sha256[:16]
    _drop(s, row)
    audit(ctx, "member_export_file", str(p.id))
    return FileResult(content, media, etag, filename=name)
