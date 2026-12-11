"""Pydantic schemas for RAG chat conversations, messages, citations, and feedback."""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class ConversationCreateRequest(BaseModel):
    title: str = Field(min_length=1, max_length=200)


class ConversationSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    workspace_id: UUID
    title: str
    created_at: datetime


class CitationOut(BaseModel):
    citation_index: int
    chunk_id: UUID
    filename: str
    page_number: int
    section_title: str | None = None
    similarity_score: float
    excerpt: str


class MessageOut(BaseModel):
    id: UUID
    role: str
    content: str
    model_name: str | None = None
    latency_ms: int | None = None
    token_usage: int | None = None
    trace_id: str | None = None
    insufficient_evidence: bool
    created_at: datetime
    citations: list[CitationOut] = []


class ConversationDetailResponse(BaseModel):
    id: UUID
    workspace_id: UUID
    title: str
    created_at: datetime
    messages: list[MessageOut] = []


class ChatQueryRequest(BaseModel):
    query: str = Field(min_length=1, max_length=4000)
    conversation_id: UUID | None = None
    top_k: int = Field(default=5, ge=1, le=20)
    min_score: float = Field(default=0.15, ge=-1.0, le=1.0)
    file_type: str | None = Field(default=None, pattern=r"^(pdf|docx|txt)$")
    stream: bool = Field(default=False)


class ChatQueryResponse(BaseModel):
    conversation_id: UUID
    message: MessageOut


class FeedbackCreateRequest(BaseModel):
    rating: str = Field(pattern=r"^(helpful|incorrect)$")
    comment: str | None = Field(default=None, max_length=1000)


class FeedbackResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    message_id: UUID
    rating: str
    comment: str | None
    created_at: datetime
