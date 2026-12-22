"""Tables of the work hours (module "workhours"); appended to migration 1 until the first release, like the other
modules' (PLAN.md, checklist before 0.1.0). `models.py` mirrors them (tests/test_basics.py checks both agree).

- `wh_task`: a festival, a working day or any job members help with; optionally led by a member (who confirms the
  helpers' hours through their link) and open for sign-up through the members' helper links.
- `wh_slot`: a shift of a task (a day and a time, how many helpers it needs, the time it counts per helper).
- `wh_signup`: a member on a shift, or on its waiting list; `outcome` once the shift is over (done or absent).
- `wh_booking`: hours a member did, in the year of their day (`year`): booked by the board, confirmed by a task's
  lead, or reported by the member through the helper link ("proposed" until the board or the lead confirms them).
- `wh_exemption`: what one member owes in one year, set by the board (0: exempt), with the reason.
- `wh_close`: a year closed by the board, once; `wh_charge`: what each account (a member, or a family that does its
  hours together) owed, did and pays for the missing hours, with the further claim made for it (module "fees");
  `wh_charge_person`: the people of that account as they stood at the close (the statement explains the claim).
"""

SQL = """
CREATE TABLE wh_task (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    day TEXT NOT NULL,
    end_day TEXT,
    place TEXT NOT NULL DEFAULT '',
    note TEXT NOT NULL DEFAULT '',
    lead_member_id INTEGER REFERENCES member(id) ON DELETE SET NULL,
    open INTEGER NOT NULL DEFAULT 1,
    created_by TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    CHECK (end_day IS NULL OR end_day >= day)
);
CREATE INDEX ix_wh_task_day ON wh_task(day);

CREATE TABLE wh_slot (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    task_id INTEGER NOT NULL REFERENCES wh_task(id) ON DELETE CASCADE,
    label TEXT NOT NULL DEFAULT '',
    day TEXT NOT NULL,
    start_time TEXT NOT NULL,
    end_time TEXT NOT NULL,
    needed INTEGER NOT NULL CHECK (needed >= 1),
    minutes INTEGER NOT NULL CHECK (minutes >= 1),
    lead_member_id INTEGER REFERENCES member(id) ON DELETE SET NULL,
    created_at TEXT NOT NULL
);
CREATE INDEX ix_wh_slot_task ON wh_slot(task_id);
CREATE INDEX ix_wh_slot_day ON wh_slot(day);

CREATE TABLE wh_signup (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    slot_id INTEGER NOT NULL REFERENCES wh_slot(id) ON DELETE CASCADE,
    member_id INTEGER NOT NULL REFERENCES member(id) ON DELETE CASCADE,
    state TEXT NOT NULL DEFAULT 'signed' CHECK (state IN ('signed', 'waiting')),
    outcome TEXT NOT NULL DEFAULT '' CHECK (outcome IN ('', 'done', 'absent')),
    via TEXT NOT NULL DEFAULT 'board' CHECK (via IN ('board', 'link')),
    created_by TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    UNIQUE (slot_id, member_id)
);
CREATE INDEX ix_wh_signup_member ON wh_signup(member_id);

CREATE TABLE wh_booking (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    member_id INTEGER NOT NULL REFERENCES member(id) ON DELETE CASCADE,
    day TEXT NOT NULL,
    year INTEGER NOT NULL,
    minutes INTEGER NOT NULL CHECK (minutes >= 1 AND minutes <= 1440),
    task_id INTEGER REFERENCES wh_task(id) ON DELETE SET NULL,
    signup_id INTEGER UNIQUE REFERENCES wh_signup(id) ON DELETE SET NULL,
    note TEXT NOT NULL DEFAULT '',
    state TEXT NOT NULL DEFAULT 'booked' CHECK (state IN ('booked', 'proposed')),
    created_by TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    confirmed_by TEXT NOT NULL DEFAULT '',
    CHECK (year = CAST(substr(day, 1, 4) AS INTEGER))
);
CREATE INDEX ix_wh_booking_member ON wh_booking(member_id, year);
CREATE INDEX ix_wh_booking_year ON wh_booking(year);

CREATE TABLE wh_exemption (
    member_id INTEGER NOT NULL REFERENCES member(id) ON DELETE CASCADE,
    year INTEGER NOT NULL,
    minutes INTEGER NOT NULL CHECK (minutes >= 0),
    reason TEXT NOT NULL DEFAULT '',
    created_by TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    PRIMARY KEY (member_id, year)
);

CREATE TABLE wh_close (
    year INTEGER PRIMARY KEY,
    rate INTEGER NOT NULL CHECK (rate >= 0),
    currency TEXT NOT NULL,
    total INTEGER NOT NULL DEFAULT 0,
    closed_by TEXT NOT NULL DEFAULT '',
    closed_at TEXT NOT NULL
);

CREATE TABLE wh_charge (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    year INTEGER NOT NULL REFERENCES wh_close(year) ON DELETE CASCADE,
    member_id INTEGER REFERENCES member(id) ON DELETE SET NULL,
    family_id INTEGER REFERENCES family(id) ON DELETE SET NULL,
    name TEXT NOT NULL DEFAULT '',
    owed INTEGER NOT NULL,
    done INTEGER NOT NULL,
    missing INTEGER NOT NULL,
    amount INTEGER NOT NULL CHECK (amount >= 0),
    capped INTEGER NOT NULL DEFAULT 0,
    claim_id INTEGER REFERENCES fee_claim(id) ON DELETE SET NULL
);
CREATE INDEX ix_wh_charge_year ON wh_charge(year);

CREATE TABLE wh_charge_person (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    charge_id INTEGER NOT NULL REFERENCES wh_charge(id) ON DELETE CASCADE,
    member_id INTEGER REFERENCES member(id) ON DELETE SET NULL,
    name TEXT NOT NULL DEFAULT '',
    owed INTEGER NOT NULL,
    why TEXT NOT NULL,
    months INTEGER NOT NULL,
    done INTEGER NOT NULL,
    no_birth_date INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX ix_wh_charge_person_charge ON wh_charge_person(charge_id);
CREATE INDEX ix_wh_charge_person_member ON wh_charge_person(member_id);
"""
