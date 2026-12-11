"""Document upload, deduplication, extraction, listing, and permissioned access service."""

import hashlib
import logging
import uuid
from pathlib import Path

from fastapi import status
from sqlalchemy import asc, desc, func, or_, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.exceptions import OpsPilotError
from app.models.document import Document, DocumentVersion, IngestionJob
from app.models.user import User
from app.models.workspace import Workspace
from app.schemas.document import (
    DocumentListResponse,
    DocumentSummary,
    ExtractedPage,
    ExtractedTextResponse,
)
from app.services.audit_service import record_audit_event
from app.services.documents.extractor import extract_pages
from app.services.documents.validator import validate_upload
from app.services.embeddings.indexer import index_document_version

logger = logging.getLogger(__name__)


def _to_summary(
    doc: Document,
    *,
    workspace_name: str,
    owner: User,
    version: DocumentVersion | None,
    job: IngestionJob | None,
    deduplicated: bool = False,
) -> DocumentSummary:
    return DocumentSummary(
        id=doc.id,
        workspace_id=doc.workspace_id,
        workspace_name=workspace_name,
        uploaded_by=doc.uploaded_by,
        owner_name=owner.full_name,
        owner_email=owner.email,
        title=doc.title,
        filename=doc.filename,
        file_type=doc.file_type,
        mime_type=doc.mime_type,
        content_hash=doc.content_hash,
        status=doc.status,
        size_bytes=doc.size_bytes,
        page_count=version.page_count if version else 0,
        error_message=job.error_message if job else None,
        deduplicated=deduplicated,
        created_at=doc.created_at,
        updated_at=doc.updated_at,
    )


def _run_extraction(
    db: Session,
    *,
    doc: Document,
    version: DocumentVersion,
    job: IngestionJob,
    raw_bytes: bytes,
) -> None:
    """Execute text extraction idempotently and update document/job states."""
    doc.status = "processing"
    job.status = "processing"
    job.attempt_count += 1
    job.error_message = None
    db.flush()

    try:
        pages = extract_pages(raw_bytes, doc.file_type)
        version.extracted_pages = pages
        version.page_count = len(pages)
        index_document_version(db, document=doc, version=version)
        doc.status = "indexed"
        job.status = "indexed"
    except Exception as exc:  # noqa: BLE001
        logger.warning("Extraction failed for document %s: %s", doc.id, type(exc).__name__)
        doc.status = "failed"
        job.status = "failed"
        job.error_message = f"Extraction failed ({type(exc).__name__})."


def upload_document(
    db: Session,
    *,
    workspace_id: uuid.UUID,
    user: User,
    filename: str | None,
    content_type: str | None,
    raw_bytes: bytes,
) -> DocumentSummary:
    """Validate, hash-deduplicate, store, and extract an uploaded document."""
    settings = get_settings()
    validated = validate_upload(
        filename=filename,
        content_type=content_type,
        raw_bytes=raw_bytes,
        max_size_mb=settings.max_upload_size_mb,
    )
    content_hash = hashlib.sha256(raw_bytes).hexdigest()

    workspace = db.scalar(select(Workspace).where(Workspace.id == workspace_id))
    workspace_name = workspace.name if workspace else "Workspace"

    existing = db.scalar(
        select(Document).where(
            Document.workspace_id == workspace_id,
            Document.content_hash == content_hash,
            Document.status != "deleted",
        )
    )
    if existing:
        version = db.scalar(
            select(DocumentVersion)
            .where(DocumentVersion.document_id == existing.id)
            .order_by(DocumentVersion.version_number.desc())
        )
        job = (
            db.scalar(
                select(IngestionJob)
                .where(IngestionJob.document_version_id == version.id)
                .order_by(IngestionJob.updated_at.desc())
            )
            if version
            else None
        )
        owner = db.scalar(select(User).where(User.id == existing.uploaded_by)) or user
        return _to_summary(
            existing,
            workspace_name=workspace_name,
            owner=owner,
            version=version,
            job=job,
            deduplicated=True,
        )

    doc_id = uuid.uuid4()
    storage_dir = Path(settings.storage_dir) / str(workspace_id) / str(doc_id)
    storage_dir.mkdir(parents=True, exist_ok=True)
    target_path = storage_dir / f"v1_{validated.safe_filename}"
    target_path.write_bytes(raw_bytes)

    doc = Document(
        id=doc_id,
        workspace_id=workspace_id,
        uploaded_by=user.id,
        title=Path(validated.safe_filename).stem,
        filename=validated.safe_filename,
        file_type=validated.file_type,
        mime_type=validated.mime_type,
        content_hash=content_hash,
        status="uploaded",
        size_bytes=validated.size_bytes,
    )
    db.add(doc)
    db.flush()

    version = DocumentVersion(
        document_id=doc.id,
        version_number=1,
        storage_path=str(target_path),
        content_hash=content_hash,
        page_count=0,
        extracted_pages=[],
    )
    db.add(version)
    db.flush()

    job = IngestionJob(document_version_id=version.id, status="queued", attempt_count=0)
    db.add(job)
    db.flush()

    _run_extraction(db, doc=doc, version=version, job=job, raw_bytes=raw_bytes)
    record_audit_event(
        db,
        event_type="document_uploaded",
        resource_type="document",
        resource_id=str(doc.id),
        actor_user_id=user.id,
        workspace_id=workspace_id,
        metadata={"filename": doc.filename, "status": doc.status},
    )
    db.commit()
    db.refresh(doc)
    db.refresh(version)
    db.refresh(job)
    return _to_summary(doc, workspace_name=workspace_name, owner=user, version=version, job=job)


def list_documents(
    db: Session,
    *,
    workspace_id: uuid.UUID,
    search: str | None = None,
    status_filter: str | None = None,
    file_type: str | None = None,
    sort_by: str = "created_at",
    sort_order: str = "desc",
    page: int = 1,
    page_size: int = 10,
) -> DocumentListResponse:
    """List workspace documents with search, filtering, sorting, and pagination."""
    conditions = [Document.workspace_id == workspace_id, Document.status != "deleted"]
    if search:
        term = f"%{search.strip()}%"
        conditions.append(or_(Document.filename.ilike(term), Document.title.ilike(term)))
    if status_filter:
        conditions.append(Document.status == status_filter)
    if file_type:
        conditions.append(Document.file_type == file_type)

    total = int(db.scalar(select(func.count(Document.id)).where(*conditions)) or 0)

    sort_col = {
        "created_at": Document.created_at,
        "filename": Document.filename,
        "size_bytes": Document.size_bytes,
    }.get(sort_by, Document.created_at)
    order_expr = asc(sort_col) if sort_order == "asc" else desc(sort_col)

    stmt = (
        select(Document)
        .where(*conditions)
        .order_by(order_expr)
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    docs = list(db.scalars(stmt).all())
    workspace = db.scalar(select(Workspace).where(Workspace.id == workspace_id))
    workspace_name = workspace.name if workspace else "Workspace"

    items: list[DocumentSummary] = []
    for doc in docs:
        owner = db.scalar(select(User).where(User.id == doc.uploaded_by))
        version = db.scalar(
            select(DocumentVersion)
            .where(DocumentVersion.document_id == doc.id)
            .order_by(DocumentVersion.version_number.desc())
        )
        job = (
            db.scalar(
                select(IngestionJob)
                .where(IngestionJob.document_version_id == version.id)
                .order_by(IngestionJob.updated_at.desc())
            )
            if version
            else None
        )
        if owner:
            items.append(
                _to_summary(
                    doc, workspace_name=workspace_name, owner=owner, version=version, job=job
                )
            )

    return DocumentListResponse(items=items, total=total, page=page, page_size=page_size)


def _get_workspace_document(
    db: Session, *, workspace_id: uuid.UUID, document_id: uuid.UUID
) -> tuple[Document, DocumentVersion | None, IngestionJob | None]:
    doc = db.scalar(
        select(Document).where(
            Document.id == document_id,
            Document.workspace_id == workspace_id,
            Document.status != "deleted",
        )
    )
    if not doc:
        raise OpsPilotError(
            message="Document not found in this workspace.",
            code="document_not_found",
            status_code=status.HTTP_404_NOT_FOUND,
        )
    version = db.scalar(
        select(DocumentVersion)
        .where(DocumentVersion.document_id == doc.id)
        .order_by(DocumentVersion.version_number.desc())
    )
    job = (
        db.scalar(
            select(IngestionJob)
            .where(IngestionJob.document_version_id == version.id)
            .order_by(IngestionJob.updated_at.desc())
        )
        if version
        else None
    )
    return doc, version, job


def get_document_detail(
    db: Session, *, workspace_id: uuid.UUID, document_id: uuid.UUID
) -> DocumentSummary:
    doc, version, job = _get_workspace_document(
        db, workspace_id=workspace_id, document_id=document_id
    )
    workspace = db.scalar(select(Workspace).where(Workspace.id == workspace_id))
    owner = db.scalar(select(User).where(User.id == doc.uploaded_by))
    assert owner is not None
    return _to_summary(
        doc,
        workspace_name=workspace.name if workspace else "Workspace",
        owner=owner,
        version=version,
        job=job,
    )


def get_extracted_text(
    db: Session, *, workspace_id: uuid.UUID, document_id: uuid.UUID
) -> ExtractedTextResponse:
    doc, version, _job = _get_workspace_document(
        db, workspace_id=workspace_id, document_id=document_id
    )
    pages = [
        ExtractedPage(
            page=int(p.get("page", 1)),
            section=str(p.get("section")) if p.get("section") else None,
            text=str(p.get("text", "")),
        )
        for p in (version.extracted_pages if version else [])
    ]
    return ExtractedTextResponse(
        document_id=doc.id,
        filename=doc.filename,
        file_type=doc.file_type,
        page_count=version.page_count if version else 0,
        pages=pages,
    )


def get_document_file_info(
    db: Session, *, workspace_id: uuid.UUID, document_id: uuid.UUID
) -> tuple[Path, str, str]:
    doc, version, _job = _get_workspace_document(
        db, workspace_id=workspace_id, document_id=document_id
    )
    if not version:
        raise OpsPilotError(
            message="Document file version not found.",
            code="file_not_found",
            status_code=status.HTTP_404_NOT_FOUND,
        )
    file_path = Path(version.storage_path)
    if not file_path.exists():
        raise OpsPilotError(
            message="Stored document binary is missing.",
            code="file_not_found",
            status_code=status.HTTP_404_NOT_FOUND,
        )
    return file_path, doc.filename, doc.mime_type


def retry_document(
    db: Session, *, workspace_id: uuid.UUID, document_id: uuid.UUID, user: User
) -> DocumentSummary:
    doc, version, job = _get_workspace_document(
        db, workspace_id=workspace_id, document_id=document_id
    )
    if not version or not job:
        raise OpsPilotError(
            message="No ingestion job found for this document.",
            code="job_not_found",
            status_code=status.HTTP_404_NOT_FOUND,
        )
    raw_bytes = Path(version.storage_path).read_bytes()
    _run_extraction(db, doc=doc, version=version, job=job, raw_bytes=raw_bytes)
    record_audit_event(
        db,
        event_type="document_retried",
        resource_type="document",
        resource_id=str(doc.id),
        actor_user_id=user.id,
        workspace_id=workspace_id,
        metadata={"status": doc.status, "attempt": job.attempt_count},
    )
    db.commit()
    return get_document_detail(db, workspace_id=workspace_id, document_id=doc.id)


def reindex_document(
    db: Session,
    *,
    workspace_id: uuid.UUID,
    document_id: uuid.UUID,
    user: User,
    chunk_size: int | None = None,
    chunk_overlap: int | None = None,
) -> tuple[DocumentSummary, int]:
    """Re-chunk and re-embed an existing document version idempotently."""
    doc, version, job = _get_workspace_document(
        db, workspace_id=workspace_id, document_id=document_id
    )
    if not version:
        raise OpsPilotError(
            message="No document version found to reindex.",
            code="version_not_found",
            status_code=status.HTTP_404_NOT_FOUND,
        )
    chunk_count = index_document_version(
        db,
        document=doc,
        version=version,
        chunk_size=chunk_size,
        chunk_overlap=chunk_overlap,
    )
    doc.status = "indexed"
    if job:
        job.status = "indexed"
    record_audit_event(
        db,
        event_type="document_reindexed",
        resource_type="document",
        resource_id=str(doc.id),
        actor_user_id=user.id,
        workspace_id=workspace_id,
        metadata={"chunk_count": chunk_count},
    )
    db.commit()
    return get_document_detail(db, workspace_id=workspace_id, document_id=doc.id), chunk_count


def delete_document(
    db: Session, *, workspace_id: uuid.UUID, document_id: uuid.UUID, user: User
) -> None:
    doc, _version, _job = _get_workspace_document(
        db, workspace_id=workspace_id, document_id=document_id
    )
    doc.status = "deleted"
    record_audit_event(
        db,
        event_type="document_deleted",
        resource_type="document",
        resource_id=str(doc.id),
        actor_user_id=user.id,
        workspace_id=workspace_id,
        metadata={"filename": doc.filename},
    )
    db.commit()
