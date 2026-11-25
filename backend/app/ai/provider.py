"""The contract every AI provider must follow, plus shared AI types.

The pipeline only talks to this interface, so the fake provider (used now) and the
Azure OpenAI provider (added when credentials arrive) are interchangeable.
"""

from dataclasses import dataclass, field
from typing import Protocol

from app.db.enums import ErrorCategory

# The provider writes this placeholder; the pipeline swaps in the customer's first name
# afterwards, so the customer's name never has to be sent to the model.
CUSTOMER_PLACEHOLDER = "<CUSTOMER>"

SAFE_ACKNOWLEDGEMENT = (
    f"Dear {CUSTOMER_PLACEHOLDER},\n\n"
    "Thank you for contacting Vaultify. We have received your request and a member of our "
    "support team will review it personally and get back to you.\n\n"
    "Regards,\nVaultify Support Team"
)


class AIError(Exception):
    """An AI call failed in a known way (timeout, quota, invalid output, ...)."""

    def __init__(self, category: ErrorCategory, message: str = ""):
        super().__init__(message or category.value)
        self.category = category


@dataclass(frozen=True)
class ProviderResponse:
    content: str  # raw text from the model (JSON for analysis, prose for drafts)
    tokens_in: int | None = None
    tokens_out: int | None = None


@dataclass(frozen=True)
class PolicyPassage:
    doc_id: str  # e.g. KB-POL-ATM-01
    title: str
    text: str


@dataclass(frozen=True)
class DraftRequest:
    redacted_text: str
    intent: str
    summary: str
    policy: list[PolicyPassage]  # the ONLY facts the draft may use
    examples: list[str] = field(default_factory=list)  # Bitext answers: wording only


@dataclass(frozen=True)
class ChatTurn:
    """One message to Penny, already classified and redacted."""

    message: str  # redacted customer text
    kind: str  # a ChatKind value: small_talk, off_topic, answered, complaint, fallback
    first_name: str | None
    policy: list[PolicyPassage] = field(default_factory=list)  # facts Penny may use


class AIProvider(Protocol):
    model_id: str

    def analyze_ticket(self, subject: str, redacted_text: str, product: str) -> ProviderResponse:
        """Return JSON matching app.schemas.ai.TicketAnalysis."""
        ...

    def draft_reply(self, request: DraftRequest) -> ProviderResponse:
        """Return a reply that starts with CUSTOMER_PLACEHOLDER and cites [KB-POL-...] IDs."""
        ...

    def chat_reply(self, turn: ChatTurn) -> ProviderResponse:
        """Reply as Penny: short, warm, and only using facts from turn.policy."""
        ...

    def suggest_persona(self, options: dict) -> ProviderResponse:
        """Return JSON for a demo customer persona, choosing only from options' lists."""
        ...

    def summarize_incident(self, texts: list[str]) -> ProviderResponse:
        """Return JSON describing what several (redacted) tickets have in common."""
        ...
