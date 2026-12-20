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
    assert r.json()["status"] == "ok"


def test_security_headers(client):
    r = client.get("/health")
    assert r.headers["Referrer-Policy"] == "no-referrer"
    assert "frame-ancestors 'none'" in r.headers["Content-Security-Policy"]


def test_schema_matches_models(client):
    insp = inspect(db.engine())
    tables = set(insp.get_table_names())
    assert tables == set(Base.metadata.tables)
    for name, table in Base.metadata.tables.items():
        assert {c["name"] for c in insp.get_columns(name)} == {c.name for c in table.columns}, name
    assert migrations.current_version(db.engine()) == len(migrations.MIGRATIONS)


def test_newer_database_is_refused(tmp_path):
    engine = db.open_db(tmp_path / "x.sqlite3")
    with engine.begin() as conn:
        conn.exec_driver_sql(f"PRAGMA user_version = {len(migrations.MIGRATIONS) + 1}")
    with pytest.raises(RuntimeError, match="schema version"):
        db.open_db(tmp_path / "x.sqlite3")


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


def test_production_needs_data_key(monkeypatch):
    monkeypatch.setenv("VH_DEV", "0")
    monkeypatch.delenv("VH_DATA_KEY")
    config.settings.cache_clear()
    with pytest.raises(config.ConfigError, match="VH_DATA_KEY"):
        config.load()


def test_bad_data_key(monkeypatch):
    monkeypatch.setenv("VH_DATA_KEY", "not-a-key")
    with pytest.raises(config.ConfigError):
        config.load()


def test_web_app_and_fallback(tmp_path, monkeypatch):
    web = tmp_path / "web"
    (web / "assets").mkdir(parents=True)
    (web / "index.html").write_text("<!doctype html><title>app</title>")
    (web / "assets" / "app-123.js").write_text("console.log(1)" * 200)
    (web / "robots.txt").write_text("User-agent: *")
    monkeypatch.setenv("VH_WEB_DIR", str(web))
    config.settings.cache_clear()
    c = make_client()
    assert "app" in c.get("/members/12").text
    r = c.get("/assets/app-123.js", headers={"Accept-Encoding": "gzip"})
    assert r.headers["content-encoding"] == "gzip"
    assert "immutable" in r.headers["cache-control"]
    assert c.get("/robots.txt").text.startswith("User-agent")
    assert c.get("/../../etc/passwd").text.startswith("<!doctype")
    assert c.get("/api/v1/nothing").status_code == 404
    assert Path(web / "index.html").exists()
