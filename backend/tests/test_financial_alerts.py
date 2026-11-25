"""Financial alerts: scheduled payments, fixed-rule checks, no duplicates, Penny explains."""

from datetime import date, timedelta
from decimal import Decimal

import pytest

from app.ai.fake_provider import FakeProvider
from app.db.enums import PaymentCategory, PaymentFrequency
from app.db.models import BankAccount, Card, Notification, ScheduledPayment
from app.schemas.chat import ChatKind
from app.services import financial_monitor, penny
from app.services.penny_profile import inr
from app.services.profiles import ensure_profile
from app.services.profiles.payments import add_month, ensure_payments, next_on_day
from tests.conftest import login

TODAY = date.today()


@pytest.fixture
def me(db_session, customer):
    ensure_profile(db_session, customer)
    return customer


def _account(db, customer) -> BankAccount:
    return db.query(BankAccount).filter_by(customer_id=customer.customer_id).one()


def _payments(db, customer) -> list[ScheduledPayment]:
    return db.query(ScheduledPayment).filter_by(customer_id=customer.customer_id).all()


def _notes(db, customer, kind=None) -> list[Notification]:
    query = db.query(Notification).filter_by(customer_id=customer.customer_id)
    return query.filter_by(kind=kind).all() if kind else query.all()


def _only_payment(db, customer, amount, days_ahead, payee="House rent"):
    """Replace the customer's payments with one known payment (for exact checks)."""
    for p in _payments(db, customer):
        db.delete(p)
    payment = ScheduledPayment(
        customer_id=customer.customer_id,
        account_id=_account(db, customer).account_id,
        payee=payee,
        category=PaymentCategory.RENT,
        amount=Decimal(amount),
        due_date=TODAY + timedelta(days=days_ahead),
        frequency=PaymentFrequency.MONTHLY,
    )
    db.add(payment)
    db.flush()
    return payment


def _set_available(db, customer, amount):
    account = _account(db, customer)
    account.balance = account.available_balance = Decimal(amount)
    db.flush()


# ---------- Scheduled payments ----------


def test_profiles_come_with_scheduled_payments(db_session, me):
    payments = _payments(db_session, me)
    assert len(payments) >= 2 and all(p.amount > 0 for p in payments)
    assert all(p.due_date > TODAY - timedelta(days=1) for p in payments)


def test_a_card_bill_equals_the_credit_already_used(db_session, me):
    for bill in [p for p in _payments(db_session, me) if p.card_id]:
        card = db_session.get(Card, bill.card_id)
        assert bill.amount == card.credit_limit - card.available_credit


def test_older_profiles_get_payments_once(db_session, me):
    for p in _payments(db_session, me):
        db_session.delete(p)
    db_session.flush()
    ensure_payments(db_session, me.customer_id)
    count = len(_payments(db_session, me))
    ensure_payments(db_session, me.customer_id)
    assert count >= 2 and len(_payments(db_session, me)) == count


def test_dates_roll_forward_month_by_month():
    assert next_on_day(date(2026, 12, 20), 5) == date(2027, 1, 5)
    assert next_on_day(date(2026, 12, 2), 5) == date(2026, 12, 5)
    assert add_month(date(2026, 1, 31)) == date(2026, 2, 28)


def test_a_passed_monthly_payment_moves_to_next_month(db_session, me):
    payment = _only_payment(db_session, me, 9000, -3)
    financial_monitor.check(db_session, me.customer_id)
    assert payment.due_date >= TODAY and payment.due_date == add_month(TODAY - timedelta(days=3))


# ---------- Alerts (fixed rules, no duplicates) ----------


def test_a_shortfall_is_detected_against_the_available_balance(db_session, me):
    _only_payment(db_session, me, 12000, 4)
    _set_available(db_session, me, 7000)
    account = _account(db_session, me)
    account.balance = Decimal(15000)  # 8,000 on hold: held money cannot pay a bill
    db_session.flush()
    financial_monitor.check(db_session, me.customer_id)
    [alert] = _notes(db_session, me, "shortfall")
    assert alert.severity == "critical"
    assert inr(Decimal(12000)) in alert.message and inr(Decimal(5000)) in alert.message


def test_the_same_alert_is_never_created_twice(db_session, me):
    _only_payment(db_session, me, 12000, 2)
    _set_available(db_session, me, 3000)
    first = financial_monitor.check(db_session, me.customer_id)
    again = financial_monitor.check(db_session, me.customer_id)
    assert first >= 2 and again == 0  # shortfall + bill due (+ low balance); then nothing new
    assert len(_notes(db_session, me, "shortfall")) == 1


def test_no_shortfall_when_there_is_enough_money(db_session, me):
    _only_payment(db_session, me, 2000, 4)
    _set_available(db_session, me, 50000)
    financial_monitor.check(db_session, me.customer_id)
    assert _notes(db_session, me, "shortfall") == []
    assert _notes(db_session, me, "low_balance") == []


def test_bills_due_soon_and_low_balance_are_flagged(db_session, me):
    _only_payment(db_session, me, 1500, 1, payee="Electricity bill")
    _set_available(db_session, me, 4000)
    financial_monitor.check(db_session, me.customer_id)
    [due] = _notes(db_session, me, "bill_due")
    assert "Electricity bill" in due.title
    assert _notes(db_session, me, "low_balance")


def test_a_card_expiring_soon_is_flagged(db_session, me):
    card = db_session.query(Card).filter_by(customer_id=me.customer_id).first()
    soon = TODAY + timedelta(days=20)
    card.expiry_month, card.expiry_year = soon.month, soon.year
    db_session.flush()
    financial_monitor.check(db_session, me.customer_id)
    assert any(card.product.name in n.title for n in _notes(db_session, me, "card_expiring"))


# ---------- The customer's notifications ----------


def test_notifications_page_checks_and_lists_only_my_alerts(client, db_session, me):
    _only_payment(db_session, me, 99000, 2)
    _set_available(db_session, me, 1000)
    headers = login(client, "/auth/login", me.email)
    data = client.get("/me/notifications", headers=headers).json()
    kinds = {n["kind"] for n in data["items"]}
    assert {"shortfall", "bill_due", "low_balance"} <= kinds and data["unread"] >= 3
    after = client.post("/me/notifications/read-all", headers=headers).json()
    assert after["unread"] == 0


def test_my_profile_lists_upcoming_payments(client, db_session, me):
    payment = _only_payment(db_session, me, 4500, 6)
    headers = login(client, "/auth/login", me.email)
    data = client.get("/me/profile", headers=headers).json()
    assert [p["payment_id"] for p in data["payments"]] == [payment.payment_id]


def test_blocking_a_card_notifies_the_customer(client, db_session, me, admin):
    card = db_session.query(Card).filter_by(customer_id=me.customer_id).first()
    headers = login(client, "/auth/agent/login", admin.email)
    client.post(f"/admin/cards/{card.card_id}/block", json={"reason": "lost"}, headers=headers)
    [note] = _notes(db_session, me, "card_status")
    assert "blocked" in note.title and card.last4 not in note.message


# ---------- Penny explains ----------


def _due_text(days_ahead):
    return (TODAY + timedelta(days=days_ahead)).strftime("%d %b").lstrip("0")


def _ask(db, customer, message):
    return penny.reply(db, message, "Asha", FakeProvider(), customer_id=customer.customer_id)


def test_penny_lists_payments_due_and_the_shortfall(db_session, me):
    _only_payment(db_session, me, 12000, 3)
    _set_available(db_session, me, 7000)
    reply = _ask(db_session, me, "What payments are due this week?")
    assert reply.kind == ChatKind.ACCOUNT_QUERY
    assert inr(Decimal(12000)) in reply.reply and inr(Decimal(5000)) + " short" in reply.reply


def test_penny_explains_my_latest_alert(db_session, me):
    _only_payment(db_session, me, 12000, 3)
    _set_available(db_session, me, 7000)
    reply = _ask(db_session, me, "Why did I get this alert?")
    assert 'About your alert "Possible shortfall' in reply.reply  # the most important one
    named = _ask(db_session, me, "Explain my alert: House rent due on " + _due_text(3))
    assert 'About your alert "House rent due on' in named.reply  # exactly the one asked about


def test_penny_says_when_nothing_is_due(db_session, me):
    for p in _payments(db_session, me):
        db_session.delete(p)
    db_session.flush()
    reply = _ask(db_session, me, "Do I have any upcoming payments?")
    assert "no scheduled payments in the next 7 days" in reply.reply


def test_staff_and_visitors_get_no_alerts(client, agent):
    headers = login(client, "/auth/agent/login", agent.email)
    assert client.get("/me/notifications", headers=headers).status_code == 403
    assert client.get("/me/notifications").status_code == 401
