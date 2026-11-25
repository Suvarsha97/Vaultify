"""Admin card operations, payment cases, Customer Management and the assignment board."""

import re

import pytest

from app.ai.fake_provider import FakeProvider
from app.core.security import hash_password
from app.db.enums import AgentRole, AuditAction, CardStatus, TicketStatus
from app.db.models import Agent, AuditEvent, Card, CardAction, Customer, SecurityEvent, Ticket
from app.schemas.ticket import TicketCreate
from app.services.profiles import ensure_profile
from app.services.ticket_pipeline import create_ticket
from tests.conftest import TEST_PASSWORD, login, read_outbox


@pytest.fixture
def admin_headers(client, admin):
    return login(client, "/auth/agent/login", admin.email)


@pytest.fixture
def agent_headers(client, agent):
    return login(client, "/auth/agent/login", agent.email)


@pytest.fixture
def lead(db_session):
    person = Agent(
        agent_code="AG-LEAD",
        display_name="Lead Person",
        email="lead.person@gmail.com",
        password_hash=hash_password(TEST_PASSWORD),
        role=AgentRole.LEAD,
    )
    db_session.add(person)
    db_session.flush()
    return person


@pytest.fixture
def card(db_session, customer) -> Card:
    ensure_profile(db_session, customer)
    return (
        db_session.query(Card)
        .filter_by(customer_id=customer.customer_id)
        .order_by(Card.card_id)
        .first()
    )


@pytest.fixture
def card_ticket(db_session, customer) -> Ticket:
    return create_ticket(
        db_session,
        customer,
        TicketCreate(
            product="cards",
            subject="Card declined everywhere",
            description="My debit card is declined at every shop since this morning.",
        ),
        FakeProvider(),
    )


def _events_for(db, event_type, card):
    """Security events of one type about this card only (other data may be present)."""
    events = db.query(SecurityEvent).filter_by(event_type=event_type).all()
    return [e for e in events if (e.details or {}).get("card_id") == card.card_id]


def _block(client, headers, card_id, **body):
    return client.post(
        f"/admin/cards/{card_id}/block", json={"reason": "lost", **body}, headers=headers
    )


def _unblock(client, headers, card_id, **body):
    payload = {"note": "Customer confirmed the card is back with them.", **body}
    return client.post(f"/admin/cards/{card_id}/unblock", json=payload, headers=headers)


# ---------- Permissions ----------


def test_only_admins_can_block_or_unblock(client, card, agent_headers, lead, customer):
    lead_headers = login(client, "/auth/agent/login", lead.email)
    customer_headers = login(client, "/auth/login", customer.email)
    for headers in (agent_headers, lead_headers, customer_headers):
        assert _block(client, headers, card.card_id).status_code == 403
        body = {"ticket_id": "VLT-1", "admin_password": TEST_PASSWORD}
        assert _unblock(client, headers, card.card_id, **body).status_code == 403


# ---------- Block ----------


def test_blocking_changes_status_logs_audits_and_emails(
    client, admin_headers, card, customer, db_session, email_outbox
):
    response = _block(client, admin_headers, card.card_id, note="Customer called: card lost")
    assert response.status_code == 200 and response.json()["status"] == "blocked"
    assert re.fullmatch(r"•••• •••• •••• \d{4}", response.json()["masked_number"])
    action = db_session.query(CardAction).filter_by(card_id=card.card_id).one()
    assert action.from_status == CardStatus.ACTIVE and action.to_status == CardStatus.BLOCKED
    audit = (
        db_session.query(AuditEvent)
        .filter_by(action=AuditAction.CARD_BLOCKED, entity_id=str(card.card_id))
        .one()
    )
    assert audit.entity_type == "card" and audit.entity_id == str(card.card_id)
    assert card.last4 not in str(audit.details)
    assert len(_events_for(db_session, "card_blocked", card)) == 1
    mail = read_outbox(email_outbox, "card_blocked")[0]
    assert mail["to"] == customer.email and card.last4 not in mail["text"]


def test_blocking_twice_or_an_expired_card_is_refused(client, admin_headers, card, db_session):
    _block(client, admin_headers, card.card_id)
    assert _block(client, admin_headers, card.card_id).status_code == 409
    card.status = CardStatus.EXPIRED
    db_session.flush()
    assert _block(client, admin_headers, card.card_id).status_code == 409


def test_a_linked_ticket_must_be_the_same_customers(client, admin_headers, card, db_session):
    other = Customer(
        full_name="Other Person",
        email="other.cards@gmail.com",
        password_hash=hash_password(TEST_PASSWORD),
        email_verified=True,
    )
    db_session.add(other)
    db_session.flush()
    theirs = create_ticket(
        db_session,
        other,
        TicketCreate(product="cards", subject="Card", description="My card does not work."),
        FakeProvider(),
    )
    response = _block(client, admin_headers, card.card_id, ticket_id=theirs.ticket_id)
    assert response.status_code == 409 and "this customer's" in response.text


# ---------- Unblock ----------


def test_unblocking_needs_the_admins_password(client, admin_headers, card, card_ticket, db_session):
    _block(client, admin_headers, card.card_id, reason="customer_request")
    wrong = _unblock(
        client,
        admin_headers,
        card.card_id,
        ticket_id=card_ticket.ticket_id,
        admin_password="Wrong#Pass99",
    )
    assert wrong.status_code == 403
    assert db_session.get(Card, card.card_id).status == CardStatus.BLOCKED
    assert len(_events_for(db_session, "step_up_failed", card)) == 1
    missing = client.post(
        f"/admin/cards/{card.card_id}/unblock",
        json={"note": "No ticket given here.", "admin_password": TEST_PASSWORD},
        headers=admin_headers,
    )
    assert missing.status_code == 422


def test_a_card_blocked_as_lost_needs_its_ticket_resolved_first(
    client, admin_headers, card, card_ticket, db_session, email_outbox
):
    _block(client, admin_headers, card.card_id, reason="lost")
    body = {"ticket_id": card_ticket.ticket_id, "admin_password": TEST_PASSWORD}
    early = _unblock(client, admin_headers, card.card_id, **body)
    assert early.status_code == 409 and "resolve ticket" in early.text

    db_session.get(Ticket, card_ticket.ticket_id).status = TicketStatus.APPROVED
    db_session.flush()
    done = _unblock(client, admin_headers, card.card_id, **body)
    assert done.status_code == 200 and done.json()["status"] == "active"
    unblock = db_session.query(CardAction).filter_by(action="unblock", card_id=card.card_id).one()
    assert unblock.verified and unblock.ticket_id == card_ticket.ticket_id
    assert read_outbox(email_outbox, "card_unblocked")


def test_a_customer_request_block_can_be_lifted_with_an_open_ticket(
    client, admin_headers, card, card_ticket
):
    _block(client, admin_headers, card.card_id, reason="customer_request")
    body = {"ticket_id": card_ticket.ticket_id, "admin_password": TEST_PASSWORD}
    assert _unblock(client, admin_headers, card.card_id, **body).status_code == 200


# ---------- Payment cases ----------


def test_admins_record_outcomes_on_card_and_payment_tickets_only(
    client, admin_headers, agent_headers, card_ticket, customer, db_session
):
    url = f"/admin/tickets/{card_ticket.ticket_id}/payment-outcome"
    body = {"outcome": "card_replaced", "note": "New card issued (simulated)."}
    assert client.post(url, json=body, headers=agent_headers).status_code == 403
    assert client.post(url, json=body, headers=admin_headers).status_code == 200
    cases = client.get("/admin/payment-cases", headers=admin_headers).json()
    case = next(c for c in cases if c["ticket_id"] == card_ticket.ticket_id)
    assert case["latest_outcome"] == "card_replaced"

    loan = create_ticket(
        db_session,
        customer,
        TicketCreate(product="loans", subject="Loan status", description="Loan status please."),
        FakeProvider(),
    )
    refused = client.post(
        f"/admin/tickets/{loan.ticket_id}/payment-outcome", json=body, headers=admin_headers
    )
    assert refused.status_code == 409


# ---------- Customer Management ----------


def test_customer_management_is_admin_only_and_masked(
    client, admin_headers, agent_headers, lead, card, card_ticket, customer
):
    lead_headers = login(client, "/auth/agent/login", lead.email)
    for headers in (agent_headers, lead_headers):
        assert client.get("/admin/customers", headers=headers).status_code == 403
    page = client.get(f"/admin/customers?search={customer.email}", headers=admin_headers).json()
    row = page["items"][0]
    assert row["customer_id"] == customer.customer_id and row["card_payment_tickets"] >= 1

    detail = client.get(f"/admin/customers/{customer.customer_id}", headers=admin_headers).json()
    assert detail["simulated"] is True and detail["cards"]
    assert all(c["masked_number"].startswith("•••• ") for c in detail["cards"])
    assert detail["accounts"][0]["masked_number"].startswith("XXXX XXXX ")
    assert any(t["card_or_payment"] for t in detail["tickets"])


# ---------- Assignment board and staff statistics ----------


def test_the_assignment_board_and_bulk_assign(
    client, admin_headers, agent_headers, agent, lead, card_ticket, db_session
):
    assert client.get("/admin/assignments", headers=agent_headers).status_code == 403
    lead_headers = login(client, "/auth/agent/login", lead.email)
    board = client.get("/admin/assignments?unassigned=true", headers=lead_headers).json()
    assert card_ticket.ticket_id in [t["ticket_id"] for t in board["items"]]

    result = client.post(
        "/admin/assignments/bulk",
        json={
            "ticket_ids": [card_ticket.ticket_id, "VLT-0000-0000"],
            "agent_code": agent.agent_code,
        },
        headers=admin_headers,
    ).json()
    assert result["updated"] == [card_ticket.ticket_id]
    assert result["skipped"] == {"VLT-0000-0000": "not found"}
    assert db_session.get(Ticket, card_ticket.ticket_id).assigned_agent_code == agent.agent_code
    board = client.get(f"/admin/assignments?agent={agent.agent_code}", headers=admin_headers)
    workload = {w["agent_code"]: w["open"] for w in board.json()["workload"]}
    assert workload[agent.agent_code] >= 1


def test_escalated_tickets_are_only_bulk_assigned_to_their_team(
    client, admin_headers, agent, card_ticket, db_session
):
    ticket = db_session.get(Ticket, card_ticket.ticket_id)
    ticket.status, ticket.specialist_queue = TicketStatus.ESCALATED, "fraud_disputes"
    db_session.flush()
    result = client.post(
        "/admin/assignments/bulk",
        json={"ticket_ids": [ticket.ticket_id], "agent_code": agent.agent_code},
        headers=admin_headers,
    ).json()
    assert ticket.ticket_id in result["skipped"]


def test_staff_statistics_and_phone(client, admin_headers, agent, card_ticket, db_session):
    ticket = db_session.get(Ticket, card_ticket.ticket_id)
    ticket.assigned_agent_code = agent.agent_code
    db_session.flush()
    response = client.patch(
        f"/admin/staff/{agent.agent_code}", json={"phone": "98450 12345"}, headers=admin_headers
    )
    assert response.json()["phone"] == "9845012345"
    row = next(
        s
        for s in client.get("/admin/staff", headers=admin_headers).json()
        if s["agent_code"] == agent.agent_code
    )
    assert row["open_tickets"] >= 1 and row["pending_tickets"] >= 1
    assert "resolved_tickets" in row
    bad = client.patch(
        f"/admin/staff/{agent.agent_code}", json={"phone": "12345"}, headers=admin_headers
    )
    assert bad.status_code == 422


def test_agents_see_card_names_and_statuses_on_a_ticket_but_no_numbers(
    client, agent_headers, card, card_ticket
):
    detail = client.get(f"/agent/tickets/{card_ticket.ticket_id}", headers=agent_headers).json()
    assert detail["customer_cards"] and detail["customer_cards"][0]["status"] == "active"
    assert card.last4 not in str(detail["customer_cards"])
