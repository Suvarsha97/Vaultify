"""Incident management: people decide, customers only see approved text, Penny is careful."""

import pytest

from app.ai.fake_provider import FakeProvider
from app.core.security import hash_password
from app.db.enums import AgentRole, AuditAction, IncidentStatus
from app.db.models import Agent, AuditEvent, IncidentTicket, Notification, Ticket
from app.services import incident_engine, penny
from tests.conftest import TEST_PASSWORD, login
from tests.test_incidents import TopicEmbedder, _report, _wave
from tests.test_incidents import people as people  # noqa: F401 (fixture)
from tests.test_incidents import settings as settings  # noqa: F401 (fixture)

APPROVED = "Some debit card payments are failing at shops. Our team is fixing it; please use UPI."


@pytest.fixture
def incident(db_session, settings, people):  # noqa: F811
    found, _ = _wave(db_session, people(5))
    return found


@pytest.fixture
def admin_headers(client, admin):
    return login(client, "/auth/agent/login", admin.email)


@pytest.fixture
def lead_headers(client, db_session):
    lead = Agent(
        agent_code="AG-LEAD2",
        display_name="Lead Two",
        email="lead.two@gmail.com",
        password_hash=hash_password(TEST_PASSWORD),
        role=AgentRole.LEAD,
    )
    db_session.add(lead)
    db_session.flush()
    return login(client, "/auth/agent/login", lead.email)


def _url(incident, action=""):
    return f"/admin/incidents/{incident.incident_id}{action}"


def _updates(db, incident):
    return (
        db.query(Notification)
        .filter_by(kind="incident_update", related_id=incident.incident_id)
        .all()
    )


# ---------- Who may do what ----------


def test_only_leads_and_admins_manage_incidents(
    client, incident, admin_headers, lead_headers, agent, customer
):
    agent_headers = login(client, "/auth/agent/login", agent.email)
    customer_headers = login(client, "/auth/login", customer.email)
    for headers in (agent_headers, customer_headers):
        assert client.get("/admin/incidents", headers=headers).status_code == 403
        assert client.post(_url(incident, "/confirm"), json={}, headers=headers).status_code == 403
    rows = client.get("/admin/incidents?status=suspected", headers=lead_headers).json()
    assert incident.incident_id in [r["incident_id"] for r in rows]
    detail = client.get(_url(incident), headers=admin_headers).json()
    assert len(detail["tickets"]) == 5 and detail["suggested_response"]
    assert detail["approved_response"] is None and detail["history"]


# ---------- Status rules ----------


def test_confirm_then_resolve_and_wrong_moves_are_refused(client, incident, admin_headers):
    assert (
        client.post(_url(incident, "/resolve"), json={}, headers=admin_headers).status_code == 409
    )
    confirmed = client.post(
        _url(incident, "/confirm"),
        json={"note": "Checked with the card team"},
        headers=admin_headers,
    )
    assert confirmed.json()["status"] == "confirmed" and confirmed.json()["confirmed_by"]
    assert (
        client.post(_url(incident, "/dismiss"), json={}, headers=admin_headers).status_code == 409
    )
    resolved = client.post(_url(incident, "/resolve"), json={}, headers=admin_headers)
    assert resolved.json()["status"] == "resolved"
    actions = [h["action"] for h in resolved.json()["history"]]
    assert "INCIDENT_CONFIRMED" in actions and "INCIDENT_RESOLVED" in actions


def test_a_dismissed_incident_stays_dismissed(client, incident, admin_headers):
    client.post(_url(incident, "/dismiss"), json={"note": "Coincidence"}, headers=admin_headers)
    again = client.post(_url(incident, "/confirm"), json={}, headers=admin_headers)
    assert again.status_code == 409


def test_resolving_never_closes_the_customers_tickets(client, incident, admin_headers, db_session):
    detail = client.get(_url(incident), headers=admin_headers).json()
    tickets = [t["ticket_id"] for t in detail["tickets"]]
    before = {tid: db_session.get(Ticket, tid).status for tid in tickets}
    client.post(_url(incident, "/confirm"), json={}, headers=admin_headers)
    client.post(_url(incident, "/resolve"), json={}, headers=admin_headers)
    assert {tid: db_session.get(Ticket, tid).status for tid in tickets} == before


# ---------- The customer-facing update ----------


def test_customers_are_told_only_after_confirmation_and_approval(
    client, incident, admin_headers, db_session
):
    put = client.put(
        _url(incident, "/response"), json={"approved_response": APPROVED}, headers=admin_headers
    )
    assert put.json()["approved_response"] == APPROVED
    assert _updates(db_session, incident) == []  # still only suspected: nobody is told
    client.post(_url(incident, "/confirm"), json={}, headers=admin_headers)
    notes = _updates(db_session, incident)
    assert len(notes) == 5 and all(n.message == APPROVED for n in notes)
    client.put(
        _url(incident, "/response"), json={"approved_response": APPROVED}, headers=admin_headers
    )
    assert len(_updates(db_session, incident)) == 5  # the same text is never sent twice
    client.post(_url(incident, "/resolve"), json={}, headers=admin_headers)
    assert len(_updates(db_session, incident)) == 10  # plus one "fixed" message each


def test_the_update_must_be_meaningful(client, incident, admin_headers):
    short = client.put(
        _url(incident, "/response"), json={"approved_response": "ok"}, headers=admin_headers
    )
    assert short.status_code == 422


# ---------- Linking by hand ----------


def test_tickets_can_be_linked_and_unlinked_by_hand(
    client,
    incident,
    admin_headers,
    db_session,
    people,  # noqa: F811
):
    [extra] = people(1, start=50)
    ticket = _report(db_session, extra, "A completely different question about loans")
    linked = client.post(
        _url(incident, "/tickets"), json={"ticket_id": ticket.ticket_id}, headers=admin_headers
    )
    assert linked.json()["ticket_count"] == 6
    again = client.post(
        _url(incident, "/tickets"), json={"ticket_id": ticket.ticket_id}, headers=admin_headers
    )
    assert again.status_code == 409
    removed = client.delete(_url(incident, f"/tickets/{ticket.ticket_id}"), headers=admin_headers)
    assert removed.json()["ticket_count"] == 5


# ---------- Agents see the badge ----------


def test_agents_see_which_tickets_belong_to_an_incident(client, incident, agent, db_session):
    headers = login(client, "/auth/agent/login", agent.email)
    link = (
        db_session.query(IncidentTicket.ticket_id)
        .filter_by(incident_id=incident.incident_id)
        .first()[0]
    )
    detail = client.get(f"/agent/tickets/{link}", headers=headers).json()
    assert detail["incident"]["incident_id"] == incident.incident_id
    assert detail["incident"]["status"] == "suspected"
    queue = client.get("/agent/tickets?page_size=100", headers=headers).json()["items"]
    assert any(row["incident_id"] == incident.incident_id for row in queue)


# ---------- Same product only ----------


def test_similar_tickets_about_different_products_do_not_group(db_session, settings, people):  # noqa: F811
    customers = people(5, start=60)
    products = ["cards", "payments", "accounts", "loans", "cards"]
    found = None
    for person, product in zip(customers, products, strict=True):
        ticket = _report(db_session, person, product=product)
        found = (
            incident_engine.process_ticket(
                db_session, ticket.ticket_id, TopicEmbedder(), FakeProvider()
            )
            or found
        )
    assert found is None


# ---------- Penny: confirmed and approved only ----------


@pytest.fixture
def penny_embedder(monkeypatch):
    monkeypatch.setattr(incident_engine, "get_embedder", lambda: TopicEmbedder())


def _ask(db, message, customer_id=None):
    return penny.reply(db, message, None, FakeProvider(), customer_id=customer_id)


def test_penny_never_mentions_a_suspected_incident(db_session, incident, penny_embedder):
    incident.approved_response = APPROVED  # approved, but not confirmed
    db_session.flush()
    reply = _ask(db_session, "Why is my debit card declined at every shop?")
    assert reply.service_update is None


def test_penny_needs_an_approved_update(db_session, incident, penny_embedder):
    incident.status = IncidentStatus.CONFIRMED  # confirmed, but nothing approved yet
    db_session.flush()
    assert _ask(db_session, "My debit card is declined at every shop").service_update is None


def test_penny_shares_the_approved_update_for_matching_questions(
    db_session, incident, penny_embedder
):
    incident.status, incident.approved_response = IncidentStatus.CONFIRMED, APPROVED
    db_session.flush()
    reply = _ask(db_session, "Why is my debit card declined at every shop?")
    assert reply.service_update.incident_id == incident.incident_id
    assert reply.service_update.message == APPROVED
    unrelated = _ask(db_session, "What is the interest rate for a home loan?")
    assert unrelated.service_update is None


def test_affected_customers_get_the_update_whatever_they_ask(db_session, incident, penny_embedder):
    incident.status, incident.approved_response = IncidentStatus.CONFIRMED, APPROVED
    db_session.flush()
    ticket_id = (
        db_session.query(IncidentTicket.ticket_id)
        .filter_by(incident_id=incident.incident_id)
        .first()[0]
    )
    customer_id = db_session.get(Ticket, ticket_id).customer_id
    reply = _ask(db_session, "How do I download my statement?", customer_id=customer_id)
    assert reply.service_update and reply.service_update.message == APPROVED


def test_audit_records_who_approved(client, incident, admin_headers, db_session):
    client.put(
        _url(incident, "/response"), json={"approved_response": APPROVED}, headers=admin_headers
    )
    entry = (
        db_session.query(AuditEvent)
        .filter_by(action=AuditAction.INCIDENT_RESPONSE_APPROVED, entity_id=incident.incident_id)
        .one()
    )
    assert entry.actor_code and entry.details["edited"] is True
