"""Application settings, read from environment variables or a .env file."""

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # No default on purpose: the app refuses to start without a real secret.
    secret_key: str = Field(min_length=32)
    database_url: str = "sqlite:///./sniplink.db"
    base_url: str = "http://localhost:8000"
    access_token_minutes: int = Field(default=60, gt=0)
    rate_limit_requests: int = Field(default=10, gt=0)
    rate_limit_window_seconds: int = Field(default=60, gt=0)


settings = Settings()
