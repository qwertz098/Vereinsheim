"""Tables of the petty cash, made by migration 2 and never changed here:
a change is a new entry in `app/migrations.py`; kept here so the module stays in one place.
`models.py` mirrors it (tests/test_basics.py checks both agree).

Entries are vouchers of the club's books: the database itself refuses to delete one or to change what it booked
(box, number, day, direction, amount, kind, reversal, when it was booked and until when it may be changed); a receipt
is never taken off an entry, and replaced only while the entry may be changed; corrections are reversal entries
(decisions 2026-12-21). Cash counts and the history of changes are never changed or deleted either; a box's opening
balance and day are fixed once it has an entry or a count, and its numbers only grow. `PRAGMA recursive_triggers`
is on (db.py), so `REPLACE INTO` (a delete and an insert) meets the delete triggers too. Restoring an older backup
puts the whole database back, the book included (the guide says so)."""


SQL = """
CREATE TABLE pc_box (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE COLLATE NOCASE,
    department_id INTEGER REFERENCES department(id) ON DELETE SET NULL,
    opening_balance INTEGER NOT NULL DEFAULT 0 CHECK (opening_balance >= 0),
    opening_on TEXT NOT NULL,
    allow_negative INTEGER NOT NULL DEFAULT 0,
    closed_on TEXT,
    note TEXT NOT NULL DEFAULT '',
    next_number INTEGER NOT NULL DEFAULT 1 CHECK (next_number >= 1),
    created_at TEXT NOT NULL
);

CREATE TABLE pc_keeper (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    box_id INTEGER NOT NULL REFERENCES pc_box(id) ON DELETE CASCADE,
    admin_user_id INTEGER REFERENCES admin_user(id) ON DELETE CASCADE,
    member_id INTEGER REFERENCES member(id) ON DELETE CASCADE,
    created_at TEXT NOT NULL,
    CHECK ((admin_user_id IS NULL) <> (member_id IS NULL))
);
CREATE INDEX ix_pc_keeper_box ON pc_keeper(box_id);
CREATE INDEX ix_pc_keeper_user ON pc_keeper(admin_user_id);
CREATE INDEX ix_pc_keeper_member ON pc_keeper(member_id);
CREATE UNIQUE INDEX ux_pc_keeper_user ON pc_keeper(box_id, admin_user_id);
CREATE UNIQUE INDEX ux_pc_keeper_member ON pc_keeper(box_id, member_id);

CREATE TABLE pc_category (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE COLLATE NOCASE,
    kind TEXT NOT NULL DEFAULT 'both' CHECK (kind IN ('income', 'expense', 'both')),
    active INTEGER NOT NULL DEFAULT 1,
    sort INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL
);

CREATE TABLE pc_entry (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    box_id INTEGER NOT NULL REFERENCES pc_box(id) ON DELETE RESTRICT,
    number INTEGER NOT NULL,
    label TEXT NOT NULL DEFAULT '',
    day TEXT NOT NULL,
    direction TEXT NOT NULL CHECK (direction IN ('in', 'out')),
    amount INTEGER NOT NULL CHECK (amount > 0),
    kind TEXT NOT NULL DEFAULT 'booking' CHECK (kind IN ('booking', 'bank', 'transfer', 'difference', 'reversal')),
    text TEXT NOT NULL DEFAULT '',
    category_id INTEGER REFERENCES pc_category(id) ON DELETE RESTRICT,
    receipt_file_id INTEGER REFERENCES stored_file(id) ON DELETE RESTRICT,
    reverses_id INTEGER UNIQUE REFERENCES pc_entry(id) ON DELETE RESTRICT,
    peer_id INTEGER REFERENCES pc_entry(id) ON DELETE SET NULL,
    created_by TEXT NOT NULL DEFAULT '',
    created_by_user_id INTEGER REFERENCES admin_user(id) ON DELETE SET NULL,
    created_at TEXT NOT NULL,
    editable_until TEXT NOT NULL DEFAULT ''
);
CREATE UNIQUE INDEX ux_pc_entry_number ON pc_entry(box_id, number);
CREATE INDEX ix_pc_entry_day ON pc_entry(box_id, day);

CREATE TRIGGER pc_entry_no_delete BEFORE DELETE ON pc_entry
BEGIN
    SELECT RAISE(ABORT, 'petty cash entries are never deleted; book a reversal');
END;

CREATE TRIGGER pc_entry_fixed BEFORE UPDATE OF box_id, number, label, day, direction, amount, kind, reverses_id,
    created_at, editable_until ON pc_entry
WHEN NEW.box_id IS NOT OLD.box_id OR NEW.number IS NOT OLD.number OR NEW.day IS NOT OLD.day
    OR NEW.direction IS NOT OLD.direction OR NEW.amount IS NOT OLD.amount OR NEW.kind IS NOT OLD.kind
    OR NEW.reverses_id IS NOT OLD.reverses_id OR NEW.created_at IS NOT OLD.created_at
    OR NEW.editable_until IS NOT OLD.editable_until OR NEW.label IS NOT OLD.label
BEGIN
    SELECT RAISE(ABORT, 'a booked petty cash entry is not changed; book a reversal');
END;

CREATE TRIGGER pc_entry_receipt_kept BEFORE UPDATE OF receipt_file_id ON pc_entry
WHEN OLD.receipt_file_id IS NOT NULL AND NEW.receipt_file_id IS NOT OLD.receipt_file_id
    AND (NEW.receipt_file_id IS NULL OR strftime('%Y-%m-%dT%H:%M:%S+00:00', 'now') >= OLD.editable_until)
BEGIN
    SELECT RAISE(ABORT, 'the receipt of a petty cash entry is kept');
END;

CREATE TABLE pc_entry_change (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    entry_id INTEGER NOT NULL REFERENCES pc_entry(id) ON DELETE RESTRICT,
    field TEXT NOT NULL CHECK (field IN ('text', 'category', 'receipt')),
    old_value TEXT NOT NULL DEFAULT '',
    new_value TEXT NOT NULL DEFAULT '',
    changed_by TEXT NOT NULL DEFAULT '',
    changed_at TEXT NOT NULL
);
CREATE INDEX ix_pc_entry_change_entry ON pc_entry_change(entry_id);

CREATE TRIGGER pc_entry_change_kept BEFORE UPDATE ON pc_entry_change
BEGIN
    SELECT RAISE(ABORT, 'the history of a petty cash entry is not changed');
END;

CREATE TRIGGER pc_entry_change_no_delete BEFORE DELETE ON pc_entry_change
BEGIN
    SELECT RAISE(ABORT, 'the history of a petty cash entry is not deleted');
END;

CREATE TABLE pc_count (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    box_id INTEGER NOT NULL REFERENCES pc_box(id) ON DELETE RESTRICT,
    day TEXT NOT NULL,
    counted INTEGER NOT NULL CHECK (counted >= 0),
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

CREATE TRIGGER pc_count_no_delete BEFORE DELETE ON pc_count
BEGIN
    SELECT RAISE(ABORT, 'cash counts are never deleted');
END;

CREATE TRIGGER pc_count_fixed BEFORE UPDATE ON pc_count
BEGIN
    SELECT RAISE(ABORT, 'a cash count is not changed; count again');
END;

-- files asked for (cash book as Excel/CSV/PDF, receipts as ZIP): made by a background job, stored temporary and
-- encrypted, fetched once by who asked, gone after an hour (reports.py)
CREATE TABLE pc_download (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    actor TEXT NOT NULL,
    kind TEXT NOT NULL,
    lang TEXT NOT NULL DEFAULT 'en',
    params TEXT NOT NULL DEFAULT '{}',
    file_id INTEGER REFERENCES stored_file(id) ON DELETE SET NULL,
    created_at TEXT NOT NULL
);

CREATE TRIGGER pc_box_opening_fixed BEFORE UPDATE OF opening_balance, opening_on ON pc_box
WHEN (NEW.opening_balance IS NOT OLD.opening_balance OR NEW.opening_on IS NOT OLD.opening_on)
    AND (EXISTS (SELECT 1 FROM pc_entry WHERE box_id = OLD.id) OR EXISTS (SELECT 1 FROM pc_count WHERE box_id = OLD.id))
BEGIN
    SELECT RAISE(ABORT, 'the opening balance of a cash box with entries or counts is not changed');
END;

CREATE TRIGGER pc_box_numbers_grow BEFORE UPDATE OF next_number ON pc_box
WHEN NEW.next_number < OLD.next_number
BEGIN
    SELECT RAISE(ABORT, 'the numbers of a cash box only grow');
END;
"""
