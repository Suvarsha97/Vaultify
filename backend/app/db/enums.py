"""Controlled values used by the database tables.

Each class is stored as text in PostgreSQL, and the database rejects any value
that is not listed here (a CHECK constraint).
"""

from enum import StrEnum


class TicketStatus(StrEnum):
    MANUAL_TRIAGE = "manual_triage"  # AI failed or confidence was low
    DRAFT_READY = "draft_ready"  # AI draft waiting for agent review
    INFO_REQUESTED = "info_requested"  # agent asked the customer for more details
    INFO_RECEIVED = "info_received"  # customer replied with a note / attachments
    ESCALATED = "escalated"
    REJECTED = "rejected"  # rejected by an agent (final; the customer sees the reason)
    APPROVED = "approved"  # reply sent to the customer (the customer sees "Resolved")
    REOPENED = "reopened"  # the customer reopened a resolved or rejected ticket
    CLOSED = "closed"  # final


# What the customer sees in My Tickets for each internal status.
CUSTOMER_STATUS_LABEL = {
    TicketStatus.MANUAL_TRIAGE: "In Progress",
    TicketStatus.DRAFT_READY: "In Progress",
    TicketStatus.INFO_REQUESTED: "Action Required",
    TicketStatus.INFO_RECEIVED: "In Progress",
    TicketStatus.ESCALATED: "Escalated",
    TicketStatus.REJECTED: "Rejected",
    TicketStatus.APPROVED: "Resolved",
    TicketStatus.REOPENED: "Reopened",
    TicketStatus.CLOSED: "Closed",
}


# What support staff see in the queue and review screen for each internal status.
AGENT_STATUS_LABEL = {
    TicketStatus.MANUAL_TRIAGE: "Manual Triage",
    TicketStatus.DRAFT_READY: "Under Review",
    TicketStatus.INFO_REQUESTED: "Awaiting Customer",
    TicketStatus.INFO_RECEIVED: "Info Received",
    TicketStatus.ESCALATED: "Escalated",
    TicketStatus.REJECTED: "Rejected",
    TicketStatus.APPROVED: "Resolved",
    TicketStatus.REOPENED: "Reopened",
    TicketStatus.CLOSED: "Closed",
}


class SpecialistQueue(StrEnum):
    """Specialist teams that handle escalated tickets (queues, not separate logins)."""

    FRAUD_DISPUTES = "fraud_disputes"
    CARDS_PAYMENTS = "cards_payments"
    LENDING = "lending"
    ACCOUNTS_INVESTMENTS = "accounts_investments"


SPECIALIST_QUEUE_LABEL = {
    SpecialistQueue.FRAUD_DISPUTES: "Fraud & Disputes",
    SpecialistQueue.CARDS_PAYMENTS: "Cards & Payments",
    SpecialistQueue.LENDING: "Loans & Mortgages",
    SpecialistQueue.ACCOUNTS_INVESTMENTS: "Accounts & Investments",
}


class Priority(StrEnum):
    P1 = "P1"
    P2 = "P2"
    P3 = "P3"
    P4 = "P4"


class Product(StrEnum):
    CARDS = "cards"  # Debit / Credit Card
    ACCOUNTS = "accounts"
    LOANS = "loans"
    MORTGAGES = "mortgages"
    PAYMENTS = "payments"  # Payments & Transfers
    INVESTMENTS = "investments"
    OTHER = "other"


class Sentiment(StrEnum):
    POSITIVE = "positive"
    NEUTRAL = "neutral"
    NEGATIVE = "negative"


class ConfidenceLevel(StrEnum):
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"


class DraftType(StrEnum):
    GROUNDED = "grounded"  # normal policy-grounded draft
    SAFE_ACK = "safe_ack"  # safe acknowledgement only (low confidence)


class AgentRole(StrEnum):
    AGENT = "agent"
    LEAD = "lead"
    ADMIN = "admin"


class KbIndex(StrEnum):
    POLICY_KB = "policy_kb"  # authority for facts
    BITEXT_QA = "bitext_qa"  # wording and steps only


class RunType(StrEnum):
    TRIAGE = "triage"
    DRAFT = "draft"
    CHAT = "chat"
    PROFILE = "profile"  # the AI suggests a demo customer persona (once per customer)
    INCIDENT = "incident"  # the AI summarises a suspected incident (never confirms one)


class RunStatus(StrEnum):
    SUCCESS = "success"
    FAILED = "failed"


class SpanStatus(StrEnum):
    OK = "ok"
    ERROR = "error"


class ErrorCategory(StrEnum):
    TIMEOUT = "timeout"
    QUOTA = "quota"
    INVALID_OUTPUT = "invalid_output"
    CONTENT_FILTER = "content_filter"
    DATABASE = "database"
    UNKNOWN = "unknown"


class EditLevel(StrEnum):
    NONE = "none"
    MINOR = "minor"
    MAJOR = "major"


class KbSuggestionStatus(StrEnum):
    PENDING = "pending"
    PROMOTED = "promoted"
    DISCARDED = "discarded"


class ActorType(StrEnum):
    CUSTOMER = "customer"
    SYSTEM = "system"
    AI = "ai"
    RULES = "rules"
    AGENT = "agent"
    ADMIN = "admin"


# ---------- Simulated banking profile (demo data only) ----------
class AccountType(StrEnum):
    SAVINGS = "savings"
    CURRENT = "current"


class AccountStatus(StrEnum):
    ACTIVE = "active"
    FROZEN = "frozen"
    CLOSED = "closed"


class CardKind(StrEnum):
    DEBIT = "debit"
    CREDIT = "credit"


class CardTier(StrEnum):
    CLASSIC = "classic"
    GOLD = "gold"
    PLATINUM = "platinum"
    PREMIUM = "premium"


class CardNetwork(StrEnum):
    VISA = "visa"
    MASTERCARD = "mastercard"
    RUPAY = "rupay"


class CardStatus(StrEnum):
    ACTIVE = "active"
    BLOCKED = "blocked"
    EXPIRED = "expired"


class CardBlockReason(StrEnum):
    LOST = "lost"
    STOLEN = "stolen"
    FRAUD_SUSPECTED = "fraud_suspected"
    CUSTOMER_REQUEST = "customer_request"
    OTHER = "other"


class CardActionType(StrEnum):
    BLOCK = "block"
    UNBLOCK = "unblock"


class PaymentOutcome(StrEnum):
    """How an admin closed a payment or card case (simulated: no real money moves)."""

    REFUND_INITIATED = "refund_initiated"
    CHARGEBACK_RAISED = "chargeback_raised"
    CARD_REPLACED = "card_replaced"
    MERCHANT_CONTACTED = "merchant_contacted"
    NO_FAULT_FOUND = "no_fault_found"


class IncidentStatus(StrEnum):
    """Only people move an incident on: the AI never confirms an outage."""

    SUSPECTED = "suspected"  # found by the similarity rules, waiting for review
    CONFIRMED = "confirmed"  # a lead or admin confirmed it: an active incident
    RESOLVED = "resolved"
    DISMISSED = "dismissed"  # reviewed: not a real incident


class PaymentCategory(StrEnum):
    CARD_BILL = "card_bill"
    EMI = "emi"
    RENT = "rent"
    UTILITY = "utility"
    INSURANCE = "insurance"
    SUBSCRIPTION = "subscription"


class PaymentFrequency(StrEnum):
    ONCE = "once"
    MONTHLY = "monthly"


class IncomeBand(StrEnum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


class ProfileSource(StrEnum):
    AI = "ai"  # persona suggested by the AI, then checked and completed by the rules
    RULES = "rules"  # created by the rules alone (also the fallback when the AI fails)


class EntityType(StrEnum):
    """What an audit entry is about (most entries are about a ticket)."""

    TICKET = "ticket"
    CUSTOMER = "customer"
    ACCOUNT = "account"
    CARD = "card"
    INCIDENT = "incident"
    STAFF = "staff"


class NotificationSeverity(StrEnum):
    INFO = "info"
    WARNING = "warning"
    CRITICAL = "critical"


class AuditAction(StrEnum):
    TICKET_CREATED = "TICKET_CREATED"
    PII_REDACTED = "PII_REDACTED"
    AI_ANALYSIS_COMPLETED = "AI_ANALYSIS_COMPLETED"
    AI_RUN_FAILED = "AI_RUN_FAILED"
    PRIORITY_SET = "PRIORITY_SET"
    PRIORITY_OVERRIDDEN = "PRIORITY_OVERRIDDEN"
    DRAFT_GENERATED = "DRAFT_GENERATED"
    SAFE_ACK_GENERATED = "SAFE_ACK_GENERATED"
    CONFIDENCE_ASSESSED = "CONFIDENCE_ASSESSED"
    AGENT_EDITED = "AGENT_EDITED"
    PRIORITY_CHANGED_BY_AGENT = "PRIORITY_CHANGED_BY_AGENT"
    INFO_REQUESTED = "INFO_REQUESTED"
    INFO_RECEIVED = "INFO_RECEIVED"
    ATTACHMENT_UPLOADED = "ATTACHMENT_UPLOADED"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"
    ESCALATED = "ESCALATED"
    CLOSED = "CLOSED"
    ASSIGNED = "ASSIGNED"
    REOPENED = "REOPENED"
    RESOLUTION_CONFIRMED = "RESOLUTION_CONFIRMED"
    PROFILE_CREATED = "PROFILE_CREATED"
    PROFILE_UPDATED = "PROFILE_UPDATED"
    CARD_BLOCKED = "CARD_BLOCKED"
    CARD_UNBLOCKED = "CARD_UNBLOCKED"
    PAYMENT_OUTCOME_RECORDED = "PAYMENT_OUTCOME_RECORDED"
    INCIDENT_DETECTED = "INCIDENT_DETECTED"
    INCIDENT_LINKED = "INCIDENT_LINKED"
    INCIDENT_CONFIRMED = "INCIDENT_CONFIRMED"
    INCIDENT_DISMISSED = "INCIDENT_DISMISSED"
    INCIDENT_RESOLVED = "INCIDENT_RESOLVED"
    INCIDENT_RESPONSE_APPROVED = "INCIDENT_RESPONSE_APPROVED"
    INCIDENT_BULK_REPLY_SENT = "INCIDENT_BULK_REPLY_SENT"
    KB_SUGGESTION_CREATED = "KB_SUGGESTION_CREATED"
    KB_SUGGESTION_PROMOTED = "KB_SUGGESTION_PROMOTED"
    KB_SUGGESTION_DISCARDED = "KB_SUGGESTION_DISCARDED"
