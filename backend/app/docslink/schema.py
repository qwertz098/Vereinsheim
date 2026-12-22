"""Table of the link to Docs, made by migration 2 and never changed here:
a change is a new entry in `app/migrations.py`. `models.py`
mirrors it (tests/test_basics.py checks both agree).

- `docs_copy`: a document's copy in Docs. `file_id` has no foreign key on purpose: the row outlives its file until the
  copy in Docs is removed too. `ref` is what Docs knows the document by (random, so a restored database can never
  give an old reference to another file).
"""

SQL = """
CREATE TABLE docs_copy (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    file_id INTEGER NOT NULL UNIQUE,
    kind TEXT NOT NULL,
    ref TEXT NOT NULL UNIQUE,
    document_id TEXT NOT NULL DEFAULT '',
    state TEXT NOT NULL DEFAULT 'waiting' CHECK (state IN ('waiting', 'sent', 'stored', 'refused')),
    attempts INTEGER NOT NULL DEFAULT 0,
    next_try_at TEXT NOT NULL DEFAULT '',
    reason TEXT NOT NULL DEFAULT '',
    title TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL
);
"""
