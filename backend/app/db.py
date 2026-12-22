"""SQLite database: one file in the data volume, opened in WAL mode so reads go on while a fee run writes.

The schema is versioned (conventions, section 5): `migrations.MIGRATIONS` brings any older file up to date at start,
each step in its own transaction, and `PRAGMA user_version` holds the version reached.
"""

import unicodedata
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from sqlalchemy import URL, Engine, create_engine, event
from sqlalchemy.orm import Session, sessionmaker

from . import demoguard, migrations

_engine: Engine | None = None
_factory: sessionmaker[Session] | None = None
_write_factory: sessionmaker[Session] | None = None


def fold(text: str | None) -> str:
    """Text for searching and sorting: case and accents do not count (ß = ss, Ö = o). SQLite's own LIKE and lower()
    fold only ASCII letters, so "özlem" would not find "Özlem"."""
    if not text:
        return ""
    decomposed = unicodedata.normalize("NFKD", text.casefold())
    return "".join(c for c in decomposed if not unicodedata.combining(c))


def _collate_fold(a: str, b: str) -> int:
    fa, fb = fold(a), fold(b)
    return (fa > fb) - (fa < fb)


def plain(text: str | None) -> str:
    """A name as people are compared by it: folded, and spaces count once."""
    return " ".join(fold(text).split())


def register_functions(dbapi_conn) -> None:
    """What the schema and the queries call beside SQLite's own (also for the comparison in migrations.py)."""
    dbapi_conn.create_function("vh_fold", 1, fold, deterministic=True)
    dbapi_conn.create_function("vh_plain", 1, plain, deterministic=True)
    dbapi_conn.create_collation("vh_fold", _collate_fold)


def _on_connect(dbapi_conn, _record) -> None:
    register_functions(dbapi_conn)
    # pysqlite would commit DDL on its own; Vereinsheim opens its transactions itself (_on_begin), so a migration and
    # every command are all or nothing (SQLAlchemy docs, "Serializable isolation / Savepoints / Transactional DDL").
    dbapi_conn.isolation_level = None
    cur = dbapi_conn.cursor()
    cur.execute("PRAGMA foreign_keys = ON")
    # REPLACE INTO deletes the row it replaces; with recursive triggers SQLite runs the delete triggers for it too, so
    # the petty cash's "never deleted" holds for it (app/pettycash/schema.py). No other trigger in the schema recurses.
    cur.execute("PRAGMA recursive_triggers = ON")
    cur.execute("PRAGMA journal_mode = WAL")
    cur.execute("PRAGMA synchronous = NORMAL")
    cur.execute("PRAGMA busy_timeout = 5000")
    cur.close()


def _on_begin(conn) -> None:
    # Write commands ask for IMMEDIATE (the write lock at the start, so two writers wait for each other through
    # busy_timeout instead of one failing half-way); reads stay deferred and never wait in WAL mode.
    # Read sessions are read-only (query_only): a GET command that writes fails loudly instead of committing a change
    # that bypassed the write lock and the audit log.
    mode = conn.get_execution_options().get("sqlite_begin", "DEFERRED")
    conn.exec_driver_sql(f"PRAGMA query_only = {'ON' if mode == 'DEFERRED' else 'OFF'}")
    conn.exec_driver_sql(f"BEGIN {mode}")


def make_engine(path: Path) -> Engine:
    """An engine on the database at `path`, set up like the app's own, created or migrated, but not made the one
    `session()` uses (a restore migrates its scratch copy with it)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    engine = create_engine(URL.create("sqlite", database=str(path)), connect_args={"check_same_thread": False})
    event.listen(engine, "connect", _on_connect)
    event.listen(engine, "begin", _on_begin)
    migrations.migrate(engine)
    return engine


def session_for(engine: Engine, write: bool = False) -> Session:
    """A session of another engine than the open one (the caller commits and closes it)."""
    bind = engine.execution_options(sqlite_begin="IMMEDIATE") if write else engine
    return Session(bind, expire_on_commit=False)


def open_db(path: Path) -> Engine:
    """Open (and create or migrate) the database at `path` and make it the one `session()` uses."""
    global _engine, _factory, _write_factory
    engine = make_engine(path)
    if _engine is not None:
        _engine.dispose()
    _engine = engine
    _factory = sessionmaker(engine, expire_on_commit=False)
    _write_factory = sessionmaker(engine.execution_options(sqlite_begin="IMMEDIATE"), expire_on_commit=False)
    return engine


def engine() -> Engine:
    if _engine is None:
        raise RuntimeError("database not open")
    return _engine


@contextmanager
def session(write: bool = False) -> Iterator[Session]:
    """A session that commits when the block ends without an error and rolls back otherwise. `write=True` takes the
    write lock at the first statement (see _on_begin)."""
    if demoguard.building():  # the demo club is built aside: it must not read or write the live database
        raise RuntimeError("the live database is not open while the demo club is built")
    factory = _write_factory if write else _factory
    if factory is None:
        raise RuntimeError("database not open")
    s = factory()
    try:
        yield s
        s.commit()
    except BaseException:
        s.rollback()
        raise
    finally:
        s.close()
