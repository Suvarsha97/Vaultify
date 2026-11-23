"""The Docker start-up check: seed only an empty database. Needs PostgreSQL."""

from app.db.seed import database_has_data


def test_seeded_database_is_detected(db_session):
    # The development and CI databases are seeded, so a restart must not reseed them.
    assert database_has_data() is True


def test_seed_never_wipes_existing_data_without_reset(db_session, monkeypatch):
    from app.db import seed as seed_module

    def wipe():
        raise AssertionError("the seed tried to wipe a database that has data")

    monkeypatch.setattr(seed_module, "seed", wipe)
    assert seed_module.main([]) is False  # plain "python -m app.db.seed" changes nothing
    assert seed_module.main(["--if-empty"]) is False  # Docker's start-up command
