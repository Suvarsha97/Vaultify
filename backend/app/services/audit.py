"""Write audit entries for anything: tickets, cards, customers, incidents, staff.

    audit.record(db, actor, AuditAction.CARD_BLOCKED, EntityType.CARD, card.card_id,
                 details={"from": "active", "to": "blocked", "reason": "lost"},
                 ticket_id=ticket_id)

The entry joins the caller's transaction: it is saved together with the change it
describes (or not at all, if that change is rolled back).
"""

from sqlalchemy.orm import Session

from app.api.deps import CurrentUser
from app.db.enums import ActorType, AuditAction, EntityType
from app.db.models import AuditEvent


def actor_type_for(user: CurrentUser) -> ActorType:
    if user.kind == "customer":
        return ActorType.CUSTOMER
    return ActorType.ADMIN if user.role == "admin" else ActorType.AGENT


def record(
    db: Session,
    user: CurrentUser | None,
    action: AuditAction,
    entity_type: EntityType,
    entity_id: str | int,
    details: dict | None = None,
    ticket_id: str | None = None,
    actor_type: ActorType | None = None,
) -> AuditEvent:
    """Add one audit entry (user=None means the system did it)."""
    if entity_type == EntityType.TICKET and ticket_id is None:
        ticket_id = str(entity_id)
    event = AuditEvent(
        ticket_id=ticket_id,
        entity_type=entity_type,
        entity_id=str(entity_id),
        actor_type=actor_type or (actor_type_for(user) if user else ActorType.SYSTEM),
        actor_code=str(user.user_id) if user else "system",
        action=action,
        details=details or {},
    )
    db.add(event)
    return event
