"""Tables of the petty cash. Part of migration 1 until the first release (decisions 2026-12-20), like the website's;
kept here so the module stays in one place. `models.py` mirrors it (tests/test_basics.py checks both agree).

Entries are vouchers of the club's books: the database itself refuses to delete one or to change what it booked
(box, number, day, direction, amount, kind, reversal); corrections are reversal entries (decisions 2026-12-21)."""

SQL = """
CREATE TABLE pc_box (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE COLLATE NOCASE,
    department_id INTEGER REFERENCES department(id) ON DELETE SET NULL,
    opening_balance INTEGER NOT NULL DEFAULT 0,
    opening_on TEXT NOT NULL,
    allow_negative INTEGER NOT NULL DEFAULT 0,
    closed_on TEXT,
    note TEXT NOT NULL DEFAULT '',
    next_number INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL
);

CREATE TABLE pc_keeper (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    box_id INTEGER NOT NULL REFERENCES pc_box(id) ON DELETE CASCADE,
    admin_user_id INTEGER REFERENCES admin_user(id) ON DELETE CASCADE,
    member_id INTEGER REFERENCES member(id) ON DELETE CASCADE,
    created_at TEXT NOT NULL
);
CREATE INDEX ix_pc_keeper_box ON pc_keeper(box_id);
CREATE INDEX ix_pc_keeper_user ON pc_keeper(admin_user_id);
CREATE INDEX ix_pc_keeper_member ON pc_keeper(member_id);

CREATE TABLE pc_category (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE COLLATE NOCASE,
    kind TEXT NOT NULL DEFAULT 'both',
    active INTEGER NOT NULL DEFAULT 1,
    sort INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL
);

CREATE TABLE pc_entry (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    box_id INTEGER NOT NULL REFERENCES pc_box(id) ON DELETE RESTRICT,
    number INTEGER NOT NULL,
    day TEXT NOT NULL,
    direction TEXT NOT NULL,
    amount INTEGER NOT NULL,
    kind TEXT NOT NULL DEFAULT 'booking',
    text TEXT NOT NULL DEFAULT '',
    category_id INTEGER REFERENCES pc_category(id) ON DELETE RESTRICT,
    receipt_file_id INTEGER REFERENCES stored_file(id) ON DELETE RESTRICT,
    reverses_id INTEGER UNIQUE REFERENCES pc_entry(id) ON DELETE RESTRICT,
    peer_id INTEGER REFERENCES pc_entry(id) ON DELETE SET NULL,
    created_by TEXT NOT NULL DEFAULT '',
    created_by_user_id INTEGER REFERENCES admin_user(id) ON DELETE SET NULL,
    created_at TEXT NOT NULL
);
CREATE UNIQUE INDEX ux_pc_entry_number ON pc_entry(box_id, number);
CREATE INDEX ix_pc_entry_day ON pc_entry(box_id, day);

CREATE TRIGGER pc_entry_no_delete BEFORE DELETE ON pc_entry
BEGIN
    SELECT RAISE(ABORT, 'petty cash entries are never deleted; book a reversal');
END;

CREATE TRIGGER pc_entry_fixed BEFORE UPDATE OF box_id, number, day, direction, amount, kind, reverses_id ON pc_entry
WHEN NEW.box_id IS NOT OLD.box_id OR NEW.number IS NOT OLD.number OR NEW.day IS NOT OLD.day
    OR NEW.direction IS NOT OLD.direction OR NEW.amount IS NOT OLD.amount OR NEW.kind IS NOT OLD.kind
    OR NEW.reverses_id IS NOT OLD.reverses_id
BEGIN
    SELECT RAISE(ABORT, 'a booked petty cash entry is not changed; book a reversal');
END;

CREATE TABLE pc_count (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    box_id INTEGER NOT NULL REFERENCES pc_box(id) ON DELETE RESTRICT,
    day TEXT NOT NULL,
    counted INTEGER NOT NULL,
    book INTEGER NOT NULL,
    difference INTEGER NOT NULL DEFAULT 0,
    entry_id INTEGER REFERENCES pc_entry(id) ON DELETE SET NULL,
    upto_number INTEGER NOT NULL DEFAULT 0,
    counted_by TEXT NOT NULL DEFAULT '',
    note TEXT NOT NULL DEFAULT '',
    created_by TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL
);
CREATE INDEX ix_pc_count_box ON pc_count(box_id);
"""
