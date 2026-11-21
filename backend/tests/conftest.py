"""Shared test fixtures.

Tests that need the database run inside a transaction that is rolled back afterwards,
so they never leave test data behind in your real 'vaultify' database.
"""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.security import hash_password
from app.db.enums import AgentRole
from app.db.models import Agent, Customer
from app.db.session import check_database, engine, get_db
from app.main import app

TEST_PASSWORD = "Test@12345"


@pytest.fixture
def db_session():
    """A database session whose changes are all undone when the test ends."""
    if not check_database():
        pytest.skip("PostgreSQL is not running")
    connection = engine.connect()
    transaction = connection.begin()
    session = Session(bind=connection, join_transaction_mode="create_savepoint")
    try:
        yield session
    finally:
        session.close()
        transaction.rollback()
        connection.close()


@pytest.fixture
def client(db_session):
    """An API client that uses the rolled-back session instead of the real one."""
    app.dependency_overrides[get_db] = lambda: db_session
    try:
        yield TestClient(app)
    finally:
        app.dependency_overrides.clear()


@pytest.fixture
def customer(db_session):
    person = Customer(
        full_name="Test Customer",
        email="test.customer@example.com",
        password_hash=hash_password(TEST_PASSWORD),
    )
    db_session.add(person)
    db_session.flush()
    return person


@pytest.fixture
def agent(db_session):
    person = Agent(
        agent_code="AG-TEST",
        display_name="Test Agent",
        email="test.agent@vaultify.example",
        password_hash=hash_password(TEST_PASSWORD),
        role=AgentRole.AGENT,
    )
    db_session.add(person)
    db_session.flush()
    return person


def login(client, path: str, email: str, password: str = TEST_PASSWORD) -> dict:
    """Sign in and return the Authorization header for later requests."""
    response = client.post(path, json={"email": email, "password": password})
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


@pytest.fixture
def admin(db_session):
    person = Agent(
        agent_code="AG-ADMIN",
        display_name="Test Admin",
        email="test.admin@vaultify.example",
        password_hash=hash_password(TEST_PASSWORD),
        role=AgentRole.ADMIN,
    )
    db_session.add(person)
    db_session.flush()
    return person
