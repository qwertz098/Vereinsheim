"""Test setup: every test gets its own data folder and database, in development mode with a fresh data key."""

import functools

import pytest
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient

from app import api, auth, config, db
from app.auth import THROTTLE

ADMIN = {"login": "anna", "password": "correct horse battery"}

# Speed (docs/testing.md): the routes come from the command registry, which is the same for every test, so they are
# built once per test process instead of once per app; scrypt for passwords runs with a small cost factor (the hash
# keeps its parameters, so verifying works the same way).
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
    from app.main import create_app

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
