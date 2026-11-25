"""Database migrations: one straight line of revisions, and the database is up to date."""

from alembic.script import ScriptDirectory

from app.db.migrate import BASELINE, _config, current_revision, head_revision


def test_migrations_form_one_line_from_the_baseline():
    scripts = ScriptDirectory.from_config(_config())
    assert len(scripts.get_heads()) == 1  # no two developers' migrations in conflict
    revisions = list(scripts.walk_revisions())  # newest first
    assert revisions[-1].revision == BASELINE and revisions[-1].down_revision is None


def test_the_database_is_at_the_latest_revision(db_session):
    # If this fails: run "python -m app.db.migrate" from the backend folder.
    assert current_revision() == head_revision()
