"""Customer ticket endpoints. Needs PostgreSQL; everything is rolled back afterwards."""

import pytest

from app.core.config import get_settings
from app.core.security import hash_password
from app.db.enums import AuditAction, TicketStatus
from app.db.models import AiRun, Customer, Ticket
from app.services.storage import upload_root
from tests.conftest import TEST_PASSWORD, login

PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64
PDF = b"%PDF-1.7\n" + b"0" * 64
NEW_TICKET = {
    "product": "payments",
    "subject": "ATM cash not dispensed",
    "description": "Rs 10,000 was debited at an ATM but no cash came out.",
}


@pytest.fixture
def uploads_in_tmp(tmp_path):
    """Save uploaded files in a temporary folder instead of data/uploads."""
    settings = get_settings()
    original = settings.upload_dir
    settings.upload_dir = str(tmp_path)
    yield tmp_path
    settings.upload_dir = original


@pytest.fixture
def customer_headers(client, customer):
    return login(client, "/auth/login", customer.email)


def _raise_ticket(client, headers) -> str:
    response = client.post("/tickets", json=NEW_TICKET, headers=headers)
    assert response.status_code == 201, response.text
    return response.json()["ticket_id"]


def _ask_for_info(db_session, ticket_id: str) -> None:
    ticket = db_session.get(Ticket, ticket_id)
    ticket.status = TicketStatus.INFO_REQUESTED
    ticket.info_request_message = "Please share the ATM receipt."
    db_session.flush()


# ---------- Raising a ticket ----------


def test_raise_ticket_returns_only_customer_facing_fields(client, customer_headers, db_session):
    response = client.post("/tickets", json=NEW_TICKET, headers=customer_headers)
    assert response.status_code == 201
    body = response.json()
    assert set(body) == {"ticket_id", "status_label", "created_at"}
    assert body["status_label"] == "In Progress"

    # The AI run carries the same trace ID as the HTTP request.
    run = db_session.query(AiRun).filter_by(ticket_id=body["ticket_id"]).one()
    assert run.trace_id == response.headers["X-Trace-Id"]


def test_invalid_ticket_is_rejected(client, customer_headers):
    bad = {**NEW_TICKET, "description": "short"}
    assert client.post("/tickets", json=bad, headers=customer_headers).status_code == 422


def test_only_signed_in_customers_can_raise_tickets(client, agent):
    assert client.post("/tickets", json=NEW_TICKET).status_code == 401
    agent_headers = login(client, "/auth/agent/login", agent.email)
    assert client.post("/tickets", json=NEW_TICKET, headers=agent_headers).status_code == 403


# ---------- My Tickets and detail ----------


def test_my_tickets_shows_only_my_own(client, customer_headers, db_session):
    mine = _raise_ticket(client, customer_headers)

    other = Customer(
        full_name="Other Person",
        email="other.person@gmail.com",
        password_hash=hash_password(TEST_PASSWORD),
        email_verified=True,
    )
    db_session.add(other)
    db_session.flush()
    other_headers = login(client, "/auth/login", other.email)
    theirs = _raise_ticket(client, other_headers)

    ids = [t["ticket_id"] for t in client.get("/tickets/mine", headers=customer_headers).json()]
    assert mine in ids and theirs not in ids
    # Someone else's ticket looks exactly like a ticket that does not exist.
    assert client.get(f"/tickets/{theirs}", headers=customer_headers).status_code == 404


def test_detail_hides_ai_internals_and_shows_reply_only_when_resolved(
    client, customer_headers, db_session
):
    ticket_id = _raise_ticket(client, customer_headers)
    detail = client.get(f"/tickets/{ticket_id}", headers=customer_headers).json()
    for hidden in ("priority", "draft_reply", "intent", "summary", "confidence_level"):
        assert hidden not in detail
    assert detail["response"] is None

    ticket = db_session.get(Ticket, ticket_id)
    ticket.status = TicketStatus.APPROVED
    ticket.final_reply = "Dear Test, your reversal has been initiated."
    db_session.flush()
    detail = client.get(f"/tickets/{ticket_id}", headers=customer_headers).json()
    assert detail["status_label"] == "Resolved"
    assert detail["response"].startswith("Dear Test")


# ---------- Provide additional information ----------


def test_action_required_and_provide_info_with_files(
    client, customer_headers, db_session, uploads_in_tmp
):
    ticket_id = _raise_ticket(client, customer_headers)
    _ask_for_info(db_session, ticket_id)

    detail = client.get(f"/tickets/{ticket_id}", headers=customer_headers).json()
    assert detail["status_label"] == "Action Required"
    assert detail["action_required"] is True
    assert detail["agent_message"] == "Please share the ATM receipt."

    response = client.post(
        f"/tickets/{ticket_id}/info",
        data={"note": "Attached is the ATM receipt. My OTP was 482913."},
        files=[
            ("files", ("ATM_receipt.pdf", PDF, "application/pdf")),
            ("files", ("photo.png", PNG, "image/png")),
        ],
        headers=customer_headers,
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["status_label"] == "In Progress"
    assert [a["file_name"] for a in body["attachments"]] == ["ATM_receipt.pdf", "photo.png"]
    assert "482913" not in body["customer_note"]  # the note is redacted too
    assert len(list(uploads_in_tmp.rglob("*.*"))) == 2  # files saved under random names

    ticket = db_session.get(Ticket, ticket_id)
    assert ticket.status == TicketStatus.INFO_RECEIVED
    assert len(ticket.ai_runs) == 2  # the AI re-analysed with the new information
    actions = [e.action for e in ticket.audit_events]
    assert actions.count(AuditAction.ATTACHMENT_UPLOADED) == 2
    assert AuditAction.INFO_RECEIVED in actions


def test_provide_info_only_when_requested(client, customer_headers):
    ticket_id = _raise_ticket(client, customer_headers)
    response = client.post(
        f"/tickets/{ticket_id}/info", data={"note": "Here is more detail"}, headers=customer_headers
    )
    assert response.status_code == 409


def test_fake_file_type_is_rejected_and_nothing_is_saved(
    client, customer_headers, db_session, uploads_in_tmp
):
    ticket_id = _raise_ticket(client, customer_headers)
    _ask_for_info(db_session, ticket_id)
    response = client.post(
        f"/tickets/{ticket_id}/info",
        data={"note": "Here is the receipt"},
        files=[("files", ("receipt.png", b"MZ this is really a program", "image/png"))],
        headers=customer_headers,
    )
    assert response.status_code == 415
    assert list(uploads_in_tmp.rglob("*.*")) == []
    assert db_session.get(Ticket, ticket_id).status == TicketStatus.INFO_REQUESTED


def test_too_large_file_is_rejected(client, customer_headers, db_session, uploads_in_tmp):
    ticket_id = _raise_ticket(client, customer_headers)
    _ask_for_info(db_session, ticket_id)
    settings = get_settings()
    original, settings.max_upload_mb = settings.max_upload_mb, 0
    try:
        response = client.post(
            f"/tickets/{ticket_id}/info",
            data={"note": "Here is the receipt"},
            files=[("files", ("receipt.pdf", PDF, "application/pdf"))],
            headers=customer_headers,
        )
    finally:
        settings.max_upload_mb = original
    assert response.status_code == 413


def test_attachment_download_owner_and_agent_only(
    client, customer_headers, agent, db_session, uploads_in_tmp
):
    ticket_id = _raise_ticket(client, customer_headers)
    _ask_for_info(db_session, ticket_id)
    body = client.post(
        f"/tickets/{ticket_id}/info",
        data={"note": "Receipt attached"},
        files=[("files", ("receipt.pdf", PDF, "application/pdf"))],
        headers=customer_headers,
    ).json()
    url = f"/tickets/{ticket_id}/attachments/{body['attachments'][0]['attachment_id']}"

    own = client.get(url, headers=customer_headers)
    assert own.status_code == 200 and own.content == PDF

    agent_headers = login(client, "/auth/agent/login", agent.email)
    assert client.get(url, headers=agent_headers).status_code == 200
    assert upload_root() == uploads_in_tmp


def test_customer_reply_hides_internal_policy_citations(client, customer_headers, db_session):
    ticket_id = _raise_ticket(client, customer_headers)
    ticket = db_session.get(Ticket, ticket_id)
    ticket.status = TicketStatus.APPROVED
    ticket.final_reply = "Reversed within 5 working days [KB-POL-ATM-01]. Regards."
    db_session.flush()
    detail = client.get(f"/tickets/{ticket_id}", headers=customer_headers).json()
    assert detail["response"] == "Reversed within 5 working days. Regards."
