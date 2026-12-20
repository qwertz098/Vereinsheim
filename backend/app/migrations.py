"""Schema versions. Each entry brings the database from version i to i + 1 and runs in its own transaction.

Rules: never change a migration that has been released; add a new one. `models.py` mirrors the result, and
`tests/test_schema.py` checks that both agree. Until the first release (0.1.0) migration 1 is the whole schema.
"""

from sqlalchemy import Engine, text

V1 = """
CREATE TABLE setting (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

CREATE TABLE admin_user (
    id INTEGER PRIMARY KEY,
    login TEXT NOT NULL UNIQUE COLLATE NOCASE,
    name TEXT NOT NULL DEFAULT '',
    email TEXT NOT NULL DEFAULT '',
    password_hash TEXT NOT NULL,
    language TEXT NOT NULL DEFAULT '',
    disabled INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL
);

CREATE TABLE admin_session (
    id INTEGER PRIMARY KEY,
    token_hash TEXT NOT NULL UNIQUE,
    user_id INTEGER NOT NULL REFERENCES admin_user(id) ON DELETE CASCADE,
    created_at TEXT NOT NULL,
    expires_at TEXT NOT NULL
);
CREATE INDEX ix_admin_session_user ON admin_session(user_id);

CREATE TABLE api_token (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    token_hash TEXT NOT NULL UNIQUE,
    user_id INTEGER NOT NULL REFERENCES admin_user(id) ON DELETE CASCADE,
    created_at TEXT NOT NULL,
    last_used_at TEXT
);
CREATE INDEX ix_api_token_user ON api_token(user_id);

CREATE TABLE audit_log (
    id INTEGER PRIMARY KEY,
    at TEXT NOT NULL,
    actor TEXT NOT NULL,
    command TEXT NOT NULL,
    target TEXT NOT NULL DEFAULT '',
    detail TEXT NOT NULL DEFAULT '{}'
);
CREATE INDEX ix_audit_log_at ON audit_log(at);
"""

MIGRATIONS: list[str] = [V1]


def current_version(engine: Engine) -> int:
    with engine.connect() as conn:
        return int(conn.exec_driver_sql("PRAGMA user_version").scalar() or 0)


def migrate(engine: Engine) -> int:
    """Run the missing migrations; returns the version reached. A database newer than this program is refused."""
    version = current_version(engine)
    if version > len(MIGRATIONS):
        raise RuntimeError(
            f"The database has schema version {version}, this program knows up to {len(MIGRATIONS)}. "
            "Start the newer version of Vereinsheim or restore a backup."
        )
    for target, script in enumerate(MIGRATIONS[version:], start=version + 1):
        with engine.begin() as conn:
            for statement in _statements(script):
                conn.execute(text(statement))
            conn.exec_driver_sql(f"PRAGMA user_version = {target}")
    return len(MIGRATIONS)


def _statements(script: str) -> list[str]:
    return [s.strip() for s in script.split(";") if s.strip()]
