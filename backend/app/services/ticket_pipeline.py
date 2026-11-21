"""The ticket pipeline: from the customer's raw text to a saved, analysed ticket.

    validate -> redact PII -> AI analysis -> business rules -> retrieve policy
    -> draft reply -> grounding check -> confidence -> save (ticket, run, trace, audit)

Every stage is timed under one trace ID. If the AI fails at any point, the ticket is
still saved: it goes to manual triage with a safe acknowledgement instead of a draft.
"""

from dataclasses import dataclass, field
from datetime import datetime

from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai.factory import get_provider
from app.ai.grounding import check_grounding
from app.ai.provider import (
    CUSTOMER_PLACEHOLDER,
    SAFE_ACKNOWLEDGEMENT,
    AIError,
    AIProvider,
    DraftRequest,
    PolicyPassage,
)
from app.ai.retrieval import RetrievedPassage, get_retriever
from app.core.config import get_settings
from app.db.enums import (
    ActorType,
    AuditAction,
    ConfidenceLevel,
    DraftType,
    ErrorCategory,
    KbIndex,
    RunStatus,
    RunType,
    TicketStatus,
)
from app.db.models import (
    AiRun,
    AuditEvent,
    Customer,
    Ticket,
    TicketSource,
    ticket_number_seq,
)
from app.schemas.ai import TicketAnalysis
from app.schemas.ticket import TicketCreate
from app.services.pii import redact
from app.services.run_recorder import RunRecorder
from app.services.triage import ALLOWED_INTENTS, assess_confidence, decide_priority

# Passages scoring below this are not shown to the model or saved as sources.
MIN_SOURCE_SCORE = 0.5


@dataclass
class _Outcome:
    """What the AI stages produced (left empty where the AI failed or was skipped)."""

    analysis: TicketAnalysis | None = None
    passages: list[RetrievedPassage] = field(default_factory=list)
    draft: str | None = None
    grounded: bool = False
    grounding_reasons: list[str] = field(default_factory=list)
    error: ErrorCategory | None = None


def next_ticket_id(db: Session) -> str:
    number = db.execute(select(ticket_number_seq.next_value())).scalar_one()
    return f"VLT-{datetime.now().year}-{number}"


def _analyse(
    provider: AIProvider,
    recorder: RunRecorder,
    subject: str,
    text: str,
    product: str,
    outcome: _Outcome,
) -> None:
    """Stage: ask the model for intent, sentiment, summary and a suggested priority."""
    try:
        with recorder.span("llm_analysis"):
            response = provider.analyze_ticket(subject, text, product)
            recorder.add_tokens(response.tokens_in, response.tokens_out)
            try:
                outcome.analysis = TicketAnalysis.model_validate_json(response.content)
            except ValidationError as error:
                raise AIError(ErrorCategory.INVALID_OUTPUT, "analysis failed validation") from error
    except AIError as error:
        outcome.error = error.category
    except Exception:  # anything unexpected must not stop the ticket being saved
        outcome.error = ErrorCategory.UNKNOWN


def _draft(
    provider: AIProvider, recorder: RunRecorder, subject: str, text: str, outcome: _Outcome
) -> None:
    """Stages: find policy passages, draft a reply from them, check it is grounded."""
    analysis = outcome.analysis
    with recorder.span("retrieval"):
        outcome.passages = get_retriever().search_policy(f"{subject}. {text}", analysis.intent)
    relevant = [p for p in outcome.passages if p.score >= MIN_SOURCE_SCORE]
    if not relevant:
        return  # nothing to ground a reply in: confidence will be low

    try:
        with recorder.span("draft_generation"):
            request = DraftRequest(
                redacted_text=text,
                intent=analysis.intent,
                summary=analysis.summary,
                policy=[PolicyPassage(p.doc_id, p.title, p.text) for p in relevant],
            )
            response = provider.draft_reply(request)
            recorder.add_tokens(response.tokens_in, response.tokens_out)
            outcome.draft = response.content
    except AIError as error:
        outcome.error = error.category
        return
    except Exception:
        outcome.error = ErrorCategory.UNKNOWN
        return

    with recorder.span("grounding_check"):
        result = check_grounding(outcome.draft, {p.doc_id: p.text for p in relevant})
        outcome.grounded = result.passed
        outcome.grounding_reasons = result.reasons


def create_ticket(
    db: Session, customer: Customer, data: TicketCreate, provider: AIProvider | None = None
) -> Ticket:
    """Run the whole pipeline for a new ticket and save everything in one transaction."""
    settings = get_settings()
    provider = provider or get_provider()
    recorder = RunRecorder(RunType.TRIAGE, provider.model_id, settings.triage_prompt_version)
    outcome = _Outcome()

    with recorder.span("input_validation"):
        pass  # TicketCreate has already checked product, subject and description

    with recorder.span("pii_redaction"):
        known = [customer.full_name]
        clean_subject = redact(data.subject, known_names=known)
        clean_text = redact(data.description, known_names=known)
        pii_counts = dict(clean_text.entity_counts)
        for entity, count in clean_subject.entity_counts.items():
            pii_counts[entity] = pii_counts.get(entity, 0) + count

    _analyse(provider, recorder, clean_subject.text, clean_text.text, data.product.value, outcome)
    analysis = outcome.analysis

    with recorder.span("business_rules"):
        intent = analysis.intent if analysis else None
        decision = decide_priority(intent, analysis.ai_suggested_priority if analysis else None)

    if analysis and not decision.needs_review:
        _draft(provider, recorder, clean_subject.text, clean_text.text, outcome)

    with recorder.span("confidence"):
        policy_score = outcome.passages[0].score if outcome.passages else None
        confidence = assess_confidence(
            intent=intent,
            policy_score=policy_score,
            grounded=outcome.grounded,
            alternative_intents=analysis.alternative_intents if analysis else [],
            ai_failed=outcome.error is not None,
        )
        reasons = list(confidence.reasons) + outcome.grounding_reasons
        if decision.needs_review:
            reasons.append("Needs human review")

    safe = confidence.level == ConfidenceLevel.LOW or outcome.draft is None
    draft = (SAFE_ACKNOWLEDGEMENT if safe else outcome.draft).replace(
        CUSTOMER_PLACEHOLDER, customer.full_name.split()[0]
    )
    status = TicketStatus.MANUAL_TRIAGE if safe else TicketStatus.DRAFT_READY

    with recorder.span("save_ticket"):
        ticket = Ticket(
            ticket_id=next_ticket_id(db),
            customer_id=customer.customer_id,
            customer_name=customer.full_name,
            email=customer.email,
            product=data.product,
            subject=data.subject,
            description=data.description,  # stored once; never shown, logged or sent to AI
            redacted_description=clean_text.text,
            intent=intent,
            alternative_intents=[
                i
                for i in (analysis.alternative_intents if analysis else [])
                if i in ALLOWED_INTENTS
            ],
            category=decision.category,
            sentiment=analysis.sentiment if analysis else None,
            summary=analysis.summary if analysis else None,
            recommended_action=analysis.recommended_action if analysis else None,
            confidence_level=confidence.level,
            confidence_score=policy_score,
            confidence_reasons=reasons,
            ai_suggested_priority=analysis.ai_suggested_priority if analysis else None,
            priority=decision.priority,
            priority_reason=decision.reason,
            priority_overridden=decision.overridden,
            draft_type=DraftType.SAFE_ACK if safe else DraftType.GROUNDED,
            draft_reply=draft,
            status=status,
        )
        db.add(ticket)
        db.flush()

    run = recorder.build_run(
        ticket_id=ticket.ticket_id,
        status=RunStatus.FAILED if outcome.error else RunStatus.SUCCESS,
        error_type=outcome.error,
    )
    db.add(run)
    db.flush()

    if not safe:
        for passage in outcome.passages:
            if passage.score >= MIN_SOURCE_SCORE:
                db.add(
                    TicketSource(
                        ticket_id=ticket.ticket_id,
                        run_id=run.run_id,
                        kb_index=KbIndex(passage.kb_index),
                        kb_doc_id=passage.doc_id,
                        title=passage.title,
                        score=passage.score,
                        excerpt=passage.text[:500],
                    )
                )

    _write_audit_trail(db, ticket, customer, run, pii_counts, outcome, decision.overridden, safe)
    db.commit()
    return ticket


def _write_audit_trail(
    db: Session,
    ticket: Ticket,
    customer: Customer,
    run: AiRun,
    pii_counts: dict[str, int],
    outcome: _Outcome,
    overridden: bool,
    safe: bool,
) -> None:
    """Append-only history: what happened, who (or what) did it, never any raw text."""

    def audit(actor_type: ActorType, actor_code: str | None, action: AuditAction, details=None):
        db.add(
            AuditEvent(
                ticket_id=ticket.ticket_id,
                actor_type=actor_type,
                actor_code=actor_code,
                action=action,
                details=details or {},
            )
        )

    run_id = str(run.run_id)
    audit(ActorType.CUSTOMER, str(customer.customer_id), AuditAction.TICKET_CREATED)
    audit(ActorType.SYSTEM, "system", AuditAction.PII_REDACTED, {"entity_counts": pii_counts})
    if outcome.error:
        audit(
            ActorType.AI,
            run.model_id,
            AuditAction.AI_RUN_FAILED,
            {"run_id": run_id, "error_type": outcome.error.value},
        )
    else:
        audit(
            ActorType.AI,
            run.model_id,
            AuditAction.AI_ANALYSIS_COMPLETED,
            {"run_id": run_id, "intent": ticket.intent},
        )
    audit(
        ActorType.RULES,
        "rules",
        AuditAction.PRIORITY_OVERRIDDEN if overridden else AuditAction.PRIORITY_SET,
        {
            "ai_suggested": ticket.ai_suggested_priority,
            "final": ticket.priority,
            "reason": ticket.priority_reason,
        },
    )
    audit(
        ActorType.AI,
        run.model_id,
        AuditAction.SAFE_ACK_GENERATED if safe else AuditAction.DRAFT_GENERATED,
        {"run_id": run_id},
    )
    audit(
        ActorType.SYSTEM,
        "system",
        AuditAction.CONFIDENCE_ASSESSED,
        {"level": ticket.confidence_level, "score": ticket.confidence_score},
    )