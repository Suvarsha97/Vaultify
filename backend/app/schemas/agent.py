"""Response and request shapes for the Support Agent Portal."""

import uuid
from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field

from app.db.enums import (
    ActorType,
    AuditAction,
    ConfidenceLevel,
    DraftType,
    EditLevel,
    ErrorCategory,
    KbIndex,
    KbSuggestionStatus,
    Priority,
    Product,
    RunStatus,
    RunType,
    Sentiment,
    SpanStatus,
    TicketStatus,
)
from app.schemas.ticket import AgentActionType, AttachmentOut


class _FromDb(BaseModel):
    model_config = ConfigDict(from_attributes=True)


# ---------- Dashboard and queue ----------
class DashboardStats(BaseModel):
    total_tickets: int
    created_today: int
    pending_review: int
    approved: int
    rejected: int
    avg_review_minutes: float | None


class QueueItem(BaseModel):
    ticket_id: str
    customer_name: str
    subject: str
    priority: Priority
    confidence_level: ConfidenceLevel | None
    confidence_score: float | None
    status: TicketStatus
    status_label: str
    updated_at: datetime
    assigned_agent_name: str | None = None
    specialist_queue_label: str | None = None
    incident_id: str | None = None  # part of a (suspected or confirmed) incident
    incident_status: str | None = None


class QueuePage(BaseModel):
    items: list[QueueItem]
    total: int  # matching the current filters
    page: int
    page_size: int
    counts: dict[str, int]  # for the filter chips: All, P1, P2, P3, P4


# ---------- Review screen ----------
class SourceOut(_FromDb):
    kb_index: KbIndex
    kb_doc_id: str
    title: str
    score: float
    excerpt: str


class SpanOut(_FromDb):
    span_name: str
    started_at: datetime
    duration_ms: int
    status: SpanStatus
    error_category: ErrorCategory | None


class RunOut(_FromDb):
    run_id: uuid.UUID
    ticket_id: str | None  # None for Penny chat runs
    trace_id: str
    run_type: RunType
    model_id: str
    prompt_version: str
    status: RunStatus
    latency_ms: int
    tokens_in: int | None
    tokens_out: int | None
    error_type: ErrorCategory | None
    created_at: datetime


class RunWithTrace(RunOut):
    trace_events: list[SpanOut]


class AgentTicketDetail(BaseModel):
    # Ticket and customer
    ticket_id: str
    status: TicketStatus
    status_label: str
    product: Product
    subject: str
    description: str  # redacted
    customer_name: str
    customer_email: str
    created_at: datetime
    updated_at: datetime
    # AI analysis (every AI output shows its run ID and trace ID)
    intent: str | None
    category: str | None
    sentiment: Sentiment | None
    summary: str | None
    recommended_action: str | None
    confidence_level: ConfidenceLevel | None
    confidence_score: float | None
    confidence_reasons: list[str]
    # Priority: what the AI suggested and what the rules decided
    ai_suggested_priority: Priority | None
    priority: Priority
    priority_reason: str
    priority_overridden: bool
    # Reply
    draft_type: DraftType | None
    draft_reply: str | None
    final_reply: str | None
    # Information request
    info_request_message: str | None
    customer_note: str | None
    attachments: list[AttachmentOut]
    # Evidence and provenance
    sources: list[SourceOut]
    latest_run: RunOut | None
    reviewer_code: str | None
    allowed_actions: list[AgentActionType]
    # Ownership: who is working on it, the specialist queue, what this user may do
    assigned_agent_code: str | None = None
    assigned_agent_name: str | None = None
    specialist_queue: str | None = None
    specialist_queue_label: str | None = None
    suggested_queue: str | None = None  # pre-selected when escalating
    reopen_count: int = 0
    can_act: bool = True
    can_claim: bool = False
    # The customer's simulated cards: names and statuses only (no numbers), so agents can
    # answer card questions. Only admins can block or unblock a card.
    customer_cards: list["TicketCard"] = []
    incident: "TicketIncident | None" = None  # the incident this ticket is part of


class TicketCard(BaseModel):
    name: str
    kind: str
    status: str


class TicketIncident(BaseModel):
    incident_id: str
    status: str
    title: str
    approved_response: str | None


AgentTicketDetail.model_rebuild()  # TicketCard and TicketIncident are defined after it


class StaffMember(BaseModel):
    """A support staff member, for the assignment list."""

    agent_code: str
    display_name: str
    role: str
    queues: list[str]


class AssignRequest(BaseModel):
    agent_code: str | None = Field(default=None, max_length=20)  # None = unassign


class AuditEventOut(_FromDb):
    audit_id: int
    actor_type: ActorType
    actor_code: str | None
    action: AuditAction
    details: dict
    created_at: datetime


# ---------- Feedback and knowledge loop ----------
class FeedbackOut(_FromDb):
    feedback_id: int
    run_id: uuid.UUID
    helpful: bool
    edit_level: EditLevel
    reviewer_comment: str | None
    reviewed_at: datetime


class KbSuggestionCreate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    proposed_text: str = Field(min_length=20, max_length=2000)


class KbDecision(StrEnum):
    PROMOTE = "promote"
    DISCARD = "discard"


class KbReview(BaseModel):
    decision: KbDecision


class KbSuggestionOut(_FromDb):
    suggestion_id: int
    ticket_id: str
    proposed_text: str
    status: KbSuggestionStatus
    created_by: str
    reviewed_by: str | None
    created_at: datetime
    reviewed_at: datetime | None


class SecurityEventOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    event_id: int
    created_at: datetime
    event_type: str
    outcome: str
    actor_type: str
    actor_code: str | None
    email_masked: str | None
    ip_address: str | None
    trace_id: str | None
    details: dict
