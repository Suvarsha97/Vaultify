import pytest

from app.db.enums import TicketStatus as S
from app.services.workflow import (
    ALLOWED_TRANSITIONS,
    InvalidTransitionError,
    can_transition,
    ensure_transition,
)


def test_every_status_has_a_rule():
    assert set(ALLOWED_TRANSITIONS) == set(S)


@pytest.mark.parametrize(
    ("current", "new"),
    [
        (S.DRAFT_READY, S.APPROVED),
        (S.DRAFT_READY, S.INFO_REQUESTED),
        (S.INFO_REQUESTED, S.INFO_RECEIVED),
        (S.INFO_RECEIVED, S.DRAFT_READY),
        (S.REJECTED, S.CLOSED),
        (S.DRAFT_READY, S.REJECTED),
        (S.ESCALATED, S.REJECTED),
        (S.APPROVED, S.CLOSED),
    ],
)
def test_allowed_transitions(current, new):
    assert can_transition(current, new)


@pytest.mark.parametrize(
    ("current", "new"),
    [
        (S.CLOSED, S.APPROVED),  # closed is final
        (S.APPROVED, S.DRAFT_READY),  # cannot un-approve
        (S.INFO_REQUESTED, S.APPROVED),  # must wait for the customer
        (S.DRAFT_READY, S.CLOSED),  # must be approved or rejected first
        (S.REJECTED, S.DRAFT_READY),  # a rejection is a decision, not a step back
        (S.REJECTED, S.ESCALATED),
    ],
)
def test_blocked_transitions(current, new):
    with pytest.raises(InvalidTransitionError):
        ensure_transition(current, new)
