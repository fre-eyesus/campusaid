"""Course-registration inquiries and transcript requests (PRD §9.5, §9.6).

Students submit and follow their own requests; staff and administrators handle those they may
see. Both kinds share one workflow, so the endpoints mirror each other.
"""

import uuid
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, File, Form, Header, Query, Response, UploadFile, status
from fastapi.exceptions import RequestValidationError
from pydantic import BaseModel, ValidationError
from sqlalchemy.orm import Session

from app.api.deps import (
    DB,
    AdminUser,
    AppSettings,
    ClientIP,
    CurrentUser,
    Limiter,
    StaffOrAdmin,
    Storage,
    StudentUser,
)
from app.core.errors import NotFoundError, ServiceUnavailableError
from app.core.files import download
from app.core.pagination import Page, PageParams, page_params, paginate
from app.modules.requests import service
from app.modules.requests.attachments import read_attachment
from app.modules.requests.models import (
    CourseInquiry,
    InquiryCategory,
    InquiryStatus,
    TranscriptRequest,
    TranscriptStatus,
)
from app.modules.requests.policies import RequestRow, get_visible_or_404
from app.modules.requests.schemas import (
    Assignment,
    HistoryOut,
    InquiryCreate,
    InquiryDetail,
    InquiryOut,
    InquiryStatusChange,
    InquiryUpdate,
    ResponseCreate,
    ResponseOut,
    StaffInquiryDetail,
    StaffInquiryOut,
    StaffResponseOut,
    StaffTranscriptDetail,
    StaffTranscriptOut,
    TranscriptCreate,
    TranscriptDetail,
    TranscriptOut,
    TranscriptStatusChange,
    TranscriptUpdate,
)
from app.modules.requests.status import allowed_next
from app.modules.users.models import User, UserRole
from app.storage.backends import StorageError

router = APIRouter()
inquiries = APIRouter(prefix="/inquiries", tags=["course inquiries"])
transcripts = APIRouter(prefix="/transcript-requests", tags=["transcript requests"])
admin = APIRouter(prefix="/admin", tags=["admin"])

Pagination = Annotated[PageParams, Depends(page_params)]
Search = Annotated[str | None, Query(max_length=100, description="Student ID, name, or title")]
Assigned = Annotated[Literal["me", "none"] | None, Query()]
# Sent by the form so that a double click or a retry can't create two requests.
IdempotencyKey = Annotated[str | None, Header(min_length=8, max_length=64, pattern=r"^[\w\-]+$")]


def _limit(limiter: Limiter, user: User, settings: AppSettings) -> None:
    limiter.hit(f"requests:{user.id}", limit=settings.rate_limit_requests_per_minute)


def _page[T: BaseModel](
    db: Session, query: Any, pagination: PageParams, schema: type[T]
) -> Page[T]:
    items, total = paginate(db, query, pagination)
    return Page(
        items=[schema.model_validate(i) for i in items],
        page=pagination.page,
        page_size=pagination.page_size,
        total=total,
    )


def _detail(db: Session, request: RequestRow, user: User) -> dict[str, Any]:
    """The parts of a detail view that depend on who is looking."""
    history = [HistoryOut.model_validate(h) for h in service.history(db, request)]
    if user.role is UserRole.STUDENT:
        replies = service.responses(db, request, include_internal=False)
        return {"history": history, "responses": [ResponseOut.model_validate(r) for r in replies]}
    replies = service.responses(db, request, include_internal=True)
    return {
        "history": history,
        "responses": [StaffResponseOut.model_validate(r) for r in replies],
        "allowed_statuses": sorted(
            s.value for s in allowed_next(service.kind_of(request), request.status)
        ),
    }


def _inquiry_detail(
    db: Session, inquiry: CourseInquiry, user: User
) -> InquiryDetail | StaffInquiryDetail:
    extra = _detail(db, inquiry, user)
    if user.role is UserRole.STUDENT:
        return InquiryDetail(**InquiryOut.model_validate(inquiry).model_dump(), **extra)
    return StaffInquiryDetail(**StaffInquiryOut.model_validate(inquiry).model_dump(), **extra)


def _transcript_detail(
    db: Session, request: TranscriptRequest, user: User
) -> TranscriptDetail | StaffTranscriptDetail:
    extra = _detail(db, request, user)
    if user.role is UserRole.STUDENT:
        return TranscriptDetail(**TranscriptOut.model_validate(request).model_dump(), **extra)
    return StaffTranscriptDetail(**StaffTranscriptOut.model_validate(request).model_dump(), **extra)


def _reply(
    db: Session, request: RequestRow, body: ResponseCreate, user: User, ip: str
) -> ResponseOut | StaffResponseOut:
    response = service.respond(
        db,
        request,
        body.message,
        actor=user,
        is_internal=body.is_internal,
        document_ids=body.document_ids,
        ip=ip,
    )
    schema = ResponseOut if user.role is UserRole.STUDENT else StaffResponseOut
    return schema.model_validate(response)


# ---- Course-registration inquiries ----


@inquiries.post("", response_model=InquiryOut, status_code=status.HTTP_201_CREATED)
def submit_inquiry(
    student: StudentUser,
    db: DB,
    settings: AppSettings,
    storage: Storage,
    limiter: Limiter,
    ip: ClientIP,
    title: Annotated[str, Form()],
    category: Annotated[InquiryCategory, Form()],
    description: Annotated[str, Form()],
    attachment: Annotated[UploadFile | None, File()] = None,
    idempotency_key: IdempotencyKey = None,
) -> CourseInquiry:
    """Submit an inquiry (multipart form), with an optional PDF, PNG, or JPG attachment."""
    _limit(limiter, student, settings)
    try:
        data = InquiryCreate(title=title, category=category, description=description)
    except ValidationError as exc:
        raise RequestValidationError(exc.errors()) from None
    # Browsers send an empty, unnamed part when no file was chosen.
    file = read_attachment(attachment, settings) if attachment and attachment.filename else None
    return service.submit_inquiry(
        db,
        student,
        data,
        attachment=file,
        idempotency_key=idempotency_key,
        storage=storage,
        ip=ip,
    )


@inquiries.get("/my", response_model=Page[InquiryOut])
def my_inquiries(
    student: StudentUser,
    db: DB,
    pagination: Pagination,
    status: InquiryStatus | None = None,
) -> Page[InquiryOut]:
    return _page(
        db, service.list_query(CourseInquiry, student, status=status), pagination, InquiryOut
    )


@inquiries.get("", response_model=Page[StaffInquiryOut])
def list_inquiries(
    user: StaffOrAdmin,
    db: DB,
    pagination: Pagination,
    status: InquiryStatus | None = None,
    category: InquiryCategory | None = None,
    q: Search = None,
    assigned: Assigned = None,
) -> Page[StaffInquiryOut]:
    query = service.list_query(CourseInquiry, user, status=status, q=q, assigned=assigned)
    if category is not None:
        query = query.where(CourseInquiry.category == category)
    return _page(db, query, pagination, StaffInquiryOut)


@inquiries.get("/{inquiry_id}", response_model=StaffInquiryDetail | InquiryDetail)
def get_inquiry(
    inquiry_id: uuid.UUID, user: CurrentUser, db: DB
) -> InquiryDetail | StaffInquiryDetail:
    return _inquiry_detail(db, get_visible_or_404(db, CourseInquiry, inquiry_id, user), user)


@inquiries.get("/{inquiry_id}/attachment", response_class=Response)
def get_attachment(inquiry_id: uuid.UUID, user: CurrentUser, db: DB, storage: Storage) -> Response:
    inquiry = get_visible_or_404(db, CourseInquiry, inquiry_id, user)
    if inquiry.attachment_storage_key is None:
        raise NotFoundError("This inquiry has no attachment.")
    try:
        data = storage.read(inquiry.attachment_storage_key)
    except StorageError as exc:
        raise ServiceUnavailableError("The attachment isn't available right now.") from exc
    return download(data, inquiry.attachment_filename or "attachment")


@inquiries.patch("/{inquiry_id}", response_model=InquiryOut)
def edit_inquiry(
    inquiry_id: uuid.UUID, body: InquiryUpdate, student: StudentUser, db: DB, ip: ClientIP
) -> CourseInquiry:
    """Correct an inquiry that nobody has started working on."""
    inquiry = get_visible_or_404(db, CourseInquiry, inquiry_id, student, for_update=True)
    service.edit(db, inquiry, body, actor=student, ip=ip)
    return inquiry


@inquiries.post(
    "/{inquiry_id}/responses",
    response_model=StaffResponseOut | ResponseOut,
    status_code=status.HTTP_201_CREATED,
)
def reply_to_inquiry(
    inquiry_id: uuid.UUID,
    body: ResponseCreate,
    user: CurrentUser,
    db: DB,
    settings: AppSettings,
    limiter: Limiter,
    ip: ClientIP,
) -> ResponseOut | StaffResponseOut:
    _limit(limiter, user, settings)
    inquiry = get_visible_or_404(db, CourseInquiry, inquiry_id, user, for_update=True)
    return _reply(db, inquiry, body, user, ip)


@inquiries.patch("/{inquiry_id}/status", response_model=StaffInquiryDetail)
def change_inquiry_status(
    inquiry_id: uuid.UUID, body: InquiryStatusChange, user: StaffOrAdmin, db: DB, ip: ClientIP
) -> InquiryDetail | StaffInquiryDetail:
    inquiry = get_visible_or_404(db, CourseInquiry, inquiry_id, user, for_update=True)
    service.change_status(db, inquiry, body.status, actor=user, note=body.note, ip=ip)
    return _inquiry_detail(db, inquiry, user)


@admin.patch("/inquiries/{inquiry_id}/assign", response_model=StaffInquiryDetail)
def assign_inquiry(
    inquiry_id: uuid.UUID, body: Assignment, user: AdminUser, db: DB, ip: ClientIP
) -> InquiryDetail | StaffInquiryDetail:
    inquiry = get_visible_or_404(db, CourseInquiry, inquiry_id, user, for_update=True)
    service.assign(db, inquiry, body.staff_id, actor=user, ip=ip)
    return _inquiry_detail(db, inquiry, user)


# ---- Transcript requests ----


@transcripts.post("", response_model=TranscriptOut, status_code=status.HTTP_201_CREATED)
def submit_transcript_request(
    body: TranscriptCreate,
    student: StudentUser,
    db: DB,
    settings: AppSettings,
    limiter: Limiter,
    ip: ClientIP,
    idempotency_key: IdempotencyKey = None,
) -> TranscriptRequest:
    """Submit a transcript request. The student's name and ID come from their account."""
    _limit(limiter, student, settings)
    return service.submit_transcript(db, student, body, idempotency_key=idempotency_key, ip=ip)


@transcripts.get("/my", response_model=Page[TranscriptOut])
def my_transcript_requests(
    student: StudentUser,
    db: DB,
    pagination: Pagination,
    status: TranscriptStatus | None = None,
) -> Page[TranscriptOut]:
    return _page(
        db,
        service.list_query(TranscriptRequest, student, status=status),
        pagination,
        TranscriptOut,
    )


@transcripts.get("", response_model=Page[StaffTranscriptOut])
def list_transcript_requests(
    user: StaffOrAdmin,
    db: DB,
    pagination: Pagination,
    status: TranscriptStatus | None = None,
    request_type_id: uuid.UUID | None = None,
    q: Search = None,
    assigned: Assigned = None,
) -> Page[StaffTranscriptOut]:
    query = service.list_query(TranscriptRequest, user, status=status, q=q, assigned=assigned)
    if request_type_id is not None:
        query = query.where(TranscriptRequest.request_type_id == request_type_id)
    return _page(db, query, pagination, StaffTranscriptOut)


@transcripts.get("/{request_id}", response_model=StaffTranscriptDetail | TranscriptDetail)
def get_transcript_request(
    request_id: uuid.UUID, user: CurrentUser, db: DB
) -> TranscriptDetail | StaffTranscriptDetail:
    request = get_visible_or_404(db, TranscriptRequest, request_id, user)
    return _transcript_detail(db, request, user)


@transcripts.patch("/{request_id}", response_model=TranscriptOut)
def edit_transcript_request(
    request_id: uuid.UUID, body: TranscriptUpdate, student: StudentUser, db: DB, ip: ClientIP
) -> TranscriptRequest:
    """Correct a request that nobody has started working on."""
    request = get_visible_or_404(db, TranscriptRequest, request_id, student, for_update=True)
    service.edit(db, request, body, actor=student, ip=ip)
    return request


@transcripts.post(
    "/{request_id}/responses",
    response_model=StaffResponseOut | ResponseOut,
    status_code=status.HTTP_201_CREATED,
)
def reply_to_transcript_request(
    request_id: uuid.UUID,
    body: ResponseCreate,
    user: CurrentUser,
    db: DB,
    settings: AppSettings,
    limiter: Limiter,
    ip: ClientIP,
) -> ResponseOut | StaffResponseOut:
    _limit(limiter, user, settings)
    request = get_visible_or_404(db, TranscriptRequest, request_id, user, for_update=True)
    return _reply(db, request, body, user, ip)


@transcripts.patch("/{request_id}/status", response_model=StaffTranscriptDetail)
def change_transcript_status(
    request_id: uuid.UUID, body: TranscriptStatusChange, user: StaffOrAdmin, db: DB, ip: ClientIP
) -> TranscriptDetail | StaffTranscriptDetail:
    request = get_visible_or_404(db, TranscriptRequest, request_id, user, for_update=True)
    service.change_status(
        db,
        request,
        body.status,
        actor=user,
        note=body.note,
        completion_notes=body.completion_notes,
        ip=ip,
    )
    return _transcript_detail(db, request, user)


@admin.patch("/transcript-requests/{request_id}/assign", response_model=StaffTranscriptDetail)
def assign_transcript_request(
    request_id: uuid.UUID, body: Assignment, user: AdminUser, db: DB, ip: ClientIP
) -> TranscriptDetail | StaffTranscriptDetail:
    request = get_visible_or_404(db, TranscriptRequest, request_id, user, for_update=True)
    service.assign(db, request, body.staff_id, actor=user, ip=ip)
    return _transcript_detail(db, request, user)


router.include_router(inquiries)
router.include_router(transcripts)
router.include_router(admin)
