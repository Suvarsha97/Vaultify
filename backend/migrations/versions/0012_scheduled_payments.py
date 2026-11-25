"""Scheduled payments (simulated card bills, EMIs, rent, utilities) for financial alerts.

One new table; nothing else changes.

Revision ID: 0012
Revises: 0011
Create Date: 2026-11-26
"""

import sqlalchemy as sa
from alembic import op

revision = "0012"
down_revision = "0011"
branch_labels = None
depends_on = None

CATEGORIES = ["card_bill", "emi", "rent", "utility", "insurance", "subscription"]


def _in(column: str, values: list[str]) -> str:
    return f"{column} IN (" + ", ".join(f"'{v}'" for v in values) + ")"


def upgrade() -> None:
    op.create_table(
        "scheduled_payments",
        sa.Column("payment_id", sa.Integer(), primary_key=True),
        sa.Column(
            "customer_id",
            sa.Integer(),
            sa.ForeignKey(
                "customers.customer_id",
                ondelete="CASCADE",
                name="fk_scheduled_payments_customer_id_customers",
            ),
            nullable=False,
        ),
        sa.Column(
            "account_id",
            sa.Integer(),
            sa.ForeignKey(
                "bank_accounts.account_id",
                ondelete="CASCADE",
                name="fk_scheduled_payments_account_id_bank_accounts",
            ),
            nullable=False,
        ),
        sa.Column(
            "card_id",
            sa.Integer(),
            sa.ForeignKey(
                "cards.card_id", ondelete="CASCADE", name="fk_scheduled_payments_card_id_cards"
            ),
            nullable=True,
        ),
        sa.Column("payee", sa.String(80), nullable=False),
        sa.Column("category", sa.String(40), nullable=False),
        sa.Column("amount", sa.Numeric(14, 2), nullable=False),
        sa.Column("due_date", sa.Date(), nullable=False),
        sa.Column("frequency", sa.String(40), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.CheckConstraint("amount > 0", name="ck_scheduled_payments_amount_positive"),
        sa.CheckConstraint(_in("category", CATEGORIES), name="ck_scheduled_payments_category"),
        sa.CheckConstraint(
            _in("frequency", ["once", "monthly"]), name="ck_scheduled_payments_frequency"
        ),
    )
    op.create_index("ix_scheduled_payments_customer_id", "scheduled_payments", ["customer_id"])
    op.create_index("ix_scheduled_payments_due_date", "scheduled_payments", ["due_date"])


def downgrade() -> None:
    op.drop_table("scheduled_payments")
