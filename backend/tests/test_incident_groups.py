"""Incident Groups: an incident's tickets in one place, answered with one approved reply."""

import pytest

from app.db.enums import AuditAction, TicketStatus
from app.db.models import AuditEvent, IncidentTicket, Notification, Ticket
from tests.conftest import login, read_outbox
from tests.test_incidents import _report, _wave
from tests.test_incidents import people as people  # noqa: F401 (fixture)
from tests.test_incidents import settings as settings  # noqa: F401 (fixture)

REPLY = (
    "Some debit card payments failed at shops this morning because of a problem on our side. "
    "It is now fixed and no money was taken for failed payments. Sorry for the trouble."
)


@pytest.fixture
def group(db_session, settings, people):  # noqa: F811
    incident, tickets = _wave(db_session, people(5))
    return incident, tickets


@pytest.fixture
def agent_headers(client, agent):
    return login(client, "/auth/agent/login", agent.email)


@pytest.fixture
def admin_headers(client, admin):
    return login(client, "/auth/agent/login", admin.email)


def _url(incident, path=""):
    return f"/agent/incident-groups/{incident.incident_id}{path}"


def _confirm(client, incident, admin_headers):
    url = f"/admin/incidents/{incident.incident_id}/confirm"
    assert client.post(url, json={}, headers=admin_headers).status_code == 200


def _send(client, incident, headers, ticket_ids, reply=REPLY):
    return client.post(
        _url(incident, "/reply"), json={"reply": reply, "ticket_ids": ticket_ids}, headers=headers
    )


def _ids(tickets):
    return [t.ticket_id for t in tickets]


def _replies(db, tickets):
    """The group-reply notifications for these tickets (ignores any other data)."""
    return db.query(Notification).filter(
        Notification.kind == "ticket_reply", Notification.related_id.in_(_ids(tickets))
    )


# ---------- Seeing the group ----------


def test_agents_see_the_group_with_every_ticket(client, group, agent_headers, customer):
    incident, tickets = group
    rows = client.get("/agent/incident-groups", headers=agent_headers).json()
    row = next(r for r in rows if r["incident_id"] == incident.incident_id)
    assert row["customers"] == 5 and row["tickets"] == 5 and row["awaiting_reply"] == 5
    detail = client.get(_url(incident), headers=agent_headers).json()
    assert {t["ticket_id"] for t in detail["tickets"]} == set(_ids(tickets))
    assert detail["title"] and detail["common_complaints"] and detail["suggested_response"]
    assert detail["can_manage"] is False  # agents answer groups; supervisors confirm them

    customer_headers = login(client, "/auth/login", customer.email)
    assert client.get("/agent/incident-groups", headers=customer_headers).status_code == 403
    assert client.get("/agent/incident-groups").status_code == 401


def test_a_suspected_group_cannot_be_answered(client, group, agent_headers, db_session):
    incident, tickets = group
    detail = client.get(_url(incident), headers=agent_headers).json()
    assert detail["can_send"] is False and "confirm" in detail["blocked_reason"]
    response = _send(client, incident, agent_headers, _ids(tickets))
    assert response.status_code == 409
    assert all(db_session.get(Ticket, t).status != TicketStatus.APPROVED for t in _ids(tickets))


# ---------- One reply for everyone ----------


def test_one_approval_answers_every_ticket_in_the_group(
    client, group, agent_headers, admin_headers, db_session, email_outbox
):
    incident, tickets = group
    _confirm(client, incident, admin_headers)
    response = _send(client, incident, agent_headers, _ids(tickets))
    assert response.status_code == 200, response.text
    result = response.json()
    assert result["sent"] == 5 and result["customers"] == 5 and result["skipped"] == []
    assert result["group"]["bulk_reply"] == REPLY and result["group"]["can_send"] is False

    for ticket in tickets:
        db_session.refresh(ticket)
        assert ticket.status == TicketStatus.APPROVED and ticket.final_reply == REPLY
        assert ticket.reviewer_code == "AG-TEST" and ticket.resolved_at is not None
        approved = db_session.query(AuditEvent).filter_by(
            ticket_id=ticket.ticket_id, action=AuditAction.APPROVED
        )
        assert approved.one().details["incident_id"] == incident.incident_id
    links = db_session.query(IncidentTicket).filter_by(incident_id=incident.incident_id).all()
    assert all(link.replied_at and link.replied_by == "AG-TEST" for link in links)
    sent = db_session.query(AuditEvent).filter_by(
        entity_id=incident.incident_id, action=AuditAction.INCIDENT_BULK_REPLY_SENT
    )
    assert sent.one().details["tickets"] == 5
    replies = _replies(db_session, tickets).all()
    assert sorted(n.related_id for n in replies) == sorted(_ids(tickets))
    assert len(read_outbox(email_outbox, "ticket_approved")) == 5


def test_each_customer_reads_the_reply_on_their_own_ticket(
    client, group, agent_headers, admin_headers
):
    incident, tickets = group
    _confirm(client, incident, admin_headers)
    _send(client, incident, agent_headers, _ids(tickets))
    owner = tickets[0].customer
    headers = login(client, "/auth/login", owner.email)
    mine = client.get(f"/tickets/{tickets[0].ticket_id}", headers=headers).json()
    assert mine["status_label"] == "Resolved" and mine["response"] == REPLY
    other = client.get(f"/tickets/{tickets[1].ticket_id}", headers=headers)
    assert other.status_code == 404  # still only their own ticket


def test_sending_twice_never_duplicates_anything(
    client, group, agent_headers, admin_headers, db_session, email_outbox
):
    incident, tickets = group
    _confirm(client, incident, admin_headers)
    assert _send(client, incident, agent_headers, _ids(tickets)).status_code == 200
    again = _send(client, incident, admin_headers, _ids(tickets))
    assert again.status_code == 409
    assert _replies(db_session, tickets).count() == 5
    approvals = db_session.query(AuditEvent).filter(
        AuditEvent.ticket_id.in_(_ids(tickets)), AuditEvent.action == AuditAction.APPROVED
    )
    assert approvals.count() == 5
    assert len(read_outbox(email_outbox, "ticket_approved")) == 5


# ---------- Only the right tickets ----------


def test_tickets_outside_the_group_are_never_answered(
    client, group, agent_headers, admin_headers, db_session, customer
):
    incident, tickets = group
    outsider = _report(db_session, customer, "How do I change my registered address?")
    _confirm(client, incident, admin_headers)
    result = _send(client, incident, agent_headers, [*_ids(tickets), outsider.ticket_id]).json()
    assert result["sent"] == 5
    assert result["skipped"] == [
        {"ticket_id": outsider.ticket_id, "reason": "Not part of this incident"}
    ]
    db_session.refresh(outsider)
    assert outsider.status != TicketStatus.APPROVED and outsider.final_reply is None


def test_a_ticket_linked_after_the_page_loaded_waits_for_the_next_send(
    client,
    group,
    agent_headers,
    admin_headers,
    db_session,
    people,  # noqa: F811
):
    incident, tickets = group
    _confirm(client, incident, admin_headers)
    seen = _ids(tickets)
    late, _ = _wave(db_session, people(1, start=10))  # joins the open incident
    assert late.incident_id == incident.incident_id
    late_id = (
        db_session.query(IncidentTicket)
        .filter(IncidentTicket.incident_id == incident.incident_id)
        .filter(IncidentTicket.ticket_id.notin_(seen))
        .one()
        .ticket_id
    )
    assert _send(client, incident, agent_headers, seen).json()["sent"] == 5
    assert db_session.get(Ticket, late_id).status != TicketStatus.APPROVED  # not seen, not sent

    detail = client.get(_url(incident), headers=agent_headers).json()
    waiting = [t["ticket_id"] for t in detail["tickets"] if t["will_receive_reply"]]
    assert waiting == [late_id] and detail["can_send"] is True
    again = _send(client, incident, agent_headers, [t["ticket_id"] for t in detail["tickets"]])
    assert again.json()["sent"] == 1 and len(again.json()["skipped"]) == 5


def test_a_ticket_waiting_for_the_customer_is_skipped_with_the_reason(
    client, group, agent_headers, admin_headers, db_session
):
    incident, tickets = group
    tickets[0].status = TicketStatus.INFO_REQUESTED
    db_session.flush()
    _confirm(client, incident, admin_headers)
    result = _send(client, incident, agent_headers, _ids(tickets)).json()
    assert result["sent"] == 4
    assert result["skipped"][0]["ticket_id"] == tickets[0].ticket_id
    assert "Waiting for the customer" in result["skipped"][0]["reason"]


def test_individual_tickets_keep_their_own_workflow(
    client, group, agent_headers, admin_headers, db_session
):
    incident, tickets = group
    _confirm(client, incident, admin_headers)
    one = tickets[0]
    answer = "Thanks for letting us know. This was a short problem on our side and is fixed now."
    response = client.post(
        f"/agent/tickets/{one.ticket_id}/actions",
        json={"action": "approve", "final_reply": answer},
        headers=agent_headers,
    )
    assert response.status_code == 200, response.text
    result = _send(client, incident, agent_headers, _ids(tickets)).json()
    assert result["sent"] == 4
    db_session.refresh(one)
    assert one.final_reply == answer  # the individual answer is kept


# ---------- After the incident is resolved ----------


def test_a_resolved_incident_can_still_send_its_one_reply(
    client, group, agent_headers, admin_headers, db_session
):
    incident, tickets = group
    _confirm(client, incident, admin_headers)
    url = f"/admin/incidents/{incident.incident_id}/resolve"
    assert client.post(url, json={}, headers=admin_headers).status_code == 200
    rows = client.get("/agent/incident-groups", headers=agent_headers).json()
    assert incident.incident_id in [r["incident_id"] for r in rows]  # still waiting: listed
    assert _send(client, incident, agent_headers, _ids(tickets)).json()["sent"] == 5
    rows = client.get("/agent/incident-groups", headers=agent_headers).json()
    assert incident.incident_id not in [r["incident_id"] for r in rows]  # all answered
    everything = client.get("/agent/incident-groups?view=all", headers=agent_headers).json()
    assert incident.incident_id in [r["incident_id"] for r in everything]


def test_a_dismissed_incident_is_never_answered_as_a_group(
    client, group, agent_headers, admin_headers
):
    incident, tickets = group
    url = f"/admin/incidents/{incident.incident_id}/dismiss"
    assert client.post(url, json={}, headers=admin_headers).status_code == 200
    response = _send(client, incident, agent_headers, _ids(tickets))
    assert response.status_code == 409 and "dismissed" in response.json()["detail"]
