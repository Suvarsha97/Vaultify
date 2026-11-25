"""Proactive financial alerts: fixed rules that compare upcoming (simulated) payments with
the available balance. No AI decides anything here.

    shortfall     payments due in the next 7 days > available balance        (critical)
    bill_due      a payment due within 3 days                                 (warning)
    low_balance   available balance below ₹5,000                              (warning)
    card_expiring a card expires within 60 days                               (info)

Each alert has a dedupe key, so running the check again (it runs whenever the customer
opens their notifications, asks Penny about payments, or the command below runs) never
creates the same alert twice. Held money cannot pay a bill, so every check uses the
AVAILABLE balance, not the total balance.

Run for every customer (e.g. once a day):
    python -m app.services.financial_monitor
"""

import hashlib
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.enums import AccountStatus, CardStatus, NotificationSeverity, PaymentFrequency
from app.db.models import BankAccount, Card, CustomerProfile, ScheduledPayment
from app.services.customer_notifications import notify
from app.services.penny_profile import inr
from app.services.profiles.payments import add_month, ensure_payments

WINDOW_DAYS = 7
DUE_SOON_DAYS = 3
LOW_BALANCE = Decimal("5000")
EXPIRY_NOTICE_DAYS = 60


@dataclass
class Outlook:
    """The money picture for the next WINDOW_DAYS (also used by Penny)."""

    available: Decimal
    due: list[ScheduledPayment]
    total_due: Decimal

    @property
    def shortfall(self) -> Decimal:
        return max(Decimal(0), self.total_due - self.available)


def _short(value: date) -> str:
    return value.strftime("%d %b").lstrip("0")


def roll_forward(db: Session, customer_id: int, today: date) -> None:
    """Monthly payments whose date has passed move to next month (simulated auto-pay)."""
    for payment in db.scalars(
        select(ScheduledPayment).where(
            ScheduledPayment.customer_id == customer_id,
            ScheduledPayment.frequency == PaymentFrequency.MONTHLY,
            ScheduledPayment.due_date < today,
        )
    ):
        while payment.due_date < today:
            payment.due_date = add_month(payment.due_date)


def upcoming(db: Session, customer_id: int, today: date, days: int) -> list[ScheduledPayment]:
    return list(
        db.scalars(
            select(ScheduledPayment)
            .where(
                ScheduledPayment.customer_id == customer_id,
                ScheduledPayment.due_date >= today,
                ScheduledPayment.due_date <= today + timedelta(days=days),
            )
            .order_by(ScheduledPayment.due_date, ScheduledPayment.payment_id)
        )
    )


def outlook(db: Session, customer_id: int, today: date | None = None) -> Outlook:
    today = today or date.today()
    available = sum(
        (
            a.available_balance
            for a in db.scalars(
                select(BankAccount).where(
                    BankAccount.customer_id == customer_id,
                    BankAccount.status == AccountStatus.ACTIVE,
                )
            )
        ),
        Decimal(0),
    )
    due = upcoming(db, customer_id, today, WINDOW_DAYS)
    return Outlook(available, due, sum((p.amount for p in due), Decimal(0)))


def check(db: Session, customer_id: int, today: date | None = None) -> int:
    """Create any new alerts for this customer; returns how many. The caller commits."""
    today = today or date.today()
    if db.get(CustomerProfile, customer_id) is None:
        return 0
    ensure_payments(db, customer_id, today)
    roll_forward(db, customer_id, today)
    db.flush()
    created = 0
    view = outlook(db, customer_id, today)

    if view.due and view.shortfall > 0:
        first = view.due[0].due_date
        items = ", ".join(f"{p.payee} {inr(p.amount)} on {_short(p.due_date)}" for p in view.due)
        fingerprint = ",".join(f"{p.payment_id}@{p.due_date}" for p in view.due)
        key = "shortfall:" + hashlib.sha1(fingerprint.encode()).hexdigest()[:16]
        created += notify(
            db,
            customer_id,
            "shortfall",
            NotificationSeverity.CRITICAL,
            "Possible shortfall in the next 7 days",
            f"{inr(view.total_due)} is due in the next 7 days ({items}), but your available "
            f"balance is {inr(view.available)}. Add at least {inr(view.shortfall)} before "
            f"{_short(first)} so these payments don't fail.",
            key,
            "payment",
            view.due[0].payment_id,
        )

    for p in upcoming(db, customer_id, today, DUE_SOON_DAYS):
        when = "today" if p.due_date == today else f"on {_short(p.due_date)}"
        created += notify(
            db,
            customer_id,
            "bill_due",
            NotificationSeverity.WARNING,
            f"{p.payee} due {when}",
            f"{inr(p.amount)} to {p.payee} is due {when}. Make sure your account has enough "
            "available balance.",
            f"due:{p.payment_id}:{p.due_date}",
            "payment",
            p.payment_id,
        )

    if view.available < LOW_BALANCE:
        created += notify(
            db,
            customer_id,
            "low_balance",
            NotificationSeverity.WARNING,
            "Low available balance",
            f"Your available balance is {inr(view.available)}, below {inr(LOW_BALANCE)}.",
            f"low_balance:{today:%Y-%m}",
        )

    for card in db.scalars(
        select(Card).where(Card.customer_id == customer_id, Card.status == CardStatus.ACTIVE)
    ):
        last_day = add_month(date(card.expiry_year, card.expiry_month, 1)) - timedelta(days=1)
        if today <= last_day <= today + timedelta(days=EXPIRY_NOTICE_DAYS):
            created += notify(
                db,
                customer_id,
                "card_expiring",
                NotificationSeverity.INFO,
                f"Your {card.product.name} expires soon",
                f"Your {card.product.name} is valid until {card.expiry_month:02d}/"
                f"{card.expiry_year}. A replacement is sent automatically (simulated).",
                f"card_expiring:{card.card_id}:{card.expiry_year}-{card.expiry_month:02d}",
                "card",
                card.card_id,
            )
    return created


def main() -> None:
    from app.db.session import SessionLocal

    total = 0
    with SessionLocal() as db:
        ids = db.scalars(select(CustomerProfile.customer_id)).all()
        for customer_id in ids:
            total += check(db, customer_id)
            db.commit()
    print(f"Checked {len(ids)} customer(s); created {total} new alert(s).")


if __name__ == "__main__":
    main()
