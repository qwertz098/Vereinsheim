"""Tables of the attendance lists (module "attendance"); appended to migration 1 until the first release, like the
website's (PLAN.md, checklist before 0.1.0). `models.py` mirrors them."""

SQL = """
CREATE TABLE att_schedule (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    group_id INTEGER NOT NULL REFERENCES sport_group(id) ON DELETE CASCADE,
    weekday INTEGER NOT NULL,
    start_time TEXT NOT NULL,
    end_time TEXT NOT NULL,
    place TEXT NOT NULL DEFAULT '',
    valid_from TEXT NOT NULL,
    valid_until TEXT,
    created_at TEXT NOT NULL
);
CREATE INDEX ix_att_schedule_group ON att_schedule(group_id);

CREATE TABLE att_break (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    group_id INTEGER REFERENCES sport_group(id) ON DELETE CASCADE,
    first_day TEXT NOT NULL,
    last_day TEXT NOT NULL,
    label TEXT NOT NULL DEFAULT ''
);

CREATE TABLE att_session (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    group_id INTEGER NOT NULL REFERENCES sport_group(id) ON DELETE RESTRICT,
    schedule_id INTEGER REFERENCES att_schedule(id) ON DELETE SET NULL,
    day TEXT NOT NULL,
    start_time TEXT NOT NULL,
    end_time TEXT NOT NULL,
    place TEXT NOT NULL DEFAULT '',
    cancelled INTEGER NOT NULL DEFAULT 0,
    cancelled_by TEXT NOT NULL DEFAULT '',
    note TEXT NOT NULL DEFAULT '',
    client_key TEXT,
    created_by TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    UNIQUE (schedule_id, day),
    UNIQUE (group_id, client_key)
);
CREATE INDEX ix_att_session_group_day ON att_session(group_id, day);

CREATE TABLE att_entry (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id INTEGER NOT NULL REFERENCES att_session(id) ON DELETE CASCADE,
    member_id INTEGER REFERENCES member(id) ON DELETE SET NULL,
    role TEXT NOT NULL,
    status TEXT NOT NULL,
    recorded_by TEXT NOT NULL,
    recorded_at TEXT NOT NULL,
    UNIQUE (session_id, member_id)
);
CREATE INDEX ix_att_entry_member ON att_entry(member_id);

CREATE TABLE att_absence (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    member_id INTEGER NOT NULL REFERENCES member(id) ON DELETE CASCADE,
    group_id INTEGER NOT NULL REFERENCES sport_group(id) ON DELETE CASCADE,
    schedule_id INTEGER REFERENCES att_schedule(id) ON DELETE CASCADE,
    session_id INTEGER REFERENCES att_session(id) ON DELETE CASCADE,
    day TEXT NOT NULL,
    created_at TEXT NOT NULL,
    CHECK ((schedule_id IS NULL) <> (session_id IS NULL)),
    UNIQUE (member_id, schedule_id, day),
    UNIQUE (member_id, session_id)
);
CREATE INDEX ix_att_absence_group_day ON att_absence(group_id, day);
"""
