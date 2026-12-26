"""Service request models: course-registration inquiries and transcript requests,
plus the shared response and status-history tables (PRD §8.8-8.11)."""

import uuid
from datetime import datetime
from enum import StrEnum

from sqlalchemy import (
    DateTime,
    ForeignKey,
    Index,
    Integer,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import CITEXT
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin
from app.db.types import str_enum
from app.modules.users.models import User


class RequestKind(StrEnum):
    INQUIRY = "inquiry"
    TRANSCRIPT = "transcript"


class InquiryCategory(StrEnum):
    COURSE_ELIGIBILITY = "course_eligibility"
    CREDIT_HOUR_LIMITATIONS = "credit_hour_limitations"
    PREREQUISITE_REQUIREMENTS = "prerequisite_requirements"
    COURSE_WITHDRAWAL = "course_withdrawal"
    COURSE_REPETITION = "course_repetition"
    ACADEMIC_REGULATIONS = "academic_regulations"
    OTHER = "other"


class InquiryStatus(StrEnum):
    SUBMITTED = "submitted"
    UNDER_REVIEW = "under_review"
    WAITING_FOR_STUDENT = "waiting_for_student"
    RESOLVED = "resolved"
    REJECTED = "rejected"


class TranscriptStatus(StrEnum):
    SUBMITTED = "submitted"
    UNDER_REVIEW = "under_review"
    WAITING_FOR_STUDENT = "waiting_for_student"
    APPROVED = "approved"
    REJECTED = "rejected"
    READY_FOR_COLLECTION = "ready_for_collection"
    COMPLETED = "completed"


class CourseInquiry(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "course_inquiries"
    __table_args__ = (
        UniqueConstraint("student_id", "idempotency_key", name="uq_course_inquiries_idempotency"),
        Index("ix_course_inquiries_status_created", "status", "created_at"),
    )

    student_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), index=True)
    # Routing scope for staff visibility (ARCHITECTURE.md §4.2).
    department_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("departments.id"), index=True
    )
    assigned_staff_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"), index=True)
    title: Mapped[str] = mapped_column(String(160))
    category: Mapped[InquiryCategory] = mapped_column(str_enum(InquiryCategory, "inquiry_category"))
    description: Mapped[str] = mapped_column(Text)
    status: Mapped[InquiryStatus] = mapped_column(
        str_enum(InquiryStatus, "inquiry_status"), default=InquiryStatus.SUBMITTED
    )
    attachment_storage_key: Mapped[str | None] = mapped_column(String(255))
    attachment_filename: Mapped[str | None] = mapped_column(String(255))
    attachment_size_bytes: Mapped[int | None] = mapped_column(Integer)
    idempotency_key: Mapped[str | None] = mapped_column(String(64))

    student: Mapped[User] = relationship(foreign_keys=[student_id], lazy="joined")
    assigned_staff: Mapped[User | None] = relationship(foreign_keys=[assigned_staff_id])


class TranscriptRequestType(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Administrator-configurable transcript request categories (PRD FR-023)."""

    __tablename__ = "transcript_request_types"

    name: Mapped[str] = mapped_column(CITEXT, unique=True)
    description: Mapped[str | None] = mapped_column(Text)
    is_active: Mapped[bool] = mapped_column(default=True, server_default=text("true"))


class TranscriptRequest(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "transcript_requests"
    __table_args__ = (
        UniqueConstraint(
            "student_id", "idempotency_key", name="uq_transcript_requests_idempotency"
        ),
        Index("ix_transcript_requests_status_created", "status", "created_at"),
    )

    student_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), index=True)
    department_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("departments.id"), index=True
    )
    assigned_staff_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"), index=True)
    request_type_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("transcript_request_types.id", ondelete="RESTRICT")
    )
    # Snapshot of what the student submitted (PRD FR-023), kept even if the profile changes.
    full_name: Mapped[str] = mapped_column(String(120))
    student_number: Mapped[str] = mapped_column(String(32))
    department_name: Mapped[str] = mapped_column(String(120))
    program: Mapped[str] = mapped_column(String(120))
    year_of_study: Mapped[int] = mapped_column(SmallInteger)
    purpose: Mapped[str] = mapped_column(Text)
    additional_information: Mapped[str | None] = mapped_column(Text)
    status: Mapped[TranscriptStatus] = mapped_column(
        str_enum(TranscriptStatus, "transcript_status"), default=TranscriptStatus.SUBMITTED
    )
    completion_notes: Mapped[str | None] = mapped_column(Text)
    idempotency_key: Mapped[str | None] = mapped_column(String(64))

    student: Mapped[User] = relationship(foreign_keys=[student_id], lazy="joined")
    assigned_staff: Mapped[User | None] = relationship(foreign_keys=[assigned_staff_id])
    request_type: Mapped[TranscriptRequestType] = relationship(lazy="joined")


class RequestResponse(UUIDPrimaryKeyMixin, Base):
    """A message on a request. `is_internal` notes are staff-only and never sent to students."""

    __tablename__ = "request_responses"
    __table_args__ = (Index("ix_request_responses_request", "request_type", "request_id"),)

    request_type: Mapped[RequestKind] = mapped_column(str_enum(RequestKind, "request_kind"))
    request_id: Mapped[uuid.UUID] = mapped_column()
    # PRD names this staff_id; students can also reply in Phase 6, so it is the author.
    author_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    message: Mapped[str] = mapped_column(Text)
    is_internal: Mapped[bool] = mapped_column(default=False, server_default=text("false"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    author: Mapped[User] = relationship(lazy="joined")
    documents: Mapped[list["ResponseDocument"]] = relationship(order_by="ResponseDocument.title")


class ResponseDocument(UUIDPrimaryKeyMixin, Base):
    """A regulation linked to a staff reply (PRD §2.1 C). The title is a copy, so the reply
    still makes sense if the document is later deleted."""

    __tablename__ = "request_response_documents"

    response_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("request_responses.id", ondelete="CASCADE"), index=True
    )
    document_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("documents.id", ondelete="SET NULL"), index=True
    )
    title: Mapped[str] = mapped_column(String(200))


class RequestStatusHistory(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "request_status_history"
    __table_args__ = (
        Index("ix_request_status_history_request", "request_type", "request_id", "created_at"),
    )

    request_type: Mapped[RequestKind] = mapped_column(
        str_enum(RequestKind, "status_history_request_kind")
    )
    request_id: Mapped[uuid.UUID] = mapped_column()
    previous_status: Mapped[str | None] = mapped_column(String(32))
    new_status: Mapped[str] = mapped_column(String(32))
    changed_by: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    note: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    actor: Mapped[User] = relationship(lazy="joined")
