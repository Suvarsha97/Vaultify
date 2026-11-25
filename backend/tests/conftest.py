"""Shared test fixtures.

Tests that need the database run inside a transaction that is rolled back afterwards,
so they never leave test data behind in your real 'vaultify' database.
"""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import hash_password
from app.db.enums import AgentRole
from app.db.models import Agent, Customer
from app.db.session import check_database, engine, get_db
from app.main import app

TEST_PASSWORD = "Test@12345"


@pytest.fixture(autouse=True, scope="session")
def stand_in_ai():
    """Tests always use the stand-in AI and keyword search, never Azure (no cost, no network),
    even when .env says AI_PROVIDER=azure."""
    from app.ai.retrieval import get_retriever

    settings = get_settings()
    saved = (settings.ai_provider, settings.fake_ai_mode, settings.retriever)
    settings.ai_provider, settings.fake_ai_mode, settings.retriever = "fake", "normal", "keyword"
    get_retriever.cache_clear()
    yield
    settings.ai_provider, settings.fake_ai_mode, settings.retriever = saved
    get_retriever.cache_clear()


@pytest.fixture(scope="session", autouse=True)
def local_file_storage():
    """Tests never touch Azure Blob Storage, even if .env has a connection string."""
    settings = get_settings()
    saved = settings.storage_backend
    settings.storage_backend = "local"
    yield
    settings.storage_backend = saved


@pytest.fixture(scope="session", autouse=True)
def clean_scanner():
    """Tests never need a real ClamAV: every file scans clean unless a test says otherwise
    (see tests/test_malware_scan.py)."""
    from app.services import malware_scan

    real = malware_scan.scan_bytes
    malware_scan.scan_bytes = lambda data: malware_scan.ScanResult("clean")
    yield
    malware_scan.scan_bytes = real


@pytest.fixture(scope="session", autouse=True)
def no_rate_limits():
    """Tests sign in hundreds of times from one address: rate limits are tested separately."""
    settings = get_settings()
    saved = settings.rate_limit_enabled
    settings.rate_limit_enabled = False
    yield
    settings.rate_limit_enabled = saved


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
        email="test.customer@gmail.com",
        password_hash=hash_password(TEST_PASSWORD),
        email_verified=True,
    )
    db_session.add(person)
    db_session.flush()
    return person


@pytest.fixture
def agent(db_session):
    person = Agent(
        agent_code="AG-TEST",
        display_name="Test Agent",
        email="test.agent@gmail.com",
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
        email="test.admin@gmail.com",
        password_hash=hash_password(TEST_PASSWORD),
        role=AgentRole.ADMIN,
    )
    db_session.add(person)
    db_session.flush()
    return person


@pytest.fixture(autouse=True)
def email_outbox(tmp_path_factory):
    """Every test writes emails to its own temporary outbox; nothing is ever really sent."""
    outbox = tmp_path_factory.mktemp("outbox")
    settings = get_settings()
    original = (settings.email_mode, settings.email_outbox_dir)
    settings.email_mode, settings.email_outbox_dir = "console", str(outbox)
    yield outbox
    settings.email_mode, settings.email_outbox_dir = original


def read_outbox(outbox, kind: str | None = None) -> list[dict]:
    """Emails saved in the test outbox, oldest first: [{to, subject, text, kind}]."""
    from email import message_from_bytes, policy

    found = []
    for path in sorted(outbox.glob("*.eml")) if outbox.exists() else []:
        mail = message_from_bytes(path.read_bytes(), policy=policy.default)
        mail_kind = path.stem.split("_", 1)[1].rsplit("_", 1)[0]
        if kind is None or mail_kind == kind:
            text = mail.get_body(preferencelist=("plain",)).get_content()
            found.append(
                {"to": mail["To"], "subject": mail["Subject"], "text": text, "kind": mail_kind}
            )
    return found
