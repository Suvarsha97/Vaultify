"""Vaultify database tables (SQLAlchemy 2.0 style).

Each class below becomes one PostgreSQL table.
"""

import uuid
from datetime import date, datetime
from decimal import Decimal
from enum import StrEnum

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    Enum,
    Float,
    ForeignKey,
    Integer,
    Numeric,
    Sequence,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    func,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB, REAL
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.db.enums import (
    AccountStatus,
    AccountType,
    ActorType,
    AgentRole,
    AuditAction,
    CardActionType,
    CardBlockReason,
    CardKind,
    CardNetwork,
    CardStatus,
    CardTier,
    ConfidenceLevel,
    DraftType,
    EditLevel,
    EntityType,
    ErrorCategory,
    IncidentStatus,
    IncomeBand,
    KbIndex,
    KbSuggestionStatus,
    NotificationSeverity,
    PaymentCategory,
    PaymentFrequency,
    Priority,
    Product,
    ProfileSource,
    RunStatus,
    RunType,
    Sentiment,
    SpanStatus,
    SpecialistQueue,
    TicketStatus,
)


def db_enum(enum_class: type[StrEnum]) -> Enum:
    """Store an enum as text, with a CHECK constraint listing the allowed values."""
    return Enum(
        enum_class,
        name=None,  # let the naming convention name the CHECK, e.g. ck_tickets_status
        native_enum=False,
        create_constraint=True,
        length=40,
        values_callable=lambda members: [member.value for member in members],
        validate_strings=True,
    )


def utc_now_column(**kwargs) -> Mapped[datetime]:
    """A timestamp column filled by PostgreSQL with the current UTC time."""
    return mapped_column(DateTime(timezone=True), server_default=func.now(), **kwargs)


# Numbers used in ticket IDs: VLT-2026-4001, VLT-2026-4002, ...
ticket_number_seq = Sequence("ticket_number_seq", start=4001, metadata=Base.metadata)
incident_number_seq = Sequence("incident_number_seq", start=1, metadata=Base.metadata)


# ---------------------------------------------------------------------------
# People
# ---------------------------------------------------------------------------
class Customer(Base):
    __tablename__ = "customers"

    customer_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    full_name: Mapped[str] = mapped_column(String(120))
    email: Mapped[str] = mapped_column(String(254), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    created_at: Mapped[datetime] = utc_now_column()

    # Email verification: the account works only after the 6-digit code is confirmed.
    email_verified: Mapped[bool] = mapped_column(Boolean, default=False)
    verification_code_hash: Mapped[str | None] = mapped_column(String(64))  # never the code
    verification_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    verification_sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    verification_attempts: Mapped[int] = mapped_column(Integer, default=0)
    # Brute-force protection: wrong passwords in a row, and the lock that follows.
    failed_logins: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    locked_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Raised on a password reset or "sign out everywhere": every older token stops working.
    token_version: Mapped[int] = mapped_column(Integer, default=0, server_default="0")

    tickets: Mapped[list["Ticket"]] = relationship(back_populates="customer")


class PasswordResetToken(Base):
    """A one-time "forgot password" link. Only a keyed hash of the token is stored."""

    __tablename__ = "password_reset_tokens"

    token_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    # Exactly one of these is set: a customer's link, or a staff member's link.
    customer_id: Mapped[int | None] = mapped_column(
        ForeignKey("customers.customer_id", ondelete="CASCADE"), index=True
    )
    agent_code: Mapped[str | None] = mapped_column(
        ForeignKey("agents.agent_code", ondelete="CASCADE"), index=True
    )
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)  # never the token itself
    created_at: Mapped[datetime] = utc_now_column()
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))  # set once used


class Agent(Base):
    __tablename__ = "agents"

    agent_code: Mapped[str] = mapped_column(String(20), primary_key=True)  # e.g. AG-001
    display_name: Mapped[str] = mapped_column(String(120))
    email: Mapped[str] = mapped_column(String(254), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    role: Mapped[AgentRole] = mapped_column(db_enum(AgentRole), default=AgentRole.AGENT)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    phone: Mapped[str | None] = mapped_column(String(15))  # optional work contact number
    # Brute-force protection: wrong passwords in a row, and the lock that follows.
    failed_logins: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    locked_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Raised on a password reset or "sign out everywhere": every older token stops working.
    token_version: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    # Specialist queues this person works on (escalated tickets), e.g. ["fraud_disputes"].
    queues: Mapped[list] = mapped_column(JSONB, default=list, server_default="[]")
    created_at: Mapped[datetime] = utc_now_column()


# ---------------------------------------------------------------------------
# Tickets
# ---------------------------------------------------------------------------
class Ticket(Base):
    __tablename__ = "tickets"

    # Identity
    ticket_id: Mapped[str] = mapped_column(String(20), primary_key=True)  # VLT-2026-4587
    customer_id: Mapped[int] = mapped_column(ForeignKey("customers.customer_id"), index=True)

    # Customer input (raw description is stored once and never shown or logged)
    customer_name: Mapped[str] = mapped_column(String(120))
    email: Mapped[str] = mapped_column(String(254))
    product: Mapped[Product] = mapped_column(db_enum(Product))
    subject: Mapped[str] = mapped_column(String(150))
    description: Mapped[str] = mapped_column(Text)
    redacted_description: Mapped[str] = mapped_column(Text)

    # AI analysis
    intent: Mapped[str | None] = mapped_column(String(60))
    alternative_intents: Mapped[list] = mapped_column(JSONB, default=list)
    category: Mapped[str | None] = mapped_column(String(60))
    sentiment: Mapped[Sentiment | None] = mapped_column(db_enum(Sentiment))
    summary: Mapped[str | None] = mapped_column(Text)
    recommended_action: Mapped[str | None] = mapped_column(Text)
    confidence_level: Mapped[ConfidenceLevel | None] = mapped_column(db_enum(ConfidenceLevel))
    confidence_score: Mapped[float | None] = mapped_column(Float)
    confidence_reasons: Mapped[list] = mapped_column(JSONB, default=list)

    # Priority (AI suggests, business rules decide)
    ai_suggested_priority: Mapped[Priority | None] = mapped_column(db_enum(Priority))
    priority: Mapped[Priority] = mapped_column(db_enum(Priority), index=True)
    priority_reason: Mapped[str] = mapped_column(Text)
    priority_overridden: Mapped[bool] = mapped_column(Boolean, default=False)

    # Reply and review
    draft_type: Mapped[DraftType | None] = mapped_column(db_enum(DraftType))
    draft_reply: Mapped[str | None] = mapped_column(Text)
    final_reply: Mapped[str | None] = mapped_column(Text)
    reviewer_code: Mapped[str | None] = mapped_column(ForeignKey("agents.agent_code"))
    info_request_message: Mapped[str | None] = mapped_column(Text)
    customer_note: Mapped[str | None] = mapped_column(Text)  # stored redacted

    # Status and time (UTC)
    status: Mapped[TicketStatus] = mapped_column(db_enum(TicketStatus), index=True)
    # Who is working on it, and (when escalated) which specialist queue owns it.
    assigned_agent_code: Mapped[str | None] = mapped_column(
        ForeignKey("agents.agent_code"), index=True
    )
    specialist_queue: Mapped[SpecialistQueue | None] = mapped_column(db_enum(SpecialistQueue))
    reopen_count: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    created_at: Mapped[datetime] = utc_now_column(index=True)
    updated_at: Mapped[datetime] = utc_now_column(onupdate=func.now())
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    customer: Mapped[Customer] = relationship(back_populates="tickets")
    assigned_agent: Mapped[Agent | None] = relationship(foreign_keys=[assigned_agent_code])
    sources: Mapped[list["TicketSource"]] = relationship(back_populates="ticket")
    attachments: Mapped[list["TicketAttachment"]] = relationship(back_populates="ticket")
    audit_events: Mapped[list["AuditEvent"]] = relationship(
        back_populates="ticket", order_by="AuditEvent.created_at"
    )
    ai_runs: Mapped[list["AiRun"]] = relationship(
        back_populates="ticket", order_by="AiRun.created_at"
    )


class TicketSource(Base):
    """A knowledge-base passage used for a ticket's draft (shown in the review panel)."""

    __tablename__ = "ticket_sources"

    source_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    ticket_id: Mapped[str] = mapped_column(
        ForeignKey("tickets.ticket_id", ondelete="CASCADE"), index=True
    )
    run_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("ai_runs.run_id"))
    kb_index: Mapped[KbIndex] = mapped_column(db_enum(KbIndex))
    kb_doc_id: Mapped[str] = mapped_column(String(80))  # e.g. KB-POL-CARD-02
    title: Mapped[str] = mapped_column(String(200))  # e.g. Card Blocking Policy
    score: Mapped[float] = mapped_column(Float)
    excerpt: Mapped[str] = mapped_column(Text)

    ticket: Mapped[Ticket] = relationship(back_populates="sources")


class TicketAttachment(Base):
    """A file the customer uploaded. The file lives on disk; only its details are stored here."""

    __tablename__ = "ticket_attachments"

    attachment_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    ticket_id: Mapped[str] = mapped_column(
        ForeignKey("tickets.ticket_id", ondelete="CASCADE"), index=True
    )
    file_name: Mapped[str] = mapped_column(String(255))
    content_type: Mapped[str] = mapped_column(String(100))  # image/png, application/pdf, video/mp4
    size_bytes: Mapped[int] = mapped_column(Integer)
    storage_path: Mapped[str] = mapped_column(String(500))
    # Malware scan: pending (in quarantine, not downloadable), clean, or infected (blocked).
    scan_status: Mapped[str] = mapped_column(
        String(20), default="pending", server_default="pending"
    )
    scan_result: Mapped[str | None] = mapped_column(String(200))  # signature or scan problem
    scanned_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    uploaded_at: Mapped[datetime] = utc_now_column()

    ticket: Mapped[Ticket] = relationship(back_populates="attachments")


# ---------------------------------------------------------------------------
# AI runs and observability
# ---------------------------------------------------------------------------
class AiRun(Base):
    """One AI execution (triage, draft or chat), including failures."""

    __tablename__ = "ai_runs"

    run_id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    ticket_id: Mapped[str | None] = mapped_column(ForeignKey("tickets.ticket_id"), index=True)
    trace_id: Mapped[str] = mapped_column(String(32), index=True)
    run_type: Mapped[RunType] = mapped_column(db_enum(RunType))
    model_id: Mapped[str] = mapped_column(String(60))
    prompt_version: Mapped[str] = mapped_column(String(20))
    status: Mapped[RunStatus] = mapped_column(db_enum(RunStatus), index=True)
    latency_ms: Mapped[int] = mapped_column(Integer)
    tokens_in: Mapped[int | None] = mapped_column(Integer)
    tokens_out: Mapped[int | None] = mapped_column(Integer)
    error_type: Mapped[ErrorCategory | None] = mapped_column(db_enum(ErrorCategory))
    created_at: Mapped[datetime] = utc_now_column(index=True)

    ticket: Mapped[Ticket | None] = relationship(back_populates="ai_runs")
    trace_events: Mapped[list["TraceEvent"]] = relationship(
        back_populates="run", order_by="TraceEvent.started_at"
    )


class TraceEvent(Base):
    """One timed stage (span) inside an AI run, e.g. pii_redaction or retrieval."""

    __tablename__ = "trace_events"

    event_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    run_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("ai_runs.run_id", ondelete="CASCADE"), index=True
    )
    trace_id: Mapped[str] = mapped_column(String(32), index=True)
    span_name: Mapped[str] = mapped_column(String(60))
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    duration_ms: Mapped[int] = mapped_column(Integer)
    status: Mapped[SpanStatus] = mapped_column(db_enum(SpanStatus))
    error_category: Mapped[ErrorCategory | None] = mapped_column(db_enum(ErrorCategory))

    run: Mapped[AiRun] = relationship(back_populates="trace_events")


class AiFeedback(Base):
    """An agent's rating of one AI run."""

    __tablename__ = "ai_feedback"

    feedback_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    run_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("ai_runs.run_id"), index=True)
    ticket_id: Mapped[str] = mapped_column(ForeignKey("tickets.ticket_id"), index=True)
    reviewer_code: Mapped[str] = mapped_column(ForeignKey("agents.agent_code"))
    helpful: Mapped[bool] = mapped_column(Boolean)
    edit_level: Mapped[EditLevel] = mapped_column(db_enum(EditLevel))
    reviewer_comment: Mapped[str | None] = mapped_column(Text)
    reviewed_at: Mapped[datetime] = utc_now_column()


# ---------------------------------------------------------------------------
# Audit trail and knowledge loop
# ---------------------------------------------------------------------------
class AuditEvent(Base):
    """Append-only history of everything that happened: to tickets, and (since migration
    0008) to cards, customers, incidents and staff. entity_type/entity_id say what it is
    about; ticket_id is also set whenever the entry concerns a ticket."""

    __tablename__ = "audit_events"

    audit_id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    ticket_id: Mapped[str | None] = mapped_column(ForeignKey("tickets.ticket_id"), index=True)
    entity_type: Mapped[EntityType] = mapped_column(
        db_enum(EntityType), default=EntityType.TICKET, server_default="ticket", index=True
    )
    entity_id: Mapped[str | None] = mapped_column(String(40), index=True)
    actor_type: Mapped[ActorType] = mapped_column(db_enum(ActorType))
    actor_code: Mapped[str | None] = mapped_column(String(40))  # agent code or customer id
    action: Mapped[AuditAction] = mapped_column(db_enum(AuditAction))
    details: Mapped[dict] = mapped_column(JSONB, default=dict)
    created_at: Mapped[datetime] = utc_now_column()

    ticket: Mapped[Ticket | None] = relationship(back_populates="audit_events")


class KbSuggestion(Base):
    """A reply an agent suggested for the knowledge base, awaiting admin review."""

    __tablename__ = "kb_suggestions"

    suggestion_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    ticket_id: Mapped[str] = mapped_column(ForeignKey("tickets.ticket_id"), index=True)
    proposed_text: Mapped[str] = mapped_column(Text)
    status: Mapped[KbSuggestionStatus] = mapped_column(
        db_enum(KbSuggestionStatus), default=KbSuggestionStatus.PENDING, index=True
    )
    created_by: Mapped[str] = mapped_column(ForeignKey("agents.agent_code"))
    reviewed_by: Mapped[str | None] = mapped_column(ForeignKey("agents.agent_code"))
    created_at: Mapped[datetime] = utc_now_column()
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class SecurityEvent(Base):
    """Sign-in and account security events, for the admin's audit view.

    Never holds passwords, codes or tokens; emails are stored masked (pr***@gmail.com).
    """

    __tablename__ = "security_events"

    event_id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    created_at: Mapped[datetime] = utc_now_column(index=True)
    event_type: Mapped[str] = mapped_column(String(40), index=True)  # e.g. login_failed
    outcome: Mapped[str] = mapped_column(String(20))  # success | failure | blocked
    actor_type: Mapped[str] = mapped_column(String(20))  # customer | staff | unknown
    actor_code: Mapped[str | None] = mapped_column(String(40), index=True)
    email_masked: Mapped[str | None] = mapped_column(String(254))
    ip_address: Mapped[str | None] = mapped_column(String(64))
    trace_id: Mapped[str | None] = mapped_column(String(32))
    details: Mapped[dict] = mapped_column(JSONB, default=dict)


class Notification(Base):
    """A message in a customer's portal: financial alerts, card changes, service updates.

    dedupe_key makes each alert unique per customer, so a check that runs twice never
    creates the same alert twice (e.g. "shortfall:payment-41:2026-12-01").
    """

    __tablename__ = "notifications"
    __table_args__ = (UniqueConstraint("customer_id", "dedupe_key"),)

    notification_id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    customer_id: Mapped[int] = mapped_column(
        ForeignKey("customers.customer_id", ondelete="CASCADE"), index=True
    )
    kind: Mapped[str] = mapped_column(String(30))  # e.g. shortfall, card_status, incident_update
    severity: Mapped[NotificationSeverity] = mapped_column(
        db_enum(NotificationSeverity), default=NotificationSeverity.INFO
    )
    title: Mapped[str] = mapped_column(String(160))
    message: Mapped[str] = mapped_column(Text)
    related_type: Mapped[str | None] = mapped_column(String(20))
    related_id: Mapped[str | None] = mapped_column(String(40))
    dedupe_key: Mapped[str] = mapped_column(String(120))
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = utc_now_column(index=True)


# ---------------------------------------------------------------------------
# Simulated banking profile (demo data: never real accounts or real cards)
# ---------------------------------------------------------------------------
class CardProduct(Base):
    """The card catalog: fixed products with fixed benefits (see services/profiles/catalog)."""

    __tablename__ = "card_products"

    product_code: Mapped[str] = mapped_column(String(20), primary_key=True)
    name: Mapped[str] = mapped_column(String(60))
    kind: Mapped[CardKind] = mapped_column(db_enum(CardKind))
    tier: Mapped[CardTier] = mapped_column(db_enum(CardTier))
    network: Mapped[CardNetwork] = mapped_column(db_enum(CardNetwork))
    benefits: Mapped[list] = mapped_column(JSONB, default=list)
    min_limit: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))
    max_limit: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))
    annual_fee: Mapped[Decimal] = mapped_column(Numeric(10, 2), default=0)


class CustomerProfile(Base):
    """One per customer. Name and email stay on Customer (from registration); everything
    here is simulated demo data, created once and then only changed by the customer."""

    __tablename__ = "customer_profiles"

    customer_id: Mapped[int] = mapped_column(
        ForeignKey("customers.customer_id", ondelete="CASCADE"), primary_key=True
    )
    customer_number: Mapped[str] = mapped_column(String(16), unique=True)  # VLTC-100123
    phone: Mapped[str] = mapped_column(String(15))  # demo number: never called or texted
    date_of_birth: Mapped[date] = mapped_column(Date)
    address_line: Mapped[str] = mapped_column(String(160))
    city: Mapped[str] = mapped_column(String(60))
    state: Mapped[str] = mapped_column(String(60))
    pincode: Mapped[str] = mapped_column(String(6))
    occupation: Mapped[str] = mapped_column(String(60))
    income_band: Mapped[IncomeBand] = mapped_column(db_enum(IncomeBand))
    generated_by: Mapped[ProfileSource] = mapped_column(db_enum(ProfileSource))
    ai_run_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("ai_runs.run_id"))
    created_at: Mapped[datetime] = utc_now_column()
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class BankAccount(Base):
    """A simulated bank account. Only the last 4 digits of the number are ever stored."""

    __tablename__ = "bank_accounts"
    __table_args__ = (
        UniqueConstraint("customer_id", "account_type"),
        CheckConstraint(
            "balance >= 0 AND available_balance >= 0 AND available_balance <= balance",
            name="ck_bank_accounts_balances_valid",
        ),
    )

    account_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    customer_id: Mapped[int] = mapped_column(
        ForeignKey("customers.customer_id", ondelete="CASCADE"), index=True
    )
    account_type: Mapped[AccountType] = mapped_column(db_enum(AccountType))
    number_last4: Mapped[str] = mapped_column(String(4))
    ifsc: Mapped[str] = mapped_column(String(11))
    branch_name: Mapped[str] = mapped_column(String(80))
    balance: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    available_balance: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    opened_on: Mapped[date] = mapped_column(Date)
    status: Mapped[AccountStatus] = mapped_column(
        db_enum(AccountStatus), default=AccountStatus.ACTIVE
    )


class Card(Base):
    """A simulated card. No full card number, CVV or PIN exists anywhere in Vaultify:
    only the last 4 digits are stored, so they can never leak."""

    __tablename__ = "cards"
    __table_args__ = (
        CheckConstraint("expiry_month BETWEEN 1 AND 12", name="ck_cards_expiry_month_valid"),
        CheckConstraint(
            "credit_limit IS NULL OR (available_credit >= 0 AND available_credit <= credit_limit)",
            name="ck_cards_credit_valid",
        ),
    )

    card_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    customer_id: Mapped[int] = mapped_column(
        ForeignKey("customers.customer_id", ondelete="CASCADE"), index=True
    )
    account_id: Mapped[int | None] = mapped_column(
        ForeignKey("bank_accounts.account_id", ondelete="CASCADE")
    )
    product_code: Mapped[str] = mapped_column(ForeignKey("card_products.product_code"))
    last4: Mapped[str] = mapped_column(String(4))
    cardholder_name: Mapped[str] = mapped_column(String(120))
    expiry_month: Mapped[int] = mapped_column(SmallInteger)
    expiry_year: Mapped[int] = mapped_column(SmallInteger)
    status: Mapped[CardStatus] = mapped_column(db_enum(CardStatus), default=CardStatus.ACTIVE)
    blocked_reason: Mapped[str | None] = mapped_column(String(30))
    credit_limit: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))
    available_credit: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))
    billing_cycle_day: Mapped[int | None] = mapped_column(SmallInteger)
    payment_due_day: Mapped[int | None] = mapped_column(SmallInteger)
    issued_on: Mapped[date] = mapped_column(Date)
    status_changed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    product: Mapped[CardProduct] = relationship(lazy="joined")


class CardAction(Base):
    """History of admin actions on a simulated card (block, unblock), with the reason, the
    linked ticket and whether the admin re-confirmed their password."""

    __tablename__ = "card_actions"

    action_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    card_id: Mapped[int] = mapped_column(
        ForeignKey("cards.card_id", ondelete="CASCADE"), index=True
    )
    customer_id: Mapped[int] = mapped_column(
        ForeignKey("customers.customer_id", ondelete="CASCADE"), index=True
    )
    admin_code: Mapped[str] = mapped_column(ForeignKey("agents.agent_code"))
    action: Mapped[CardActionType] = mapped_column(db_enum(CardActionType))
    from_status: Mapped[CardStatus] = mapped_column(db_enum(CardStatus))
    to_status: Mapped[CardStatus] = mapped_column(db_enum(CardStatus))
    reason: Mapped[CardBlockReason | None] = mapped_column(db_enum(CardBlockReason))
    note: Mapped[str | None] = mapped_column(Text)
    ticket_id: Mapped[str | None] = mapped_column(ForeignKey("tickets.ticket_id"))
    verified: Mapped[bool] = mapped_column(Boolean, default=False)  # password re-entered
    created_at: Mapped[datetime] = utc_now_column()


class ScheduledPayment(Base):
    """An upcoming (simulated) payment from a customer's account: a card bill, EMI, rent,
    utility bill... The financial monitor compares them with the available balance."""

    __tablename__ = "scheduled_payments"
    __table_args__ = (CheckConstraint("amount > 0", name="ck_scheduled_payments_amount_positive"),)

    payment_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    customer_id: Mapped[int] = mapped_column(
        ForeignKey("customers.customer_id", ondelete="CASCADE"), index=True
    )
    account_id: Mapped[int] = mapped_column(
        ForeignKey("bank_accounts.account_id", ondelete="CASCADE")
    )
    card_id: Mapped[int | None] = mapped_column(ForeignKey("cards.card_id", ondelete="CASCADE"))
    payee: Mapped[str] = mapped_column(String(80))
    category: Mapped[PaymentCategory] = mapped_column(db_enum(PaymentCategory))
    amount: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    due_date: Mapped[date] = mapped_column(Date, index=True)
    frequency: Mapped[PaymentFrequency] = mapped_column(db_enum(PaymentFrequency))
    created_at: Mapped[datetime] = utc_now_column()


# ---------------------------------------------------------------------------
# Smart incident detection
# ---------------------------------------------------------------------------
class TicketEmbedding(Base):
    """The embedding of a ticket's redacted subject and description (for similarity)."""

    __tablename__ = "ticket_embeddings"

    ticket_id: Mapped[str] = mapped_column(
        ForeignKey("tickets.ticket_id", ondelete="CASCADE"), primary_key=True
    )
    model: Mapped[str] = mapped_column(String(80))
    vector: Mapped[list[float]] = mapped_column(ARRAY(REAL))
    created_at: Mapped[datetime] = utc_now_column(index=True)


class Incident(Base):
    """Many customers reporting the same problem. Found by fixed similarity rules, described
    by the AI, and only ever confirmed, dismissed or resolved by a person."""

    __tablename__ = "incidents"

    incident_id: Mapped[str] = mapped_column(String(20), primary_key=True)  # INC-2026-0001
    status: Mapped[IncidentStatus] = mapped_column(
        db_enum(IncidentStatus), default=IncidentStatus.SUSPECTED, index=True
    )
    title: Mapped[str] = mapped_column(String(160))
    description: Mapped[str] = mapped_column(Text)
    common_complaints: Mapped[str] = mapped_column(Text)
    category: Mapped[str] = mapped_column(String(40))  # the most common product
    centroid: Mapped[list[float]] = mapped_column(ARRAY(REAL))
    embedding_model: Mapped[str] = mapped_column(String(80))
    ticket_count: Mapped[int] = mapped_column(Integer, default=0)
    suggested_response: Mapped[str] = mapped_column(Text)  # AI draft: never sent as is
    approved_response: Mapped[str | None] = mapped_column(Text)  # the only text customers see
    response_approved_by: Mapped[str | None] = mapped_column(ForeignKey("agents.agent_code"))
    response_approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    ai_run_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("ai_runs.run_id"))
    detected_at: Mapped[datetime] = utc_now_column(index=True)
    confirmed_by: Mapped[str | None] = mapped_column(ForeignKey("agents.agent_code"))
    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    resolved_by: Mapped[str | None] = mapped_column(ForeignKey("agents.agent_code"))
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    dismissed_by: Mapped[str | None] = mapped_column(ForeignKey("agents.agent_code"))
    dismissed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # One reply for the whole group: approved once, sent to every linked ticket.
    bulk_reply: Mapped[str | None] = mapped_column(Text)
    bulk_reply_by: Mapped[str | None] = mapped_column(ForeignKey("agents.agent_code"))
    bulk_reply_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class IncidentTicket(Base):
    """A ticket linked to an incident. Only the group reply (approved once by a person)
    changes the ticket: it answers it like an individual approval would."""

    __tablename__ = "incident_tickets"

    incident_id: Mapped[str] = mapped_column(
        ForeignKey("incidents.incident_id", ondelete="CASCADE"), primary_key=True
    )
    ticket_id: Mapped[str] = mapped_column(
        ForeignKey("tickets.ticket_id", ondelete="CASCADE"), primary_key=True, index=True
    )
    similarity: Mapped[float | None] = mapped_column(Float)
    linked_by: Mapped[str] = mapped_column(String(20))  # "system" or a staff code
    linked_at: Mapped[datetime] = utc_now_column()
    # Set when this ticket received the group reply (never sent to it twice).
    replied_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    replied_by: Mapped[str | None] = mapped_column(String(20))
