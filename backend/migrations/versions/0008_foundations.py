"""Foundations for profiles, cards and incidents: a general audit log and notifications.

- audit_events can now describe cards, customers, incidents and staff, not only tickets
  (ticket_id becomes optional; entity_type and entity_id are added). Existing entries are
  marked as ticket entries and keep everything they had.
- A new notifications table for the customer portal.

Revision ID: 0008
Revises: 0007
Create Date: 2026-11-25
"""

import sqlalchemy as sa
from alembic import op

revision = "0008"
down_revision = "0007"
branch_labels = None
depends_on = None

ENTITY_TYPES = ["ticket", "customer", "account", "card", "incident", "staff"]


def upgrade() -> None:
    op.alter_column("audit_events", "ticket_id", nullable=True)
    op.add_column(
        "audit_events",
        sa.Column("entity_type", sa.String(40), nullable=False, server_default="ticket"),
    )
    op.add_column("audit_events", sa.Column("entity_id", sa.String(40), nullable=True))
    op.execute("UPDATE audit_events SET entity_id = ticket_id WHERE entity_id IS NULL")
    op.create_check_constraint(
        "ck_audit_events_entity_type",
        "audit_events",
        "entity_type IN (" + ", ".join(f"'{t}'" for t in ENTITY_TYPES) + ")",
    )
    op.create_index("ix_audit_events_entity_type", "audit_events", ["entity_type"])
    op.create_index("ix_audit_events_entity_id", "audit_events", ["entity_id"])

    op.create_table(
        "notifications",
        sa.Column("notification_id", sa.BigInteger(), primary_key=True),
        sa.Column(
            "customer_id",
            sa.Integer(),
            sa.ForeignKey(
                "customers.customer_id",
                ondelete="CASCADE",
                name="fk_notifications_customer_id_customers",
            ),
            nullable=False,
        ),
        sa.Column("kind", sa.String(30), nullable=False),
        sa.Column("severity", sa.String(40), nullable=False),
        sa.Column("title", sa.String(160), nullable=False),
        sa.Column("message", sa.Text(), nullable=False),
        sa.Column("related_type", sa.String(20), nullable=True),
        sa.Column("related_id", sa.String(40), nullable=True),
        sa.Column("dedupe_key", sa.String(120), nullable=False),
        sa.Column("read_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.CheckConstraint(
            "severity IN ('info', 'warning', 'critical')", name="ck_notifications_severity"
        ),
        sa.UniqueConstraint("customer_id", "dedupe_key", name="uq_notifications_customer_id"),
    )
    op.create_index("ix_notifications_customer_id", "notifications", ["customer_id"])
    op.create_index("ix_notifications_created_at", "notifications", ["created_at"])


def downgrade() -> None:
    op.drop_table("notifications")
    op.drop_index("ix_audit_events_entity_id", "audit_events")
    op.drop_index("ix_audit_events_entity_type", "audit_events")
    op.drop_constraint("ck_audit_events_entity_type", "audit_events", type_="check")
    op.drop_column("audit_events", "entity_id")
    op.drop_column("audit_events", "entity_type")
    op.execute("DELETE FROM audit_events WHERE ticket_id IS NULL")
    op.alter_column("audit_events", "ticket_id", nullable=False)
