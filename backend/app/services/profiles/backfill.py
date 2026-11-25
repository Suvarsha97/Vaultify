"""Create profiles for customers who registered before profiles existed. Safe to re-run:
customers who already have a profile are skipped.

Run from the backend folder:
    python -m app.services.profiles.backfill
"""

from sqlalchemy import select

from app.db.models import Customer, CustomerProfile
from app.db.session import SessionLocal
from app.services.profiles.generator import ensure_profile


def main() -> None:
    created = 0
    with SessionLocal() as db:
        missing = db.scalars(
            select(Customer)
            .outerjoin(CustomerProfile, CustomerProfile.customer_id == Customer.customer_id)
            .where(Customer.email_verified.is_(True), CustomerProfile.customer_id.is_(None))
            .order_by(Customer.customer_id)
        ).all()
        for customer in missing:
            ensure_profile(db, customer)
            created += 1
    print(f"Created {created} profile(s). Customers who already had one were not changed.")


if __name__ == "__main__":
    main()
