"""A stand-in AI provider: simple keyword rules instead of gpt-4o.

Used for development, tests and CI, and as a demo backup. It can also pretend to fail
or be slow on purpose (fake_ai_mode in .env), so the failure handling can be tested
without waiting for, or paying for, a real model.
"""

import json
import re
import time

from app.ai.provider import (
    CUSTOMER_PLACEHOLDER,
    AIError,
    DraftRequest,
    ProviderResponse,
)
from app.db.enums import ErrorCategory

# First matching rule wins, so the more specific rules come first.
# Each rule is: intent, then its keywords separated by "|".
INTENT_RULES_TEXT = [
    ("atm_cash_not_dispensed", "no cash|not dispensed|didnt give cash|didn't give cash"),
    ("card_swallowed", "swallow|kept my card|retained|eaten|eatn|didn't return my card"),
    ("wrong_account_transfer", "wrong account|wrong acc|wrong beneficiary|wrong person"),
    ("unauthorized_transaction", "didn't make|did not make|never made|fraud|unauthori"),
    ("lost_or_stolen_card", "lost my card|lost my wallet|stolen|lost card|block my card"),
    ("dispute_transaction", "refund|charged twice by|merchant|not delivered"),
    ("loan_payment_difficulty", "can't pay|cannot pay|unable to pay|lost my job|missed emi"),
    ("card_not_working", "card not working|card is not working|card declined|card is blocked"),
    ("transfer_failed", "failed|pending|deducted|debited"),
    ("fee_enquiry", "fee|charge"),
    ("account_statement", "statement"),
    ("loan_application_status", "application status|status of my loan|closure certificate"),
    ("mortgage_enquiry", "mortgage|home loan"),
    ("loan_enquiry", "loan"),
    ("investment_enquiry", "mutual fund|invest|sip|redemption|fixed deposit"),
    ("cancel_product", "close my account|close account|cancel"),
    ("find_atm_branch", "nearest atm|nearest branch|atm near|branch near"),
    ("contact_request", "call me|customer care|phone number|speak to"),
    ("card_enquiry", "activate|international|card limit|pin"),
    ("transfer_enquiry", "transfer|send money|beneficiary"),
    ("account_enquiry", "account|kyc|balance|password|login"),
]
INTENT_KEYWORDS = [(intent, tuple(words.split("|"))) for intent, words in INTENT_RULES_TEXT]

# The fake model's own (sometimes different) idea of priority, so rule overrides show up.
P1_WORDS = tuple("fraud|stolen|lost|urgent|asap|immediately|wrong account|no cash".split("|"))
P2_WORDS = tuple("emi|can't pay|cannot pay|blocked|cancel|swallow".split("|"))
NEGATIVE_WORDS = tuple(
    "not working|failed|lost|stolen|fraud|never|no cash|angry|useless|can't|cannot|"
    "unable|!!|asap|frustrat|wrong|worst".split("|")
)
POSITIVE_WORDS = tuple("thank|great|love|awesome|appreciate".split("|"))


def _mentions(text: str, words: tuple[str, ...]) -> bool:
    """True if any word appears, matched at the start of a word ('pin' not in 'shopping')."""
    for word in words:
        prefix = r"\b" if word[0].isalnum() else ""
        if re.search(prefix + re.escape(word), text):
            return True
    return False


def guess_intent(text: str) -> str:
    lowered = text.lower()
    for intent, keywords in INTENT_KEYWORDS:
        if _mentions(lowered, keywords):
            return intent
    return "other"


def _guess_priority(text: str) -> str:
    lowered = text.lower()
    if _mentions(lowered, P1_WORDS):
        return "P1"
    if _mentions(lowered, P2_WORDS):
        return "P2"
    return "P3"


def _guess_sentiment(text: str) -> str:
    lowered = text.lower()
    if _mentions(lowered, NEGATIVE_WORDS):
        return "negative"
    if _mentions(lowered, POSITIVE_WORDS):
        return "positive"
    return "neutral"


def _estimate_tokens(text: str) -> int:
    return max(1, len(text) // 4)  # rough rule of thumb: 1 token is about 4 characters


class FakeProvider:
    model_id = "fake-keyword-v1"

    def __init__(self, mode: str = "normal", slow_seconds: float = 9.0):
        self.mode = mode
        self.slow_seconds = slow_seconds

    # ---- failure simulation (v5 failure scenarios) ----
    def _maybe_fail(self) -> None:
        if self.mode == "timeout":
            raise AIError(ErrorCategory.TIMEOUT, "simulated timeout")
        if self.mode == "quota":
            raise AIError(ErrorCategory.QUOTA, "simulated quota exceeded")
        if self.mode == "slow":
            time.sleep(self.slow_seconds)

    def analyze_ticket(self, subject: str, redacted_text: str, product: str) -> ProviderResponse:
        self._maybe_fail()
        if self.mode == "invalid_output":
            # Deliberately broken: a made-up priority and missing fields.
            return ProviderResponse(content='{"intent": "card", "priority": "URGENT"}')

        text = f"{subject}. {redacted_text}"
        intent = guess_intent(text)
        first_sentence = re.split(r"(?<=[.!?])\s", redacted_text.strip())[0][:300]
        analysis = {
            "intent": intent,
            "alternative_intents": [],
            "sentiment": _guess_sentiment(text),
            "summary": f"Customer writes about '{subject}': {first_sentence}",
            "recommended_action": (
                f"Handle as {intent.replace('_', ' ')} following the matching Vaultify policy."
            ),
            "ai_suggested_priority": _guess_priority(text),
        }
        content = json.dumps(analysis)
        return ProviderResponse(content, _estimate_tokens(text) + 300, _estimate_tokens(content))

    def draft_reply(self, request: DraftRequest) -> ProviderResponse:
        self._maybe_fail()
        if not request.policy:
            raise AIError(ErrorCategory.UNKNOWN, "no policy passage to ground the draft")

        page = request.policy[0]
        facts = [line[2:].strip() for line in page.text.splitlines() if line.startswith("- ")]
        chosen = " ".join(facts[:2]) if facts else page.text[:300]
        draft = (
            f"Dear {CUSTOMER_PLACEHOLDER},\n\n"
            f"Thank you for contacting Vaultify about this. {chosen} [{page.doc_id}]\n\n"
            "Regards,\nVaultify Support Team"
        )
        return ProviderResponse(
            draft, _estimate_tokens(request.redacted_text) + 600, _estimate_tokens(draft)
        )
