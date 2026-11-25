"""Support Agent Portal endpoints: dashboard, queue, review, actions, feedback, knowledge loop.

Every route requires a signed-in staff member (agent, lead or admin). Promoting
knowledge-base suggestions is admin-only.
"""

from datetime import datetime, timezone
from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, HTTPException, Query, status
from sqlalchemy import case, func, or_, select

from app.api.deps import AdminUser, AgentUser, DbSession
from app.db.enums import (
    AGENT_STATUS_LABEL,
    ActorType,
    AuditAction,
    DraftType,
    KbSuggestionStatus,
    Priority,
    RunStatus,
    TicketStatus,
)
from app.db.models import AiFeedback, AuditEvent, KbSuggestion, SecurityEvent, Ticket
from app.schemas.agent import (
    AgentTicketDetail,
    AuditEventOut,
    DashboardStats,
    FeedbackOut,
    KbDecision,
    KbReview,
    KbSuggestionCreate,
    KbSuggestionOut,
    QueueItem,
    QueuePage,
    RunOut,
    RunWithTrace,
    SecurityEventOut,
    SourceOut,
)
from app.schemas.ticket import AgentAction, AgentActionType, AttachmentOut, FeedbackCreate
from app.services.email import send_quietly
from app.services.notifications import ticket_update_email
from app.services.ticket_pipeline import reanalyse_ticket
from app.services.workflow import (
    ACTION_TO_STATUS,
    InvalidTransitionError,
    allowed_actions,
    ensure_transition,
)

router = APIRouter(prefix="/agent", tags=["agent"])

S = TicketStatus
OPEN_STATUSES = (
    S.MANUAL_TRIAGE,
    S.DRAFT_READY,
    S.INFO_REQUESTED,
    S.INFO_RECEIVED,
    S.ESCALATED,
)
# Waiting for a staff decision (the dashboard's "Pending Review").
PENDING_STATUSES = (S.MANUAL_TRIAGE, S.DRAFT_READY, S.INFO_RECEIVED, S.ESCALATED)
PRIORITY_ORDER = case(
    {Priority.P1: 1, Priority.P2: 2, Priority.P3: 3, Priority.P4: 4}, value=Ticket.priority
)
TICKET_NOT_FOUND = HTTPException(status.HTTP_404_NOT_FOUND, "Ticket not found")


def _get_ticket(db, ticket_id: str, lock: bool = False) -> Ticket:
    """Load a ticket. lock=True stops two agents changing the same ticket at once."""
    ticket = db.get(Ticket, ticket_id, with_for_update=lock)
    if ticket is None:
        raise TICKET_NOT_FOUND
    return ticket


def _audit(db, ticket_id: str, actor: str, action: AuditAction, details: dict | None = None):
    db.add(
        AuditEvent(
            ticket_id=ticket_id,
            actor_type=ActorType.AGENT,
            actor_code=actor,
            action=action,
            details=details or {},
        )
    )


def _detail(ticket: Ticket) -> AgentTicketDetail:
    latest_run = ticket.ai_runs[-1] if ticket.ai_runs else None
    return AgentTicketDetail(
        ticket_id=ticket.ticket_id,
        status=ticket.status,
        status_label=AGENT_STATUS_LABEL[ticket.status],
        product=ticket.product,
        subject=ticket.subject,
        description=ticket.redacted_description,
        customer_name=ticket.customer_name,
        customer_email=ticket.email,
        created_at=ticket.created_at,
        updated_at=ticket.updated_at,
        intent=ticket.intent,
        category=ticket.category,
        sentiment=ticket.sentiment,
        summary=ticket.summary,
        recommended_action=ticket.recommended_action,
        confidence_level=ticket.confidence_level,
        confidence_score=ticket.confidence_score,
        confidence_reasons=ticket.confidence_reasons or [],
        ai_suggested_priority=ticket.ai_suggested_priority,
        priority=ticket.priority,
        priority_reason=ticket.priority_reason,
        priority_overridden=ticket.priority_overridden,
        draft_type=ticket.draft_type,
        draft_reply=ticket.draft_reply,
        final_reply=ticket.final_reply,
        info_request_message=ticket.info_request_message,
        customer_note=ticket.customer_note,
        attachments=[
            AttachmentOut.model_validate(a, from_attributes=True) for a in ticket.attachments
        ],
        sources=[
            SourceOut.model_validate(s) for s in sorted(ticket.sources, key=lambda s: -s.score)
        ],
        latest_run=RunOut.model_validate(latest_run) if latest_run else None,
        reviewer_code=ticket.reviewer_code,
        allowed_actions=allowed_actions(ticket.status),
    )


# ---------------------------------------------------------------------------
# Dashboard and queue
# ---------------------------------------------------------------------------
@router.get("/dashboard", response_model=DashboardStats)
def dashboard(user: AgentUser, db: DbSession) -> DashboardStats:
    """The numbers at the top of the agent dashboard."""
    today = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
    count = func.count(Ticket.ticket_id)
    total = db.scalar(select(count))
    created_today = db.scalar(select(count).where(Ticket.created_at >= today))
    pending = db.scalar(select(count).where(Ticket.status.in_(PENDING_STATUSES)))
    approved = db.scalar(select(count).where(Ticket.status.in_((S.APPROVED, S.CLOSED))))
    rejected = db.scalar(select(count).where(Ticket.status == S.REJECTED))
    avg_seconds = db.scalar(
        select(func.avg(func.extract("epoch", Ticket.resolved_at - Ticket.created_at))).where(
            Ticket.resolved_at.is_not(None)
        )
    )
    return DashboardStats(
        total_tickets=total,
        created_today=created_today,
        pending_review=pending,
        approved=approved,
        rejected=rejected,
        avg_review_minutes=round(float(avg_seconds) / 60, 1) if avg_seconds else None,
    )


@router.get("/tickets", response_model=QueuePage)
def ticket_queue(
    user: AgentUser,
    db: DbSession,
    priority: Priority | None = None,
    view: Annotated[str, Query(pattern="^(open|all)$")] = "open",
    search: Annotated[str | None, Query(max_length=100)] = None,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 10,
) -> QueuePage:
    """The ticket queue: P1 first, then oldest first. Search by ID, customer or subject."""
    filters = []
    if view == "open":
        filters.append(Ticket.status.in_(OPEN_STATUSES))
    if search:
        pattern = f"%{search.strip()}%"
        filters.append(
            or_(
                Ticket.ticket_id.ilike(pattern),
                Ticket.customer_name.ilike(pattern),
                Ticket.subject.ilike(pattern),
            )
        )

    # Counts for the filter chips ignore the priority filter itself.
    rows = db.execute(
        select(Ticket.priority, func.count()).where(*filters).group_by(Ticket.priority)
    )
    counts = {p.value: 0 for p in Priority}
    for value, number in rows:
        counts[value.value] = number
    counts["all"] = sum(counts.values())

    if priority:
        filters.append(Ticket.priority == priority)
    total = db.scalar(select(func.count(Ticket.ticket_id)).where(*filters))
    tickets = db.scalars(
        select(Ticket)
        .where(*filters)
        .order_by(PRIORITY_ORDER, Ticket.created_at)
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    items = [
        QueueItem(
            ticket_id=t.ticket_id,
            customer_name=t.customer_name,
            subject=t.subject,
            priority=t.priority,
            confidence_level=t.confidence_level,
            confidence_score=t.confidence_score,
            status=t.status,
            status_label=AGENT_STATUS_LABEL[t.status],
            updated_at=t.updated_at,
        )
        for t in tickets
    ]
    return QueuePage(items=items, total=total, page=page, page_size=page_size, counts=counts)


# ---------------------------------------------------------------------------
# Review screen
# ---------------------------------------------------------------------------
@router.get("/tickets/{ticket_id}", response_model=AgentTicketDetail)
def ticket_review(ticket_id: str, user: AgentUser, db: DbSession) -> AgentTicketDetail:
    """Everything the review screen shows: AI analysis, sources, draft and provenance."""
    return _detail(_get_ticket(db, ticket_id))


@router.get("/tickets/{ticket_id}/audit", response_model=list[AuditEventOut])
def ticket_audit(ticket_id: str, user: AgentUser, db: DbSession) -> list[AuditEvent]:
    """The History & Audit tab: every event, oldest first."""
    _get_ticket(db, ticket_id)
    query = (
        select(AuditEvent)
        .where(AuditEvent.ticket_id == ticket_id)
        .order_by(AuditEvent.created_at, AuditEvent.audit_id)  # ID breaks ties in one save
    )
    return list(db.scalars(query))


@router.get("/tickets/{ticket_id}/trace", response_model=list[RunWithTrace])
def ticket_trace(ticket_id: str, user: AgentUser, db: DbSession) -> list:
    """The Trace tab: each AI run for this ticket with its timed stages."""
    return _get_ticket(db, ticket_id).ai_runs


@router.post("/tickets/{ticket_id}/actions", response_model=AgentTicketDetail)
def act_on_ticket(
    ticket_id: str,
    body: AgentAction,
    user: AgentUser,
    db: DbSession,
    background: BackgroundTasks,
) -> AgentTicketDetail:
    """Approve, reject, escalate, request information or close a ticket."""
    ticket = _get_ticket(db, ticket_id, lock=True)
    target = ACTION_TO_STATUS[body.action]
    try:
        ensure_transition(ticket.status, target)
    except InvalidTransitionError as error:
        raise HTTPException(status.HTTP_409_CONFLICT, str(error)) from error

    now = datetime.now(timezone.utc)
    agent = user.user_id

    if body.new_priority and body.new_priority != ticket.priority:
        _audit(
            db,
            ticket_id,
            agent,
            AuditAction.PRIORITY_CHANGED_BY_AGENT,
            {"from": ticket.priority, "to": body.new_priority, "reason": body.reason},
        )
        ticket.priority = body.new_priority
        ticket.priority_reason = f"Changed by {agent}: {body.reason or 'no reason given'}"

    if body.action == AgentActionType.APPROVE:
        if body.final_reply != ticket.draft_reply:
            _audit(db, ticket_id, agent, AuditAction.AGENT_EDITED, {"edited": "final_reply"})
        ticket.final_reply = body.final_reply
        ticket.resolved_at = now
        _audit(db, ticket_id, agent, AuditAction.APPROVED)
    elif body.action == AgentActionType.REJECT:
        # Rejecting is a decision on the ticket: the reason is the customer's answer.
        ticket.final_reply = body.reason
        ticket.resolved_at = now
        _audit(db, ticket_id, agent, AuditAction.REJECTED, {"reason": body.reason})
    elif body.action == AgentActionType.ESCALATE:
        _audit(db, ticket_id, agent, AuditAction.ESCALATED, {"reason": body.reason})
    elif body.action == AgentActionType.REQUEST_INFO:
        ticket.info_request_message = body.info_request_message
        _audit(db, ticket_id, agent, AuditAction.INFO_REQUESTED)
    elif body.action == AgentActionType.CLOSE:
        ticket.closed_at = now
        _audit(db, ticket_id, agent, AuditAction.CLOSED)

    ticket.status = target
    ticket.reviewer_code = agent
    db.commit()
    db.refresh(ticket)
    update = ticket_update_email(ticket)  # every action here is a customer-visible update
    if update:
        background.add_task(send_quietly, [update])
    return _detail(ticket)


@router.post("/tickets/{ticket_id}/redraft", response_model=AgentTicketDetail)
def redraft(ticket_id: str, user: AgentUser, db: DbSession) -> AgentTicketDetail:
    """Ask the AI for a fresh analysis and draft for a ticket in manual triage."""
    ticket = _get_ticket(db, ticket_id, lock=True)
    if ticket.status != S.MANUAL_TRIAGE:
        raise HTTPException(
            status.HTTP_409_CONFLICT, "Only tickets in manual triage can be redrafted"
        )
    run = reanalyse_ticket(db, ticket)
    if run.status == RunStatus.FAILED:  # keep the status; the failed run is still recorded
        db.commit()
        db.refresh(ticket)
        return _detail(ticket)
    target = S.MANUAL_TRIAGE if ticket.draft_type == DraftType.SAFE_ACK else S.DRAFT_READY
    if target != ticket.status:
        ensure_transition(ticket.status, target)
        ticket.status = target
    db.commit()
    db.refresh(ticket)
    return _detail(ticket)


# ---------------------------------------------------------------------------
# Feedback on the AI
# ---------------------------------------------------------------------------
@router.post(
    "/tickets/{ticket_id}/feedback",
    response_model=FeedbackOut,
    status_code=status.HTTP_201_CREATED,
)
def give_feedback(
    ticket_id: str, body: FeedbackCreate, user: AgentUser, db: DbSession
) -> AiFeedback:
    """Rate the latest AI run for this ticket (the Add Feedback button)."""
    ticket = _get_ticket(db, ticket_id)
    if not ticket.ai_runs:
        raise HTTPException(status.HTTP_409_CONFLICT, "This ticket has no AI run to rate")
    feedback = AiFeedback(
        run_id=ticket.ai_runs[-1].run_id,
        ticket_id=ticket_id,
        reviewer_code=user.user_id,
        helpful=body.helpful,
        edit_level=body.edit_level,
        reviewer_comment=body.comment,
    )
    db.add(feedback)
    db.commit()
    return feedback


# ---------------------------------------------------------------------------
# Knowledge loop: agents suggest, the admin decides
# ---------------------------------------------------------------------------
@router.post(
    "/tickets/{ticket_id}/kb-suggestions",
    response_model=KbSuggestionOut,
    status_code=status.HTTP_201_CREATED,
)
def suggest_for_kb(
    ticket_id: str, body: KbSuggestionCreate, user: AgentUser, db: DbSession
) -> KbSuggestion:
    """'Suggest for knowledge base': nothing changes in the KB until an admin approves."""
    _get_ticket(db, ticket_id)
    suggestion = KbSuggestion(
        ticket_id=ticket_id, proposed_text=body.proposed_text, created_by=user.user_id
    )
    db.add(suggestion)
    db.flush()
    _audit(
        db,
        ticket_id,
        user.user_id,
        AuditAction.KB_SUGGESTION_CREATED,
        {"suggestion_id": suggestion.suggestion_id},
    )
    db.commit()
    return suggestion


@router.get("/kb-suggestions", response_model=list[KbSuggestionOut])
def list_kb_suggestions(
    user: AgentUser, db: DbSession, status_filter: KbSuggestionStatus | None = None
) -> list[KbSuggestion]:
    query = select(KbSuggestion).order_by(KbSuggestion.created_at.desc())
    if status_filter:
        query = query.where(KbSuggestion.status == status_filter)
    return list(db.scalars(query))


@router.post("/kb-suggestions/{suggestion_id}/review", response_model=KbSuggestionOut)
def review_kb_suggestion(
    suggestion_id: int, body: KbReview, user: AdminUser, db: DbSession
) -> KbSuggestion:
    """Admin only: promote (approve for the KB) or discard a suggestion."""
    suggestion = db.get(KbSuggestion, suggestion_id, with_for_update=True)
    if suggestion is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Suggestion not found")
    if suggestion.status != KbSuggestionStatus.PENDING:
        raise HTTPException(status.HTTP_409_CONFLICT, "This suggestion was already reviewed")

    promote = body.decision == KbDecision.PROMOTE
    suggestion.status = KbSuggestionStatus.PROMOTED if promote else KbSuggestionStatus.DISCARDED
    suggestion.reviewed_by = user.user_id
    suggestion.reviewed_at = datetime.now(timezone.utc)
    _audit(
        db,
        suggestion.ticket_id,
        user.user_id,
        AuditAction.KB_SUGGESTION_PROMOTED if promote else AuditAction.KB_SUGGESTION_DISCARDED,
        {"suggestion_id": suggestion_id},
    )
    db.commit()
    return suggestion


# ---------------------------------------------------------------------------
# Security event log (admin only)
# ---------------------------------------------------------------------------
@router.get("/security-events", response_model=list[SecurityEventOut])
def security_events(
    user: AdminUser,
    db: DbSession,
    event_type: Annotated[str | None, Query(max_length=40)] = None,
    outcome: Annotated[str | None, Query(pattern="^(success|failure|blocked)$")] = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
) -> list[SecurityEvent]:
    """Newest first: sign-ins, failures, lockouts, resets and sign-outs."""
    query = select(SecurityEvent).order_by(
        SecurityEvent.created_at.desc(), SecurityEvent.event_id.desc()
    )
    if event_type:
        query = query.where(SecurityEvent.event_type == event_type)
    if outcome:
        query = query.where(SecurityEvent.outcome == outcome)
    return list(db.scalars(query.limit(limit)))
