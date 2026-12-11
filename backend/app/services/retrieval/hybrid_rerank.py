"""Hybrid retrieval (vector + keyword RRF), reranking, and RetrievalTrace recording."""

import re
import time
import uuid
from dataclasses import dataclass

from fastapi import status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.exceptions import OpsPilotError
from app.models.chunk import DocumentChunk
from app.models.document import Document
from app.models.evaluation import RetrievalTrace
from app.services.retrieval.vector_search import RetrievedChunk, search_workspace_chunks


@dataclass(frozen=True)
class InspectedChunk:
    """Chunk with baseline, keyword, and reranked diagnostics for Retrieval Inspector."""

    chunk: RetrievedChunk
    vector_score: float
    keyword_score: float
    rerank_score: float
    baseline_rank: int
    final_rank: int
    selection_reason: str


def _keyword_score(query: str, content: str) -> float:
    q_terms = re.findall(r"[a-z0-9_-]{2,}", query.lower())
    if not q_terms:
        return 0.0
    c_lower = content.lower()
    c_terms = set(re.findall(r"[a-z0-9_-]{2,}", c_lower))
    matched = sum(1 for term in q_terms if term in c_terms)
    coverage = matched / len(set(q_terms))
    exact_phrase_bonus = 0.25 if query.lower().strip() in c_lower else 0.0
    return round(min(1.0, coverage + exact_phrase_bonus), 4)


def run_inspected_retrieval(
    db: Session,
    *,
    workspace_id: uuid.UUID,
    user_id: uuid.UUID | None,
    query: str,
    mode: str = "hybrid_rerank",
    top_k: int = 5,
    min_score: float = 0.0,
    file_type: str | None = None,
    document_ids: list[uuid.UUID] | None = None,
    record_trace: bool = True,
) -> tuple[uuid.UUID | None, list[InspectedChunk], int]:
    """Execute vector, hybrid (RRF), or hybrid_rerank retrieval and optionally record a trace."""
    start = time.perf_counter()
    candidate_limit = max(top_k * 3, 15)

    vector_hits = search_workspace_chunks(
        db,
        workspace_id=workspace_id,
        query=query,
        top_k=candidate_limit,
        min_score=-1.0 if mode != "vector" else min_score,
        file_type=file_type,
        document_ids=document_ids,
    )

    vector_rank_map = {h.chunk_id: idx for idx, h in enumerate(vector_hits, start=1)}
    vector_hit_map = {h.chunk_id: h for h in vector_hits}

    if mode == "vector":
        inspected = [
            InspectedChunk(
                chunk=h,
                vector_score=h.similarity_score,
                keyword_score=_keyword_score(query, h.content),
                rerank_score=h.similarity_score,
                baseline_rank=idx,
                final_rank=idx,
                selection_reason="Dense vector cosine similarity",
            )
            for idx, h in enumerate(vector_hits[:top_k], start=1)
        ]
    else:
        # Also collect keyword candidates directly from workspace-scoped chunks
        filters = [DocumentChunk.workspace_id == workspace_id, Document.status == "indexed"]
        if file_type:
            filters.append(Document.file_type == file_type)
        if document_ids:
            filters.append(Document.id.in_(document_ids))

        all_rows = db.execute(
            select(DocumentChunk, Document).join(Document, DocumentChunk.document_id == Document.id).where(*filters)
        ).all()

        kw_scored: list[tuple[RetrievedChunk, float]] = []
        for chunk, doc in all_rows:
            kw = _keyword_score(query, chunk.content)
            existing = vector_hit_map.get(chunk.id)
            rc = existing or RetrievedChunk(
                chunk_id=chunk.id,
                document_id=doc.id,
                filename=doc.filename,
                file_type=doc.file_type,
                page_number=chunk.page_number,
                section_title=chunk.section_title,
                chunk_index=chunk.chunk_index,
                content=chunk.content,
                embedding_model=chunk.embedding_model,
                similarity_score=0.0,
            )
            kw_scored.append((rc, kw))

        kw_scored.sort(key=lambda item: item[1], reverse=True)
        kw_rank_map = {rc.chunk_id: idx for idx, (rc, kw) in enumerate(kw_scored, start=1) if kw > 0}
        kw_score_map = {rc.chunk_id: kw for rc, kw in kw_scored}
        candidate_map = {rc.chunk_id: rc for rc, _ in kw_scored}
        candidate_map.update(vector_hit_map)

        fused: list[tuple[RetrievedChunk, float, float, float, int]] = []
        for cid, rc in candidate_map.items():
            v_rank = vector_rank_map.get(cid, candidate_limit + 50)
            k_rank = kw_rank_map.get(cid, candidate_limit + 50)
            v_score = rc.similarity_score
            k_score = kw_score_map.get(cid, 0.0)
            rrf = (1.0 / (60.0 + v_rank)) + (1.0 / (60.0 + k_rank))
            if mode == "hybrid_rerank":
                final_score = round((0.45 * max(0.0, v_score)) + (0.45 * k_score) + (3.0 * rrf), 4)
            else:
                final_score = round(rrf * 30.0, 4)
            if final_score >= min_score or k_score > 0 or v_score >= min_score:
                fused.append((rc, v_score, k_score, final_score, v_rank))

        fused.sort(key=lambda item: item[3], reverse=True)
        inspected = []
        for final_idx, (rc, v_score, k_score, r_score, b_rank) in enumerate(fused[:top_k], start=1):
            reasons = []
            if k_score >= 0.4:
                reasons.append("Strong keyword/ID match")
            if v_score >= 0.25:
                reasons.append("High dense similarity")
            if not reasons:
                reasons.append("Reciprocal Rank Fusion candidate")
            inspected.append(
                InspectedChunk(
                    chunk=RetrievedChunk(
                        chunk_id=rc.chunk_id,
                        document_id=rc.document_id,
                        filename=rc.filename,
                        file_type=rc.file_type,
                        page_number=rc.page_number,
                        section_title=rc.section_title,
                        chunk_index=rc.chunk_index,
                        content=rc.content,
                        embedding_model=rc.embedding_model,
                        similarity_score=r_score,
                    ),
                    vector_score=v_score,
                    keyword_score=k_score,
                    rerank_score=r_score,
                    baseline_rank=b_rank,
                    final_rank=final_idx,
                    selection_reason="; ".join(reasons),
                )
            )

    latency_ms = int((time.perf_counter() - start) * 1000)
    trace_id: uuid.UUID | None = None
    if record_trace and user_id is not None:
        trace = RetrievalTrace(
            workspace_id=workspace_id,
            user_id=user_id,
            query=query,
            retrieval_mode=mode,
            filters_json={
                "file_type": file_type,
                "document_ids": [str(d) for d in document_ids] if document_ids else None,
                "min_score": min_score,
                "top_k": top_k,
            },
            results_json=[
                {
                    "chunk_id": str(item.chunk.chunk_id),
                    "document_id": str(item.chunk.document_id),
                    "filename": item.chunk.filename,
                    "page_number": item.chunk.page_number,
                    "vector_score": item.vector_score,
                    "keyword_score": item.keyword_score,
                    "rerank_score": item.rerank_score,
                    "baseline_rank": item.baseline_rank,
                    "final_rank": item.final_rank,
                    "selection_reason": item.selection_reason,
                }
                for item in inspected
            ],
            latency_ms=latency_ms,
        )
        db.add(trace)
        db.commit()
        db.refresh(trace)
        trace_id = trace.id

    return trace_id, inspected, latency_ms


def get_retrieval_trace(
    db: Session, *, workspace_id: uuid.UUID, trace_id: uuid.UUID
) -> RetrievalTrace:
    trace = db.scalar(
        select(RetrievalTrace).where(
            RetrievalTrace.id == trace_id,
            RetrievalTrace.workspace_id == workspace_id,
        )
    )
    if not trace:
        raise OpsPilotError(
            message="Retrieval trace not found in this workspace.",
            code="trace_not_found",
            status_code=status.HTTP_404_NOT_FOUND,
        )
    return trace
