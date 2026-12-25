"""Import every model module here so Alembic autogenerate sees the full metadata."""

from app.db.base import Base
from app.modules.audit.models import AuditLog
from app.modules.auth.models import PasswordResetToken, RefreshToken
from app.modules.conversations.models import Conversation, Message, MessageCitation
from app.modules.documents.models import Document, DocumentChunk, IngestionJob
from app.modules.notifications.models import Notification
from app.modules.requests.models import (
    CourseInquiry,
    RequestResponse,
    RequestStatusHistory,
    ResponseDocument,
    TranscriptRequest,
    TranscriptRequestType,
)
from app.modules.users.models import Department, User

__all__ = [
    "AuditLog",
    "Base",
    "Conversation",
    "CourseInquiry",
    "Department",
    "Document",
    "DocumentChunk",
    "IngestionJob",
    "Message",
    "MessageCitation",
    "Notification",
    "PasswordResetToken",
    "RefreshToken",
    "RequestResponse",
    "RequestStatusHistory",
    "ResponseDocument",
    "TranscriptRequest",
    "TranscriptRequestType",
    "User",
]
