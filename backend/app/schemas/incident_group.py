"""Shapes for Incident Groups: many customers' tickets answered with one approved reply."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.db.enums import Priority, TicketStatus


class IncidentGroupRow(BaseModel):
    incident_id: str
    status: str
    title: str
    description: str
    category: str
    customers: int
    tickets: int
    awaiting_reply: int  # will receive the group reply when it is sent
    replied: int  # already received it
    detected_at: datetime
    bulk_reply_at: datetime | None


class GroupTicketRow(BaseModel):
    ticket_id: str
    customer_name: str
    subject: str
    priority: Priority
    status: TicketStatus
    status_label: str
    created_at: datetime
    similarity: float | None
    will_receive_reply: bool
    reason: str | None  # why it will not (None if it will)
    replied_at: datetime | None
    replied_by: str | None


class IncidentGroupDetail(BaseModel):
    incident_id: str
    status: str
    title: str
    description: str
    common_complaints: str
    category: str
    customers: int
    detected_at: datetime
    suggested_response: str  # the AI's draft: the starting point for the group reply
    approved_response: str | None  # the service update customers were notified with
    bulk_reply: str | None  # the group reply as last sent
    bulk_reply_by: str | None
    bulk_reply_at: datetime | None
    can_send: bool
    blocked_reason: str | None
    can_manage: bool  # supervisors and admins may confirm the incident from this page
    tickets: list[GroupTicketRow]


class GroupReplyRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    reply: str = Field(min_length=20, max_length=4000)
    # The tickets on the agent's screen: only these (if still in the group) get the reply.
    ticket_ids: list[str] = Field(min_length=1, max_length=500)


class SkippedTicket(BaseModel):
    ticket_id: str
    reason: str


class GroupReplyResult(BaseModel):
    sent: int
    customers: int
    skipped: list[SkippedTicket]
    group: IncidentGroupDetail
