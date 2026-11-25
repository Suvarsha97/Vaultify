"""Session invalidation: a password reset or "sign out everywhere" ends every old session."""

import re

import jwt

from app.core.config import get_settings
from app.core.security import JWT_ALGORITHM
from tests.conftest import TEST_PASSWORD, login, read_outbox

NEW_PASSWORD = "Green#Valley58"


def _me(client, headers):
    return client.get("/auth/me", headers=headers)


def test_a_password_reset_signs_out_every_old_session(client, customer, email_outbox):
    old = login(client, "/auth/login", customer.email)
    assert _me(client, old).status_code == 200

    client.post("/auth/forgot-password", json={"email": customer.email})
    text = read_outbox(email_outbox, "password_reset")[-1]["text"]
    token = re.search(r"reset-password\?token=([\w-]+)", text)[1]
    client.post("/auth/reset-password", json={"token": token, "password": NEW_PASSWORD})

    revoked = _me(client, old)
    assert revoked.status_code == 401 and "sign in again" in revoked.text.lower()
    fresh = login(client, "/auth/login", customer.email, NEW_PASSWORD)
    assert _me(client, fresh).status_code == 200


def test_sign_out_everywhere_ends_all_sessions(client, customer):
    laptop = login(client, "/auth/login", customer.email)
    phone = login(client, "/auth/login", customer.email)
    response = client.post("/auth/logout-all", headers=laptop)
    assert response.status_code == 200
    assert _me(client, laptop).status_code == 401
    assert _me(client, phone).status_code == 401
    again = login(client, "/auth/login", customer.email, TEST_PASSWORD)
    assert _me(client, again).status_code == 200


def test_staff_can_sign_out_everywhere_too(client, agent):
    headers = login(client, "/auth/agent/login", agent.email)
    assert client.post("/auth/logout-all", headers=headers).status_code == 200
    assert client.get("/agent/dashboard", headers=headers).status_code == 401


def test_tokens_from_before_this_change_stay_valid_until_a_reset(client, customer):
    # Tokens issued before session versions existed have no "ver": they count as version 0.
    token = jwt.encode(
        {"sub": f"customer:{customer.customer_id}", "role": "customer", "name": "Asha"},
        get_settings().jwt_secret,
        algorithm=JWT_ALGORITHM,
    )
    assert _me(client, {"Authorization": f"Bearer {token}"}).status_code == 200


def test_a_token_with_a_wrong_version_is_refused(client, customer):
    token = jwt.encode(
        {"sub": f"customer:{customer.customer_id}", "role": "customer", "name": "A", "ver": 7},
        get_settings().jwt_secret,
        algorithm=JWT_ALGORITHM,
    )
    assert _me(client, {"Authorization": f"Bearer {token}"}).status_code == 401
