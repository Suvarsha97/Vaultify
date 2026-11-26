"""Penny's payments window: the period the customer asks about, not always 7 days."""

import calendar
from datetime import date, timedelta
from decimal import Decimal
from types import SimpleNamespace

import pytest

from app.ai.fake_provider import FakeProvider
from app.db.enums import PaymentCategory, PaymentFrequency
from app.db.models import BankAccount, ScheduledPayment
from app.schemas.chat import ChatKind
from app.services import penny
from app.services.payment_period import occurrences, period_for
from app.services.penny_profile import account_topics, inr
from app.services.profiles import ensure_profile

NOV_26 = date(2026, 11, 26)  # a Thursday


# ---------- Which dates a question is about ----------


@pytest.mark.parametrize(
    ("message", "start", "end", "label"),
    [
        (
            "How many dues do i have in the month of december?",
            date(2026, 12, 1),
            date(2026, 12, 31),
            "in December 2026",
        ),
        ("Bills in Dec?", date(2026, 12, 1), date(2026, 12, 31), "in December 2026"),
        ("payments in january", date(2027, 1, 1), date(2027, 1, 31), "in January 2027"),
        (
            "What is due in November?",
            NOV_26,
            date(2026, 11, 30),
            "for the rest of November 2026",
        ),
        (
            "what do I have to pay this month",
            NOV_26,
            date(2026, 11, 30),
            "for the rest of November 2026",
        ),
        ("any bills next month?", date(2026, 12, 1), date(2026, 12, 31), "in December 2026"),
        ("payments in the next 30 days", NOV_26, date(2026, 12, 26), "in the next 30 days"),
        ("dues in the next 2 weeks", NOV_26, date(2026, 12, 10), "in the next 14 days"),
        ("payments for the next 3 months", NOV_26, date(2027, 2, 26), "in the next 3 months"),
        ("What payments are due this week?", NOV_26, date(2026, 12, 3), "in the next 7 days"),
        ("Do I have any upcoming payments?", NOV_26, date(2026, 12, 3), "in the next 7 days"),
        ("May I know my upcoming payments?", NOV_26, date(2026, 12, 3), "in the next 7 days"),
        ("payments in may", date(2027, 5, 1), date(2027, 5, 31), "in May 2027"),
        ("anything due tomorrow?", date(2026, 11, 27), date(2026, 11, 27), "tomorrow"),
        (
            "bills next week",
            date(2026, 11, 30),
            date(2026, 12, 6),
            "next week (30 Nov - 6 Dec)",
        ),
    ],
)
def test_the_period_comes_from_the_question(message, start, end, label):
    period = period_for(message, NOV_26)
    assert (period.start, period.end, period.label) == (start, end, label)
    assert not period.past


def test_a_past_month_with_a_year_is_marked_past():
    assert period_for("dues in March 2026", NOV_26).past


def test_periods_never_run_past_a_year():
    period = period_for("payments in the next 900 days", NOV_26)
    assert period.end == NOV_26 + timedelta(days=366)


# ---------- Monthly payments repeat across the period ----------


def _payment(due: date, monthly: bool = True):
    frequency = PaymentFrequency.MONTHLY if monthly else PaymentFrequency.ONCE
    return SimpleNamespace(due_date=due, frequency=frequency)


def test_a_monthly_payment_is_counted_in_every_month_of_the_period():
    period = period_for("payments in the next 3 months", NOV_26)
    rent = _payment(date(2026, 12, 5))
    assert occurrences(rent, period, NOV_26) == [
        date(2026, 12, 5),
        date(2027, 1, 5),
        date(2027, 2, 5),
    ]


def test_a_monthly_payment_already_paid_this_month_shows_next_month():
    december = period_for("dues in december", NOV_26)
    paid = _payment(date(2026, 11, 5))  # not yet rolled forward in the database
    assert occurrences(paid, december, NOV_26) == [date(2026, 12, 5)]


def test_a_one_off_payment_appears_once_and_only_in_its_period():
    once = _payment(date(2026, 12, 20), monthly=False)
    december = period_for("dues in december", NOV_26)
    assert occurrences(once, december, NOV_26) == [date(2026, 12, 20)]
    assert occurrences(once, period_for("dues in january", NOV_26), NOV_26) == []


def test_day_31_falls_on_the_last_day_of_shorter_months():
    period = period_for("payments in the next 3 months", date(2027, 1, 1))
    bill = _payment(date(2027, 1, 31))
    assert occurrences(bill, period, date(2027, 1, 1)) == [
        date(2027, 1, 31),
        date(2027, 2, 28),
        date(2027, 3, 31),
    ]


# ---------- Penny recognises the question ----------


@pytest.mark.parametrize(
    "message",
    [
        "How many dues do i have in the month of december?",
        "What do I have to pay next month?",
        "my bills in january",
    ],
)
def test_dues_questions_are_about_my_payments(message):
    assert "payments" in account_topics(message)


def test_general_payment_questions_stay_general():
    assert "payments" not in account_topics("How do I make payments with UPI?")
    assert "payments" not in account_topics("What are dues on a credit card?")


# ---------- Penny's answer, from the customer's own payments ----------


@pytest.fixture
def me(db_session, customer):
    ensure_profile(db_session, customer)
    return customer


def _next_month() -> tuple[int, int]:
    today = date.today()
    return (today.year + 1, 1) if today.month == 12 else (today.year, today.month + 1)


def _only_payments(db, customer, *payments):
    """Replace the customer's payments with known ones: (payee, amount, due date)."""
    account = db.query(BankAccount).filter_by(customer_id=customer.customer_id).one()
    for p in db.query(ScheduledPayment).filter_by(customer_id=customer.customer_id):
        db.delete(p)
    for payee, amount, due in payments:
        db.add(
            ScheduledPayment(
                customer_id=customer.customer_id,
                account_id=account.account_id,
                payee=payee,
                category=PaymentCategory.RENT,
                amount=Decimal(amount),
                due_date=due,
                frequency=PaymentFrequency.MONTHLY,
            )
        )
    account.balance = account.available_balance = Decimal(100000)
    db.flush()


def _ask(db, customer, message):
    return penny.reply(db, message, "Asha", FakeProvider(), customer_id=customer.customer_id)


def test_penny_lists_the_dues_in_the_month_asked_about(db_session, me):
    year, month = _next_month()
    _only_payments(
        db_session,
        me,
        ("House rent", 15000, date(year, month, 5)),
        ("Electricity bill", 2100, date(year, month, 14)),
    )
    name = calendar.month_name[month]
    reply = _ask(db_session, me, f"How many dues do I have in the month of {name}?")
    assert reply.kind == ChatKind.ACCOUNT_QUERY
    assert f"In {name} {year} you have 2 payments due" in reply.reply
    assert inr(Decimal(17100)) in reply.reply
    assert "House rent" in reply.reply and "Electricity bill" in reply.reply


def test_penny_looks_beyond_7_days_when_asked(db_session, me):
    later = date.today() + timedelta(days=20)
    _only_payments(db_session, me, ("CloudDrive plan", 499, later))
    default = _ask(db_session, me, "Do I have any upcoming payments?")
    assert "no scheduled payments in the next 7 days" in default.reply
    reply = _ask(db_session, me, "What payments do I have in the next 30 days?")
    assert "In the next 30 days you have 1 payment due" in reply.reply
    assert "CloudDrive plan" in reply.reply


def test_penny_counts_a_monthly_payment_once_per_month(db_session, me):
    _only_payments(db_session, me, ("House rent", 15000, date.today() + timedelta(days=3)))
    reply = _ask(db_session, me, "What are my payments for the next 3 months?")
    assert "House rent " + inr(Decimal(15000)) + " \u00d7 3" in reply.reply
    assert inr(Decimal(45000)) in reply.reply
