"""Malware scanning: each attachment has a scan status; only clean files can be opened.

Adds three columns. Existing attachments start as "pending" and are scanned the first
time someone opens them (or with python -m app.services.rescan_attachments).

Revision ID: 0006
Revises: 0005
Create Date: 2026-11-25
"""

import sqlalchemy as sa
from alembic import op

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "ticket_attachments",
        sa.Column(
            "scan_status", sa.String(20), nullable=False, server_default=sa.text("'pending'")
        ),
    )
    op.add_column("ticket_attachments", sa.Column("scan_result", sa.String(200), nullable=True))
    op.add_column(
        "ticket_attachments", sa.Column("scanned_at", sa.DateTime(timezone=True), nullable=True)
    )


def downgrade() -> None:
    op.drop_column("ticket_attachments", "scanned_at")
    op.drop_column("ticket_attachments", "scan_result")
    op.drop_column("ticket_attachments", "scan_status")
