"""Schema versions. Each entry brings the database from version i to i + 1 and runs in its own transaction.

Rules: never change a migration that has been released; add a new one. `models.py` mirrors the result, and
`tests/test_basics.py::test_schema_matches_models` checks that both agree. Until the first release (0.1.0)
migration 1 is the whole schema (decisions 2026-12-20).

Every table with its own id uses AUTOINCREMENT: an id is never handed out twice, so a reference kept somewhere (a
setting, the audit log, a fee line) can never point at another person after a deletion.
"""

import functools
import sqlite3
from collections.abc import Iterable
from pathlib import Path
from typing import Any

from sqlalchemy import Engine

from . import sqlitefile
from .assembly import schema as assembly_schema
from .attendance import schema as attendance_schema
from .badges import schema as badges_schema
from .coachpay import schema as coachpay_schema
from .competitions import schema as competitions_schema
from .docslink import schema as docslink_schema
from .donations import schema as donations_schema
from .facilities import schema as facilities_schema
from .guides import schema as guides_schema
from .homepage import schema as homepage_schema
from .honours import schema as honours_schema
from .memberarea import schema as memberarea_schema
from .payments import schema as payments_schema
from .pettycash import schema as pettycash_schema
from .privacy import schema as privacy_schema
from .qualifications import schema as qualifications_schema
from .training import schema as training_schema
from .vpn import schema as vpn_schema
from .workhours import schema as workhours_schema

V1 = """
CREATE TABLE setting (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

CREATE TABLE admin_user (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    login TEXT NOT NULL UNIQUE COLLATE NOCASE,
    name TEXT NOT NULL DEFAULT '',
    email TEXT NOT NULL DEFAULT '',
    password_hash TEXT NOT NULL,
    language TEXT NOT NULL DEFAULT '',
    disabled INTEGER NOT NULL DEFAULT 0,
    roles TEXT NOT NULL DEFAULT 'board',
    created_at TEXT NOT NULL
);

CREATE TABLE admin_session (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    token_hash TEXT NOT NULL UNIQUE,
    user_id INTEGER NOT NULL REFERENCES admin_user(id) ON DELETE CASCADE,
    created_at TEXT NOT NULL,
    expires_at TEXT NOT NULL
);
CREATE INDEX ix_admin_session_user ON admin_session(user_id);

CREATE TABLE api_token (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    token_hash TEXT NOT NULL UNIQUE,
    user_id INTEGER NOT NULL REFERENCES admin_user(id) ON DELETE CASCADE,
    roles TEXT NOT NULL DEFAULT 'board',
    created_at TEXT NOT NULL,
    last_used_at TEXT
);
CREATE INDEX ix_api_token_user ON api_token(user_id);

CREATE TABLE audit_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    at TEXT NOT NULL,
    actor TEXT NOT NULL,
    command TEXT NOT NULL,
    target TEXT NOT NULL DEFAULT '',
    detail TEXT NOT NULL DEFAULT '{}'
);
CREATE INDEX ix_audit_log_at ON audit_log(at);

CREATE TABLE department (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE COLLATE NOCASE,
    description TEXT NOT NULL DEFAULT '',
    sort INTEGER NOT NULL DEFAULT 0,
    contact_member_id INTEGER REFERENCES member(id) ON DELETE SET NULL,
    deputy_member_id INTEGER REFERENCES member(id) ON DELETE SET NULL
);

CREATE TABLE sport_group (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    department_id INTEGER REFERENCES department(id) ON DELETE RESTRICT,
    name TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    sort INTEGER NOT NULL DEFAULT 0,
    contact_member_id INTEGER REFERENCES member(id) ON DELETE SET NULL,
    deputy_member_id INTEGER REFERENCES member(id) ON DELETE SET NULL
);

CREATE TABLE family (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    payer_member_id INTEGER REFERENCES member(id) ON DELETE SET NULL,
    notes TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE member (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    member_no TEXT UNIQUE COLLATE NOCASE,
    first_name TEXT NOT NULL,
    last_name TEXT NOT NULL,
    birth_date TEXT,
    gender TEXT NOT NULL DEFAULT '',
    street TEXT NOT NULL DEFAULT '',
    postcode TEXT NOT NULL DEFAULT '',
    city TEXT NOT NULL DEFAULT '',
    country TEXT NOT NULL DEFAULT 'DE',
    phone TEXT NOT NULL DEFAULT '',
    email TEXT NOT NULL DEFAULT '',
    whatsapp_on TEXT,
    info_opt_out INTEGER NOT NULL DEFAULT 0,
    language TEXT NOT NULL DEFAULT '',
    joined_on TEXT NOT NULL,
    notice_on TEXT,
    left_on TEXT,
    withdrawn_on TEXT,
    archived_on TEXT,
    retention_due_on TEXT,
    family_id INTEGER REFERENCES family(id) ON DELETE SET NULL,
    account_holder TEXT NOT NULL DEFAULT '',
    iban_enc TEXT NOT NULL DEFAULT '',
    iban_hint TEXT NOT NULL DEFAULT '',
    bic TEXT NOT NULL DEFAULT '',
    mandate_ref TEXT UNIQUE COLLATE NOCASE,
    mandate_signed_on TEXT,
    prev_mandate_ref TEXT,
    prev_iban_enc TEXT NOT NULL DEFAULT '',
    prev_creditor_id TEXT,
    prev_creditor_name TEXT,
    prev_signed_on TEXT,
    amend_run_id INTEGER,
    amend_before_enc TEXT NOT NULL DEFAULT '',
    mandate_aliases TEXT NOT NULL DEFAULT '[]',
    account_enc TEXT NOT NULL DEFAULT '',
    account_hint TEXT NOT NULL DEFAULT '',
    notes TEXT NOT NULL DEFAULT '',
    import_batch TEXT,
    import_line INTEGER,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE INDEX ix_member_import ON member(import_batch, import_line);
CREATE INDEX ix_member_name ON member(last_name COLLATE NOCASE, first_name COLLATE NOCASE);
CREATE INDEX ix_member_family ON member(family_id);
CREATE INDEX ix_member_left ON member(left_on);
CREATE INDEX ix_member_archived ON member(archived_on);

CREATE TABLE member_period (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    member_id INTEGER NOT NULL REFERENCES member(id) ON DELETE CASCADE,
    joined_on TEXT NOT NULL,
    notice_on TEXT,
    left_on TEXT NOT NULL
);
CREATE INDEX ix_member_period_member ON member_period(member_id);

CREATE TABLE member_pause (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    member_id INTEGER NOT NULL REFERENCES member(id) ON DELETE CASCADE,
    first_day TEXT NOT NULL,
    last_day TEXT,
    CHECK (last_day IS NULL OR last_day >= first_day)
);
CREATE INDEX ix_member_pause_member ON member_pause(member_id);

CREATE TABLE member_department (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    member_id INTEGER NOT NULL REFERENCES member(id) ON DELETE CASCADE,
    department_id INTEGER NOT NULL REFERENCES department(id) ON DELETE RESTRICT,
    joined_on TEXT NOT NULL,
    left_on TEXT
);
CREATE INDEX ix_member_department_member ON member_department(member_id);
CREATE INDEX ix_member_department_department ON member_department(department_id);

CREATE TABLE member_group (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    member_id INTEGER NOT NULL REFERENCES member(id) ON DELETE CASCADE,
    group_id INTEGER NOT NULL REFERENCES sport_group(id) ON DELETE CASCADE,
    role TEXT NOT NULL DEFAULT 'participant',
    since TEXT NOT NULL,
    until TEXT
);
CREATE INDEX ix_member_group_member ON member_group(member_id);
CREATE INDEX ix_member_group_group ON member_group(group_id);

CREATE TABLE member_contact (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    member_id INTEGER NOT NULL REFERENCES member(id) ON DELETE CASCADE,
    kind TEXT NOT NULL,
    name TEXT NOT NULL,
    relation TEXT NOT NULL DEFAULT '',
    phone TEXT NOT NULL DEFAULT '',
    email TEXT NOT NULL DEFAULT '',
    whatsapp_on TEXT,
    info_opt_out INTEGER NOT NULL DEFAULT 0,
    receives_messages INTEGER NOT NULL DEFAULT 1,
    notes TEXT NOT NULL DEFAULT '',
    sort INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX ix_member_contact_member ON member_contact(member_id);

CREATE TABLE stored_file (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    store TEXT NOT NULL,
    owner TEXT NOT NULL DEFAULT '',
    name TEXT NOT NULL,
    media_type TEXT NOT NULL,
    size INTEGER NOT NULL,
    sha256 TEXT NOT NULL,
    location TEXT NOT NULL,
    encrypted INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL
);

CREATE TABLE fee_category (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE COLLATE NOCASE,
    age_from INTEGER,
    age_to INTEGER,
    sort INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE fee_rate (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    kind TEXT NOT NULL,
    department_id INTEGER REFERENCES department(id) ON DELETE CASCADE,
    category_id INTEGER REFERENCES fee_category(id) ON DELETE CASCADE,
    amount_cents INTEGER NOT NULL,
    valid_from TEXT NOT NULL
);
CREATE UNIQUE INDEX ux_fee_rate ON fee_rate(kind, IFNULL(department_id, 0), IFNULL(category_id, 0), valid_from);

CREATE TABLE member_fee (
    member_id INTEGER PRIMARY KEY REFERENCES member(id) ON DELETE CASCADE,
    category_id INTEGER REFERENCES fee_category(id) ON DELETE SET NULL,
    exempt INTEGER NOT NULL DEFAULT 0,
    payment_method TEXT NOT NULL DEFAULT '',
    fee_clause INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE fee_run (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    period_start TEXT NOT NULL,
    period_end TEXT NOT NULL,
    kind TEXT NOT NULL DEFAULT 'main',
    status TEXT NOT NULL DEFAULT 'draft',
    collection_date TEXT,
    message_id TEXT,
    file_id INTEGER REFERENCES stored_file(id) ON DELETE RESTRICT,
    total_cents INTEGER NOT NULL DEFAULT 0,
    file_cents INTEGER NOT NULL DEFAULT 0,
    file_count INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    finalized_at TEXT,
    downloaded_at TEXT,
    cancelled_at TEXT,
    cancel_reason TEXT NOT NULL DEFAULT '',
    auto INTEGER NOT NULL DEFAULT 0,
    currency TEXT NOT NULL DEFAULT 'EUR',
    due_on TEXT,
    capped_free TEXT NOT NULL DEFAULT '[]'
);
CREATE INDEX ix_fee_run_period ON fee_run(period_start, period_end);

CREATE TABLE fee_item (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id INTEGER NOT NULL REFERENCES fee_run(id) ON DELETE CASCADE,
    payer_member_id INTEGER REFERENCES member(id) ON DELETE SET NULL,
    family_id INTEGER REFERENCES family(id) ON DELETE SET NULL,
    payer_name TEXT NOT NULL,
    amount_cents INTEGER NOT NULL,
    problem TEXT NOT NULL DEFAULT '',
    lines TEXT NOT NULL DEFAULT '[]',
    end_to_end_id TEXT NOT NULL DEFAULT '',
    mandate_ref TEXT NOT NULL DEFAULT '',
    iban_hint TEXT NOT NULL DEFAULT '',
    amendment TEXT NOT NULL DEFAULT '',
    forgotten TEXT NOT NULL DEFAULT '{}'
);
CREATE INDEX ix_fee_item_run ON fee_item(run_id);

CREATE TABLE admission_fee (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    member_id INTEGER NOT NULL REFERENCES member(id) ON DELETE CASCADE,
    department_id INTEGER REFERENCES department(id) ON DELETE RESTRICT,
    due_on TEXT NOT NULL,
    waived_all INTEGER NOT NULL DEFAULT 0,
    waived_cents INTEGER NOT NULL DEFAULT 0,
    waive_reason TEXT NOT NULL DEFAULT '',
    run_id INTEGER REFERENCES fee_run(id) ON DELETE SET NULL,
    amount_cents INTEGER NOT NULL DEFAULT 0,
    charged_cents INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL
);
CREATE UNIQUE INDEX ux_admission_fee ON admission_fee(member_id, IFNULL(department_id, 0), due_on);
CREATE INDEX ix_admission_fee_run ON admission_fee(run_id);

CREATE TABLE personal_link (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    kind TEXT NOT NULL,
    token_hash TEXT NOT NULL UNIQUE,
    member_id INTEGER REFERENCES member(id) ON DELETE CASCADE,
    group_id INTEGER REFERENCES sport_group(id) ON DELETE CASCADE,
    label TEXT NOT NULL DEFAULT '',
    single_use INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL,
    expires_at TEXT,
    used_at TEXT,
    revoked_at TEXT,
    pin_hash TEXT NOT NULL DEFAULT '',
    pin_failures INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX ix_personal_link_member ON personal_link(member_id);

CREATE TABLE consent_text (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    topic TEXT NOT NULL,
    version INTEGER NOT NULL,
    required INTEGER NOT NULL DEFAULT 0,
    editorial INTEGER NOT NULL DEFAULT 0,
    ask_members INTEGER NOT NULL DEFAULT 1,
    content TEXT NOT NULL,
    created_at TEXT NOT NULL,
    retired_at TEXT,
    UNIQUE (topic, version)
);

CREATE TABLE consent (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    member_id INTEGER NOT NULL REFERENCES member(id) ON DELETE CASCADE,
    text_id INTEGER NOT NULL REFERENCES consent_text(id) ON DELETE RESTRICT,
    agreed INTEGER NOT NULL,
    at TEXT NOT NULL,
    via TEXT NOT NULL,
    recorded_by TEXT NOT NULL DEFAULT ''
);
CREATE INDEX ix_consent_member ON consent(member_id);

CREATE TABLE application (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    link_id INTEGER REFERENCES personal_link(id) ON DELETE SET NULL,
    display_name TEXT NOT NULL,
    data_enc TEXT NOT NULL,
    submit_hash TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    accepted_at TEXT,
    member_id INTEGER REFERENCES member(id) ON DELETE CASCADE
);
CREATE INDEX ix_application_link ON application(link_id);

CREATE TABLE job (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    kind TEXT NOT NULL,
    target_id INTEGER,
    status TEXT NOT NULL DEFAULT 'queued',
    total INTEGER NOT NULL DEFAULT 0,
    done INTEGER NOT NULL DEFAULT 0,
    failed INTEGER NOT NULL DEFAULT 0,
    actor TEXT NOT NULL DEFAULT '',
    error TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    started_at TEXT,
    finished_at TEXT
);
CREATE INDEX ix_job_target ON job(kind, target_id);

CREATE TABLE message (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at TEXT NOT NULL,
    created_by TEXT NOT NULL DEFAULT '',
    audience_kind TEXT NOT NULL,
    audience_names TEXT NOT NULL DEFAULT '[]',
    audience_ids TEXT NOT NULL DEFAULT '[]',
    channels TEXT NOT NULL,
    whatsapp_mode TEXT NOT NULL DEFAULT '',
    subject TEXT NOT NULL DEFAULT '',
    body TEXT NOT NULL DEFAULT '',
    reply_to TEXT NOT NULL DEFAULT '',
    lang TEXT NOT NULL DEFAULT 'en',
    kind TEXT NOT NULL DEFAULT 'info',
    route TEXT NOT NULL DEFAULT 'both',
    body_cleared_at TEXT,
    fee_run_id INTEGER REFERENCES fee_run(id) ON DELETE SET NULL,
    reminder_level INTEGER NOT NULL DEFAULT 0,
    purpose TEXT NOT NULL DEFAULT ''
);
CREATE INDEX ix_message_created ON message(created_at);

CREATE TABLE message_recipient (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    message_id INTEGER NOT NULL REFERENCES message(id) ON DELETE CASCADE,
    member_id INTEGER REFERENCES member(id) ON DELETE SET NULL,
    contact_id INTEGER REFERENCES member_contact(id) ON DELETE SET NULL,
    name TEXT NOT NULL,
    about TEXT NOT NULL DEFAULT '',
    people TEXT NOT NULL DEFAULT '[]',
    as_member INTEGER NOT NULL DEFAULT 0,
    channel TEXT NOT NULL,
    address TEXT NOT NULL DEFAULT '',
    lang TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'pending',
    error TEXT NOT NULL DEFAULT '',
    external_id TEXT NOT NULL DEFAULT '',
    sent_at TEXT,
    fee_item_id INTEGER REFERENCES fee_item(id) ON DELETE SET NULL,
    mail_ref TEXT NOT NULL DEFAULT ''
);
CREATE INDEX ix_message_recipient_message ON message_recipient(message_id, status);
CREATE INDEX ix_message_recipient_mail_ref ON message_recipient(mail_ref);
CREATE TABLE member_document (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    member_id INTEGER NOT NULL REFERENCES member(id) ON DELETE CASCADE,
    kind TEXT NOT NULL,
    file_id INTEGER NOT NULL REFERENCES stored_file(id) ON DELETE RESTRICT,
    left_on TEXT,
    link_id INTEGER REFERENCES personal_link(id) ON DELETE SET NULL,
    submit_hash TEXT,
    transliterated INTEGER NOT NULL DEFAULT 0,
    withdrawn_at TEXT,
    withdrawn_by TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL
);
CREATE INDEX ix_member_document_member ON member_document(member_id);

CREATE TABLE member_export (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    actor TEXT NOT NULL,
    params TEXT NOT NULL DEFAULT '{}',
    file_id INTEGER REFERENCES stored_file(id) ON DELETE SET NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE fee_request_file (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    actor TEXT NOT NULL,
    run_id INTEGER NOT NULL REFERENCES fee_run(id) ON DELETE CASCADE,
    lang TEXT NOT NULL DEFAULT 'en',
    file_id INTEGER REFERENCES stored_file(id) ON DELETE SET NULL,
    created_at TEXT NOT NULL
);
"""

# The tables of these modules live with them: the website, attendance lists, petty cash, payments, coach payments,
# competitions, training plan, privacy notice generator, donations, work hours, honours, assemblies, halls,
# qualifications, guided procedures and the link to Docs (app/<module>/schema.py).
MIGRATIONS: list[str] = [V1 + homepage_schema.SQL + attendance_schema.SQL + pettycash_schema.SQL + payments_schema.SQL
                         + coachpay_schema.SQL + competitions_schema.SQL + training_schema.SQL + privacy_schema.SQL
                         + donations_schema.SQL + workhours_schema.SQL + honours_schema.SQL
                         + assembly_schema.SQL + facilities_schema.SQL + qualifications_schema.SQL
                         + guides_schema.SQL
                         + memberarea_schema.SQL + badges_schema.SQL + docslink_schema.SQL,
                         vpn_schema.SQL]


def current_version(engine: Engine) -> int:
    with engine.connect() as conn:
        return int(conn.exec_driver_sql("PRAGMA user_version").scalar() or 0)


class SchemaError(RuntimeError):
    """This program cannot work with the database; the text says why and what to do (English, for the operator)."""


_COLUMNS = ("SELECT t.name, c.name FROM sqlite_master t JOIN pragma_table_info(t.name) c "
            "WHERE t.type = 'table' AND t.name NOT LIKE 'sqlite_%'")


# what else belongs to the schema: triggers and unique indexes guard the bookings, a table's text holds its CHECKs
_OBJECTS = "SELECT type, name, sql FROM sqlite_master WHERE sql IS NOT NULL AND name NOT LIKE 'sqlite_%'"


@functools.cache
def _expected() -> tuple[frozenset[tuple[str, str]], frozenset[tuple[str, str, str]]]:
    """Every column and object of the current schema: the migrations run on an empty database in memory (some
    milliseconds)."""
    conn = sqlite3.connect(":memory:")
    try:
        conn.create_collation("vh_fold", lambda a, b: (a > b) - (a < b))
        conn.create_function("vh_fold", 1, str, deterministic=True)
        for script in MIGRATIONS:
            conn.executescript(script)
        return frozenset(conn.execute(_COLUMNS)), _objects(conn.execute(_OBJECTS))
    finally:
        conn.close()


def _objects(rows: Iterable[Any]) -> frozenset[tuple[str, str, str]]:
    return frozenset((str(kind), str(name), " ".join(str(sql).split())) for kind, name, sql in rows)


def _missing(columns: Iterable[Any], objects: Iterable[Any]) -> list[str]:
    """Missing tables and columns; if there are none, the tables, indexes and triggers that are missing or differ."""
    want_columns, want_objects = _expected()
    found = {(str(t), str(c)) for t, c in columns}
    tables = {t for t, _ in found}
    if lacking := want_columns - found:
        return sorted({f"{t}.{c}" if t in tables else t for t, c in lacking})
    return sorted(f"{kind} {name}" for kind, name, _ in want_objects - _objects(objects))


def gaps(path: Path) -> list[str]:
    """Tables ("fee_run"), columns ("member.name") and other parts ("trigger …") that a database file (not open here)
    lacks although its version says it is current: made by a development state before 0.1.0, when the schema grew
    inside migration 1. [] for an older version, which is migrated."""
    conn = sqlite3.connect(sqlitefile.uri(path, "mode=rw"), uri=True)  # reads what is still in the WAL too
    try:
        if conn.execute("PRAGMA user_version").fetchone()[0] != len(MIGRATIONS):
            return []
        return _missing(conn.execute(_COLUMNS), conn.execute(_OBJECTS))
    finally:
        conn.close()


def check_complete(engine: Engine) -> None:
    """Refuse a database with gaps in one clear message, instead of failing on some pages only."""
    with engine.connect() as conn:
        missing = _missing(conn.exec_driver_sql(_COLUMNS), conn.exec_driver_sql(_OBJECTS))
    if missing:
        shown = ", ".join(missing[:5]) + (f" and {len(missing) - 5} more" if len(missing) > 5 else "")
        raise SchemaError(
            f"The database {engine.url.database} was made by an earlier development version of Vereinsheim and lacks "
            f"parts of this version ({shown}). Before 0.1.0 databases are not converted, so Vereinsheim does not "
            "start; nothing was changed. What to do: 1. start the version used so far again (image tag sha-<commit>); "
            "2. there make a backup and an export of the member list; 3. start this version with a new, empty data "
            "volume and import the list. See docs/ops/updates.md, \"When the new version refuses the database\".")


def migrate(engine: Engine) -> int:
    """Run the missing migrations; returns the version reached. A database newer than this program is refused, and one
    that says it is current but is not complete (`check_complete`)."""
    version = current_version(engine)
    if version > len(MIGRATIONS):
        raise SchemaError(
            f"The database has schema version {version}, this program knows up to {len(MIGRATIONS)}. "
            "Start the newer version of Vereinsheim or restore a backup."
        )
    if version == len(MIGRATIONS):
        check_complete(engine)
    for target, script in enumerate(MIGRATIONS[version:], start=version + 1):
        with engine.execution_options(sqlite_begin="IMMEDIATE").begin() as conn:
            for statement in statements(script):
                conn.exec_driver_sql(statement)
            conn.exec_driver_sql(f"PRAGMA user_version = {target}")
    return len(MIGRATIONS)


def statements(script: str) -> list[str]:
    """The statements of a script, split where SQLite itself says a statement is complete (so a semicolon inside a
    text literal or a trigger body does not cut it)."""
    out, current = [], ""
    for line in script.splitlines(keepends=True):
        current += line
        if sqlite3.complete_statement(current):
            out.append(current.strip())
            current = ""
    if current.strip():
        raise ValueError(f"incomplete SQL statement: {current.strip()[:60]}")
    return out
