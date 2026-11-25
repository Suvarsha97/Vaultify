"""Database engine, sessions and a connectivity check.

The database comes from DATABASE_URL in .env: the shared Azure database for both
developers (with ?sslmode=require, so connections are encrypted), or a local one.
"""

from collections.abc import Generator

from sqlalchemy import create_engine, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings

settings = get_settings()

engine = create_engine(
    settings.database_url,
    pool_pre_ping=True,  # test a connection before using it (Azure closes idle ones)
    pool_recycle=1800,  # and replace connections every 30 minutes
    connect_args={"connect_timeout": 10},  # a cloud database can take a few seconds
)

SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def check_database() -> bool:
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
        return True
    except SQLAlchemyError:
        return False
