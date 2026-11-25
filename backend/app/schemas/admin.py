"""Request and response shapes for the admin portal: staff, audit log and analytics."""

import re
from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

from app.db.enums import AgentRole, CardBlockReason, PaymentOutcome, SpecialistQueue
from app.schemas.auth import check_email_domain


def _phone(value: str | None) -> str | None:
    """An optional Indian mobile number: 10 digits starting 6-9 ("" clears it)."""
    if value is None or value == "":
        return value
    digits = re.sub(r"[\s-]", "", value).removeprefix("+91")
    if not re.fullmatch(r"[6-9]\d{9}", digits):
        raise ValueError("Enter a 10-digit Indian mobile number")
    return digits


class StaffOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    agent_code: str
    display_name: str
    email: str
    role: AgentRole
    is_active: bool
    queues: list[str]
    locked_until: datetime | None = None
    created_at: datetime
    phone: str | None = None
    open_tickets: int = 0  # assigned to them and not yet resolved
    pending_tickets: int = 0  # of those, waiting for their action (not waiting on a customer)
    resolved_tickets: int = 0  # resolved or rejected by them, all time


class StaffCreate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    display_name: str = Field(min_length=2, max_length=120)
    email: EmailStr
    role: AgentRole = AgentRole.AGENT
    queues: list[SpecialistQueue] = []
    phone: str | None = None

    @field_validator("phone")
    @classmethod
    def phone_format(cls, value: str | None) -> str | None:
        return _phone(value)

    @field_validator("email")
    @classmethod
    def email_on_allowed_domain(cls, value: str) -> str:
        return check_email_domain(value).lower()


class StaffUpdate(BaseModel):
    """Only the fields that are sent are changed."""

    model_config = ConfigDict(str_strip_whitespace=True)

    display_name: str | None = Field(default=None, min_length=2, max_length=120)
    role: AgentRole | None = None
    queues: list[SpecialistQueue] | None = None
    is_active: bool | None = None
    unlock: bool = False  # clear a sign-in lock
    phone: str | None = None

    @field_validator("phone")
    @classmethod
    def phone_format(cls, value: str | None) -> str | None:
        return _phone(value)


class AuditRow(BaseModel):
    """One entry of the organisation-wide audit log."""

    model_config = ConfigDict(from_attributes=True)

    audit_id: int
    ticket_id: str | None
    entity_type: str = "ticket"
    entity_id: str | None = None
    actor_type: str
    actor_code: str | None
    action: str
    details: dict
    created_at: datetime


class AuditPage(BaseModel):
    items: list[AuditRow]
    total: int
    page: int
    page_size: int


class CountRow(BaseModel):
    label: str
    count: int


class AgentWorkload(BaseModel):
    agent_code: str
    display_name: str
    open_assigned: int
    resolved_30_days: int


class Analytics(BaseModel):
    total_tickets: int
    open_tickets: int
    resolved_tickets: int
    avg_resolution_hours: float | None
    reopen_rate: float  # share of resolved/closed tickets that were reopened at least once
    escalation_rate: float  # share of tickets that were ever escalated
    by_status: list[CountRow]
    by_priority: list[CountRow]
    by_product: list[CountRow]
    escalations_by_queue: list[CountRow]
    workload: list[AgentWorkload]
    ai_runs_30_days: int
    ai_failure_rate: float
    security_events_7_days: list[CountRow]


# ---------- Customer Management (admin) ----------
class CustomerRow(BaseModel):
    customer_id: int
    customer_number: str | None
    full_name: str
    email: str
    cards: int
    blocked_cards: int
    open_tickets: int
    card_payment_tickets: int  # card or payment complaints, all time
    created_at: datetime


class CustomerPage(BaseModel):
    items: list[CustomerRow]
    total: int
    page: int
    page_size: int


class AdminAccountOut(BaseModel):
    account_type: str
    masked_number: str
    ifsc: str
    branch_name: str
    balance: Decimal
    available_balance: Decimal
    status: str


class AdminCardOut(BaseModel):
    card_id: int
    name: str
    kind: str
    tier: str
    network: str
    masked_number: str
    expiry: str
    status: str
    blocked_reason: str | None
    credit_limit: Decimal | None
    available_credit: Decimal | None


class CustomerTicketRow(BaseModel):
    ticket_id: str
    subject: str
    product: str
    priority: str
    status_label: str
    assigned_agent_name: str | None
    card_or_payment: bool
    created_at: datetime


class CardActionOut(BaseModel):
    action_id: int
    card_name: str
    action: str
    from_status: str
    to_status: str
    reason: str | None
    note: str | None
    ticket_id: str | None
    admin_code: str
    verified: bool
    created_at: datetime


class CustomerDetail(BaseModel):
    customer_id: int
    customer_number: str | None
    full_name: str
    email: str
    phone: str | None
    date_of_birth: date | None
    address: str | None
    occupation: str | None
    accounts: list[AdminAccountOut]
    cards: list[AdminCardOut]
    tickets: list[CustomerTicketRow]
    card_actions: list[CardActionOut]
    simulated: bool = True


class BlockCardRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    reason: CardBlockReason
    note: str | None = Field(default=None, max_length=500)
    ticket_id: str | None = Field(default=None, max_length=20)


class UnblockCardRequest(BaseModel):
    """Unblocking needs a linked ticket, a note, and the admin's own password again."""

    model_config = ConfigDict(str_strip_whitespace=True)

    ticket_id: str = Field(min_length=3, max_length=20)
    note: str = Field(min_length=10, max_length=500)
    admin_password: str = Field(min_length=1, max_length=72)


class PaymentOutcomeRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    outcome: PaymentOutcome
    note: str = Field(min_length=5, max_length=500)


class PaymentCaseRow(BaseModel):
    ticket_id: str
    customer_id: int
    customer_name: str
    subject: str
    product: str
    intent: str | None
    priority: str
    status_label: str
    assigned_agent_name: str | None
    latest_outcome: str | None
    created_at: datetime


# ---------- Ticket Assignment board (admin and lead) ----------
class AssignmentRow(BaseModel):
    ticket_id: str
    customer_name: str
    subject: str
    priority: str
    status: str
    status_label: str
    assigned_agent_code: str | None
    assigned_agent_name: str | None
    specialist_queue_label: str | None
    updated_at: datetime


class WorkloadRow(BaseModel):
    agent_code: str
    display_name: str
    open: int


class AssignmentBoard(BaseModel):
    items: list[AssignmentRow]
    total: int
    page: int
    page_size: int
    unassigned_open: int
    workload: list[WorkloadRow]


class BulkAssignRequest(BaseModel):
    ticket_ids: list[str] = Field(min_length=1, max_length=50)
    agent_code: str | None = Field(default=None, max_length=20)  # None = unassign


class BulkAssignResult(BaseModel):
    updated: list[str]
    skipped: dict[str, str]  # ticket ID -> why it was not changed


# ---------- Incidents (leads and admins) ----------
class IncidentRow(BaseModel):
    incident_id: str
    status: str
    title: str
    category: str
    ticket_count: int
    customers: int
    detected_at: datetime
    has_approved_response: bool


class IncidentTicketRow(BaseModel):
    ticket_id: str
    customer_name: str
    subject: str
    status_label: str
    similarity: float | None
    linked_by: str
    linked_at: datetime


class IncidentHistoryRow(BaseModel):
    action: str
    actor_code: str | None
    details: dict
    created_at: datetime


class IncidentDetail(BaseModel):
    incident_id: str
    status: str
    title: str
    description: str
    common_complaints: str
    category: str
    ticket_count: int
    customers: int
    suggested_response: str  # the AI's draft
    approved_response: str | None  # what customers and Penny see (once confirmed)
    response_approved_by: str | None
    response_approved_at: datetime | None
    detected_at: datetime
    confirmed_by: str | None
    confirmed_at: datetime | None
    resolved_by: str | None
    resolved_at: datetime | None
    dismissed_by: str | None
    dismissed_at: datetime | None
    ai_run_id: str | None
    tickets: list[IncidentTicketRow]
    history: list[IncidentHistoryRow]


class IncidentActionRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    note: str | None = Field(default=None, max_length=500)


class IncidentResponseUpdate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    approved_response: str = Field(min_length=20, max_length=1000)


class LinkTicketRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    ticket_id: str = Field(min_length=3, max_length=20)
