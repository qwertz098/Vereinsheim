"""Tables of competitions (module "competitions"); appended to migration 1 until the first release, like the other
modules' (PLAN.md, checklist before 0.1.0). `models.py` mirrors them (tests/test_basics.py checks both agree).

- `comp_discipline`: what is measured (a 100 m run in seconds, a floor routine in points, a long jump in metres, a
  tournament by place only) and which way is better.
- `comp_event`: a competition on one or more days, optionally for a department or group, optionally linked to one date
  of the website's calendar (`hp_event_id` is unique: a date is never linked twice).
- `comp_team`, `comp_team_member`: a team at one event (a group or put together for the day).
- `comp_entry`: one start of a member or a team in a discipline: state, place, measured value (an integer in
  thousandths of the unit: milliseconds, millimetres, thousandths of a point; below zero only in a discipline that
  allows it), age class, entry fee (informational,
  minor units of the club's currency). `comp_download`: a file of results made in the background, fetched once
  (temporary, like the petty cash's). A deleted member's entries stay without the person (`member_id` empty,
  `forgotten` set), so results, medal counts and club records keep their history (decisions 2026-12-21).
"""

SQL = """
CREATE TABLE comp_discipline (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE COLLATE NOCASE,
    measure TEXT NOT NULL DEFAULT 'time' CHECK (measure IN ('time', 'distance', 'points', 'number', 'place')),
    unit TEXT NOT NULL DEFAULT '',
    decimals INTEGER NOT NULL DEFAULT 2 CHECK (decimals BETWEEN 0 AND 3),
    better TEXT NOT NULL DEFAULT 'lower' CHECK (better IN ('lower', 'higher')),
    allow_negative INTEGER NOT NULL DEFAULT 0,
    team INTEGER NOT NULL DEFAULT 0,
    department_id INTEGER REFERENCES department(id) ON DELETE SET NULL,
    active INTEGER NOT NULL DEFAULT 1,
    sort INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL
);

CREATE TABLE comp_event (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    start_date TEXT NOT NULL,
    end_date TEXT,
    place TEXT NOT NULL DEFAULT '',
    kind TEXT NOT NULL DEFAULT '',
    level TEXT NOT NULL DEFAULT '',
    department_id INTEGER REFERENCES department(id) ON DELETE SET NULL,
    group_id INTEGER REFERENCES sport_group(id) ON DELETE SET NULL,
    hp_event_id INTEGER UNIQUE REFERENCES hp_event(id) ON DELETE SET NULL,
    results_public INTEGER NOT NULL DEFAULT 0,
    note TEXT NOT NULL DEFAULT '',
    created_by TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    CHECK (end_date IS NULL OR end_date >= start_date)
);
CREATE INDEX ix_comp_event_start ON comp_event(start_date);
CREATE INDEX ix_comp_event_group ON comp_event(group_id);

CREATE TABLE comp_team (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    event_id INTEGER NOT NULL REFERENCES comp_event(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    group_id INTEGER REFERENCES sport_group(id) ON DELETE SET NULL,
    created_at TEXT NOT NULL
);
CREATE INDEX ix_comp_team_event ON comp_team(event_id);

CREATE TABLE comp_team_member (
    team_id INTEGER NOT NULL REFERENCES comp_team(id) ON DELETE CASCADE,
    member_id INTEGER NOT NULL REFERENCES member(id) ON DELETE CASCADE,
    PRIMARY KEY (team_id, member_id)
);
CREATE INDEX ix_comp_team_member_member ON comp_team_member(member_id);

CREATE TABLE comp_entry (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    event_id INTEGER NOT NULL REFERENCES comp_event(id) ON DELETE CASCADE,
    member_id INTEGER REFERENCES member(id) ON DELETE SET NULL,
    team_id INTEGER REFERENCES comp_team(id) ON DELETE CASCADE,
    forgotten INTEGER NOT NULL DEFAULT 0,
    discipline_id INTEGER REFERENCES comp_discipline(id) ON DELETE RESTRICT,
    category TEXT NOT NULL DEFAULT '',
    age_class TEXT NOT NULL DEFAULT '',
    age_class_by_hand INTEGER NOT NULL DEFAULT 0,
    state TEXT NOT NULL DEFAULT 'planned'
        CHECK (state IN ('planned', 'registered', 'started', 'dns', 'dsq')),
    place INTEGER CHECK (place IS NULL OR place >= 1),
    value INTEGER,
    fee INTEGER CHECK (fee IS NULL OR fee >= 0),
    note TEXT NOT NULL DEFAULT '',
    created_by TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    CHECK ((member_id IS NULL) OR (team_id IS NULL)),
    CHECK (member_id IS NOT NULL OR team_id IS NOT NULL OR forgotten = 1)
);
CREATE INDEX ix_comp_entry_event ON comp_entry(event_id);
CREATE INDEX ix_comp_entry_member ON comp_entry(member_id);
CREATE INDEX ix_comp_entry_discipline ON comp_entry(discipline_id);

CREATE TABLE comp_download (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    actor TEXT NOT NULL,
    lang TEXT NOT NULL DEFAULT 'en',
    params TEXT NOT NULL DEFAULT '{}',
    file_id INTEGER REFERENCES stored_file(id) ON DELETE SET NULL,
    created_at TEXT NOT NULL
);
"""
