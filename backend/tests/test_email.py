"""Email verification and notification emails. Emails go to a temporary outbox in tests."""

import re
import uuid
from datetime import datetime, timedelta, timezone

from app.ai.fake_provider import FakeProvider
from app.db.models import Customer, Ticket
from app.schemas.ticket import TicketCreate
from app.services import email as email_service
from app.services.ticket_pipeline import create_ticket
from tests.conftest import login, read_outbox

# A fresh address every run, so a real account with the same email can never clash.
NEW = {
    "full_name": "Meera Iyer",
    "email": f"meera.{uuid.uuid4().hex[:10]}@gmail.com",
    "password": "Blue#River42",
}


def _code(outbox) -> str:
    return re.search(r"\b(\d{6})\b", read_outbox(outbox, "verification")[-1]["text"])[1]


# ---------- Verification ----------


def test_full_signup_flow_sends_code_then_welcome(client, email_outbox):
    assert client.post("/auth/signup", json=NEW).status_code == 202
    mails = read_outbox(email_outbox, "verification")
    assert mails[0]["to"] == NEW["email"]
    assert "verification code" in mails[0]["subject"]

    response = client.post(
        "/auth/verify-email", json={"email": NEW["email"], "code": _code(email_outbox)}
    )
    assert response.status_code == 200
    welcome = read_outbox(email_outbox, "welcome")
    assert len(welcome) == 1 and "account is ready" in welcome[0]["subject"]


def test_wrong_code_is_refused_and_counted(client, email_outbox, db_session):
    client.post("/auth/signup", json=NEW)
    wrong = "000000" if _code(email_outbox) != "000000" else "111111"
    response = client.post("/auth/verify-email", json={"email": NEW["email"], "code": wrong})
    assert response.status_code == 400 and "not correct" in response.text
    customer = db_session.query(Customer).filter_by(email=NEW["email"]).one()
    assert customer.verification_attempts == 1 and customer.email_verified is False


def test_expired_code_is_refused(client, email_outbox, db_session):
    client.post("/auth/signup", json=NEW)
    customer = db_session.query(Customer).filter_by(email=NEW["email"]).one()
    customer.verification_expires_at = datetime.now(timezone.utc) - timedelta(minutes=1)
    db_session.flush()
    response = client.post(
        "/auth/verify-email", json={"email": NEW["email"], "code": _code(email_outbox)}
    )
    assert response.status_code == 400 and "expired" in response.text


def test_resend_is_limited_to_once_a_minute(client, email_outbox):
    client.post("/auth/signup", json=NEW)
    response = client.post("/auth/resend-code", json={"email": NEW["email"]})
    assert response.status_code == 429


def test_unverified_signup_can_start_again_but_verified_cannot(client, email_outbox, customer):
    assert client.post("/auth/signup", json=NEW).status_code == 202
    assert client.post("/auth/signup", json=NEW).status_code == 202  # never verified: retry
    taken = {**NEW, "email": customer.email}
    assert client.post("/auth/signup", json=taken).status_code == 409


def test_the_code_is_never_stored(client, email_outbox, db_session):
    client.post("/auth/signup", json=NEW)
    customer = db_session.query(Customer).filter_by(email=NEW["email"]).one()
    assert _code(email_outbox) not in (customer.verification_code_hash or "")


# ---------- Ticket notifications ----------


def test_new_ticket_emails_the_customer_and_the_team(client, customer, agent, email_outbox):
    headers = login(client, "/auth/login", customer.email)
    body = {
        "product": "payments",
        "subject": "ATM cash not dispensed",
        "description": "Rs 10,000 debited but no cash. My OTP was 482913.",
    }
    ticket_id = client.post("/tickets", json=body, headers=headers).json()["ticket_id"]

    to_customer = read_outbox(email_outbox, "ticket_received")
    assert to_customer[0]["to"] == customer.email and ticket_id in to_customer[0]["subject"]
    staff = read_outbox(email_outbox, "staff_new")
    assert agent.email in {m["to"] for m in staff}
    for mail in to_customer + staff:
        assert "482913" not in mail["text"]  # no sensitive details in emails


def test_agent_actions_email_the_customer(client, agent, customer, db_session, email_outbox):
    def new_ticket():
        return create_ticket(
            db_session,
            customer,
            TicketCreate(product="payments", subject="ATM", description="No cash came out today."),
            FakeProvider(),
        )

    headers = login(client, "/auth/agent/login", agent.email)
    first, second = new_ticket(), new_ticket()

    client.post(
        f"/agent/tickets/{first.ticket_id}/actions",
        json={"action": "request_info", "info_request_message": "Receipt please"},
        headers=headers,
    )
    asked = read_outbox(email_outbox, "ticket_info_requested")
    assert asked[0]["to"] == customer.email and first.ticket_id in asked[0]["subject"]

    client.post(
        f"/agent/tickets/{second.ticket_id}/actions",
        json={"action": "reject", "reason": "Too generic"},
        headers=headers,
    )
    rejected = read_outbox(email_outbox, "ticket_rejected")
    assert rejected[0]["to"] == customer.email and "Update on your ticket" in rejected[0]["subject"]
    assert db_session.get(Ticket, second.ticket_id).status.value == "rejected"


# ---------- Safety ----------


def test_demo_accounts_never_get_real_email(monkeypatch, email_outbox):
    settings = email_service.get_settings()
    monkeypatch.setattr(settings, "email_mode", "smtp")
    monkeypatch.setattr(email_service.smtplib, "SMTP", None)  # any real send would crash
    email_service.send_email(
        email_service.Email("priya.menon.demo@gmail.com", "Hi", "text", "<p>html</p>", "test")
    )
    assert len(read_outbox(email_outbox)) == 1


def test_a_failed_send_does_not_break_the_app(monkeypatch):
    def broken(message):
        raise email_service.EmailError("SMTPAuthenticationError")

    monkeypatch.setattr(email_service, "send_email", broken)
    email_service.send_quietly(
        [email_service.Email("x@gmail.com", "Hi", "text", "<p>html</p>", "test")]
    )  # no exception


def test_emails_have_a_reply_to_the_support_inbox(monkeypatch):
    from app.core.config import get_settings
    from app.services.email import Email, _build

    monkeypatch.setattr(get_settings(), "smtp_username", "vaultify.support.agent@gmail.com")
    mail = _build(Email(to="a@gmail.com", kind="t", subject="s", text="t", html="<p>t</p>"))
    assert mail["Reply-To"] == "vaultify.support.agent@gmail.com"
    assert "Vaultify Support" in mail["From"]


def test_emails_without_links_when_switched_off(monkeypatch):
    """EMAIL_LINKS=false: no URL and no button anywhere in the email (Gmail spam filters)."""
    from app.core.config import get_settings
    from app.services import notifications

    monkeypatch.setattr(get_settings(), "email_links", False)
    mail = notifications.welcome_email("someone@gmail.com", "Riya Sharma")
    assert "http" not in mail.text and "http" not in mail.html
    assert "the Vaultify website" in mail.text
