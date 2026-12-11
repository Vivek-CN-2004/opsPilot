"""Unit and security tests for Phase 3 document upload, extraction, and permissioned preview."""

from collections.abc import Generator
from pathlib import Path

import pymupdf
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

import app.models  # noqa: F401
from app.core.config import get_settings
from app.db.base import Base
from app.db.session import get_db
from app.main import create_app


@pytest.fixture
def doc_client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Generator[TestClient, None, None]:
    monkeypatch.setenv("STORAGE_DIR", str(tmp_path / "storage"))
    get_settings.cache_clear()

    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    TestingSessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)

    def override_get_db() -> Generator[Session, None, None]:
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    app = create_app()
    app.dependency_overrides[get_db] = override_get_db

    with TestClient(app) as client:
        yield client

    get_settings.cache_clear()


def _create_user_headers(client: TestClient, email: str, name: str) -> dict[str, str]:
    reg = client.post(
        "/api/v1/auth/register",
        json={"email": email, "full_name": name, "password": "StrongPass123!"},
    )
    assert reg.status_code == 201
    ws_id = reg.json()["workspaces"][0]["workspace_id"]
    login = client.post("/api/v1/auth/login", json={"email": email, "password": "StrongPass123!"})
    token = login.json()["access_token"]
    return {"Authorization": f"Bearer {token}", "X-Workspace-ID": ws_id}


def _make_pdf_bytes(text: str) -> bytes:
    pdf = pymupdf.open()
    page = pdf.new_page()
    page.insert_text((72, 72), text)
    return pdf.tobytes()


def test_upload_pdf_extracts_text_and_supports_preview(doc_client: TestClient) -> None:
    headers = _create_user_headers(doc_client, "alice@docs.com", "Alice")
    pdf_bytes = _make_pdf_bytes("OpsPilot Q4 Enterprise Policy")

    res = doc_client.post(
        "/api/v1/documents/upload",
        headers=headers,
        files={"file": ("policy.pdf", pdf_bytes, "application/pdf")},
    )
    assert res.status_code == 201
    data = res.json()
    assert data["status"] == "indexed"
    assert data["file_type"] == "pdf"
    assert data["page_count"] == 1
    assert data["owner_email"] == "alice@docs.com"

    doc_id = data["id"]
    extracted = doc_client.get(f"/api/v1/documents/{doc_id}/extracted-text", headers=headers)
    assert extracted.status_code == 200
    assert "OpsPilot Q4 Enterprise Policy" in extracted.json()["pages"][0]["text"]

    preview = doc_client.get(f"/api/v1/documents/{doc_id}/file?disposition=inline", headers=headers)
    assert preview.status_code == 200
    assert preview.headers["content-type"] == "application/pdf"
    assert preview.content.startswith(b"%PDF-")


def test_duplicate_upload_is_deduplicated_and_spoofed_pdf_rejected(doc_client: TestClient) -> None:
    headers = _create_user_headers(doc_client, "bob@docs.com", "Bob")
    txt_bytes = b"Hello OpsPilot knowledge base."

    first = doc_client.post(
        "/api/v1/documents/upload",
        headers=headers,
        files={"file": ("notes.txt", txt_bytes, "text/plain")},
    )
    assert first.status_code == 201
    assert first.json()["deduplicated"] is False

    second = doc_client.post(
        "/api/v1/documents/upload",
        headers=headers,
        files={"file": ("notes_copy.txt", txt_bytes, "text/plain")},
    )
    assert second.status_code == 201
    assert second.json()["deduplicated"] is True
    assert second.json()["id"] == first.json()["id"]

    spoofed = doc_client.post(
        "/api/v1/documents/upload",
        headers=headers,
        files={"file": ("evil.pdf", b"NOT_A_REAL_PDF_MZ", "application/pdf")},
    )
    assert spoofed.status_code == 400
    assert spoofed.json()["error"]["code"] == "invalid_file_signature"


def test_search_filter_sort_pagination_and_cross_workspace_isolation(doc_client: TestClient) -> None:
    alice_headers = _create_user_headers(doc_client, "alice2@docs.com", "Alice")
    bob_headers = _create_user_headers(doc_client, "bob2@docs.com", "Bob")

    for name in ("alpha.txt", "beta.txt", "gamma.txt"):
        r = doc_client.post(
            "/api/v1/documents/upload",
            headers=alice_headers,
            files={"file": (name, f"content of {name}".encode(), "text/plain")},
        )
        assert r.status_code == 201

    listed = doc_client.get(
        "/api/v1/documents?sort_by=filename&sort_order=asc&page=1&page_size=2",
        headers=alice_headers,
    )
    assert listed.status_code == 200
    body = listed.json()
    assert body["total"] == 3
    assert [item["filename"] for item in body["items"]] == ["alpha.txt", "beta.txt"]

    doc_id = body["items"][0]["id"]
    # Bob cannot preview or read extracted text from Alice's workspace
    cross_preview = doc_client.get(
        f"/api/v1/documents/{doc_id}/file",
        headers={"Authorization": bob_headers["Authorization"], "X-Workspace-ID": alice_headers["X-Workspace-ID"]},
    )
    assert cross_preview.status_code == 403
    assert cross_preview.json()["error"]["code"] == "workspace_forbidden"


def test_docx_extraction_empty_oversize_and_path_traversal(
    doc_client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    import io

    import docx

    headers = _create_user_headers(doc_client, "carol@docs.com", "Carol")

    # 1. Valid DOCX
    doc = docx.Document()
    doc.add_paragraph("OpsPilot DOCX extraction verification.")
    buf = io.BytesIO()
    doc.save(buf)
    res = doc_client.post(
        "/api/v1/documents/upload",
        headers=headers,
        files={
            "file": (
                "report.docx",
                buf.getvalue(),
                "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            )
        },
    )
    assert res.status_code == 201
    assert res.json()["status"] == "indexed"
    extracted = doc_client.get(f"/api/v1/documents/{res.json()['id']}/extracted-text", headers=headers)
    assert "OpsPilot DOCX extraction verification." in extracted.json()["pages"][0]["text"]

    # 2. Empty file
    empty_res = doc_client.post(
        "/api/v1/documents/upload",
        headers=headers,
        files={"file": ("empty.txt", b"", "text/plain")},
    )
    assert empty_res.status_code == 400
    assert empty_res.json()["error"]["code"] == "empty_file"

    # 3. Path traversal filename sanitization
    trav_res = doc_client.post(
        "/api/v1/documents/upload",
        headers=headers,
        files={"file": ("../../etc/passwd.txt", b"safe content", "text/plain")},
    )
    assert trav_res.status_code == 201
    assert trav_res.json()["filename"] == "passwd.txt"

    # 4. File size limit enforcement
    monkeypatch.setenv("MAX_UPLOAD_SIZE_MB", "1")
    get_settings.cache_clear()
    big_res = doc_client.post(
        "/api/v1/documents/upload",
        headers=headers,
        files={"file": ("big.txt", b"a" * (1024 * 1024 + 10), "text/plain")},
    )
    assert big_res.status_code == 413
    assert big_res.json()["error"]["code"] == "file_too_large"
    get_settings.cache_clear()


def test_retry_and_delete_rbac(doc_client: TestClient) -> None:
    admin_headers = _create_user_headers(doc_client, "admin@docs.com", "Admin")
    _member_headers = _create_user_headers(doc_client, "member@docs.com", "Member")
    doc_client.post(
        f"/api/v1/workspaces/{admin_headers['X-Workspace-ID']}/members",
        headers=admin_headers,
        json={"email": "member@docs.com", "role_name": "Member"},
    )

    up = doc_client.post(
        "/api/v1/documents/upload",
        headers=admin_headers,
        files={"file": ("retry.txt", b"Retry test content", "text/plain")},
    )
    doc_id = up.json()["id"]

    # Retry succeeds idempotently
    retried = doc_client.post(f"/api/v1/documents/{doc_id}/retry", headers=admin_headers)
    assert retried.status_code == 200
    assert retried.json()["status"] == "indexed"

    # Member cannot delete
    mem_del = doc_client.delete(
        f"/api/v1/documents/{doc_id}",
        headers={"Authorization": _member_headers["Authorization"], "X-Workspace-ID": admin_headers["X-Workspace-ID"]},
    )
    assert mem_del.status_code == 403

    # Admin can delete
    adm_del = doc_client.delete(f"/api/v1/documents/{doc_id}", headers=admin_headers)
    assert adm_del.status_code == 204
