"""Tables of assemblies and bodies (module "assembly"); appended to migration 1 until the first release, like the other
modules' (PLAN.md, checklist before 0.1.0). `models.py` mirrors them (tests/test_basics.py checks both agree).

- `asm_body`: a body of the club (general assembly, board, a department's or the youth's assembly, a committee) with
  its rules from the statutes: invitation deadline and forms, who may vote (all members, a department's members or
  the holders of the body's offices; ages, length of membership, active members, minors through guardians), proxies,
  quorum and whether abstentions count.
- `asm_office`, `asm_term`: the offices of a body (chair, deputy, treasurer …) and who held them when (elected at which
  meeting, until when, why the term ended). Names stay in the history when a member is deleted for good: the offices
  of the club are records of the association (decisions 2026-12-21).
- `asm_meeting` with `asm_item` (agenda, votes and results, minutes per item), `asm_candidate` (elections;
  `elected_in`: the earlier ballot somebody was elected in, who keeps the seat and does not stand in a further one),
  `asm_attachment` (files of the agenda in the file store), `asm_motion` (motions with the day they came in),
  `asm_invitation` (who was invited how; e-mails go through the outbox), `asm_attendee` (the check-in list: members,
  guardians voting for a minor, proxies carried by a present member, guests). Signatures of the minutes are strokes
  (or a typed name) like the sign-up's; once both signed, the final PDF is stored and the meeting is locked.
  `asm_meeting.rules` holds the body's rules as they were when the meeting was opened: later changes of the body do
  not reach a held meeting.
"""

SQL = """
CREATE TABLE asm_body (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE COLLATE NOCASE,
    kind TEXT NOT NULL DEFAULT 'general'
        CHECK (kind IN ('general', 'board', 'department', 'youth', 'committee', 'other')),
    department_id INTEGER REFERENCES department(id) ON DELETE SET NULL,
    invite_days INTEGER NOT NULL DEFAULT 14 CHECK (invite_days BETWEEN 0 AND 365),
    invite_forms TEXT NOT NULL DEFAULT '["email","post"]',
    motion_days INTEGER NOT NULL DEFAULT 7 CHECK (motion_days BETWEEN 0 AND 365),
    voters TEXT NOT NULL DEFAULT 'members' CHECK (voters IN ('members', 'department', 'offices')),
    min_age INTEGER CHECK (min_age IS NULL OR min_age BETWEEN 0 AND 120),
    max_age INTEGER CHECK (max_age IS NULL OR max_age BETWEEN 0 AND 120),
    min_months INTEGER NOT NULL DEFAULT 0 CHECK (min_months BETWEEN 0 AND 600),
    active_only INTEGER NOT NULL DEFAULT 0,
    paused_vote INTEGER NOT NULL DEFAULT 0,
    minors TEXT NOT NULL DEFAULT 'none' CHECK (minors IN ('none', 'guardians_invited', 'guardians_vote')),
    proxies INTEGER NOT NULL DEFAULT 0,
    proxy_limit INTEGER NOT NULL DEFAULT 1 CHECK (proxy_limit BETWEEN 1 AND 50),
    quorum_kind TEXT NOT NULL DEFAULT 'none' CHECK (quorum_kind IN ('none', 'count', 'percent')),
    quorum_value INTEGER NOT NULL DEFAULT 0 CHECK (quorum_value >= 0),
    abstentions_count INTEGER NOT NULL DEFAULT 0,
    calendar INTEGER NOT NULL DEFAULT 1,
    active INTEGER NOT NULL DEFAULT 1,
    sort INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL
);

CREATE TABLE asm_office (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    body_id INTEGER NOT NULL REFERENCES asm_body(id) ON DELETE RESTRICT,
    name TEXT NOT NULL,
    kind TEXT NOT NULL DEFAULT 'other'
        CHECK (kind IN ('chair', 'deputy', 'treasurer', 'secretary', 'youth_warden', 'member', 'auditor', 'other')),
    seats INTEGER NOT NULL DEFAULT 1 CHECK (seats BETWEEN 1 AND 50),
    term_years INTEGER NOT NULL DEFAULT 2 CHECK (term_years BETWEEN 0 AND 10),
    until_successor INTEGER NOT NULL DEFAULT 1,
    active INTEGER NOT NULL DEFAULT 1,
    sort INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    UNIQUE (body_id, name)
);

CREATE TABLE asm_meeting (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    body_id INTEGER NOT NULL REFERENCES asm_body(id) ON DELETE RESTRICT,
    title TEXT NOT NULL,
    kind TEXT NOT NULL DEFAULT 'ordinary' CHECK (kind IN ('ordinary', 'extraordinary')),
    day TEXT NOT NULL,
    start_time TEXT,
    end_time TEXT,
    place TEXT NOT NULL DEFAULT '',
    online_url TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'planned'
        CHECK (status IN ('planned', 'invited', 'open', 'closed', 'cancelled')),
    invited_on TEXT,
    invite_forms TEXT NOT NULL DEFAULT '[]',
    invite_note TEXT NOT NULL DEFAULT '',
    latest_invite_on TEXT,
    entitled_count INTEGER NOT NULL DEFAULT 0,
    rules TEXT NOT NULL DEFAULT '',
    hp_event_id INTEGER UNIQUE REFERENCES hp_event(id) ON DELETE SET NULL,
    hp_post_id INTEGER UNIQUE REFERENCES hp_post(id) ON DELETE SET NULL,
    chair_name TEXT NOT NULL DEFAULT '',
    taker_name TEXT NOT NULL DEFAULT '',
    opened_at TEXT,
    closed_at TEXT,
    minutes_intro TEXT NOT NULL DEFAULT '',
    minutes_end TEXT NOT NULL DEFAULT '',
    chair_signature TEXT,
    chair_signed_by TEXT NOT NULL DEFAULT '',
    chair_signed_at TEXT,
    taker_signature TEXT,
    taker_signed_by TEXT NOT NULL DEFAULT '',
    taker_signed_at TEXT,
    file_id INTEGER REFERENCES stored_file(id) ON DELETE RESTRICT,
    locked_at TEXT,
    minutes_sent_at TEXT,
    cancel_reason TEXT NOT NULL DEFAULT '',
    told_at TEXT,
    created_by TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE INDEX ix_asm_meeting_day ON asm_meeting(day);
CREATE INDEX ix_asm_meeting_body ON asm_meeting(body_id);

CREATE TABLE asm_motion (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    meeting_id INTEGER NOT NULL REFERENCES asm_meeting(id) ON DELETE CASCADE,
    member_id INTEGER REFERENCES member(id) ON DELETE SET NULL,
    name TEXT NOT NULL DEFAULT '',
    title TEXT NOT NULL,
    text TEXT NOT NULL DEFAULT '',
    received_on TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'received' CHECK (status IN ('received', 'admitted', 'rejected', 'withdrawn')),
    created_at TEXT NOT NULL
);
CREATE INDEX ix_asm_motion_meeting ON asm_motion(meeting_id);

CREATE TABLE asm_item (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    meeting_id INTEGER NOT NULL REFERENCES asm_meeting(id) ON DELETE CASCADE,
    pos INTEGER NOT NULL DEFAULT 0,
    title TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    kind TEXT NOT NULL DEFAULT 'info' CHECK (kind IN ('info', 'resolution', 'statute', 'election')),
    majority TEXT NOT NULL DEFAULT 'simple' CHECK (majority IN ('simple', 'absolute', 'two_thirds', 'three_quarters')),
    abstentions_count INTEGER,
    secret INTEGER NOT NULL DEFAULT 0,
    office_id INTEGER REFERENCES asm_office(id) ON DELETE SET NULL,
    office_name TEXT NOT NULL DEFAULT '',
    seats INTEGER NOT NULL DEFAULT 1 CHECK (seats BETWEEN 1 AND 50),
    motion_id INTEGER REFERENCES asm_motion(id) ON DELETE SET NULL,
    yes INTEGER CHECK (yes IS NULL OR yes >= 0),
    no INTEGER CHECK (no IS NULL OR no >= 0),
    abstain INTEGER CHECK (abstain IS NULL OR abstain >= 0),
    invalid INTEGER CHECK (invalid IS NULL OR invalid >= 0),
    ballots INTEGER CHECK (ballots IS NULL OR ballots >= 0),
    present_votes INTEGER CHECK (present_votes IS NULL OR present_votes >= 0),
    outcome TEXT NOT NULL DEFAULT '' CHECK (outcome IN ('', 'adopted', 'rejected', 'elected', 'tie', 'none')),
    resolution TEXT NOT NULL DEFAULT '',
    notes TEXT NOT NULL DEFAULT '',
    rounds TEXT NOT NULL DEFAULT '[]',
    voted_at TEXT,
    applied_at TEXT,
    created_at TEXT NOT NULL
);
CREATE INDEX ix_asm_item_meeting ON asm_item(meeting_id);

CREATE TABLE asm_candidate (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    item_id INTEGER NOT NULL REFERENCES asm_item(id) ON DELETE CASCADE,
    member_id INTEGER REFERENCES member(id) ON DELETE SET NULL,
    name TEXT NOT NULL,
    votes INTEGER CHECK (votes IS NULL OR votes >= 0),
    elected INTEGER NOT NULL DEFAULT 0,
    accepted INTEGER NOT NULL DEFAULT 0,
    elected_in INTEGER CHECK (elected_in IS NULL OR (elected_in >= 1 AND elected = 1)),
    sort INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX ix_asm_candidate_item ON asm_candidate(item_id);

CREATE TABLE asm_attachment (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    meeting_id INTEGER NOT NULL REFERENCES asm_meeting(id) ON DELETE CASCADE,
    item_id INTEGER REFERENCES asm_item(id) ON DELETE SET NULL,
    file_id INTEGER NOT NULL REFERENCES stored_file(id) ON DELETE RESTRICT,
    name TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE INDEX ix_asm_attachment_meeting ON asm_attachment(meeting_id);

CREATE TABLE asm_term (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    office_id INTEGER NOT NULL REFERENCES asm_office(id) ON DELETE RESTRICT,
    member_id INTEGER REFERENCES member(id) ON DELETE SET NULL,
    name TEXT NOT NULL,
    start_on TEXT NOT NULL,
    end_on TEXT,
    ended_on TEXT,
    end_reason TEXT NOT NULL DEFAULT ''
        CHECK (end_reason IN ('', 'term', 'resigned', 'left', 'archived', 'replaced', 'removed')),
    meeting_id INTEGER REFERENCES asm_meeting(id) ON DELETE SET NULL,
    item_id INTEGER REFERENCES asm_item(id) ON DELETE SET NULL,
    note TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    CHECK (end_on IS NULL OR end_on >= start_on),
    CHECK (ended_on IS NULL OR ended_on >= start_on)
);
CREATE INDEX ix_asm_term_office ON asm_term(office_id);
CREATE INDEX ix_asm_term_member ON asm_term(member_id);

CREATE TABLE asm_invitation (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    meeting_id INTEGER NOT NULL REFERENCES asm_meeting(id) ON DELETE CASCADE,
    member_id INTEGER REFERENCES member(id) ON DELETE SET NULL,
    contact_id INTEGER REFERENCES member_contact(id) ON DELETE SET NULL,
    name TEXT NOT NULL,
    channel TEXT NOT NULL CHECK (channel IN ('email', 'post')),
    guardian INTEGER NOT NULL DEFAULT 0,
    resting INTEGER NOT NULL DEFAULT 0,
    message_id INTEGER,
    made_on TEXT NOT NULL,
    printed_at TEXT,
    replaced_day TEXT,
    created_at TEXT NOT NULL
);
CREATE INDEX ix_asm_invitation_meeting ON asm_invitation(meeting_id);
CREATE INDEX ix_asm_invitation_member ON asm_invitation(member_id);

CREATE TABLE asm_attendee (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    meeting_id INTEGER NOT NULL REFERENCES asm_meeting(id) ON DELETE CASCADE,
    member_id INTEGER REFERENCES member(id) ON DELETE SET NULL,
    name TEXT NOT NULL,
    role TEXT NOT NULL DEFAULT 'member' CHECK (role IN ('member', 'guardian', 'proxy', 'guest')),
    for_name TEXT NOT NULL DEFAULT '',
    holder_id INTEGER REFERENCES asm_attendee(id) ON DELETE CASCADE,
    arrived_at TEXT NOT NULL,
    left_at TEXT
);
CREATE INDEX ix_asm_attendee_meeting ON asm_attendee(meeting_id);
CREATE UNIQUE INDEX ux_asm_attendee_member ON asm_attendee(meeting_id, member_id) WHERE member_id IS NOT NULL;
"""
