"""The card catalog: every card a customer can hold, with fixed, realistic benefits.

Benefits are written here once, never generated: the AI (Phase 2) may only choose among
these product codes. ensure_catalog() writes the catalog into PostgreSQL and is safe to
run any number of times.
"""

from decimal import Decimal

from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.db.models import CardProduct

CATALOG = [
    {
        "product_code": "DEBIT_CLASSIC",
        "name": "Classic Debit Card",
        "kind": "debit",
        "tier": "classic",
        "network": "rupay",
        "annual_fee": 0,
        "benefits": [
            "ATM withdrawals and POS payments across India",
            "Online and contactless payments",
            "SMS alert for every transaction",
        ],
    },
    {
        "product_code": "DEBIT_GOLD",
        "name": "Gold Debit Card",
        "kind": "debit",
        "tier": "gold",
        "network": "mastercard",
        "annual_fee": 299,
        "benefits": [
            "1 reward point for every ₹200 spent",
            "Shopping offers with partner retailers",
            "Higher daily ATM and purchase limits than Classic",
        ],
    },
    {
        "product_code": "DEBIT_PLATINUM",
        "name": "Platinum Debit Card",
        "kind": "debit",
        "tier": "platinum",
        "network": "visa",
        "annual_fee": 599,
        "benefits": [
            "2 complimentary domestic airport lounge visits per quarter",
            "2 reward points for every ₹200 spent",
            "Highest daily ATM and purchase limits",
            "Accidental insurance cover (simulated)",
        ],
    },
    {
        "product_code": "CREDIT_CLASSIC",
        "name": "Classic Credit Card",
        "kind": "credit",
        "tier": "classic",
        "network": "rupay",
        "annual_fee": 0,
        "min_limit": 25000,
        "max_limit": 75000,
        "benefits": [
            "Up to 45 days interest-free credit",
            "1% fuel surcharge waiver",
            "Convert large purchases to EMIs",
        ],
    },
    {
        "product_code": "CREDIT_GOLD",
        "name": "Gold Credit Card",
        "kind": "credit",
        "tier": "gold",
        "network": "mastercard",
        "annual_fee": 999,
        "min_limit": 75000,
        "max_limit": 200000,
        "benefits": [
            "2 reward points for every ₹150 spent",
            "Dining and shopping discounts with partners",
            "Up to 50 days interest-free credit",
        ],
    },
    {
        "product_code": "CREDIT_PLATINUM",
        "name": "Platinum Credit Card",
        "kind": "credit",
        "tier": "platinum",
        "network": "visa",
        "annual_fee": 2499,
        "min_limit": 200000,
        "max_limit": 500000,
        "benefits": [
            "4 complimentary domestic airport lounge visits per quarter",
            "Travel insurance cover (simulated)",
            "Lower foreign currency mark-up (2%)",
            "3 reward points for every ₹150 spent",
        ],
    },
    {
        "product_code": "CREDIT_PREMIUM",
        "name": "Premium Credit Card",
        "kind": "credit",
        "tier": "premium",
        "network": "visa",
        "annual_fee": 9999,
        "min_limit": 500000,
        "max_limit": 1500000,
        "benefits": [
            "Unlimited domestic and international lounge access",
            "24x7 concierge service",
            "Complimentary golf rounds",
            "5 reward points for every ₹150 spent",
            "Lowest foreign currency mark-up (1.5%)",
        ],
    },
]

BY_CODE = {item["product_code"]: item for item in CATALOG}
DEBIT_CODES = [p["product_code"] for p in CATALOG if p["kind"] == "debit"]
CREDIT_CODES = [p["product_code"] for p in CATALOG if p["kind"] == "credit"]


def ensure_catalog(db: Session) -> None:
    """Write (or refresh) every catalog product. Idempotent; the caller commits."""
    for item in CATALOG:
        values = {
            **item,
            "annual_fee": Decimal(item["annual_fee"]),
            "min_limit": Decimal(item["min_limit"]) if item.get("min_limit") else None,
            "max_limit": Decimal(item["max_limit"]) if item.get("max_limit") else None,
        }
        statement = insert(CardProduct).values(**values)
        db.execute(
            statement.on_conflict_do_update(
                index_elements=["product_code"],
                set_={k: statement.excluded[k] for k in values if k != "product_code"},
            )
        )
