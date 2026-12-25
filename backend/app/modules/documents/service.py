"""Document administration: upload, metadata, approval, versions, reprocessing, deletion."""

import hashlib
import logging
import re
import uuid
from datetime import UTC, datetime
from pathlib import PurePosixPath
from typing import Any

from sqlalchemy import Select, func, or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.errors import AppError, ConflictError, NotFoundError, ServiceUnavailableError
from app.modules.audit.service import AuditAction, record
from app.modules.documents.models import (
    ApprovalStatus,
    Document,
    DocumentCategory,
    IngestionJob,
    JobStatus,
    ProcessingStatus,
)
from app.modules.documents.schemas import DocumentFields, DocumentUpdate
from app.modules.ingestion.extraction import (
    PDF_MIME,
    InvalidDocumentError,
    detect_type,
    extract_pages,
)
from app.modules.users.models import User
from app.storage.backends import StorageBackend, StorageError

logger = logging.getLogger("campusaid.documents")

DUPLICATE = "This exact file has already been uploaded."


def _audit(
    db: Session,
    action: AuditAction,
    document: Document,
    actor: User,
    ip: str,
    **details: Any,
) -> None:
    record(
        db,
        action,
        actor_id=actor.id,
        entity_type="document",
        entity_id=document.id,
        details={"title": document.title, "version": document.version, **details},
        ip_address=ip,
    )


def get_document(db: Session, document_id: uuid.UUID, *, lock: bool = False) -> Document:
    query = select(Document).where(Document.id == document_id)
    if lock:
        query = query.with_for_update(of=Document).execution_options(populate_existing=True)
    document = db.scalar(query)
    if document is None:
        raise NotFoundError("Document not found.")
    return document


def list_query(
    *,
    q: str | None,
    category: DocumentCategory | None,
    processing_status: ProcessingStatus | None,
    approval_status: ApprovalStatus | None,
    is_active: bool | None,
    current_only: bool,
) -> Select[Document]:
    query = select(Document).order_by(Document.created_at.desc(), Document.id)
    if q and q.strip():
        term = q.strip()
        query = query.where(
            or_(
                Document.title.icontains(term, autoescape=True),
                Document.description.icontains(term, autoescape=True),
                Document.original_filename.icontains(term, autoescape=True),
            )
        )
    if category is not None:
        query = query.where(Document.category == category)
    if processing_status is not None:
        query = query.where(Document.processing_status == processing_status)
    if approval_status is not None:
        query = query.where(Document.approval_status == approval_status)
    if is_active is not None:
        query = query.where(Document.is_active == is_active)
    if current_only:
        query = query.where(Document.is_current_version.is_(True))
    return query


def _safe_filename(name: str) -> str:
    base = PurePosixPath(name.replace("\\", "/")).name
    base = re.sub(r"[\x00-\x1f\x7f]", "", base).strip()
    if len(base) > 255:
        suffix = PurePosixPath(base).suffix[:10]
        base = base[: 255 - len(suffix)] + suffix
    return base


def enqueue(db: Session, document: Document) -> None:
    document.processing_status = ProcessingStatus.QUEUED
    document.processing_error = None
    db.add(IngestionJob(document_id=document.id, run_after=datetime.now(UTC)))


def upload_document(
    db: Session,
    actor: User,
    fields: DocumentFields,
    *,
    filename: str,
    data: bytes,
    supersedes_id: uuid.UUID | None,
    settings: Settings,
    storage: StorageBackend,
    ip: str,
) -> Document:
    filename = _safe_filename(filename)
    digest = hashlib.sha256(data).hexdigest()
    try:
        mime = detect_type(filename, data)
        # Checked before the comparatively slow parse.
        if db.scalar(select(Document.id).where(Document.content_sha256 == digest)):
            raise ConflictError(DUPLICATE, code="DUPLICATE_DOCUMENT")
        # Reads the whole file, so damaged or empty documents are refused right away.
        pages = extract_pages(data, mime, settings)
    except InvalidDocumentError as exc:
        raise AppError(str(exc), code="INVALID_DOCUMENT", status_code=422) from None

    document = Document(
        id=uuid.uuid4(),
        **fields.model_dump(),
        original_filename=filename,
        mime_type=mime,
        size_bytes=len(data),
        content_sha256=digest,
        page_count=len(pages) if mime == PDF_MIME else None,
        uploaded_by=actor.id,
    )
    document.storage_key = f"documents/{document.id}{PurePosixPath(filename).suffix.lower()}"
    if supersedes_id is not None:
        previous = get_document(db, supersedes_id)
        latest = db.scalar(
            select(func.max(Document.version)).where(Document.series_id == previous.series_id)
        )
        document.series_id = previous.series_id
        document.version = (latest or 0) + 1
        document.supersedes_id = previous.id
        # The old version stays in use until this one is processed and approved.
        document.is_current_version = False

    try:
        storage.save(document.storage_key, data)
    except StorageError as exc:
        logger.exception("Could not store an uploaded document")
        raise ServiceUnavailableError("The file couldn't be saved. Please try again.") from exc
    try:
        db.add(document)
        db.flush()
        enqueue(db, document)
        _audit(db, AuditAction.DOCUMENT_UPLOADED, document, actor, ip, filename=filename)
        db.commit()
    except Exception as exc:
        db.rollback()
        delete_file(storage, document.storage_key)
        if isinstance(exc, IntegrityError):
            # A concurrent upload of the same file, or of another version of this document.
            raise ConflictError(
                "This document was just uploaded by someone else. Reload the list and try again."
            ) from None
        raise
    db.refresh(document)
    return document


def delete_file(storage: StorageBackend, key: str) -> None:
    """Best effort: a leftover file is harmless, so it must not fail the request."""
    try:
        storage.delete(key)
    except StorageError:
        logger.warning("Could not delete a stored file", extra={"storage_key": key})


def update_metadata(
    db: Session, actor: User, document_id: uuid.UUID, data: DocumentUpdate, *, ip: str
) -> Document:
    document = get_document(db, document_id, lock=True)
    changes = data.model_dump(exclude_unset=True)
    for required in ("title", "category"):
        if required in changes and changes[required] is None:
            del changes[required]
    for field, value in changes.items():
        setattr(document, field, value)
    if changes:
        _audit(db, AuditAction.DOCUMENT_UPDATED, document, actor, ip, fields=sorted(changes))
    db.commit()
    db.refresh(document)
    return document


def promote_if_ready(db: Session, document: Document) -> None:
    """Make an approved, processed new version current, retiring the old one.

    Runs in the caller's transaction, so retrieval switches versions in a single step. An
    older version never replaces a newer one, whatever order they are approved in.
    """
    if (
        document.is_current_version
        or document.approval_status is not ApprovalStatus.APPROVED
        or document.processing_status is not ProcessingStatus.PROCESSED
    ):
        return
    db.flush()
    versions = db.scalars(
        select(Document)
        .where(Document.series_id == document.series_id)
        .order_by(Document.version)
        .with_for_update(of=Document)
    ).all()
    newer_was_released = any(
        other.version > document.version and other.is_current_version for other in versions
    )
    if newer_was_released:
        return
    db.execute(
        update(Document)
        .where(Document.series_id == document.series_id, Document.is_current_version.is_(True))
        .values(is_current_version=False)
    )
    document.is_current_version = True
    db.flush()


def set_approval(
    db: Session, actor: User, document_id: uuid.UUID, status: ApprovalStatus, *, ip: str
) -> Document:
    document = get_document(db, document_id, lock=True)
    if document.approval_status is status:
        return document
    if (
        status is ApprovalStatus.APPROVED
        and document.processing_status is not ProcessingStatus.PROCESSED
    ):
        raise ConflictError(
            "Only a successfully processed document can be approved.", code="NOT_PROCESSED"
        )
    document.approval_status = status
    promote_if_ready(db, document)
    _audit(
        db,
        AuditAction.DOCUMENT_APPROVED
        if status is ApprovalStatus.APPROVED
        else AuditAction.DOCUMENT_REJECTED,
        document,
        actor,
        ip,
    )
    db.commit()
    db.refresh(document)
    return document


def set_active(
    db: Session, actor: User, document_id: uuid.UUID, is_active: bool, *, ip: str
) -> Document:
    document = get_document(db, document_id, lock=True)
    if document.is_active != is_active:
        document.is_active = is_active
        action = AuditAction.DOCUMENT_ACTIVATED if is_active else AuditAction.DOCUMENT_DEACTIVATED
        _audit(db, action, document, actor, ip)
        db.commit()
        db.refresh(document)
    return document


def reprocess(db: Session, actor: User, document_id: uuid.UUID, *, ip: str) -> Document:
    document = get_document(db, document_id, lock=True)
    active_job = db.scalar(
        select(IngestionJob.id).where(
            IngestionJob.document_id == document.id,
            IngestionJob.status.in_([JobStatus.QUEUED, JobStatus.RUNNING]),
        )
    )
    if active_job:
        raise ConflictError("This document is already being processed.", code="ALREADY_PROCESSING")
    enqueue(db, document)
    _audit(db, AuditAction.DOCUMENT_REPROCESS_REQUESTED, document, actor, ip)
    db.commit()
    db.refresh(document)
    return document


def delete_document(
    db: Session, actor: User, document_id: uuid.UUID, *, storage: StorageBackend, ip: str
) -> None:
    document = get_document(db, document_id, lock=True)
    key = document.storage_key
    _audit(db, AuditAction.DOCUMENT_DELETED, document, actor, ip)
    db.delete(document)  # chunks and jobs go with it (ON DELETE CASCADE)
    db.commit()
    delete_file(storage, key)
