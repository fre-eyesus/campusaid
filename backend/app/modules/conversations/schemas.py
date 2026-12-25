import re
import unicodedata
import uuid
from datetime import datetime
from typing import Annotated, Any

from pydantic import AfterValidator, BaseModel, ConfigDict, Field

from app.modules.conversations.models import MessageRole
from app.modules.users.schemas import StrictInput


def _clean_question(value: str) -> str:
    value = unicodedata.normalize("NFC", value)
    # Control characters become spaces (PostgreSQL can't store NUL), then runs collapse.
    value = " ".join(re.sub(r"[\x00-\x1f\x7f]", " ", value).split())
    if not any(ch.isalnum() for ch in value):
        raise ValueError("Enter a question.")
    return value


class AskRequest(StrictInput):
    # The configurable limit is applied by the service; this only bounds the work done here.
    content: Annotated[str, Field(max_length=20_000), AfterValidator(_clean_question)]


class ConversationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    title: str
    created_at: datetime
    updated_at: datetime


class CitationOut(BaseModel):
    label: str
    document_id: uuid.UUID | None
    chunk_id: uuid.UUID | None
    document_title: str
    page_number: int | None
    section_title: str | None
    excerpt: str
    # False once the document was replaced, deactivated, or deleted after this answer.
    is_current: bool


class MessageOut(BaseModel):
    id: uuid.UUID
    role: MessageRole
    content: str
    is_refusal: bool
    conflict: bool
    citations: list[CitationOut]
    created_at: datetime
    # How the answer was produced. Always null except for administrators.
    retrieval_meta: dict[str, Any] | None = None


class ConversationDetail(ConversationOut):
    messages: list[MessageOut]


class AskResponse(BaseModel):
    conversation: ConversationOut
    question: MessageOut
    answer: MessageOut
