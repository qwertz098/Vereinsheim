"""Tables of the website, made by migration 2 and never changed here:
a change is a new entry in `app/migrations.py`; kept here so the module stays in one place.
`models.py` mirrors it (tests/test_basics.py checks both agree)."""

SQL = """
CREATE TABLE hp_photo (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    post_id INTEGER REFERENCES hp_post(id) ON DELETE SET NULL,
    file_id INTEGER NOT NULL REFERENCES stored_file(id) ON DELETE RESTRICT,
    thumb_file_id INTEGER NOT NULL REFERENCES stored_file(id) ON DELETE RESTRICT,
    width INTEGER NOT NULL DEFAULT 0,
    height INTEGER NOT NULL DEFAULT 0,
    caption TEXT NOT NULL DEFAULT '',
    alt TEXT NOT NULL DEFAULT '',
    no_people INTEGER NOT NULL DEFAULT 0,
    sort INTEGER NOT NULL DEFAULT 0,
    uploaded_by TEXT NOT NULL DEFAULT '',
    uploader_member_id INTEGER REFERENCES member(id) ON DELETE SET NULL,
    created_at TEXT NOT NULL
);
CREATE INDEX ix_hp_photo_post ON hp_photo(post_id);

CREATE TABLE hp_photo_tag (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    photo_id INTEGER NOT NULL REFERENCES hp_photo(id) ON DELETE CASCADE,
    member_id INTEGER REFERENCES member(id) ON DELETE SET NULL,
    group_id INTEGER REFERENCES sport_group(id) ON DELETE SET NULL,
    source TEXT NOT NULL DEFAULT 'manual',
    confirmed INTEGER NOT NULL DEFAULT 1,
    region TEXT,
    created_at TEXT NOT NULL
);
CREATE INDEX ix_hp_photo_tag_photo ON hp_photo_tag(photo_id);
CREATE INDEX ix_hp_photo_tag_member ON hp_photo_tag(member_id);

CREATE TABLE hp_page (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    kind TEXT NOT NULL,
    slug TEXT NOT NULL COLLATE NOCASE,
    code TEXT NOT NULL UNIQUE,
    department_id INTEGER UNIQUE REFERENCES department(id) ON DELETE SET NULL,
    group_id INTEGER UNIQUE REFERENCES sport_group(id) ON DELETE SET NULL,
    parent_id INTEGER REFERENCES hp_page(id) ON DELETE RESTRICT,
    title TEXT NOT NULL,
    summary TEXT NOT NULL DEFAULT '',
    body TEXT NOT NULL DEFAULT '',
    photo_id INTEGER REFERENCES hp_photo(id) ON DELETE SET NULL,
    in_menu INTEGER NOT NULL DEFAULT 1,
    in_footer INTEGER NOT NULL DEFAULT 0,
    show_blog INTEGER NOT NULL DEFAULT 0,
    sort INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL DEFAULT 'draft',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    published_at TEXT
);
CREATE INDEX ix_hp_page_parent ON hp_page(parent_id);
CREATE UNIQUE INDEX ux_hp_page_slug ON hp_page(coalesce(parent_id, 0), slug);
CREATE UNIQUE INDEX ux_hp_page_single ON hp_page(kind) WHERE kind IN ('home', 'calendar', 'blog');

CREATE TABLE hp_event (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    slug TEXT NOT NULL UNIQUE COLLATE NOCASE,
    code TEXT NOT NULL UNIQUE,
    title TEXT NOT NULL,
    start_date TEXT NOT NULL,
    start_time TEXT,
    end_date TEXT,
    end_time TEXT,
    place TEXT NOT NULL DEFAULT '',
    body TEXT NOT NULL DEFAULT '',
    department_id INTEGER REFERENCES department(id) ON DELETE SET NULL,
    members_only INTEGER NOT NULL DEFAULT 0,
    contact_member_id INTEGER REFERENCES member(id) ON DELETE SET NULL,
    contact_text TEXT NOT NULL DEFAULT '',
    attachment_file_id INTEGER REFERENCES stored_file(id) ON DELETE SET NULL,
    status TEXT NOT NULL DEFAULT 'draft',
    author TEXT NOT NULL DEFAULT '',
    author_member_id INTEGER REFERENCES member(id) ON DELETE SET NULL,
    review_note TEXT NOT NULL DEFAULT '',
    sequence INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    published_at TEXT
);
CREATE INDEX ix_hp_event_start ON hp_event(start_date);

CREATE TABLE hp_post (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    slug TEXT NOT NULL UNIQUE COLLATE NOCASE,
    code TEXT NOT NULL UNIQUE,
    page_id INTEGER REFERENCES hp_page(id) ON DELETE SET NULL,
    title TEXT NOT NULL,
    summary TEXT NOT NULL DEFAULT '',
    body TEXT NOT NULL DEFAULT '',
    post_date TEXT NOT NULL,
    department_id INTEGER REFERENCES department(id) ON DELETE SET NULL,
    event_id INTEGER REFERENCES hp_event(id) ON DELETE SET NULL,
    cover_photo_id INTEGER REFERENCES hp_photo(id) ON DELETE SET NULL,
    status TEXT NOT NULL DEFAULT 'draft',
    author TEXT NOT NULL DEFAULT '',
    author_member_id INTEGER REFERENCES member(id) ON DELETE SET NULL,
    review_note TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    published_at TEXT
);
CREATE INDEX ix_hp_post_date ON hp_post(post_date);

CREATE TABLE hp_post_page (
    post_id INTEGER NOT NULL REFERENCES hp_post(id) ON DELETE CASCADE,
    page_id INTEGER NOT NULL REFERENCES hp_page(id) ON DELETE CASCADE,
    PRIMARY KEY (post_id, page_id)
);
CREATE INDEX ix_hp_post_page_page ON hp_post_page(page_id);

CREATE TABLE hp_redirect (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    path TEXT NOT NULL UNIQUE,
    target_kind TEXT NOT NULL,
    target_id INTEGER NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE hp_short_code (
    code TEXT PRIMARY KEY
);

CREATE TABLE hp_upload_count (
    link_id INTEGER NOT NULL REFERENCES personal_link(id) ON DELETE CASCADE,
    day TEXT NOT NULL,
    bytes INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (link_id, day)
);

CREATE TABLE hp_coach (
    member_id INTEGER PRIMARY KEY REFERENCES member(id) ON DELETE CASCADE,
    department_ids TEXT NOT NULL DEFAULT '[]',
    club_wide INTEGER NOT NULL DEFAULT 0
);
"""
