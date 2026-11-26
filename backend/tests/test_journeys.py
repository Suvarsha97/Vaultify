"""End-to-end journeys through the API, the way people actually use Vaultify.

Each test walks one whole story across the customer, agent and admin portals, checking
what every person sees at each step. The unit tests prove the parts; these prove the parts
work together. Stand-in AI, a rolled-back database and a temporary email outbox, as always.
"""

import re
import uuid

import pytest

from app.db.enums import AuditAction
from app.db.models import AuditEvent
from tests.conftest import login, read_outbox
from tests.test_incidents import _wave
from tests.test_incidents import people as people  # noqa: F401 (fixture)
from tests.test_incidents import settings as settings  # noqa: F401 (fixture)

STRONG_PASSWORD = "Blue#River42"


def _bearer(response) -> dict:
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def _actions(client, ticket_id, headers) -> list[str]:
    events = client.get(f"/agent/tickets/{ticket_id}/audit", headers=headers).json()
    return [e["action"] for e in events]


# ---------------------------------------------------------------------------
# Journey 1: a new customer, from sign-up to a closed ticket
# ---------------------------------------------------------------------------


def test_new_customer_journey_from_sign_up_to_a_closed_ticket(client, agent, email_outbox):
    email = f"journey.{uuid.uuid4().hex[:10]}@gmail.com"

    # 1. Sign up, then verify with the 6-digit code from the email.
    signup = {"full_name": "Journey Person", "email": email, "password": STRONG_PASSWORD}
    assert client.post("/auth/signup", json=signup).status_code == 202
    code = re.search(r"\b(\d{6})\b", read_outbox(email_outbox, "verification")[-1]["text"])[1]
    verified = client.post("/auth/verify-email", json={"email": email, "code": code})
    assert verified.status_code == 200, verified.text
    me = _bearer(client.post("/auth/login", json={"email": email, "password": STRONG_PASSWORD}))

    # 2. A banking profile exists, and Penny answers from it (masked, own data only).
    profile = client.get("/me/profile", headers=me).json()
    assert profile["accounts"] and profile["cards"] and profile["simulated"] is True
    assert all(c["masked_number"].startswith("\u2022\u2022\u2022\u2022") for c in profile["cards"])
    penny = client.post("/chat", json={"message": "What is my balance?"}, headers=me).json()
    assert penny["kind"] == "account_query" and "balance" in penny["reply"].lower()

    # 3. Raise a ticket: saved, analysed, acknowledged by email.
    raised = client.post(
        "/tickets",
        json={
            "product": "cards",
            "subject": "Card declined abroad",
            "description": "My debit card was declined at a shop in Dubai yesterday evening.",
        },
        headers=me,
    )
    assert raised.status_code == 201, raised.text
    ticket_id = raised.json()["ticket_id"]
    assert raised.json()["status_label"] == "In Progress"
    assert any(ticket_id in m["text"] for m in read_outbox(email_outbox, "ticket_received"))

    # 4. The agent finds it, and asks the customer for more information.
    staff = login(client, "/auth/agent/login", agent.email)
    queue = client.get(f"/agent/tickets?search={ticket_id}", headers=staff).json()
    assert [t["ticket_id"] for t in queue["items"]] == [ticket_id]
    review = client.get(f"/agent/tickets/{ticket_id}", headers=staff).json()
    assert review["summary"] and review["priority"]  # the AI analysis and the rules' priority
    asked = client.post(
        f"/agent/tickets/{ticket_id}/actions",
        json={"action": "request_info", "info_request_message": "Which date and amount?"},
        headers=staff,
    )
    assert asked.status_code == 200, asked.text

    # 5. The customer sees "Action Required" and answers.
    mine = client.get(f"/tickets/{ticket_id}", headers=me).json()
    assert mine["status_label"] == "Action Required" and mine["agent_message"]
    answered = client.post(
        f"/tickets/{ticket_id}/info",
        data={"note": "It was on 24 November, for about 3,000 rupees."},
        headers=me,
    )
    assert answered.status_code == 200, answered.text

    # 6. The agent approves a reply; the customer reads it and is emailed.
    reply = "Thanks for the details. International use was switched off; we have enabled it."
    approved = client.post(
        f"/agent/tickets/{ticket_id}/actions",
        json={"action": "approve", "final_reply": reply},
        headers=staff,
    )
    assert approved.status_code == 200, approved.text
    mine = client.get(f"/tickets/{ticket_id}", headers=me).json()
    assert mine["status_label"] == "Resolved" and mine["response"] == reply
    assert mine["can_reopen"] is True and mine["can_confirm"] is True
    assert read_outbox(email_outbox, "ticket_approved")

    # 7. Not quite solved: the customer reopens; the agent answers again; the customer closes.
    reopened = client.post(
        f"/tickets/{ticket_id}/reopen",
        json={"reason": "The card is still declined at shops abroad today."},
        headers=me,
    )
    assert reopened.json()["status_label"] == "Reopened"
    again = client.post(
        f"/agent/tickets/{ticket_id}/actions",
        json={"action": "approve", "final_reply": reply + " Please try again now."},
        headers=staff,
    )
    assert again.status_code == 200, again.text
    closed = client.post(f"/tickets/{ticket_id}/confirm", headers=me).json()
    assert closed["status_label"] == "Closed" and closed["can_reopen"] is False

    # 8. The whole story is in the audit trail, in order.
    actions = _actions(client, ticket_id, staff)
    story = [
        "TICKET_CREATED",
        "INFO_REQUESTED",
        "INFO_RECEIVED",
        "APPROVED",
        "REOPENED",
        "APPROVED",
        "RESOLUTION_CONFIRMED",
    ]
    positions = [actions.index(step) for step in story[:4]]
    positions += [len(actions) - 1 - actions[::-1].index(step) for step in story[4:]]
    assert positions == sorted(positions), actions

    # 9. Nobody else can see it: another customer gets "not found", visitors are refused.
    other = login(client, "/auth/login", _other_customer(client, email_outbox), STRONG_PASSWORD)
    assert client.get(f"/tickets/{ticket_id}", headers=other).status_code == 404
    assert client.get(f"/tickets/{ticket_id}").status_code == 401


def _other_customer(client, outbox) -> str:
    email = f"other.{uuid.uuid4().hex[:10]}@gmail.com"
    body = {"full_name": "Other Person", "email": email, "password": STRONG_PASSWORD}
    assert client.post("/auth/signup", json=body).status_code == 202
    code = re.search(r"\b(\d{6})\b", read_outbox(outbox, "verification")[-1]["text"])[1]
    assert client.post("/auth/verify-email", json={"email": email, "code": code}).status_code == 200
    return email


# ---------------------------------------------------------------------------
# Journey 2: many customers, one problem, one reply
# ---------------------------------------------------------------------------


@pytest.fixture
def outage(db_session, settings, people):  # noqa: F811
    incident, tickets = _wave(db_session, people(5))
    return incident, tickets


def _notes(client, customer) -> list[dict]:
    headers = login(client, "/auth/login", customer.email)
    return client.get("/me/notifications", headers=headers).json()["items"]


def test_incident_journey_from_detection_to_one_reply_for_everyone(
    client, outage, agent, admin, db_session
):
    incident, tickets = outage
    customers = [t.customer for t in tickets]
    boss = login(client, "/auth/agent/login", admin.email)
    staff = login(client, "/auth/agent/login", agent.email)
    base = f"/admin/incidents/{incident.incident_id}"

    # 1. Detected as SUSPECTED: nothing reaches customers yet, the group is locked.
    assert all(
        not [n for n in _notes(client, c) if n["kind"] == "incident_update"] for c in customers
    )
    group = client.get(f"/agent/incident-groups/{incident.incident_id}", headers=staff).json()
    assert group["status"] == "suspected" and group["can_send"] is False

    # 2. The admin approves the service update and confirms: every customer is told once.
    update = "Some debit card payments are failing at shops. Our team is fixing it now."
    put = client.put(f"{base}/response", json={"approved_response": update}, headers=boss)
    assert put.status_code == 200, put.text
    assert client.post(f"{base}/confirm", json={}, headers=boss).status_code == 200
    for customer in customers:
        updates = [n for n in _notes(client, customer) if n["kind"] == "incident_update"]
        assert [n["message"] for n in updates] == [update]

    # 3. The agent opens the group and sends ONE reply: every ticket is answered.
    group = client.get(f"/agent/incident-groups/{incident.incident_id}", headers=staff).json()
    assert group["can_send"] is True and len(group["tickets"]) == 5
    fixed = "The card payment problem is fixed. Failed payments were not charged. Sorry!"
    sent = client.post(
        f"/agent/incident-groups/{incident.incident_id}/reply",
        json={"reply": fixed, "ticket_ids": [t["ticket_id"] for t in group["tickets"]]},
        headers=staff,
    ).json()
    assert sent["sent"] == 5 and sent["customers"] == 5

    # 4. Each customer sees the reply on their own ticket, and a notification for it.
    for ticket, customer in zip(tickets, customers, strict=True):
        headers = login(client, "/auth/login", customer.email)
        mine = client.get(f"/tickets/{ticket.ticket_id}", headers=headers).json()
        assert mine["status_label"] == "Resolved" and mine["response"] == fixed
        assert any(n["kind"] == "ticket_reply" for n in _notes(client, customer))

    # 5. The admin resolves the incident: customers get one "fixed" notice, and the
    #    incident's history tells the whole story.
    assert client.post(f"{base}/resolve", json={}, headers=boss).status_code == 200
    resolved = [n for n in _notes(client, customers[0]) if n["title"] == "Service problem fixed"]
    assert len(resolved) == 1
    history = [
        e.action
        for e in db_session.query(AuditEvent)
        .filter_by(entity_id=incident.incident_id)
        .order_by(AuditEvent.created_at, AuditEvent.audit_id)
    ]
    for step in (
        AuditAction.INCIDENT_DETECTED,
        AuditAction.INCIDENT_RESPONSE_APPROVED,
        AuditAction.INCIDENT_CONFIRMED,
        AuditAction.INCIDENT_BULK_REPLY_SENT,
        AuditAction.INCIDENT_RESOLVED,
    ):
        assert step in history
    assert history.index(AuditAction.INCIDENT_BULK_REPLY_SENT) < history.index(
        AuditAction.INCIDENT_RESOLVED
    )
