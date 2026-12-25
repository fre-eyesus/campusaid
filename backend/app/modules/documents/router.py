"""Document administration: administrators, and staff granted `documents:manage`."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, Query, Response, UploadFile, status
from fastapi.exceptions import RequestValidationError
from pydantic import ValidationError
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import DB, AppSettings, ClientIP, CurrentUser, DocumentManager, Storage
from app.core.errors import AppError, NotFoundError, ServiceUnavailableError
from app.core.files import download
from app.core.pagination import Page, PageParams, page_params, paginate
from app.modules.documents import service
from app.modules.documents.models import (
    ApprovalStatus,
    Document,
    DocumentCategory,
    DocumentChunk,
    ProcessingStatus,
    retrievable,
)
from app.modules.documents.schemas import (
    ActiveUpdate,
    ApprovalUpdate,
    ChunkOut,
    DocumentDetail,
    DocumentFields,
    DocumentOut,
    DocumentUpdate,
    LibraryDocument,
    PassageOut,
)
from app.storage.backends import StorageError

router = APIRouter(prefix="/admin/documents", tags=["documents"])
public_router = APIRouter(prefix="/documents", tags=["documents"])
Pagination = Annotated[PageParams, Depends(page_params)]


def _detail(db: Session, document: Document) -> DocumentDetail:
    count = db.scalar(
        select(func.count())
        .select_from(DocumentChunk)
        .where(DocumentChunk.document_id == document.id)
    )
    return DocumentDetail(
        **DocumentOut.model_validate(document).model_dump(), chunk_count=count or 0
    )


@router.post("", response_model=DocumentOut, status_code=status.HTTP_201_CREATED)
def upload_document(
    actor: DocumentManager,
    db: DB,
    settings: AppSettings,
    storage: Storage,
    ip: ClientIP,
    file: Annotated[UploadFile, File()],
    title: Annotated[str, Form()],
    category: Annotated[DocumentCategory, Form()],
    description: Annotated[str | None, Form()] = None,
    academic_period: Annotated[str | None, Form()] = None,
    supersedes_id: Annotated[uuid.UUID | None, Form()] = None,
) -> Document:
    """Upload a PDF or TXT file. It is processed in the background, then needs approval."""
    try:
        fields = DocumentFields(
            title=title,
            category=category,
            description=description,
            academic_period=academic_period,
        )
    except ValidationError as exc:
        raise RequestValidationError(exc.errors()) from None
    limit = settings.max_upload_mb * 1024 * 1024
    data = file.file.read(limit + 1)
    if len(data) > limit:
        raise AppError(
            f"The file is too large. The limit is {settings.max_upload_mb} MB.",
            code="PAYLOAD_TOO_LARGE",
            status_code=status.HTTP_413_CONTENT_TOO_LARGE,
        )
    return service.upload_document(
        db,
        actor,
        fields,
        filename=file.filename or "",
        data=data,
        supersedes_id=supersedes_id,
        settings=settings,
        storage=storage,
        ip=ip,
    )


@router.get("", response_model=Page[DocumentOut])
def list_documents(
    _: DocumentManager,
    db: DB,
    pagination: Pagination,
    q: Annotated[str | None, Query(max_length=100)] = None,
    category: DocumentCategory | None = None,
    processing_status: ProcessingStatus | None = None,
    approval_status: ApprovalStatus | None = None,
    is_active: bool | None = None,
    current_only: bool = False,
) -> Page[DocumentOut]:
    query = service.list_query(
        q=q,
        category=category,
        processing_status=processing_status,
        approval_status=approval_status,
        is_active=is_active,
        current_only=current_only,
    )
    items, total = paginate(db, query, pagination)
    return Page(
        items=[DocumentOut.model_validate(d) for d in items],
        page=pagination.page,
        page_size=pagination.page_size,
        total=total,
    )


@router.get("/{document_id}", response_model=DocumentDetail)
def get_document(document_id: uuid.UUID, _: DocumentManager, db: DB) -> DocumentDetail:
    return _detail(db, service.get_document(db, document_id))


@router.get("/{document_id}/versions", response_model=list[DocumentOut])
def list_versions(document_id: uuid.UUID, _: DocumentManager, db: DB) -> list[Document]:
    document = service.get_document(db, document_id)
    return list(
        db.scalars(
            select(Document)
            .where(Document.series_id == document.series_id)
            .order_by(Document.version.desc())
        )
    )


@router.get("/{document_id}/chunks", response_model=Page[ChunkOut])
def list_chunks(
    document_id: uuid.UUID, _: DocumentManager, db: DB, pagination: Pagination
) -> Page[ChunkOut]:
    """The extracted passages, so the processing result can be reviewed before approval."""
    service.get_document(db, document_id)
    query = (
        select(DocumentChunk)
        .where(DocumentChunk.document_id == document_id)
        .order_by(DocumentChunk.chunk_index)
    )
    items, total = paginate(db, query, pagination)
    return Page(
        items=[ChunkOut.model_validate(c) for c in items],
        page=pagination.page,
        page_size=pagination.page_size,
        total=total,
    )


@router.get("/{document_id}/file", response_class=Response)
def download_file(document_id: uuid.UUID, _: DocumentManager, db: DB, storage: Storage) -> Response:
    document = service.get_document(db, document_id)
    try:
        data = storage.read(document.storage_key)
    except StorageError as exc:
        raise ServiceUnavailableError("The original file isn't available right now.") from exc
    return download(data, document.original_filename)


@router.patch("/{document_id}", response_model=DocumentOut)
def update_document(
    document_id: uuid.UUID, body: DocumentUpdate, actor: DocumentManager, db: DB, ip: ClientIP
) -> Document:
    return service.update_metadata(db, actor, document_id, body, ip=ip)


@router.patch("/{document_id}/approval", response_model=DocumentOut)
def set_approval(
    document_id: uuid.UUID, body: ApprovalUpdate, actor: DocumentManager, db: DB, ip: ClientIP
) -> Document:
    return service.set_approval(db, actor, document_id, body.approval_status, ip=ip)


@router.patch("/{document_id}/status", response_model=DocumentOut)
def set_status(
    document_id: uuid.UUID, body: ActiveUpdate, actor: DocumentManager, db: DB, ip: ClientIP
) -> Document:
    return service.set_active(db, actor, document_id, body.is_active, ip=ip)


@router.post(
    "/{document_id}/process", response_model=DocumentOut, status_code=status.HTTP_202_ACCEPTED
)
def reprocess_document(
    document_id: uuid.UUID, actor: DocumentManager, db: DB, ip: ClientIP
) -> Document:
    return service.reprocess(db, actor, document_id, ip=ip)


@router.delete("/{document_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_document(
    document_id: uuid.UUID, actor: DocumentManager, db: DB, storage: Storage, ip: ClientIP
) -> Response:
    service.delete_document(db, actor, document_id, storage=storage, ip=ip)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@public_router.get("", response_model=Page[LibraryDocument])
def list_library(
    _: CurrentUser,
    db: DB,
    pagination: Pagination,
    q: Annotated[str | None, Query(max_length=100)] = None,
    category: DocumentCategory | None = None,
) -> Page[LibraryDocument]:
    """Official documents currently in force, for every signed-in user."""
    query = service.list_query(q=q, category=category).where(retrievable())
    items, total = paginate(db, query, pagination)
    return Page(
        items=[LibraryDocument.model_validate(d) for d in items],
        page=pagination.page,
        page_size=pagination.page_size,
        total=total,
    )


@public_router.get("/{document_id}/chunks/{chunk_id}", response_model=PassageOut)
def get_passage(document_id: uuid.UUID, chunk_id: uuid.UUID, _: CurrentUser, db: DB) -> PassageOut:
    """A cited passage. Only documents the assistant may currently use are visible here."""
    row = db.execute(
        select(DocumentChunk, Document)
        .join(Document, Document.id == DocumentChunk.document_id)
        .where(DocumentChunk.id == chunk_id, Document.id == document_id, retrievable())
    ).first()
    if row is None:
        raise NotFoundError("This passage is no longer available.")
    chunk, document = row
    return PassageOut(
        document_id=document.id,
        document_title=document.title,
        academic_period=document.academic_period,
        version=document.version,
        chunk_id=chunk.id,
        page_number=chunk.page_number,
        section_title=chunk.section_title,
        content=chunk.content,
    )
