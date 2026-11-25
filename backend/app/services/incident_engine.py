"""Smart incident detection: many customers reporting the same problem.

    new ticket -> embedding of its (redacted) subject and description
               -> similar to an ACTIVE incident?  -> linked to it
               -> else: similar recent tickets (last 30 minutes) from enough customers?
                        -> a SUSPECTED incident, described by the AI

The decision is fixed Python: cosine similarity, a time window, a threshold and minimum
counts (all in settings, calibrated with app.eval.incident_calibration). The AI only
writes the title, the summary and a suggested reply; it never confirms an incident.
Only a lead or an admin can confirm, dismiss or resolve one, and linking never changes
or closes the customer's ticket.

Runs after the ticket is saved (a background task), so customers never wait for it, and
inside a database lock, so two tickets arriving at once can never create two incidents.
"""

import hashlib
import json
import logging
import re
from collections import Counter
from datetime import datetime, timedelta, timezone

import numpy as np
from pydantic import BaseModel, Field, ValidationError
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.ai import prompts
from app.ai.provider import AIError, AIProvider
from app.core.config import get_settings
from app.db.enums import (
    ActorType,
    AuditAction,
    EntityType,
    ErrorCategory,
    IncidentStatus,
    RunStatus,
    RunType,
)
from app.db.models import (
    Incident,
    IncidentTicket,
    Ticket,
    TicketEmbedding,
    incident_number_seq,
)
from app.services import audit
from app.services.run_recorder import RunRecorder

logger = logging.getLogger("vaultify.incidents")
ACTIVE = (IncidentStatus.SUSPECTED, IncidentStatus.CONFIRMED)
_LOCK_KEY = 726_442  # one PostgreSQL advisory lock for all incident decisions


# ---------------------------------------------------------------------------
# Embeddings
# ---------------------------------------------------------------------------
class LocalEmbedder:
    """A small stand-in embedder (no network): hashed words and word pairs. Used with the
    stand-in AI (tests, local development); its similarity scale differs from Azure's."""

    model_id = "local-hash-v1"
    size = 512

    def embed(self, texts: list[str]) -> np.ndarray:
        rows = np.zeros((len(texts), self.size), dtype=np.float32)
        for row, value in enumerate(texts):
            words = re.findall(r"[a-z0-9]+", value.lower())
            for token in words + [f"{a} {b}" for a, b in zip(words, words[1:], strict=False)]:
                digest = hashlib.md5(token.encode()).digest()
                rows[row, int.from_bytes(digest[:4], "little") % self.size] += 1.0
        norms = np.linalg.norm(rows, axis=1, keepdims=True)
        return rows / np.where(norms == 0, 1, norms)


def get_embedder():
    """Azure's text-embedding-3-small with the real AI, the local stand-in otherwise."""
    if get_settings().ai_provider == "azure":
        from app.ai.embeddings import AzureEmbedder

        return AzureEmbedder()
    return LocalEmbedder()


def ticket_text(ticket: Ticket) -> str:
    """What is compared: the subject and the REDACTED description (no personal data)."""
    return f"{ticket.subject}. {ticket.redacted_description}"[:2000]


def _unit(vector) -> np.ndarray:
    array = np.asarray(vector, dtype=np.float32)
    norm = float(np.linalg.norm(array))
    return array / norm if norm else array


def embed_ticket(db: Session, ticket: Ticket, embedder) -> TicketEmbedding:
    existing = db.get(TicketEmbedding, ticket.ticket_id)
    if existing:
        return existing
    vector = embedder.embed([ticket_text(ticket)])[0]
    row = TicketEmbedding(
        ticket_id=ticket.ticket_id,
        model=embedder.model_id,
        vector=[float(x) for x in vector],
    )
    db.add(row)
    db.flush()
    return row


# ---------------------------------------------------------------------------
# The AI summary (wording only)
# ---------------------------------------------------------------------------
class IncidentSummary(BaseModel):
    title: str = Field(min_length=5, max_length=120)
    description: str = Field(min_length=10, max_length=800)
    common_complaints: str = Field(min_length=3, max_length=800)
    suggested_response: str = Field(min_length=20, max_length=1000)


def _fallback_summary(tickets: list[Ticket], category: str) -> IncidentSummary:
    subjects = "; ".join(dict.fromkeys(t.subject for t in tickets))[:600]
    return IncidentSummary(
        title=f"Several customers report a similar {category} problem",
        description=f"{len(tickets)} customers reported a similar problem within a short time.",
        common_complaints=subjects or "Similar problem reports",
        suggested_response=(
            "We are aware that some customers are facing this problem and our team is looking "
            "into it. We will update you as soon as we know more."
        ),
    )


def summarize(db: Session, tickets: list[Ticket], category: str, provider: AIProvider):
    """(summary, run): the AI's wording, checked; the fallback text if anything fails."""
    recorder = RunRecorder(RunType.INCIDENT, provider.model_id, prompts.INCIDENT_VERSION)
    texts = [ticket_text(t)[:300] for t in tickets[:10]]
    status, error, summary = RunStatus.SUCCESS, None, None
    try:
        with recorder.span("incident_summary"):
            response = provider.summarize_incident(texts)
            recorder.add_tokens(response.tokens_in, response.tokens_out)
        with recorder.span("summary_validation"):
            summary = IncidentSummary.model_validate(json.loads(response.content))
    except AIError as failure:
        status, error = RunStatus.FAILED, failure.category
    except (ValidationError, ValueError, TypeError):
        status, error = RunStatus.FAILED, ErrorCategory.INVALID_OUTPUT
    run = recorder.build_run(ticket_id=None, status=status, error_type=error)
    db.add(run)
    db.flush()
    return summary or _fallback_summary(tickets, category), run


# ---------------------------------------------------------------------------
# Detection (fixed rules)
# ---------------------------------------------------------------------------
def _now() -> datetime:
    return datetime.now(timezone.utc)


def _centroid(vectors: list) -> list[float]:
    mean = np.mean(np.stack([_unit(v) for v in vectors]), axis=0)
    return [float(x) for x in _unit(mean)]


def _link(db: Session, incident: Incident, ticket_id: str, similarity: float, by: str) -> None:
    db.add(
        IncidentTicket(
            incident_id=incident.incident_id,
            ticket_id=ticket_id,
            similarity=round(similarity, 4),
            linked_by=by,
        )
    )


def _member_vectors(db: Session, incident: Incident) -> list:
    return list(
        db.scalars(
            select(TicketEmbedding.vector)
            .join(IncidentTicket, IncidentTicket.ticket_id == TicketEmbedding.ticket_id)
            .where(IncidentTicket.incident_id == incident.incident_id)
        )
    )


def process_ticket(
    db: Session, ticket_id: str, embedder=None, provider: AIProvider | None = None
) -> Incident | None:
    """Embed one new ticket, then link it to an active incident or detect a new one.
    Returns the incident it ended up in (if any). The caller commits."""
    settings = get_settings()
    ticket = db.get(Ticket, ticket_id)
    if ticket is None or not settings.incidents_enabled:
        return None
    embedder = embedder or get_embedder()
    mine = embed_ticket(db, ticket, embedder)
    vector = _unit(mine.vector)
    threshold = settings.incident_similarity

    db.execute(text("SELECT pg_advisory_xact_lock(:key)"), {"key": _LOCK_KEY})
    if db.scalar(select(IncidentTicket.incident_id).where(IncidentTicket.ticket_id == ticket_id)):
        return None  # already linked (e.g. processed twice)

    product = str(ticket.product)
    same_product = settings.incident_same_product

    # 1. Part of an incident that is already open (about the same product)?
    best, best_score = None, -1.0
    open_incidents = select(Incident).where(
        Incident.status.in_(ACTIVE), Incident.embedding_model == mine.model
    )
    if same_product:
        open_incidents = open_incidents.where(Incident.category == product)
    for incident in db.scalars(open_incidents):
        score = float(vector @ _unit(incident.centroid))
        if score > best_score:
            best, best_score = incident, score
    if best is not None and best_score >= threshold:
        _link(db, best, ticket_id, best_score, "system")
        db.flush()
        best.ticket_count += 1
        best.centroid = _centroid(_member_vectors(db, best))
        audit.record(
            db,
            None,
            AuditAction.INCIDENT_LINKED,
            EntityType.INCIDENT,
            best.incident_id,
            details={"similarity": round(best_score, 3), "by": "system"},
            ticket_id=ticket_id,
            actor_type=ActorType.SYSTEM,
        )
        return best

    # 2. Enough similar recent tickets (not yet in any incident) to suspect a new one?
    since = _now() - timedelta(minutes=settings.incident_window_minutes)
    in_an_incident = select(IncidentTicket.ticket_id)
    recent = (
        select(TicketEmbedding.ticket_id, TicketEmbedding.vector, Ticket.customer_id)
        .join(Ticket, Ticket.ticket_id == TicketEmbedding.ticket_id)
        .where(
            TicketEmbedding.created_at >= since,
            TicketEmbedding.model == mine.model,
            TicketEmbedding.ticket_id.notin_(in_an_incident),
        )
    )
    if same_product:
        recent = recent.where(Ticket.product == ticket.product)
    rows = db.execute(recent).all()
    similar = [
        (tid, float(vector @ _unit(vec)), customer)
        for tid, vec, customer in rows
        if float(vector @ _unit(vec)) >= threshold
    ]
    customers = {customer for _, _, customer in similar}
    if (
        len(similar) < settings.incident_min_tickets
        or len(customers) < settings.incident_min_customers
    ):
        return None

    tickets = [db.get(Ticket, tid) for tid, _, _ in similar]
    category = Counter(str(t.product) for t in tickets).most_common(1)[0][0]
    summary, run = summarize(db, tickets, category, provider or _provider())
    number = db.execute(select(incident_number_seq.next_value())).scalar_one()
    incident = Incident(
        incident_id=f"INC-{_now().year}-{number:04d}",
        status=IncidentStatus.SUSPECTED,
        title=summary.title,
        description=summary.description,
        common_complaints=summary.common_complaints,
        category=category,
        centroid=_centroid([vec for tid, vec, _ in rows if tid in {s[0] for s in similar}]),
        embedding_model=mine.model,
        ticket_count=len(similar),
        suggested_response=summary.suggested_response,
        ai_run_id=run.run_id,
    )
    db.add(incident)
    db.flush()
    for tid, score, _ in similar:
        _link(db, incident, tid, score, "system")
    audit.record(
        db,
        None,
        AuditAction.INCIDENT_DETECTED,
        EntityType.INCIDENT,
        incident.incident_id,
        details={
            "tickets": len(similar),
            "customers": len(customers),
            "threshold": threshold,
            "window_minutes": settings.incident_window_minutes,
            "ai_summary": run.status.value,
        },
        actor_type=ActorType.SYSTEM,
    )
    logger.info(
        "incident suspected",
        extra={"event": "incident_detected", "incident_id": incident.incident_id},
    )
    return incident


def _provider() -> AIProvider:
    from app.ai.factory import get_provider

    return get_provider()


def process_ticket_safely(ticket_id: str) -> None:
    """The background task: its own session; a failure here never affects the ticket."""
    from app.db.session import SessionLocal

    try:
        with SessionLocal() as db:
            process_ticket(db, ticket_id)
            db.commit()
    except Exception:
        logger.exception("incident check failed", extra={"event": "incident_check"})
