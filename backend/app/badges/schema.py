"""Tables of the Sports Badge, made by migration 2 and never changed here:
a change is a new entry in `app/migrations.py`.

- `bdg_result`: one try in one of the four areas, with the points the club read from the official table: 1 bronze,
  2 silver, 3 gold, 0 not enough yet. Several per area and year are fine; the best counts.
- `bdg_swim`: a proof of swimming.
- `bdg_award`: a badge given, one per person and year; earlier years can be entered by hand.
"""

SQL = """
CREATE TABLE bdg_result (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    member_id INTEGER NOT NULL REFERENCES member(id) ON DELETE CASCADE,
    day TEXT NOT NULL,
    area TEXT NOT NULL CHECK (area IN ('endurance', 'strength', 'speed', 'coordination')),
    discipline TEXT NOT NULL,
    result TEXT NOT NULL DEFAULT '',
    points INTEGER NOT NULL CHECK (points BETWEEN 0 AND 3),
    created_by TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL
);
CREATE INDEX ix_bdg_result_member ON bdg_result(member_id, day);
CREATE INDEX ix_bdg_result_day ON bdg_result(day);

CREATE TABLE bdg_swim (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    member_id INTEGER NOT NULL REFERENCES member(id) ON DELETE CASCADE,
    day TEXT NOT NULL,
    how TEXT NOT NULL DEFAULT '',
    created_by TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    UNIQUE (member_id, day)
);

CREATE TABLE bdg_award (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    member_id INTEGER NOT NULL REFERENCES member(id) ON DELETE CASCADE,
    year INTEGER NOT NULL,
    level TEXT NOT NULL CHECK (level IN ('bronze', 'silver', 'gold')),
    created_by TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    UNIQUE (member_id, year)
);
CREATE INDEX ix_bdg_award_year ON bdg_award(year);
"""
