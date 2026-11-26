"""Incident Groups in the Agent Console: every ticket of an incident in one place, and one
reply, approved once, sent to all of them.

    GET  /agent/incident-groups              open groups (suspected, confirmed, and resolved
                                             ones with tickets still waiting for the reply)
    GET  /agent/incident-groups/{id}         the group, its tickets and the draft reply
    POST /agent/incident-groups/{id}/reply   approve the reply once: every waiting ticket
                                             in the group is answered with it

Any support staff can answer a confirmed (or resolved) group; confirming an incident stays with
supervisors and admins (see app/api/admin.py). Individual tickets keep their own workflow.
"""

from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, HTTPException, Query, status
from sqlalchemy import select

from app.api.deps import CurrentUser, DbSession
from app.core.permissions import can, require
from app.db.enums import AGENT_STATUS_LABEL, IncidentStatus
from app.db.models import Incident
from app.schemas.incident_group import (
    GroupReplyRequest,
    GroupReplyResult,
    GroupTicketRow,
    IncidentGroupDetail,
    IncidentGroupRow,
    SkippedTicket,
)
from app.services import incident_bulk
from app.services.email import send_quietly
from app.services.notifications import ticket_update_email

router = APIRouter(prefix="/agent/incident-groups", tags=["incident groups"])

Viewer = Annotated[CurrentUser, require("incidents.view")]
Responder = Annotated[CurrentUser, require("incidents.respond")]
OPEN = (IncidentStatus.SUSPECTED, IncidentStatus.CONFIRMED, IncidentStatus.RESOLVED)


def _get(db, incident_id: str, lock: bool = False) -> Incident:
    incident = db.get(Incident, incident_id, with_for_update=lock)
    if incident is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Incident not found")
    return incident


def _detail(db, incident: Incident, user: CurrentUser) -> IncidentGroupDetail:
    members = incident_bulk.group_tickets(db, incident)
    blocked = incident_bulk.blocked_reason(incident)
    return IncidentGroupDetail(
        incident_id=incident.incident_id,
        status=incident.status.value,
        title=incident.title,
        description=incident.description,
        common_complaints=incident.common_complaints,
        category=incident.category,
        customers=len({m.ticket.customer_id for m in members}),
        detected_at=incident.detected_at,
        suggested_response=incident.suggested_response,
        approved_response=incident.approved_response,
        bulk_reply=incident.bulk_reply,
        bulk_reply_by=incident.bulk_reply_by,
        bulk_reply_at=incident.bulk_reply_at,
        can_send=blocked is None and any(m.can_reply for m in members),
        blocked_reason=blocked,
        can_manage=can(user, "incidents.manage"),
        tickets=[
            GroupTicketRow(
                ticket_id=m.ticket.ticket_id,
                customer_name=m.ticket.customer_name,
                subject=m.ticket.subject,
                priority=m.ticket.priority,
                status=m.ticket.status,
                status_label=AGENT_STATUS_LABEL[m.ticket.status],
                created_at=m.ticket.created_at,
                similarity=m.link.similarity,
                will_receive_reply=blocked is None and m.can_reply,
                reason=m.reason,
                replied_at=m.link.replied_at,
                replied_by=m.link.replied_by,
            )
            for m in members
        ],
    )


@router.get("", response_model=list[IncidentGroupRow])
def list_groups(
    user: Viewer,
    db: DbSession,
    view: Annotated[str, Query(pattern="^(open|all)$")] = "open",
) -> list[IncidentGroupRow]:
    """Incident groups, newest first. "open": suspected and confirmed ones, plus resolved
    ones whose tickets are still waiting for the group reply."""
    query = select(Incident).order_by(Incident.detected_at.desc())
    if view == "open":
        query = query.where(Incident.status.in_(OPEN))
    rows = []
    for incident in db.scalars(query.limit(200)):
        members = incident_bulk.group_tickets(db, incident)
        waiting = sum(m.can_reply for m in members)
        if view == "open" and incident.status == IncidentStatus.RESOLVED and not waiting:
            continue  # resolved and everyone answered: only under "All"
        rows.append(
            IncidentGroupRow(
                incident_id=incident.incident_id,
                status=incident.status.value,
                title=incident.title,
                description=incident.description,
                category=incident.category,
                customers=len({m.ticket.customer_id for m in members}),
                tickets=len(members),
                awaiting_reply=waiting,
                replied=sum(m.link.replied_at is not None for m in members),
                detected_at=incident.detected_at,
                bulk_reply_at=incident.bulk_reply_at,
            )
        )
    return rows


@router.get("/{incident_id}", response_model=IncidentGroupDetail)
def group_detail(incident_id: str, user: Viewer, db: DbSession) -> IncidentGroupDetail:
    return _detail(db, _get(db, incident_id), user)


@router.post("/{incident_id}/reply", response_model=GroupReplyResult)
def send_group_reply(
    incident_id: str,
    body: GroupReplyRequest,
    user: Responder,
    db: DbSession,
    background: BackgroundTasks,
) -> GroupReplyResult:
    """Approve one reply for the whole group. Every waiting ticket that was on the agent's
    screen is answered with it (status Resolved), audited and its customer told."""
    incident = _get(db, incident_id, lock=True)  # two agents clicking at once: one waits
    try:
        result = incident_bulk.send_group_reply(db, user, incident, body.reply, body.ticket_ids)
    except incident_bulk.BulkReplyError as error:
        raise HTTPException(status.HTTP_409_CONFLICT, str(error)) from error
    db.commit()
    emails = [email for t in result.sent if (email := ticket_update_email(t))]
    if emails:
        background.add_task(send_quietly, emails)  # after the reply: never delays it
    return GroupReplyResult(
        sent=len(result.sent),
        customers=result.customers,
        skipped=[SkippedTicket(ticket_id=t, reason=r) for t, r in result.skipped],
        group=_detail(db, incident, user),
    )
