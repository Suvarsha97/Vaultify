"""Request and response shapes for tickets, agent actions and feedback."""

from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.db.enums import EditLevel, Priority, Product, SpecialistQueue


class TicketCreate(BaseModel):
    """What the customer submits on the Raise Ticket form.

    Name and email are not in the form data: they come from the logged-in account.
    """

    model_config = ConfigDict(str_strip_whitespace=True)

    product: Product
    subject: str = Field(min_length=3, max_length=150)
    description: str = Field(min_length=10, max_length=500)


class AgentActionType(StrEnum):
    APPROVE = "approve"
    REJECT = "reject"
    ESCALATE = "escalate"
    REQUEST_INFO = "request_info"
    CLOSE = "close"


class AgentAction(BaseModel):
    """An agent's decision on a ticket (the buttons on the review screen)."""

    model_config = ConfigDict(str_strip_whitespace=True)

    action: AgentActionType
    final_reply: str | None = Field(default=None, max_length=3000)  # edited draft
    info_request_message: str | None = Field(default=None, max_length=1000)
    reason: str | None = Field(default=None, max_length=500)
    new_priority: Priority | None = None  # agent may change the priority
    queue: SpecialistQueue | None = None  # escalation: the specialist queue (default: suggested)

    @model_validator(mode="after")
    def check_required_fields(self) -> "AgentAction":
        if self.action == AgentActionType.APPROVE and not self.final_reply:
            raise ValueError("Approving needs the final reply text")
        if self.action == AgentActionType.REQUEST_INFO and not self.info_request_message:
            raise ValueError("Requesting information needs a message for the customer")
        if self.action in (AgentActionType.REJECT, AgentActionType.ESCALATE) and not self.reason:
            raise ValueError("Rejecting or escalating needs a reason")
        return self


class FeedbackCreate(BaseModel):
    """An agent's rating of one AI run."""

    model_config = ConfigDict(str_strip_whitespace=True)

    helpful: bool
    edit_level: EditLevel
    comment: str | None = Field(default=None, max_length=500)


# ---------------------------------------------------------------------------
# What the CUSTOMER sees. Never priority, AI analysis, drafts or internal status.
# ---------------------------------------------------------------------------
class TicketCreated(BaseModel):
    """The 'Your ticket has been submitted!' screen."""

    ticket_id: str
    status_label: str
    created_at: datetime


class AttachmentOut(BaseModel):
    attachment_id: int
    file_name: str
    content_type: str
    size_bytes: int
    uploaded_at: datetime
    scan_status: str = "clean"  # pending | clean | infected: only clean files can be opened


class CustomerTicketSummary(BaseModel):
    """One row in My Tickets."""

    ticket_id: str
    subject: str
    product: Product
    status_label: str  # In Progress, Action Required, Resolved, Closed
    action_required: bool
    created_at: datetime
    updated_at: datetime


class CustomerTicketDetail(CustomerTicketSummary):
    """The ticket page a customer opens from My Tickets."""

    description: str  # the redacted text
    agent_message: str | None  # shown while the agent is waiting for more information
    response: str | None  # the approved reply from Vaultify
    customer_note: str | None
    attachments: list[AttachmentOut]
    can_reopen: bool = False  # a resolved or rejected ticket, within the reopen period
    reopen_until: datetime | None = None
    can_confirm: bool = False  # a resolved ticket: "This solved my issue" closes it


class ReopenRequest(BaseModel):
    """The customer reopens a resolved or rejected ticket, saying why."""

    model_config = ConfigDict(str_strip_whitespace=True)

    reason: str = Field(min_length=10, max_length=500)
