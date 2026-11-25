"""Brute-force protection: account lockout after repeated wrong passwords, and rate limits."""

from datetime import datetime, timedelta, timezone

import pytest

from app.core import rate_limit
from app.core.config import get_settings
from app.db.models import Agent, Customer
from app.services import login_guard
from tests.conftest import TEST_PASSWORD

WRONG = "Wrong#Pass99"


@pytest.fixture(autouse=True)
def fresh_counters():
    login_guard.reset_unknown()
    rate_limit.reset()
    yield
    login_guard.reset_unknown()
    rate_limit.reset()


def _login(client, email, password, path="/auth/login"):
    return client.post(path, json={"email": email, "password": password})


def _fail(client, email, times, path="/auth/login"):
    for _ in range(times):
        assert _login(client, email, WRONG, path).status_code == 401


def test_five_wrong_passwords_lock_the_account_even_for_the_right_password(
    client, customer, db_session
):
    _fail(client, customer.email, 5)
    locked = _login(client, customer.email, TEST_PASSWORD)
    assert locked.status_code == 429 and "locked for 15 minutes" in locked.text
    assert db_session.get(Customer, customer.customer_id).locked_until is not None


def test_the_lock_ends_after_the_lock_period(client, customer, db_session):
    _fail(client, customer.email, 5)
    record = db_session.get(Customer, customer.customer_id)
    record.locked_until = datetime.now(timezone.utc) - timedelta(seconds=1)
    db_session.flush()
    assert _login(client, customer.email, TEST_PASSWORD).status_code == 200
    assert db_session.get(Customer, customer.customer_id).locked_until is None


def test_a_successful_sign_in_resets_the_count(client, customer):
    _fail(client, customer.email, 4)
    assert _login(client, customer.email, TEST_PASSWORD).status_code == 200
    _fail(client, customer.email, 4)
    assert _login(client, customer.email, TEST_PASSWORD).status_code == 200  # still not locked


def test_unknown_emails_lock_the_same_way_so_nothing_is_revealed(client, customer):
    _fail(client, "nobody.here@gmail.com", 5)
    unknown = _login(client, "nobody.here@gmail.com", WRONG)
    _fail(client, customer.email, 5)
    known = _login(client, customer.email, WRONG)
    assert unknown.status_code == known.status_code == 429
    assert unknown.json() == known.json()


def test_staff_accounts_lock_too(client, agent, db_session):
    _fail(client, agent.email, 5, "/auth/agent/login")
    response = _login(client, agent.email, TEST_PASSWORD, "/auth/agent/login")
    assert response.status_code == 429
    assert db_session.get(Agent, agent.agent_code).locked_until is not None


def test_a_password_reset_unlocks_the_account(client, customer, db_session, email_outbox):
    import re

    from tests.conftest import read_outbox

    _fail(client, customer.email, 5)
    client.post("/auth/forgot-password", json={"email": customer.email})
    text = read_outbox(email_outbox, "password_reset")[-1]["text"]
    token = re.search(r"reset-password\?token=([\w-]+)", text)[1]
    new_password = "Green#Valley58"
    reset = client.post("/auth/reset-password", json={"token": token, "password": new_password})
    assert reset.status_code == 200
    assert _login(client, customer.email, new_password).status_code == 200


def test_rate_limit_blocks_too_many_requests_from_one_address(client, monkeypatch):
    monkeypatch.setattr(get_settings(), "rate_limit_enabled", True)
    for _ in range(5):
        assert (
            client.post("/auth/forgot-password", json={"email": "a.b@gmail.com"}).status_code == 202
        )
    blocked = client.post("/auth/forgot-password", json={"email": "a.b@gmail.com"})
    assert blocked.status_code == 429
    assert int(blocked.headers["Retry-After"]) > 0


def test_rate_limits_are_counted_per_endpoint(client, monkeypatch):
    monkeypatch.setattr(get_settings(), "rate_limit_enabled", True)
    for _ in range(5):
        client.post("/auth/forgot-password", json={"email": "a.b@gmail.com"})
    # The forgot-password limit is used up, but sign-in has its own allowance.
    response = _login(client, "a.b@gmail.com", WRONG)
    assert response.status_code == 401
