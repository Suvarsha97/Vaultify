"""Baseline: the schema as it was before migrations were introduced.

Databases created earlier (by the seed or at start-up) are marked as being at this
revision; nothing is changed.

Revision ID: 0001
Revises:
Create Date: 2026-11-25
"""

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
