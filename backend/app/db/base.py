"""Base class for all database tables."""

from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    """Every table model (Ticket, Customer, AiRun, ...) inherits from this."""