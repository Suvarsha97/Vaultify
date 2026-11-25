"""Forgot password for staff: a reset link can belong to a customer or a staff member.

Makes customer_id optional and adds agent_code; every existing token is kept.

Revision ID: 0004
Revises: 0003
Create Date: 2026-11-25
"""

import sqlalchemy as sa
from alembic import op

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.alter_column("password_reset_tokens", "customer_id", nullable=True)
    op.add_column("password_reset_tokens", sa.Column("agent_code", sa.String(20), nullable=True))
    op.create_foreign_key(
        "fk_password_reset_tokens_agent_code_agents",
        "password_reset_tokens",
        "agents",
        ["agent_code"],
        ["agent_code"],
        ondelete="CASCADE",
    )
    op.create_index("ix_password_reset_tokens_agent_code", "password_reset_tokens", ["agent_code"])


def downgrade() -> None:
    op.execute("DELETE FROM password_reset_tokens WHERE customer_id IS NULL")
    op.drop_index("ix_password_reset_tokens_agent_code", "password_reset_tokens")
    op.drop_constraint(
        "fk_password_reset_tokens_agent_code_agents", "password_reset_tokens", type_="foreignkey"
    )
    op.drop_column("password_reset_tokens", "agent_code")
    op.alter_column("password_reset_tokens", "customer_id", nullable=False)
