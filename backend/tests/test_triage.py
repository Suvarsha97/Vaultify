import pytest

from app.db.enums import ConfidenceLevel, Priority
from app.services.triage import (
    INTENT_RULES,
    assess_confidence,
    decide_priority,
)

# ---------- Hybrid priority ----------


@pytest.mark.parametrize(
    ("intent", "expected"),
    [
        ("unauthorized_transaction", Priority.P1),
        ("atm_cash_not_dispensed", Priority.P1),
        ("lost_or_stolen_card", Priority.P1),
        ("wrong_account_transfer", Priority.P1),
        ("loan_payment_difficulty", Priority.P2),
        ("card_swallowed", Priority.P2),
        ("cancel_product", Priority.P2),
        ("card_not_working", Priority.P3),
        ("fee_enquiry", Priority.P3),
        ("find_atm_branch", Priority.P4),
        ("contact_request", Priority.P4),
    ],
)
def test_rules_decide_priority(intent, expected):
    assert decide_priority(intent, None).priority == expected


def test_rules_override_the_ai_and_record_why():
    decision = decide_priority("card_not_working", Priority.P1)
    assert decision.priority == Priority.P3
    assert decision.overridden is True
    assert "AI suggested P1" in decision.reason


def test_matching_suggestion_is_not_an_override():
    decision = decide_priority("lost_or_stolen_card", Priority.P1)
    assert decision.overridden is False


def test_unknown_intent_is_p3_and_needs_review():
    decision = decide_priority("other", Priority.P2)
    assert decision.priority == Priority.P3
    assert decision.needs_review is True


def test_failed_ai_falls_back_to_p3_for_review():
    decision = decide_priority(None, None)
    assert decision.priority == Priority.P3
    assert decision.needs_review is True


def test_seed_data_agrees_with_the_rules():
    from app.db.seed import INTENTS

    for intent, (_category, priority, *_rest) in INTENTS.items():
        if intent != "other":
            assert INTENT_RULES[intent][0] == priority, intent


# ---------- Confidence ----------


def test_high_confidence():
    result = assess_confidence(intent="card_not_working", policy_score=0.92, grounded=True)
    assert result.level == ConfidenceLevel.HIGH
    assert result.score == 0.92


def test_medium_when_policy_match_is_moderate():
    result = assess_confidence(intent="card_not_working", policy_score=0.68, grounded=True)
    assert result.level == ConfidenceLevel.MEDIUM


def test_medium_when_a_competing_intent_exists():
    result = assess_confidence(
        intent="card_not_working",
        policy_score=0.9,
        grounded=True,
        alternative_intents=["lost_or_stolen_card"],
    )
    assert result.level == ConfidenceLevel.MEDIUM
    assert "lost_or_stolen_card" in result.reasons[0]


@pytest.mark.parametrize(
    "kwargs",
    [
        {"intent": "card_not_working", "policy_score": 0.4, "grounded": True},  # weak match
        {"intent": "other", "policy_score": 0.9, "grounded": True},  # unknown intent
        {"intent": "card_not_working", "policy_score": 0.9, "grounded": False},  # not grounded
        {"intent": None, "policy_score": None, "grounded": False, "ai_failed": True},
    ],
)
def test_low_confidence_cases(kwargs):
    assert assess_confidence(**kwargs).level == ConfidenceLevel.LOW
