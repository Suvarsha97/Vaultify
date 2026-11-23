"""Customer ticket endpoints: raise a ticket, My Tickets, ticket detail, provide more info.

Customers never see priority, AI analysis, drafts or internal statuses: only the
customer-facing status label and the reply an agent has approved.
"""

import re
from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, File, Form, HTTPException, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy import select

from app.api.deps import AnyUser, CustomerUser, DbSession
from app.db.enums import CUSTOMER_STATUS_LABEL, ActorType, AuditAction, TicketStatus
from app.db.models import AuditEvent, Customer, Ticket, TicketAttachment
from app.schemas.ticket import (
    AttachmentOut,
    CustomerTicketDetail,
    CustomerTicketSummary,
    TicketCreate,
    TicketCreated,
)
from app.services.email import send_quietly
from app.services.notifications import staff_emails, ticket_received_email
from app.services.pii import redact
from app.services.storage import resolve_stored_path, save_upload, validate_uploads
from app.services.ticket_pipeline import create_ticket, reanalyse_ticket
from app.services.workflow import ensure_transition

# Policy citations like [KB-POL-ATM-01] are for staff and the grounding check only.
CITATION = re.compile(r"\s*\[KB-POL-[A-Z]+-\d{2}\]")

router = APIRouter(prefix="/tickets", tags=["tickets"])

TICKET_NOT_FOUND = HTTPException(status.HTTP_404_NOT_FOUND, "Ticket not found")
# Statuses where the customer can read the team's answer (a reply or a rejection reason).
RESOLVED = (TicketStatus.APPROVED, TicketStatus.CLOSED, TicketStatus.REJECTED)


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

    return TicketCreated(
        ticket_id=ticket.ticket_id,
        status_label=CUSTOMER_STATUS_LABEL[ticket.status],
        created_at=ticket.created_at,
    )


@router.get("/mine", response_model=list[CustomerTicketSummary])
def my_tickets(user: CustomerUser, db: DbSession) -> list[dict]:
    """My Tickets, newest activity first."""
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
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "No additional information was requested",
        )

    uploads = validate_uploads(files or [])  # check everything before saving anything
    ensure_transition(ticket.status, TicketStatus.INFO_RECEIVED)

    customer_code = str(user.customer_id)
    clean_note = redact(note, known_names=[ticket.customer_name])

    ticket.customer_note = clean_note.text
    ticket.status = TicketStatus.INFO_RECEIVED

    saved_paths = []

    try:
        for upload in uploads:
            path = save_upload(ticket.ticket_id, upload)
            saved_paths.append(path)

            db.add(
                TicketAttachment(
                    ticket_id=ticket.ticket_id,
                    file_name=upload.file_name,
                    content_type=upload.content_type,
                    size_bytes=len(upload.data),
                    storage_path=path,
                )
            )

            db.add(
                AuditEvent(
                    ticket_id=ticket.ticket_id,
                    actor_type=ActorType.CUSTOMER,
                    actor_code=customer_code,
                    action=AuditAction.ATTACHMENT_UPLOADED,
                    details={
                        "file_name": upload.file_name,
                        "size_bytes": len(upload.data),
                    },
                )
            )

        db.add(
            AuditEvent(
                ticket_id=ticket.ticket_id,
                actor_type=ActorType.CUSTOMER,
                actor_code=customer_code,
                action=AuditAction.INFO_RECEIVED,
                details={
                    "files": len(uploads),
                    "entity_counts": clean_note.entity_counts,
                },
            )
        )

        db.flush()

        # The AI refreshes its analysis and draft.
        reanalyse_ticket(db, ticket)
        db.commit()

    except Exception:
        db.rollback()

        # Do not leave orphan files behind if the database operation fails.
        for path in saved_paths:
            stored = resolve_stored_path(path)
            if stored:
                stored.unlink(missing_ok=True)

        raise

    db.refresh(ticket)

    # Notify support staff after the response has been prepared.
    background.add_task(send_quietly, staff_emails(db, ticket, "info"))

    return _detail(ticket)


@router.get("/{ticket_id}/attachments/{attachment_id}")
def download_attachment(
    ticket_id: str, attachment_id: int, user: AnyUser, db: DbSession
) -> FileResponse:
    """Download an attachment: the ticket's own customer, or any support staff."""
    ticket = db.get(Ticket, ticket_id)

    if ticket is None or (user.kind == "customer" and ticket.customer_id != user.customer_id):
        raise TICKET_NOT_FOUND

    attachment = db.get(TicketAttachment, attachment_id)

    if attachment is None or attachment.ticket_id != ticket_id:
        raise HTTPException(
            status.HTTP_404_NOT_FOUND,
            "Attachment not found",
        )

    path = resolve_stored_path(attachment.storage_path)

    if path is None:
        raise HTTPException(
            status.HTTP_404_NOT_FOUND,
            "The file is no longer available",
        )

    return FileResponse(
        path,
        media_type=attachment.content_type,
        filename=attachment.file_name,
    )
