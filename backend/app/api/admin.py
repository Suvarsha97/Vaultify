"""Admin portal: manage staff, read the organisation-wide audit log, see analytics.

Every route here requires the admin role, checked on the server (AdminUser), not only by
hiding links in the browser. Every staff change is recorded as a security event.
"""

import re
import secrets
from datetime import datetime, timedelta, timezone
from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, HTTPException, Query, status
from sqlalchemy import func, or_, select

from app.api.deps import AdminUser, CurrentUser, DbSession
from app.core.permissions import require
from app.core.security import hash_password
from app.db.enums import (
    AGENT_STATUS_LABEL,
    SPECIALIST_QUEUE_LABEL,
    ActorType,
    AgentRole,
    AuditAction,
    CardStatus,
    RunStatus,
    TicketStatus,
)
from app.db.models import (
    Agent,
    AiRun,
    AuditEvent,
    BankAccount,
    Card,
    CardAction,
    Customer,
    CustomerProfile,
    Incident,
    IncidentTicket,
    SecurityEvent,
    Ticket,
)
from app.schemas.admin import (
    AdminAccountOut,
    AdminCardOut,
    AgentWorkload,
    Analytics,
    AssignmentBoard,
    AssignmentRow,
    AuditPage,
    AuditRow,
    BlockCardRequest,
    BulkAssignRequest,
    BulkAssignResult,
    CardActionOut,
    CountRow,
    CustomerDetail,
    CustomerPage,
    CustomerRow,
    CustomerTicketRow,
    IncidentActionRequest,
    IncidentDetail,
    IncidentHistoryRow,
    IncidentResponseUpdate,
    IncidentRow,
    IncidentTicketRow,
    LinkTicketRequest,
    PaymentCaseRow,
    PaymentOutcomeRequest,
    StaffCreate,
    StaffOut,
    StaffUpdate,
    UnblockCardRequest,
    WorkloadRow,
)
from app.services import card_admin, incident_admin, lifecycle, password_reset, security_log
from app.services.email import send_quietly
from app.services.notifications import card_status_email, staff_invite_email

router = APIRouter(prefix="/admin", tags=["admin"])

INVITE_HOURS = 24
S = TicketStatus
OPEN = (S.MANUAL_TRIAGE, S.DRAFT_READY, S.INFO_REQUESTED, S.INFO_RECEIVED, S.ESCALATED, S.REOPENED)
DONE = (S.APPROVED, S.REJECTED, S.CLOSED)
# Open tickets that wait for staff (not for the customer's reply).
WAITING_FOR_STAFF = (S.MANUAL_TRIAGE, S.DRAFT_READY, S.INFO_RECEIVED, S.ESCALATED, S.REOPENED)


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _staff_out(db, agent: Agent) -> StaffOut:
    count = func.count(Ticket.ticket_id)
    mine = Ticket.assigned_agent_code == agent.agent_code
    out = StaffOut.model_validate(agent)
    out.open_tickets = db.scalar(select(count).where(mine, Ticket.status.in_(OPEN))) or 0
    out.pending_tickets = (
        db.scalar(select(count).where(mine, Ticket.status.in_(WAITING_FOR_STAFF))) or 0
    )
    out.resolved_tickets = (
        db.scalar(
            select(count).where(
                Ticket.reviewer_code == agent.agent_code,
                Ticket.status.in_(DONE),
                Ticket.resolved_at.is_not(None),
            )
        )
        or 0
    )
    return out


def _get_staff(db, agent_code: str) -> Agent:
    agent = db.get(Agent, agent_code, with_for_update=True)
    if agent is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Staff member not found")
    return agent


def _next_code(db) -> str:
    numbers = [
        int(m.group(1))
        for code in db.scalars(select(Agent.agent_code))
        if (m := re.fullmatch(r"AG-(\d+)", code))
    ]
    return f"AG-{max(numbers, default=0) + 1:03d}"


def _active_admins(db) -> int:
    return db.scalar(
        select(func.count(Agent.agent_code)).where(
            Agent.role == AgentRole.ADMIN, Agent.is_active.is_(True)
        )
    )


def _invite(db, agent: Agent, background: BackgroundTasks) -> None:
    created = password_reset.create_token(db, agent.email, kind="agent", minutes=INVITE_HOURS * 60)
    if created is None:
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS, "An invitation was sent moments ago."
        )
    _, token = created
    link = password_reset.reset_link(token, kind="agent")
    background.add_task(
        send_quietly, [staff_invite_email(agent.email, agent.display_name, link, INVITE_HOURS)]
    )


# ---------------------------------------------------------------------------
# Staff management
# ---------------------------------------------------------------------------
@router.get("/staff", response_model=list[StaffOut])
def list_staff(user: AdminUser, db: DbSession) -> list[StaffOut]:
    """Everyone, active first, with how many open tickets each person holds."""
    people = db.scalars(select(Agent).order_by(Agent.is_active.desc(), Agent.display_name))
    return [_staff_out(db, agent) for agent in people]


@router.post("/staff", response_model=StaffOut, status_code=status.HTTP_201_CREATED)
def create_staff(
    body: StaffCreate, user: AdminUser, db: DbSession, background: BackgroundTasks
) -> StaffOut:
    """Add an agent, lead or admin. They get an email to choose their own password."""
    exists = db.scalar(select(Agent).where(func.lower(Agent.email) == body.email))
    if exists:
        raise HTTPException(status.HTTP_409_CONFLICT, "A staff member with this email exists")
    agent = Agent(
        agent_code=_next_code(db),
        display_name=body.display_name,
        email=body.email,
        # A random password nobody knows: the person sets their own through the invitation.
        password_hash=hash_password(secrets.token_urlsafe(32)),
        role=body.role,
        queues=[queue.value for queue in body.queues],
        phone=body.phone or None,
    )
    db.add(agent)
    db.commit()
    security_log.record(
        db,
        "staff_created",
        "success",
        db.get(Agent, user.user_id),
        details={"target": agent.agent_code, "role": agent.role.value},
    )
    _invite(db, agent, background)
    return _staff_out(db, agent)


@router.patch("/staff/{agent_code}", response_model=StaffOut)
def update_staff(agent_code: str, body: StaffUpdate, user: AdminUser, db: DbSession) -> StaffOut:
    """Change name, role, specialist queues or active status; or clear a sign-in lock."""
    agent = _get_staff(db, agent_code)
    changes: dict = {}
    is_self = agent.agent_code == user.user_id

    if body.display_name is not None and body.display_name != agent.display_name:
        changes["display_name"] = body.display_name
        agent.display_name = body.display_name
    if body.queues is not None:
        queues = [queue.value for queue in body.queues]
        if queues != list(agent.queues or []):
            changes["queues"] = queues
            agent.queues = queues
    if body.role is not None and body.role != agent.role:
        if is_self:
            raise HTTPException(status.HTTP_409_CONFLICT, "You cannot change your own role")
        if agent.role == AgentRole.ADMIN and agent.is_active and _active_admins(db) <= 1:
            raise HTTPException(status.HTTP_409_CONFLICT, "Vaultify must keep at least one admin")
        changes["role"] = body.role.value
        agent.role = body.role
        agent.token_version = (agent.token_version or 0) + 1  # new role: sign in again
    if body.is_active is not None and body.is_active != agent.is_active:
        if is_self:
            raise HTTPException(status.HTTP_409_CONFLICT, "You cannot deactivate yourself")
        if not body.is_active and agent.role == AgentRole.ADMIN and _active_admins(db) <= 1:
            raise HTTPException(status.HTTP_409_CONFLICT, "Vaultify must keep at least one admin")
        changes["is_active"] = body.is_active
        agent.is_active = body.is_active
        if not body.is_active:
            agent.token_version = (agent.token_version or 0) + 1  # end their sessions now
            released = _release_tickets(db, agent, user.user_id)
            if released:
                changes["tickets_released"] = released
    if body.phone is not None and (body.phone or None) != agent.phone:
        changes["phone"] = "changed"  # the number itself is not written to the log
        agent.phone = body.phone or None
    if body.unlock and (agent.locked_until or agent.failed_logins):
        agent.locked_until, agent.failed_logins = None, 0
        changes["unlocked"] = True

    db.commit()
    if changes:
        event = "staff_deactivated" if changes.get("is_active") is False else "staff_updated"
        security_log.record(
            db,
            event,
            "success",
            db.get(Agent, user.user_id),
            details={"target": agent.agent_code, "changes": changes},
        )
    return _staff_out(db, agent)


def _release_tickets(db, agent: Agent, admin_code: str) -> int:
    """A deactivated person's open tickets go back to the queue (unassigned)."""
    tickets = db.scalars(
        select(Ticket).where(
            Ticket.assigned_agent_code == agent.agent_code, Ticket.status.in_(OPEN)
        )
    ).all()
    for ticket in tickets:
        db.add(
            AuditEvent(
                ticket_id=ticket.ticket_id,
                actor_type=ActorType.ADMIN,
                actor_code=admin_code,
                action=AuditAction.ASSIGNED,
                details={"from": agent.agent_code, "to": None, "reason": "staff deactivated"},
            )
        )
        ticket.assigned_agent_code = None
    return len(tickets)


@router.post("/staff/{agent_code}/invite", response_model=StaffOut)
def resend_invite(
    agent_code: str, user: AdminUser, db: DbSession, background: BackgroundTasks
) -> StaffOut:
    """Send the "choose your password" email again (e.g. the first one expired)."""
    agent = _get_staff(db, agent_code)
    if not agent.is_active:
        raise HTTPException(status.HTTP_409_CONFLICT, "Activate this person first")
    _invite(db, agent, background)
    return _staff_out(db, agent)


# ---------------------------------------------------------------------------
# Organisation-wide audit log
# ---------------------------------------------------------------------------
@router.get("/audit", response_model=AuditPage)
def audit_log(
    user: AdminUser,
    db: DbSession,
    action: Annotated[str | None, Query(max_length=40)] = None,
    actor: Annotated[str | None, Query(max_length=40)] = None,
    ticket_id: Annotated[str | None, Query(max_length=20)] = None,
    entity_type: Annotated[str | None, Query(max_length=20)] = None,
    days: Annotated[int, Query(ge=1, le=365)] = 30,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 25,
) -> AuditPage:
    """Every AI and human action (tickets, cards, customers, incidents, staff), newest first."""
    filters = [AuditEvent.created_at >= _now() - timedelta(days=days)]
    if action:
        filters.append(AuditEvent.action == action)
    if actor:
        filters.append(AuditEvent.actor_code == actor)
    if ticket_id:
        filters.append(AuditEvent.ticket_id == ticket_id.strip().upper())
    if entity_type:
        filters.append(AuditEvent.entity_type == entity_type)
    total = db.scalar(select(func.count(AuditEvent.audit_id)).where(*filters))
    rows = db.scalars(
        select(AuditEvent)
        .where(*filters)
        .order_by(AuditEvent.created_at.desc(), AuditEvent.audit_id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    return AuditPage(
        items=[AuditRow.model_validate(row) for row in rows],
        total=total,
        page=page,
        page_size=page_size,
    )


# ---------------------------------------------------------------------------
# Analytics
# ---------------------------------------------------------------------------
def _counts(db, column, labels: dict | None = None, *where) -> list[CountRow]:
    rows = db.execute(select(column, func.count()).where(*where).group_by(column)).all()
    result = [
        CountRow(label=(labels or {}).get(value, str(value)), count=count)
        for value, count in rows
        if value is not None
    ]
    return sorted(result, key=lambda row: -row.count)


@router.get("/analytics", response_model=Analytics)
def analytics(user: AdminUser, db: DbSession) -> Analytics:
    """Workload, outcomes and quality at a glance (computed live from the database)."""
    now = _now()
    count = func.count(Ticket.ticket_id)
    total = db.scalar(select(count)) or 0
    open_tickets = db.scalar(select(count).where(Ticket.status.in_(OPEN))) or 0
    done = db.scalar(select(count).where(Ticket.status.in_(DONE))) or 0
    reopened = db.scalar(select(count).where(Ticket.reopen_count > 0)) or 0
    escalated = db.scalar(select(count).where(Ticket.specialist_queue.is_not(None))) or 0
    avg_seconds = db.scalar(
        select(func.avg(func.extract("epoch", Ticket.resolved_at - Ticket.created_at))).where(
            Ticket.resolved_at.is_not(None)
        )
    )

    month_ago = now - timedelta(days=30)
    workload = []
    for agent in db.scalars(
        select(Agent).where(Agent.is_active.is_(True)).order_by(Agent.display_name)
    ):
        workload.append(
            AgentWorkload(
                agent_code=agent.agent_code,
                display_name=agent.display_name,
                open_assigned=db.scalar(
                    select(count).where(
                        Ticket.assigned_agent_code == agent.agent_code, Ticket.status.in_(OPEN)
                    )
                )
                or 0,
                resolved_30_days=db.scalar(
                    select(count).where(
                        Ticket.reviewer_code == agent.agent_code,
                        Ticket.resolved_at >= month_ago,
                    )
                )
                or 0,
            )
        )

    runs = db.scalar(select(func.count(AiRun.run_id)).where(AiRun.created_at >= month_ago)) or 0
    failed = (
        db.scalar(
            select(func.count(AiRun.run_id)).where(
                AiRun.created_at >= month_ago, AiRun.status == RunStatus.FAILED
            )
        )
        or 0
    )
    return Analytics(
        total_tickets=total,
        open_tickets=open_tickets,
        resolved_tickets=done,
        avg_resolution_hours=round(float(avg_seconds) / 3600, 1) if avg_seconds else None,
        reopen_rate=round(reopened / done, 3) if done else 0.0,
        escalation_rate=round(escalated / total, 3) if total else 0.0,
        by_status=_counts(db, Ticket.status, AGENT_STATUS_LABEL),
        by_priority=sorted(_counts(db, Ticket.priority), key=lambda row: row.label),
        by_product=_counts(db, Ticket.product),
        escalations_by_queue=_counts(db, Ticket.specialist_queue, SPECIALIST_QUEUE_LABEL),
        workload=workload,
        ai_runs_30_days=runs,
        ai_failure_rate=round(failed / runs, 3) if runs else 0.0,
        security_events_7_days=_counts(
            db,
            SecurityEvent.event_type,
            None,
            SecurityEvent.created_at >= now - timedelta(days=7),
        ),
    )


# ---------------------------------------------------------------------------
# Customer Management (admin only): simulated profiles, accounts and cards
# ---------------------------------------------------------------------------
CustomersViewer = Annotated[CurrentUser, require("customers.view")]
CardManager = Annotated[CurrentUser, require("cards.manage")]
OutcomeRecorder = Annotated[CurrentUser, require("payments.record_outcome")]
Assigner = Annotated[CurrentUser, require("tickets.assign_any")]


def _is_card_payment():
    return or_(
        Ticket.product.in_(card_admin.CARD_PAYMENT_PRODUCTS),
        Ticket.intent.in_(card_admin.CARD_PAYMENT_INTENTS),
    )


@router.get("/customers", response_model=CustomerPage)
def list_customers(
    user: CustomersViewer,
    db: DbSession,
    search: Annotated[str | None, Query(max_length=100)] = None,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 25,
) -> CustomerPage:
    """Registered (verified) customers, newest first; search by name, email or customer ID."""
    filters = [Customer.email_verified.is_(True)]
    if search:
        pattern = f"%{search.strip()}%"
        filters.append(
            or_(
                Customer.full_name.ilike(pattern),
                Customer.email.ilike(pattern),
                CustomerProfile.customer_number.ilike(pattern),
            )
        )
    base = select(Customer, CustomerProfile.customer_number).outerjoin(
        CustomerProfile, CustomerProfile.customer_id == Customer.customer_id
    )
    total = db.scalar(select(func.count()).select_from(base.where(*filters).subquery()))
    rows = db.execute(
        base.where(*filters)
        .order_by(Customer.created_at.desc(), Customer.customer_id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    items = []
    for customer, number in rows:
        cid = customer.customer_id
        cards = db.scalar(select(func.count(Card.card_id)).where(Card.customer_id == cid)) or 0
        blocked = db.scalar(
            select(func.count(Card.card_id)).where(
                Card.customer_id == cid, Card.status == CardStatus.BLOCKED
            )
        )
        open_tickets = db.scalar(
            select(func.count(Ticket.ticket_id)).where(
                Ticket.customer_id == cid, Ticket.status.in_(OPEN)
            )
        )
        complaints = db.scalar(
            select(func.count(Ticket.ticket_id)).where(
                Ticket.customer_id == cid, _is_card_payment()
            )
        )
        items.append(
            CustomerRow(
                customer_id=cid,
                customer_number=number,
                full_name=customer.full_name,
                email=customer.email,
                cards=cards,
                blocked_cards=blocked or 0,
                open_tickets=open_tickets or 0,
                card_payment_tickets=complaints or 0,
                created_at=customer.created_at,
            )
        )
    return CustomerPage(items=items, total=total or 0, page=page, page_size=page_size)


def _card_out(card: Card) -> AdminCardOut:
    return AdminCardOut(
        card_id=card.card_id,
        name=card.product.name,
        kind=card.product.kind.value,
        tier=card.product.tier.value,
        network=card.product.network.value,
        masked_number=f"•••• •••• •••• {card.last4}",
        expiry=f"{card.expiry_month:02d}/{card.expiry_year % 100:02d}",
        status=card.status.value,
        blocked_reason=card.blocked_reason,
        credit_limit=card.credit_limit,
        available_credit=card.available_credit,
    )


@router.get("/customers/{customer_id}", response_model=CustomerDetail)
def customer_detail(customer_id: int, user: CustomersViewer, db: DbSession) -> CustomerDetail:
    """One customer: profile, accounts, cards (masked), tickets and card actions."""
    from app.services.profiles.generator import accounts_of, cards_of

    customer = db.get(Customer, customer_id)
    if customer is None or not customer.email_verified:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Customer not found")
    profile = db.get(CustomerProfile, customer_id)
    accounts: list[BankAccount] = accounts_of(db, customer_id)
    cards = cards_of(db, customer_id)
    db.commit()  # keeps any card that just turned "expired"
    tickets = db.scalars(
        select(Ticket).where(Ticket.customer_id == customer_id).order_by(Ticket.created_at.desc())
    ).all()
    names = {c.card_id: c.product.name for c in cards}
    actions = db.scalars(
        select(CardAction)
        .where(CardAction.customer_id == customer_id)
        .order_by(CardAction.created_at.desc(), CardAction.action_id.desc())
    ).all()
    address = (
        f"{profile.address_line}, {profile.city}, {profile.state} {profile.pincode}"
        if profile
        else None
    )
    return CustomerDetail(
        customer_id=customer_id,
        customer_number=profile.customer_number if profile else None,
        full_name=customer.full_name,
        email=customer.email,
        phone=profile.phone if profile else None,
        date_of_birth=profile.date_of_birth if profile else None,
        address=address,
        occupation=profile.occupation if profile else None,
        accounts=[
            AdminAccountOut(
                account_type=a.account_type.value,
                masked_number=f"XXXX XXXX {a.number_last4}",
                ifsc=a.ifsc,
                branch_name=a.branch_name,
                balance=a.balance,
                available_balance=a.available_balance,
                status=a.status.value,
            )
            for a in accounts
        ],
        cards=[_card_out(c) for c in cards],
        tickets=[
            CustomerTicketRow(
                ticket_id=t.ticket_id,
                subject=t.subject,
                product=str(t.product),
                priority=str(t.priority),
                status_label=AGENT_STATUS_LABEL[t.status],
                assigned_agent_name=t.assigned_agent.display_name if t.assigned_agent else None,
                card_or_payment=card_admin.is_card_payment_case(t),
                created_at=t.created_at,
            )
            for t in tickets
        ],
        card_actions=[
            CardActionOut(
                action_id=a.action_id,
                card_name=names.get(a.card_id, "Card"),
                action=a.action.value,
                from_status=a.from_status.value,
                to_status=a.to_status.value,
                reason=a.reason.value if a.reason else None,
                note=a.note,
                ticket_id=a.ticket_id,
                admin_code=a.admin_code,
                verified=a.verified,
                created_at=a.created_at,
            )
            for a in actions
        ],
    )


# ---------------------------------------------------------------------------
# Card operations (admin only, simulated cards): block and unblock
# ---------------------------------------------------------------------------
def _get_card(db, card_id: int) -> Card:
    # Lock the card row first (two admins can never change the same card at once), then
    # load it with its product details.
    db.execute(select(Card.card_id).where(Card.card_id == card_id).with_for_update())
    card = db.get(Card, card_id)
    if card is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Card not found")
    return card


@router.post("/cards/{card_id}/block", response_model=AdminCardOut)
def block_card(
    card_id: int,
    body: BlockCardRequest,
    user: CardManager,
    db: DbSession,
    background: BackgroundTasks,
) -> AdminCardOut:
    card = _get_card(db, card_id)
    try:
        card_admin.block_card(db, user, card, body.reason, body.note, body.ticket_id)
    except card_admin.CardRuleError as error:
        raise HTTPException(status.HTTP_409_CONFLICT, str(error)) from error
    customer = card_admin.customer_of(db, card)
    reason = body.reason.value.replace("_", " ")
    background.add_task(
        send_quietly,
        [card_status_email(customer.email, customer.full_name, card.product.name, True, reason)],
    )
    return _card_out(card)


@router.post("/cards/{card_id}/unblock", response_model=AdminCardOut)
def unblock_card(
    card_id: int,
    body: UnblockCardRequest,
    user: CardManager,
    db: DbSession,
    background: BackgroundTasks,
) -> AdminCardOut:
    card = _get_card(db, card_id)
    try:
        card_admin.unblock_card(db, user, card, body.ticket_id, body.note, body.admin_password)
    except card_admin.VerificationError as error:
        raise HTTPException(status.HTTP_403_FORBIDDEN, str(error)) from error
    except card_admin.CardRuleError as error:
        raise HTTPException(status.HTTP_409_CONFLICT, str(error)) from error
    customer = card_admin.customer_of(db, card)
    background.add_task(
        send_quietly,
        [card_status_email(customer.email, customer.full_name, card.product.name, False)],
    )
    return _card_out(card)


# ---------------------------------------------------------------------------
# Payment-related support cases (admin only)
# ---------------------------------------------------------------------------
@router.get("/payment-cases", response_model=list[PaymentCaseRow])
def payment_cases(
    user: CustomersViewer,
    db: DbSession,
    view: Annotated[str, Query(pattern="^(open|all)$")] = "open",
    limit: Annotated[int, Query(ge=1, le=200)] = 100,
) -> list[PaymentCaseRow]:
    """Card and payment tickets, with the latest outcome an admin recorded."""
    filters = [_is_card_payment()]
    if view == "open":
        filters.append(Ticket.status.in_(OPEN))
    tickets = db.scalars(
        select(Ticket).where(*filters).order_by(Ticket.created_at.desc()).limit(limit)
    ).all()
    rows = []
    for t in tickets:
        latest = db.scalar(
            select(AuditEvent)
            .where(
                AuditEvent.ticket_id == t.ticket_id,
                AuditEvent.action == AuditAction.PAYMENT_OUTCOME_RECORDED,
            )
            .order_by(AuditEvent.created_at.desc(), AuditEvent.audit_id.desc())
            .limit(1)
        )
        rows.append(
            PaymentCaseRow(
                ticket_id=t.ticket_id,
                customer_id=t.customer_id,
                customer_name=t.customer_name,
                subject=t.subject,
                product=str(t.product),
                intent=t.intent,
                priority=str(t.priority),
                status_label=AGENT_STATUS_LABEL[t.status],
                assigned_agent_name=t.assigned_agent.display_name if t.assigned_agent else None,
                latest_outcome=latest.details.get("outcome") if latest else None,
                created_at=t.created_at,
            )
        )
    return rows


@router.post("/tickets/{ticket_id}/payment-outcome", response_model=PaymentCaseRow)
def record_payment_outcome(
    ticket_id: str, body: PaymentOutcomeRequest, user: OutcomeRecorder, db: DbSession
) -> PaymentCaseRow:
    """Record how a card or payment case ended (simulated: no real money moves)."""
    ticket = db.get(Ticket, ticket_id)
    if ticket is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Ticket not found")
    try:
        card_admin.record_payment_outcome(db, user, ticket, body.outcome, body.note)
    except card_admin.CardRuleError as error:
        raise HTTPException(status.HTTP_409_CONFLICT, str(error)) from error
    return PaymentCaseRow(
        ticket_id=ticket.ticket_id,
        customer_id=ticket.customer_id,
        customer_name=ticket.customer_name,
        subject=ticket.subject,
        product=str(ticket.product),
        intent=ticket.intent,
        priority=str(ticket.priority),
        status_label=AGENT_STATUS_LABEL[ticket.status],
        assigned_agent_name=ticket.assigned_agent.display_name if ticket.assigned_agent else None,
        latest_outcome=body.outcome.value,
        created_at=ticket.created_at,
    )


# ---------------------------------------------------------------------------
# Ticket Assignment board (admins and leads)
# ---------------------------------------------------------------------------
@router.get("/assignments", response_model=AssignmentBoard)
def assignment_board(
    user: Assigner,
    db: DbSession,
    agent: Annotated[str | None, Query(max_length=20)] = None,
    unassigned: bool = False,
    view: Annotated[str, Query(pattern="^(open|all)$")] = "open",
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 25,
) -> AssignmentBoard:
    """Every ticket with its assigned agent, plus each person's open workload."""
    filters = []
    if view == "open":
        filters.append(Ticket.status.in_(OPEN))
    if unassigned:
        filters.append(Ticket.assigned_agent_code.is_(None))
    elif agent:
        filters.append(Ticket.assigned_agent_code == agent)
    total = db.scalar(select(func.count(Ticket.ticket_id)).where(*filters)) or 0
    tickets = db.scalars(
        select(Ticket)
        .where(*filters)
        .order_by(Ticket.updated_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    workload = [
        WorkloadRow(
            agent_code=a.agent_code,
            display_name=a.display_name,
            open=db.scalar(
                select(func.count(Ticket.ticket_id)).where(
                    Ticket.assigned_agent_code == a.agent_code, Ticket.status.in_(OPEN)
                )
            )
            or 0,
        )
        for a in db.scalars(
            select(Agent).where(Agent.is_active.is_(True)).order_by(Agent.display_name)
        )
    ]
    unassigned_open = db.scalar(
        select(func.count(Ticket.ticket_id)).where(
            Ticket.assigned_agent_code.is_(None), Ticket.status.in_(OPEN)
        )
    )
    return AssignmentBoard(
        items=[
            AssignmentRow(
                ticket_id=t.ticket_id,
                customer_name=t.customer_name,
                subject=t.subject,
                priority=str(t.priority),
                status=t.status.value,
                status_label=AGENT_STATUS_LABEL[t.status],
                assigned_agent_code=t.assigned_agent_code,
                assigned_agent_name=t.assigned_agent.display_name if t.assigned_agent else None,
                specialist_queue_label=lifecycle.queue_label(t.specialist_queue),
                updated_at=t.updated_at,
            )
            for t in tickets
        ],
        total=total,
        page=page,
        page_size=page_size,
        unassigned_open=unassigned_open or 0,
        workload=workload,
    )


@router.post("/assignments/bulk", response_model=BulkAssignResult)
def bulk_assign(body: BulkAssignRequest, user: Assigner, db: DbSession) -> BulkAssignResult:
    """Assign (or unassign) several tickets at once. The same rules as one at a time:
    no closed tickets, active staff only, and escalated tickets only to their team."""
    from app.api.agent import _assign

    target = None
    if body.agent_code:
        target = db.get(Agent, body.agent_code)
        if target is None or not target.is_active:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Unknown or inactive staff")
    updated, skipped = [], {}
    for ticket_id in dict.fromkeys(body.ticket_ids):  # each ticket once, in order
        ticket = db.get(Ticket, ticket_id, with_for_update=True)
        if ticket is None:
            skipped[ticket_id] = "not found"
            continue
        if ticket.status == S.CLOSED:
            skipped[ticket_id] = "closed"
            continue
        if (
            target is not None
            and ticket.status == S.ESCALATED
            and str(ticket.specialist_queue) not in (target.queues or [])
            and not lifecycle.is_manager(target.role.value)
        ):
            skipped[ticket_id] = f"{target.display_name} is not in that specialist team"
            continue
        _assign(db, ticket, body.agent_code, user.user_id)
        updated.append(ticket_id)
    db.commit()
    return BulkAssignResult(updated=updated, skipped=skipped)


# ---------------------------------------------------------------------------
# Incidents (leads and admins): review, confirm, dismiss, resolve, approve the update
# ---------------------------------------------------------------------------
IncidentManager = Annotated[CurrentUser, require("incidents.manage")]


def _get_incident(db, incident_id: str) -> Incident:
    incident = db.get(Incident, incident_id, with_for_update=True)
    if incident is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Incident not found")
    return incident


def _incident_detail(db, incident: Incident) -> IncidentDetail:
    links = db.execute(
        select(IncidentTicket, Ticket)
        .join(Ticket, Ticket.ticket_id == IncidentTicket.ticket_id)
        .where(IncidentTicket.incident_id == incident.incident_id)
        .order_by(IncidentTicket.linked_at)
    ).all()
    history = db.scalars(
        select(AuditEvent)
        .where(AuditEvent.entity_type == "incident", AuditEvent.entity_id == incident.incident_id)
        .order_by(AuditEvent.created_at, AuditEvent.audit_id)
    ).all()
    return IncidentDetail(
        incident_id=incident.incident_id,
        status=incident.status.value,
        title=incident.title,
        description=incident.description,
        common_complaints=incident.common_complaints,
        category=incident.category,
        ticket_count=incident.ticket_count,
        customers=len(incident_admin.affected_customers(db, incident)),
        suggested_response=incident.suggested_response,
        approved_response=incident.approved_response,
        response_approved_by=incident.response_approved_by,
        response_approved_at=incident.response_approved_at,
        detected_at=incident.detected_at,
        confirmed_by=incident.confirmed_by,
        confirmed_at=incident.confirmed_at,
        resolved_by=incident.resolved_by,
        resolved_at=incident.resolved_at,
        dismissed_by=incident.dismissed_by,
        dismissed_at=incident.dismissed_at,
        ai_run_id=str(incident.ai_run_id) if incident.ai_run_id else None,
        tickets=[
            IncidentTicketRow(
                ticket_id=t.ticket_id,
                customer_name=t.customer_name,
                subject=t.subject,
                status_label=AGENT_STATUS_LABEL[t.status],
                similarity=link.similarity,
                linked_by=link.linked_by,
                linked_at=link.linked_at,
            )
            for link, t in links
        ],
        history=[
            IncidentHistoryRow(
                action=h.action.value if hasattr(h.action, "value") else str(h.action),
                actor_code=h.actor_code,
                details=h.details or {},
                created_at=h.created_at,
            )
            for h in history
        ],
    )


@router.get("/incidents", response_model=list[IncidentRow])
def list_incidents(
    user: IncidentManager,
    db: DbSession,
    status_filter: Annotated[
        str | None, Query(alias="status", pattern="^(suspected|confirmed|resolved|dismissed)$")
    ] = None,
) -> list[IncidentRow]:
    """Incidents, newest first (suspected ones are waiting for a person's review)."""
    query = select(Incident).order_by(Incident.detected_at.desc())
    if status_filter:
        query = query.where(Incident.status == status_filter)
    return [
        IncidentRow(
            incident_id=i.incident_id,
            status=i.status.value,
            title=i.title,
            category=i.category,
            ticket_count=i.ticket_count,
            customers=len(incident_admin.affected_customers(db, i)),
            detected_at=i.detected_at,
            has_approved_response=bool(i.approved_response),
        )
        for i in db.scalars(query.limit(200))
    ]


@router.get("/incidents/{incident_id}", response_model=IncidentDetail)
def incident_detail(incident_id: str, user: IncidentManager, db: DbSession) -> IncidentDetail:
    incident = db.get(Incident, incident_id)
    if incident is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Incident not found")
    return _incident_detail(db, incident)


def _move(db, user, incident_id: str, action: str, note: str | None) -> IncidentDetail:
    incident = _get_incident(db, incident_id)
    try:
        incident_admin.change_status(db, user, incident, action, note)
    except incident_admin.IncidentRuleError as error:
        raise HTTPException(status.HTTP_409_CONFLICT, str(error)) from error
    db.commit()
    return _incident_detail(db, incident)


@router.post("/incidents/{incident_id}/confirm", response_model=IncidentDetail)
def confirm_incident(
    incident_id: str, body: IncidentActionRequest, user: IncidentManager, db: DbSession
) -> IncidentDetail:
    """A person confirms the outage (the AI never does). Affected customers are told only
    once an update has been approved."""
    return _move(db, user, incident_id, "confirm", body.note)


@router.post("/incidents/{incident_id}/dismiss", response_model=IncidentDetail)
def dismiss_incident(
    incident_id: str, body: IncidentActionRequest, user: IncidentManager, db: DbSession
) -> IncidentDetail:
    return _move(db, user, incident_id, "dismiss", body.note)


@router.post("/incidents/{incident_id}/resolve", response_model=IncidentDetail)
def resolve_incident(
    incident_id: str, body: IncidentActionRequest, user: IncidentManager, db: DbSession
) -> IncidentDetail:
    """The outage is over. Customers are told; tickets still waiting can be answered all at
    once from Incident Groups (the group reply also works after resolving)."""
    return _move(db, user, incident_id, "resolve", body.note)


@router.put("/incidents/{incident_id}/response", response_model=IncidentDetail)
def approve_incident_response(
    incident_id: str, body: IncidentResponseUpdate, user: IncidentManager, db: DbSession
) -> IncidentDetail:
    """Approve (and possibly edit) the customer-facing update drafted by the AI."""
    incident = _get_incident(db, incident_id)
    try:
        incident_admin.approve_response(db, user, incident, body.approved_response)
    except incident_admin.IncidentRuleError as error:
        raise HTTPException(status.HTTP_409_CONFLICT, str(error)) from error
    db.commit()
    return _incident_detail(db, incident)


@router.post("/incidents/{incident_id}/tickets", response_model=IncidentDetail)
def link_incident_ticket(
    incident_id: str, body: LinkTicketRequest, user: IncidentManager, db: DbSession
) -> IncidentDetail:
    incident = _get_incident(db, incident_id)
    ticket = db.get(Ticket, body.ticket_id.strip().upper())
    if ticket is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Ticket not found")
    try:
        incident_admin.link_ticket(db, user, incident, ticket)
    except incident_admin.IncidentRuleError as error:
        raise HTTPException(status.HTTP_409_CONFLICT, str(error)) from error
    db.commit()
    return _incident_detail(db, incident)


@router.delete("/incidents/{incident_id}/tickets/{ticket_id}", response_model=IncidentDetail)
def unlink_incident_ticket(
    incident_id: str, ticket_id: str, user: IncidentManager, db: DbSession
) -> IncidentDetail:
    incident = _get_incident(db, incident_id)
    try:
        incident_admin.unlink_ticket(db, user, incident, ticket_id)
    except incident_admin.IncidentRuleError as error:
        raise HTTPException(status.HTTP_409_CONFLICT, str(error)) from error
    db.commit()
    return _incident_detail(db, incident)
