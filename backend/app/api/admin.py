"""Admin portal: manage staff, read the organisation-wide audit log, see analytics.

Every route here requires the admin role, checked on the server (AdminUser), not only by
hiding links in the browser. Every staff change is recorded as a security event.
"""

import re
import secrets
from datetime import datetime, timedelta, timezone
from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, HTTPException, Query, status
from sqlalchemy import func, select

from app.api.deps import AdminUser, DbSession
from app.core.security import hash_password
from app.db.enums import (
    AGENT_STATUS_LABEL,
    SPECIALIST_QUEUE_LABEL,
    ActorType,
    AgentRole,
    AuditAction,
    RunStatus,
    TicketStatus,
)
from app.db.models import Agent, AiRun, AuditEvent, SecurityEvent, Ticket
from app.schemas.admin import (
    AgentWorkload,
    Analytics,
    AuditPage,
    AuditRow,
    CountRow,
    StaffCreate,
    StaffOut,
    StaffUpdate,
)
from app.services import password_reset, security_log
from app.services.email import send_quietly
from app.services.notifications import staff_invite_email

router = APIRouter(prefix="/admin", tags=["admin"])

INVITE_HOURS = 24
S = TicketStatus
OPEN = (S.MANUAL_TRIAGE, S.DRAFT_READY, S.INFO_REQUESTED, S.INFO_RECEIVED, S.ESCALATED, S.REOPENED)
DONE = (S.APPROVED, S.REJECTED, S.CLOSED)


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _staff_out(db, agent: Agent) -> StaffOut:
    open_count = db.scalar(
        select(func.count(Ticket.ticket_id)).where(
            Ticket.assigned_agent_code == agent.agent_code, Ticket.status.in_(OPEN)
        )
    )
    out = StaffOut.model_validate(agent)
    out.open_tickets = open_count or 0
    return out


def _get_staff(db, agent_code: str) -> Agent:
    agent = db.get(Agent, agent_code, with_for_update=True)
    if agent is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Staff member not found")
    return agent


def _next_code(db) -> str:
    numbers = [
        int(m.group(1))
        for code in db.scalars(select(Agent.agent_code))
        if (m := re.fullmatch(r"AG-(\d+)", code))
    ]
    return f"AG-{max(numbers, default=0) + 1:03d}"


def _active_admins(db) -> int:
    return db.scalar(
        select(func.count(Agent.agent_code)).where(
            Agent.role == AgentRole.ADMIN, Agent.is_active.is_(True)
        )
    )


def _invite(db, agent: Agent, background: BackgroundTasks) -> None:
    created = password_reset.create_token(db, agent.email, kind="agent", minutes=INVITE_HOURS * 60)
    if created is None:
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS, "An invitation was sent moments ago."
        )
    _, token = created
    link = password_reset.reset_link(token, kind="agent")
    background.add_task(
        send_quietly, [staff_invite_email(agent.email, agent.display_name, link, INVITE_HOURS)]
    )


# ---------------------------------------------------------------------------
# Staff management
# ---------------------------------------------------------------------------
@router.get("/staff", response_model=list[StaffOut])
def list_staff(user: AdminUser, db: DbSession) -> list[StaffOut]:
    """Everyone, active first, with how many open tickets each person holds."""
    people = db.scalars(select(Agent).order_by(Agent.is_active.desc(), Agent.display_name))
    return [_staff_out(db, agent) for agent in people]


@router.post("/staff", response_model=StaffOut, status_code=status.HTTP_201_CREATED)
def create_staff(
    body: StaffCreate, user: AdminUser, db: DbSession, background: BackgroundTasks
) -> StaffOut:
    """Add an agent, lead or admin. They get an email to choose their own password."""
    exists = db.scalar(select(Agent).where(func.lower(Agent.email) == body.email))
    if exists:
        raise HTTPException(status.HTTP_409_CONFLICT, "A staff member with this email exists")
    agent = Agent(
        agent_code=_next_code(db),
        display_name=body.display_name,
        email=body.email,
        # A random password nobody knows: the person sets their own through the invitation.
        password_hash=hash_password(secrets.token_urlsafe(32)),
        role=body.role,
        queues=[queue.value for queue in body.queues],
    )
    db.add(agent)
    db.commit()
    security_log.record(
        db,
        "staff_created",
        "success",
        db.get(Agent, user.user_id),
        details={"target": agent.agent_code, "role": agent.role.value},
    )
    _invite(db, agent, background)
    return _staff_out(db, agent)


@router.patch("/staff/{agent_code}", response_model=StaffOut)
def update_staff(agent_code: str, body: StaffUpdate, user: AdminUser, db: DbSession) -> StaffOut:
    """Change name, role, specialist queues or active status; or clear a sign-in lock."""
    agent = _get_staff(db, agent_code)
    changes: dict = {}
    is_self = agent.agent_code == user.user_id

    if body.display_name is not None and body.display_name != agent.display_name:
        changes["display_name"] = body.display_name
        agent.display_name = body.display_name
    if body.queues is not None:
        queues = [queue.value for queue in body.queues]
        if queues != list(agent.queues or []):
            changes["queues"] = queues
            agent.queues = queues
    if body.role is not None and body.role != agent.role:
        if is_self:
            raise HTTPException(status.HTTP_409_CONFLICT, "You cannot change your own role")
        if agent.role == AgentRole.ADMIN and agent.is_active and _active_admins(db) <= 1:
            raise HTTPException(status.HTTP_409_CONFLICT, "Vaultify must keep at least one admin")
        changes["role"] = body.role.value
        agent.role = body.role
        agent.token_version = (agent.token_version or 0) + 1  # new role: sign in again
    if body.is_active is not None and body.is_active != agent.is_active:
        if is_self:
            raise HTTPException(status.HTTP_409_CONFLICT, "You cannot deactivate yourself")
        if not body.is_active and agent.role == AgentRole.ADMIN and _active_admins(db) <= 1:
            raise HTTPException(status.HTTP_409_CONFLICT, "Vaultify must keep at least one admin")
        changes["is_active"] = body.is_active
        agent.is_active = body.is_active
        if not body.is_active:
            agent.token_version = (agent.token_version or 0) + 1  # end their sessions now
            released = _release_tickets(db, agent, user.user_id)
            if released:
                changes["tickets_released"] = released
    if body.unlock and (agent.locked_until or agent.failed_logins):
        agent.locked_until, agent.failed_logins = None, 0
        changes["unlocked"] = True

    db.commit()
    if changes:
        event = "staff_deactivated" if changes.get("is_active") is False else "staff_updated"
        security_log.record(
            db,
            event,
            "success",
            db.get(Agent, user.user_id),
            details={"target": agent.agent_code, "changes": changes},
        )
    return _staff_out(db, agent)


def _release_tickets(db, agent: Agent, admin_code: str) -> int:
    """A deactivated person's open tickets go back to the queue (unassigned)."""
    tickets = db.scalars(
        select(Ticket).where(
            Ticket.assigned_agent_code == agent.agent_code, Ticket.status.in_(OPEN)
        )
    ).all()
    for ticket in tickets:
        db.add(
            AuditEvent(
                ticket_id=ticket.ticket_id,
                actor_type=ActorType.ADMIN,
                actor_code=admin_code,
                action=AuditAction.ASSIGNED,
                details={"from": agent.agent_code, "to": None, "reason": "staff deactivated"},
            )
        )
        ticket.assigned_agent_code = None
    return len(tickets)


@router.post("/staff/{agent_code}/invite", response_model=StaffOut)
def resend_invite(
    agent_code: str, user: AdminUser, db: DbSession, background: BackgroundTasks
) -> StaffOut:
    """Send the "choose your password" email again (e.g. the first one expired)."""
    agent = _get_staff(db, agent_code)
    if not agent.is_active:
        raise HTTPException(status.HTTP_409_CONFLICT, "Activate this person first")
    _invite(db, agent, background)
    return _staff_out(db, agent)


# ---------------------------------------------------------------------------
# Organisation-wide audit log
# ---------------------------------------------------------------------------
@router.get("/audit", response_model=AuditPage)
def audit_log(
    user: AdminUser,
    db: DbSession,
    action: Annotated[str | None, Query(max_length=40)] = None,
    actor: Annotated[str | None, Query(max_length=40)] = None,
    ticket_id: Annotated[str | None, Query(max_length=20)] = None,
    entity_type: Annotated[str | None, Query(max_length=20)] = None,
    days: Annotated[int, Query(ge=1, le=365)] = 30,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 25,
) -> AuditPage:
    """Every AI and human action (tickets, cards, customers, incidents, staff), newest first."""
    filters = [AuditEvent.created_at >= _now() - timedelta(days=days)]
    if action:
        filters.append(AuditEvent.action == action)
    if actor:
        filters.append(AuditEvent.actor_code == actor)
    if ticket_id:
        filters.append(AuditEvent.ticket_id == ticket_id.strip().upper())
    if entity_type:
        filters.append(AuditEvent.entity_type == entity_type)
    total = db.scalar(select(func.count(AuditEvent.audit_id)).where(*filters))
    rows = db.scalars(
        select(AuditEvent)
        .where(*filters)
        .order_by(AuditEvent.created_at.desc(), AuditEvent.audit_id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    return AuditPage(
        items=[AuditRow.model_validate(row) for row in rows],
        total=total,
        page=page,
        page_size=page_size,
    )


# ---------------------------------------------------------------------------
# Analytics
# ---------------------------------------------------------------------------
def _counts(db, column, labels: dict | None = None, *where) -> list[CountRow]:
    rows = db.execute(select(column, func.count()).where(*where).group_by(column)).all()
    result = [
        CountRow(label=(labels or {}).get(value, str(value)), count=count)
        for value, count in rows
        if value is not None
    ]
    return sorted(result, key=lambda row: -row.count)


@router.get("/analytics", response_model=Analytics)
def analytics(user: AdminUser, db: DbSession) -> Analytics:
    """Workload, outcomes and quality at a glance (computed live from the database)."""
    now = _now()
    count = func.count(Ticket.ticket_id)
    total = db.scalar(select(count)) or 0
    open_tickets = db.scalar(select(count).where(Ticket.status.in_(OPEN))) or 0
    done = db.scalar(select(count).where(Ticket.status.in_(DONE))) or 0
    reopened = db.scalar(select(count).where(Ticket.reopen_count > 0)) or 0
    escalated = db.scalar(select(count).where(Ticket.specialist_queue.is_not(None))) or 0
    avg_seconds = db.scalar(
        select(func.avg(func.extract("epoch", Ticket.resolved_at - Ticket.created_at))).where(
            Ticket.resolved_at.is_not(None)
        )
    )

    month_ago = now - timedelta(days=30)
    workload = []
    for agent in db.scalars(
        select(Agent).where(Agent.is_active.is_(True)).order_by(Agent.display_name)
    ):
        workload.append(
            AgentWorkload(
                agent_code=agent.agent_code,
                display_name=agent.display_name,
                open_assigned=db.scalar(
                    select(count).where(
                        Ticket.assigned_agent_code == agent.agent_code, Ticket.status.in_(OPEN)
                    )
                )
                or 0,
                resolved_30_days=db.scalar(
                    select(count).where(
                        Ticket.reviewer_code == agent.agent_code,
                        Ticket.resolved_at >= month_ago,
                    )
                )
                or 0,
            )
        )

    runs = db.scalar(select(func.count(AiRun.run_id)).where(AiRun.created_at >= month_ago)) or 0
    failed = (
        db.scalar(
            select(func.count(AiRun.run_id)).where(
                AiRun.created_at >= month_ago, AiRun.status == RunStatus.FAILED
            )
        )
        or 0
    )
    return Analytics(
        total_tickets=total,
        open_tickets=open_tickets,
        resolved_tickets=done,
        avg_resolution_hours=round(float(avg_seconds) / 3600, 1) if avg_seconds else None,
        reopen_rate=round(reopened / done, 3) if done else 0.0,
        escalation_rate=round(escalated / total, 3) if total else 0.0,
        by_status=_counts(db, Ticket.status, AGENT_STATUS_LABEL),
        by_priority=sorted(_counts(db, Ticket.priority), key=lambda row: row.label),
        by_product=_counts(db, Ticket.product),
        escalations_by_queue=_counts(db, Ticket.specialist_queue, SPECIALIST_QUEUE_LABEL),
        workload=workload,
        ai_runs_30_days=runs,
        ai_failure_rate=round(failed / runs, 3) if runs else 0.0,
        security_events_7_days=_counts(
            db,
            SecurityEvent.event_type,
            None,
            SecurityEvent.created_at >= now - timedelta(days=7),
        ),
    )
