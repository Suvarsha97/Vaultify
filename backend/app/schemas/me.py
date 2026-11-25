"""Shapes for the signed-in customer's own data (/me)."""

import re
from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field, field_validator


class NotificationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    notification_id: int
    kind: str
    severity: str
    title: str
    message: str
    related_type: str | None
    related_id: str | None
    read_at: datetime | None
    created_at: datetime


class NotificationList(BaseModel):
    items: list[NotificationOut]
    unread: int


# ---------- Profile (simulated demo banking data) ----------
DEMO_NOTICE = "Simulated demo data for the Vaultify capstone. Not a real bank account."


class AccountOut(BaseModel):
    account_id: int
    account_type: str
    masked_number: str  # e.g. "XXXX XXXX 4821": the full number is never stored
    ifsc: str
    branch_name: str
    balance: Decimal
    available_balance: Decimal
    opened_on: date
    status: str


class CardOut(BaseModel):
    card_id: int
    product_code: str
    name: str  # e.g. "Platinum Credit Card"
    kind: str  # debit | credit
    tier: str
    network: str
    masked_number: str  # e.g. "•••• •••• •••• 4821"
    cardholder_name: str
    expiry: str  # MM/YY
    status: str
    credit_limit: Decimal | None
    available_credit: Decimal | None
    billing_cycle_day: int | None
    payment_due_day: int | None
    benefits: list[str]


class PaymentOut(BaseModel):
    payment_id: int
    payee: str
    category: str
    amount: Decimal
    due_date: date
    frequency: str


class ProfileOut(BaseModel):
    customer_number: str
    full_name: str  # from registration
    email: str  # from registration
    phone: str
    date_of_birth: date
    address_line: str
    city: str
    state: str
    pincode: str
    occupation: str
    accounts: list[AccountOut]
    cards: list[CardOut]
    payments: list[PaymentOut] = []  # scheduled payments in the next 30 days
    simulated: bool = True
    notice: str = DEMO_NOTICE


class ProfileUpdate(BaseModel):
    """What a customer may change. Name and email come from registration and cannot be
    changed here; anything else sent is refused."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    phone: str | None = None
    address_line: str | None = Field(default=None, min_length=3, max_length=160)
    city: str | None = Field(default=None, min_length=2, max_length=60)
    state: str | None = Field(default=None, min_length=2, max_length=60)
    pincode: str | None = Field(default=None, pattern=r"^[1-9]\d{5}$")

    @field_validator("phone")
    @classmethod
    def mobile_format(cls, value: str | None) -> str | None:
        if value is None:
            return value
        digits = re.sub(r"[\s-]", "", value).removeprefix("+91")
        if not re.fullmatch(r"[6-9]\d{9}", digits):
            raise ValueError("Enter a 10-digit Indian mobile number")
        return digits
