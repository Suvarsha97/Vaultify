"""Simulated scheduled payments for a customer: card bills, EMI, rent, utilities...

Created by fixed rules (no AI), repeatable per customer, and consistent with the rest of
the profile: a credit card bill equals the credit already used on that card. They are
what the financial monitor compares with the available balance.
"""

import calendar
import random
from datetime import date, timedelta
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.enums import IncomeBand, PaymentCategory, PaymentFrequency
from app.db.models import BankAccount, Card, CustomerProfile, ScheduledPayment

M = PaymentFrequency.MONTHLY


def next_on_day(today: date, day: int) -> date:
    """The next date (after today) that falls on this day of the month (1-28)."""
    this_month = today.replace(day=day)
    if this_month > today:
        return this_month
    year, month = (today.year + 1, 1) if today.month == 12 else (today.year, today.month + 1)
    return date(year, month, day)


def add_month(value: date) -> date:
    year, month = (value.year + 1, 1) if value.month == 12 else (value.year, value.month + 1)
    return date(year, month, min(value.day, calendar.monthrange(year, month)[1]))


def _rupees(rng: random.Random, low: int, high: int, step: int = 50) -> Decimal:
    return Decimal(rng.randrange(low, high + 1, step))


def build_payments(
    profile: CustomerProfile, account: BankAccount, cards: list[Card], today: date
) -> list[ScheduledPayment]:
    """The customer's scheduled payments (not yet saved)."""
    rng = random.Random(f"vaultify-payments-{profile.customer_id}")
    band = profile.income_band
    payments: list[ScheduledPayment] = []

    def add(payee, category, amount, due, frequency=M, card=None):
        payments.append(
            ScheduledPayment(
                customer_id=profile.customer_id,
                account_id=account.account_id,
                card_id=card.card_id if card else None,
                payee=payee,
                category=category,
                amount=amount,
                due_date=due,
                frequency=frequency,
            )
        )

    for card in cards:  # a credit card bill is the credit already used
        if card.credit_limit is not None and card.available_credit < card.credit_limit:
            used = card.credit_limit - card.available_credit
            add(
                f"{card.product.name} bill",
                PaymentCategory.CARD_BILL,
                used,
                next_on_day(today, card.payment_due_day),
                card=card,
            )
    rent = {IncomeBand.LOW: (6000, 15000, 0.6), IncomeBand.MEDIUM: (15000, 40000, 0.4)}
    if band in rent and rng.random() < rent[band][2]:
        add(
            "House rent",
            PaymentCategory.RENT,
            _rupees(rng, *rent[band][:2], 500),
            next_on_day(today, 5),
        )
    emi = {IncomeBand.MEDIUM: (5000, 25000, 0.4), IncomeBand.HIGH: (20000, 90000, 0.5)}
    if band in emi and rng.random() < emi[band][2]:
        add(
            "Vaultify loan EMI",
            PaymentCategory.EMI,
            _rupees(rng, *emi[band][:2], 500),
            next_on_day(today, 10),
        )
    scale = {IncomeBand.LOW: 1500, IncomeBand.MEDIUM: 3000, IncomeBand.HIGH: 4500}[band]
    add(
        "Electricity bill",
        PaymentCategory.UTILITY,
        _rupees(rng, 500, scale),
        today + timedelta(days=rng.randint(2, 20)),
    )
    add(
        rng.choice(["StreamPlus subscription", "MusicBox subscription", "CloudDrive plan"]),
        PaymentCategory.SUBSCRIPTION,
        Decimal(rng.choice([149, 199, 299, 499, 649])),
        today + timedelta(days=rng.randint(1, 28)),
    )
    if band == IncomeBand.HIGH and rng.random() < 0.5:
        add(
            "Health insurance premium",
            PaymentCategory.INSURANCE,
            _rupees(rng, 8000, 30000, 500),
            today + timedelta(days=rng.randint(10, 60)),
            PaymentFrequency.ONCE,
        )
    return payments


def ensure_payments(db: Session, customer_id: int, today: date | None = None) -> None:
    """Create the scheduled payments once, for customers whose profile has none yet
    (profiles made before financial alerts existed). The caller commits."""
    exists = db.scalar(
        select(ScheduledPayment.payment_id).where(ScheduledPayment.customer_id == customer_id)
    )
    profile = db.get(CustomerProfile, customer_id)
    if exists or profile is None:
        return
    account = db.scalar(select(BankAccount).where(BankAccount.customer_id == customer_id))
    if account is None:
        return
    cards = list(db.scalars(select(Card).where(Card.customer_id == customer_id)))
    for payment in build_payments(profile, account, cards, today or date.today()):
        db.add(payment)
    db.flush()
