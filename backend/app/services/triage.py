"""Business rules for intents, final priority and confidence level.

The AI only *suggests*. These rules decide, and every decision records its reason.
"""

from dataclasses import dataclass, field

from app.db.enums import ConfidenceLevel, Priority

# ---------------------------------------------------------------------------
# Intent labels -> (rule priority, category shown to agents)
# ---------------------------------------------------------------------------
INTENT_RULES: dict[str, tuple[Priority, str]] = {
    # P1: money at risk or already lost
    "unauthorized_transaction": (Priority.P1, "Fraud / Disputes"),
    "dispute_transaction": (Priority.P1, "Fraud / Disputes"),
    "atm_cash_not_dispensed": (Priority.P1, "Payments / ATM"),
    "lost_or_stolen_card": (Priority.P1, "Cards"),
    "wrong_account_transfer": (Priority.P1, "Payments / Transfers"),
    # P2: financial difficulty, cancellations, retained card
    "loan_payment_difficulty": (Priority.P2, "Loans"),
    "mortgage_payment_difficulty": (Priority.P2, "Mortgages"),
    "cancel_product": (Priority.P2, "Accounts"),
    "card_swallowed": (Priority.P2, "Cards"),
    # P3: general enquiries
    "card_not_working": (Priority.P3, "Cards"),
    "card_enquiry": (Priority.P3, "Cards"),  # activation, limits, international use
    "account_statement": (Priority.P3, "Accounts"),
    "account_enquiry": (Priority.P3, "Accounts"),
    "fee_enquiry": (Priority.P3, "Accounts"),
    "transfer_failed": (Priority.P3, "Payments / Transfers"),
    "transfer_enquiry": (Priority.P3, "Payments / Transfers"),  # how to send money
    "loan_application_status": (Priority.P3, "Loans"),
    "loan_enquiry": (Priority.P3, "Loans"),
    "mortgage_enquiry": (Priority.P3, "Mortgages"),
    "investment_enquiry": (Priority.P3, "Investments"),
    # P4: information requests
    "find_atm_branch": (Priority.P4, "Branch / ATM location"),
    "contact_request": (Priority.P4, "Contact"),
}

UNKNOWN_INTENT = "other"
ALLOWED_INTENTS = frozenset(INTENT_RULES) | {UNKNOWN_INTENT}


def is_known_intent(intent: str | None) -> bool:
    return intent in INTENT_RULES


# ---------------------------------------------------------------------------
# Hybrid priority
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class PriorityDecision:
    priority: Priority
    category: str
    reason: str
    overridden: bool  # True when the rules changed the AI's suggestion
    needs_review: bool  # True when a human must check the classification


def decide_priority(intent: str | None, ai_suggested: Priority | None) -> PriorityDecision:
    """Final priority comes from the rules; the AI's suggestion is only compared."""
    if intent is None:
        return PriorityDecision(
            Priority.P3,
            "Other",
            "AI analysis unavailable; P3 by default, needs review",
            overridden=False,
            needs_review=True,
        )

    if not is_known_intent(intent):
        priority, category = Priority.P3, "Other"
        reason = f"Unknown intent '{intent}' is P3 and needs human review"
        needs_review = True
    else:
        priority, category = INTENT_RULES[intent]
        reason = f"{intent} is {priority} by rule"
        needs_review = False

    overridden = ai_suggested is not None and ai_suggested != priority
    if overridden:
        reason += f" (AI suggested {ai_suggested})"
    return PriorityDecision(priority, category, reason, overridden, needs_review)


# ---------------------------------------------------------------------------
# Confidence level (from signals, never from the LLM's own opinion)
# ---------------------------------------------------------------------------
HIGH_POLICY_MATCH = 0.75  # example thresholds; calibrated on the gold set later
MEDIUM_POLICY_MATCH = 0.60


@dataclass(frozen=True)
class ConfidenceResult:
    level: ConfidenceLevel
    score: float  # the best policy match score, shown as e.g. "High (0.96)"
    reasons: list[str] = field(default_factory=list)


def assess_confidence(
    *,
    intent: str | None,
    policy_score: float | None,
    grounded: bool,
    alternative_intents: list[str] | None = None,
    ai_failed: bool = False,
) -> ConfidenceResult:
    """Combine the signals into high / medium / low, with the reasons."""
    score = round(policy_score or 0.0, 2)
    if ai_failed:
        return ConfidenceResult(ConfidenceLevel.LOW, score, ["AI call failed"])
    low_reasons = []
    if intent is not None and not is_known_intent(intent):
        low_reasons.append(f"Intent '{intent}' is not a known category")
    if policy_score is None or policy_score < MEDIUM_POLICY_MATCH:
        low_reasons.append(f"Policy match below {MEDIUM_POLICY_MATCH:.2f}")
    if not grounded:
            low_reasons.append("No draft fully supported by policy sources")
    if low_reasons:
        return ConfidenceResult(ConfidenceLevel.LOW, score, low_reasons)

    medium_reasons = []
    if policy_score < HIGH_POLICY_MATCH:
        medium_reasons.append(
            f"Policy match between {MEDIUM_POLICY_MATCH:.2f} and {HIGH_POLICY_MATCH:.2f}"
        )
    competing = [i for i in (alternative_intents or []) if i != intent and is_known_intent(i)]
    if competing:
        medium_reasons.append(f"Plausible alternative intent: {', '.join(competing)}")
    if medium_reasons:
        return ConfidenceResult(ConfidenceLevel.MEDIUM, score, medium_reasons)

    return ConfidenceResult(ConfidenceLevel.HIGH, score, [])