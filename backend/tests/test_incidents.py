"""Smart incident detection: fixed similarity rules, no duplicates, AI only for wording."""

import json
from datetime import datetime, timedelta, timezone

import numpy as np
import pytest

from app.ai.fake_provider import FakeProvider
from app.ai.provider import ProviderResponse
from app.core.config import get_settings
from app.core.security import hash_password
from app.db.enums import AuditAction, IncidentStatus, RunStatus, RunType, TicketStatus
from app.db.models import AiRun, AuditEvent, Customer, Incident, IncidentTicket, TicketEmbedding
from app.schemas.ticket import TicketCreate
from app.services import incident_engine
from app.services.ticket_pipeline import create_ticket
from tests.conftest import TEST_PASSWORD


class TopicEmbedder:
    """Vectors chosen by topic word, so similarity is exact: same topic = 0.99."""

    model_id = "test-embedder"

    def embed(self, texts):
        rows = []
        for text in texts:
            lowered = text.lower()
            base = np.zeros(8, dtype=np.float32)
            topic = 0 if "declined" in lowered else 1 if "upi" in lowered else 2
            base[topic] = 1.0
            base[7] = 0.1 * (len(text) % 3)  # small differences between tickets
            rows.append(base / np.linalg.norm(base))
        return np.stack(rows)


@pytest.fixture
def settings(monkeypatch):
    s = get_settings()
    monkeypatch.setattr(s, "incident_similarity", 0.95)
    monkeypatch.setattr(s, "incident_min_tickets", 5)
    monkeypatch.setattr(s, "incident_min_customers", 5)
    monkeypatch.setattr(s, "incident_window_minutes", 30)
    monkeypatch.setattr(s, "incidents_enabled", True)
    return s


@pytest.fixture
def people(db_session):
    def make(count, start=0):
        made = []
        for i in range(start, start + count):
            person = Customer(
                full_name=f"Incident Person {i}",
                email=f"incident.person{i}@gmail.com",
                password_hash=hash_password(TEST_PASSWORD),
                email_verified=True,
            )
            db_session.add(person)
            made.append(person)
        db_session.flush()
        return made

    return make


def _report(db, customer, text="My debit card is declined at every shop", product="cards"):
    ticket = create_ticket(
        db,
        customer,
        TicketCreate(product=product, subject="Card problem", description=text),
        FakeProvider(),
    )
    return ticket


def _process(db, ticket, provider=None):
    return incident_engine.process_ticket(
        db, ticket.ticket_id, TopicEmbedder(), provider or FakeProvider()
    )


def _wave(db, customers, text="My debit card is declined at every shop"):
    incident = None
    tickets = []
    for person in customers:
        ticket = _report(db, person, text)
        tickets.append(ticket)
        incident = _process(db, ticket) or incident
    return incident, tickets


# ---------- Detection rules ----------


def test_five_similar_tickets_from_five_customers_make_a_suspected_incident(
    db_session, settings, people
):
    incident, tickets = _wave(db_session, people(5))
    assert incident is not None and incident.status == IncidentStatus.SUSPECTED
    assert incident.ticket_count == 5 and incident.category == "cards"
    linked = db_session.query(IncidentTicket).filter_by(incident_id=incident.incident_id).all()
    assert {link.ticket_id for link in linked} == {t.ticket_id for t in tickets}
    assert incident.incident_id.startswith("INC-")
    detected = db_session.query(AuditEvent).filter_by(
        action=AuditAction.INCIDENT_DETECTED, entity_id=incident.incident_id
    )
    assert detected.count() == 1


def test_four_tickets_are_not_enough(db_session, settings, people):
    incident, _ = _wave(db_session, people(4))
    assert incident is None


def test_one_customer_reporting_five_times_is_not_an_incident(db_session, settings, people):
    [person] = people(1)
    incident, _ = _wave(db_session, [person] * 5)
    assert incident is None


def test_different_problems_do_not_group(db_session, settings, people):
    customers = people(5)
    for person, text in zip(
        customers,
        ["card declined at shop", "UPI failed", "loan rate?", "UPI failed again", "statement?"],
        strict=True,
    ):
        assert _process(db_session, _report(db_session, person, text)) is None


def test_tickets_outside_the_time_window_do_not_count(db_session, settings, people):
    _, old = _wave(db_session, people(4))
    for ticket in old:
        db_session.get(TicketEmbedding, ticket.ticket_id).created_at = datetime.now(
            timezone.utc
        ) - timedelta(minutes=45)
    db_session.flush()
    incident, _ = _wave(db_session, people(1, start=10))
    assert incident is None


def test_the_rules_are_configurable(db_session, settings, people, monkeypatch):
    monkeypatch.setattr(settings, "incident_min_tickets", 3)
    monkeypatch.setattr(settings, "incident_min_customers", 3)
    incident, _ = _wave(db_session, people(3))
    assert incident is not None and incident.ticket_count == 3


# ---------- Linking, no duplicates ----------


def test_a_new_matching_ticket_joins_the_open_incident(db_session, settings, people):
    first, _ = _wave(db_session, people(5))
    [late] = people(1, start=20)
    joined = _process(db_session, _report(db_session, late))
    assert joined.incident_id == first.incident_id and joined.ticket_count == 6
    same_model = db_session.query(Incident).filter_by(embedding_model="test-embedder")
    assert same_model.count() == 1  # joined the open incident: no second one
    linked = db_session.query(AuditEvent).filter_by(
        action=AuditAction.INCIDENT_LINKED, entity_id=first.incident_id
    )
    assert linked.count() == 1


def test_processing_a_ticket_twice_links_it_once(db_session, settings, people):
    incident, tickets = _wave(db_session, people(5))
    again = _process(db_session, tickets[-1])
    assert again is None and incident.ticket_count == 5


def test_a_dismissed_incident_takes_no_new_tickets(db_session, settings, people):
    incident, _ = _wave(db_session, people(5))
    incident.status = IncidentStatus.DISMISSED
    db_session.flush()
    [late] = people(1, start=30)
    assert _process(db_session, _report(db_session, late)) is None  # 1 new ticket: not enough


def test_linking_never_changes_the_customers_ticket(db_session, settings, people):
    customers = people(5)
    tickets = [_report(db_session, p) for p in customers]
    before = {t.ticket_id: t.status for t in tickets}
    for ticket in tickets:
        _process(db_session, ticket)
    assert {t.ticket_id: t.status for t in tickets} == before
    assert all(status != TicketStatus.CLOSED for status in before.values())


# ---------- The AI only words it ----------


def test_the_ai_summary_is_recorded_as_an_incident_run(db_session, settings, people):
    incident, _ = _wave(db_session, people(5))
    run = db_session.get(AiRun, incident.ai_run_id)
    assert run.run_type == RunType.INCIDENT and run.status == RunStatus.SUCCESS
    assert incident.suggested_response and incident.approved_response is None


def test_if_the_ai_fails_a_plain_summary_is_used(db_session, settings, people):
    customers = people(5)
    incident = None
    for person in customers:
        ticket = _report(db_session, person)
        incident = _process(db_session, ticket, FakeProvider(mode="timeout")) or incident
    assert incident is not None and "similar cards problem" in incident.title
    assert db_session.get(AiRun, incident.ai_run_id).status == RunStatus.FAILED


def test_only_redacted_text_reaches_the_ai(db_session, settings, people):
    seen = []

    class Recorder(FakeProvider):
        def summarize_incident(self, texts):
            seen.extend(texts)
            return ProviderResponse(
                json.dumps(
                    {
                        "title": "Debit cards declined",
                        "description": "Customers report declined debit card payments.",
                        "common_complaints": "declined at shops",
                        "suggested_response": "We are aware of the problem and are working on it.",
                    }
                ),
                10,
                10,
            )

    customers = people(5)
    for person in customers:
        ticket = _report(
            db_session, person, "My debit card 4111 1111 1111 1111 is declined at every shop"
        )
        incident_engine.process_ticket(db_session, ticket.ticket_id, TopicEmbedder(), Recorder())
    assert seen and all("4111 1111" not in text for text in seen)


def test_a_failure_in_the_background_check_never_raises():
    incident_engine.process_ticket_safely("VLT-0000-0000")  # unknown ticket: no error


def test_the_local_embedder_scores_identical_text_as_identical():
    vectors = incident_engine.LocalEmbedder().embed(["card declined", "card declined", "loan"])
    assert vectors[0] @ vectors[1] > 0.99 and vectors[0] @ vectors[2] < 0.5
