"""The signed-in customer's own data. The customer always comes from the sign-in token:
no route here accepts a customer ID, so nobody can ask for someone else's data."""

from datetime import date
from typing import Annotated

from fastapi import APIRouter, HTTPException, status

from app.api.deps import CurrentUser, DbSession
from app.core.permissions import require
from app.db.enums import AuditAction, EntityType
from app.db.models import Customer
from app.schemas.me import (
    AccountOut,
    CardOut,
    NotificationList,
    NotificationOut,
    PaymentOut,
    ProfileOut,
    ProfileUpdate,
)
from app.services import audit, customer_notifications, financial_monitor
from app.services.profiles import ensure_profile
from app.services.profiles.generator import accounts_of, cards_of

router = APIRouter(prefix="/me", tags=["me"])

Me = Annotated[CurrentUser, require("notifications.view_own")]
ProfileOwner = Annotated[CurrentUser, require("profile.view_own")]


@router.get("/notifications", response_model=NotificationList)
def my_notifications(user: Me, db: DbSession) -> NotificationList:
    """The customer's alerts, after checking for new ones (fixed rules, no duplicates)."""
    financial_monitor.check(db, user.customer_id)
    db.commit()
    items = customer_notifications.for_customer(db, user.customer_id)
    return NotificationList(
        items=[NotificationOut.model_validate(n) for n in items],
        unread=sum(1 for n in items if n.read_at is None),
    )


@router.post("/notifications/{notification_id}/read", response_model=NotificationOut)
def read_notification(notification_id: int, user: Me, db: DbSession) -> NotificationOut:
    note = customer_notifications.mark_read(db, user.customer_id, notification_id)
    if note is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Notification not found")
    db.commit()
    return NotificationOut.model_validate(note)


# ---------------------------------------------------------------------------
# Profile: personal details, accounts and cards (simulated demo data)
# ---------------------------------------------------------------------------
def _profile_out(db, customer: Customer) -> ProfileOut:
    profile = ensure_profile(db, customer)  # created once, the first time it is needed
    accounts = accounts_of(db, customer.customer_id)
    cards = cards_of(db, customer.customer_id)
    financial_monitor.check(db, customer.customer_id)  # also rolls monthly payments forward
    payments = financial_monitor.upcoming(db, customer.customer_id, date.today(), 30)
    db.commit()  # keeps any card that just turned "expired"
    return ProfileOut(
        customer_number=profile.customer_number,
        full_name=customer.full_name,
        email=customer.email,
        phone=profile.phone,
        date_of_birth=profile.date_of_birth,
        address_line=profile.address_line,
        city=profile.city,
        state=profile.state,
        pincode=profile.pincode,
        occupation=profile.occupation,
        accounts=[
            AccountOut(
                account_id=a.account_id,
                account_type=a.account_type.value,
                masked_number=f"XXXX XXXX {a.number_last4}",
                ifsc=a.ifsc,
                branch_name=a.branch_name,
                balance=a.balance,
                available_balance=a.available_balance,
                opened_on=a.opened_on,
                status=a.status.value,
            )
            for a in accounts
        ],
        cards=[
            CardOut(
                card_id=c.card_id,
                product_code=c.product_code,
                name=c.product.name,
                kind=c.product.kind.value,
                tier=c.product.tier.value,
                network=c.product.network.value,
                masked_number=f"•••• •••• •••• {c.last4}",
                cardholder_name=c.cardholder_name,
                expiry=f"{c.expiry_month:02d}/{c.expiry_year % 100:02d}",
                status=c.status.value,
                credit_limit=c.credit_limit,
                available_credit=c.available_credit,
                billing_cycle_day=c.billing_cycle_day,
                payment_due_day=c.payment_due_day,
                benefits=list(c.product.benefits or []),
            )
            for c in cards
        ],
        payments=[
            PaymentOut(
                payment_id=p.payment_id,
                payee=p.payee,
                category=p.category.value,
                amount=p.amount,
                due_date=p.due_date,
                frequency=p.frequency.value,
            )
            for p in payments
        ],
    )


@router.get("/profile", response_model=ProfileOut)
def my_profile(user: ProfileOwner, db: DbSession) -> ProfileOut:
    """The signed-in customer's profile, accounts and cards (always the same data)."""
    return _profile_out(db, db.get(Customer, user.customer_id))


@router.patch("/profile", response_model=ProfileOut)
def update_my_profile(body: ProfileUpdate, user: ProfileOwner, db: DbSession) -> ProfileOut:
    """Change phone or address. Name and email come from registration and stay as they are."""
    customer = db.get(Customer, user.customer_id)
    profile = ensure_profile(db, customer)
    changes = {
        field: value
        for field, value in body.model_dump(exclude_none=True).items()
        if getattr(profile, field) != value
    }
    for field, value in changes.items():
        setattr(profile, field, value)
    if changes:
        audit.record(
            db,
            user,
            AuditAction.PROFILE_UPDATED,
            EntityType.CUSTOMER,
            customer.customer_id,
            details={"fields": sorted(changes)},  # which fields, never the values
        )
    db.commit()
    return _profile_out(db, customer)


@router.post("/notifications/read-all", response_model=NotificationList)
def read_all_notifications(user: Me, db: DbSession) -> NotificationList:
    for note in customer_notifications.for_customer(db, user.customer_id, limit=200):
        customer_notifications.mark_read(db, user.customer_id, note.notification_id)
    db.commit()
    items = customer_notifications.for_customer(db, user.customer_id)
    return NotificationList(items=[NotificationOut.model_validate(n) for n in items], unread=0)
