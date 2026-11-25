"""The admin portal: staff management, the audit log and analytics, all admin-only."""

import re
import uuid

import pytest

from app.ai.fake_provider import FakeProvider
from app.db.models import Agent, SecurityEvent, Ticket
from app.schemas.ticket import TicketCreate
from app.services.ticket_pipeline import create_ticket
from tests.conftest import login, read_outbox


@pytest.fixture
def admin_headers(client, admin):
    return login(client, "/auth/agent/login", admin.email)


@pytest.fixture
def agent_headers(client, agent):
    return login(client, "/auth/agent/login", agent.email)


NEW = {
    "display_name": "Meera Iyer",
    # A fresh address each run, so the test never clashes with real data in the database.
    "email": f"meera.test.{uuid.uuid4().hex[:8]}@gmail.com",
    "role": "agent",
    "queues": ["fraud_disputes"],
}


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("get", "/admin/staff"),
        ("post", "/admin/staff"),
        ("patch", "/admin/staff/AG-TEST"),
        ("get", "/admin/audit"),
        ("get", "/admin/analytics"),
    ],
)
def test_agents_cannot_use_admin_endpoints(client, agent_headers, method, path):
    response = getattr(client, method)(
        path, headers=agent_headers, **({"json": NEW} if method != "get" else {})
    )
    assert response.status_code == 403


def test_admin_adds_staff_who_set_their_own_password(
    client, admin_headers, email_outbox, db_session
):
    response = client.post("/admin/staff", json=NEW, headers=admin_headers)
    assert response.status_code == 201
    created = response.json()
    assert re.fullmatch(r"AG-\d{3}", created["agent_code"]) and created["queues"] == [
        "fraud_disputes"
    ]

    invite = read_outbox(email_outbox, "staff_invite")[0]
    assert invite["to"] == NEW["email"]
    token = re.search(r"agent/reset-password\?token=([\w-]+)", invite["text"])[1]
    done = client.post("/auth/reset-password", json={"token": token, "password": "Green#Valley58"})
    assert done.status_code == 200
    login(client, "/auth/agent/login", NEW["email"], "Green#Valley58")
    events = db_session.query(SecurityEvent).filter_by(event_type="staff_created").all()
    assert created["agent_code"] in [e.details["target"] for e in events]


def test_duplicate_and_non_gmail_staff_are_refused(client, admin_headers, agent):
    assert (
        client.post(
            "/admin/staff", json={**NEW, "email": agent.email}, headers=admin_headers
        ).status_code
        == 409
    )
    bad = client.post("/admin/staff", json={**NEW, "email": "x@yahoo.com"}, headers=admin_headers)
    assert bad.status_code == 422


def test_admin_changes_role_and_queues(client, admin_headers, agent, db_session):
    headers = login(client, "/auth/agent/login", agent.email)
    response = client.patch(
        f"/admin/staff/{agent.agent_code}",
        json={"role": "lead", "queues": ["lending", "cards_payments"]},
        headers=admin_headers,
    )
    assert response.status_code == 200
    assert response.json()["role"] == "lead"
    assert sorted(response.json()["queues"]) == ["cards_payments", "lending"]
    assert client.get("/agent/dashboard", headers=headers).status_code == 401  # sign in again


def test_deactivating_staff_ends_sessions_and_releases_tickets(
    client, admin_headers, agent, customer, db_session
):
    headers = login(client, "/auth/agent/login", agent.email)
    ticket = create_ticket(
        db_session,
        customer,
        TicketCreate(
            product="cards", subject="Card blocked", description="My card is blocked at shops."
        ),
        FakeProvider(),
    )
    client.post(
        f"/agent/tickets/{ticket.ticket_id}/assign",
        json={"agent_code": agent.agent_code},
        headers=headers,
    )

    response = client.patch(
        f"/admin/staff/{agent.agent_code}", json={"is_active": False}, headers=admin_headers
    )
    assert response.status_code == 200 and response.json()["is_active"] is False
    assert client.get("/agent/dashboard", headers=headers).status_code == 401
    assert db_session.get(Ticket, ticket.ticket_id).assigned_agent_code is None
    events = db_session.query(SecurityEvent).filter_by(event_type="staff_deactivated").all()
    mine = [e for e in events if e.details["target"] == agent.agent_code]
    assert mine and mine[-1].details["changes"]["tickets_released"] == 1


def test_admins_cannot_lock_themselves_out(client, admin_headers, admin):
    me = f"/admin/staff/{admin.agent_code}"
    assert client.patch(me, json={"is_active": False}, headers=admin_headers).status_code == 409
    assert client.patch(me, json={"role": "agent"}, headers=admin_headers).status_code == 409


def test_unlock_clears_a_sign_in_lock(client, admin_headers, agent, db_session):
    from datetime import datetime, timedelta, timezone

    record = db_session.get(Agent, agent.agent_code)
    record.locked_until = datetime.now(timezone.utc) + timedelta(minutes=10)
    db_session.flush()
    response = client.patch(
        f"/admin/staff/{agent.agent_code}", json={"unlock": True}, headers=admin_headers
    )
    assert response.json()["locked_until"] is None


def test_audit_log_lists_actions_across_tickets(client, admin_headers, customer, db_session):
    ticket = create_ticket(
        db_session,
        customer,
        TicketCreate(
            product="cards", subject="Card blocked", description="My card is blocked at shops."
        ),
        FakeProvider(),
    )
    page = client.get(f"/admin/audit?ticket_id={ticket.ticket_id}", headers=admin_headers).json()
    assert page["total"] >= 3
    assert "TICKET_CREATED" in {row["action"] for row in page["items"]}
    assert all(row["ticket_id"] == ticket.ticket_id for row in page["items"])
    created = client.get(
        "/admin/audit?action=TICKET_CREATED&page_size=5", headers=admin_headers
    ).json()
    assert all(row["action"] == "TICKET_CREATED" for row in created["items"])


def test_analytics_add_up(client, admin_headers, customer, db_session):
    create_ticket(
        db_session,
        customer,
        TicketCreate(
            product="loans",
            subject="Loan status",
            description="What is my loan application status?",
        ),
        FakeProvider(),
    )
    data = client.get("/admin/analytics", headers=admin_headers).json()
    assert data["total_tickets"] >= 1
    assert sum(row["count"] for row in data["by_status"]) == data["total_tickets"]
    assert sum(row["count"] for row in data["by_priority"]) == data["total_tickets"]
    assert 0 <= data["reopen_rate"] <= 1 and 0 <= data["ai_failure_rate"] <= 1
    assert any(row["agent_code"] for row in data["workload"])
