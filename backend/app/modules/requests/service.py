"""Shared request workflow operations used by inquiries and transcript requests.

Every state change runs in one transaction: the guarded status update, the status
history row, notifications, and the audit entry commit together or not at all.
"""

import uuid
from enum import StrEnum

from sqlalchemy import update
from sqlalchemy.orm import Session

from app.core.errors import AppError, ConflictError, ForbiddenError
from app.modules.audit.service import AuditAction, record
from app.modules.notifications.service import notify
from app.modules.requests.models import (
    CourseInquiry,
    InquiryStatus,
    RequestKind,
    RequestStatusHistory,
    TranscriptStatus,
)
from app.modules.requests.policies import RequestRow, can_handle
from app.modules.requests.status import STATUS_LABELS, validate_transition
from app.modules.users.models import User, UserRole

KIND_LABELS = {
    RequestKind.INQUIRY: "course-registration inquiry",
    RequestKind.TRANSCRIPT: "transcript request",
}


def kind_of(request: RequestRow) -> RequestKind:
    return RequestKind.INQUIRY if isinstance(request, CourseInquiry) else RequestKind.TRANSCRIPT


def _summary(request: RequestRow) -> str:
    if isinstance(request, CourseInquiry):
        return f"“{request.title}”"
    return request.request_type.name


def _title(request: RequestRow) -> str:
    if isinstance(request, CourseInquiry):
        return f"“{request.title}”"
    return f"your {request.request_type.name.lower()} request"


def record_submission(db: Session, request: RequestRow, actor: User) -> None:
    """History entry for the initial status; called when a request is created (Phase 6)."""
    db.add(
        RequestStatusHistory(
            request_type=kind_of(request),
            request_id=request.id,
            previous_status=None,
            new_status=request.status.value,
            changed_by=actor.id,
        )
    )


def change_status(
    db: Session,
    request: RequestRow,
    new_status: InquiryStatus | TranscriptStatus,
    *,
    actor: User,
    note: str | None = None,
    ip: str | None = None,
) -> RequestRow:
    kind = kind_of(request)
    if not can_handle(request, actor):
        raise ForbiddenError("You can't update this request.")
    expected_type = InquiryStatus if kind is RequestKind.INQUIRY else TranscriptStatus
    if not isinstance(new_status, expected_type):
        raise AppError(
            "Unknown status for this request type.", code="VALIDATION_ERROR", status_code=422
        )

    old_status: StrEnum = request.status
    validate_transition(kind, old_status, new_status)

    model = type(request)
    # Optimistic guard: fails if someone else changed the status since it was read.
    result = db.execute(
        update(model)
        .where(model.id == request.id, model.status == old_status)
        .values(status=new_status)
        .execution_options(synchronize_session=False)
    )
    if result.rowcount != 1:  # type: ignore[attr-defined]
        db.rollback()
        raise ConflictError(
            "This request was updated by someone else. Reload it and try again.",
            code="STALE_REQUEST",
        )
    db.add(
        RequestStatusHistory(
            request_type=kind,
            request_id=request.id,
            previous_status=old_status.value,
            new_status=new_status.value,
            changed_by=actor.id,
            note=note,
        )
    )
    if actor.id != request.student_id:
        label = STATUS_LABELS[new_status.value]
        notify(
            db,
            user_id=request.student_id,
            title=f"Your {KIND_LABELS[kind]} is now: {label}",
            message=(
                f"The status of {_title(request)} changed from "
                f"{STATUS_LABELS[old_status.value]} to {label}."
                + (
                    " Please check the request and reply with the information requested."
                    if new_status.value == "waiting_for_student"
                    else ""
                )
            ),
            type=f"{kind.value}.status_changed",
            related_entity_type=kind.value,
            related_entity_id=request.id,
        )
    record(
        db,
        AuditAction.REQUEST_STATUS_CHANGED,
        actor_id=actor.id,
        entity_type=kind.value,
        entity_id=request.id,
        details={"from": old_status.value, "to": new_status.value},
        ip_address=ip,
    )
    db.commit()
    db.refresh(request)
    return request


def assign(
    db: Session,
    request: RequestRow,
    staff_id: uuid.UUID | None,
    *,
    actor: User,
    ip: str | None = None,
) -> RequestRow:
    """Assign (or unassign with None) a request to a staff member. Admin only."""
    if actor.role is not UserRole.ADMIN:
        raise ForbiddenError("Only administrators can assign requests.")
    kind = kind_of(request)
    staff: User | None = None
    if staff_id is not None:
        staff = db.get(User, staff_id)
        if staff is None or staff.role is not UserRole.STAFF or not staff.is_active:
            raise AppError(
                "Choose an active staff member.", code="INVALID_ASSIGNEE", status_code=422
            )

    previous = request.assigned_staff_id
    request.assigned_staff_id = staff_id
    if staff is not None and staff.id != previous:
        notify(
            db,
            user_id=staff.id,
            title=f"New {KIND_LABELS[kind]} assigned to you",
            message=(
                f"You've been assigned a {KIND_LABELS[kind]} from "
                f"{request.student.full_name}: {_summary(request)}."
            ),
            type=f"{kind.value}.assigned",
            related_entity_type=kind.value,
            related_entity_id=request.id,
        )
    record(
        db,
        AuditAction.REQUEST_ASSIGNED,
        actor_id=actor.id,
        entity_type=kind.value,
        entity_id=request.id,
        details={
            "from": str(previous) if previous else None,
            "to": str(staff_id) if staff_id else None,
        },
        ip_address=ip,
    )
    db.commit()
    db.refresh(request)
    return request
