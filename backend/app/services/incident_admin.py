"""Managing incidents: what people (leads and admins) do after the engine detects one.

    suspected --confirm--> confirmed --resolve--> resolved
    suspected --dismiss--> dismissed

Fixed rules, all audited. The AI's suggested reply is only a draft: customers (and Penny)
only ever see the text a person approved, and only once the incident is confirmed.
Customers whose tickets are linked get a notification with that approved text, and one
more when the incident is resolved. Their tickets are not changed here: they are answered
together from Incident Groups (app/services/incident_bulk.py) or one by one.
"""

import hashlib
from datetime import datetime, timezone

import numpy as np
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import CurrentUser
from app.db.enums import AuditAction, EntityType, IncidentStatus, NotificationSeverity
from app.db.models import Incident, IncidentTicket, Ticket
from app.services import audit
from app.services.customer_notifications import notify

S = IncidentStatus
MOVES = {  # (from, action) -> to
    (S.SUSPECTED, "confirm"): S.CONFIRMED,
    (S.SUSPECTED, "dismiss"): S.DISMISSED,
    (S.CONFIRMED, "resolve"): S.RESOLVED,
}
ACTION_AUDIT = {
    "confirm": AuditAction.INCIDENT_CONFIRMED,
    "dismiss": AuditAction.INCIDENT_DISMISSED,
    "resolve": AuditAction.INCIDENT_RESOLVED,
}
RESOLVED_MESSAGE = (
    "The service problem you reported has now been fixed. Thank you for your patience. If "
    "you still have trouble, reply on your ticket and our team will help."
)


class IncidentRuleError(Exception):
    """A change the rules do not allow (409), with a message for the person."""


def _now() -> datetime:
    return datetime.now(timezone.utc)


def affected_customers(db: Session, incident: Incident) -> list[int]:
    return list(
        db.scalars(
            select(Ticket.customer_id)
            .join(IncidentTicket, IncidentTicket.ticket_id == Ticket.ticket_id)
            .where(IncidentTicket.incident_id == incident.incident_id)
            .distinct()
        )
    )


def _tell_customers(db: Session, incident: Incident, message: str, kind: str) -> int:
    """One notification per affected customer for this exact text (never twice)."""
    digest = hashlib.sha1(message.encode()).hexdigest()[:12]
    sent = 0
    for customer_id in affected_customers(db, incident):
        sent += notify(
            db,
            customer_id,
            "incident_update",
            NotificationSeverity.INFO if kind == "resolved" else NotificationSeverity.WARNING,
            "Service update" if kind == "update" else "Service problem fixed",
            message,
            f"incident:{incident.incident_id}:{kind}:{digest}",
            "incident",
            incident.incident_id,
        )
    return sent


def change_status(
    db: Session, user: CurrentUser, incident: Incident, action: str, note: str | None
) -> Incident:
    target = MOVES.get((incident.status, action))
    if target is None:
        raise IncidentRuleError(f"A {incident.status.value} incident cannot be {action}ed.")
    before = incident.status
    incident.status = target
    stamp = _now()
    if action == "confirm":
        incident.confirmed_by, incident.confirmed_at = user.user_id, stamp
    elif action == "dismiss":
        incident.dismissed_by, incident.dismissed_at = user.user_id, stamp
    else:
        incident.resolved_by, incident.resolved_at = user.user_id, stamp
    audit.record(
        db,
        user,
        ACTION_AUDIT[action],
        EntityType.INCIDENT,
        incident.incident_id,
        details={"from": before.value, "to": target.value, "note": note},
    )
    db.flush()
    if action == "confirm" and incident.approved_response:
        _tell_customers(db, incident, incident.approved_response, "update")
    if action == "resolve":
        _tell_customers(db, incident, RESOLVED_MESSAGE, "resolved")
    return incident


def approve_response(db: Session, user: CurrentUser, incident: Incident, text: str) -> Incident:
    """Store the customer-facing update a person wrote or approved (from the AI draft)."""
    if incident.status not in (S.SUSPECTED, S.CONFIRMED):
        raise IncidentRuleError(f"A {incident.status.value} incident cannot get a new update.")
    incident.approved_response = text.strip()
    incident.response_approved_by, incident.response_approved_at = user.user_id, _now()
    audit.record(
        db,
        user,
        AuditAction.INCIDENT_RESPONSE_APPROVED,
        EntityType.INCIDENT,
        incident.incident_id,
        details={"edited": incident.approved_response != incident.suggested_response.strip()},
    )
    db.flush()
    if incident.status == S.CONFIRMED:  # only a confirmed incident is announced
        _tell_customers(db, incident, incident.approved_response, "update")
    return incident


def link_ticket(db: Session, user: CurrentUser, incident: Incident, ticket: Ticket) -> None:
    if incident.status not in (S.SUSPECTED, S.CONFIRMED):
        raise IncidentRuleError("Tickets can only be linked to an open incident.")
    taken = db.scalar(select(IncidentTicket).where(IncidentTicket.ticket_id == ticket.ticket_id))
    if taken:
        raise IncidentRuleError(f"{ticket.ticket_id} is already linked to {taken.incident_id}.")
    db.add(
        IncidentTicket(
            incident_id=incident.incident_id,
            ticket_id=ticket.ticket_id,
            similarity=None,
            linked_by=user.user_id,
        )
    )
    incident.ticket_count += 1
    audit.record(
        db,
        user,
        AuditAction.INCIDENT_LINKED,
        EntityType.INCIDENT,
        incident.incident_id,
        details={"by": user.user_id, "manual": True},
        ticket_id=ticket.ticket_id,
    )
    db.flush()
    if incident.status == S.CONFIRMED and incident.approved_response:
        _tell_customers(db, incident, incident.approved_response, "update")


def unlink_ticket(db: Session, user: CurrentUser, incident: Incident, ticket_id: str) -> None:
    link = db.get(IncidentTicket, (incident.incident_id, ticket_id))
    if link is None:
        raise IncidentRuleError(f"{ticket_id} is not linked to {incident.incident_id}.")
    db.delete(link)
    incident.ticket_count = max(0, incident.ticket_count - 1)
    audit.record(
        db,
        user,
        AuditAction.INCIDENT_LINKED,
        EntityType.INCIDENT,
        incident.incident_id,
        details={"by": user.user_id, "unlinked": True},
        ticket_id=ticket_id,
    )
    db.flush()


def incident_for_ticket(db: Session, ticket_id: str) -> Incident | None:
    return db.scalar(
        select(Incident)
        .join(IncidentTicket, IncidentTicket.incident_id == Incident.incident_id)
        .where(IncidentTicket.ticket_id == ticket_id)
    )


def update_for_message(
    db: Session, text: str, customer_id: int | None = None, embedder=None
) -> Incident | None:
    """For Penny: a CONFIRMED incident with an APPROVED update that this message is about.

    Matched by meaning (the message's embedding vs. the incident's), or because the
    customer's own ticket is linked to it. Suspected incidents are never returned, and no
    embedding is made unless such an incident exists."""
    from app.core.config import get_settings
    from app.services import incident_engine

    open_updates = list(
        db.scalars(
            select(Incident).where(
                Incident.status == S.CONFIRMED, Incident.approved_response.is_not(None)
            )
        )
    )
    if not open_updates:
        return None
    if customer_id is not None:
        for incident in open_updates:
            if customer_id in affected_customers(db, incident):
                return incident
    embedder = embedder or incident_engine.get_embedder()
    vector = incident_engine._unit(embedder.embed([text])[0])
    threshold = get_settings().incident_similarity
    best, best_score = None, threshold
    for incident in open_updates:
        if incident.embedding_model != embedder.model_id:
            continue
        score = float(np.dot(vector, incident_engine._unit(incident.centroid)))
        if score >= best_score:
            best, best_score = incident, score
    return best
