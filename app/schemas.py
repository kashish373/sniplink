"""Shapes of the JSON the API accepts and returns."""

from datetime import date, datetime, timezone
from typing import Annotated

from pydantic import AwareDatetime, BaseModel, Field, HttpUrl, field_validator

# Names that would clash with the app's own pages.
RESERVED_CODES = {"api", "docs", "redoc", "static"}


class UserCreate(BaseModel):
    username: str = Field(pattern=r"^[A-Za-z0-9_]{3,30}$")
    password: str = Field(min_length=8, max_length=128)


class UserOut(BaseModel):
    id: int
    username: str


class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"


class LinkCreate(BaseModel):
    target_url: HttpUrl  # accepts only http:// and https://
    custom_code: Annotated[str, Field(pattern=r"^[A-Za-z0-9_-]{3,30}$")] | None = None
    expires_at: AwareDatetime | None = None  # must include a timezone

    @field_validator("custom_code")
    @classmethod
    def code_is_not_reserved(cls, value: str | None) -> str | None:
        if value and value.lower() in RESERVED_CODES:
            raise ValueError("This name is reserved")
        return value

    @field_validator("expires_at")
    @classmethod
    def expiry_is_in_future(cls, value: datetime | None) -> datetime | None:
        if value and value <= datetime.now(timezone.utc):
            raise ValueError("Expiry must be in the future")
        return value


class LinkOut(BaseModel):
    code: str
    short_url: str
    target_url: str
    created_at: datetime
    expires_at: datetime | None
    is_expired: bool
    total_clicks: int


class DayCount(BaseModel):
    day: date
    clicks: int


class ReferrerCount(BaseModel):
    referrer: str
    clicks: int


class Analytics(BaseModel):
    code: str
    total_clicks: int
    clicks_per_day: list[DayCount]
    top_referrers: list[ReferrerCount]
