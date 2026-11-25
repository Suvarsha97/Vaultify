"""The signed-in customer's own data. The customer always comes from the sign-in token:
no route here accepts a customer ID, so nobody can ask for someone else's data."""

from typing import Annotated

from fastapi import APIRouter, HTTPException, status

from app.api.deps import CurrentUser, DbSession
from app.core.permissions import require
from app.schemas.me import NotificationList, NotificationOut
from app.services import customer_notifications

router = APIRouter(prefix="/me", tags=["me"])

Customer = Annotated[CurrentUser, require("notifications.view_own")]


@router.get("/notifications", response_model=NotificationList)
def my_notifications(user: Customer, db: DbSession) -> NotificationList:
    items = customer_notifications.for_customer(db, user.customer_id)
    return NotificationList(
        items=[NotificationOut.model_validate(n) for n in items],
        unread=sum(1 for n in items if n.read_at is None),
    )


@router.post("/notifications/{notification_id}/read", response_model=NotificationOut)
def read_notification(notification_id: int, user: Customer, db: DbSession) -> NotificationOut:
    note = customer_notifications.mark_read(db, user.customer_id, notification_id)
    if note is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Notification not found")
    db.commit()
    return NotificationOut.model_validate(note)
