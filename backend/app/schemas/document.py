"""Pydantic schemas for document management, details, and extracted text."""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict


class DocumentSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    workspace_id: UUID
    workspace_name: str
    uploaded_by: UUID
    owner_name: str
    owner_email: str
    title: str
    filename: str
    file_type: str
    mime_type: str
    content_hash: str
    status: str
    size_bytes: int
    page_count: int
    error_message: str | None = None
    deduplicated: bool = False
    created_at: datetime
    updated_at: datetime


class DocumentListResponse(BaseModel):
    items: list[DocumentSummary]
    total: int
    page: int
    page_size: int


class ExtractedPage(BaseModel):
    page: int
    section: str | None = None
    text: str


class ExtractedTextResponse(BaseModel):
    document_id: UUID
    filename: str
    file_type: str
    page_count: int
    pages: list[ExtractedPage]
