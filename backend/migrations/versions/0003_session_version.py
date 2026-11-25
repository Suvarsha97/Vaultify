"""Session versions: a password reset or "sign out everywhere" ends every old session.

Adds one column to customers and agents; every existing row is kept (version 0, so
current sign-ins stay valid).

Revision ID: 0003
Revises: 0002
Create Date: 2026-11-25
"""

import sqlalchemy as sa
from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None

TABLES = ("customers", "agents")


def upgrade() -> None:
    for table in TABLES:
        op.add_column(
            table,
            sa.Column("token_version", sa.Integer(), nullable=False, server_default=sa.text("0")),
        )


def downgrade() -> None:
    for table in TABLES:
        op.drop_column(table, "token_version")
