"""Request inputs and outputs.

Students and staff get different output models. Internal notes and assignment details aren't
fields of the student models at all, so they can't be sent by mistake.
"""

import re
import uuid
from datetime import datetime
from typing import Annotated

from pydantic import AfterValidator, BaseModel, ConfigDict, Field

from app.modules.requests.models import InquiryCategory, InquiryStatus, TranscriptStatus
from app.modules.users.models import UserRole
from app.modules.users.schemas import StrictInput


def _clean_text(value: str) -> str:
    value = re.sub(r"\r\n?", "\n", value)
    return re.sub(r"[\x00-\x08\x0b-\x1f\x7f]", "", value).strip()


def _required_text(value: str) -> str:
    value = _clean_text(value)
    if not value:
        raise ValueError("This field can't be empty.")
    return value


def _line(value: str) -> str:
    value = " ".join(_clean_text(value).split())
    if len(value) < 3:
        raise ValueError("Use at least 3 characters.")
    return value


def _optional_text(value: str | None) -> str | None:
    return (_clean_text(value) if value else None) or None


LongText = Annotated[str, Field(max_length=5000), AfterValidator(_required_text)]
OptionalText = Annotated[str | None, Field(max_length=5000), AfterValidator(_optional_text)]
Title = Annotated[str, Field(max_length=160), AfterValidator(_line)]
Program = Annotated[str, Field(max_length=120), AfterValidator(_line)]
YearOfStudy = Annotated[int, Field(ge=1, le=8)]


# ---- Inputs ----


class InquiryCreate(BaseModel):
    title: Title
    category: InquiryCategory
    description: LongText


class InquiryUpdate(StrictInput):
    title: Title | None = None
    category: InquiryCategory | None = None
    description: LongText | None = None


class TranscriptCreate(StrictInput):
    request_type_id: uuid.UUID
    department_id: uuid.UUID
    program: Program
    year_of_study: YearOfStudy
    purpose: LongText
    additional_information: OptionalText = None


class TranscriptUpdate(StrictInput):
    request_type_id: uuid.UUID | None = None
    program: Program | None = None
    year_of_study: YearOfStudy | None = None
    purpose: LongText | None = None
    additional_information: OptionalText = None


class ResponseCreate(StrictInput):
    message: LongText
    # Staff only: a note students never see.
    is_internal: bool = False
    # Staff only: official documents that support the reply.
    document_ids: Annotated[list[uuid.UUID], Field(max_length=5, default_factory=list)]


class InquiryStatusChange(StrictInput):
    status: InquiryStatus
    # Shown to the student. Required when rejecting or asking for information.
    note: OptionalText = None


class TranscriptStatusChange(StrictInput):
    status: TranscriptStatus
    note: OptionalText = None
    completion_notes: OptionalText = None


class Assignment(StrictInput):
    staff_id: uuid.UUID | None


# ---- Outputs ----


class PersonRef(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    full_name: str
    role: UserRole


class StudentRef(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    full_name: str
    student_id: str | None
    email: str


class LinkedDocument(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    document_id: uuid.UUID | None
    title: str


class LinkedType(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str


class ResponseOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    author: PersonRef
    message: str
    documents: list[LinkedDocument]
    created_at: datetime


class StaffResponseOut(ResponseOut):
    is_internal: bool


class HistoryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    previous_status: str | None
    new_status: str
    note: str | None
    actor: PersonRef
    created_at: datetime


class InquiryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    title: str
    category: InquiryCategory
    description: str
    status: InquiryStatus
    attachment_filename: str | None
    attachment_size_bytes: int | None
    created_at: datetime
    updated_at: datetime


class TranscriptOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    request_type: LinkedType
    full_name: str
    student_number: str
    department_name: str
    program: str
    year_of_study: int
    purpose: str
    additional_information: str | None
    completion_notes: str | None
    status: TranscriptStatus
    created_at: datetime
    updated_at: datetime


class _StaffFields(BaseModel):
    student: StudentRef
    assigned_staff: PersonRef | None


class StaffInquiryOut(InquiryOut, _StaffFields):
    pass


class StaffTranscriptOut(TranscriptOut, _StaffFields):
    pass


class _StudentDetail(BaseModel):
    responses: list[ResponseOut]
    history: list[HistoryOut]


class _StaffDetail(BaseModel):
    responses: list[StaffResponseOut]
    history: list[HistoryOut]
    # Statuses this request may move to next.
    allowed_statuses: list[str]


class InquiryDetail(InquiryOut, _StudentDetail):
    pass


class StaffInquiryDetail(StaffInquiryOut, _StaffDetail):
    pass


class TranscriptDetail(TranscriptOut, _StudentDetail):
    pass


class StaffTranscriptDetail(StaffTranscriptOut, _StaffDetail):
    pass
