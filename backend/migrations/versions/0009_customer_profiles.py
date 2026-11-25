"""Customer profiles with simulated banking data: card catalog, profiles, accounts, cards.

Four new tables; the only change to an existing table is two new allowed audit actions
(PROFILE_CREATED, PROFILE_UPDATED). Every existing row is kept. The card catalog itself is
written by the application when it starts (app/services/profiles/catalog.py).

Revision ID: 0009
Revises: 0008
Create Date: 2026-11-25
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0009"
down_revision = "0008"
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
]
ACTIONS_AFTER = [*ACTIONS_BEFORE, "PROFILE_CREATED", "PROFILE_UPDATED"]


def _in(column: str, values: list[str]) -> str:
    return f"{column} IN (" + ", ".join(f"'{v}'" for v in values) + ")"


def _allowed_actions(values: list[str]) -> None:
    op.drop_constraint("ck_audit_events_action", "audit_events", type_="check")
    op.create_check_constraint("ck_audit_events_action", "audit_events", _in("action", values))


def upgrade() -> None:
    op.create_table(
        "card_products",
        sa.Column("product_code", sa.String(20), primary_key=True),
        sa.Column("name", sa.String(60), nullable=False),
        sa.Column("kind", sa.String(40), nullable=False),
        sa.Column("tier", sa.String(40), nullable=False),
        sa.Column("network", sa.String(40), nullable=False),
        sa.Column("benefits", JSONB(), nullable=False),
        sa.Column("min_limit", sa.Numeric(14, 2), nullable=True),
        sa.Column("max_limit", sa.Numeric(14, 2), nullable=True),
        sa.Column("annual_fee", sa.Numeric(10, 2), nullable=False),
        sa.CheckConstraint(_in("kind", ["debit", "credit"]), name="ck_card_products_kind"),
        sa.CheckConstraint(
            _in("tier", ["classic", "gold", "platinum", "premium"]), name="ck_card_products_tier"
        ),
        sa.CheckConstraint(
            _in("network", ["visa", "mastercard", "rupay"]), name="ck_card_products_network"
        ),
    )

    op.create_table(
        "customer_profiles",
        sa.Column(
            "customer_id",
            sa.Integer(),
            sa.ForeignKey(
                "customers.customer_id",
                ondelete="CASCADE",
                name="fk_customer_profiles_customer_id_customers",
            ),
            primary_key=True,
        ),
        sa.Column("customer_number", sa.String(16), nullable=False),
        sa.Column("phone", sa.String(15), nullable=False),
        sa.Column("date_of_birth", sa.Date(), nullable=False),
        sa.Column("address_line", sa.String(160), nullable=False),
        sa.Column("city", sa.String(60), nullable=False),
        sa.Column("state", sa.String(60), nullable=False),
        sa.Column("pincode", sa.String(6), nullable=False),
        sa.Column("occupation", sa.String(60), nullable=False),
        sa.Column("income_band", sa.String(40), nullable=False),
        sa.Column("generated_by", sa.String(40), nullable=False),
        sa.Column(
            "ai_run_id",
            sa.Uuid(),
            sa.ForeignKey("ai_runs.run_id", name="fk_customer_profiles_ai_run_id_ai_runs"),
            nullable=True,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.UniqueConstraint("customer_number", name="uq_customer_profiles_customer_number"),
        sa.CheckConstraint(
            _in("income_band", ["low", "medium", "high"]), name="ck_customer_profiles_income_band"
        ),
        sa.CheckConstraint(
            _in("generated_by", ["ai", "rules"]), name="ck_customer_profiles_generated_by"
        ),
    )

    op.create_table(
        "bank_accounts",
        sa.Column("account_id", sa.Integer(), primary_key=True),
        sa.Column(
            "customer_id",
            sa.Integer(),
            sa.ForeignKey(
                "customers.customer_id",
                ondelete="CASCADE",
                name="fk_bank_accounts_customer_id_customers",
            ),
            nullable=False,
        ),
        sa.Column("account_type", sa.String(40), nullable=False),
        sa.Column("number_last4", sa.String(4), nullable=False),
        sa.Column("ifsc", sa.String(11), nullable=False),
        sa.Column("branch_name", sa.String(80), nullable=False),
        sa.Column("balance", sa.Numeric(14, 2), nullable=False),
        sa.Column("available_balance", sa.Numeric(14, 2), nullable=False),
        sa.Column("opened_on", sa.Date(), nullable=False),
        sa.Column("status", sa.String(40), nullable=False),
        sa.UniqueConstraint("customer_id", "account_type", name="uq_bank_accounts_customer_id"),
        sa.CheckConstraint(
            "balance >= 0 AND available_balance >= 0 AND available_balance <= balance",
            name="ck_bank_accounts_balances_valid",
        ),
        sa.CheckConstraint(
            _in("account_type", ["savings", "current"]), name="ck_bank_accounts_account_type"
        ),
        sa.CheckConstraint(
            _in("status", ["active", "frozen", "closed"]), name="ck_bank_accounts_status"
        ),
    )
    op.create_index("ix_bank_accounts_customer_id", "bank_accounts", ["customer_id"])

    op.create_table(
        "cards",
        sa.Column("card_id", sa.Integer(), primary_key=True),
        sa.Column(
            "customer_id",
            sa.Integer(),
            sa.ForeignKey(
                "customers.customer_id", ondelete="CASCADE", name="fk_cards_customer_id_customers"
            ),
            nullable=False,
        ),
        sa.Column(
            "account_id",
            sa.Integer(),
            sa.ForeignKey(
                "bank_accounts.account_id",
                ondelete="CASCADE",
                name="fk_cards_account_id_bank_accounts",
            ),
            nullable=True,
        ),
        sa.Column(
            "product_code",
            sa.String(20),
            sa.ForeignKey("card_products.product_code", name="fk_cards_product_code_card_products"),
            nullable=False,
        ),
        sa.Column("last4", sa.String(4), nullable=False),
        sa.Column("cardholder_name", sa.String(120), nullable=False),
        sa.Column("expiry_month", sa.SmallInteger(), nullable=False),
        sa.Column("expiry_year", sa.SmallInteger(), nullable=False),
        sa.Column("status", sa.String(40), nullable=False),
        sa.Column("blocked_reason", sa.String(30), nullable=True),
        sa.Column("credit_limit", sa.Numeric(14, 2), nullable=True),
        sa.Column("available_credit", sa.Numeric(14, 2), nullable=True),
        sa.Column("billing_cycle_day", sa.SmallInteger(), nullable=True),
        sa.Column("payment_due_day", sa.SmallInteger(), nullable=True),
        sa.Column("issued_on", sa.Date(), nullable=False),
        sa.Column("status_changed_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("expiry_month BETWEEN 1 AND 12", name="ck_cards_expiry_month_valid"),
        sa.CheckConstraint(
            "credit_limit IS NULL OR (available_credit >= 0 AND available_credit <= credit_limit)",
            name="ck_cards_credit_valid",
        ),
        sa.CheckConstraint(_in("status", ["active", "blocked", "expired"]), name="ck_cards_status"),
    )
    op.create_index("ix_cards_customer_id", "cards", ["customer_id"])

    _allowed_actions(ACTIONS_AFTER)


def downgrade() -> None:
    op.execute("DELETE FROM audit_events WHERE action IN ('PROFILE_CREATED', 'PROFILE_UPDATED')")
    _allowed_actions(ACTIONS_BEFORE)
    op.drop_table("cards")
    op.drop_table("bank_accounts")
    op.drop_table("customer_profiles")
    op.drop_table("card_products")
