"""Tables of the guided procedures (core), made by migration 2 and never changed here:
a change is a new entry in `app/migrations.py`.
`models.py` mirrors them (tests/test_basics.py checks both agree).

- `guide_run`: a procedure under way or finished. `marks`: JSON, step -> {state, by, on} for what a person ticked or
  skipped; what the data shows by itself is worked out on every read (steps.py). `groups`: JSON, group id ->
  {first, role, last, afterwards} of the groups handed over or taken on in this run, with what it did to the new
  person's memberships (`made`: entered one; `cut`: {until} an earlier one had before), so that days can be
  corrected. The first set-up exists once.
- `guide_person`: the members a run is about, on the leaving or the joining side. A run is a working aid, no record:
  a member archived or deleted for good leaves it, and a run about a single coach goes with them (admin.py).
"""

SQL = """
CREATE TABLE guide_run (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    kind TEXT NOT NULL CHECK (kind IN ('setup', 'coach_new', 'coach_change', 'board_change')),
    marks TEXT NOT NULL DEFAULT '{}',
    groups TEXT NOT NULL DEFAULT '{}',
    created_by TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    finished_on TEXT
);
CREATE UNIQUE INDEX ux_guide_run_setup ON guide_run(kind) WHERE kind = 'setup';

CREATE TABLE guide_person (
    run_id INTEGER NOT NULL REFERENCES guide_run(id) ON DELETE CASCADE,
    member_id INTEGER NOT NULL REFERENCES member(id) ON DELETE CASCADE,
    side TEXT NOT NULL CHECK (side IN ('leaving', 'joining')),
    PRIMARY KEY (run_id, member_id)
);
CREATE INDEX ix_guide_person_member ON guide_person(member_id);
"""
