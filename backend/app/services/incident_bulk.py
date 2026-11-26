"""Incident groups: one reply for every ticket in an incident, approved once by a person.

    confirmed incident -> the agent reviews the AI's draft once (and may edit it)
                       -> "Approve & send" -> every linked ticket that is waiting for an
                          answer is approved with that exact text, like an individual
                          approval: final reply, status Resolved, audit entry, email and
                          a notification for its customer

Rules (fixed Python, no AI decides anything here):
  - Only a CONFIRMED or RESOLVED incident can be answered as a group: a suspected one may
    be a coincidence, so a supervisor confirms it first. Resolving does not stop it, so
    "it is fixed now" can be sent to everyone after the fix; a dismissed one never can.
  - Only tickets that are linked to this incident AND were on the agent's screen get the
    reply, so a ticket linked a moment later is never answered unseen.
  - Each ticket gets the group reply at most once (incident_tickets.replied_at), and only if
    its status allows an approval. Tickets waiting for the customer, or already answered,
    are skipped and listed with the reason.
  - Tickets that are not in an incident are untouched: they follow the usual workflow.
"""

from dataclasses import dataclass, field
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import CurrentUser
from app.db.enums import (
    AuditAction,
    EntityType,
    IncidentStatus,
    NotificationSeverity,
    TicketStatus,
)
from app.db.models import Incident, IncidentTicket, Ticket
from app.services import audit
from app.services.customer_notifications import notify
from app.services.workflow import ensure_transition

S = TicketStatus
# Statuses an agent could approve one by one: the group reply may answer them too.
REPLYABLE = (S.MANUAL_TRIAGE, S.DRAFT_READY, S.INFO_RECEIVED, S.ESCALATED, S.REOPENED)
REASONS = {
    S.INFO_REQUESTED: "Waiting for the customer's reply to a question",
    S.APPROVED: "Already answered",
    S.REJECTED: "Already rejected",
    S.CLOSED: "Closed",
}


class BulkReplyError(Exception):
    """A group reply the rules do not allow (409), with a message for the person."""


@dataclass
class GroupTicket:
    link: IncidentTicket
    ticket: Ticket

    @property
    def can_reply(self) -> bool:
        return self.link.replied_at is None and self.ticket.status in REPLYABLE

    @property
    def reason(self) -> str | None:
        """Why this ticket will not get the group reply (None if it will)."""
        if self.link.replied_at is not None:
            return "Already received the group reply"
        if self.ticket.status in REPLYABLE:
            return None
        return REASONS.get(self.ticket.status, "Cannot be answered now")


@dataclass
class BulkResult:
    sent: list[Ticket] = field(default_factory=list)
    skipped: list[tuple[str, str]] = field(default_factory=list)  # (ticket_id, reason)

    @property
    def customers(self) -> int:
        return len({t.customer_id for t in self.sent})


def group_tickets(db: Session, incident: Incident) -> list[GroupTicket]:
    rows = db.execute(
        select(IncidentTicket, Ticket)
        .join(Ticket, Ticket.ticket_id == IncidentTicket.ticket_id)
        .where(IncidentTicket.incident_id == incident.incident_id)
        .order_by(Ticket.created_at, Ticket.ticket_id)
    ).all()
    return [GroupTicket(link, ticket) for link, ticket in rows]


def blocked_reason(incident: Incident) -> str | None:
    """Why this incident cannot be answered as a group right now (None if it can)."""
    if incident.status == IncidentStatus.SUSPECTED:
        return "A supervisor must confirm this incident before one reply can be sent."
    if incident.status == IncidentStatus.DISMISSED:
        return "This incident was dismissed: its tickets are answered one by one."
    return None


def _now() -> datetime:
    return datetime.now(timezone.utc)


def send_group_reply(
    db: Session, user: CurrentUser, incident: Incident, reply: str, ticket_ids: list[str]
) -> BulkResult:
    """Approve one reply for every waiting ticket of this incident that the agent saw.
    The caller locks the incident row and commits."""
    blocked = blocked_reason(incident)
    if blocked:
        raise BulkReplyError(blocked)
    reply = reply.strip()
    seen = {ticket_id.strip().upper() for ticket_id in ticket_ids}
    result = BulkResult()
    now = _now()

    members = {g.ticket.ticket_id for g in group_tickets(db, incident)}
    for ticket_id in sorted(seen - members):
        result.skipped.append((ticket_id, "Not part of this incident"))

    for item in group_tickets(db, incident):
        ticket_id = item.ticket.ticket_id
        if ticket_id not in seen:
            continue  # linked after the agent loaded the page: never answered unseen
        ticket = db.get(Ticket, ticket_id, with_for_update=True)  # one agent at a time
        db.refresh(ticket)
        item = GroupTicket(item.link, ticket)
        if not item.can_reply:
            result.skipped.append((ticket_id, item.reason))
            continue
        ensure_transition(ticket.status, S.APPROVED)

        if not ticket.assigned_agent_code:  # like an individual approval: first to act owns it
            audit.record(
                db,
                user,
                AuditAction.ASSIGNED,
                EntityType.TICKET,
                ticket_id,
                details={"from": None, "to": user.user_id, "automatic": True},
            )
            ticket.assigned_agent_code = user.user_id
        ticket.final_reply = reply
        ticket.resolved_at = now
        ticket.status = S.APPROVED
        ticket.reviewer_code = user.user_id
        audit.record(
            db,
            user,
            AuditAction.APPROVED,
            EntityType.TICKET,
            ticket_id,
            details={"incident_id": incident.incident_id, "group_reply": True},
        )
        item.link.replied_at, item.link.replied_by = now, user.user_id
        notify(
            db,
            ticket.customer_id,
            "ticket_reply",
            NotificationSeverity.INFO,
            f"We have replied to your ticket {ticket_id}",
            "Our team has answered your ticket about the service problem you reported. Open "
            "My Tickets to read the reply.",
            f"incident:{incident.incident_id}:reply:{ticket_id}",
            "ticket",
            ticket_id,
        )
        result.sent.append(ticket)

    if not result.sent:
        raise BulkReplyError("No ticket in this group is waiting for a reply.")

    incident.bulk_reply = reply
    incident.bulk_reply_by, incident.bulk_reply_at = user.user_id, now
    audit.record(
        db,
        user,
        AuditAction.INCIDENT_BULK_REPLY_SENT,
        EntityType.INCIDENT,
        incident.incident_id,
        details={
            "tickets": len(result.sent),
            "customers": result.customers,
            "skipped": len(result.skipped),
            "edited": reply != (incident.suggested_response or "").strip(),
        },
    )
    db.flush()
    return result
