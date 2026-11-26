"""Incident groups: one reply, approved once, sent to every ticket in the incident.

Adds the group reply to incidents, records on each linked ticket when it received it,
and allows one new audit action. Every existing row is kept.

Revision ID: 0014
Revises: 0013
Create Date: 2026-11-26
"""

import sqlalchemy as sa
from alembic import op

revision = "0014"
down_revision = "0013"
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
    "INCIDENT_DETECTED",
    "INCIDENT_LINKED",
    "INCIDENT_CONFIRMED",
    "INCIDENT_DISMISSED",
    "INCIDENT_RESOLVED",
    "INCIDENT_RESPONSE_APPROVED",
]
NEW_ACTIONS = ["INCIDENT_BULK_REPLY_SENT"]


def _actions(actions: list[str]) -> None:
    op.drop_constraint("ck_audit_events_action", "audit_events", type_="check")
    op.create_check_constraint(
        "ck_audit_events_action",
        "audit_events",
        "action IN (" + ", ".join(f"'{a}'" for a in actions) + ")",
    )


def upgrade() -> None:
    op.add_column("incidents", sa.Column("bulk_reply", sa.Text(), nullable=True))
    op.add_column(
        "incidents",
        sa.Column(
            "bulk_reply_by",
            sa.String(20),
            sa.ForeignKey("agents.agent_code", name="fk_incidents_bulk_reply_by_agents"),
            nullable=True,
        ),
    )
    op.add_column(
        "incidents", sa.Column("bulk_reply_at", sa.DateTime(timezone=True), nullable=True)
    )
    op.add_column(
        "incident_tickets", sa.Column("replied_at", sa.DateTime(timezone=True), nullable=True)
    )
    op.add_column("incident_tickets", sa.Column("replied_by", sa.String(20), nullable=True))
    _actions([*ACTIONS_BEFORE, *NEW_ACTIONS])


def downgrade() -> None:
    op.execute(
        "DELETE FROM audit_events WHERE action IN ("
        + ", ".join(f"'{a}'" for a in NEW_ACTIONS)
        + ")"
    )
    _actions(ACTIONS_BEFORE)
    op.drop_column("incident_tickets", "replied_by")
    op.drop_column("incident_tickets", "replied_at")
    op.drop_column("incidents", "bulk_reply_at")
    op.drop_column("incidents", "bulk_reply_by")
    op.drop_column("incidents", "bulk_reply")
