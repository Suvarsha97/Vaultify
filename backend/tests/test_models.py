"""Checks on the table definitions. These run without a database."""

from app.db import models  # noqa: F401
from app.db.base import Base
from app.db.enums import CUSTOMER_STATUS_LABEL, TicketStatus

EXPECTED_TABLES = {
    "customers",
    "agents",
    "tickets",
    "ticket_sources",
    "ticket_attachments",
    "ai_runs",
    "trace_events",
    "ai_feedback",
    "audit_events",
    "kb_suggestions",
    "password_reset_tokens",
    "security_events",
    "notifications",
    "card_products",
    "customer_profiles",
    "bank_accounts",
    "cards",
    "card_actions",
    "scheduled_payments",
    "ticket_embeddings",
    "incidents",
    "incident_tickets",
}


def test_all_tables_are_defined():
    assert set(Base.metadata.tables) == EXPECTED_TABLES


def test_ticket_has_key_attributes():
    columns = set(Base.metadata.tables["tickets"].columns.keys())
    for name in [
        "ticket_id",
        "customer_id",
        "redacted_description",
        "summary",
        "ai_suggested_priority",
        "priority",
        "priority_reason",
        "priority_overridden",
        "confidence_level",
        "draft_reply",
        "final_reply",
        "info_request_message",
        "status",
    ]:
        assert name in columns, f"tickets.{name} is missing"


def test_every_status_has_a_customer_label():
    assert set(CUSTOMER_STATUS_LABEL) == set(TicketStatus)
