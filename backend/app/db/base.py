"""Base class for all database tables."""

from sqlalchemy import MetaData
from sqlalchemy.orm import DeclarativeBase

# Predictable names for keys, indexes and constraints, e.g. ck_tickets_status.
# This makes database error messages readable and avoids name clashes.
NAMING_CONVENTION = {
    "ix": "ix_%(table_name)s_%(column_0_name)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(column_0_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


class Base(DeclarativeBase):
    """Every table model (Ticket, Customer, AiRun, ...) inherits from this."""

    metadata = MetaData(naming_convention=NAMING_CONVENTION)
