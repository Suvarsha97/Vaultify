"""Create a customer's simulated banking profile exactly once, and keep it.

    persona (AI, checked; or the rules)  ->  numbers by the rules  ->  saved

The numbers (balances, limits, dates, IFSC, last 4 digits) always come from these rules,
never from an AI, so they are always valid. A profile is created once per customer:
the customer row is locked while it is created, and customer_id is the profile's primary
key, so even two requests at the same moment cannot create two profiles.
"""

import random
from datetime import date, timedelta
from decimal import ROUND_DOWN, Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai.provider import AIProvider
from app.core.config import get_settings
from app.db.enums import AuditAction, CardStatus, EntityType, IncomeBand, ProfileSource
from app.db.models import BankAccount, Card, Customer, CustomerProfile
from app.services import audit
from app.services.profiles.catalog import BY_CODE, ensure_catalog
from app.services.profiles.persona import CITIES, Persona, date_of_birth, rule_persona

BALANCE_RANGE = {  # rupees, by income band
    IncomeBand.LOW: (5_000, 40_000),
    IncomeBand.MEDIUM: (40_000, 300_000),
    IncomeBand.HIGH: (300_000, 2_500_000),
}


def customer_number(customer_id: int) -> str:
    return f"VLTC-{100000 + customer_id}"


def _money(value: float) -> Decimal:
    return Decimal(str(value)).quantize(Decimal("0.01"), rounding=ROUND_DOWN)


def _last4(rng: random.Random) -> str:
    return f"{rng.randint(0, 9999):04d}"


def build_profile(customer: Customer, persona: Persona, source: ProfileSource, today: date):
    """Turn a checked persona into the profile, account and card rows (not yet saved)."""
    rng = random.Random(f"vaultify-numbers-{customer.customer_id}")
    state, pin_prefix, branch, branch_code = CITIES[persona.city]
    profile = CustomerProfile(
        customer_id=customer.customer_id,
        customer_number=customer_number(customer.customer_id),
        phone=persona.phone,
        date_of_birth=date_of_birth(persona.age, rng, today),
        address_line=f"{persona.house_number}, {persona.street}",
        city=persona.city,
        state=state,
        pincode=f"{pin_prefix}{rng.randint(1, 99):03d}",
        occupation=persona.occupation,
        income_band=persona.income_band,
        generated_by=source,
    )

    low, high = BALANCE_RANGE[persona.income_band]
    balance = _money(rng.uniform(low, high))
    on_hold = _money(float(balance) * rng.uniform(0, 0.02))  # e.g. pending card payments
    account = BankAccount(
        customer_id=customer.customer_id,
        account_type=persona.account_type,
        number_last4=_last4(rng),
        ifsc=f"VLTF0{branch_code}",
        branch_name=f"Vaultify {branch} ({persona.city})",
        balance=balance,
        available_balance=balance - on_hold,
        opened_on=today - timedelta(days=rng.randint(365, 8 * 365)),
    )

    cards = [_card(customer, persona.debit_card, rng, today)]
    cards += [_card(customer, code, rng, today) for code in persona.credit_cards]
    return profile, account, cards


def _card(customer: Customer, code: str, rng: random.Random, today: date) -> Card:
    product = BY_CODE[code]
    issued = today - timedelta(days=rng.randint(30, 3 * 365))
    expiry_year = issued.year + 5  # cards are valid for 5 years
    card = Card(
        customer_id=customer.customer_id,
        product_code=code,
        last4=_last4(rng),
        cardholder_name=customer.full_name.upper()[:120],
        expiry_month=issued.month,
        expiry_year=expiry_year,
        status=CardStatus.ACTIVE,
        issued_on=issued,
    )
    if product["kind"] == "credit":
        step = 5000
        limit = rng.randrange(product["min_limit"], product["max_limit"] + 1, step)
        used = int(limit * rng.uniform(0, 0.6) / 100) * 100
        card.credit_limit = Decimal(limit)
        card.available_credit = Decimal(limit - used)
        card.billing_cycle_day = rng.randint(1, 28)
        card.payment_due_day = (card.billing_cycle_day + 17) % 28 + 1
    return card


def _default_provider() -> AIProvider | None:
    """The AI for personas: only the real Azure model (the stand-in AI is for tests)."""
    settings = get_settings()
    if not settings.profile_ai_enabled or settings.ai_provider != "azure":
        return None
    from app.ai.factory import get_provider

    return get_provider()


def ensure_profile(
    db: Session,
    customer: Customer,
    persona: Persona | None = None,
    provider: AIProvider | None = None,
    use_ai: bool = True,
) -> CustomerProfile:
    """The customer's profile, created now if this is the first time. Commits.

    The AI (if configured) suggests the persona; if it fails or breaks a rule, the rules
    create it instead. Either way the profile is created exactly once."""
    existing = db.get(CustomerProfile, customer.customer_id)
    if existing:
        return existing

    run = None
    if persona is None and use_ai:
        provider = provider or _default_provider()
        if provider is not None:
            from app.services.profiles.ai_persona import suggest_persona

            persona, run = suggest_persona(db, provider)  # asked before the lock: can be slow

    # Lock the customer row: a second request waits here, then finds the profile.
    db.execute(
        select(Customer.customer_id)
        .where(Customer.customer_id == customer.customer_id)
        .with_for_update()
    )
    existing = db.get(CustomerProfile, customer.customer_id)
    if existing:
        return existing

    ensure_catalog(db)
    source = ProfileSource.AI if persona else ProfileSource.RULES
    persona = persona or rule_persona(customer.customer_id)
    profile, account, cards = build_profile(customer, persona, source, date.today())
    if run is not None:
        db.flush()  # the AI run gets its ID
        profile.ai_run_id = run.run_id
    db.add(profile)
    db.add(account)
    db.flush()  # the account gets its ID, for the debit card
    for card in cards:
        if BY_CODE[card.product_code]["kind"] == "debit":
            card.account_id = account.account_id
        db.add(card)
    db.flush()  # the cards get their IDs, for their bills
    from app.services.profiles.payments import build_payments

    for payment in build_payments(profile, account, cards, date.today()):
        db.add(payment)
    audit.record(
        db,
        None,
        AuditAction.PROFILE_CREATED,
        EntityType.CUSTOMER,
        customer.customer_id,
        details={
            "source": source.value,
            "cards": len(cards),
            "ai_run": str(run.run_id) if run is not None else None,
        },
    )
    db.commit()
    return profile


def accounts_of(db: Session, customer_id: int) -> list[BankAccount]:
    return list(
        db.scalars(
            select(BankAccount)
            .where(BankAccount.customer_id == customer_id)
            .order_by(BankAccount.account_id)
        )
    )


def cards_of(db: Session, customer_id: int) -> list[Card]:
    """Debit cards first, then credit cards; expired cards are marked expired on the way."""
    cards = list(
        db.scalars(select(Card).where(Card.customer_id == customer_id).order_by(Card.card_id))
    )
    today = date.today()
    for card in cards:
        expired = (card.expiry_year, card.expiry_month) < (today.year, today.month)
        if expired and card.status != CardStatus.EXPIRED:
            card.status = CardStatus.EXPIRED
    cards.sort(key=lambda c: (c.product.kind.value != "debit", c.card_id))
    return cards
