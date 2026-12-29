from datetime import timedelta

import pytest
from sqlalchemy import func, select

from app.models import Click, utc_now
from app.rate_limit import RateLimiter
from app.routers import links


def test_create_link_with_random_code(create_link, asha):
    response = create_link(asha)
    assert response.status_code == 201
    link = response.json()
    assert len(link["code"]) == 7
    assert link["short_url"] == f"http://testserver/{link['code']}"
    assert link["target_url"] == "https://example.com/page"


def test_create_link_with_custom_code(create_link, asha):
    assert create_link(asha, custom_code="my-link").json()["code"] == "my-link"


@pytest.mark.parametrize(
    "url", ["javascript:alert(1)", "ftp://example.com", "example.com", "http://", ""]
)
def test_only_http_and_https_urls_are_allowed(create_link, asha, url):
    assert create_link(asha, target_url=url).status_code == 422


@pytest.mark.parametrize("code", ["ab", "has space", "a/b", "api", "DOCS", "x" * 31])
def test_bad_or_reserved_custom_codes_are_rejected(create_link, asha, code):
    assert create_link(asha, custom_code=code).status_code == 422


def test_duplicate_custom_code_is_rejected(create_link, asha, ravi):
    assert create_link(asha, custom_code="taken").status_code == 201
    assert create_link(asha, custom_code="taken").status_code == 409
    assert create_link(ravi, custom_code="taken").status_code == 409


def test_random_code_collision_is_retried(create_link, asha, monkeypatch):
    create_link(asha, custom_code="same123")
    codes = iter(["same123", "new1234"])
    monkeypatch.setattr(links, "generate_code", lambda: next(codes))
    assert create_link(asha).json()["code"] == "new1234"


def test_users_only_see_their_own_links(client, create_link, asha, ravi):
    create_link(asha, custom_code="ashas")
    create_link(ravi, custom_code="ravis")
    response = client.get("/api/links", headers=asha)
    assert [link["code"] for link in response.json()] == ["ashas"]


def test_users_cannot_manage_other_users_links(client, create_link, asha, ravi):
    create_link(asha, custom_code="ashas")
    assert client.get("/api/links/ashas/analytics", headers=ravi).status_code == 404
    assert client.delete("/api/links/ashas", headers=ravi).status_code == 404
    assert client.get("/ashas").status_code == 302  # it still exists


def test_delete_link_removes_its_clicks(client, db, create_link, asha):
    create_link(asha, custom_code="gone")
    client.get("/gone")
    assert db.scalar(select(func.count(Click.id))) == 1
    assert client.delete("/api/links/gone", headers=asha).status_code == 204
    assert client.get("/gone").status_code == 404
    assert client.delete("/api/links/gone", headers=asha).status_code == 404
    assert db.scalar(select(func.count(Click.id))) == 0


def test_expiry_must_be_in_future_and_have_a_timezone(create_link, asha):
    past = (utc_now() - timedelta(minutes=1)).isoformat()
    assert create_link(asha, expires_at=past).status_code == 422
    assert create_link(asha, expires_at="2999-01-01T00:00:00").status_code == 422


def test_rate_limit_is_per_user(create_link, asha, ravi):
    for _ in range(5):
        assert create_link(asha).status_code == 201
    blocked = create_link(asha)
    assert blocked.status_code == 429
    assert 1 <= int(blocked.headers["Retry-After"]) <= 60
    assert create_link(ravi).status_code == 201


def test_rate_limit_window_moves_with_time(monkeypatch):
    now = 1000.0
    monkeypatch.setattr("app.rate_limit.time.monotonic", lambda: now)
    limiter = RateLimiter(max_requests=2, window_seconds=60)
    assert limiter.check(1) == 0
    now += 30
    assert limiter.check(1) == 0
    assert limiter.check(1) == 30
    now += 30  # the first request is now outside the window
    assert limiter.check(1) == 0
    assert limiter.check(1) == 30
