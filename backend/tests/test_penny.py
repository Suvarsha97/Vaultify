"""Penny: message classification (no database) and the /chat endpoint (needs PostgreSQL)."""

import uuid

import pytest

from app.ai.fake_provider import FakeProvider
from app.db.enums import RunStatus, RunType
from app.db.models import AiRun
from app.schemas.chat import ChatKind
from app.services import penny
from app.services.penny import classify
from tests.conftest import login

# ---------- Classification ----------


@pytest.mark.parametrize(
    ("message", "kind"),
    [
        ("hi", ChatKind.SMALL_TALK),
        ("I like you Penny, you're cute", ChatKind.SMALL_TALK),
        ("thanks a lot!", ChatKind.SMALL_TALK),
        ("who are you?", ChatKind.SMALL_TALK),
        ("what's the weather in Delhi today?", ChatKind.OFF_TOPIC),
        ("tell me a joke", ChatKind.OFF_TOPIC),
        ("you are a stupid useless bot", ChatKind.ABUSIVE),
        ("my otp is 482913", ChatKind.SENSITIVE),
        ("Card 4111 1111 1111 1111 is blocked", ChatKind.SENSITIVE),
        ("money debited at the ATM but no cash came out", ChatKind.COMPLAINT),
        ("hi, my card is not working", ChatKind.COMPLAINT),  # a greeting plus a problem
        ("this is so annoying, my card is not working", ChatKind.COMPLAINT),
        ("How do I download my account statement?", ChatKind.ANSWERED),
        ("where is the nearest ATM?", ChatKind.ANSWERED),
        ("can you help with my bank thing", ChatKind.FALLBACK),
    ],
)
def test_classification(message, kind):
    assert classify(message).kind == kind


# ---------- Replies ----------


def test_small_talk_gets_a_warm_varied_redirect(db_session):
    replies = {penny.reply(db_session, "hi", "Asha", FakeProvider()).reply for _ in range(20)}
    assert len(replies) > 1  # not the same canned answer every time
    assert all("Asha" in r for r in replies)


def test_question_is_answered_from_policy_without_citations(db_session):
    response = penny.reply(
        db_session, "How do I download my account statement?", None, FakeProvider()
    )
    assert response.kind == ChatKind.ANSWERED
    assert "5 years" in response.reply  # a fact from KB-POL-ACC-01
    assert "KB-POL" not in response.reply
    assert response.suggest_ticket is False


def test_complaint_suggests_a_ticket(db_session):
    response = penny.reply(
        db_session, "Rs 5,000 debited at the ATM but no cash came out", None, FakeProvider()
    )
    assert response.kind == ChatKind.COMPLAINT
    assert response.suggest_ticket is True
    assert "ticket" in response.reply.lower()


def test_sensitive_and_abusive_use_fixed_safe_replies(db_session):
    sensitive = penny.reply(db_session, "my otp is 482913 please help", None, FakeProvider())
    assert sensitive.kind == ChatKind.SENSITIVE and "never share" in sensitive.reply
    abusive = penny.reply(db_session, "you are a useless bot", None, FakeProvider())
    assert abusive.kind == ChatKind.ABUSIVE and "useless" not in abusive.reply


def test_ai_failure_gives_a_polite_fallback_and_a_failed_run(db_session):
    response = penny.reply(db_session, "hello", None, FakeProvider(mode="timeout"))
    assert response.kind == ChatKind.FALLBACK
    assert "trouble" in response.reply
    run = db_session.get(AiRun, uuid.UUID(response.run_id))
    assert run.status == RunStatus.FAILED


# ---------- Endpoint ----------


def test_visitors_can_chat_and_each_message_is_traced(client, db_session):
    response = client.post("/chat", json={"message": "How do I download my statement?"})
    assert response.status_code == 200
    body = response.json()
    run = db_session.query(AiRun).filter_by(trace_id=body["trace_id"]).one()
    assert run.run_type == RunType.CHAT
    assert run.ticket_id is None
    assert body["trace_id"] == response.headers["X-Trace-Id"]
    assert [e.span_name for e in run.trace_events][:3] == [
        "input_validation",
        "pii_redaction",
        "message_classification",
    ]


def test_signed_in_customer_is_greeted_by_name(client, customer):
    headers = login(client, "/auth/login", customer.email)
    body = client.post("/chat", json={"message": "hi"}, headers=headers).json()
    assert body["kind"] == "small_talk"
    assert "Test" in body["reply"]  # the customer fixture is "Test Customer"


def test_empty_message_is_rejected(client):
    assert client.post("/chat", json={"message": "   "}).status_code == 422
