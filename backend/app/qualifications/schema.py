"""Tables of qualifications (module "qualifications"); appended to migration 1 until the first release, like the other
modules' (PLAN.md, checklist before 0.1.0). `models.py` mirrors them (tests/test_basics.py checks both agree).

- `qual_type`: a kind of qualification the club keeps (a DOSB coaching licence, the Juleica, first aid, lifeguard,
  referee …) with its validity in years and the hours of further training a renewal asks for.
- `qual_record`: one person's qualification: obtained, valid until (inclusive), number, issuer, hours done, an
  optional scan (file store, encrypted). A renewal is a new row pointing at the one it renews (`renews_id`), so the
  history stays; the current one is the row nobody renews.
- `qual_certificate`: the extended police certificate (§ 72a SGB VIII, § 30a BZRG) as § 72a (5) allows it: that it
  was seen, its date of issue, when and by whom it was seen, and whether it had relevant entries; never the
  certificate or anything of its content. Or a self-declaration (kind "declaration") where the club accepts one.
- `qual_person`: what one person needs (the rule "auto" from the groups they lead, or set by hand) and when the last
  invitation letter was made.
- `qual_reminder`: which reminder went out (once per item, its due day, its stage and audience).
"""

SQL = """
CREATE TABLE qual_type (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE COLLATE NOCASE,
    kind TEXT NOT NULL DEFAULT 'other'
        CHECK (kind IN ('licence', 'youth_leader', 'first_aid', 'lifeguard', 'referee', 'other')),
    validity_years INTEGER CHECK (validity_years IS NULL OR validity_years BETWEEN 1 AND 20),
    renewal_hours INTEGER CHECK (renewal_hours IS NULL OR renewal_hours BETWEEN 1 AND 500),
    department_id INTEGER REFERENCES department(id) ON DELETE SET NULL,
    coaching INTEGER NOT NULL DEFAULT 0,
    active INTEGER NOT NULL DEFAULT 1,
    sort INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL
);

CREATE TABLE qual_record (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    member_id INTEGER NOT NULL REFERENCES member(id) ON DELETE CASCADE,
    type_id INTEGER NOT NULL REFERENCES qual_type(id) ON DELETE RESTRICT,
    obtained_on TEXT NOT NULL,
    valid_until TEXT,
    number TEXT NOT NULL DEFAULT '',
    issuer TEXT NOT NULL DEFAULT '',
    hours INTEGER CHECK (hours IS NULL OR hours BETWEEN 0 AND 10000),
    note TEXT NOT NULL DEFAULT '',
    scan_file_id INTEGER REFERENCES stored_file(id) ON DELETE SET NULL,
    renews_id INTEGER UNIQUE REFERENCES qual_record(id) ON DELETE SET NULL,
    created_by TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    CHECK (valid_until IS NULL OR valid_until >= obtained_on)
);
CREATE INDEX ix_qual_record_member ON qual_record(member_id);
CREATE INDEX ix_qual_record_until ON qual_record(valid_until);

CREATE TABLE qual_certificate (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    member_id INTEGER NOT NULL REFERENCES member(id) ON DELETE CASCADE,
    kind TEXT NOT NULL DEFAULT 'certificate' CHECK (kind IN ('certificate', 'declaration')),
    issued_on TEXT,
    seen_on TEXT NOT NULL,
    seen_by TEXT NOT NULL DEFAULT '',
    clear INTEGER NOT NULL DEFAULT 1,
    created_by TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    CHECK (kind = 'declaration' OR issued_on IS NOT NULL),
    CHECK (issued_on IS NULL OR issued_on <= seen_on),
    CHECK (kind = 'certificate' OR clear = 1)
);
CREATE INDEX ix_qual_certificate_member ON qual_certificate(member_id);

CREATE TABLE qual_person (
    member_id INTEGER PRIMARY KEY REFERENCES member(id) ON DELETE CASCADE,
    requirement TEXT NOT NULL DEFAULT 'auto' CHECK (requirement IN ('auto', 'none', 'declaration', 'certificate')),
    invited_on TEXT
);

CREATE TABLE qual_reminder (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    subject TEXT NOT NULL CHECK (subject IN ('record', 'certificate')),
    ref_id INTEGER NOT NULL,
    member_id INTEGER REFERENCES member(id) ON DELETE CASCADE,
    due_on TEXT NOT NULL DEFAULT '',
    stage TEXT NOT NULL CHECK (stage IN ('due', 'expired', 'missing')),
    audience TEXT NOT NULL CHECK (audience IN ('person', 'board')),
    sent_on TEXT NOT NULL,
    UNIQUE (subject, ref_id, due_on, stage, audience)
);
CREATE INDEX ix_qual_reminder_member ON qual_reminder(member_id);
"""
