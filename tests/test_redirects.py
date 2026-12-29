from datetime import datetime, timedelta, timezone

from sqlalchemy import select

from app.models import Click, Link, utc_now


def test_redirect_goes_to_target_and_records_click(client, create_link, asha):
    create_link(asha, custom_code="page")
    response = client.get("/page")
    assert response.status_code == 302
    assert response.headers["Location"] == "https://example.com/page"
    assert response.headers["Cache-Control"] == "no-store"
    assert client.get("/api/links", headers=asha).json()[0]["total_clicks"] == 1


def test_unknown_code_gives_404(client):
    assert client.get("/missing").status_code == 404


def test_expired_link_gives_410_and_records_nothing(client, db, create_link, asha):
    expires = (utc_now() + timedelta(hours=1)).isoformat()
    create_link(asha, custom_code="sale", expires_at=expires)
    assert client.get("/sale").status_code == 302

    db.scalar(select(Link)).expires_at = utc_now() - timedelta(seconds=1)
    db.commit()

    assert client.get("/sale").status_code == 410
    link = client.get("/api/links", headers=asha).json()[0]
    assert link["is_expired"] is True
    assert link["total_clicks"] == 1


def test_analytics_of_unclicked_link_is_empty(client, create_link, asha):
    create_link(asha, custom_code="quiet")
    assert client.get("/api/links/quiet/analytics", headers=asha).json() == {
        "code": "quiet",
        "total_clicks": 0,
        "clicks_per_day": [],
        "top_referrers": [],
    }


def test_analytics_groups_clicks_by_day(client, db, create_link, asha):
    create_link(asha, custom_code="busy")
    create_link(asha, custom_code="other")
    client.get("/other")  # must not be counted
    link = db.scalar(select(Link).where(Link.code == "busy"))
    for day, hour in [(1, 0), (1, 23), (3, 12)]:
        when = datetime(2026, 1, day, hour, 30, tzinfo=timezone.utc)
        db.add(Click(link_id=link.id, clicked_at=when))
    db.commit()

    stats = client.get("/api/links/busy/analytics", headers=asha).json()
    assert stats["total_clicks"] == 3
    assert stats["clicks_per_day"] == [
        {"day": "2026-01-01", "clicks": 2},
        {"day": "2026-01-03", "clicks": 1},
    ]


def test_analytics_ranks_referrers_by_website(client, create_link, asha):
    create_link(asha, custom_code="page")
    for referer in ["https://google.com/search?q=private", "https://google.com/"]:
        client.get("/page", headers={"Referer": referer})
    client.get("/page")
    client.get("/page", headers={"Referer": "http://[broken"})
    client.get("/page", headers={"Referer": "https://github.com/x"})

    stats = client.get("/api/links/page/analytics", headers=asha).json()
    assert stats["top_referrers"] == [
        {"referrer": "Direct", "clicks": 2},
        {"referrer": "google.com", "clicks": 2},
        {"referrer": "github.com", "clicks": 1},
    ]


def test_home_page_loads(client):
    response = client.get("/")
    assert response.status_code == 200
    assert "SnipLink" in response.text
