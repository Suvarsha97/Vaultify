"""The full ticket pipeline against PostgreSQL (rolled back after each test)."""

import re

import pytest

from app.ai.fake_provider import FakeProvider
from app.db.enums import (
    AuditAction,
    ConfidenceLevel,
    DraftType,
    ErrorCategory,
    Priority,
    RunStatus,
    SpanStatus,
    TicketStatus,
)
from app.schemas.ticket import TicketCreate
from app.services.ticket_pipeline import create_ticket

ATM_TICKET = TicketCreate(
    product="payments",
    subject="ATM cash not dispensed",
    description="Hi, this is Test. Rs 10,000 was debited at an ATM but no cash came out. "
    "Card 4111 1111 1111 1111.",
)


def test_normal_ticket_is_analysed_drafted_and_saved(db_session, customer):
    ticket = create_ticket(db_session, customer, ATM_TICKET, FakeProvider())

    assert re.fullmatch(r"VLT-\d{4}-\d+", ticket.ticket_id)
    assert ticket.intent == "atm_cash_not_dispensed"
    assert ticket.priority == Priority.P1
    assert ticket.status == TicketStatus.DRAFT_READY
    assert ticket.draft_type == DraftType.GROUNDED
    assert ticket.draft_reply.startswith("Dear Test,")
    assert "[KB-POL-ATM-01]" in ticket.draft_reply
    assert [source.kb_doc_id for source in ticket.sources][0] == "KB-POL-ATM-01"


def test_pii_is_redacted_and_raw_text_kept_once(db_session, customer):
    ticket = create_ticket(db_session, customer, ATM_TICKET, FakeProvider())
    assert "4111" not in ticket.redacted_description
    assert "<CREDIT_CARD>" in ticket.redacted_description
    assert "Test" not in ticket.redacted_description  # the customer's own name
    assert "4111" in ticket.description  # the raw text is stored once
    pii_event = next(e for e in ticket.audit_events if e.action == AuditAction.PII_REDACTED)
    assert pii_event.details["entity_counts"]["CREDIT_CARD"] == 1
    assert "4111" not in str(pii_event.details)


def test_run_and_trace_are_recorded(db_session, customer):
    ticket = create_ticket(db_session, customer, ATM_TICKET, FakeProvider())
    run = ticket.ai_runs[-1]
    assert run.status == RunStatus.SUCCESS
    assert len(run.trace_id) == 32
    assert [e.span_name for e in run.trace_events] == [
        "input_validation",
        "pii_redaction",
        "llm_analysis",
        "business_rules",
        "retrieval",
        "draft_generation",
        "grounding_check",
        "confidence",
        "save_ticket",
    ]
    assert all(e.trace_id == run.trace_id for e in run.trace_events)


def test_rules_override_the_ai_priority(db_session, customer):
    data = TicketCreate(
        product="cards", subject="Card not working", description="My card is not working, urgent!"
    )
    ticket = create_ticket(db_session, customer, data, FakeProvider())
    assert ticket.ai_suggested_priority == Priority.P1  # the fake model thinks it is urgent
    assert ticket.priority == Priority.P3  # the rules decide
    assert ticket.priority_overridden
    actions = [e.action for e in ticket.audit_events]
    assert AuditAction.PRIORITY_OVERRIDDEN in actions


def test_unknown_topic_goes_to_manual_triage(db_session, customer):
    data = TicketCreate(product="other", subject="Hello", description="hi penny how are you today")
    ticket = create_ticket(db_session, customer, data, FakeProvider())
    assert ticket.status == TicketStatus.MANUAL_TRIAGE
    assert ticket.confidence_level == ConfidenceLevel.LOW
    assert ticket.draft_type == DraftType.SAFE_ACK
    assert ticket.sources == []


@pytest.mark.parametrize(
    ("mode", "error"),
    [
        ("timeout", ErrorCategory.TIMEOUT),
        ("quota", ErrorCategory.QUOTA),
        ("invalid_output", ErrorCategory.INVALID_OUTPUT),
    ],
)
def test_ai_failure_still_saves_the_ticket(db_session, customer, mode, error):
    ticket = create_ticket(db_session, customer, ATM_TICKET, FakeProvider(mode=mode))

    assert ticket.status == TicketStatus.MANUAL_TRIAGE
    assert ticket.priority == Priority.P3  # safe default, flagged for review
    assert ticket.draft_type == DraftType.SAFE_ACK
    run = ticket.ai_runs[-1]
    assert run.status == RunStatus.FAILED
    assert run.error_type == error
    failed_span = next(e for e in run.trace_events if e.status == SpanStatus.ERROR)
    assert failed_span.span_name == "llm_analysis"
    assert AuditAction.AI_RUN_FAILED in [e.action for e in ticket.audit_events]


def test_slow_call_is_measured(db_session, customer):
    ticket = create_ticket(
        db_session, customer, ATM_TICKET, FakeProvider(mode="slow", slow_seconds=0.3)
    )
    assert ticket.ai_runs[-1].latency_ms >= 600  # analysis and draft each wait 0.3 s
