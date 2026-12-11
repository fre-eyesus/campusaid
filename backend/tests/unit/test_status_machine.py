import itertools

import pytest

from app.modules.requests.models import InquiryStatus, RequestKind, TranscriptStatus
from app.modules.requests.status import (
    INQUIRY_TRANSITIONS,
    TRANSCRIPT_TRANSITIONS,
    InvalidTransitionError,
    is_terminal,
    validate_transition,
)

IS = InquiryStatus
TS = TranscriptStatus

INQUIRY_ALLOWED = {
    (IS.SUBMITTED, IS.UNDER_REVIEW),
    (IS.SUBMITTED, IS.REJECTED),
    (IS.UNDER_REVIEW, IS.WAITING_FOR_STUDENT),
    (IS.UNDER_REVIEW, IS.RESOLVED),
    (IS.UNDER_REVIEW, IS.REJECTED),
    (IS.WAITING_FOR_STUDENT, IS.UNDER_REVIEW),
    (IS.WAITING_FOR_STUDENT, IS.RESOLVED),
    (IS.WAITING_FOR_STUDENT, IS.REJECTED),
}

TRANSCRIPT_ALLOWED = {
    (TS.SUBMITTED, TS.UNDER_REVIEW),
    (TS.SUBMITTED, TS.REJECTED),
    (TS.UNDER_REVIEW, TS.WAITING_FOR_STUDENT),
    (TS.UNDER_REVIEW, TS.APPROVED),
    (TS.UNDER_REVIEW, TS.REJECTED),
    (TS.WAITING_FOR_STUDENT, TS.UNDER_REVIEW),
    (TS.WAITING_FOR_STUDENT, TS.REJECTED),
    (TS.APPROVED, TS.READY_FOR_COLLECTION),
    (TS.APPROVED, TS.COMPLETED),
    (TS.READY_FOR_COLLECTION, TS.COMPLETED),
}


def test_every_status_has_a_transition_entry() -> None:
    assert set(INQUIRY_TRANSITIONS) == set(InquiryStatus)
    assert set(TRANSCRIPT_TRANSITIONS) == set(TranscriptStatus)


@pytest.mark.parametrize(("current", "new"), list(itertools.product(InquiryStatus, InquiryStatus)))
def test_inquiry_transition_matrix(current: InquiryStatus, new: InquiryStatus) -> None:
    if (current, new) in INQUIRY_ALLOWED:
        validate_transition(RequestKind.INQUIRY, current, new)
    else:
        with pytest.raises(InvalidTransitionError):
            validate_transition(RequestKind.INQUIRY, current, new)


@pytest.mark.parametrize(
    ("current", "new"), list(itertools.product(TranscriptStatus, TranscriptStatus))
)
def test_transcript_transition_matrix(current: TranscriptStatus, new: TranscriptStatus) -> None:
    if (current, new) in TRANSCRIPT_ALLOWED:
        validate_transition(RequestKind.TRANSCRIPT, current, new)
    else:
        with pytest.raises(InvalidTransitionError):
            validate_transition(RequestKind.TRANSCRIPT, current, new)


def test_terminal_statuses() -> None:
    assert is_terminal(RequestKind.INQUIRY, IS.RESOLVED)
    assert is_terminal(RequestKind.INQUIRY, IS.REJECTED)
    assert is_terminal(RequestKind.TRANSCRIPT, TS.COMPLETED)
    assert is_terminal(RequestKind.TRANSCRIPT, TS.REJECTED)
    assert not is_terminal(RequestKind.TRANSCRIPT, TS.APPROVED)


def test_invalid_transition_error_lists_allowed_moves() -> None:
    with pytest.raises(InvalidTransitionError) as exc:
        validate_transition(RequestKind.TRANSCRIPT, TS.SUBMITTED, TS.COMPLETED)
    assert exc.value.status_code == 409
    assert exc.value.details == {
        "current": "submitted",
        "requested": "completed",
        "allowed": ["rejected", "under_review"],
    }
