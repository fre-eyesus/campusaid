import uuid
from datetime import datetime
from typing import Annotated, Any

from pydantic import AfterValidator, BaseModel, ConfigDict, Field

from app.modules.documents.models import ApprovalStatus, DocumentCategory, ProcessingStatus
from app.modules.users.schemas import StrictInput


def _clean_title(value: str) -> str:
    value = " ".join(value.split())
    if len(value) < 3:
        raise ValueError("Use at least 3 characters.")
    return value


def _blank_to_none(value: str | None) -> str | None:
    return (value or "").strip() or None


Title = Annotated[str, Field(max_length=200), AfterValidator(_clean_title)]
Description = Annotated[str | None, Field(max_length=2000), AfterValidator(_blank_to_none)]
AcademicPeriod = Annotated[str | None, Field(max_length=60), AfterValidator(_blank_to_none)]


class DocumentFields(BaseModel):
    title: Title
    category: DocumentCategory
    description: Description = None
    academic_period: AcademicPeriod = None


class DocumentUpdate(StrictInput):
    title: Title | None = None
    category: DocumentCategory | None = None
    description: Description = None
    academic_period: AcademicPeriod = None


class ApprovalUpdate(StrictInput):
    approval_status: ApprovalStatus


class ActiveUpdate(StrictInput):
    is_active: bool


class UploaderRef(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    full_name: str


class DocumentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    title: str
    description: str | None
    category: DocumentCategory
    academic_period: str | None
    original_filename: str
    mime_type: str
    size_bytes: int
    page_count: int | None
    version: int
    supersedes_id: uuid.UUID | None
    is_current_version: bool
    approval_status: ApprovalStatus
    processing_status: ProcessingStatus
    processing_error: str | None
    processed_at: datetime | None
    is_active: bool
    uploader: UploaderRef
    created_at: datetime
    updated_at: datetime


class DocumentDetail(DocumentOut):
    chunk_count: int


class ChunkOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    chunk_index: int
    content: str
    page_number: int | None
    section_title: str | None
    token_count: int
    embedding_model: str
    details: dict[str, Any]


class LibraryDocument(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    title: str
    description: str | None
    category: DocumentCategory
    academic_period: str | None
    version: int


class PassageOut(BaseModel):
    document_id: uuid.UUID
    document_title: str
    academic_period: str | None
    version: int
    chunk_id: uuid.UUID
    page_number: int | None
    section_title: str | None
    content: str
