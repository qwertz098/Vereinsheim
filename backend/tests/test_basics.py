from pathlib import Path

import pytest
from sqlalchemy import inspect

from app import config, db, i18n, migrations
from app.commands import REGISTRY
from app.models import Base
from tests.conftest import make_client


def test_health(client):
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json() == {"status": "ok"}  # no version for strangers


def test_security_headers(client):
    r = client.get("/health")
    assert r.headers["Referrer-Policy"] == "no-referrer"
    assert "frame-ancestors 'none'" in r.headers["Content-Security-Policy"]


@pytest.mark.filterwarnings("ignore:Skipped unsupported reflection")  # ux_fee_rate is on expressions
def test_schema_matches_models(client):
    insp = inspect(db.engine())
    assert set(insp.get_table_names()) == set(Base.metadata.tables)
    for name, table in Base.metadata.tables.items():
        columns = {c["name"]: c for c in insp.get_columns(name)}
        assert set(columns) == {c.name for c in table.columns}, name
        for col in table.columns:
            if not col.primary_key:
                assert columns[col.name]["nullable"] == col.nullable, f"{name}.{col.name} nullable"
        fks = {(tuple(f["constrained_columns"]), f["referred_table"]) for f in insp.get_foreign_keys(name)}
        assert fks == {((fk.parent.name,), fk.column.table.name) for fk in table.foreign_keys}, f"{name} foreign keys"
        uniques = {tuple(u["column_names"]) for u in insp.get_unique_constraints(name)}
        for col in table.columns:
            if col.unique:
                assert (col.name,) in uniques, f"{name}.{col.name} unique"
    assert migrations.current_version(db.engine()) == len(migrations.MIGRATIONS)


def test_statements_respect_literals():
    script = "CREATE TABLE a (x TEXT DEFAULT 'a;b');\nINSERT INTO a VALUES ('c;d');\n"
    assert migrations.statements(script) == ["CREATE TABLE a (x TEXT DEFAULT 'a;b');", "INSERT INTO a VALUES ('c;d');"]


def test_read_sessions_cannot_write(client):
    from sqlalchemy.exc import OperationalError

    from app.models import Setting

    with pytest.raises(OperationalError, match="readonly"), db.session() as s:
        s.add(Setting(key="x", value="1"))
        s.flush()


def test_newer_database_is_refused(tmp_path):
    engine = db.open_db(tmp_path / "x.sqlite3")
    with engine.execution_options(sqlite_begin="IMMEDIATE").begin() as conn:
        conn.exec_driver_sql(f"PRAGMA user_version = {len(migrations.MIGRATIONS) + 1}")
    with pytest.raises(RuntimeError, match="schema version"):
        db.open_db(tmp_path / "x.sqlite3")


def test_errors_also_carry_security_headers(client):
    r = client.get("/api/v1/nothing")
    assert r.status_code == 404
    assert r.headers["Referrer-Policy"] == "no-referrer"
    assert r.headers["Cache-Control"] == "no-store"


def test_every_message_has_every_language():
    for code, texts in i18n.MESSAGES.items():
        for lang in i18n.LANGUAGES:
            assert texts.get(lang), f"{code} has no {lang}"
            assert texts[lang].count("{") == texts["en"].count("{"), f"{code}: placeholders differ in {lang}"


def test_accept_language():
    assert i18n.lang_of("de-DE,de;q=0.9,en;q=0.8") == "de"
    assert i18n.lang_of("fr, en;q=0.5") == "en"
    assert i18n.lang_of("en;q=0.2, de;q=0.9") == "de"
    assert i18n.lang_of(None) == "en"


def test_every_command_is_documented(client):
    spec = client.get("/api/openapi.json").json()
    ops = {op["operationId"] for path in spec["paths"].values() for op in path.values()}
    for name, cmd in REGISTRY.items():
        assert name in ops
        assert cmd.summary.endswith((".", ")")), name
    assert client.get("/api/docs").status_code != 200 or "cdn" not in client.get("/api/docs").text


def test_production_needs_data_key(monkeypatch):
    monkeypatch.setenv("VH_DEV", "0")
    monkeypatch.delenv("VH_DATA_KEY")
    config.settings.cache_clear()
    with pytest.raises(config.ConfigError, match="VH_DATA_KEY"):
        config.load()


def test_weak_first_password_is_a_config_error(monkeypatch):
    monkeypatch.setenv("VH_ADMIN_PASSWORD", "short")
    with pytest.raises(config.ConfigError, match="VH_ADMIN_PASSWORD"):
        config.load()


def test_bad_data_key(monkeypatch):
    monkeypatch.setenv("VH_DATA_KEY", "not-a-key")
    with pytest.raises(config.ConfigError):
        config.load()


def test_web_app_and_fallback(tmp_path, monkeypatch):
    web = tmp_path / "web"
    (web / "assets").mkdir(parents=True)
    (web / "index.html").write_text('<!doctype html><html><head><title>x</title></head><body id="app"></body></html>')
    (web / "assets" / "app-123.js").write_text("console.log(1)" * 200)
    (web / "robots.txt").write_text("User-agent: *")
    monkeypatch.setenv("VH_WEB_DIR", str(web))
    config.settings.cache_clear()
    c = make_client()
    page = c.get("/members/12").text
    assert 'id="app"' in page and "<title>Vereinsheim</title>" in page  # the club's look goes into the head
    r = c.get("/assets/app-123.js", headers={"Accept-Encoding": "gzip"})
    assert r.headers["content-encoding"] == "gzip"
    assert "immutable" in r.headers["cache-control"]
    assert c.get("/robots.txt").text.startswith("User-agent")
    assert c.get("/../../etc/passwd").text.startswith("<!doctype")
    assert c.get("/api/v1/nothing").status_code == 404
    assert Path(web / "index.html").exists()


def test_help_pages(tmp_path, monkeypatch):
    """The documentation site under /help/ (built into the image by scripts/build_docs.py --in-app), only where the
    administration answers."""
    web = tmp_path / "web"
    (web / "help" / "de" / "guide").mkdir(parents=True)
    (web / "help" / "assets").mkdir()
    (web / "index.html").write_text("<!doctype html><html><head><title>x</title></head><body></body></html>")
    (web / "help" / "index.html").write_text("help start")
    (web / "help" / "de" / "guide" / "index.html").write_text("Handbuch")
    (web / "help" / "assets" / "x.css").write_text("a{}")
    monkeypatch.setenv("VH_WEB_DIR", str(web))
    config.settings.cache_clear()
    c = make_client()
    assert c.get("/help/").text == "help start"
    assert c.get("/help/de/guide/").text == "Handbuch"
    assert c.get("/help/assets/x.css").text == "a{}"
    r = c.get("/help", follow_redirects=False)  # a folder gets its slash, so relative links work
    assert r.status_code == 308 and r.headers["location"].endswith("/help/")
    r = c.get("/help/de/nothing/", follow_redirects=False)  # a page that is not there: the start of its language
    assert r.status_code == 302 and r.headers["location"] == "/help/de/"
    r = c.get("/help/guide/nothing", follow_redirects=False)
    assert r.status_code == 302 and r.headers["location"] == "/help/"
    assert c.get("/help/assets/missing.css", follow_redirects=False).status_code == 404
    assert c.get("/help/").headers["referrer-policy"] == "no-referrer"
    # the public site (Caddy marks it) never gets the help, however it is spelled
    public = {"X-Vereinsheim-Site": "public"}
    for path in ("/help/", "/help", "/help/de/guide/", "/help/assets/x.css", "/%68elp/", "/./help/index.html",
                 "/x/../help/index.html"):
        r = c.get(path, headers=public, follow_redirects=False)
        assert r.status_code == 404, path
        assert "help start" not in r.text and "Handbuch" not in r.text
