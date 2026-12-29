"""Shared test setup.

Tests use a temporary SQLite database. Set TEST_DATABASE_URL to use another
one, but only an empty one: its tables are dropped after every test.
"""

import os
import tempfile
from pathlib import Path

# These must be set before the app is imported, because it reads them on import.
temp_dir = tempfile.TemporaryDirectory()
default_url = f"sqlite:///{Path(temp_dir.name) / 'test.db'}"
os.environ["DATABASE_URL"] = os.environ.get("TEST_DATABASE_URL", default_url)
os.environ["SECRET_KEY"] = "test-only-secret-key-that-is-long-enough"
os.environ["BASE_URL"] = "http://testserver"
os.environ["ACCESS_TOKEN_MINUTES"] = "60"
os.environ["RATE_LIMIT_REQUESTS"] = "5"
os.environ["RATE_LIMIT_WINDOW_SECONDS"] = "60"

import pytest
from fastapi.testclient import TestClient

from app.database import Base, SessionLocal, engine
from app.main import app
from app.rate_limit import link_limiter

PASSWORD = "correct-horse-1"


@pytest.fixture
def client():
    link_limiter.reset()
    with TestClient(app, follow_redirects=False) as test_client:
        yield test_client
    Base.metadata.drop_all(engine)


@pytest.fixture
def db(client):
    with SessionLocal() as session:
        yield session


@pytest.fixture
def login(client):
    """Returns a function that registers a user and gives back their auth header."""

    def _login(username: str) -> dict[str, str]:
        client.post(
            "/api/auth/register", json={"username": username, "password": PASSWORD}
        )
        response = client.post(
            "/api/auth/login", data={"username": username, "password": PASSWORD}
        )
        return {"Authorization": f"Bearer {response.json()['access_token']}"}

    return _login


@pytest.fixture
def asha(login):
    return login("asha")


@pytest.fixture
def ravi(login):
    return login("ravi")


@pytest.fixture
def create_link(client):
    def _create_link(headers, **fields):
        body = {"target_url": "https://example.com/page", **fields}
        return client.post("/api/links", json=body, headers=headers)

    return _create_link
