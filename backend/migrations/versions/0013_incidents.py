"""Smart incident detection: ticket embeddings, incidents and their linked tickets.

Three new tables and a numbering sequence; widens the allowed AI run types ("incident")
and audit actions. Every existing row is kept.

Revision ID: 0013
Revises: 0012
Create Date: 2026-11-26
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import ARRAY, REAL

revision = "0013"
down_revision = "0012"
branch_labels = None
depends_on = None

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
    "ASSIGNED",
    "REOPENED",
    "RESOLUTION_CONFIRMED",
    "PROFILE_CREATED",
    "PROFILE_UPDATED",
    "CARD_BLOCKED",
    "CARD_UNBLOCKED",
    "PAYMENT_OUTCOME_RECORDED",
]
NEW_ACTIONS = [
    "INCIDENT_DETECTED",
    "INCIDENT_LINKED",
    "INCIDENT_CONFIRMED",
    "INCIDENT_DISMISSED",
    "INCIDENT_RESOLVED",
    "INCIDENT_RESPONSE_APPROVED",
]


def _in(column: str, values: list[str]) -> str:
    return f"{column} IN (" + ", ".join(f"'{v}'" for v in values) + ")"


def _checks(actions: list[str], run_types: list[str]) -> None:
    op.drop_constraint("ck_audit_events_action", "audit_events", type_="check")
    op.create_check_constraint("ck_audit_events_action", "audit_events", _in("action", actions))
    op.drop_constraint("ck_ai_runs_run_type", "ai_runs", type_="check")
    op.create_check_constraint("ck_ai_runs_run_type", "ai_runs", _in("run_type", run_types))


def _agent(column: str) -> sa.Column:
    return sa.Column(
        column,
        sa.String(20),
        sa.ForeignKey("agents.agent_code", name=f"fk_incidents_{column}_agents"),
        nullable=True,
    )


def upgrade() -> None:
    op.execute("CREATE SEQUENCE incident_number_seq START WITH 1")
    op.create_table(
        "ticket_embeddings",
        sa.Column(
            "ticket_id",
            sa.String(20),
            sa.ForeignKey(
                "tickets.ticket_id",
                ondelete="CASCADE",
                name="fk_ticket_embeddings_ticket_id_tickets",
            ),
            primary_key=True,
        ),
        sa.Column("model", sa.String(80), nullable=False),
        sa.Column("vector", ARRAY(REAL()), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
    )
    op.create_index("ix_ticket_embeddings_created_at", "ticket_embeddings", ["created_at"])

    op.create_table(
        "incidents",
        sa.Column("incident_id", sa.String(20), primary_key=True),
        sa.Column("status", sa.String(40), nullable=False),
        sa.Column("title", sa.String(160), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("common_complaints", sa.Text(), nullable=False),
        sa.Column("category", sa.String(40), nullable=False),
        sa.Column("centroid", ARRAY(REAL()), nullable=False),
        sa.Column("embedding_model", sa.String(80), nullable=False),
        sa.Column("ticket_count", sa.Integer(), nullable=False),
        sa.Column("suggested_response", sa.Text(), nullable=False),
        sa.Column("approved_response", sa.Text(), nullable=True),
        _agent("response_approved_by"),
        sa.Column("response_approved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "ai_run_id",
            sa.Uuid(),
            sa.ForeignKey("ai_runs.run_id", name="fk_incidents_ai_run_id_ai_runs"),
            nullable=True,
        ),
        sa.Column(
            "detected_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        _agent("confirmed_by"),
        sa.Column("confirmed_at", sa.DateTime(timezone=True), nullable=True),
        _agent("resolved_by"),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
        _agent("dismissed_by"),
        sa.Column("dismissed_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            _in("status", ["suspected", "confirmed", "resolved", "dismissed"]),
            name="ck_incidents_status",
        ),
    )
    op.create_index("ix_incidents_status", "incidents", ["status"])
    op.create_index("ix_incidents_detected_at", "incidents", ["detected_at"])

    op.create_table(
        "incident_tickets",
        sa.Column(
            "incident_id",
            sa.String(20),
            sa.ForeignKey(
                "incidents.incident_id",
                ondelete="CASCADE",
                name="fk_incident_tickets_incident_id_incidents",
            ),
            primary_key=True,
        ),
        sa.Column(
            "ticket_id",
            sa.String(20),
            sa.ForeignKey(
                "tickets.ticket_id",
                ondelete="CASCADE",
                name="fk_incident_tickets_ticket_id_tickets",
            ),
            primary_key=True,
        ),
        sa.Column("similarity", sa.Float(), nullable=True),
        sa.Column("linked_by", sa.String(20), nullable=False),
        sa.Column(
            "linked_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
    )
    op.create_index("ix_incident_tickets_ticket_id", "incident_tickets", ["ticket_id"])
    _checks([*ACTIONS_BEFORE, *NEW_ACTIONS], ["triage", "draft", "chat", "profile", "incident"])


def downgrade() -> None:
    op.execute(
        "DELETE FROM audit_events WHERE action IN ("
        + ", ".join(f"'{a}'" for a in NEW_ACTIONS)
        + ")"
    )
    op.drop_table("incident_tickets")
    op.drop_table("incidents")
    op.execute(
        "DELETE FROM trace_events WHERE run_id IN "
        "(SELECT run_id FROM ai_runs WHERE run_type = 'incident')"
    )
    op.execute("DELETE FROM ai_runs WHERE run_type = 'incident'")
    _checks(ACTIONS_BEFORE, ["triage", "draft", "chat", "profile"])
    op.drop_table("ticket_embeddings")
    op.execute("DROP SEQUENCE incident_number_seq")
