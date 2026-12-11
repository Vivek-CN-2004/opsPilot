"""Idempotent chunk indexing service persisting document_chunks and embeddings."""

from sqlalchemy import delete
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.chunk import DocumentChunk
from app.models.document import Document, DocumentVersion
from app.services.embeddings.chunker import chunk_pages
from app.services.embeddings.provider import EmbeddingProvider, get_embedding_provider


def index_document_version(
    db: Session,
    *,
    document: Document,
    version: DocumentVersion,
    chunk_size: int | None = None,
    chunk_overlap: int | None = None,
    provider: EmbeddingProvider | None = None,
) -> int:
    """Chunk, embed, and idempotently replace chunks for a document version."""
    settings = get_settings()
    effective_size = chunk_size if chunk_size is not None else settings.chunk_size
    effective_overlap = chunk_overlap if chunk_overlap is not None else settings.chunk_overlap
    emb_provider = provider or get_embedding_provider()

    drafts = chunk_pages(
        version.extracted_pages,
        chunk_size=effective_size,
        chunk_overlap=effective_overlap,
    )

    # Idempotent cleanup: remove any prior chunks for this version before inserting
    db.execute(
        delete(DocumentChunk).where(DocumentChunk.document_version_id == version.id)
    )
    if not drafts:
        db.flush()
        return 0

    vectors = emb_provider.embed_texts([d.content for d in drafts])
    for draft, vec in zip(drafts, vectors, strict=True):
        db.add(
            DocumentChunk(
                workspace_id=document.workspace_id,
                document_id=document.id,
                document_version_id=version.id,
                chunk_index=draft.chunk_index,
                page_number=draft.page_number,
                section_title=draft.section_title,
                content=draft.content,
                content_hash=draft.content_hash,
                access_scope="workspace",
                embedding_model=emb_provider.model_name,
                embedding_dim=emb_provider.dimension,
                embedding=vec,
            )
        )
    db.flush()
    return len(drafts)
