"""Forgot password for agents and admins: the same secure flow as customers."""

import re

from app.db.models import Agent, PasswordResetToken
from tests.conftest import TEST_PASSWORD, login, read_outbox

NEW_PASSWORD = "Green#Valley58"


def _token(outbox) -> str:
    text = read_outbox(outbox, "password_reset")[-1]["text"]
    return re.search(r"agent/reset-password\?token=([\w-]+)", text)[1]


def test_staff_reset_link_points_to_the_staff_page_and_works(
    client, agent, email_outbox, db_session
):
    response = client.post("/auth/agent/forgot-password", json={"email": agent.email})
    assert response.status_code == 202
    token = _token(email_outbox)
    stored = db_session.query(PasswordResetToken).filter_by(agent_code=agent.agent_code).one()
    assert stored.customer_id is None and token not in stored.token_hash

    done = client.post("/auth/reset-password", json={"token": token, "password": NEW_PASSWORD})
    assert done.status_code == 200
    assert read_outbox(email_outbox, "password_changed")[0]["to"] == agent.email
    login(client, "/auth/agent/login", agent.email, NEW_PASSWORD)
    old = client.post("/auth/agent/login", json={"email": agent.email, "password": TEST_PASSWORD})
    assert old.status_code == 401


def test_admins_can_reset_too(client, admin, email_outbox):
    client.post("/auth/agent/forgot-password", json={"email": admin.email})
    token = _token(email_outbox)
    done = client.post("/auth/reset-password", json={"token": token, "password": NEW_PASSWORD})
    assert done.status_code == 200
    login(client, "/auth/agent/login", admin.email, NEW_PASSWORD)


def test_unknown_and_customer_emails_get_the_same_answer_and_no_staff_email(
    client, agent, customer, email_outbox
):
    known = client.post("/auth/agent/forgot-password", json={"email": agent.email})
    unknown = client.post("/auth/agent/forgot-password", json={"email": "nobody.x@gmail.com"})
    a_customer = client.post("/auth/agent/forgot-password", json={"email": customer.email})
    assert known.json() == unknown.json() == a_customer.json()
    assert len(read_outbox(email_outbox, "password_reset")) == 1  # only the staff account


def test_deactivated_staff_cannot_reset(client, agent, db_session, email_outbox):
    client.post("/auth/agent/forgot-password", json={"email": agent.email})
    token = _token(email_outbox)
    db_session.get(Agent, agent.agent_code).is_active = False
    db_session.flush()
    response = client.post("/auth/reset-password", json={"token": token, "password": NEW_PASSWORD})
    assert response.status_code == 400


def test_staff_reset_ends_old_staff_sessions_and_unlocks(client, agent, db_session, email_outbox):
    from datetime import datetime, timedelta, timezone

    headers = login(client, "/auth/agent/login", agent.email)
    record = db_session.get(Agent, agent.agent_code)
    record.locked_until = datetime.now(timezone.utc) + timedelta(minutes=10)
    db_session.flush()
    client.post("/auth/agent/forgot-password", json={"email": agent.email})
    client.post(
        "/auth/reset-password", json={"token": _token(email_outbox), "password": NEW_PASSWORD}
    )
    assert client.get("/agent/dashboard", headers=headers).status_code == 401
    login(client, "/auth/agent/login", agent.email, NEW_PASSWORD)  # unlocked


def test_the_password_changed_email_sends_staff_to_the_staff_sign_in():
    from app.services.notifications import password_changed_email

    mail = password_changed_email("a@gmail.com", "Test Agent", "/agent/signin")
    assert "/agent/signin" in mail.html
