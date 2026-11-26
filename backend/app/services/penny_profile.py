"""Penny's answers about the signed-in customer's own (simulated) banking profile.

    "What's my balance?"  "Is my debit card active?"  "When does my credit card expire?"
    "Benefits of my Platinum card?"  "My credit limit?"  "Billing cycle?"  "My phone number?"
    "How many cards do I have?"  "Difference between my Gold and Platinum card?"

Rules for every answer:
  - The data always belongs to the customer in the sign-in token: the chat request carries
    no customer ID, so nobody can ask about someone else.
  - Exact facts (money, dates, statuses, counts) come from templates filled from PostgreSQL,
    never from the AI, so they cannot be invented.
  - Card and account numbers (even the last 4 digits), CVVs and PINs never appear in an
    answer; the phone number is shown masked.
  - Only explanations (comparing cards) are worded by the AI, from these facts alone.
"""

import re
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal

from sqlalchemy.orm import Session

from app.ai.provider import PolicyPassage
from app.db.enums import CardStatus
from app.db.models import BankAccount, Card, Customer, CustomerProfile
from app.services.profiles import ensure_profile
from app.services.profiles.catalog import CATALOG
from app.services.profiles.generator import accounts_of, cards_of

TOPICS = (
    "balance",
    "cards",
    "card_count",
    "card_status",
    "card_expiry",
    "card_benefits",
    "credit_limit",
    "billing_cycle",
    "phone",
    "compare_cards",
    "payments",
    "alerts",
)
PROFILE_SOURCE_ID = "MY-PROFILE"
SIGN_IN_REPLY = (
    "I can check your balance, cards and other account details once you're signed in. "
    "Please sign in and ask me again."
)

# A question about the customer's OWN details (not a general product question).
_PERSONAL = re.compile(r"\b(my|mine|i|i'm|me|mera|meri|mere|mujhe)\b")
_TOPIC_RULES = [
    ("alerts", r"\b(alerts?|notifications?|warnings?)\b|\bshortfall\b"),
    (
        "payments",
        r"\b(upcoming|next|scheduled|pending) (payments?|bills?|emis?)\b"
        r"|\b(payments?|bills?)\b.*\b(due|coming up)\b|\bemi\b",
    ),
    # Counts as "payments" only when the message is about the customer's own money:
    # "How many dues do I have in December?", "What do I have to pay next month?"
    (
        "payments_personal",
        r"\bdues?\b|\b(have to|need to|got to) pay\b"
        r"|\b(payments?|bills?|emis?)\b.*\b(this|next|coming) (month|week)\b"
        r"|\b(payments?|bills?|emis?)\b.*\b(next|coming|upcoming) \d+ "
        r"(days?|weeks?|months?)\b"
        r"|\b(payments?|bills?|emis?)\b.*\b(in|for|of|during|till|until|by) "
        r"(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\b",
    ),
    ("compare_cards", r"\b(difference between|compare|comparison|versus|vs)\b"),
    ("card_count", r"\bhow many cards?\b"),
    ("balance", r"\bbalance\b|how much (money )?(do i have|is (there )?in my)|kitna paisa"),
    ("credit_limit", r"\b(credit|spending) limit|available (credit|limit)|limit on my"),
    ("billing_cycle", r"billing (cycle|date)|statement (date|day)|(payment|bill) due|due date"),
    ("card_expiry", r"\bexpir|valid (till|until|thru)|validity"),
    ("card_benefits", r"\bbenefits?\b|\bperks?\b|\bfeatures?\b|lounge|reward"),
    ("phone", r"(phone|mobile|contact) (number|no)|registered (phone|mobile|number)"),
    (
        "card_status",
        r"\b(is|are) my\b.*\bcards?\b.*\b(active|blocked|working|valid|enabled)\b"
        r"|card status|status of my",
    ),
    (
        "cards",
        r"\b(which|what) (kind of |type of )?(debit |credit )?cards? (do i|have i|i have)"
        r"|\bmy cards\b|list (of )?my cards",
    ),
]
_TIERS = ("classic", "gold", "platinum", "premium")


def account_topics(text: str) -> list[str]:
    """The profile topics a message asks about (empty if it is not about the customer's own
    details). Fixed rules: used when the AI is unavailable, and as a cross-check."""
    lowered = " ".join(text.lower().split())
    found = [topic for topic, pattern in _TOPIC_RULES if re.search(pattern, lowered)]
    personal = _PERSONAL.search(lowered) is not None
    if "payments_personal" in found:
        found.remove("payments_personal")
        if personal and "payments" not in found:
            found.append("payments")
    if not personal:
        # "What payments are due this week?" is personal even without "my": nothing else is.
        found = [t for t in found if t in ("payments", "alerts")]
    if "compare_cards" in found and not re.search(r"\bcards?\b|" + "|".join(_TIERS), lowered):
        found.remove("compare_cards")  # "compare" alone is not about cards
    return found


@dataclass
class AccountAnswer:
    text: str  # exact facts from templates (always set: also the fallback for explanations)
    explain: list[PolicyPassage] = field(default_factory=list)  # facts the AI may word
    suggest_ticket: bool = False


def inr(value: Decimal | None) -> str:
    """Indian digit grouping, as on the profile page: ₹20,66,670.96."""
    if value is None:
        return "—"
    whole, decimals = f"{abs(value):.2f}".split(".")
    head, tail = whole[:-3], whole[-3:]
    groups = []
    while len(head) > 2:
        groups.insert(0, head[-2:])
        head = head[:-2]
    if head:
        groups.insert(0, head)
    sign = "-" if value < 0 else ""
    return f"{sign}₹{','.join([*groups, tail])}.{decimals}"


_money = inr


def _ordinal(day: int) -> str:
    suffix = "th" if 11 <= day % 100 <= 13 else {1: "st", 2: "nd", 3: "rd"}.get(day % 10, "th")
    return f"{day}{suffix}"


def _name(card: Card) -> str:
    return card.product.name  # e.g. "Platinum Credit Card": never any part of the number


def _status(card: Card) -> str:
    return card.status.value


def _select(cards: list[Card], message: str) -> tuple[list[Card], list[str]]:
    """The cards the message is about (by debit/credit and tier), plus tiers asked about
    that the customer does not hold."""
    lowered = message.lower()
    kinds = [k for k in ("debit", "credit") if k in lowered]
    tiers = [t for t in _TIERS if t in lowered]
    chosen = [
        c
        for c in cards
        if (not kinds or c.product.kind.value in kinds)
        and (not tiers or c.product.tier.value in tiers)
    ]
    missing = [t for t in tiers if not any(c.product.tier.value == t for c in cards)]
    return (chosen if (kinds or tiers) else cards), missing


def _join(names: list[str]) -> str:
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]


def build_answer(
    profile: CustomerProfile,
    accounts: list[BankAccount],
    cards: list[Card],
    topics: list[str],
    message: str,
    db: Session | None = None,
) -> AccountAnswer:
    """Answer each topic from the saved data (templates only)."""
    chosen, missing = _select(cards, message)
    credit = [c for c in chosen if c.product.kind.value == "credit"]
    parts: list[str] = []
    explain: list[PolicyPassage] = []
    suggest_ticket = False
    topics = topics or ["balance", "cards"]
    if "alerts" in topics:  # the alert itself already explains the payments involved
        topics = [t for t in topics if t != "payments"]

    if missing:
        tiers = _join([t.title() for t in missing])
        parts.append(f"You don't have a {tiers} card with Vaultify.")

    for topic in topics:
        if topic == "balance":
            for a in accounts:
                kind = "Savings" if a.account_type.value == "savings" else "Current"
                parts.append(
                    f"Your {kind} Account has an available balance of "
                    f"{_money(a.available_balance)} (total balance {_money(a.balance)})."
                )
        elif topic in ("cards", "card_count"):
            # "What debit card do I have?" lists debit cards; "How many cards?" lists all.
            shown = chosen if topic == "cards" and chosen else cards
            listed = _join([f"a {_name(c)} ({_status(c)})" for c in shown])
            s = "" if len(shown) == 1 else "s"
            which = "" if shown is cards else f" {shown[0].product.kind.value}"
            parts.append(f"You have {len(shown)}{which} card{s}: {listed}.")
        elif topic == "card_status":
            for c in chosen:
                line = f"Your {_name(c)} is {_status(c)}."
                if c.status == CardStatus.BLOCKED:
                    reason = f" ({c.blocked_reason.replace('_', ' ')})" if c.blocked_reason else ""
                    line += f" It was blocked{reason}. If you didn't ask for this, "
                    line += "please raise a ticket."
                    suggest_ticket = True
                elif c.status == CardStatus.EXPIRED:
                    line += " Please raise a ticket if you need a replacement."
                    suggest_ticket = True
                parts.append(line)
        elif topic == "card_expiry":
            for c in chosen:
                parts.append(
                    f"Your {_name(c)} is valid until {c.expiry_month:02d}/{c.expiry_year}."
                )
        elif topic == "credit_limit":
            if not credit:
                parts.append("You don't have a credit card with Vaultify.")
            for c in credit:
                parts.append(
                    f"Your {_name(c)} has a credit limit of {_money(c.credit_limit)}, with "
                    f"{_money(c.available_credit)} available."
                )
        elif topic == "billing_cycle":
            if not credit:
                parts.append("Billing cycles apply to credit cards, and you don't have one.")
            for c in credit:
                parts.append(
                    f"Your {_name(c)} statement is generated on the "
                    f"{_ordinal(c.billing_cycle_day)} of each month, and payment is due on the "
                    f"{_ordinal(c.payment_due_day)}."
                )
        elif topic == "phone":
            phone = profile.phone
            parts.append(
                f"Your registered mobile number is +91 {phone[:2]}••••••{phone[-2:]}. "
                "You can change it on your My Profile page."
            )
        elif topic == "card_benefits":
            for c in chosen:
                parts.append(f"Benefits of your {_name(c)}: {'; '.join(c.product.benefits)}.")
        elif topic == "payments" and db is not None:
            parts.append(_payments_text(db, profile.customer_id, message))
        elif topic == "alerts" and db is not None:
            parts.append(_alerts_text(db, profile.customer_id, message))
        elif topic == "compare_cards":
            explain = _comparison_facts(cards, chosen, message)
            parts.extend(
                f"{p.title}: {p.text.splitlines()[0]}" for p in explain
            )  # plain fallback if the AI cannot word it

    seen: list[str] = []
    for part in parts:  # the same sentence twice (e.g. cards + card_count) is said once
        if part not in seen:
            seen.append(part)
    return AccountAnswer(" ".join(seen), explain, suggest_ticket)


def _payments_text(
    db: Session, customer_id: int, message: str = "", today: date | None = None
) -> str:
    """The payments due in the period the customer asked about ("in December", "this
    month", "next 30 days"; the next 7 days by default), compared with the available
    balance. Monthly payments are counted once for every month they fall in."""
    from app.services import financial_monitor
    from app.services.payment_period import due_in, period_for

    today = today or date.today()
    period = period_for(message, today)
    if period.past:
        return (
            f"I can only see your upcoming payments, so I can't list what was due {period.label}."
        )
    found = due_in(db, customer_id, period, today)
    if not found:
        return f"You have no scheduled payments {period.label}."

    # The same payee more than once (rent every month): one entry, with every date.
    grouped: dict[int, list] = {}
    for day, payment in found:
        grouped.setdefault(payment.payment_id, [payment, []])[1].append(day)
    items = []
    for payment, days in grouped.values():
        dates = ", ".join(_day_month(d) for d in days)
        times = f" \u00d7 {len(days)}" if len(days) > 1 else ""
        items.append(f"{payment.payee} {inr(payment.amount)}{times} ({dates})")

    count = len(found)
    total = sum((payment.amount for _, payment in found), Decimal(0))
    available = financial_monitor.outlook(db, customer_id, today).available
    lead = period.label[0].upper() + period.label[1:]
    noun = "payment" if count == 1 else "payments"
    text = (
        f"{lead} you have {count} {noun} due, totalling {inr(total)}: {'; '.join(items)}. "
        f"Your available balance today is {inr(available)}."
    )
    shortfall = total - available
    if shortfall > 0:
        first = _day_month(found[0][0])
        text += (
            f" That is {inr(shortfall)} short, so please add funds before {first} to avoid "
            "a failed payment."
        )
    return text


def _day_month(value: date) -> str:
    return f"{value.day} {value:%b}"


def _alerts_text(db: Session, customer_id: int, message: str = "") -> str:
    """The alert the customer asks about, in full: its message already holds the exact
    figures, worked out by the financial monitor's fixed rules."""
    from app.services import customer_notifications, financial_monitor

    financial_monitor.check(db, customer_id)
    notes = customer_notifications.for_customer(db, customer_id, limit=20)
    if not notes:
        return "You have no alerts right now."
    # The alert the customer named ("Explain my alert: <title>"), else the most important
    # unread one (critical first), else the newest.
    lowered = message.lower()
    named = [n for n in notes if n.title.lower() in lowered]
    rank = {"critical": 0, "warning": 1, "info": 2}
    unread = [n for n in notes if n.read_at is None]
    if named:
        chosen = named[0]
    else:
        chosen = min(unread, key=lambda n: rank.get(str(n.severity), 3)) if unread else notes[0]
    return f'About your alert "{chosen.title}": {chosen.message}'


def _comparison_facts(cards: list[Card], chosen: list[Card], message: str) -> list[PolicyPassage]:
    """Facts for comparing cards: the customer's own cards asked about, plus catalog products
    named in the question that they do not hold (catalog details are public)."""
    lowered = message.lower()
    owned = chosen if len(chosen) >= 2 else cards
    facts = [
        PolicyPassage(
            PROFILE_SOURCE_ID,
            f"Your {_name(c)}",
            f"Benefits: {'; '.join(c.product.benefits)}. "
            f"Annual fee: {_money(c.product.annual_fee)}."
            + (f" Your credit limit: {_money(c.credit_limit)}." if c.credit_limit else ""),
        )
        for c in owned
    ]
    held = {c.product_code for c in owned}
    kinds = [k for k in ("debit", "credit") if k in lowered] or ["debit", "credit"]
    for product in CATALOG:
        if product["product_code"] in held or product["tier"] not in lowered:
            continue
        if product["kind"] in kinds:
            facts.append(
                PolicyPassage(
                    "CATALOG",
                    f"{product['name']} (you don't have this card)",
                    f"Benefits: {'; '.join(product['benefits'])}. "
                    f"Annual fee: {_money(Decimal(product['annual_fee']))}.",
                )
            )
    return facts


def answer_for(db: Session, customer_id: int, topics: list[str], message: str) -> AccountAnswer:
    """Load the signed-in customer's saved profile and answer from it."""
    customer = db.get(Customer, customer_id)
    profile = ensure_profile(db, customer)
    return build_answer(
        profile, accounts_of(db, customer_id), cards_of(db, customer_id), topics, message, db
    )
