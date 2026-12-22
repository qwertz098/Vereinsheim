"""Table of the privacy notice generator, made by migration 2 and never changed here:
a change is a new entry in `app/migrations.py`.
`models.py` mirrors it (tests/test_basics.py checks both agree).

- `privacy_version`: a saved version of the club's privacy notice: the text per language (JSON {lang: Markdown}),
  what it was made from (the answers of the questionnaire and the facts of the app, JSON; never member data), whether
  the board edited the generated text, and when it was published and by whom (`published_as`: the version number it
  got on the terms page). Published once at most, so this stays the record.
"""

SQL = """
CREATE TABLE privacy_version (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    version INTEGER NOT NULL UNIQUE,
    text TEXT NOT NULL,
    answers TEXT NOT NULL DEFAULT '{}',
    facts TEXT NOT NULL DEFAULT '{}',
    edited INTEGER NOT NULL DEFAULT 0,
    note TEXT NOT NULL DEFAULT '',
    actor TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    published_at TEXT,
    published_by TEXT NOT NULL DEFAULT '',
    published_as INTEGER
);
"""
