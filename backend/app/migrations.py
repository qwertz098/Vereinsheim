"""Schema versions. Each entry brings the database from version i to i + 1 and runs in its own transaction.

Rules: never change a migration that has been released; add a new one. `models.py` mirrors the result, and
`tests/test_basics.py::test_schema_matches_models` checks that both agree. Migration 1 makes the core's tables,
migration 2 those of the modules; every change since is a migration of its own (decisions 2026-12-22), and
`tests/test_migrations.py` holds what 1 and 2 make.

Development states before that had all tables in migration 1. Such a database, when complete, is taken as version 2
(`_reached`); one with gaps is refused (`check_complete`).

Foreign keys are off while a migration runs and checked before it is committed (`_run`), so one may rebuild a table
(make the new one, copy, drop the old one, rename) without deleting what refers to its rows.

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
from .config import settings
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

# The tables of the modules, as they were when they became migration 2. They live with the modules
# (app/<module>/schema.py) and stay as they are: a change of a module's tables is a new entry in MIGRATIONS.
V2 = "".join(schema.SQL for schema in (
    homepage_schema, attendance_schema, pettycash_schema, payments_schema, coachpay_schema, competitions_schema,
    training_schema, privacy_schema, donations_schema, workhours_schema, honours_schema, assembly_schema,
    facilities_schema, qualifications_schema, guides_schema, memberarea_schema, badges_schema, docslink_schema))

# a signature drawn for one e-mail (membership_letter.py), until it is sent
V4 = """
CREATE TABLE message_signature (
    id INTEGER PRIMARY KEY,
    recipient_id INTEGER NOT NULL UNIQUE REFERENCES message_recipient(id) ON DELETE CASCADE,
    signature_enc TEXT NOT NULL
);
"""

# what waits for a release or a grace period before it goes out (releases.py)
V5 = """
CREATE TABLE release_hold (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id INTEGER REFERENCES fee_run(id) ON DELETE CASCADE,
    message_id INTEGER REFERENCES message(id) ON DELETE CASCADE,
    way TEXT NOT NULL CHECK (way IN ('delay', 'approval', 'both')),
    minutes INTEGER NOT NULL,
    state TEXT NOT NULL CHECK (state IN ('waiting', 'counting', 'released', 'withdrawn', 'failed')),
    created_at TEXT NOT NULL,
    created_by TEXT NOT NULL,
    user_id INTEGER REFERENCES admin_user(id) ON DELETE SET NULL,
    lang TEXT NOT NULL DEFAULT 'en',
    params TEXT NOT NULL DEFAULT '{}',
    approved_at TEXT,
    approved_by TEXT NOT NULL DEFAULT '',
    due_at TEXT,
    ended_at TEXT,
    ended_by TEXT NOT NULL DEFAULT '',
    error TEXT NOT NULL DEFAULT '',
    CHECK ((run_id IS NULL) <> (message_id IS NULL)),
    CHECK ((state = 'counting') = (due_at IS NOT NULL))
);
CREATE INDEX ix_release_hold_run ON release_hold(run_id);
CREATE INDEX ix_release_hold_message ON release_hold(message_id);
CREATE INDEX ix_release_hold_user ON release_hold(user_id);
CREATE UNIQUE INDEX ux_release_hold_run ON release_hold(run_id) WHERE state IN ('waiting', 'counting');
CREATE UNIQUE INDEX ux_release_hold_message ON release_hold(message_id) WHERE state IN ('waiting', 'counting');
"""

# attachments of dates (several each) and photos of a date's text (homepage), attachments of messages. The one
# attachment a date had before moves over; its column hp_event.attachment_file_id stays empty from here on.
V6 = """
CREATE TABLE hp_event_file (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    event_id INTEGER NOT NULL REFERENCES hp_event(id) ON DELETE CASCADE,
    file_id INTEGER NOT NULL UNIQUE REFERENCES stored_file(id) ON DELETE RESTRICT
);
CREATE INDEX ix_hp_event_file_event ON hp_event_file(event_id);
INSERT INTO hp_event_file (event_id, file_id)
    SELECT id, attachment_file_id FROM hp_event WHERE attachment_file_id IS NOT NULL ORDER BY id;
UPDATE hp_event SET attachment_file_id = NULL;

CREATE TABLE hp_event_photo (
    photo_id INTEGER PRIMARY KEY REFERENCES hp_photo(id) ON DELETE CASCADE,
    event_id INTEGER NOT NULL REFERENCES hp_event(id) ON DELETE CASCADE
);
CREATE INDEX ix_hp_event_photo_event ON hp_event_photo(event_id);

CREATE TABLE message_file (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    message_id INTEGER NOT NULL REFERENCES message(id) ON DELETE CASCADE,
    file_id INTEGER NOT NULL UNIQUE REFERENCES stored_file(id) ON DELETE RESTRICT,
    number INTEGER NOT NULL,
    UNIQUE (message_id, number)
);
"""

MIGRATIONS: list[str] = [V1, V2, vpn_schema.SQL, V4, V5, V6]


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
def _expected(version: int) -> tuple[frozenset[tuple[str, str]], frozenset[tuple[str, str, str]]]:
    """Every column and object of the schema at a version: its migrations run on an empty database in memory (some
    milliseconds)."""
    from . import db

    conn = sqlite3.connect(":memory:")
    try:
        db.register_functions(conn)
        for script in MIGRATIONS[:version]:
            conn.executescript(script)
        return frozenset(conn.execute(_COLUMNS)), _objects(conn.execute(_OBJECTS))
    finally:
        conn.close()


def _objects(rows: Iterable[Any]) -> frozenset[tuple[str, str, str]]:
    return frozenset((str(kind), str(name), " ".join(str(sql).split())) for kind, name, sql in rows)


def _reached(version: int, columns: Iterable[tuple[str, str]]) -> int:
    """The version a database is at. Development states had the modules' tables in migration 1 already: with any of
    them, version 1 means 2."""
    if version != 1:
        return version
    modules = {t for t, _ in _expected(2)[0]} - {t for t, _ in _expected(1)[0]}
    return 2 if any(t in modules for t, _ in columns) else 1


def _missing(version: int, columns: Iterable[tuple[str, str]], objects: Iterable[Any]) -> list[str]:
    """What a database at this version lacks: tables and columns; if there are none, the tables, indexes and triggers
    that are missing or differ."""
    want_columns, want_objects = _expected(version)
    found = set(columns)
    if version == 0 and found:
        return ["its version number"]  # tables, but no migration made them
    tables = {t for t, _ in found}
    if lacking := want_columns - found:
        return sorted({f"{t}.{c}" if t in tables else t for t, c in lacking})
    return sorted(f"{kind} {name}" for kind, name, _ in want_objects - _objects(objects))


def _pairs(rows: Iterable[Any]) -> list[tuple[str, str]]:
    return [(str(t), str(c)) for t, c in rows]


def gaps(path: Path) -> list[str]:
    """Tables ("fee_run"), columns ("member.name") and other parts ("trigger …") that a database file (not open here)
    lacks although its version says it has them: made by a development state before 0.1.0, when the schema grew inside
    migration 1. [] for a newer version than this program knows."""
    conn = sqlite3.connect(sqlitefile.uri(path, "mode=rw"), uri=True)  # reads what is still in the WAL too
    try:
        version = int(conn.execute("PRAGMA user_version").fetchone()[0])
        if version > len(MIGRATIONS):
            return []
        columns = _pairs(conn.execute(_COLUMNS))
        return _missing(_reached(version, columns), columns, conn.execute(_OBJECTS))
    finally:
        conn.close()


def _refusal(database: str, missing: str, *, development: bool) -> str:
    local = settings().local
    if not development:
        return (f"{database} is damaged or was changed by another program: it lacks parts that its version has "
                f"({missing}). Vereinsheim does not start; nothing was changed. What to do: put the newest backup in "
                "its place. See " + ("docs/ops/desktop.md." if local else "docs/ops/data.md."))
    return (f"{database} was made by an earlier development version of Vereinsheim and lacks parts of this version "
            f"({missing}). Such databases from before 0.1.0 are not converted, so Vereinsheim does not start; nothing "
            "was changed. What to do: " + (
                "1. install the version used so far again; 2. there make a backup and an export of the member list; "
                "3. close Vereinsheim, rename the data folder, install this version and import the list. "
                'See docs/ops/desktop.md, "Updates".' if local else
                "1. start the version used so far again (image tag sha-<commit>); 2. there make a backup and an export "
                "of the member list; 3. start this version with a new, empty data volume and import the list. "
                'See docs/ops/updates.md, "When the new version refuses the database".'))


def check_complete(engine: Engine) -> int:
    """The version a database is at (`_reached`). One with gaps is refused in one clear message, instead of failing in
    a migration or on some pages only."""
    with engine.connect() as conn:
        stored = int(conn.exec_driver_sql("PRAGMA user_version").scalar() or 0)
        columns = _pairs(conn.exec_driver_sql(_COLUMNS))
        version = _reached(stored, columns)
        missing = _missing(version, columns, conn.exec_driver_sql(_OBJECTS))
    if missing:
        shown = ", ".join(missing[:5]) + (f" and {len(missing) - 5} more" if len(missing) > 5 else "")
        raise SchemaError(_refusal(f"The database {engine.url.database}", shown, development=stored == 1))
    return version


def _run(engine: Engine, target: int, script: str) -> None:
    """One migration in its own transaction. Foreign keys can only be switched outside of it: with them on, dropping a
    table to rebuild it would delete or empty the rows that refer to it."""
    raw = engine.raw_connection()
    try:
        cur = raw.cursor()
        cur.execute("PRAGMA query_only = OFF")
        cur.execute("PRAGMA foreign_keys = OFF")
        cur.execute("BEGIN IMMEDIATE")
        try:
            if cur.execute("PRAGMA user_version").fetchone()[0] < target:  # else another process was faster
                before = set(cur.execute("PRAGMA foreign_key_check").fetchall())
                for statement in statements(script):
                    cur.execute(statement)
                if broken := set(cur.execute("PRAGMA foreign_key_check").fetchall()) - before:
                    raise SchemaError(f"Migration {target} would leave references without their row "
                                      f"({', '.join(sorted({str(b[0]) for b in broken}))}); nothing was changed.")
                cur.execute(f"PRAGMA user_version = {target}")
            cur.execute("COMMIT")
        except BaseException:
            raw.rollback()
            raise
        finally:
            cur.execute("PRAGMA foreign_keys = ON")
    finally:
        raw.close()


def migrate(engine: Engine) -> int:
    """Run the missing migrations; returns the version reached. A database newer than this program is refused, and one
    that is not what its version says (`check_complete`)."""
    stored = current_version(engine)
    if stored > len(MIGRATIONS):
        raise SchemaError(
            f"The database has schema version {stored}, this program knows up to {len(MIGRATIONS)}. "
            "Start the newer version of Vereinsheim or restore a backup."
        )
    version = check_complete(engine)
    if version != stored:  # a complete development state: nothing to change but its number
        with engine.execution_options(sqlite_begin="IMMEDIATE").begin() as conn:
            if conn.exec_driver_sql("PRAGMA user_version").scalar() == stored:
                conn.exec_driver_sql(f"PRAGMA user_version = {version}")
    for target, script in enumerate(MIGRATIONS[version:], start=version + 1):
        _run(engine, target, script)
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
