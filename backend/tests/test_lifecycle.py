"""The ticket lifecycle: ownership, specialist queues, reopening and closing."""

from datetime import datetime, timedelta, timezone

import pytest

from app.ai.fake_provider import FakeProvider
from app.core.security import hash_password
from app.db.enums import AgentRole, AuditAction, TicketStatus
from app.db.models import Agent, AuditEvent, Ticket
from app.schemas.ticket import TicketCreate
from app.services import lifecycle
from app.services.ticket_pipeline import create_ticket
from tests.conftest import TEST_PASSWORD, login, read_outbox

FRAUD = TicketCreate(
    product="cards",
    subject="Payments I never made",
    description="There are three online card payments I never made, please help me urgently.",
)


@pytest.fixture
def ticket(db_session, customer) -> Ticket:
    return create_ticket(db_session, customer, FRAUD, FakeProvider())


@pytest.fixture
def agent_headers(client, agent):
    return login(client, "/auth/agent/login", agent.email)


@pytest.fixture
def admin_headers(client, admin):
    return login(client, "/auth/agent/login", admin.email)


@pytest.fixture
def specialist(db_session):
    person = Agent(
        agent_code="AG-FRAUD",
        display_name="Fraud Specialist",
        email="fraud.specialist@gmail.com",
        password_hash=hash_password(TEST_PASSWORD),
        role=AgentRole.AGENT,
        queues=["fraud_disputes"],
    )
    db_session.add(person)
    db_session.flush()
    return person


@pytest.fixture
def customer_headers(client, customer):
    return login(client, "/auth/login", customer.email)


def _act(client, headers, ticket_id, **body):
    return client.post(f"/agent/tickets/{ticket_id}/actions", json=body, headers=headers)


def _assign(client, headers, ticket_id, agent_code):
    return client.post(
        f"/agent/tickets/{ticket_id}/assign", json={"agent_code": agent_code}, headers=headers
    )


def _resolve(client, headers, ticket_id):
    response = _act(client, headers, ticket_id, action="approve", final_reply="Fixed for you.")
    assert response.status_code == 200, response.text


# ---------- Escalation to specialist queues ----------


def test_escalation_goes_to_the_suggested_queue_and_tells_the_customer(
    client, admin_headers, ticket, email_outbox
):
    response = _act(client, admin_headers, ticket.ticket_id, action="escalate", reason="Fraud")
    detail = response.json()
    assert detail["status_label"] == "Escalated"
    assert detail["specialist_queue"] == "fraud_disputes"
    assert detail["specialist_queue_label"] == "Fraud & Disputes"
    assert detail["assigned_agent_code"] is None  # a queue member picks it up
    mail = read_outbox(email_outbox, "ticket_escalated")[0]
    assert "Fraud & Disputes" in mail["text"]


def test_only_queue_members_and_managers_work_on_escalated_tickets(
    client, agent_headers, admin_headers, specialist, ticket
):
    _act(client, admin_headers, ticket.ticket_id, action="escalate", reason="Fraud")
    outsider = _act(
        client,
        agent_headers,
        ticket.ticket_id,
        action="request_info",
        info_request_message="Which payments?",
    )
    assert outsider.status_code == 403 and "Fraud & Disputes" in outsider.text
    seen = client.get(f"/agent/tickets/{ticket.ticket_id}", headers=agent_headers).json()
    assert seen["can_act"] is False and seen["allowed_actions"] == []

    specialist_headers = login(client, "/auth/agent/login", specialist.email)
    claimed = _assign(client, specialist_headers, ticket.ticket_id, specialist.agent_code)
    assert (
        claimed.status_code == 200 and claimed.json()["assigned_agent_name"] == "Fraud Specialist"
    )
    _resolve(client, specialist_headers, ticket.ticket_id)


def test_escalated_ticket_cannot_be_assigned_outside_its_queue(
    client, admin_headers, agent, ticket
):
    _act(client, admin_headers, ticket.ticket_id, action="escalate", reason="Fraud")
    response = _assign(client, admin_headers, ticket.ticket_id, agent.agent_code)
    assert response.status_code == 422 and "not in the Fraud & Disputes team" in response.text


# ---------- Ownership ----------


def test_first_agent_to_act_owns_the_ticket_and_others_are_blocked(
    client, agent_headers, specialist, ticket, db_session
):
    _act(
        client,
        agent_headers,
        ticket.ticket_id,
        action="request_info",
        info_request_message="Please share the dates.",
    )
    assert db_session.get(Ticket, ticket.ticket_id).assigned_agent_code == "AG-TEST"
    other = login(client, "/auth/agent/login", specialist.email)
    blocked = _act(client, other, ticket.ticket_id, action="close")
    assert blocked.status_code == 403 and "assigned to Test Agent" in blocked.text


def test_agents_take_tickets_for_themselves_only_admins_reassign(
    client, agent_headers, admin_headers, agent, specialist, ticket, db_session
):
    assert (
        _assign(client, agent_headers, ticket.ticket_id, specialist.agent_code).status_code == 403
    )
    assert _assign(client, agent_headers, ticket.ticket_id, agent.agent_code).status_code == 200
    reassigned = _assign(client, admin_headers, ticket.ticket_id, specialist.agent_code)
    assert reassigned.status_code == 200
    actions = [e.action for e in db_session.query(AuditEvent).filter_by(ticket_id=ticket.ticket_id)]
    assert actions.count(AuditAction.ASSIGNED) == 2  # both changes are in the history


def test_queue_filters(client, agent_headers, agent, ticket):
    _assign(client, agent_headers, ticket.ticket_id, agent.agent_code)
    mine = client.get("/agent/tickets?scope=mine", headers=agent_headers).json()
    assert [t["ticket_id"] for t in mine["items"]] == [ticket.ticket_id]
    assert mine["items"][0]["assigned_agent_name"] == "Test Agent"
    unassigned = client.get("/agent/tickets?scope=unassigned", headers=agent_headers).json()
    assert ticket.ticket_id not in [t["ticket_id"] for t in unassigned["items"]]


# ---------- Resolved, reopened, closed ----------


def test_customer_can_reopen_a_resolved_ticket_with_a_reason(
    client, agent_headers, customer_headers, ticket, email_outbox, db_session
):
    _resolve(client, agent_headers, ticket.ticket_id)
    mine = client.get(f"/tickets/{ticket.ticket_id}", headers=customer_headers).json()
    assert mine["status_label"] == "Resolved" and mine["can_reopen"] and mine["can_confirm"]

    response = client.post(
        f"/tickets/{ticket.ticket_id}/reopen",
        json={"reason": "The refund has still not arrived in my account."},
        headers=customer_headers,
    )
    assert response.status_code == 200
    assert response.json()["status_label"] == "Reopened"
    assert db_session.get(Ticket, ticket.ticket_id).reopen_count == 1
    reopened = read_outbox(email_outbox, "staff_reopened")
    assert [m["to"] for m in reopened] == ["test.agent@gmail.com"]  # back to its handler

    again = _act(
        client,
        agent_headers,
        ticket.ticket_id,
        action="approve",
        final_reply="The refund was sent again today.",
    )
    assert again.json()["status_label"] == "Resolved"


def test_a_rejected_ticket_can_be_reopened_too(client, agent_headers, customer_headers, ticket):
    _act(client, agent_headers, ticket.ticket_id, action="reject", reason="Not our transaction.")
    response = client.post(
        f"/tickets/{ticket.ticket_id}/reopen",
        json={"reason": "It is our card, here are more details about the payments."},
        headers=customer_headers,
    )
    assert response.json()["status_label"] == "Reopened"


def test_reopening_is_refused_after_the_reopen_period(
    client, agent_headers, customer_headers, ticket, db_session
):
    _resolve(client, agent_headers, ticket.ticket_id)
    record = db_session.get(Ticket, ticket.ticket_id)
    record.resolved_at = datetime.now(timezone.utc) - timedelta(days=lifecycle.REOPEN_DAYS + 1)
    db_session.flush()
    response = client.post(
        f"/tickets/{ticket.ticket_id}/reopen",
        json={"reason": "Still not fixed, please look again."},
        headers=customer_headers,
    )
    assert response.status_code == 409


def test_old_decisions_close_automatically_with_a_system_entry(
    client, agent_headers, ticket, db_session
):
    _resolve(client, agent_headers, ticket.ticket_id)
    record = db_session.get(Ticket, ticket.ticket_id)
    record.resolved_at = datetime.now(timezone.utc) - timedelta(days=lifecycle.REOPEN_DAYS + 1)
    db_session.flush()
    assert lifecycle.close_stale(db_session) >= 1
    assert db_session.get(Ticket, ticket.ticket_id).status == TicketStatus.CLOSED
    last = (
        db_session.query(AuditEvent)
        .filter_by(ticket_id=ticket.ticket_id, action=AuditAction.CLOSED)
        .one()
    )
    assert last.actor_code == "system"


def test_customer_confirms_a_resolution_and_the_ticket_closes(
    client, agent_headers, customer_headers, ticket
):
    early = client.post(f"/tickets/{ticket.ticket_id}/confirm", headers=customer_headers)
    assert early.status_code == 409  # nothing to confirm yet
    _resolve(client, agent_headers, ticket.ticket_id)
    response = client.post(f"/tickets/{ticket.ticket_id}/confirm", headers=customer_headers)
    assert response.json()["status_label"] == "Closed"
    assert response.json()["can_reopen"] is False


def test_other_customers_cannot_reopen_my_ticket(client, db_session, agent_headers, ticket):
    from app.db.models import Customer

    stranger = Customer(
        full_name="Someone Else",
        email="someone.else@gmail.com",
        password_hash=hash_password(TEST_PASSWORD),
        email_verified=True,
    )
    db_session.add(stranger)
    db_session.flush()
    _resolve(client, agent_headers, ticket.ticket_id)
    headers = login(client, "/auth/login", stranger.email)
    response = client.post(
        f"/tickets/{ticket.ticket_id}/reopen",
        json={"reason": "Trying to reopen someone else's ticket."},
        headers=headers,
    )
    assert response.status_code == 404
