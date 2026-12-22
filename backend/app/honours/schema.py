"""Tables of honours (module "honours"); appended to migration 1 until the first release, like the other modules'
(PLAN.md, checklist before 0.1.0). `models.py` mirrors them (tests/test_basics.py checks both agree).

- `ho_type`: a kind of honour (silver pin, gold pin, honorary member …), optionally for an anniversary of so many
  years (suggested on the list of anniversaries); `fee_exempt` offers to exempt the honoured member from fees
  (honorary members).
- `ho_honour`: a member honoured on a day, for an anniversary (`years`), a birthday or another reason; an
  anniversary of the same number of years and a birthday of the same age are honoured once (unique index).
"""

SQL = """
CREATE TABLE ho_type (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE COLLATE NOCASE,
    kind TEXT NOT NULL DEFAULT 'pin' CHECK (kind IN ('pin', 'honorary', 'other')),
    years INTEGER CHECK (years IS NULL OR years BETWEEN 1 AND 100),
    fee_exempt INTEGER NOT NULL DEFAULT 0,
    active INTEGER NOT NULL DEFAULT 1,
    sort INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL
);

CREATE TABLE ho_honour (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    member_id INTEGER NOT NULL REFERENCES member(id) ON DELETE CASCADE,
    type_id INTEGER NOT NULL REFERENCES ho_type(id) ON DELETE RESTRICT,
    occasion TEXT NOT NULL DEFAULT 'anniversary' CHECK (occasion IN ('anniversary', 'birthday', 'other')),
    years INTEGER CHECK (years IS NULL OR years BETWEEN 1 AND 150),
    honoured_on TEXT NOT NULL,
    reason TEXT NOT NULL DEFAULT '',
    created_by TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    CHECK (occasion = 'other' OR years IS NOT NULL)
);
CREATE INDEX ix_ho_honour_member ON ho_honour(member_id);
CREATE INDEX ix_ho_honour_day ON ho_honour(honoured_on);
CREATE UNIQUE INDEX ux_ho_honour_once ON ho_honour(member_id, occasion, years) WHERE occasion <> 'other';
"""
