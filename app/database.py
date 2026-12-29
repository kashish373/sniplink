"""Database engine and per-request session."""

from collections.abc import Iterator

from sqlalchemy import create_engine, event
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.config import settings

is_sqlite = settings.database_url.startswith("sqlite")

if is_sqlite:
    # FastAPI may use a session from different worker threads.
    connect_args = {"check_same_thread": False}
else:
    # Keep PostgreSQL sessions in UTC so "clicks per day" uses UTC days.
    connect_args = {"options": "-c timezone=utc"}

engine = create_engine(settings.database_url, connect_args=connect_args)
SessionLocal = sessionmaker(bind=engine)


class Base(DeclarativeBase):
    pass


if is_sqlite:

    @event.listens_for(engine, "connect")
    def enable_foreign_keys(connection, _record):
        """SQLite ignores foreign keys unless this is set on each connection."""
        connection.execute("PRAGMA foreign_keys=ON")


def get_db() -> Iterator[Session]:
    with SessionLocal() as db:
        yield db
