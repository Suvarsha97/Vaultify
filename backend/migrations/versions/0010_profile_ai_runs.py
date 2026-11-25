"""AI runs can now be "profile" runs (the AI suggesting a demo customer persona).

Only widens the list of allowed run types; nothing else changes.

Revision ID: 0010
Revises: 0009
Create Date: 2026-11-25
"""

from alembic import op

revision = "0010"
down_revision = "0009"
branch_labels = None
depends_on = None


def _allowed(values: list[str]) -> None:
    op.drop_constraint("ck_ai_runs_run_type", "ai_runs", type_="check")
    listed = ", ".join(f"'{v}'" for v in values)
    op.create_check_constraint("ck_ai_runs_run_type", "ai_runs", f"run_type IN ({listed})")


def upgrade() -> None:
    _allowed(["triage", "draft", "chat", "profile"])


def downgrade() -> None:
    op.execute(
        "UPDATE customer_profiles SET ai_run_id = NULL WHERE ai_run_id IN "
        "(SELECT run_id FROM ai_runs WHERE run_type = 'profile')"
    )
    op.execute(
        "DELETE FROM trace_events WHERE run_id IN "
        "(SELECT run_id FROM ai_runs WHERE run_type = 'profile')"
    )
    op.execute("DELETE FROM ai_runs WHERE run_type = 'profile'")
    _allowed(["triage", "draft", "chat"])
