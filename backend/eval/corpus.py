"""A disposable database holding the sample documents, built with the app's own pipeline."""

import hashlib
import uuid
from datetime import UTC, datetime
from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, make_url, text
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings
from app.db.models import Base
from app.modules.documents.models import (
    ApprovalStatus,
    Document,
    DocumentCategory,
    DocumentChunk,
    ProcessingStatus,
)
from app.modules.ingestion.chunking import chunk_blocks
from app.modules.ingestion.cleaning import to_blocks
from app.modules.ingestion.extraction import detect_type, extract_pages
from app.modules.users.models import User, UserRole
from app.providers.embeddings import EmbeddingProvider
from eval.dataset import document_paths

SUFFIX = "_eval"
# The 2025 guide was replaced by the 2026 one, so it must never be used in an answer.
SUPERSEDED = {"course_registration_guide_2025.txt"}


def open_database(settings: Settings) -> sessionmaker[Session]:
    """Create `<database>_eval` next to the configured database. The real one isn't touched."""
    url = make_url(settings.database_url)
    name = f"{url.database}{SUFFIX}"
    server = create_engine(url, isolation_level="AUTOCOMMIT")
    with server.connect() as conn:
        exists = conn.scalar(text("SELECT 1 FROM pg_database WHERE datname = :n"), {"n": name})
        if not exists:
            conn.execute(text(f'CREATE DATABASE "{name}"'))
    server.dispose()

    target = url.set(database=name)
    config = Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))
    config.attributes["database_url"] = target.render_as_string(hide_password=False)
    config.attributes["configure_logger"] = False
    command.upgrade(config, "head")
    return sessionmaker(create_engine(target), autoflush=False, expire_on_commit=False)


def load(
    sessions: sessionmaker[Session],
    settings: Settings,
    provider: EmbeddingProvider,
    cache: dict[str, list[float]] | None = None,
) -> int:
    """Replace the contents of the evaluation database. Returns the number of passages."""
    cache = {} if cache is None else cache
    total = 0
    with sessions() as db:
        name = db.scalar(text("SELECT current_database()"))
        if not str(name).endswith(SUFFIX):  # everything below is destructive
            raise RuntimeError(f"Refusing to clear {name}: not an evaluation database.")
        tables = ", ".join(t.name for t in Base.metadata.sorted_tables)
        db.execute(text(f"TRUNCATE {tables} CASCADE"))
        user = User(
            full_name="Evaluation",
            email="evaluation@example.edu",
            password_hash="!",  # noqa: S106 - not a valid hash, so nobody can sign in
            role=UserRole.ADMIN,
        )
        db.add(user)
        db.flush()
        for filename, path in sorted(document_paths().items()):
            data = path.read_bytes()
            mime = detect_type(filename, data)
            chunks = chunk_blocks(
                to_blocks(extract_pages(data, mime, settings)),
                size=settings.chunk_size_tokens,
                overlap=settings.chunk_overlap_tokens,
            )
            missing = [c.content for c in chunks if c.content not in cache]
            if missing:
                cache.update(zip(missing, provider.embed(missing), strict=True))
            document = Document(
                title=path.stem.replace("_", " ").title(),
                category=DocumentCategory.OTHER,
                original_filename=filename,
                storage_key=f"eval/{uuid.uuid4()}",
                mime_type=mime,
                size_bytes=len(data),
                content_sha256=hashlib.sha256(data).hexdigest(),
                approval_status=ApprovalStatus.APPROVED,
                processing_status=ProcessingStatus.PROCESSED,
                processed_at=datetime.now(UTC),
                is_current_version=filename not in SUPERSEDED,
                uploaded_by=user.id,
            )
            db.add(document)
            db.flush()
            db.add_all(
                DocumentChunk(
                    document_id=document.id,
                    chunk_index=c.index,
                    content=c.content,
                    page_number=c.page_number,
                    section_title=c.section_title,
                    token_count=c.token_count,
                    embedding=cache[c.content],
                    embedding_model=provider.model,
                    details={"page_end": c.page_end},
                )
                for c in chunks
            )
            total += len(chunks)
        db.commit()
    return total
