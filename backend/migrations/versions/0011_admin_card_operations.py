"""Admin card operations: card action history, staff phone numbers, new audit actions.

Adds one table and one optional column; widens the allowed audit actions. Every existing
row is kept.

Revision ID: 0011
Revises: 0010
Create Date: 2026-11-25
"""

import sqlalchemy as sa
from alembic import op

revision = "0011"
down_revision = "0010"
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
]
NEW_ACTIONS = ["CARD_BLOCKED", "CARD_UNBLOCKED", "PAYMENT_OUTCOME_RECORDED"]


def _in(column: str, values: list[str]) -> str:
    return f"{column} IN (" + ", ".join(f"'{v}'" for v in values) + ")"


def _allowed_actions(values: list[str]) -> None:
    op.drop_constraint("ck_audit_events_action", "audit_events", type_="check")
    op.create_check_constraint("ck_audit_events_action", "audit_events", _in("action", values))


def upgrade() -> None:
    op.add_column("agents", sa.Column("phone", sa.String(15), nullable=True))
    op.create_table(
        "card_actions",
        sa.Column("action_id", sa.Integer(), primary_key=True),
        sa.Column(
            "card_id",
            sa.Integer(),
            sa.ForeignKey(
                "cards.card_id", ondelete="CASCADE", name="fk_card_actions_card_id_cards"
            ),
            nullable=False,
        ),
        sa.Column(
            "customer_id",
            sa.Integer(),
            sa.ForeignKey(
                "customers.customer_id",
                ondelete="CASCADE",
                name="fk_card_actions_customer_id_customers",
            ),
            nullable=False,
        ),
        sa.Column(
            "admin_code",
            sa.String(20),
            sa.ForeignKey("agents.agent_code", name="fk_card_actions_admin_code_agents"),
            nullable=False,
        ),
        sa.Column("action", sa.String(40), nullable=False),
        sa.Column("from_status", sa.String(40), nullable=False),
        sa.Column("to_status", sa.String(40), nullable=False),
        sa.Column("reason", sa.String(40), nullable=True),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column(
            "ticket_id",
            sa.String(20),
            sa.ForeignKey("tickets.ticket_id", name="fk_card_actions_ticket_id_tickets"),
            nullable=True,
        ),
        sa.Column("verified", sa.Boolean(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.CheckConstraint(_in("action", ["block", "unblock"]), name="ck_card_actions_action"),
        sa.CheckConstraint(
            _in("from_status", ["active", "blocked", "expired"]), name="ck_card_actions_from_status"
        ),
        sa.CheckConstraint(
            _in("to_status", ["active", "blocked", "expired"]), name="ck_card_actions_to_status"
        ),
        sa.CheckConstraint(
            _in("reason", ["lost", "stolen", "fraud_suspected", "customer_request", "other"]),
            name="ck_card_actions_reason",
        ),
    )
    op.create_index("ix_card_actions_card_id", "card_actions", ["card_id"])
    op.create_index("ix_card_actions_customer_id", "card_actions", ["customer_id"])
    _allowed_actions([*ACTIONS_BEFORE, *NEW_ACTIONS])


def downgrade() -> None:
    op.execute(
        "DELETE FROM audit_events WHERE action IN "
        "('CARD_BLOCKED', 'CARD_UNBLOCKED', 'PAYMENT_OUTCOME_RECORDED')"
    )
    _allowed_actions(ACTIONS_BEFORE)
    op.drop_table("card_actions")
    op.drop_column("agents", "phone")
