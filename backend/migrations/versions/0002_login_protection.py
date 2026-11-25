"""Sign-in protection: count wrong passwords and lock the account for a while.

Adds two columns to customers and agents; every existing row is kept.

Revision ID: 0002
Revises: 0001
Create Date: 2026-11-25
"""

import sqlalchemy as sa
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None

TABLES = ("customers", "agents")


def upgrade() -> None:
    for table in TABLES:
        op.add_column(
            table,
            sa.Column("failed_logins", sa.Integer(), nullable=False, server_default=sa.text("0")),
        )
        op.add_column(table, sa.Column("locked_until", sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    for table in TABLES:
        op.drop_column(table, "locked_until")
        op.drop_column(table, "failed_logins")
