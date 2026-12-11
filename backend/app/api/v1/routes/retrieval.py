"""Semantic and hybrid retrieval routes with Retrieval Inspector traces."""

import uuid

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import WorkspaceContext, require_workspace_role
from app.db.session import get_db
from app.schemas.retrieval import (
    RetrievalSearchRequest,
    RetrievalSearchResponse,
    RetrievalTraceResponse,
    RetrievedChunkResponse,
)
from app.services.retrieval.hybrid_rerank import get_retrieval_trace, run_inspected_retrieval

router = APIRouter(prefix="/retrieval", tags=["retrieval"])


@router.post("/search", response_model=RetrievalSearchResponse)
def semantic_search(
    payload: RetrievalSearchRequest,
    ctx: WorkspaceContext = Depends(require_workspace_role("Admin", "Manager", "Member")),
    db: Session = Depends(get_db),
) -> RetrievalSearchResponse:
    """Retrieve workspace-isolated chunks with optional hybrid search and reranking."""
    trace_id, hits, latency_ms = run_inspected_retrieval(
        db,
        workspace_id=ctx.workspace_id,
        user_id=ctx.user.id,
        query=payload.query,
        mode=payload.mode,
        top_k=payload.top_k,
        min_score=payload.min_score,
        file_type=payload.file_type,
        document_ids=payload.document_ids,
    )
    return RetrievalSearchResponse(
        trace_id=trace_id,
        query=payload.query,
        mode=payload.mode,
        latency_ms=latency_ms,
        total_returned=len(hits),
        results=[
            RetrievedChunkResponse(
                chunk_id=item.chunk.chunk_id,
                document_id=item.chunk.document_id,
                filename=item.chunk.filename,
                file_type=item.chunk.file_type,
                page_number=item.chunk.page_number,
                section_title=item.chunk.section_title,
                chunk_index=item.chunk.chunk_index,
                content=item.chunk.content,
                embedding_model=item.chunk.embedding_model,
                similarity_score=item.chunk.similarity_score,
                vector_score=item.vector_score,
                keyword_score=item.keyword_score,
                rerank_score=item.rerank_score,
                baseline_rank=item.baseline_rank,
                final_rank=item.final_rank,
                selection_reason=item.selection_reason,
            )
            for item in hits
        ],
    )


@router.get("/traces/{trace_id}", response_model=RetrievalTraceResponse)
def read_trace(
    trace_id: uuid.UUID,
    ctx: WorkspaceContext = Depends(require_workspace_role("Admin", "Manager", "Member")),
    db: Session = Depends(get_db),
) -> RetrievalTraceResponse:
    """Fetch a persisted Retrieval Inspector trace scoped to the active workspace."""
    trace = get_retrieval_trace(db, workspace_id=ctx.workspace_id, trace_id=trace_id)
    return RetrievalTraceResponse.model_validate(trace)
