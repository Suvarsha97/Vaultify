"""Customer ticket endpoints: raise a ticket, My Tickets, ticket detail, provide more info,
reopen a resolved or rejected ticket, and confirm a resolution.

Uploaded files are quarantined and scanned for malware; only clean files can be opened.

Customers never see priority, AI analysis, drafts or internal statuses: only the
customer-facing status label and the reply an agent has approved.
"""

import re
from datetime import datetime, timezone
from typing import Annotated
from urllib.parse import quote

from fastapi import APIRouter, BackgroundTasks, File, Form, HTTPException, UploadFile, status
from fastapi.responses import Response
from sqlalchemy import select

from app.api.deps import AnyUser, CustomerUser, DbSession
from app.db.enums import CUSTOMER_STATUS_LABEL, ActorType, AuditAction, TicketStatus
from app.db.models import AuditEvent, Customer, Ticket, TicketAttachment
from app.schemas.ticket import (
    AttachmentOut,
    CustomerTicketDetail,
    CustomerTicketSummary,
    ReopenRequest,
    TicketCreate,
    TicketCreated,
)
from app.services import incident_engine, lifecycle
from app.services.attachments import (
    InfectedFileError,
    ensure_scanned,
    record_infection,
    store_upload,
)
from app.services.email import send_quietly
from app.services.notifications import staff_emails, ticket_received_email
from app.services.pii import redact
from app.services.storage import delete_stored, read_stored, validate_uploads
from app.services.ticket_pipeline import create_ticket, reanalyse_ticket
from app.services.workflow import ensure_transition

router = APIRouter(prefix="/tickets", tags=["tickets"])

# Policy citations like [KB-POL-ATM-01] are for staff and the grounding check only.
CITATION = re.compile(r"\s*\[KB-POL-[A-Z]+-\d{2}\]")

TICKET_NOT_FOUND = HTTPException(status.HTTP_404_NOT_FOUND, "Ticket not found")
# Statuses where the customer can read the team's answer (a reply or a rejection reason).
RESOLVED = (
    TicketStatus.APPROVED,
    TicketStatus.CLOSED,
    TicketStatus.REJECTED,
    TicketStatus.REOPENED,  # the earlier answer stays visible while it is looked at again
)


def _own_ticket(db, ticket_id: str, customer_id: int) -> Ticket:
    """The customer's own ticket. Someone else's ticket is reported as 'not found'."""
    ticket = db.get(Ticket, ticket_id)
    if ticket is None or ticket.customer_id != customer_id:
        raise TICKET_NOT_FOUND
    return ticket


def _summary(ticket: Ticket) -> dict:
    return {
        "ticket_id": ticket.ticket_id,
        "subject": ticket.subject,
        "product": ticket.product,
        "status_label": CUSTOMER_STATUS_LABEL[ticket.status],
        "action_required": ticket.status == TicketStatus.INFO_REQUESTED,
        "created_at": ticket.created_at,
        "updated_at": ticket.updated_at,
    }


def _detail(ticket: Ticket) -> CustomerTicketDetail:
    waiting = ticket.status == TicketStatus.INFO_REQUESTED
    return CustomerTicketDetail(
        **_summary(ticket),
        description=ticket.redacted_description,
        agent_message=ticket.info_request_message if waiting else None,
        response=(
            CITATION.sub("", ticket.final_reply)
            if ticket.status in RESOLVED and ticket.final_reply
            else None
        ),
        customer_note=ticket.customer_note,
        attachments=[
            AttachmentOut.model_validate(a, from_attributes=True) for a in ticket.attachments
        ],
        can_reopen=lifecycle.can_reopen(ticket),
        reopen_until=lifecycle.reopen_until(ticket),
        can_confirm=ticket.status == TicketStatus.APPROVED,
    )


@router.post("", response_model=TicketCreated, status_code=status.HTTP_201_CREATED)
def raise_ticket(
    body: TicketCreate, user: CustomerUser, db: DbSession, background: BackgroundTasks
) -> TicketCreated:
    """The Raise Support Ticket form. Runs the full AI pipeline before replying."""
    customer = db.get(Customer, user.customer_id)
    ticket = create_ticket(db, customer, body)
    # Emails go out after the reply, so the customer never waits for them.
    background.add_task(
        send_quietly, [ticket_received_email(ticket), *staff_emails(db, ticket, "new")]
    )
    # Many customers with the same problem? Checked after the reply (never delays it).
    background.add_task(incident_engine.process_ticket_safely, ticket.ticket_id)
    return TicketCreated(
        ticket_id=ticket.ticket_id,
        status_label=CUSTOMER_STATUS_LABEL[ticket.status],
        created_at=ticket.created_at,
    )


@router.get("/mine", response_model=list[CustomerTicketSummary])
def my_tickets(user: CustomerUser, db: DbSession) -> list[dict]:
    """My Tickets, newest activity first."""
    lifecycle.close_stale(db)  # resolved/rejected tickets past the reopen period
    tickets = db.scalars(
        select(Ticket)
        .where(Ticket.customer_id == user.customer_id)
        .order_by(Ticket.updated_at.desc())
    )
    return [_summary(ticket) for ticket in tickets]


@router.get("/{ticket_id}", response_model=CustomerTicketDetail)
def ticket_detail(ticket_id: str, user: CustomerUser, db: DbSession) -> CustomerTicketDetail:
    return _detail(_own_ticket(db, ticket_id, user.customer_id))


@router.post("/{ticket_id}/info", response_model=CustomerTicketDetail)
def provide_information(
    ticket_id: str,
    user: CustomerUser,
    db: DbSession,
    note: Annotated[str, Form(min_length=5, max_length=500)],
    background: BackgroundTasks,
    files: Annotated[list[UploadFile] | None, File()] = None,
) -> CustomerTicketDetail:
    """The 'Provide Additional Information' form: a note plus optional files."""
    ticket = _own_ticket(db, ticket_id, user.customer_id)
    if ticket.status != TicketStatus.INFO_REQUESTED:
        raise HTTPException(status.HTTP_409_CONFLICT, "No additional information was requested")

    uploads = validate_uploads(files or [])  # check everything before saving anything
    ensure_transition(ticket.status, TicketStatus.INFO_RECEIVED)

    customer_code = str(user.customer_id)
    clean_note = redact(note, known_names=[ticket.customer_name])
    ticket.customer_note = clean_note.text
    ticket.status = TicketStatus.INFO_RECEIVED

    saved_paths = []
    try:
        for upload in uploads:
            # Quarantine -> malware scan -> released only if clean (see services/attachments).
            path, scan_status, scan_detail = store_upload(ticket.ticket_id, upload)
            saved_paths.append(path)
            db.add(
                TicketAttachment(
                    ticket_id=ticket.ticket_id,
                    file_name=upload.file_name,
                    content_type=upload.content_type,
                    size_bytes=len(upload.data),
                    storage_path=path,
                    scan_status=scan_status,
                    scan_result=scan_detail or None,
                    scanned_at=datetime.now(timezone.utc) if scan_status == "clean" else None,
                )
            )
            db.add(
                AuditEvent(
                    ticket_id=ticket.ticket_id,
                    actor_type=ActorType.CUSTOMER,
                    actor_code=customer_code,
                    action=AuditAction.ATTACHMENT_UPLOADED,
                    details={"file_name": upload.file_name, "size_bytes": len(upload.data)},
                )
            )
        db.add(
            AuditEvent(
                ticket_id=ticket.ticket_id,
                actor_type=ActorType.CUSTOMER,
                actor_code=customer_code,
                action=AuditAction.INFO_RECEIVED,
                details={"files": len(uploads), "entity_counts": clean_note.entity_counts},
            )
        )
        db.flush()
        reanalyse_ticket(db, ticket)  # the AI refreshes its analysis and draft
        db.commit()
    except InfectedFileError as infected:
        # The infected file stays isolated in quarantine; nothing else from this request is kept.
        db.rollback()
        for path in saved_paths:
            delete_stored(path)
        record_infection(db, ticket.ticket_id, infected.file_name, infected.signature)
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            f"'{infected.file_name}' failed our security check and was not accepted. "
            "Please do not send this file again. If you think this is a mistake, "
            "contact us on 1800-000-1000.",
        ) from infected
    except Exception:
        db.rollback()
        for path in saved_paths:  # do not leave orphan files behind
            delete_stored(path)
        raise

    db.refresh(ticket)
    background.add_task(send_quietly, staff_emails(db, ticket, "info"))
    return _detail(ticket)


@router.get("/{ticket_id}/attachments/{attachment_id}")
def download_attachment(
    ticket_id: str, attachment_id: int, user: AnyUser, db: DbSession
) -> Response:
    """Download an attachment: the ticket's own customer, or any support staff.

    Only files that passed the malware scan can be opened, by anyone."""
    ticket = db.get(Ticket, ticket_id)
    if ticket is None or (user.kind == "customer" and ticket.customer_id != user.customer_id):
        raise TICKET_NOT_FOUND
    attachment = db.get(TicketAttachment, attachment_id)
    if attachment is None or attachment.ticket_id != ticket_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Attachment not found")
    scan_status = ensure_scanned(db, attachment)  # a pending file is scanned again now
    if scan_status == "pending":
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "This file is still being checked for viruses. Please try again in a few minutes.",
        )
    if scan_status != "clean":
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            "This file was blocked by our security checks and cannot be opened.",
        )
    data = read_stored(attachment.storage_path)
    if data is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "The file is no longer available")
    # Always a download (never shown inline), under the customer's display name.
    disposition = f"attachment; filename*=UTF-8''{quote(attachment.file_name)}"
    return Response(
        content=data,
        media_type=attachment.content_type,
        headers={"Content-Disposition": disposition},
    )


@router.post("/{ticket_id}/reopen", response_model=CustomerTicketDetail)
def reopen_ticket(
    ticket_id: str,
    body: ReopenRequest,
    user: CustomerUser,
    db: DbSession,
    background: BackgroundTasks,
) -> CustomerTicketDetail:
    """Reopen a resolved or rejected ticket within the reopen period, saying why."""
    ticket = _own_ticket(db, ticket_id, user.customer_id)
    if not lifecycle.can_reopen(ticket):
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "This ticket can no longer be reopened. Please raise a new ticket.",
        )
    reason = redact(body.reason, known_names=[ticket.customer_name]).text
    ensure_transition(ticket.status, TicketStatus.REOPENED)
    ticket.status = TicketStatus.REOPENED
    ticket.reopen_count = (ticket.reopen_count or 0) + 1
    ticket.customer_note = reason
    ticket.resolved_at = None
    db.add(
        AuditEvent(
            ticket_id=ticket_id,
            actor_type=ActorType.CUSTOMER,
            actor_code=str(user.customer_id),
            action=AuditAction.REOPENED,
            details={"reason": reason, "times": ticket.reopen_count},
        )
    )
    db.commit()
    db.refresh(ticket)
    background.add_task(send_quietly, staff_emails(db, ticket, "reopened"))
    return _detail(ticket)


@router.post("/{ticket_id}/confirm", response_model=CustomerTicketDetail)
def confirm_resolution(ticket_id: str, user: CustomerUser, db: DbSession) -> CustomerTicketDetail:
    """The customer confirms a resolved ticket ("This solved my issue"), which closes it."""
    ticket = _own_ticket(db, ticket_id, user.customer_id)
    if ticket.status != TicketStatus.APPROVED:
        raise HTTPException(status.HTTP_409_CONFLICT, "Only a resolved ticket can be confirmed")
    ensure_transition(ticket.status, TicketStatus.CLOSED)
    ticket.status = TicketStatus.CLOSED
    ticket.closed_at = datetime.now(timezone.utc)
    db.add(
        AuditEvent(
            ticket_id=ticket_id,
            actor_type=ActorType.CUSTOMER,
            actor_code=str(user.customer_id),
            action=AuditAction.RESOLUTION_CONFIRMED,
            details={},
        )
    )
    db.commit()
    db.refresh(ticket)
    return _detail(ticket)
