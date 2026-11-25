"""Ticket lifecycle rules in one place: who may act, specialist queues, reopening, closing.

    Submitted -> Under Review -> (Awaiting Customer <-> Info Received) -> Resolved -> Closed
                              \-> Escalated (to a specialist queue) -> Resolved / Rejected
                              \-> Rejected -> Closed
    Resolved or Rejected -> Reopened (by the customer, within REOPEN_DAYS) -> handled again

Every change is recorded in the ticket's audit history with who did it and when.
"""

from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.enums import (
    SPECIALIST_QUEUE_LABEL,
    ActorType,
    AgentRole,
    AuditAction,
    SpecialistQueue,
    TicketStatus,
)
from app.db.models import Agent, AuditEvent, Ticket

REOPEN_DAYS = 7  # a resolved or rejected ticket can be reopened for 7 days, then it closes
MANAGER_ROLES = {AgentRole.LEAD.value, AgentRole.ADMIN.value}

# The specialist queue an escalated ticket goes to, by intent (then by product).
QUEUE_FOR_INTENT = {
    "unauthorized_transaction": SpecialistQueue.FRAUD_DISPUTES,
    "dispute_transaction": SpecialistQueue.FRAUD_DISPUTES,
    "wrong_account_transfer": SpecialistQueue.FRAUD_DISPUTES,
    "loan_payment_difficulty": SpecialistQueue.LENDING,
    "mortgage_payment_difficulty": SpecialistQueue.LENDING,
}
QUEUE_FOR_PRODUCT = {
    "cards": SpecialistQueue.CARDS_PAYMENTS,
    "payments": SpecialistQueue.CARDS_PAYMENTS,
    "loans": SpecialistQueue.LENDING,
    "mortgages": SpecialistQueue.LENDING,
    "accounts": SpecialistQueue.ACCOUNTS_INVESTMENTS,
    "investments": SpecialistQueue.ACCOUNTS_INVESTMENTS,
}


def _now() -> datetime:
    return datetime.now(timezone.utc)


def queue_label(queue: SpecialistQueue | str | None) -> str | None:
    return SPECIALIST_QUEUE_LABEL.get(SpecialistQueue(queue)) if queue else None


def default_queue(ticket: Ticket) -> SpecialistQueue:
    """The most suitable specialist queue for a ticket that is being escalated."""
    if ticket.intent in QUEUE_FOR_INTENT:
        return QUEUE_FOR_INTENT[ticket.intent]
    return QUEUE_FOR_PRODUCT.get(str(ticket.product), SpecialistQueue.ACCOUNTS_INVESTMENTS)


def is_manager(role: str) -> bool:
    """Leads and admins can act on and assign any ticket."""
    return role in MANAGER_ROLES


def staff_queues(db: Session, agent_code: str) -> list[str]:
    agent = db.get(Agent, agent_code)
    return list(agent.queues or []) if agent else []


def can_act(db: Session, agent_code: str, role: str, ticket: Ticket) -> bool:
    """Whether this staff member may change the ticket (buttons and the actions API)."""
    if is_manager(role):
        return True
    if ticket.assigned_agent_code:
        return ticket.assigned_agent_code == agent_code
    if ticket.status == TicketStatus.ESCALATED:
        return str(ticket.specialist_queue) in staff_queues(db, agent_code)
    return True  # unassigned, not escalated: any agent may pick it up


def can_claim(db: Session, agent_code: str, role: str, ticket: Ticket) -> bool:
    """Whether this staff member may assign the ticket to themselves."""
    if ticket.status == TicketStatus.CLOSED or ticket.assigned_agent_code == agent_code:
        return False
    if ticket.assigned_agent_code and not is_manager(role):
        return False
    return can_act(db, agent_code, role, ticket)


def reopen_until(ticket: Ticket) -> datetime | None:
    """Until when the customer may reopen this ticket (None if it cannot be reopened)."""
    if ticket.status not in (TicketStatus.APPROVED, TicketStatus.REJECTED):
        return None
    if ticket.resolved_at is None:
        return None
    return ticket.resolved_at + timedelta(days=REOPEN_DAYS)


def can_reopen(ticket: Ticket, now: datetime | None = None) -> bool:
    deadline = reopen_until(ticket)
    return deadline is not None and (now or _now()) <= deadline


def close_stale(db: Session, now: datetime | None = None) -> int:
    """Close resolved or rejected tickets whose reopen period has ended. Returns how many."""
    now = now or _now()
    cutoff = now - timedelta(days=REOPEN_DAYS)
    stale = db.scalars(
        select(Ticket).where(
            Ticket.status.in_([TicketStatus.APPROVED, TicketStatus.REJECTED]),
            Ticket.resolved_at.is_not(None),
            Ticket.resolved_at < cutoff,
        )
    ).all()
    for ticket in stale:
        ticket.status = TicketStatus.CLOSED
        ticket.closed_at = now
        db.add(
            AuditEvent(
                ticket_id=ticket.ticket_id,
                actor_type=ActorType.SYSTEM,
                actor_code="system",
                action=AuditAction.CLOSED,
                details={"reason": f"Closed automatically {REOPEN_DAYS} days after the decision"},
            )
        )
    if stale:
        db.commit()
    return len(stale)
