"""Workflow operations shared by course-registration inquiries and transcript requests.

Each operation is one transaction: the change itself, its status history, notifications, and
the audit entry are saved together or not at all. Callers pass requests loaded with
`get_visible_or_404(..., for_update=True)`, so access is already checked and the row is locked.
"""

import logging
import uuid
from collections.abc import Callable
from typing import Any

from sqlalchemy import Select, func, or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.core.errors import AppError, ConflictError, ForbiddenError, ServiceUnavailableError
from app.modules.audit.service import AuditAction, record
from app.modules.documents.models import Document, retrievable
from app.modules.notifications.service import active_admin_ids, notify
from app.modules.requests.attachments import Attachment
from app.modules.requests.models import (
    CourseInquiry,
    InquiryStatus,
    RequestKind,
    RequestResponse,
    RequestStatusHistory,
    ResponseDocument,
    TranscriptRequest,
    TranscriptRequestType,
    TranscriptStatus,
)
from app.modules.requests.policies import RequestRow, can_handle, visibility_filter
from app.modules.requests.schemas import (
    InquiryCreate,
    InquiryUpdate,
    TranscriptCreate,
    TranscriptUpdate,
)
from app.modules.requests.status import STATUS_LABELS, is_terminal, validate_transition
from app.modules.users.models import Department, User, UserRole
from app.storage.backends import StorageBackend, StorageError

logger = logging.getLogger("campusaid.requests")

Status = InquiryStatus | TranscriptStatus

KIND_LABELS = {
    RequestKind.INQUIRY: "course-registration inquiry",
    RequestKind.TRANSCRIPT: "transcript request",
}
# The student has to be told what is missing, or why the request was turned down.
NOTE_REQUIRED = {"waiting_for_student", "rejected"}
COMPLETION_NOTE_ALLOWED = {"ready_for_collection", "completed"}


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


def _field_error(field: str, message: str) -> AppError:
    return AppError(
        message,
        code="VALIDATION_ERROR",
        status_code=422,
        details={"fields": [{"field": field, "message": message}]},
    )


# ---- Notifications ----


def handlers(db: Session, request: RequestRow) -> list[uuid.UUID]:
    """Who should act on a request: its assignee, else its department, else administrators."""
    if request.assigned_staff_id is not None:
        return [request.assigned_staff_id]
    if request.department_id is not None:
        staff = db.scalars(
            select(User.id).where(
                User.role == UserRole.STAFF,
                User.is_active.is_(True),
                User.department_id == request.department_id,
            )
        ).all()
        if staff:
            return list(staff)
    return active_admin_ids(db)


def _notify(
    db: Session,
    request: RequestRow,
    user_ids: list[uuid.UUID],
    *,
    event: str,
    title: str,
    message: str,
) -> None:
    kind = kind_of(request)
    for user_id in user_ids:
        notify(
            db,
            user_id=user_id,
            title=title,
            message=message,
            type=f"{kind.value}.{event}",
            related_entity_type=kind.value,
            related_entity_id=request.id,
        )


def _audit(
    db: Session,
    action: AuditAction,
    request: RequestRow,
    actor: User,
    ip: str | None,
    **details: Any,
) -> None:
    record(
        db,
        action,
        actor_id=actor.id,
        entity_type=kind_of(request).value,
        entity_id=request.id,
        details=details,
        ip_address=ip,
    )


# ---- Submission ----


def _find_by_key[M: (CourseInquiry, TranscriptRequest)](
    db: Session, model: type[M], student: User, key: str | None
) -> M | None:
    if key is None:
        return None
    return db.scalar(
        select(model).where(model.student_id == student.id, model.idempotency_key == key)
    )


def _submit[M: (CourseInquiry, TranscriptRequest)](
    db: Session, request: M, student: User, *, ip: str
) -> M:
    """Save a new request. Repeating an idempotency key returns the first request instead."""
    model, key = type(request), request.idempotency_key
    db.add(request)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        existing = _find_by_key(db, model, student, key)
        if existing is None:
            raise
        return existing
    kind = kind_of(request)
    db.add(
        RequestStatusHistory(
            request_type=kind,
            request_id=request.id,
            previous_status=None,
            new_status=request.status.value,
            changed_by=student.id,
        )
    )
    _notify(
        db,
        request,
        [student.id],
        event="received",
        title=f"We received your {KIND_LABELS[kind]}",
        message=f"We received {_title(request)}. You'll be notified when its status changes.",
    )
    _notify(
        db,
        request,
        handlers(db, request),
        event="submitted",
        title=f"New {KIND_LABELS[kind]}",
        message=f"{student.full_name} submitted a {KIND_LABELS[kind]}: {_summary(request)}.",
    )
    _audit(db, AuditAction.REQUEST_SUBMITTED, request, student, ip)
    db.commit()
    db.refresh(request)
    return request


def submit_inquiry(
    db: Session,
    student: User,
    data: InquiryCreate,
    *,
    attachment: Attachment | None,
    idempotency_key: str | None,
    storage: StorageBackend,
    ip: str,
) -> CourseInquiry:
    existing = _find_by_key(db, CourseInquiry, student, idempotency_key)
    if existing is not None:
        return existing
    inquiry = CourseInquiry(
        student_id=student.id,
        department_id=student.department_id,
        idempotency_key=idempotency_key,
        status=InquiryStatus.SUBMITTED,
        **data.model_dump(),
    )
    if attachment is None:
        return _submit(db, inquiry, student, ip=ip)

    key = attachment.new_key()
    inquiry.attachment_storage_key = key
    inquiry.attachment_filename = attachment.filename
    inquiry.attachment_size_bytes = len(attachment.data)
    try:
        storage.save(key, attachment.data)
    except StorageError as exc:
        logger.exception("Could not store an attachment")
        raise ServiceUnavailableError(
            "The attachment couldn't be saved. Please try again."
        ) from exc
    saved = False
    try:
        result = _submit(db, inquiry, student, ip=ip)
        saved = result.attachment_storage_key == key
        return result
    finally:
        if not saved:
            try:
                storage.delete(key)
            except StorageError:
                logger.warning("Could not delete an unused attachment")


def _active_type(db: Session, type_id: uuid.UUID) -> TranscriptRequestType:
    request_type = db.get(TranscriptRequestType, type_id)
    if request_type is None or not request_type.is_active:
        raise _field_error("request_type_id", "Choose one of the available request types.")
    return request_type


def submit_transcript(
    db: Session, student: User, data: TranscriptCreate, *, idempotency_key: str | None, ip: str
) -> TranscriptRequest:
    existing = _find_by_key(db, TranscriptRequest, student, idempotency_key)
    if existing is not None:
        return existing
    request_type = _active_type(db, data.request_type_id)
    department = db.get(Department, data.department_id)
    if department is None:
        raise _field_error("department_id", "Unknown department.")
    request = TranscriptRequest(
        student_id=student.id,
        # Name and ID come from the account, so nobody can request someone else's transcript.
        full_name=student.full_name,
        student_number=student.student_id,
        department_name=department.name,
        request_type=request_type,
        idempotency_key=idempotency_key,
        status=TranscriptStatus.SUBMITTED,
        **data.model_dump(exclude={"request_type_id"}),
    )
    return _submit(db, request, student, ip=ip)


def edit(
    db: Session,
    request: RequestRow,
    data: InquiryUpdate | TranscriptUpdate,
    *,
    actor: User,
    ip: str,
) -> None:
    """Students may correct their own request until someone starts working on it."""
    if request.status.value != "submitted":
        raise ConflictError(
            "This request is already being handled and can't be edited. Add a reply instead.",
            code="NOT_EDITABLE",
        )
    changes = {
        name: value
        for name, value in data.model_dump(exclude_unset=True).items()
        # Only the optional field can be cleared.
        if value is not None or name == "additional_information"
    }
    if "request_type_id" in changes:
        _active_type(db, changes["request_type_id"])
    for name, value in changes.items():
        setattr(request, name, value)
    if changes:
        if request.assigned_staff_id is not None:
            _notify(
                db,
                request,
                [request.assigned_staff_id],
                event="updated",
                title=f"A {KIND_LABELS[kind_of(request)]} was edited",
                message=f"{actor.full_name} edited {_summary(request)}.",
            )
        _audit(db, AuditAction.REQUEST_UPDATED, request, actor, ip, fields=sorted(changes))
    db.commit()
    db.refresh(request)


# ---- Status ----


def _transition(
    db: Session,
    request: RequestRow,
    new_status: Status,
    *,
    actor: User,
    note: str | None,
    ip: str | None,
) -> None:
    """Move the request on, without committing."""
    kind = kind_of(request)
    old_status: Status = request.status
    validate_transition(kind, old_status, new_status)

    model = type(request)
    # Guards callers that didn't lock the row: fails if the status changed since it was read.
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
    label = STATUS_LABELS[new_status.value]
    if actor.id != request.student_id:
        waiting = new_status.value == "waiting_for_student"
        _notify(
            db,
            request,
            [request.student_id],
            event="status_changed",
            title=(
                f"Your {KIND_LABELS[kind]} needs more information"
                if waiting
                else f"Your {KIND_LABELS[kind]} is now: {label}"
            ),
            message=(
                f"The status of {_title(request)} changed from "
                f"{STATUS_LABELS[old_status.value]} to {label}."
                + (" Open it to see what is needed, then reply." if waiting else "")
            ),
        )
        if request.assigned_staff_id not in (None, actor.id):
            _notify(
                db,
                request,
                [request.assigned_staff_id],
                event="updated",
                title=f"A {KIND_LABELS[kind]} assigned to you was updated",
                message=f"{actor.full_name} changed {_summary(request)} to {label}.",
            )
    _audit(
        db,
        AuditAction.REQUEST_STATUS_CHANGED,
        request,
        actor,
        ip,
        **{"from": old_status.value, "to": new_status.value},
    )


def change_status(
    db: Session,
    request: RequestRow,
    new_status: Status,
    *,
    actor: User,
    note: str | None = None,
    completion_notes: str | None = None,
    ip: str | None = None,
) -> RequestRow:
    """Staff action. `note` and `completion_notes` are shown to the student."""
    if not can_handle(request, actor):
        raise ForbiddenError("You can't update this request.")
    expected = InquiryStatus if isinstance(request, CourseInquiry) else TranscriptStatus
    if not isinstance(new_status, expected):
        raise _field_error("status", "Unknown status for this request type.")
    # First, so an impossible move is reported as that and not as a missing note.
    validate_transition(kind_of(request), request.status, new_status)
    if new_status.value in NOTE_REQUIRED and not note:
        raise _field_error(
            "note",
            "Explain why the request is rejected."
            if new_status.value == "rejected"
            else "Tell the student what information is needed.",
        )
    if completion_notes is not None:
        if new_status.value not in COMPLETION_NOTE_ALLOWED:
            raise _field_error(
                "completion_notes", "Completion notes are for finished or collectable requests."
            )
        if isinstance(request, TranscriptRequest):
            request.completion_notes = completion_notes
            db.flush()
    _transition(db, request, new_status, actor=actor, note=note, ip=ip)
    db.commit()
    db.refresh(request)
    return request


# ---- Replies ----


def _linked_documents(db: Session, document_ids: list[uuid.UUID]) -> list[ResponseDocument]:
    unique = list(dict.fromkeys(document_ids))
    if not unique:
        return []
    found = db.execute(
        select(Document.id, Document.title).where(Document.id.in_(unique), retrievable())
    ).all()
    if len(found) != len(unique):
        raise _field_error("document_ids", "Only documents currently in force can be linked.")
    return [ResponseDocument(document_id=row.id, title=row.title) for row in found]


def respond(
    db: Session,
    request: RequestRow,
    message: str,
    *,
    actor: User,
    is_internal: bool = False,
    document_ids: list[uuid.UUID] | None = None,
    ip: str | None = None,
) -> RequestResponse:
    """Add a reply, or a staff-only internal note."""
    kind = kind_of(request)
    by_student = actor.id == request.student_id
    if by_student and (is_internal or document_ids):
        raise ForbiddenError("Only staff can add internal notes or link documents.")
    if not by_student and not can_handle(request, actor):
        raise ForbiddenError("You can't reply to this request.")
    if not is_internal and is_terminal(kind, request.status):
        raise ConflictError(
            "This request is closed. Submit a new one if you still need help."
            if by_student
            else "This request is closed. You can still add internal notes.",
            code="REQUEST_CLOSED",
        )

    response = RequestResponse(
        request_type=kind,
        request_id=request.id,
        author_id=actor.id,
        message=message,
        is_internal=is_internal,
        documents=_linked_documents(db, document_ids or []),
    )
    db.add(response)
    if by_student:
        waiting = request.status.value == "waiting_for_student"
        _notify(
            db,
            request,
            handlers(db, request),
            event="student_replied",
            title=f"New reply on a {KIND_LABELS[kind]}",
            message=f"{actor.full_name} replied on {_summary(request)}.",
        )
        if waiting:
            under_review: Status = (
                InquiryStatus.UNDER_REVIEW
                if kind is RequestKind.INQUIRY
                else TranscriptStatus.UNDER_REVIEW
            )
            _transition(db, request, under_review, actor=actor, note=None, ip=ip)
    elif not is_internal:
        _notify(
            db,
            request,
            [request.student_id],
            event="responded",
            title=f"New reply on your {KIND_LABELS[kind]}",
            message=f"{actor.full_name} replied to {_title(request)}.",
        )
    if not is_internal:
        # Internal notes don't touch this: students can see it, and would notice.
        db.execute(
            update(type(request))
            .where(type(request).id == request.id)
            .values(updated_at=func.now())
            .execution_options(synchronize_session=False)
        )
    _audit(db, AuditAction.REQUEST_RESPONDED, request, actor, ip, internal=is_internal)
    db.commit()
    db.refresh(request)
    db.refresh(response)
    return response


# ---- Assignment ----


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
    if is_terminal(kind, request.status):
        raise ConflictError("This request is closed.", code="REQUEST_CLOSED")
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
        _notify(
            db,
            request,
            [staff.id],
            event="assigned",
            title=f"New {KIND_LABELS[kind]} assigned to you",
            message=(
                f"You've been assigned a {KIND_LABELS[kind]} from "
                f"{request.student.full_name}: {_summary(request)}."
            ),
        )
    _audit(
        db,
        AuditAction.REQUEST_ASSIGNED,
        request,
        actor,
        ip,
        **{
            "from": str(previous) if previous else None,
            "to": str(staff_id) if staff_id else None,
        },
    )
    db.commit()
    db.refresh(request)
    return request


def release_assignments(db: Session, staff_id: uuid.UUID) -> int:
    """Return a departing staff member's open requests to their department's shared list.

    Joins the caller's transaction. Without this, only administrators could still see them.
    """
    released = 0
    for model, closed in (
        (CourseInquiry, [InquiryStatus.RESOLVED, InquiryStatus.REJECTED]),
        (TranscriptRequest, [TranscriptStatus.COMPLETED, TranscriptStatus.REJECTED]),
    ):
        result = db.execute(
            update(model)
            .where(model.assigned_staff_id == staff_id, model.status.not_in(closed))
            .values(assigned_staff_id=None)
        )
        released += result.rowcount  # type: ignore[attr-defined]
    return released


# ---- Reading ----


def list_query[M: (CourseInquiry, TranscriptRequest)](
    model: type[M],
    user: User,
    *,
    status: Status | None,
    q: str | None = None,
    assigned: str | None = None,
) -> Select[M]:
    query = (
        select(model)
        .where(visibility_filter(model, user))
        .order_by(model.created_at.desc(), model.id)
        .options(selectinload(model.assigned_staff))
    )
    if status is not None:
        query = query.where(model.status == status)
    if assigned == "me":
        query = query.where(model.assigned_staff_id == user.id)
    elif assigned == "none":
        query = query.where(model.assigned_staff_id.is_(None))
    if q and q.strip():
        term = q.strip()
        contains: Callable[[Any], Any] = lambda column: column.icontains(term, autoescape=True)  # noqa: E731
        matches = [
            model.student_id.in_(
                select(User.id).where(or_(contains(User.student_id), contains(User.full_name)))
            )
        ]
        if model is CourseInquiry:
            matches.append(contains(CourseInquiry.title))
        query = query.where(or_(*matches))
    return query


def responses(db: Session, request: RequestRow, *, include_internal: bool) -> list[RequestResponse]:
    query = (
        select(RequestResponse)
        .where(
            RequestResponse.request_type == kind_of(request),
            RequestResponse.request_id == request.id,
        )
        .order_by(RequestResponse.created_at, RequestResponse.id)
        .options(selectinload(RequestResponse.documents))
    )
    if not include_internal:
        query = query.where(RequestResponse.is_internal.is_(False))
    return list(db.scalars(query))


def history(db: Session, request: RequestRow) -> list[RequestStatusHistory]:
    return list(
        db.scalars(
            select(RequestStatusHistory)
            .where(
                RequestStatusHistory.request_type == kind_of(request),
                RequestStatusHistory.request_id == request.id,
            )
            .order_by(RequestStatusHistory.created_at, RequestStatusHistory.id)
        )
    )
