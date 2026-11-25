"""Which ticket status may follow which. Any other change is refused."""

from app.db.enums import TicketStatus
from app.schemas.ticket import AgentActionType

S = TicketStatus

ALLOWED_TRANSITIONS: dict[TicketStatus, frozenset[TicketStatus]] = {
    S.MANUAL_TRIAGE: frozenset(
        {S.DRAFT_READY, S.APPROVED, S.REJECTED, S.ESCALATED, S.INFO_REQUESTED}
    ),
    S.DRAFT_READY: frozenset({S.APPROVED, S.REJECTED, S.ESCALATED, S.INFO_REQUESTED}),
    S.INFO_REQUESTED: frozenset({S.INFO_RECEIVED}),  # only the customer's reply moves it on
    # The AI re-analyses with the customer's reply; the status stays "info received" so
    # agents can see it, and the agent then acts on the refreshed draft.
    S.INFO_RECEIVED: frozenset(
        {S.APPROVED, S.REJECTED, S.ESCALATED, S.INFO_REQUESTED, S.DRAFT_READY, S.MANUAL_TRIAGE}
    ),
    S.ESCALATED: frozenset({S.APPROVED, S.REJECTED, S.INFO_REQUESTED}),
    # Resolved or rejected: the customer may reopen it (within a time limit), or it closes.
    S.REJECTED: frozenset({S.CLOSED, S.REOPENED}),
    S.APPROVED: frozenset({S.CLOSED, S.REOPENED}),
    # A reopened ticket is handled like one with new information from the customer.
    S.REOPENED: frozenset(
        {S.APPROVED, S.REJECTED, S.ESCALATED, S.INFO_REQUESTED, S.DRAFT_READY, S.CLOSED}
    ),
    S.CLOSED: frozenset(),  # final
}

# The status each agent button leads to.
ACTION_TO_STATUS: dict[AgentActionType, TicketStatus] = {
    AgentActionType.APPROVE: S.APPROVED,
    AgentActionType.REJECT: S.REJECTED,
    AgentActionType.ESCALATE: S.ESCALATED,
    AgentActionType.REQUEST_INFO: S.INFO_REQUESTED,
    AgentActionType.CLOSE: S.CLOSED,
}


class InvalidTransitionError(ValueError):
    """Raised when a status change is not allowed."""


def allowed_actions(current: TicketStatus) -> list[AgentActionType]:
    """The agent buttons that make sense for a ticket in this status."""
    return [
        action for action, target in ACTION_TO_STATUS.items() if can_transition(current, target)
    ]


def can_transition(current: TicketStatus, new: TicketStatus) -> bool:
    return new in ALLOWED_TRANSITIONS[current]


def ensure_transition(current: TicketStatus, new: TicketStatus) -> None:
    if not can_transition(current, new):
        allowed = ", ".join(sorted(ALLOWED_TRANSITIONS[current])) or "none (final status)"
        raise InvalidTransitionError(
            f"Cannot move a ticket from '{current}' to '{new}'. Allowed: {allowed}"
        )
