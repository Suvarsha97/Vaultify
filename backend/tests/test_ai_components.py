"""Fake provider, retrieval and grounding checks. No database needed."""

import json

import pytest

from app.ai.fake_provider import FakeProvider, guess_intent
from app.ai.grounding import check_grounding
from app.ai.provider import CUSTOMER_PLACEHOLDER, AIError, DraftRequest, PolicyPassage
from app.ai.retrieval import get_retriever
from app.db.enums import ErrorCategory
from app.schemas.ai import TicketAnalysis

# ---------- Fake provider ----------


@pytest.mark.parametrize(
    ("text", "intent"),
    [
        ("Rs 10,000 was debited at an ATM but no cash came out", "atm_cash_not_dispensed"),
        ("I lost my wallet with my debit card inside", "lost_or_stolen_card"),
        ("I sent 15k to the wrong account by mistake", "wrong_account_transfer"),
        ("My UPI payment of Rs 2,500 failed", "transfer_failed"),
        ("I went shopping and my card is not working", "card_not_working"),  # not 'pin'
        ("hi penny how are you", "other"),
    ],
)
def test_fake_intent_rules(text, intent):
    assert guess_intent(text) == intent


def test_fake_analysis_is_valid_json_for_the_schema():
    response = FakeProvider().analyze_ticket("ATM", "No cash came out of the ATM", "payments")
    analysis = TicketAnalysis.model_validate_json(response.content)
    assert analysis.intent == "atm_cash_not_dispensed"
    assert response.tokens_in and response.tokens_out


@pytest.mark.parametrize(
    ("mode", "category"),
    [("timeout", ErrorCategory.TIMEOUT), ("quota", ErrorCategory.QUOTA)],
)
def test_fake_failure_modes_raise(mode, category):
    with pytest.raises(AIError) as raised:
        FakeProvider(mode=mode).analyze_ticket("x", "y", "cards")
    assert raised.value.category == category


def test_fake_invalid_output_fails_validation():
    response = FakeProvider(mode="invalid_output").analyze_ticket("x", "y", "cards")
    with pytest.raises(ValueError):
        TicketAnalysis.model_validate(json.loads(response.content))


def test_fake_draft_uses_the_placeholder_and_cites_the_page():
    passage = PolicyPassage("KB-POL-ATM-01", "ATM", "Policy\n- Reversed within 5 days.")
    request = DraftRequest("no cash", "atm_cash_not_dispensed", "summary", [passage])
    draft = FakeProvider().draft_reply(request).content
    assert draft.startswith(f"Dear {CUSTOMER_PLACEHOLDER}")
    assert "[KB-POL-ATM-01]" in draft


# ---------- Retrieval ----------


def test_retriever_finds_the_page_for_the_intent():
    results = get_retriever().search_policy("ATM debited but no cash", "atm_cash_not_dispensed")
    assert results[0].doc_id == "KB-POL-ATM-01"
    assert results[0].score >= 0.75


def test_retriever_scores_unrelated_text_low():
    results = get_retriever().search_policy("what is the weather in Delhi", None)
    assert all(result.score < 0.6 for result in results)


# ---------- Grounding ----------

PASSAGES = {"KB-POL-ATM-01": "Failed debits are reversed within 5 working days. Rs 100 a day."}


def test_grounded_draft_passes():
    draft = "Your money is reversed within 5 working days [KB-POL-ATM-01]."
    assert check_grounding(draft, PASSAGES).passed


def test_draft_without_citation_fails():
    result = check_grounding("Your money is reversed within 5 working days.", PASSAGES)
    assert not result.passed


def test_draft_citing_an_unretrieved_page_fails():
    result = check_grounding("Blocked [KB-POL-CARD-01].", PASSAGES)
    assert not result.passed


def test_invented_number_fails():
    result = check_grounding("Reversed within 2 working days [KB-POL-ATM-01].", PASSAGES)
    assert not result.passed
    assert "2" in result.reasons[0]
