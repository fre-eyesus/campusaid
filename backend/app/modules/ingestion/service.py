"""The ingestion pipeline and its job queue (PRD FR-016, ARCHITECTURE.md §5.1).

Slow work (parsing, embedding) happens outside any transaction. Its result is written in one
short transaction, so retrieval sees either all of a document's old chunks or all of the new.

Lock order is always document, then job, matching deletion and reprocessing.
"""

import logging
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy import and_, delete, or_, select
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings
from app.modules.audit.service import AuditAction, record
from app.modules.documents.models import (
    Document,
    DocumentChunk,
    IngestionJob,
    JobStatus,
    ProcessingStatus,
)
from app.modules.documents.service import promote_if_ready
from app.modules.ingestion.chunking import Chunk, chunk_blocks
from app.modules.ingestion.cleaning import to_blocks
from app.modules.ingestion.extraction import InvalidDocumentError, extract_pages
from app.modules.notifications.service import notify
from app.modules.users.models import User, UserRole
from app.providers.embeddings import EmbeddingError, build_embedding_provider
from app.storage.backends import StorageBackend, StorageError

logger = logging.getLogger("campusaid.ingestion")

RETRY_BASE_SECONDS = 15


@dataclass(frozen=True)
class Claim:
    job_id: uuid.UUID
    document_id: uuid.UUID
    # Doubles as a fencing token: if the lease expires and another worker takes the job, the
    # attempt number changes and this worker's late result is discarded.
    attempt: int


def claim_next(db: Session, settings: Settings) -> Claim | None:
    now = datetime.now(UTC)
    lease_expired = now - timedelta(seconds=settings.worker_lease_seconds)
    job = db.scalar(
        select(IngestionJob)
        .where(
            or_(
                and_(IngestionJob.status == JobStatus.QUEUED, IngestionJob.run_after <= now),
                and_(
                    IngestionJob.status == JobStatus.RUNNING,
                    IngestionJob.locked_at < lease_expired,
                ),
            )
        )
        .order_by(IngestionJob.run_after, IngestionJob.created_at)
        .limit(1)
        .with_for_update(skip_locked=True)
    )
    if job is None:
        db.rollback()
        return None
    job.status = JobStatus.RUNNING
    job.locked_at = now
    job.attempts += 1
    claim = Claim(job.id, job.document_id, job.attempts)
    db.commit()
    return claim


def _lock_claimed(db: Session, claim: Claim) -> tuple[Document, IngestionJob] | None:
    """Lock the document and job, or return None if this worker no longer owns the job."""
    document = db.scalar(
        select(Document).where(Document.id == claim.document_id).with_for_update(of=Document)
    )
    job = db.scalar(select(IngestionJob).where(IngestionJob.id == claim.job_id).with_for_update())
    if (
        document is None
        or job is None
        or job.status is not JobStatus.RUNNING
        or job.attempts != claim.attempt
    ):
        db.rollback()
        logger.info("Ingestion job was taken over or removed", extra={"job_id": str(claim.job_id)})
        return None
    return document, job


def _store_result(
    db: Session, claim: Claim, chunks: list[Chunk], vectors: list[list[float]], model: str
) -> None:
    locked = _lock_claimed(db, claim)
    if locked is None:
        return
    document, job = locked
    db.execute(delete(DocumentChunk).where(DocumentChunk.document_id == document.id))
    db.add_all(
        DocumentChunk(
            document_id=document.id,
            chunk_index=chunk.index,
            content=chunk.content,
            page_number=chunk.page_number,
            section_title=chunk.section_title,
            token_count=chunk.token_count,
            embedding=vector,
            embedding_model=model,
            details={"page_end": chunk.page_end},
        )
        for chunk, vector in zip(chunks, vectors, strict=True)
    )
    now = datetime.now(UTC)
    document.processing_status = ProcessingStatus.PROCESSED
    document.processing_error = None
    document.processed_at = now
    job.status = JobStatus.DONE
    job.finished_at = now
    job.last_error = None
    promote_if_ready(db, document)
    record(
        db,
        AuditAction.DOCUMENT_PROCESSED,
        actor_id=None,
        entity_type="document",
        entity_id=document.id,
        details={"title": document.title, "version": document.version, "chunks": len(chunks)},
    )
    db.commit()


def _store_failure(
    db: Session, claim: Claim, message: str, *, retryable: bool, settings: Settings
) -> None:
    locked = _lock_claimed(db, claim)
    if locked is None:
        return
    document, job = locked
    now = datetime.now(UTC)
    job.last_error = message
    if retryable and job.attempts < settings.worker_max_attempts:
        job.status = JobStatus.QUEUED
        job.run_after = now + timedelta(seconds=RETRY_BASE_SECONDS * 2 ** (job.attempts - 1))
        document.processing_status = ProcessingStatus.QUEUED
        document.processing_error = f"{message} Trying again shortly."
        db.commit()
        return

    job.status = JobStatus.FAILED
    job.finished_at = now
    document.processing_status = ProcessingStatus.FAILED
    document.processing_error = message
    recipients = set(
        db.scalars(select(User.id).where(User.role == UserRole.ADMIN, User.is_active.is_(True)))
    ) | {document.uploaded_by}
    for user_id in recipients:
        notify(
            db,
            user_id=user_id,
            title="Document processing failed",
            message=f"“{document.title}” (version {document.version}): {message}",
            type="document.processing_failed",
            related_entity_type="document",
            related_entity_id=document.id,
        )
    record(
        db,
        AuditAction.DOCUMENT_PROCESSING_FAILED,
        actor_id=None,
        entity_type="document",
        entity_id=document.id,
        details={"title": document.title, "version": document.version, "error": message},
    )
    db.commit()


def run_claim(
    sessions: sessionmaker[Session], claim: Claim, *, settings: Settings, storage: StorageBackend
) -> None:
    log = {"document_id": str(claim.document_id), "attempt": claim.attempt}

    def fail(message: str, *, retryable: bool) -> None:
        logger.warning("Document processing failed", extra={**log, "error": message})
        with sessions() as db:
            _store_failure(db, claim, message, retryable=retryable, settings=settings)

    if claim.attempt > settings.worker_max_attempts:
        # Every earlier attempt died without reporting back, e.g. the worker was killed.
        fail("Processing was interrupted repeatedly.", retryable=False)
        return

    with sessions() as db:
        locked = _lock_claimed(db, claim)
        if locked is None:
            return
        document = locked[0]
        document.processing_status = ProcessingStatus.PROCESSING
        storage_key, mime = document.storage_key, document.mime_type
        db.commit()

    try:
        pages = extract_pages(storage.read(storage_key), mime, settings)
        chunks = chunk_blocks(
            to_blocks(pages),
            size=settings.chunk_size_tokens,
            overlap=settings.chunk_overlap_tokens,
        )
        if not chunks:
            raise InvalidDocumentError("No readable text was found.")
        provider = build_embedding_provider(settings)
        vectors = provider.embed([chunk.content for chunk in chunks])
        with sessions() as db:
            _store_result(db, claim, chunks, vectors, provider.model)
        logger.info("Document processed", extra={**log, "chunks": len(chunks)})
    except InvalidDocumentError as exc:
        fail(str(exc), retryable=False)
    except EmbeddingError as exc:
        fail(str(exc), retryable=exc.retryable)
    except StorageError:
        logger.exception("Stored file could not be read", extra=log)
        fail("The stored file couldn't be read.", retryable=True)
    except Exception:
        logger.exception("Unexpected ingestion error", extra=log)
        fail("An unexpected error occurred during processing.", retryable=True)


def process_next(
    sessions: sessionmaker[Session], *, settings: Settings, storage: StorageBackend
) -> bool:
    """Process one job if any is due. Returns whether there was one."""
    with sessions() as db:
        claim = claim_next(db, settings)
    if claim is None:
        return False
    run_claim(sessions, claim, settings=settings, storage=storage)
    return True
