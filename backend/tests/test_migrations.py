"""The schema's versions: migration 1 is the core, 2 the modules' tables (decisions 2026-12-22). Databases of
development states, which had all tables in migration 1, are taken over when complete and refused when not."""

import hashlib
import sqlite3

import pytest

from app import backup, db, demoguard, migrations
from app.config import settings

from .conftest import drop_later_tables, make_client

KEY = "correct horse battery staple"


def _digest(script: str) -> str:
    return hashlib.sha256("\n".join(" ".join(s.split()) for s in migrations.statements(script)).encode()).hexdigest()


def test_migrations_1_and_2_never_change():
    """Databases exist that they made. A change of the schema is a new entry in `migrations.MIGRATIONS`."""
    assert migrations.MIGRATIONS[:2] == [migrations.V1, migrations.V2]
    assert [_digest(m) for m in migrations.MIGRATIONS[:2]] == [
        "f9a6cbe4929de83b2d5d6f1498655c7ae7afdbd6727e95147a773256931f2503",
        "77febf6c76f8c823759c3b38caaf6e0e851e86a5485e6a6d723c1191d22c0755"]


def _version(path) -> int:
    conn = sqlite3.connect(path)
    try:
        return conn.execute("PRAGMA user_version").fetchone()[0]
    finally:
        conn.close()


def _content(path) -> list[str]:
    conn = sqlite3.connect(path)
    try:
        return list(conn.iterdump())
    finally:
        conn.close()


def _set_back(path, *statements: str) -> None:
    """The database as a development state made it: every table up to migration 2, and version 1."""
    conn = sqlite3.connect(path)
    for statement in (*drop_later_tables(), *statements, "PRAGMA user_version = 1"):
        conn.execute(statement)
    conn.commit()
    conn.close()


def _made(path, version: int) -> None:
    conn = sqlite3.connect(path)
    for script in migrations.MIGRATIONS[:version]:
        conn.executescript(script)
    conn.execute(f"PRAGMA user_version = {version}")
    conn.commit()
    conn.close()


@pytest.fixture
def filled(admin):
    """A club with data in the core and in a module; the app is closed. Returns the database's path."""
    assert admin.post("/api/v1/backup/key", json={"passphrase": KEY}).status_code == 200
    r = admin.post("/api/v1/members", json={"first_name": "Eva", "last_name": "Kern", "joined_on": "2026-01-01"})
    assert r.status_code == 200, r.text
    with db.engine().execution_options(sqlite_begin="IMMEDIATE").begin() as conn:
        conn.exec_driver_sql("INSERT INTO pc_box (name, opening_on, created_at) "
                             "VALUES ('Bar', '2026-01-01', '2026-01-01T00:00:00Z')")
    db.engine().dispose()
    return settings().db_path


def test_the_core_stands_alone():
    """The core's tables refer to no table of a module, so version 1 is a database of its own."""
    conn = sqlite3.connect(":memory:")
    conn.executescript(migrations.V1)
    tables = {t for t, in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
    for table in tables:
        assert {f[2] for f in conn.execute(f"PRAGMA foreign_key_list({table})")} <= tables, table
    conn.close()


def test_a_core_database_gets_the_modules_tables(tmp_path):
    path = tmp_path / "core.sqlite3"
    _made(path, 1)
    conn = sqlite3.connect(path)
    conn.execute("INSERT INTO setting (key, value) VALUES ('kept', '1')")
    conn.commit()
    conn.close()
    assert migrations.gaps(path) == []
    engine = db.make_engine(path)
    with engine.connect() as c:
        assert c.exec_driver_sql("SELECT value FROM setting WHERE key = 'kept'").scalar() == "1"
        assert c.exec_driver_sql("SELECT count(*) FROM pc_entry").scalar() == 0
    engine.dispose()
    assert _version(path) == len(migrations.MIGRATIONS)
    assert migrations.gaps(path) == []


def test_a_complete_development_database_starts(filled):
    _set_back(filled)
    before = _content(filled)
    assert migrations.gaps(filled) == []
    db.make_engine(filled).dispose()
    assert _version(filled) == len(migrations.MIGRATIONS)
    after = _content(filled)
    assert [line for line in after if line in before] == before  # what was there stays, later migrations only add
    assert migrations.gaps(filled) == []
    assert make_client().get("/health").status_code == 200


@pytest.mark.parametrize("statement, lacks", [
    ("DROP TABLE qual_reminder", "qual_reminder"),
    ("ALTER TABLE member DROP COLUMN prev_signed_on", "member.prev_signed_on"),
    ("DROP TRIGGER pc_entry_no_delete", "trigger pc_entry_no_delete"),
])
def test_a_development_database_with_gaps_is_refused_unchanged(filled, statement, lacks):
    _set_back(filled, statement)
    before = _content(filled)
    assert migrations.gaps(filled) == [lacks]
    with pytest.raises(migrations.SchemaError, match="earlier development version"):
        db.make_engine(filled)
    assert _version(filled) == 1
    assert _content(filled) == before


def test_a_core_database_with_gaps_is_refused(tmp_path):
    """A development state from before the modules, with fewer columns: migration 2 would hide what is missing."""
    path = tmp_path / "core.sqlite3"
    _made(path, 1)
    _set_back(path, "ALTER TABLE member DROP COLUMN prev_signed_on")
    assert migrations.gaps(path) == ["member.prev_signed_on"]
    with pytest.raises(migrations.SchemaError):
        db.make_engine(path)
    assert _version(path) == 1


def test_a_backup_of_a_development_state_is_restored(filled, tmp_path):
    good = tmp_path / "old.vhbak"
    _set_back(filled)
    backup.write_backup(good, KEY)
    assert _version(filled) == 1  # so the backup holds one
    db.make_engine(filled).dispose()
    assert backup.test_restore(good, KEY)["ok"]
    backup.restore(good, KEY, KEY)
    db.engine().dispose()
    assert _version(filled) == len(migrations.MIGRATIONS)
    conn = sqlite3.connect(filled)
    assert conn.execute("SELECT first_name FROM member").fetchall() == [("Eva",)]
    conn.close()


def test_two_programs_starting_at_once(tmp_path, monkeypatch):
    """The command line beside the app: who comes second finds the migrations done."""
    path = tmp_path / "x.sqlite3"
    check = migrations.check_complete

    def slower(engine):
        version = check(engine)
        monkeypatch.setattr(migrations, "check_complete", check)
        db.make_engine(path).dispose()
        return version

    monkeypatch.setattr(migrations, "check_complete", slower)
    db.make_engine(path).dispose()
    assert _version(path) == len(migrations.MIGRATIONS)
    assert migrations.gaps(path) == []


def test_the_demo_of_a_complete_development_state_stays(filled):
    _set_back(filled)
    demoguard.drop_outdated(filled)
    assert filled.exists()


@pytest.mark.parametrize("version", [1, 2])
def test_the_demo_with_gaps_is_dropped(filled, version):
    conn = sqlite3.connect(filled)
    conn.execute("DROP TABLE qual_reminder")
    conn.execute(f"PRAGMA user_version = {version}")
    conn.commit()
    conn.close()
    demoguard.drop_outdated(filled)
    assert filled.exists()  # a real club stays, and is refused
    conn = sqlite3.connect(filled)
    conn.execute("INSERT INTO setting (key, value) VALUES (?, '{\"kind\": \"demo\"}')", (demoguard.MARKER,))
    conn.commit()
    conn.close()
    demoguard.drop_outdated(filled)
    assert not filled.exists()


def _rebuilt(table: str) -> str:
    """The way SQLite's documentation gives for a change that ALTER TABLE cannot make."""
    conn = sqlite3.connect(":memory:")
    conn.executescript(migrations.V1)
    sql = conn.execute("SELECT sql FROM sqlite_master WHERE type = 'table' AND name = ?", (table,)).fetchone()[0]
    indexes = [r[0] for r in conn.execute("SELECT sql FROM sqlite_master WHERE type = 'index' AND tbl_name = ? "
                                          "AND sql IS NOT NULL", (table,))]
    conn.close()
    new = sql.replace(f"CREATE TABLE {table} (", f"CREATE TABLE {table}_new (", 1)
    return ";\n".join([new, f"INSERT INTO {table}_new SELECT * FROM {table}",  # noqa: S608 (a name from the test)
                       f"DROP TABLE {table}",
                       f"ALTER TABLE {table}_new RENAME TO {table}", *indexes]) + ";\n"


@pytest.fixture
def next_migration(monkeypatch):
    def add(script: str) -> int:
        monkeypatch.setattr(migrations, "MIGRATIONS", [*migrations.MIGRATIONS, script])
        migrations._expected.cache_clear()
        return len(migrations.MIGRATIONS)

    yield add
    migrations._expected.cache_clear()


def test_a_migration_may_rebuild_a_table(filled, next_migration):
    """Rows that refer to the rebuilt table's stay (with foreign keys on, dropping it would delete them)."""
    conn = sqlite3.connect(filled)
    conn.execute("INSERT INTO member_contact (member_id, kind, name) SELECT id, 'guardian', 'Ida' FROM member")
    conn.commit()
    conn.close()
    version = next_migration(_rebuilt("member"))
    engine = db.make_engine(filled)
    with engine.connect() as c:
        assert c.exec_driver_sql("SELECT count(*) FROM member_contact").scalar() == 1
        assert c.exec_driver_sql("PRAGMA foreign_keys").scalar() == 1
    engine.dispose()
    assert _version(filled) == version
    db.make_engine(filled).dispose()  # and it starts again


def test_a_migration_that_loses_rows_others_refer_to_changes_nothing(filled, next_migration):
    conn = sqlite3.connect(filled)
    conn.execute("INSERT INTO member_contact (member_id, kind, name) SELECT id, 'guardian', 'Ida' FROM member")
    conn.commit()
    conn.close()
    before, version = _content(filled), _version(filled)
    next_migration("DELETE FROM member;\n")
    with pytest.raises(migrations.SchemaError, match="member_contact"):
        db.make_engine(filled)
    assert (_content(filled), _version(filled)) == (before, version)


def test_a_migration_may_use_the_apps_own_functions(filled, next_migration):
    next_migration("CREATE INDEX ix_x ON member(vh_plain(last_name), vh_fold(first_name));\n")
    db.make_engine(filled).dispose()
    db.make_engine(filled).dispose()
    assert migrations.gaps(filled) == []


def test_a_development_database_goes_on_to_later_migrations_once(filled, next_migration, monkeypatch):
    """Also when a second program was faster between looking and renumbering: a step never runs twice."""
    version = next_migration("ALTER TABLE member ADD COLUMN extra TEXT;\n")
    _set_back(filled)
    check = migrations.check_complete

    def slower(engine):
        reached = check(engine)
        monkeypatch.setattr(migrations, "check_complete", check)
        db.make_engine(filled).dispose()
        return reached

    monkeypatch.setattr(migrations, "check_complete", slower)
    db.make_engine(filled).dispose()
    assert _version(filled) == version
    assert migrations.gaps(filled) == []


def test_tables_without_a_version_are_refused(filled):
    conn = sqlite3.connect(filled)
    conn.execute("PRAGMA user_version = 0")
    conn.close()
    assert migrations.gaps(filled)
    with pytest.raises(migrations.SchemaError, match="damaged"):
        db.make_engine(filled)


def test_the_refusal_says_what_fits(filled, monkeypatch):
    """A gap in a later version is damage, not a development state; the desktop app has no image and no volume."""
    from dataclasses import replace

    _set_back(filled, "DROP TABLE qual_reminder")
    with pytest.raises(migrations.SchemaError, match="empty data volume"):
        db.make_engine(filled)
    local = replace(settings(), local=True)
    monkeypatch.setattr(migrations, "settings", lambda: local)
    with pytest.raises(migrations.SchemaError, match="rename the data folder") as exc:
        db.make_engine(filled)
    assert "image" not in str(exc.value)
    conn = sqlite3.connect(filled)
    conn.execute("PRAGMA user_version = 2")
    conn.close()
    with pytest.raises(migrations.SchemaError, match="newest backup") as exc:
        db.make_engine(filled)
    assert "development" not in str(exc.value)


def test_the_one_attachment_of_a_date_moves_over(tmp_path):
    """Migration 6: a date had one attachment in a column, now each is a row."""
    path = tmp_path / "five.sqlite3"
    _made(path, 5)
    conn = sqlite3.connect(path)
    conn.execute("INSERT INTO stored_file (id, store, owner, name, media_type, size, sha256, location, encrypted, "
                 "created_at) VALUES (7, 'folder', 'hp_event:3', 'plan.pdf', 'application/pdf', 1, 'x', 'x', 1, 'x')")
    for event_id, file_id in ((3, 7), (4, None)):
        conn.execute("INSERT INTO hp_event (id, slug, code, title, start_date, attachment_file_id, created_at, "
                     "updated_at) VALUES (?, ?, ?, 'x', '2026-07-01', ?, 'x', 'x')",
                     (event_id, f"s{event_id}", f"c{event_id}", file_id))
    conn.commit()
    conn.close()
    db.make_engine(path).dispose()
    conn = sqlite3.connect(path)
    assert conn.execute("SELECT event_id, file_id FROM hp_event_file").fetchall() == [(3, 7)]
    assert conn.execute("SELECT count(attachment_file_id) FROM hp_event").fetchone() == (0,)
    conn.close()
