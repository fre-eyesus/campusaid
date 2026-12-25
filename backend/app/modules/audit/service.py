"""Audit logging. Entries are added to the caller's transaction so they commit
atomically with the action they describe."""

import ipaddress
import uuid
from enum import StrEnum
from typing import Any

from sqlalchemy.orm import Session

from app.core.logging import redact
from app.modules.audit.models import AuditLog


class AuditAction(StrEnum):
    LOGIN_SUCCEEDED = "auth.login_succeeded"
    LOGIN_FAILED = "auth.login_failed"
    LOGOUT = "auth.logout"
    REGISTERED = "auth.registered"
    PASSWORD_RESET_REQUESTED = "auth.password_reset_requested"  # noqa: S105
    PASSWORD_RESET_COMPLETED = "auth.password_reset_completed"  # noqa: S105
    PASSWORD_CHANGED = "auth.password_changed"  # noqa: S105
    REFRESH_TOKEN_REUSE = "auth.refresh_token_reuse_detected"  # noqa: S105
    PROFILE_UPDATED = "user.profile_updated"
    USER_CREATED = "user.created"
    USER_UPDATED = "user.updated"
    USER_ROLE_CHANGED = "user.role_changed"
    USER_ACTIVATED = "user.activated"
    USER_DEACTIVATED = "user.deactivated"
    DEPARTMENT_CREATED = "department.created"
    DEPARTMENT_UPDATED = "department.updated"
    DEPARTMENT_DELETED = "department.deleted"
    REQUEST_TYPE_CREATED = "transcript_request_type.created"
    REQUEST_TYPE_UPDATED = "transcript_request_type.updated"
    REQUEST_STATUS_CHANGED = "request.status_changed"
    REQUEST_ASSIGNED = "request.assigned"
    REQUEST_SUBMITTED = "request.submitted"
    REQUEST_UPDATED = "request.updated"
    REQUEST_RESPONDED = "request.responded"
    DOCUMENT_UPLOADED = "document.uploaded"
    DOCUMENT_UPDATED = "document.updated"
    DOCUMENT_APPROVED = "document.approved"
    DOCUMENT_REJECTED = "document.rejected"
    DOCUMENT_ACTIVATED = "document.activated"
    DOCUMENT_DEACTIVATED = "document.deactivated"
    DOCUMENT_REPROCESS_REQUESTED = "document.reprocess_requested"
    DOCUMENT_PROCESSED = "document.processed"
    DOCUMENT_PROCESSING_FAILED = "document.processing_failed"
    DOCUMENT_DELETED = "document.deleted"


def _valid_ip(value: str | None) -> str | None:
    """Only real IP addresses are stored (the column is INET); anything else becomes NULL."""
    if not value:
        return None
    try:
        return str(ipaddress.ip_address(value))
    except ValueError:
        return None


def record(
    db: Session,
    action: AuditAction,
    *,
    actor_id: uuid.UUID | None,
    entity_type: str | None = None,
    entity_id: uuid.UUID | str | None = None,
    details: dict[str, Any] | None = None,
    ip_address: str | None = None,
) -> AuditLog:
    entry = AuditLog(
        user_id=actor_id,
        action=action.value,
        entity_type=entity_type,
        entity_id=str(entity_id) if entity_id is not None else None,
        details=redact(details or {}),
        ip_address=_valid_ip(ip_address),
    )
    db.add(entry)
    return entry
