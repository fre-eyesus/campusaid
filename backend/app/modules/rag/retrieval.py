"""Semantic search over approved documents (PRD §5.5)."""

import uuid
from dataclasses import dataclass

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.modules.documents.models import Document, DocumentChunk, retrievable


@dataclass(frozen=True)
class Passage:
    label: str  # S1, S2, ... in order of relevance
    score: float  # cosine similarity
    chunk_id: uuid.UUID
    document_id: uuid.UUID
    document_title: str
    academic_period: str | None
    page_number: int | None
    section_title: str | None
    content: str


def search(db: Session, vector: list[float], *, embedding_model: str, limit: int) -> list[Passage]:
    # The vector index applies filters after searching, so without this it could return too
    # few results when many of the nearest chunks belong to inactive or replaced documents.
    db.execute(text("SET LOCAL hnsw.iterative_scan = strict_order"))
    distance = DocumentChunk.embedding.cosine_distance(vector)
    rows = db.execute(
        select(
            distance.label("distance"),
            DocumentChunk.id,
            DocumentChunk.content,
            DocumentChunk.page_number,
            DocumentChunk.section_title,
            Document.id.label("document_id"),
            Document.title,
            Document.academic_period,
        )
        .join(Document, Document.id == DocumentChunk.document_id)
        .where(retrievable(), DocumentChunk.embedding_model == embedding_model)
        .order_by(distance)
        .limit(limit)
    ).all()
    return [
        Passage(
            label=f"S{rank}",
            score=round(1 - float(row.distance), 4),
            chunk_id=row.id,
            document_id=row.document_id,
            document_title=row.title,
            academic_period=row.academic_period,
            page_number=row.page_number,
            section_title=row.section_title,
            content=row.content,
        )
        for rank, row in enumerate(rows, start=1)
    ]


def supporting(
    passages: list[Passage], *, threshold: float, margin: float, minimum: int
) -> list[Passage]:
    """First evidence gate: the passages worth showing the model, or none if too weak."""
    if not passages or passages[0].score < threshold:
        return []
    kept = [p for p in passages if p.score >= threshold - margin]
    return kept if len(kept) >= minimum else []
