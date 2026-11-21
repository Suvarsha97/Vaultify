import pytest
from pydantic import ValidationError

from app.schemas.ai import TicketAnalysis
from app.schemas.auth import SignUpRequest
from app.schemas.chat import ChatRequest
from app.schemas.ticket import AgentAction, TicketCreate

# ---------- Tickets ----------


def test_ticket_create_accepts_a_valid_ticket():
    ticket = TicketCreate(
        product="cards", subject="  Card not working ", description="My card fails at ATMs."
    )
    assert ticket.subject == "Card not working"  # whitespace trimmed


def test_ticket_create_rejects_unknown_product_and_long_description():
    with pytest.raises(ValidationError):
        TicketCreate(product="crypto", subject="Help", description="Something went wrong")
    with pytest.raises(ValidationError):
        TicketCreate(product="cards", subject="Help", description="x" * 501)


# ---------- Agent actions ----------


def test_approve_requires_final_reply():
    with pytest.raises(ValidationError):
        AgentAction(action="approve")
    assert AgentAction(action="approve", final_reply="Dear Shruti, ...").final_reply


def test_request_info_requires_a_message():
    with pytest.raises(ValidationError):
        AgentAction(action="request_info")


def test_reject_requires_a_reason():
    with pytest.raises(ValidationError):
        AgentAction(action="reject")


# ---------- LLM output ----------

VALID_ANALYSIS = {
    "intent": "atm_cash_not_dispensed",
    "alternative_intents": ["dispute_transaction"],
    "sentiment": "negative",
    "summary": "Customer reports Rs 10,000 debited at an ATM without cash.",
    "recommended_action": "Verify the ATM transaction and initiate a reversal.",
    "ai_suggested_priority": "P1",
}


def test_valid_llm_output_is_accepted():
    analysis = TicketAnalysis.model_validate(VALID_ANALYSIS)
    assert analysis.ai_suggested_priority == "P1"


@pytest.mark.parametrize(
    "change",
    [
        {"ai_suggested_priority": "URGENT"},  # not P1-P4
        {"sentiment": "furious"},  # not an allowed sentiment
        {"summary": ""},  # empty
        {"mark_ticket_resolved": True},  # extra field (e.g. from prompt injection)
    ],
)
def test_invalid_llm_output_is_rejected(change):
    with pytest.raises(ValidationError):
        TicketAnalysis.model_validate({**VALID_ANALYSIS, **change})


# ---------- Auth and chat ----------


def test_password_needs_letter_and_number():
    with pytest.raises(ValidationError):
        SignUpRequest(full_name="Shruti", email="s@example.com", password="onlyletters")
    SignUpRequest(full_name="Shruti", email="s@example.com", password="Vaultify@123")


def test_chat_message_cannot_be_empty():
    with pytest.raises(ValidationError):
        ChatRequest(message="   ")
