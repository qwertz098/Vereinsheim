"""Test setup: every test gets its own data folder and database, in development mode with a fresh data key."""

import functools
import json

import pytest
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient
from sqlalchemy import event

from app import api, auth, config, db
from app.auth import THROTTLE
from app.models import Message

ADMIN = {"login": "anna", "password": "correct horse battery"}

# Speed (docs/testing.md), for tests only:
# - The command routes are built once per process and shared by the apps of later tests. They depend only on the
#   command registry, which every module fills once at import, and hold no state of an app: settings, database,
#   worker and error handlers are still set up per test by create_app.
# - scrypt for passwords runs with a small cost factor; a hash keeps its own parameters, so verifying works the same
#   way. test_review_gaps::test_production_scrypt_cost_is_unchanged guards the server's own cost.
api.command_router = functools.cache(api.command_router)
auth._SCRYPT["n"] = 2**10


@pytest.fixture(autouse=True)
def env(tmp_path, monkeypatch):
    monkeypatch.setenv("VH_DEV", "1")
    monkeypatch.setenv("VH_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("VH_DATA_KEY", Fernet.generate_key().decode())
    monkeypatch.setenv("VH_ADMIN_LOGIN", ADMIN["login"])
    monkeypatch.setenv("VH_ADMIN_PASSWORD", ADMIN["password"])
    monkeypatch.delenv("VH_ADMIN_NETS", raising=False)
    monkeypatch.delenv("VH_WEB_DIR", raising=False)
    config.settings.cache_clear()
    THROTTLE.clear()
    yield
    config.settings.cache_clear()
    if db._engine is not None:
        db._engine.dispose()


def make_client(**kwargs) -> TestClient:
    from app import worker
    from app.main import create_app

    # A new app is a start of the server: it marks the jobs still running as cut off (worker.recover). The tests make a
    # second app beside the first, which never stopped, only as another browser: let it finish its jobs before.
    worker.wait(10)
    # TestClient's client address is "testclient"; give it a LAN address so the administration answers.
    return TestClient(create_app(), client=("192.168.1.20", 50000), **kwargs)


@pytest.fixture
def client() -> TestClient:
    return make_client()


@pytest.fixture
def admin(client) -> TestClient:
    """A client signed in as the first administrator, sending the CSRF header like the web app."""
    r = client.post("/api/v1/auth/login", json=ADMIN)
    assert r.status_code == 200, r.text
    client.headers["X-Vereinsheim"] = "1"
    return client


def delete_member(client: TestClient, member_id: int):
    """Delete a member for good as the board does: with the member's name typed again."""
    m = client.get(f"/api/v1/members/{member_id}").json()
    return client.request("DELETE", f"/api/v1/members/{member_id}",
                          json={"confirm": f"{m['first_name']} {m['last_name']}"})


@event.listens_for(Message, "after_insert")
@event.listens_for(Message, "after_update")
def _names_have_their_ids(_mapper, _conn, msg: Message) -> None:
    """Whatever a test sends: a message that names members names their ids too (`messages.named`), or the log could
    not forget somebody deleted for good (final review c 3)."""
    if msg.audience_kind == "members":
        assert len(json.loads(msg.audience_ids)) == len(json.loads(msg.audience_names)), "use messages.named"


from tests.sharing import computers, shared, two  # noqa: E402, F401 (fixtures)


def drop_later_tables() -> list[str]:
    """Statements that take away the tables of the migrations after 2: a development state (version 1 with the modules'
    tables) never had them."""
    from app import migrations

    now, then = ({t for t, _ in migrations._expected(v)[0]} for v in (len(migrations.MIGRATIONS), 2))
    return [f"DROP TABLE IF EXISTS {t}" for t in sorted(now - then)]
