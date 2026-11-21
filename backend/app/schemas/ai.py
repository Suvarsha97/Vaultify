"""The exact shape the LLM must return when it analyses a ticket.

If gpt-4o returns anything else (missing fields, wrong values, extra text), validation
fails, the run is recorded as 'invalid_output', and the ticket goes to manual triage.
"""

from pydantic import BaseModel, ConfigDict, Field

from app.db.enums import Priority, Sentiment


class TicketAnalysis(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    intent: str = Field(min_length=2, max_length=60)
    alternative_intents: list[str] = Field(default_factory=list, max_length=3)
    sentiment: Sentiment
    summary: str = Field(min_length=10, max_length=400)
    recommended_action: str = Field(min_length=5, max_length=400)
    ai_suggested_priority: Priority
