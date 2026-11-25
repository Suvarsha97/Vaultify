"""Admin-only operations on simulated cards and payment cases.

Every rule here is deterministic Python, never AI:
  - block:   an active card -> blocked, with a reason (optionally linked to a ticket)
  - unblock: a blocked card -> active, only after the admin re-enters their password and
             links a ticket from the same customer; a card blocked as lost, stolen or for
             suspected fraud can only be unblocked once that ticket is resolved or closed
  - expired cards cannot be changed (a new card would be issued instead)
  - payment-case outcomes are recorded on card or payment tickets only
Each action is saved in card_actions and the audit log, logged as a security event, and
the customer is emailed. Nothing touches real money or a real card network.
"""

from datetime import datetime, timezone

from sqlalchemy.orm import Session

from app.api.deps import CurrentUser
from app.core.security import verify_password
from app.db.enums import (
    AuditAction,
    CardActionType,
    CardBlockReason,
    CardStatus,
    EntityType,
    NotificationSeverity,
    PaymentOutcome,
    TicketStatus,
)
from app.db.models import Agent, Card, CardAction, Customer, Ticket
from app.services import audit, security_log
from app.services.customer_notifications import notify

# Tickets that count as card or payment cases.
CARD_PAYMENT_PRODUCTS = {"cards", "payments"}
CARD_PAYMENT_INTENTS = {
    "card_enquiry",
    "card_not_working",
    "card_swallowed",
    "lost_or_stolen_card",
    "unauthorized_transaction",
    "dispute_transaction",
    "transfer_failed",
    "wrong_account_transfer",
    "atm_cash_not_dispensed",
}
# Blocked for these reasons: unblocking needs the linked case to be resolved first.
SERIOUS_REASONS = {CardBlockReason.LOST, CardBlockReason.STOLEN, CardBlockReason.FRAUD_SUSPECTED}
RESOLVED = {TicketStatus.APPROVED, TicketStatus.CLOSED}


class CardRuleError(Exception):
    """An operation the rules do not allow (409), with a message for the admin."""


class VerificationError(Exception):
    """The admin's password was not confirmed (403)."""


def is_card_payment_case(ticket: Ticket) -> bool:
    return str(ticket.product) in CARD_PAYMENT_PRODUCTS or ticket.intent in CARD_PAYMENT_INTENTS


def _linked_ticket(db: Session, ticket_id: str | None, card: Card) -> Ticket | None:
    if not ticket_id:
        return None
    ticket = db.get(Ticket, ticket_id.strip().upper())
    if ticket is None or ticket.customer_id != card.customer_id:
        raise CardRuleError("The linked ticket must be one of this customer's tickets.")
    return ticket


def _record(
    db: Session,
    user: CurrentUser,
    card: Card,
    action: CardActionType,
    before: CardStatus,
    reason: CardBlockReason | None,
    note: str | None,
    ticket: Ticket | None,
    verified: bool,
) -> CardAction:
    entry = CardAction(
        card_id=card.card_id,
        customer_id=card.customer_id,
        admin_code=user.user_id,
        action=action,
        from_status=before,
        to_status=card.status,
        reason=reason,
        note=note,
        ticket_id=ticket.ticket_id if ticket else None,
        verified=verified,
    )
    db.add(entry)
    audit.record(
        db,
        user,
        AuditAction.CARD_BLOCKED if action == CardActionType.BLOCK else AuditAction.CARD_UNBLOCKED,
        EntityType.CARD,
        card.card_id,
        details={
            "customer_id": card.customer_id,
            "card": card.product.name,  # never the number
            "from": before.value,
            "to": card.status.value,
            "reason": reason.value if reason else None,
            "verified": verified,
        },
        ticket_id=ticket.ticket_id if ticket else None,
    )
    db.flush()  # the action gets its ID (used to keep its notification unique)
    blocked = action == CardActionType.BLOCK
    notify(
        db,
        card.customer_id,
        "card_status",
        NotificationSeverity.WARNING if blocked else NotificationSeverity.INFO,
        f"Your {card.product.name} was {'blocked' if blocked else 'unblocked'}",
        (
            f"The Vaultify team blocked your {card.product.name}"
            + (f" (reason: {reason.value.replace('_', ' ')})" if reason else "")
            + ". If you didn't expect this, please raise a ticket."
            if blocked
            else f"Your {card.product.name} is active again. You can use it as usual."
        ),
        f"card_action:{entry.action_id}",
        "card",
        card.card_id,
    )
    return entry


def block_card(
    db: Session,
    user: CurrentUser,
    card: Card,
    reason: CardBlockReason,
    note: str | None = None,
    ticket_id: str | None = None,
) -> Card:
    if card.status == CardStatus.EXPIRED:
        raise CardRuleError("This card has expired: it cannot be blocked or unblocked.")
    if card.status == CardStatus.BLOCKED:
        raise CardRuleError("This card is already blocked.")
    ticket = _linked_ticket(db, ticket_id, card)
    before = card.status
    card.status, card.blocked_reason = CardStatus.BLOCKED, reason.value
    card.status_changed_at = datetime.now(timezone.utc)
    _record(db, user, card, CardActionType.BLOCK, before, reason, note, ticket, verified=False)
    db.commit()
    security_log.record(
        db,
        "card_blocked",
        "success",
        db.get(Agent, user.user_id),
        details={"card_id": card.card_id, "customer_id": card.customer_id, "reason": reason.value},
    )
    return card


def unblock_card(
    db: Session,
    user: CurrentUser,
    card: Card,
    ticket_id: str,
    note: str,
    admin_password: str,
) -> Card:
    admin = db.get(Agent, user.user_id)
    if not verify_password(admin_password, admin.password_hash if admin else None):
        security_log.record(
            db,
            "step_up_failed",
            "failure",
            admin,
            details={"action": "card_unblock", "card_id": card.card_id},
        )
        raise VerificationError("Your password was not correct. The card was not unblocked.")
    if card.status != CardStatus.BLOCKED:
        raise CardRuleError(f"Only a blocked card can be unblocked (this one is {card.status}).")
    ticket = _linked_ticket(db, ticket_id, card)
    if ticket is None:
        raise CardRuleError("Link the customer's ticket that this unblock is for.")
    reason = CardBlockReason(card.blocked_reason) if card.blocked_reason else None
    if reason in SERIOUS_REASONS and ticket.status not in RESOLVED:
        raise CardRuleError(
            f"This card was blocked as {reason.value.replace('_', ' ')}: resolve ticket "
            f"{ticket.ticket_id} before unblocking it."
        )
    before = card.status
    card.status, card.blocked_reason = CardStatus.ACTIVE, None
    card.status_changed_at = datetime.now(timezone.utc)
    _record(db, user, card, CardActionType.UNBLOCK, before, reason, note, ticket, verified=True)
    db.commit()
    security_log.record(
        db,
        "card_unblocked",
        "success",
        admin,
        details={"card_id": card.card_id, "customer_id": card.customer_id},
    )
    return card


def record_payment_outcome(
    db: Session, user: CurrentUser, ticket: Ticket, outcome: PaymentOutcome, note: str
) -> None:
    if not is_card_payment_case(ticket):
        raise CardRuleError("Outcomes can only be recorded on card or payment tickets.")
    audit.record(
        db,
        user,
        AuditAction.PAYMENT_OUTCOME_RECORDED,
        EntityType.TICKET,
        ticket.ticket_id,
        details={"outcome": outcome.value, "note": note, "simulated": True},
    )
    db.commit()


def customer_of(db: Session, card: Card) -> Customer:
    return db.get(Customer, card.customer_id)


def card_summaries(db: Session, customer_id: int) -> list[dict]:
    """Card names and statuses only (no numbers): what agents see on a ticket."""
    from datetime import date

    from sqlalchemy import select

    today = date.today()
    cards = db.scalars(select(Card).where(Card.customer_id == customer_id).order_by(Card.card_id))
    summaries = []
    for card in cards:
        expired = (card.expiry_year, card.expiry_month) < (today.year, today.month)
        status = CardStatus.EXPIRED if expired else card.status
        summaries.append(
            {"name": card.product.name, "kind": card.product.kind.value, "status": status.value}
        )
    return summaries
