"""Secure file upload validation (extension, MIME, size, and magic bytes)."""

import re
from dataclasses import dataclass
from pathlib import Path

from fastapi import status

from app.core.exceptions import OpsPilotError

ALLOWED_EXTENSIONS = {"pdf", "docx", "txt"}

ALLOWED_MIME_TYPES: dict[str, set[str]] = {
    "pdf": {"application/pdf", "application/x-pdf", "application/octet-stream"},
    "docx": {
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        "application/zip",
        "application/octet-stream",
    },
    "txt": {"text/plain", "text/markdown", "application/octet-stream"},
}


@dataclass(frozen=True)
class ValidatedUpload:
    """Sanitized and verified upload metadata."""

    safe_filename: str
    file_type: str
    mime_type: str
    size_bytes: int


def sanitize_filename(filename: str) -> str:
    """Strip directory traversal components and unsafe characters."""
    base = Path(filename or "").name.strip()
    cleaned = re.sub(r"[^A-Za-z0-9._ -]", "_", base)
    return cleaned[:200] or "document"


def validate_upload(
    *,
    filename: str | None,
    content_type: str | None,
    raw_bytes: bytes,
    max_size_mb: int,
) -> ValidatedUpload:
    """Validate extension, MIME type, byte size, and actual file signature."""
    safe_name = sanitize_filename(filename or "")
    ext = Path(safe_name).suffix.lower().lstrip(".")
    if ext not in ALLOWED_EXTENSIONS:
        raise OpsPilotError(
            message="Unsupported file type. Allowed formats: PDF, DOCX, TXT.",
            code="unsupported_file_type",
            status_code=status.HTTP_400_BAD_REQUEST,
        )

    size_bytes = len(raw_bytes)
    if size_bytes == 0:
        raise OpsPilotError(
            message="Uploaded file is empty.",
            code="empty_file",
            status_code=status.HTTP_400_BAD_REQUEST,
        )
    if size_bytes > max_size_mb * 1024 * 1024:
        raise OpsPilotError(
            message=f"File exceeds maximum allowed size of {max_size_mb} MB.",
            code="file_too_large",
            status_code=status.HTTP_413_CONTENT_ENTITY_TOO_LARGE
            if hasattr(status, "HTTP_413_CONTENT_ENTITY_TOO_LARGE")
            else 413,
        )

    mime = (content_type or "application/octet-stream").split(";")[0].strip().lower()
    if mime not in ALLOWED_MIME_TYPES[ext]:
        raise OpsPilotError(
            message=f"MIME type '{mime}' is not valid for .{ext} files.",
            code="invalid_mime_type",
            status_code=status.HTTP_400_BAD_REQUEST,
        )

    if ext == "pdf" and not raw_bytes.startswith(b"%PDF-"):
        raise OpsPilotError(
            message="File content does not match a valid PDF signature.",
            code="invalid_file_signature",
            status_code=status.HTTP_400_BAD_REQUEST,
        )
    if ext == "docx" and not raw_bytes.startswith(b"PK\x03\x04"):
        raise OpsPilotError(
            message="File content does not match a valid DOCX archive signature.",
            code="invalid_file_signature",
            status_code=status.HTTP_400_BAD_REQUEST,
        )
    if ext == "txt":
        if b"\x00" in raw_bytes:
            raise OpsPilotError(
                message="Binary null bytes are not allowed in TXT files.",
                code="invalid_file_signature",
                status_code=status.HTTP_400_BAD_REQUEST,
            )
        try:
            raw_bytes.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise OpsPilotError(
                message="TXT file must be valid UTF-8 encoded text.",
                code="invalid_text_encoding",
                status_code=status.HTTP_400_BAD_REQUEST,
            ) from exc

    canonical_mime = (
        "application/pdf"
        if ext == "pdf"
        else "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
        if ext == "docx"
        else "text/plain"
    )
    return ValidatedUpload(
        safe_filename=safe_name,
        file_type=ext,
        mime_type=canonical_mime,
        size_bytes=size_bytes,
    )
