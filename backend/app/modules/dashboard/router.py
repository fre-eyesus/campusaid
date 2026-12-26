"""Role dashboards (PRD §9.8, FR-028) and the read-only settings view."""

import uuid
from collections.abc import Sequence
from datetime import datetime
from typing import Any, Literal

from fastapi import APIRouter
from pydantic import BaseModel
from sqlalchemy import ColumnElement, and_, func, select
from sqlalchemy.orm import Session

from app.api.deps import DB, AdminUser, AppSettings, CurrentUser, StudentUser
from app.core.errors import ForbiddenError
from app.modules.documents.models import (
    ApprovalStatus,
    Document,
    ProcessingStatus,
    retrievable,
)
from app.modules.notifications.service import unread_count
from app.modules.requests.models import CourseInquiry, TranscriptRequest
from app.modules.requests.policies import RequestModel, visibility_filter
from app.modules.requests.status import INQUIRY_TRANSITIONS, TRANSCRIPT_TRANSITIONS
from app.modules.users.models import User, UserRole

router = APIRouter(tags=["dashboard"])

RECENT = 6
MODELS: tuple[RequestModel, ...] = (CourseInquiry, TranscriptRequest)


class RequestSummary(BaseModel):
    kind: Literal["inquiry", "transcript"]
    id: uuid.UUID
    title: str
    status: str
    student_name: str
    created_at: datetime
    updated_at: datetime


class StudentDashboard(BaseModel):
    open_requests: int
    waiting_for_you: int
    unread_notifications: int
    recent_requests: list[RequestSummary]


class StaffDashboard(BaseModel):
    assigned_to_you: int
    unassigned: int
    waiting_for_student: int
    # Open requests that need staff action, oldest first.
    to_do: list[RequestSummary]


class AdminDashboard(BaseModel):
    students: int
    staff: int
    documents: int
    active_documents: int
    documents_to_review: int
    failed_documents: int
    inquiries: int
    transcript_requests: int
    pending_requests: int
    unassigned_requests: int
    recent_requests: list[RequestSummary]


class SettingsView(BaseModel):
    llm_provider: str
    llm_model: str
    embedding_provider: str
    embedding_model: str
    rag_top_k: int
    rag_similarity_threshold: float
    chunk_size_tokens: int
    chunk_overlap_tokens: int
    max_upload_mb: int
    max_attachment_mb: int


def _is_open(model: RequestModel) -> ColumnElement[bool]:
    table: Any = INQUIRY_TRANSITIONS if model is CourseInquiry else TRANSCRIPT_TRANSITIONS
    return model.status.in_([status for status, following in table.items() if following])


def _waiting(model: RequestModel) -> ColumnElement[bool]:
    return model.status == "waiting_for_student"


def _count(db: Session, user: User, condition: Any = lambda model: True) -> int:
    """Requests of both kinds that the user may see and that match the condition."""
    return sum(
        db.scalar(
            select(func.count())
            .select_from(model)
            .where(visibility_filter(model, user), condition(model))
        )
        or 0
        for model in MODELS
    )


def _summaries(
    db: Session, user: User, condition: Any = lambda model: True, *, oldest_first: bool = False
) -> list[RequestSummary]:
    found: list[RequestSummary] = []
    for model in MODELS:
        order = model.updated_at.asc() if oldest_first else model.updated_at.desc()
        rows: Sequence[Any] = db.scalars(
            select(model)
            .where(visibility_filter(model, user), condition(model))
            .order_by(order)
            .limit(RECENT)
        ).all()
        found += [
            RequestSummary(
                kind="inquiry" if isinstance(row, CourseInquiry) else "transcript",
                id=row.id,
                title=row.title if isinstance(row, CourseInquiry) else row.request_type.name,
                status=row.status.value,
                student_name=row.student.full_name,
                created_at=row.created_at,
                updated_at=row.updated_at,
            )
            for row in rows
        ]
    return sorted(found, key=lambda r: r.updated_at, reverse=not oldest_first)[:RECENT]


@router.get("/student/dashboard", response_model=StudentDashboard)
def student_dashboard(user: StudentUser, db: DB) -> StudentDashboard:
    return StudentDashboard(
        open_requests=_count(db, user, _is_open),
        waiting_for_you=_count(db, user, _waiting),
        unread_notifications=unread_count(db, user.id),
        recent_requests=_summaries(db, user),
    )


@router.get("/staff/dashboard", response_model=StaffDashboard)
def staff_dashboard(user: CurrentUser, db: DB) -> StaffDashboard:
    if user.role is not UserRole.STAFF:
        raise ForbiddenError("You don't have permission to do this.")

    def mine(model: RequestModel) -> ColumnElement[bool]:
        return and_(_is_open(model), model.assigned_staff_id == user.id)

    def unassigned(model: RequestModel) -> ColumnElement[bool]:
        return and_(_is_open(model), model.assigned_staff_id.is_(None))

    return StaffDashboard(
        assigned_to_you=_count(db, user, mine),
        unassigned=_count(db, user, unassigned),
        waiting_for_student=_count(db, user, _waiting),
        to_do=_summaries(
            db, user, lambda model: and_(_is_open(model), ~_waiting(model)), oldest_first=True
        ),
    )


@router.get("/admin/dashboard", response_model=AdminDashboard)
def admin_dashboard(user: AdminUser, db: DB) -> AdminDashboard:
    def count(model: type[Any], *conditions: ColumnElement[bool]) -> int:
        return db.scalar(select(func.count()).select_from(model).where(*conditions)) or 0

    return AdminDashboard(
        students=count(User, User.role == UserRole.STUDENT),
        staff=count(User, User.role == UserRole.STAFF),
        documents=count(Document),
        active_documents=count(Document, retrievable()),
        documents_to_review=count(
            Document,
            Document.approval_status == ApprovalStatus.PENDING,
            Document.processing_status == ProcessingStatus.PROCESSED,
        ),
        failed_documents=count(Document, Document.processing_status == ProcessingStatus.FAILED),
        inquiries=count(CourseInquiry),
        transcript_requests=count(TranscriptRequest),
        pending_requests=_count(db, user, _is_open),
        unassigned_requests=_count(
            db, user, lambda model: and_(_is_open(model), model.assigned_staff_id.is_(None))
        ),
        recent_requests=_summaries(db, user),
    )


@router.get("/admin/settings", response_model=SettingsView)
def view_settings(_: AdminUser, settings: AppSettings) -> SettingsView:
    """Settings come from the environment and can't be changed here. No secrets are included."""
    return SettingsView(
        embedding_provider=settings.effective_embedding_provider,
        **settings.model_dump(include=set(SettingsView.model_fields) - {"embedding_provider"}),
    )
