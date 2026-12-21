"""Tables of the module "facilities" (halls, pitches, rooms; bookings; inventory; keys); appended to migration 1 until
the first release, like the other modules' (PLAN.md, checklist before 0.1.0). `models.py` mirrors them.

- `fac_facility`: a hall, pitch, room or lane; a part of one (a third of a hall) has `parent_id`. A part that spans
  others of the same parent (the left two thirds) lists them in `covers` (JSON ids); two facilities overlap when
  the parts they take up share one (`rules.footprint`). Opening hours are JSON per weekday.
- `fac_closure`: days a facility (or every facility, `facility_id` empty) is closed; kind "holiday" rows are the
  school holidays of a federal state (`state`), which close the facilities marked `holiday_closed` when the club's
  state is that one (setting).
- `fac_schedule_link`: the facility of an attendance schedule (the schedule's place text stays; without a link the
  place is matched to a facility by name).
- `fac_booking`: a single or weekly booking (match, event, external renter, extra training) or a coach's request;
  `fac_booking_skip`: single days taken out of a recurring booking.
- `fac_item`, `fac_lending`, `fac_item_note`: inventory (single items and stock with a quantity), lending to members
  or groups with due day and return, damage and loss notes.
- `fac_key`, `fac_key_issue`: keys and who holds them (signature on issue and return as strokes).
- `fac_download`: a file of the inventory made in the background, fetched once (temporary, like competitions').

A deleted member's lendings and key records stay without the person (`member_id` empty, `forgotten` set).
"""

SQL = """
CREATE TABLE fac_facility (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    parent_id INTEGER REFERENCES fac_facility(id) ON DELETE RESTRICT,
    name TEXT NOT NULL,
    kind TEXT NOT NULL DEFAULT 'hall' CHECK (kind IN ('hall', 'pitch', 'room', 'lane', 'part', 'other')),
    owner TEXT NOT NULL DEFAULT 'own' CHECK (owner IN ('own', 'municipal', 'other')),
    capacity INTEGER CHECK (capacity IS NULL OR capacity >= 0),
    address TEXT NOT NULL DEFAULT '',
    covers TEXT NOT NULL DEFAULT '[]',
    hours TEXT NOT NULL DEFAULT '{}',
    holiday_closed INTEGER NOT NULL DEFAULT 0,
    public INTEGER NOT NULL DEFAULT 0,
    note TEXT NOT NULL DEFAULT '',
    sort INTEGER NOT NULL DEFAULT 0,
    active INTEGER NOT NULL DEFAULT 1,
    feed_hash TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE INDEX ix_fac_facility_parent ON fac_facility(parent_id);

CREATE TABLE fac_closure (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    facility_id INTEGER REFERENCES fac_facility(id) ON DELETE CASCADE,
    kind TEXT NOT NULL DEFAULT 'closure' CHECK (kind IN ('closure', 'holiday')),
    state TEXT NOT NULL DEFAULT '',
    first_day TEXT NOT NULL,
    last_day TEXT NOT NULL,
    label TEXT NOT NULL DEFAULT '',
    CHECK (first_day <= last_day)
);
CREATE INDEX ix_fac_closure_days ON fac_closure(last_day, first_day);

CREATE TABLE fac_schedule_link (
    schedule_id INTEGER PRIMARY KEY REFERENCES att_schedule(id) ON DELETE CASCADE,
    facility_id INTEGER NOT NULL REFERENCES fac_facility(id) ON DELETE CASCADE
);

CREATE TABLE fac_booking (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    facility_id INTEGER NOT NULL REFERENCES fac_facility(id) ON DELETE RESTRICT,
    title TEXT NOT NULL,
    kind TEXT NOT NULL DEFAULT 'event' CHECK (kind IN ('match', 'event', 'rental', 'training', 'other')),
    group_id INTEGER REFERENCES sport_group(id) ON DELETE SET NULL,
    renter TEXT NOT NULL DEFAULT '',
    contact TEXT NOT NULL DEFAULT '',
    first_day TEXT NOT NULL,
    last_day TEXT NOT NULL,
    start_time TEXT NOT NULL,
    end_time TEXT NOT NULL,
    repeat TEXT NOT NULL DEFAULT 'none' CHECK (repeat IN ('none', 'weekly', 'biweekly')),
    skip_closed INTEGER NOT NULL DEFAULT 1,
    status TEXT NOT NULL DEFAULT 'approved' CHECK (status IN ('requested', 'approved', 'declined', 'cancelled')),
    member_id INTEGER REFERENCES member(id) ON DELETE SET NULL,
    requested_by TEXT NOT NULL DEFAULT '',
    decided_by TEXT NOT NULL DEFAULT '',
    decided_at TEXT,
    reason TEXT NOT NULL DEFAULT '',
    note TEXT NOT NULL DEFAULT '',
    created_by TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    CHECK (first_day <= last_day),
    CHECK (start_time < end_time)
);
CREATE INDEX ix_fac_booking_days ON fac_booking(last_day, first_day);
CREATE INDEX ix_fac_booking_member ON fac_booking(member_id);

CREATE TABLE fac_booking_skip (
    booking_id INTEGER NOT NULL REFERENCES fac_booking(id) ON DELETE CASCADE,
    day TEXT NOT NULL,
    PRIMARY KEY (booking_id, day)
);

CREATE TABLE fac_item (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    category TEXT NOT NULL DEFAULT '',
    number TEXT NOT NULL DEFAULT '',
    facility_id INTEGER REFERENCES fac_facility(id) ON DELETE SET NULL,
    location TEXT NOT NULL DEFAULT '',
    department_id INTEGER REFERENCES department(id) ON DELETE SET NULL,
    value INTEGER CHECK (value IS NULL OR value >= 0),
    purchase_date TEXT,
    condition TEXT NOT NULL DEFAULT 'good'
        CHECK (condition IN ('new', 'good', 'worn', 'damaged', 'lost', 'retired')),
    stock INTEGER NOT NULL DEFAULT 0,
    quantity INTEGER NOT NULL DEFAULT 1 CHECK (quantity >= 0),
    note TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE UNIQUE INDEX ux_fac_item_number ON fac_item(number COLLATE NOCASE) WHERE number <> '';

CREATE TABLE fac_lending (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    item_id INTEGER NOT NULL REFERENCES fac_item(id) ON DELETE CASCADE,
    quantity INTEGER NOT NULL DEFAULT 1 CHECK (quantity >= 1),
    member_id INTEGER REFERENCES member(id) ON DELETE SET NULL,
    group_id INTEGER REFERENCES sport_group(id) ON DELETE SET NULL,
    forgotten INTEGER NOT NULL DEFAULT 0,
    lent_on TEXT NOT NULL,
    due_on TEXT,
    returned_on TEXT,
    missing INTEGER NOT NULL DEFAULT 0 CHECK (missing >= 0),
    lent_by TEXT NOT NULL,
    returned_by TEXT NOT NULL DEFAULT '',
    note TEXT NOT NULL DEFAULT '',
    reminded_on TEXT,
    reminders INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL
);
CREATE INDEX ix_fac_lending_item ON fac_lending(item_id);
CREATE INDEX ix_fac_lending_member ON fac_lending(member_id);

CREATE TABLE fac_item_note (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    item_id INTEGER NOT NULL REFERENCES fac_item(id) ON DELETE CASCADE,
    lending_id INTEGER REFERENCES fac_lending(id) ON DELETE SET NULL,
    kind TEXT NOT NULL CHECK (kind IN ('damage', 'loss', 'repair', 'note')),
    quantity INTEGER NOT NULL DEFAULT 0 CHECK (quantity >= 0),
    day TEXT NOT NULL,
    text TEXT NOT NULL DEFAULT '',
    created_by TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE INDEX ix_fac_item_note_item ON fac_item_note(item_id);

CREATE TABLE fac_key (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    number TEXT NOT NULL UNIQUE COLLATE NOCASE,
    doors TEXT NOT NULL DEFAULT '',
    facility_id INTEGER REFERENCES fac_facility(id) ON DELETE SET NULL,
    deposit INTEGER CHECK (deposit IS NULL OR deposit >= 0),
    state TEXT NOT NULL DEFAULT 'active' CHECK (state IN ('active', 'lost', 'retired')),
    note TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE fac_key_issue (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    key_id INTEGER NOT NULL REFERENCES fac_key(id) ON DELETE CASCADE,
    member_id INTEGER REFERENCES member(id) ON DELETE SET NULL,
    forgotten INTEGER NOT NULL DEFAULT 0,
    issued_on TEXT NOT NULL,
    issued_by TEXT NOT NULL,
    issue_signature TEXT NOT NULL DEFAULT '',
    deposit INTEGER CHECK (deposit IS NULL OR deposit >= 0),
    deposit_paid INTEGER NOT NULL DEFAULT 0,
    returned_on TEXT,
    returned_by TEXT NOT NULL DEFAULT '',
    return_signature TEXT NOT NULL DEFAULT '',
    deposit_back INTEGER NOT NULL DEFAULT 0,
    lost_on TEXT,
    note TEXT NOT NULL DEFAULT '',
    reminded_on TEXT,
    created_at TEXT NOT NULL
);
CREATE UNIQUE INDEX ux_fac_key_issue_open ON fac_key_issue(key_id) WHERE returned_on IS NULL AND lost_on IS NULL;
CREATE INDEX ix_fac_key_issue_member ON fac_key_issue(member_id);

CREATE TABLE fac_download (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    actor TEXT NOT NULL,
    lang TEXT NOT NULL DEFAULT 'en',
    params TEXT NOT NULL DEFAULT '{}',
    file_id INTEGER REFERENCES stored_file(id) ON DELETE SET NULL,
    created_at TEXT NOT NULL
);
"""
