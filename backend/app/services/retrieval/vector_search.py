"""Workspace-isolated vector similarity search over document_chunks."""

import uuid
from dataclasses import dataclass

import numpy as np
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.chunk import DocumentChunk
from app.models.document import Document
from app.services.embeddings.provider import EmbeddingProvider, get_embedding_provider


@dataclass(frozen=True)
class RetrievedChunk:
    """Ranked retrieved chunk with source metadata and similarity score."""

    chunk_id: uuid.UUID
    document_id: uuid.UUID
    filename: str
    file_type: str
    page_number: int
    section_title: str | None
    chunk_index: int
    content: str
    embedding_model: str
    similarity_score: float


def search_workspace_chunks(
    db: Session,
    *,
    workspace_id: uuid.UUID,
    query: str,
    top_k: int = 5,
    min_score: float = 0.0,
    file_type: str | None = None,
    document_ids: list[uuid.UUID] | None = None,
    provider: EmbeddingProvider | None = None,
) -> list[RetrievedChunk]:
    """Embed query and retrieve top-K chunks strictly scoped to workspace_id."""
    emb_provider = provider or get_embedding_provider()
    query_vec = emb_provider.embed_query(query)

    filters = [
        DocumentChunk.workspace_id == workspace_id,
        Document.status == "indexed",
    ]
    if file_type:
        filters.append(Document.file_type == file_type)
    if document_ids:
        filters.append(Document.id.in_(document_ids))

    dialect_name = db.get_bind().dialect.name if db.get_bind() is not None else "sqlite"

    if dialect_name == "postgresql":
        distance_expr = DocumentChunk.embedding.cosine_distance(query_vec)
        stmt = (
            select(DocumentChunk, Document, (1.0 - distance_expr).label("similarity"))
            .join(Document, DocumentChunk.document_id == Document.id)
            .where(*filters)
            .order_by(distance_expr.asc())
            .limit(top_k)
        )
        rows = db.execute(stmt).all()
        return [
            RetrievedChunk(
                chunk_id=chunk.id,
                document_id=doc.id,
                filename=doc.filename,
                file_type=doc.file_type,
                page_number=chunk.page_number,
                section_title=chunk.section_title,
                chunk_index=chunk.chunk_index,
                content=chunk.content,
                embedding_model=chunk.embedding_model,
                similarity_score=round(float(sim), 4),
            )
            for chunk, doc, sim in rows
            if float(sim) >= min_score
        ]

    # SQLite fallback: exact numpy cosine similarity over pre-filtered workspace chunks
    stmt = (
        select(DocumentChunk, Document)
        .join(Document, DocumentChunk.document_id == Document.id)
        .where(*filters)
    )
    q_arr = np.asarray(query_vec, dtype=np.float32)
    q_norm = float(np.linalg.norm(q_arr))

    scored: list[RetrievedChunk] = []
    for chunk, doc in db.execute(stmt).all():
        c_arr = np.asarray(chunk.embedding, dtype=np.float32)
        c_norm = float(np.linalg.norm(c_arr))
        sim = float(np.dot(q_arr, c_arr) / (q_norm * c_norm)) if q_norm > 0 and c_norm > 0 else 0.0
        if sim >= min_score:
            scored.append(
                RetrievedChunk(
                    chunk_id=chunk.id,
                    document_id=doc.id,
                    filename=doc.filename,
                    file_type=doc.file_type,
                    page_number=chunk.page_number,
                    section_title=chunk.section_title,
                    chunk_index=chunk.chunk_index,
                    content=chunk.content,
                    embedding_model=chunk.embedding_model,
                    similarity_score=round(sim, 4),
                )
            )
    scored.sort(key=lambda item: item.similarity_score, reverse=True)
    return scored[:top_k]
