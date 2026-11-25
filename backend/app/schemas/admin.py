"""Request and response shapes for the admin portal: staff, audit log and analytics."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

from app.db.enums import AgentRole, SpecialistQueue
from app.schemas.auth import check_email_domain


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
    open_tickets: int = 0  # assigned to them and not yet resolved


class StaffCreate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    display_name: str = Field(min_length=2, max_length=120)
    email: EmailStr
    role: AgentRole = AgentRole.AGENT
    queues: list[SpecialistQueue] = []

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
