"""Request status machines (ARCHITECTURE.md §7). Transitions not listed here are rejected."""

from enum import StrEnum

from fastapi import status as http_status

from app.core.errors import AppError
from app.modules.requests.models import InquiryStatus, RequestKind, TranscriptStatus

IS = InquiryStatus
TS = TranscriptStatus

INQUIRY_TRANSITIONS: dict[InquiryStatus, frozenset[InquiryStatus]] = {
    IS.SUBMITTED: frozenset({IS.UNDER_REVIEW, IS.REJECTED}),
    IS.UNDER_REVIEW: frozenset({IS.WAITING_FOR_STUDENT, IS.RESOLVED, IS.REJECTED}),
    IS.WAITING_FOR_STUDENT: frozenset({IS.UNDER_REVIEW, IS.RESOLVED, IS.REJECTED}),
    IS.RESOLVED: frozenset(),
    IS.REJECTED: frozenset(),
}

TRANSCRIPT_TRANSITIONS: dict[TranscriptStatus, frozenset[TranscriptStatus]] = {
    TS.SUBMITTED: frozenset({TS.UNDER_REVIEW, TS.REJECTED}),
    TS.UNDER_REVIEW: frozenset({TS.WAITING_FOR_STUDENT, TS.APPROVED, TS.REJECTED}),
    TS.WAITING_FOR_STUDENT: frozenset({TS.UNDER_REVIEW, TS.REJECTED}),
    TS.APPROVED: frozenset({TS.READY_FOR_COLLECTION, TS.COMPLETED}),
    TS.READY_FOR_COLLECTION: frozenset({TS.COMPLETED}),
    TS.REJECTED: frozenset(),
    TS.COMPLETED: frozenset(),
}

STATUS_LABELS: dict[str, str] = {
    "submitted": "Submitted",
    "under_review": "Under review",
    "waiting_for_student": "Waiting for student",
    "resolved": "Resolved",
    "rejected": "Rejected",
    "approved": "Approved",
    "ready_for_collection": "Ready for collection",
    "completed": "Completed",
}


class InvalidTransitionError(AppError):
    status_code = http_status.HTTP_409_CONFLICT
    code = "INVALID_STATUS_TRANSITION"


def transitions_for(kind: RequestKind) -> dict[StrEnum, frozenset[StrEnum]]:
    table = INQUIRY_TRANSITIONS if kind is RequestKind.INQUIRY else TRANSCRIPT_TRANSITIONS
    return table  # type: ignore[return-value]


def allowed_next(kind: RequestKind, current: StrEnum) -> frozenset[StrEnum]:
    return transitions_for(kind).get(current, frozenset())


def is_terminal(kind: RequestKind, current: StrEnum) -> bool:
    return not allowed_next(kind, current)


def validate_transition(kind: RequestKind, current: StrEnum, new: StrEnum) -> None:
    if new not in allowed_next(kind, current):
        allowed = sorted(s.value for s in allowed_next(kind, current))
        raise InvalidTransitionError(
            f"A request that is '{STATUS_LABELS.get(current.value, current.value)}' "
            f"can't move to '{STATUS_LABELS.get(new.value, new.value)}'.",
            details={"current": current.value, "requested": new.value, "allowed": allowed},
        )
