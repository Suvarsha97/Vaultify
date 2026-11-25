"""Notifications in the customer portal (financial alerts, card changes, service updates).

    notify(db, customer_id, "shortfall", "warning", "Possible shortfall", "...",
           dedupe_key="shortfall:payment-41:2026-12-01")

The same dedupe_key for the same customer is stored only once, so checks can run as often
as needed without ever creating duplicate alerts.
"""

from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.db.enums import NotificationSeverity
from app.db.models import Notification


def notify(
    db: Session,
    customer_id: int,
    kind: str,
    severity: NotificationSeverity | str,
    title: str,
    message: str,
    dedupe_key: str,
    related_type: str | None = None,
    related_id: str | int | None = None,
) -> bool:
    """Store a notification unless this customer already has one with this key.

    Returns True if it was new. Safe when two requests do it at the same moment (the
    database's unique rule decides). The caller commits."""
    statement = (
        insert(Notification)
        .values(
            customer_id=customer_id,
            kind=kind,
            severity=NotificationSeverity(severity).value,
            title=title[:160],
            message=message,
            dedupe_key=dedupe_key[:120],
            related_type=related_type,
            related_id=str(related_id) if related_id is not None else None,
        )
        .on_conflict_do_nothing(index_elements=["customer_id", "dedupe_key"])
        .returning(Notification.notification_id)
    )
    return db.execute(statement).scalar_one_or_none() is not None


def for_customer(db: Session, customer_id: int, limit: int = 50) -> list[Notification]:
    return list(
        db.scalars(
            select(Notification)
            .where(Notification.customer_id == customer_id)
            .order_by(Notification.created_at.desc(), Notification.notification_id.desc())
            .limit(limit)
        )
    )


def mark_read(db: Session, customer_id: int, notification_id: int) -> Notification | None:
    """Mark one of this customer's notifications as read (None if it is not theirs)."""
    note = db.get(Notification, notification_id)
    if note is None or note.customer_id != customer_id:
        return None
    if note.read_at is None:
        note.read_at = datetime.now(timezone.utc)
    return note
