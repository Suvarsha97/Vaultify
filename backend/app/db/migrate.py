"""Bring the database schema up to date, keeping every existing row.

Run from the backend folder (after every pull that adds a migration):
    python -m app.db.migrate

It works out what to do by itself:
  - empty database      -> create all tables, then mark them as up to date
  - existing database   -> mark it as the baseline (the first time), then apply new migrations
  - already migrated     -> apply only the migrations it has not had yet
The backend also runs this automatically when it starts.
"""

from pathlib import Path

from alembic import command
from alembic.config import Config
from alembic.runtime.migration import MigrationContext
from alembic.script import ScriptDirectory
from sqlalchemy import inspect

from app.db import models  # noqa: F401  (registers every table)
from app.db.base import Base
from app.db.session import engine

BACKEND_DIR = Path(__file__).resolve().parents[2]
BASELINE = "0001"


def _config() -> Config:
    config = Config(str(BACKEND_DIR / "alembic.ini"))
    config.set_main_option("script_location", str(BACKEND_DIR / "migrations"))
    config.attributes["configure_logger"] = False  # keep Vaultify's own JSON logging
    return config


def migrate() -> str:
    """Upgrade the schema; returns a short description of what was done."""
    tables = set(inspect(engine).get_table_names())
    config = _config()
    if not tables - {"alembic_version"}:
        Base.metadata.create_all(engine)
        command.stamp(config, "head")
        return "created all tables"
    if "alembic_version" not in tables:
        command.stamp(config, BASELINE)  # an existing database from before migrations
    command.upgrade(config, "head")
    return "schema up to date"


def stamp_head() -> None:
    """After creating every table from the models (the seed), record the latest revision."""
    command.stamp(_config(), "head")


def current_revision() -> str | None:
    """The revision the database is at (None before migrations were introduced)."""
    with engine.connect() as connection:
        return MigrationContext.configure(connection).get_current_revision()


def head_revision() -> str:
    """The newest revision in migrations/versions."""
    return ScriptDirectory.from_config(_config()).get_current_head()


if __name__ == "__main__":
    print(f"Database: {migrate()} (revision {current_revision()}).")
