"""Database engine, sessions and a connectivity check."""

from collections.abc import Generator

from sqlalchemy import create_engine, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings

settings = get_settings()

# One engine for the whole app. It manages a pool of reusable connections.
engine = create_engine(
    settings.database_url,
    pool_pre_ping=True,  # test a connection before using it; replaces dead ones
    connect_args={"connect_timeout": 3},  # fail fast if PostgreSQL is not running
)

SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def get_db() -> Generator[Session, None, None]:
    """Give each API request its own session and always close it afterwards."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def check_database() -> bool:
    """Return True if PostgreSQL answers a simple query."""
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
        return True
    except SQLAlchemyError:
        return False
