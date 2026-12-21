"""Tables of the coach payments (module "coachpay"); appended to migration 1 until the first release, like the other
modules' (PLAN.md, checklist before 0.1.0). `models.py` mirrors them.

Settlements are bookkeeping: items of a final run are never changed by the program (a run is cancelled as a whole,
with a reason); only the names of people deleted for good are anonymised once the run's own retention is over."""

SQL = """
CREATE TABLE cp_rate (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    scope TEXT NOT NULL CHECK (scope IN ('club', 'department', 'group', 'member')),
    scope_id INTEGER NOT NULL DEFAULT 0,
    role TEXT NOT NULL CHECK (role IN ('coach', 'helper')),
    unit TEXT NOT NULL CHECK (unit IN ('session', 'hour')),
    amount INTEGER NOT NULL CHECK (amount >= 0),
    valid_from TEXT NOT NULL,
    created_by TEXT NOT NULL,
    created_at TEXT NOT NULL,
    UNIQUE (scope, scope_id, role, valid_from)
);

CREATE TABLE cp_run (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    period_start TEXT NOT NULL,
    period_end TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'draft' CHECK (status IN ('draft', 'final', 'cancelled')),
    currency TEXT NOT NULL,
    total INTEGER NOT NULL DEFAULT 0,
    computed_at TEXT,
    created_by TEXT NOT NULL,
    created_at TEXT NOT NULL,
    finalized_at TEXT,
    finalized_by TEXT NOT NULL DEFAULT '',
    pay_on TEXT,
    message_id TEXT NOT NULL DEFAULT '',
    file_id INTEGER REFERENCES stored_file(id) ON DELETE RESTRICT,
    cancelled_at TEXT,
    cancelled_by TEXT NOT NULL DEFAULT '',
    cancel_reason TEXT NOT NULL DEFAULT '',
    downloaded_at TEXT,
    downloaded_by TEXT NOT NULL DEFAULT ''
);
CREATE INDEX ix_cp_run_period ON cp_run(period_start, period_end);

CREATE TABLE cp_item (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id INTEGER NOT NULL REFERENCES cp_run(id) ON DELETE CASCADE,
    member_id INTEGER REFERENCES member(id) ON DELETE SET NULL,
    name TEXT NOT NULL,
    sessions INTEGER NOT NULL DEFAULT 0,
    minutes INTEGER NOT NULL DEFAULT 0,
    earned INTEGER NOT NULL DEFAULT 0,
    corrections INTEGER NOT NULL DEFAULT 0,
    amount INTEGER NOT NULL DEFAULT 0,
    allowance TEXT NOT NULL DEFAULT '',
    allowance_year INTEGER,
    allowance_limit INTEGER,
    allowance_before INTEGER NOT NULL DEFAULT 0,
    lines TEXT NOT NULL DEFAULT '[]',
    fixes TEXT NOT NULL DEFAULT '[]',
    payee_name TEXT NOT NULL DEFAULT '',
    account_enc TEXT NOT NULL DEFAULT '',
    bic TEXT NOT NULL DEFAULT '',
    iban_hint TEXT NOT NULL DEFAULT '',
    end_to_end_id TEXT NOT NULL DEFAULT '',
    forgotten TEXT NOT NULL DEFAULT '{}',
    UNIQUE (run_id, member_id)
);
CREATE INDEX ix_cp_item_member ON cp_item(member_id);

CREATE TABLE cp_correction (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id INTEGER NOT NULL REFERENCES cp_run(id) ON DELETE CASCADE,
    member_id INTEGER REFERENCES member(id) ON DELETE SET NULL,
    amount INTEGER NOT NULL CHECK (amount <> 0),
    reason TEXT NOT NULL CHECK (length(reason) > 0),
    created_by TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE cp_confirmation (
    session_id INTEGER PRIMARY KEY REFERENCES att_session(id) ON DELETE CASCADE,
    state TEXT NOT NULL CHECK (state IN ('confirmed', 'rejected')),
    minutes INTEGER NOT NULL DEFAULT 0,
    leaders TEXT NOT NULL DEFAULT '[]',
    note TEXT NOT NULL DEFAULT '',
    decided_by TEXT NOT NULL,
    decided_at TEXT NOT NULL
);

CREATE TABLE cp_allowance (
    year INTEGER NOT NULL,
    kind TEXT NOT NULL CHECK (kind IN ('uel', 'ehrenamt')),
    amount INTEGER NOT NULL CHECK (amount >= 0),
    PRIMARY KEY (year, kind)
);

CREATE TABLE cp_person (
    member_id INTEGER PRIMARY KEY REFERENCES member(id) ON DELETE CASCADE,
    allowance TEXT NOT NULL DEFAULT 'uel' CHECK (allowance IN ('uel', 'ehrenamt', 'none'))
);

CREATE TABLE cp_declaration (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    member_id INTEGER REFERENCES member(id) ON DELETE SET NULL,
    year INTEGER NOT NULL,
    declared_on TEXT NOT NULL,
    file_id INTEGER REFERENCES stored_file(id) ON DELETE SET NULL,
    note TEXT NOT NULL DEFAULT '',
    recorded_by TEXT NOT NULL,
    recorded_at TEXT NOT NULL,
    keep_until TEXT,
    UNIQUE (member_id, year)
);
"""
