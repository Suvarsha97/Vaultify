"""The Docker start-up check: seed only an empty database. Needs PostgreSQL."""

from app.db.seed import database_has_data


def test_seeded_database_is_detected(db_session):
    # The development and CI databases are seeded, so a restart must not reseed them.
    assert database_has_data() is True
