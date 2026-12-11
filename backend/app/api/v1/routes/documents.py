"""Document management routes: upload, list, details, extracted text, preview/download, retry, delete."""

import uuid

from fastapi import APIRouter, Depends, File, Query, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.api.deps import WorkspaceContext, require_workspace_role
from app.db.session import get_db
from app.schemas.document import (
    DocumentListResponse,
    DocumentSummary,
    ExtractedTextResponse,
)
from app.schemas.retrieval import ReindexRequest, ReindexResponse
from app.services.documents.document_service import (
    delete_document,
    get_document_detail,
    get_document_file_info,
    get_extracted_text,
    list_documents,
    reindex_document,
    retry_document,
    upload_document,
)

router = APIRouter(prefix="/documents", tags=["documents"])


@router.post("/upload", response_model=DocumentSummary, status_code=status.HTTP_201_CREATED)
async def upload(
    file: UploadFile = File(...),
    ctx: WorkspaceContext = Depends(require_workspace_role("Admin", "Manager", "Member")),
    db: Session = Depends(get_db),
) -> DocumentSummary:
    """Upload, validate, deduplicate, and extract a PDF, DOCX, or TXT document."""
    raw_bytes = await file.read()
    return upload_document(
        db,
        workspace_id=ctx.workspace_id,
        user=ctx.user,
        filename=file.filename,
        content_type=file.content_type,
        raw_bytes=raw_bytes,
    )


@router.get("", response_model=DocumentListResponse)
def list_workspace_documents(
    search: str | None = Query(default=None),
    status_filter: str | None = Query(default=None, alias="status"),
    file_type: str | None = Query(default=None),
    sort_by: str = Query(default="created_at", pattern=r"^(created_at|filename|size_bytes)$"),
    sort_order: str = Query(default="desc", pattern=r"^(asc|desc)$"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=10, ge=1, le=50),
    ctx: WorkspaceContext = Depends(require_workspace_role("Admin", "Manager", "Member")),
    db: Session = Depends(get_db),
) -> DocumentListResponse:
    """List workspace documents with search, filtering, sorting, and pagination."""
    return list_documents(
        db,
        workspace_id=ctx.workspace_id,
        search=search,
        status_filter=status_filter,
        file_type=file_type,
        sort_by=sort_by,
        sort_order=sort_order,
        page=page,
        page_size=page_size,
    )


@router.get("/{document_id}", response_model=DocumentSummary)
def get_document(
    document_id: uuid.UUID,
    ctx: WorkspaceContext = Depends(require_workspace_role("Admin", "Manager", "Member")),
    db: Session = Depends(get_db),
) -> DocumentSummary:
    """Return full document details for the details panel."""
    return get_document_detail(db, workspace_id=ctx.workspace_id, document_id=document_id)


@router.get("/{document_id}/extracted-text", response_model=ExtractedTextResponse)
def read_extracted_text(
    document_id: uuid.UUID,
    ctx: WorkspaceContext = Depends(require_workspace_role("Admin", "Manager", "Member")),
    db: Session = Depends(get_db),
) -> ExtractedTextResponse:
    """Return extracted page/section text for inspection prior to RAG chunking."""
    return get_extracted_text(db, workspace_id=ctx.workspace_id, document_id=document_id)


@router.get("/{document_id}/file")
def download_or_preview_file(
    document_id: uuid.UUID,
    disposition: str = Query(default="inline", pattern=r"^(inline|attachment)$"),
    ctx: WorkspaceContext = Depends(require_workspace_role("Admin", "Manager", "Member")),
    db: Session = Depends(get_db),
) -> FileResponse:
    """Stream the original document binary for in-app preview or download (workspace-gated)."""
    file_path, filename, mime_type = get_document_file_info(
        db, workspace_id=ctx.workspace_id, document_id=document_id
    )
    return FileResponse(
        path=file_path,
        media_type=mime_type,
        headers={"Content-Disposition": f'{disposition}; filename="{filename}"'},
    )


@router.post("/{document_id}/retry", response_model=DocumentSummary)
def retry_ingestion(
    document_id: uuid.UUID,
    ctx: WorkspaceContext = Depends(require_workspace_role("Admin", "Manager", "Member")),
    db: Session = Depends(get_db),
) -> DocumentSummary:
    """Retry extraction idempotently for a document."""
    return retry_document(
        db, workspace_id=ctx.workspace_id, document_id=document_id, user=ctx.user
    )


@router.post("/{document_id}/reindex", response_model=ReindexResponse)
def reindex(
    document_id: uuid.UUID,
    payload: ReindexRequest | None = None,
    ctx: WorkspaceContext = Depends(require_workspace_role("Admin", "Manager")),
    db: Session = Depends(get_db),
) -> ReindexResponse:
    """Re-chunk and re-embed an existing document version (Admin/Manager)."""
    summary, chunk_count = reindex_document(
        db,
        workspace_id=ctx.workspace_id,
        document_id=document_id,
        user=ctx.user,
        chunk_size=payload.chunk_size if payload else None,
        chunk_overlap=payload.chunk_overlap if payload else None,
    )
    return ReindexResponse(
        document_id=summary.id,
        status=summary.status,
        chunk_count=chunk_count,
    )


@router.delete("/{document_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_document(
    document_id: uuid.UUID,
    ctx: WorkspaceContext = Depends(require_workspace_role("Admin", "Manager")),
    db: Session = Depends(get_db),
) -> None:
    """Soft-delete a document (Admin/Manager only)."""
    delete_document(db, workspace_id=ctx.workspace_id, document_id=document_id, user=ctx.user)
