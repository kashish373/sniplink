"""Create, list, delete and analyse the logged-in user's links."""

import secrets
import string

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.config import settings
from app.models import Click, Link, User
from app.rate_limit import limit_link_creation
from app.schemas import Analytics, DayCount, LinkCreate, LinkOut, ReferrerCount
from app.security import CurrentUser, DbSession

router = APIRouter(prefix="/api/links", tags=["links"])

CODE_CHARACTERS = string.ascii_letters + string.digits
CODE_LENGTH = 7
MAX_CODE_ATTEMPTS = 5
TOP_REFERRERS = 5


def generate_code() -> str:
    return "".join(secrets.choice(CODE_CHARACTERS) for _ in range(CODE_LENGTH))


def to_link_out(link: Link, total_clicks: int) -> LinkOut:
    return LinkOut(
        code=link.code,
        short_url=f"{settings.base_url.rstrip('/')}/{link.code}",
        target_url=link.target_url,
        created_at=link.created_at,
        expires_at=link.expires_at,
        is_expired=link.is_expired,
        total_clicks=total_clicks,
    )


def get_own_link(code: str, user: User, db: Session) -> Link:
    """Find a link owned by this user.

    Someone else's link also gives 404, so its existence is not revealed.
    """
    link = db.scalar(select(Link).where(Link.code == code, Link.owner_id == user.id))
    if link is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Link not found")
    return link


@router.post(
    "",
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(limit_link_creation)],
)
def create_link(data: LinkCreate, user: CurrentUser, db: DbSession) -> LinkOut:
    owner_id = user.id
    # The database's unique constraint decides whether a code is free. Checking
    # first and inserting later would let two requests claim the same code.
    for _ in range(MAX_CODE_ATTEMPTS):
        link = Link(
            code=data.custom_code or generate_code(),
            target_url=str(data.target_url),
            owner_id=owner_id,
            expires_at=data.expires_at,
        )
        db.add(link)
        try:
            db.commit()
            return to_link_out(link, total_clicks=0)
        except IntegrityError:
            db.rollback()
            if data.custom_code:
                raise HTTPException(
                    status.HTTP_409_CONFLICT, "This custom name is already taken"
                )
    raise HTTPException(
        status.HTTP_503_SERVICE_UNAVAILABLE, "Could not generate a code, try again"
    )


@router.get("")
def list_links(user: CurrentUser, db: DbSession) -> list[LinkOut]:
    # The outer join keeps links that have no clicks yet.
    rows = db.execute(
        select(Link, func.count(Click.id))
        .outerjoin(Click, Click.link_id == Link.id)
        .where(Link.owner_id == user.id)
        .group_by(Link.id)
        .order_by(Link.id.desc())
    )
    return [to_link_out(link, total_clicks) for link, total_clicks in rows]


@router.delete("/{code}", status_code=status.HTTP_204_NO_CONTENT)
def delete_link(code: str, user: CurrentUser, db: DbSession) -> None:
    db.delete(get_own_link(code, user, db))
    db.commit()  # the foreign key's ON DELETE CASCADE removes its clicks


@router.get("/{code}/analytics")
def link_analytics(code: str, user: CurrentUser, db: DbSession) -> Analytics:
    link = get_own_link(code, user, db)
    clicks = func.count(Click.id)

    total = db.scalar(select(clicks).where(Click.link_id == link.id))

    day = func.date(Click.clicked_at)
    per_day = db.execute(
        select(day, clicks).where(Click.link_id == link.id).group_by(day).order_by(day)
    )
    referrers = db.execute(
        select(Click.referrer, clicks)
        .where(Click.link_id == link.id)
        .group_by(Click.referrer)
        .order_by(clicks.desc(), Click.referrer)
        .limit(TOP_REFERRERS)
    )
    return Analytics(
        code=link.code,
        total_clicks=total,
        clicks_per_day=[DayCount(day=d, clicks=n) for d, n in per_day],
        top_referrers=[ReferrerCount(referrer=r, clicks=n) for r, n in referrers],
    )
