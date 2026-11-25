"""The security event log: what is recorded, what is never recorded, and who can read it."""

import re

import pytest

from app.db.models import SecurityEvent
from app.services import login_guard, security_log
from tests.conftest import TEST_PASSWORD, login, read_outbox

WRONG = "Wrong#Pass99"


@pytest.fixture(autouse=True)
def fresh_counters():
    login_guard.reset_unknown()
    yield
    login_guard.reset_unknown()


def _events(db, event_type, actor_code=None):
    """Events of one type, oldest first; optionally only one person's (other data in the
    database, e.g. from using the app, must never confuse a test)."""
    query = db.query(SecurityEvent).filter_by(event_type=event_type)
    if actor_code is not None:
        query = query.filter_by(actor_code=str(actor_code))
    return query.order_by(SecurityEvent.event_id).all()


def test_successful_and_failed_sign_ins_are_recorded(client, customer, db_session):
    client.post("/auth/login", json={"email": customer.email, "password": WRONG})
    login(client, "/auth/login", customer.email)
    failed = _events(db_session, "login_failed", customer.customer_id)[-1]
    success = _events(db_session, "login_success", customer.customer_id)[-1]
    assert failed.outcome == "failure" and failed.actor_code == str(customer.customer_id)
    assert success.actor_type == "customer" and success.trace_id
    assert success.email_masked == security_log.mask_email(customer.email)


def test_lockout_and_blocked_attempts_are_recorded(client, customer, db_session):
    for _ in range(5):
        client.post("/auth/login", json={"email": customer.email, "password": WRONG})
    client.post("/auth/login", json={"email": customer.email, "password": TEST_PASSWORD})
    assert _events(db_session, "account_locked")
    assert _events(db_session, "login_blocked")[-1].outcome == "blocked"


def test_unknown_emails_are_recorded_masked_without_an_account(client, db_session):
    client.post("/auth/login", json={"email": "someone.unknown@gmail.com", "password": WRONG})
    event = _events(db_session, "login_failed")[-1]
    assert event.actor_type == "unknown" and event.actor_code is None
    assert event.email_masked == "so***@gmail.com"


def test_password_reset_and_sign_out_everywhere_are_recorded(
    client, customer, db_session, email_outbox
):
    client.post("/auth/forgot-password", json={"email": customer.email})
    token = re.search(
        r"reset-password\?token=([\w-]+)", read_outbox(email_outbox, "password_reset")[-1]["text"]
    )[1]
    client.post("/auth/reset-password", json={"token": token, "password": "Green#Valley58"})
    client.post("/auth/reset-password", json={"token": token, "password": "Green#Valley58"})
    headers = login(client, "/auth/login", customer.email, "Green#Valley58")
    client.post("/auth/logout-all", headers=headers)
    requested = _events(db_session, "password_reset_requested", customer.customer_id)
    assert requested[-1].details == {"email_sent": True}
    assert _events(db_session, "password_reset_completed")
    assert _events(db_session, "password_reset_failed")  # the reused link
    assert _events(db_session, "logout_all")


def test_no_password_or_token_is_ever_stored(client, customer, db_session):
    client.post("/auth/login", json={"email": customer.email, "password": WRONG})
    for event in db_session.query(SecurityEvent).all():
        stored = f"{event.details} {event.email_masked}"
        assert WRONG not in stored and TEST_PASSWORD not in stored
        assert customer.email not in stored


def test_only_admins_can_read_the_security_log(client, agent, admin, customer):
    client.post("/auth/login", json={"email": customer.email, "password": WRONG})
    agent_headers = login(client, "/auth/agent/login", agent.email)
    assert client.get("/agent/security-events", headers=agent_headers).status_code == 403
    admin_headers = login(client, "/auth/agent/login", admin.email)
    events = client.get("/agent/security-events?outcome=failure", headers=admin_headers).json()
    assert events and all(e["outcome"] == "failure" for e in events)


def test_mask_email():
    assert security_log.mask_email("priya.menon@gmail.com") == "pr***@gmail.com"
    assert security_log.mask_email("not-an-email") is None
