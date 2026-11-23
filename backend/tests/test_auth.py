"""Sign-up, sign-in, tokens and role checks. Needs PostgreSQL (skipped if it is not running)."""

import re

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.deps import AgentUser, CustomerUser
from app.core.security import TokenData, create_access_token, decode_access_token
from app.db.models import Customer
from tests.conftest import TEST_PASSWORD, login, read_outbox

# ---------- Tokens (no database needed) ----------


def test_token_round_trip():
    token, expires_in = create_access_token(TokenData("customer", "7", "customer", "Shruti"))
    assert expires_in > 0
    data = decode_access_token(token)
    assert data == TokenData("customer", "7", "customer", "Shruti")


def test_tampered_token_is_rejected():
    token, _ = create_access_token(TokenData("customer", "7", "customer", "Shruti"))
    assert decode_access_token(token[:-2] + "xx") is None
    assert decode_access_token("not-a-token") is None


# ---------- Sign-up ----------


def test_signup_needs_email_verification_before_signing_in(client, email_outbox):
    signup = client.post(
        "/auth/signup",
        json={
            "full_name": "Shruti Nair",
            "email": "New.User@Gmail.com",
            "password": "Blue#River42",
        },
    )
    assert signup.status_code == 202
    assert "access_token" not in signup.json()  # not signed in until verified

    login = client.post(
        "/auth/login", json={"email": "new.user@gmail.com", "password": "Blue#River42"}
    )
    assert login.status_code == 403  # the account is not active yet

    code = re.search(r"\b(\d{6})\b", read_outbox(email_outbox, "verification")[0]["text"])[1]
    verified = client.post("/auth/verify-email", json={"email": "new.user@gmail.com", "code": code})
    assert verified.status_code == 200
    token = verified.json()["access_token"]
    me = client.get("/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me.json()["email"] == "new.user@gmail.com"  # stored in lowercase


def test_signup_rejects_duplicate_email(client, customer):
    response = client.post(
        "/auth/signup",
        json={"full_name": "Someone", "email": customer.email.upper(), "password": "Blue#River42"},
    )
    assert response.status_code == 409
    assert "already registered" in response.text


def test_signup_rejects_weak_password(client):
    response = client.post(
        "/auth/signup",
        json={"full_name": "Someone", "email": "weak@gmail.com", "password": "password"},
    )
    assert response.status_code == 422


# ---------- Sign-in ----------


def test_customer_login_and_me(client, customer):
    headers = login(client, "/auth/login", customer.email)
    me = client.get("/auth/me", headers=headers).json()
    assert me["kind"] == "customer"
    assert me["display_name"] == "Test Customer"


def test_wrong_password_and_unknown_email_give_the_same_error(client, customer):
    wrong = client.post("/auth/login", json={"email": customer.email, "password": "Wrong123"})
    unknown = client.post(
        "/auth/login", json={"email": "nobody@gmail.com", "password": TEST_PASSWORD}
    )
    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json() == unknown.json()


def test_agent_login(client, agent):
    headers = login(client, "/auth/agent/login", agent.email)
    me = client.get("/auth/me", headers=headers).json()
    assert me["kind"] == "agent"
    assert me["role"] == "agent"


def test_customer_cannot_use_agent_login(client, customer):
    response = client.post(
        "/auth/agent/login", json={"email": customer.email, "password": TEST_PASSWORD}
    )
    assert response.status_code == 401


def test_deactivated_agent_cannot_login(client, agent, db_session):
    agent.is_active = False
    db_session.flush()
    response = client.post(
        "/auth/agent/login", json={"email": agent.email, "password": TEST_PASSWORD}
    )
    assert response.status_code == 401


# ---------- Protected routes ----------


def test_me_requires_a_token(client):
    assert client.get("/auth/me").status_code == 401
    bad = client.get("/auth/me", headers={"Authorization": "Bearer nonsense"})
    assert bad.status_code == 401


def test_roles_are_enforced(client, customer, agent, db_session):
    """A customer cannot reach agent-only routes, and an agent cannot reach customer-only ones."""
    from app.db.session import get_db

    mini = FastAPI()
    mini.dependency_overrides[get_db] = lambda: db_session

    @mini.get("/agent-only")
    def agent_only(user: AgentUser):
        return {"ok": user.user_id}

    @mini.get("/customer-only")
    def customer_only(user: CustomerUser):
        return {"ok": user.user_id}

    mini_client = TestClient(mini)
    customer_headers = login(client, "/auth/login", customer.email)
    agent_headers = login(client, "/auth/agent/login", agent.email)

    assert mini_client.get("/agent-only", headers=customer_headers).status_code == 403
    assert mini_client.get("/agent-only", headers=agent_headers).status_code == 200
    assert mini_client.get("/customer-only", headers=agent_headers).status_code == 403
    assert mini_client.get("/customer-only", headers=customer_headers).status_code == 200


# ---------- Gmail-only accounts ----------


def test_signup_rejects_a_non_gmail_address(client):
    response = client.post(
        "/auth/signup",
        json={"full_name": "Someone", "email": "someone@yahoo.com", "password": "Blue#River42"},
    )
    assert response.status_code == 422
    assert "Invalid email" in response.text


def test_login_rejects_a_non_gmail_address_for_customers_and_staff(client):
    for path in ("/auth/login", "/auth/agent/login"):
        response = client.post(path, json={"email": "boss@vaultify.example", "password": "x"})
        assert response.status_code == 422
        assert "Invalid email" in response.text


def test_signup_is_saved_in_the_database(client, db_session):
    client.post(
        "/auth/signup",
        json={
            "full_name": "Meera Iyer",
            "email": "meera.iyer@gmail.com",
            "password": "Blue#River42",
        },
    )
    saved = db_session.query(Customer).filter_by(email="meera.iyer@gmail.com").one()
    assert saved.full_name == "Meera Iyer"
    assert saved.password_hash != "Blue#River42"  # only the bcrypt hash is stored


def test_login_errors_are_distinct_and_generic(client, customer):
    def login_as(email, password):
        return client.post("/auth/login", json={"email": email, "password": password})

    bad_format = login_as("not-an-email", "x")
    assert bad_format.status_code == 422 and "address ending in" not in bad_format.text

    other_domain = login_as("someone@yahoo.com", "x")
    assert other_domain.status_code == 422 and "address ending in @gmail.com" in other_domain.text

    unknown = login_as("nobody.here@gmail.com", TEST_PASSWORD)
    wrong_password = login_as(customer.email, "Wrong#Pass99")
    # Both are the same generic 401, so nobody can learn whether an account exists,
    # and neither is an "invalid email" (domain) error.
    for response in (unknown, wrong_password):
        assert response.status_code == 401
        assert response.json()["detail"] == "Invalid email or password"

    assert login_as(customer.email, TEST_PASSWORD).status_code == 200
