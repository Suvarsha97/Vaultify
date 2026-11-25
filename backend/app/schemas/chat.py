"""Request and response shapes for Penny, the customer chat assistant."""

from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.help import HelpCategorySummary, SourceOut


class ChatKind(StrEnum):
    """What kind of message Penny received, which decides how she answers."""

    SMALL_TALK = "small_talk"  # "hi", "I like you", "thanks"
    OFF_TOPIC = "off_topic"  # weather, cricket, homework
    ABUSIVE = "abusive"  # rude messages: calm, non-defensive reply
    ANSWERED = "answered"  # banking how-to answered from the knowledge base
    FALLBACK = "fallback"  # banking question Penny cannot answer confidently
    COMPLAINT = "complaint"  # a problem: suggest raising a ticket
    SENSITIVE = "sensitive"  # OTP, PIN or card number shared: warn the customer
    ACCOUNT_QUERY = "account_query"  # about the customer's own profile, accounts or cards


class ChatRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    message: str = Field(min_length=1, max_length=500)


class ServiceUpdate(BaseModel):
    """A confirmed incident's update, approved by a person (never a suspected incident)."""

    incident_id: str
    message: str


class ChatResponse(BaseModel):
    reply: str
    kind: ChatKind
    suggest_ticket: bool = False  # show the "Raise a Ticket" button under the reply
    sources: list[SourceOut] = []  # the policy pages Penny's answer was based on
    help_topic: HelpCategorySummary | None = None  # "Read more" link to a Help Centre page
    needs_sign_in: bool = False  # an account question from a visitor: show "Sign in"
    service_update: ServiceUpdate | None = None  # shown above Penny's reply
    run_id: str | None = None
    trace_id: str | None = None
