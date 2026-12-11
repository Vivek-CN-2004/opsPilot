"""Pydantic schemas for semantic/hybrid retrieval, traces, and document re-indexing."""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class RetrievalSearchRequest(BaseModel):
    query: str = Field(min_length=1, max_length=2000)
    mode: str = Field(default="vector", pattern=r"^(vector|hybrid|hybrid_rerank)$")
    top_k: int = Field(default=5, ge=1, le=20)
    min_score: float = Field(default=0.0, ge=-1.0, le=10.0)
    file_type: str | None = Field(default=None, pattern=r"^(pdf|docx|txt)$")
    document_ids: list[UUID] | None = None


class RetrievedChunkResponse(BaseModel):
    chunk_id: UUID
    document_id: UUID
    filename: str
    file_type: str
    page_number: int
    section_title: str | None
    chunk_index: int
    content: str
    embedding_model: str
    similarity_score: float
    vector_score: float = 0.0
    keyword_score: float = 0.0
    rerank_score: float = 0.0
    baseline_rank: int = 1
    final_rank: int = 1
    selection_reason: str = ""


class RetrievalSearchResponse(BaseModel):
    trace_id: UUID | None = None
    query: str
    mode: str = "vector"
    latency_ms: int = 0
    total_returned: int
    results: list[RetrievedChunkResponse]


class RetrievalTraceResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    workspace_id: UUID
    query: str
    retrieval_mode: str
    filters_json: dict[str, object]
    results_json: list[dict[str, object]]
    latency_ms: int
    created_at: datetime


class ReindexRequest(BaseModel):
    chunk_size: int | None = Field(default=None, ge=100, le=4000)
    chunk_overlap: int | None = Field(default=None, ge=0, le=1000)


class ReindexResponse(BaseModel):
    document_id: UUID
    status: str
    chunk_count: int
