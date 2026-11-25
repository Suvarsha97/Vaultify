"""Ticket lifecycle: assignment, specialist queues and reopening.

Adds columns and allowed values only; every existing row is kept.

Revision ID: 0007
Revises: 0006
Create Date: 2026-11-25
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None

QUEUES = ["fraud_disputes", "cards_payments", "lending", "accounts_investments"]
STATUSES_BEFORE = [
    "manual_triage",
    "draft_ready",
    "info_requested",
    "info_received",
    "escalated",
    "rejected",
    "approved",
    "closed",
]
STATUSES_AFTER = [*STATUSES_BEFORE, "reopened"]
ACTIONS_BEFORE = [
    "TICKET_CREATED",
    "PII_REDACTED",
    "AI_ANALYSIS_COMPLETED",
    "AI_RUN_FAILED",
    "PRIORITY_SET",
    "PRIORITY_OVERRIDDEN",
    "DRAFT_GENERATED",
    "SAFE_ACK_GENERATED",
    "CONFIDENCE_ASSESSED",
    "AGENT_EDITED",
    "PRIORITY_CHANGED_BY_AGENT",
    "INFO_REQUESTED",
    "INFO_RECEIVED",
    "ATTACHMENT_UPLOADED",
    "APPROVED",
    "REJECTED",
    "ESCALATED",
    "CLOSED",
    "KB_SUGGESTION_CREATED",
    "KB_SUGGESTION_PROMOTED",
    "KB_SUGGESTION_DISCARDED",
]
ACTIONS_AFTER = [*ACTIONS_BEFORE, "ASSIGNED", "REOPENED", "RESOLUTION_CONFIRMED"]


def _allowed(name: str, table: str, column: str, values: list[str]) -> None:
    """Replace a CHECK constraint that lists the allowed values of a column."""
    op.drop_constraint(name, table, type_="check")
    listed = ", ".join(f"'{value}'" for value in values)
    op.create_check_constraint(name, table, f"{column} IN ({listed})")


def upgrade() -> None:
    # Staff: which specialist queues each person works on. Existing staff get every
    # queue, so nobody loses access to escalated tickets; an admin can narrow it later.
    op.add_column(
        "agents", sa.Column("queues", JSONB(), nullable=False, server_default=sa.text("'[]'"))
    )
    op.execute(
        "UPDATE agents SET queues = "
        '\'["fraud_disputes", "cards_payments", "lending", "accounts_investments"]\'::jsonb'
    )

    # Tickets: who is working on it, which queue owns it, how often it was reopened.
    op.add_column("tickets", sa.Column("assigned_agent_code", sa.String(20), nullable=True))
    op.create_foreign_key(
        "fk_tickets_assigned_agent_code_agents",
        "tickets",
        "agents",
        ["assigned_agent_code"],
        ["agent_code"],
    )
    op.create_index("ix_tickets_assigned_agent_code", "tickets", ["assigned_agent_code"])
    op.add_column("tickets", sa.Column("specialist_queue", sa.String(40), nullable=True))
    op.create_check_constraint(
        "ck_tickets_specialist_queue",
        "tickets",
        "specialist_queue IN (" + ", ".join(f"'{q}'" for q in QUEUES) + ")",
    )
    op.add_column(
        "tickets",
        sa.Column("reopen_count", sa.Integer(), nullable=False, server_default=sa.text("0")),
    )

    _allowed("ck_tickets_status", "tickets", "status", STATUSES_AFTER)
    _allowed("ck_audit_events_action", "audit_events", "action", ACTIONS_AFTER)


def downgrade() -> None:
    _allowed("ck_audit_events_action", "audit_events", "action", ACTIONS_BEFORE)
    _allowed("ck_tickets_status", "tickets", "status", STATUSES_BEFORE)
    op.drop_column("tickets", "reopen_count")
    op.drop_constraint("ck_tickets_specialist_queue", "tickets", type_="check")
    op.drop_column("tickets", "specialist_queue")
    op.drop_index("ix_tickets_assigned_agent_code", "tickets")
    op.drop_constraint("fk_tickets_assigned_agent_code_agents", "tickets", type_="foreignkey")
    op.drop_column("tickets", "assigned_agent_code")
    op.drop_column("agents", "queues")
