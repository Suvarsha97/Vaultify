"""Sign-up, sign-in, tokens and role checks. Needs PostgreSQL (skipped if it is not running)."""

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.deps import AgentUser, CustomerUser
from app.core.security import TokenData, create_access_token, decode_access_token
from tests.conftest import TEST_PASSWORD, login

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


def test_signup_creates_account_and_signs_in(client):
    response = client.post(
        "/auth/signup",
        json={"full_name": "Shruti Nair", "email": "New.User@Example.com", "password": "Secret123"},
    )
    assert response.status_code == 201
    body = response.json()
    assert body["role"] == "customer"
    assert body["display_name"] == "Shruti Nair"

    me = client.get("/auth/me", headers={"Authorization": f"Bearer {body['access_token']}"})
    assert me.json()["email"] == "new.user@example.com"  # stored in lowercase


def test_signup_rejects_duplicate_email(client, customer):
    response = client.post(
        "/auth/signup",
        json={"full_name": "Someone", "email": customer.email.upper(), "password": "Secret123"},
    )
    assert response.status_code == 409


def test_signup_rejects_weak_password(client):
    response = client.post(
        "/auth/signup",
        json={"full_name": "Someone", "email": "weak@example.com", "password": "password"},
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
        "/auth/login", json={"email": "nobody@example.com", "password": TEST_PASSWORD}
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
