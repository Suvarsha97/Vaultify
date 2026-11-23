"""Support Agent Portal endpoints. Needs PostgreSQL; everything is rolled back afterwards."""

import pytest

from app.ai.fake_provider import FakeProvider
from app.db.enums import AuditAction, Priority, TicketStatus
from app.db.models import Ticket
from app.schemas.ticket import TicketCreate
from app.services.ticket_pipeline import create_ticket
from tests.conftest import login

ATM = TicketCreate(
    product="payments",
    subject="ATM cash not dispensed",
    description="Rs 10,000 was debited at an ATM but no cash came out.",
)
STATEMENT = TicketCreate(
    product="accounts",
    subject="Account statement",
    description="How can I download my account statement for last month?",
)


@pytest.fixture
def agent_headers(client, agent):
    return login(client, "/auth/agent/login", agent.email)


@pytest.fixture
def admin_headers(client, admin):
    return login(client, "/auth/agent/login", admin.email)


@pytest.fixture
def atm_ticket(db_session, customer) -> Ticket:
    return create_ticket(db_session, customer, ATM, FakeProvider())


def _act(client, headers, ticket_id, **body):
    return client.post(f"/agent/tickets/{ticket_id}/actions", json=body, headers=headers)


# ---------- Access ----------


def test_customers_cannot_use_the_agent_portal(client, customer):
    headers = login(client, "/auth/login", customer.email)
    assert client.get("/agent/tickets", headers=headers).status_code == 403
    assert client.get("/agent/dashboard").status_code == 401


# ---------- Queue ----------


def test_queue_puts_p1_first_and_counts_priorities(
    client, agent_headers, db_session, customer, atm_ticket
):
    statement = create_ticket(db_session, customer, STATEMENT, FakeProvider())
    page = client.get(
        "/agent/tickets", params={"search": "Test Customer", "page_size": 50}, headers=agent_headers
    ).json()
    ids = [item["ticket_id"] for item in page["items"]]
    assert ids.index(atm_ticket.ticket_id) < ids.index(statement.ticket_id)  # P1 before P3
    assert page["counts"]["P1"] >= 1 and page["counts"]["P3"] >= 1
    assert page["counts"]["all"] == page["total"]


def test_queue_filters_by_priority_and_search(client, agent_headers, atm_ticket):
    page = client.get(
        "/agent/tickets",
        params={"priority": "P1", "search": atm_ticket.ticket_id},
        headers=agent_headers,
    ).json()
    assert [item["ticket_id"] for item in page["items"]] == [atm_ticket.ticket_id]
    assert page["items"][0]["status_label"] == "Under Review"


def test_dashboard_counts(client, agent_headers, atm_ticket):
    stats = client.get("/agent/dashboard", headers=agent_headers).json()
    assert stats["total_tickets"] >= 1
    assert stats["pending_review"] >= 1
    assert stats["created_today"] >= 1


# ---------- Review screen ----------


def test_review_shows_analysis_sources_and_provenance(client, agent_headers, atm_ticket):
    detail = client.get(f"/agent/tickets/{atm_ticket.ticket_id}", headers=agent_headers).json()
    assert detail["intent"] == "atm_cash_not_dispensed"
    assert detail["priority"] == "P1"
    assert detail["sources"][0]["kb_doc_id"] == "KB-POL-ATM-01"
    assert len(detail["latest_run"]["trace_id"]) == 32
    assert set(detail["allowed_actions"]) == {"approve", "reject", "escalate", "request_info"}


def test_audit_and_trace_tabs(client, agent_headers, atm_ticket):
    audit = client.get(f"/agent/tickets/{atm_ticket.ticket_id}/audit", headers=agent_headers)
    actions = [event["action"] for event in audit.json()]
    assert actions[:2] == ["TICKET_CREATED", "PII_REDACTED"]
    trace = client.get(f"/agent/tickets/{atm_ticket.ticket_id}/trace", headers=agent_headers)
    spans = [span["span_name"] for span in trace.json()[0]["trace_events"]]
    assert spans[0] == "input_validation" and spans[-1] == "save_ticket"


# ---------- Actions ----------


def test_approve_with_edits_reaches_the_customer(
    client, agent_headers, atm_ticket, customer, db_session
):
    edited = atm_ticket.draft_reply + "\nWe have already started the reversal."
    response = _act(
        client, agent_headers, atm_ticket.ticket_id, action="approve", final_reply=edited
    )
    assert response.status_code == 200
    assert response.json()["status"] == "approved"

    ticket = db_session.get(Ticket, atm_ticket.ticket_id)
    assert ticket.reviewer_code == "AG-TEST" and ticket.resolved_at is not None
    actions = [e.action for e in ticket.audit_events]
    assert AuditAction.AGENT_EDITED in actions and AuditAction.APPROVED in actions

    customer_headers = login(client, "/auth/login", customer.email)
    seen = client.get(f"/tickets/{atm_ticket.ticket_id}", headers=customer_headers).json()
    assert seen["status_label"] == "Resolved"
    assert seen["response"].endswith("We have already started the reversal.")


def test_approve_needs_reply_text(client, agent_headers, atm_ticket):
    assert _act(client, agent_headers, atm_ticket.ticket_id, action="approve").status_code == 422


def test_impossible_transition_is_refused(client, agent_headers, atm_ticket):
    response = _act(client, agent_headers, atm_ticket.ticket_id, action="close")
    assert response.status_code == 409  # a draft must be approved or rejected first


def test_request_info_shows_action_required_to_customer(
    client, agent_headers, atm_ticket, customer
):
    response = _act(
        client,
        agent_headers,
        atm_ticket.ticket_id,
        action="request_info",
        info_request_message="Please share the ATM receipt.",
    )
    assert response.json()["status_label"] == "Awaiting Customer"
    customer_headers = login(client, "/auth/login", customer.email)
    seen = client.get(f"/tickets/{atm_ticket.ticket_id}", headers=customer_headers).json()
    assert seen["status_label"] == "Action Required"
    assert seen["agent_message"] == "Please share the ATM receipt."


def test_agent_can_change_priority_with_a_reason(client, agent_headers, atm_ticket, db_session):
    response = _act(
        client,
        agent_headers,
        atm_ticket.ticket_id,
        action="escalate",
        reason="Large amount, needs the specialist team",
        new_priority="P2",
    )
    assert response.json()["priority"] == "P2"
    ticket = db_session.get(Ticket, atm_ticket.ticket_id)
    assert ticket.status == TicketStatus.ESCALATED
    assert ticket.priority == Priority.P2
    assert AuditAction.PRIORITY_CHANGED_BY_AGENT in [e.action for e in ticket.audit_events]


def test_reject_shows_rejected_everywhere(client, agent_headers, customer, atm_ticket, db_session):
    customer_headers = login(client, "/auth/login", customer.email)
    reason = "This ATM belongs to another bank; please raise the dispute with them."
    response = _act(client, agent_headers, atm_ticket.ticket_id, action="reject", reason=reason)
    assert response.json()["status"] == "rejected"
    assert response.json()["status_label"] == "Rejected"
    assert db_session.get(Ticket, atm_ticket.ticket_id).status == TicketStatus.REJECTED

    mine = client.get(f"/tickets/{atm_ticket.ticket_id}", headers=customer_headers).json()
    assert mine["status_label"] == "Rejected"
    assert mine["response"] == reason  # the customer reads the reason

    # A rejection is final: no redraft, no escalation, only closing.
    redraft = client.post(f"/agent/tickets/{atm_ticket.ticket_id}/redraft", headers=agent_headers)
    assert redraft.status_code == 409
    escalate = client.post(
        f"/agent/tickets/{atm_ticket.ticket_id}/actions",
        json={"action": "escalate", "reason": "x"},
        headers=agent_headers,
    )
    assert escalate.status_code == 409


def test_escalate_shows_escalated_to_agent_and_customer(
    client, agent_headers, customer, atm_ticket
):
    customer_headers = login(client, "/auth/login", customer.email)
    response = _act(
        client, agent_headers, atm_ticket.ticket_id, action="escalate", reason="Needs specialist"
    )
    assert response.json()["status_label"] == "Escalated"
    mine = client.get(f"/tickets/{atm_ticket.ticket_id}", headers=customer_headers).json()
    assert mine["status_label"] == "Escalated"


# ---------- Feedback and knowledge loop ----------


def test_feedback_is_linked_to_the_latest_run(client, agent_headers, atm_ticket):
    response = client.post(
        f"/agent/tickets/{atm_ticket.ticket_id}/feedback",
        json={"helpful": True, "edit_level": "minor", "comment": "Good, small wording fix"},
        headers=agent_headers,
    )
    assert response.status_code == 201
    assert response.json()["run_id"] == str(atm_ticket.ai_runs[-1].run_id)


def test_kb_suggestion_agent_suggests_admin_decides(
    client, agent_headers, admin_headers, atm_ticket
):
    created = client.post(
        f"/agent/tickets/{atm_ticket.ticket_id}/kb-suggestions",
        json={"proposed_text": "Customers can raise an ATM complaint from the first day."},
        headers=agent_headers,
    )
    assert created.status_code == 201
    suggestion_id = created.json()["suggestion_id"]
    url = f"/agent/kb-suggestions/{suggestion_id}/review"

    assert client.post(url, json={"decision": "promote"}, headers=agent_headers).status_code == 403
    promoted = client.post(url, json={"decision": "promote"}, headers=admin_headers)
    assert promoted.json()["status"] == "promoted"
    assert promoted.json()["reviewed_by"] == "AG-ADMIN"
    assert client.post(url, json={"decision": "discard"}, headers=admin_headers).status_code == 409
