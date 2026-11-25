"""For demos: give one customer an upcoming payment larger than their available balance,
so a "Possible shortfall" alert appears (all simulated). Then run the check at once.

Run from the backend folder:
    python -m app.services.demo_alerts priya.menon.demo@gmail.com
"""

import sys
from datetime import date, timedelta
from decimal import Decimal

from sqlalchemy import func, select

from app.db.enums import PaymentCategory, PaymentFrequency
from app.db.models import BankAccount, Customer, ScheduledPayment
from app.db.session import SessionLocal
from app.services import financial_monitor
from app.services.penny_profile import inr
from app.services.profiles import ensure_profile


def main(email: str) -> None:
    with SessionLocal() as db:
        customer = db.scalar(select(Customer).where(func.lower(Customer.email) == email.lower()))
        if customer is None or not customer.email_verified:
            raise SystemExit(f"No verified customer with the email {email}.")
        ensure_profile(db, customer)
        account = db.scalar(
            select(BankAccount).where(BankAccount.customer_id == customer.customer_id)
        )
        financial_monitor.check(db, customer.customer_id)  # existing payments first
        view = financial_monitor.outlook(db, customer.customer_id)
        amount = (view.available - view.total_due + Decimal(5000)).quantize(Decimal("1"))
        amount = max(amount, Decimal(5000))
        due = date.today() + timedelta(days=3)
        db.add(
            ScheduledPayment(
                customer_id=customer.customer_id,
                account_id=account.account_id,
                payee="Car loan EMI (demo)",
                category=PaymentCategory.EMI,
                amount=amount,
                due_date=due,
                frequency=PaymentFrequency.ONCE,
            )
        )
        db.flush()
        created = financial_monitor.check(db, customer.customer_id)
        db.commit()
    print(
        f"Added a demo payment of {inr(amount)} due on {due:%d %b} for {email}; "
        f"{created} new alert(s). Sign in as this customer and open Notifications."
    )


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("Usage: python -m app.services.demo_alerts <customer email>")
    main(sys.argv[1])
