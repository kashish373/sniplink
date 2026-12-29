from datetime import timedelta

import jwt
import pytest
from sqlalchemy import select

from app.config import settings
from app.models import User, utc_now
from tests.conftest import PASSWORD


def register(client, username="asha", password=PASSWORD):
    return client.post(
        "/api/auth/register", json={"username": username, "password": password}
    )


def test_register_hashes_password_and_does_not_return_it(client, db):
    response = register(client)
    assert response.status_code == 201
    assert response.json() == {"id": 1, "username": "asha"}
    stored = db.scalar(select(User)).password_hash
    assert PASSWORD not in stored
    assert stored.startswith("$argon2")


def test_duplicate_username_is_rejected_ignoring_case(client):
    register(client, "asha")
    assert register(client, "ASHA").status_code == 409


@pytest.mark.parametrize(
    "username, password", [("ab", PASSWORD), ("bad name", PASSWORD), ("asha", "short")]
)
def test_invalid_registration_is_rejected(client, username, password):
    assert register(client, username, password).status_code == 422


def test_login_works_with_correct_password(client):
    register(client)
    response = client.post(
        "/api/auth/login", data={"username": "Asha", "password": PASSWORD}
    )
    assert response.status_code == 200
    headers = {"Authorization": f"Bearer {response.json()['access_token']}"}
    assert client.get("/api/links", headers=headers).status_code == 200


@pytest.mark.parametrize("username", ["asha", "nobody"])
def test_bad_login_gives_the_same_error(client, username):
    register(client)
    response = client.post(
        "/api/auth/login", data={"username": username, "password": "wrong-password"}
    )
    assert response.status_code == 401
    assert response.json()["detail"] == "Wrong username or password"


def make_token(secret=settings.secret_key, **changes):
    payload = {"sub": "1", "exp": utc_now() + timedelta(minutes=5), **changes}
    return jwt.encode(payload, secret, algorithm="HS256")


def test_invalid_tokens_are_rejected(client):
    register(client)
    bad_tokens = [
        "not-a-token",
        make_token(exp=utc_now() - timedelta(minutes=1)),
        make_token(secret="another-secret-key-that-is-long-enough"),
        make_token(sub="999"),
        make_token(sub="abc"),
    ]
    for token in bad_tokens:
        headers = {"Authorization": f"Bearer {token}"}
        assert client.get("/api/links", headers=headers).status_code == 401
    good = {"Authorization": f"Bearer {make_token()}"}
    assert client.get("/api/links", headers=good).status_code == 200


def test_link_endpoints_need_login(client):
    assert client.get("/api/links").status_code == 401
    assert client.post("/api/links", json={}).status_code == 401
    assert client.delete("/api/links/abc").status_code == 401
    assert client.get("/api/links/abc/analytics").status_code == 401
