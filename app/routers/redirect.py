"""The public short link: record the click, then redirect."""

from typing import Annotated
from urllib.parse import urlsplit

from fastapi import APIRouter, Header, HTTPException, status
from fastapi.responses import RedirectResponse
from sqlalchemy import select

from app.models import Click, Link
from app.security import DbSession

router = APIRouter(tags=["redirect"])


def referrer_host(referer: str | None) -> str:
    """Keep only the website name: full URLs can contain private details."""
    try:
        host = urlsplit(referer or "").hostname
    except ValueError:  # malformed header
        host = None
    return host[:255] if host else "Direct"


@router.get("/{code}", status_code=status.HTTP_302_FOUND)
def follow_link(
    code: str, db: DbSession, referer: Annotated[str | None, Header()] = None
) -> RedirectResponse:
    link = db.scalar(select(Link).where(Link.code == code))
    if link is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Link not found")
    if link.is_expired:
        raise HTTPException(status.HTTP_410_GONE, "This link has expired")

    target_url = link.target_url
    db.add(Click(link_id=link.id, referrer=referrer_host(referer)))
    db.commit()

    # 302 + no-store: browsers must come back each time, so every click counts.
    return RedirectResponse(
        target_url,
        status_code=status.HTTP_302_FOUND,
        headers={"Cache-Control": "no-store"},
    )
