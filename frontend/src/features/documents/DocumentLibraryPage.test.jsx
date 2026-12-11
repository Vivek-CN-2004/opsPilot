import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { DocumentLibraryPage } from "./DocumentLibraryPage";
import * as apiClient from "../../services/apiClient";

vi.mock("../../services/apiClient", () => ({
  listDocuments: vi.fn(),
  uploadDocument: vi.fn(),
  fetchExtractedText: vi.fn(),
  fetchDocumentBlob: vi.fn(),
  retryDocument: vi.fn(),
  deleteDocument: vi.fn(),
}));

const SAMPLE_DOCS = {
  items: [
    {
      id: "doc-1",
      workspace_id: "ws-1",
      workspace_name: "Engineering",
      uploaded_by: "user-1",
      owner_name: "Alice Johnson",
      owner_email: "alice@corp.com",
      title: "architecture",
      filename: "architecture.pdf",
      file_type: "pdf",
      mime_type: "application/pdf",
      content_hash: "abc123",
      status: "indexed",
      size_bytes: 20480,
      page_count: 2,
      created_at: "2026-12-09T10:00:00Z",
      updated_at: "2026-12-09T10:00:00Z",
    },
    {
      id: "doc-2",
      workspace_id: "ws-1",
      workspace_name: "Engineering",
      uploaded_by: "user-1",
      owner_name: "Alice Johnson",
      owner_email: "alice@corp.com",
      title: "broken",
      filename: "broken.txt",
      file_type: "txt",
      mime_type: "text/plain",
      content_hash: "def456",
      status: "failed",
      size_bytes: 512,
      page_count: 0,
      created_at: "2026-12-09T09:00:00Z",
      updated_at: "2026-12-09T09:00:00Z",
    },
  ],
  total: 2,
  page: 1,
  page_size: 8,
};

describe("DocumentLibraryPage", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    apiClient.listDocuments.mockResolvedValue(SAMPLE_DOCS);
  });

  it("renders status badges, details panel, extracted text, and PDF preview", async () => {
    apiClient.fetchExtractedText.mockResolvedValue({
      document_id: "doc-1",
      filename: "architecture.pdf",
      file_type: "pdf",
      page_count: 1,
      pages: [{ page: 1, section: "Page 1", text: "Extracted OpsPilot architecture text." }],
    });
    apiClient.fetchDocumentBlob.mockResolvedValue(new Blob(["%PDF-1.4"], { type: "application/pdf" }));
    globalThis.URL.createObjectURL = vi.fn(() => "blob:mock-pdf-url");
    globalThis.URL.revokeObjectURL = vi.fn();

    render(<DocumentLibraryPage token="jwt-1" workspaceId="ws-1" userRole="Admin" />);

    expect(await screen.findByText("architecture.pdf")).toBeInTheDocument();
    expect(screen.getAllByText("Indexed").length).toBeGreaterThanOrEqual(2);
    expect(screen.getAllByText("Failed").length).toBeGreaterThanOrEqual(2);

    // Open Details panel
    fireEvent.click(screen.getByText("architecture.pdf"));
    expect(screen.getByText("Alice Johnson (alice@corp.com)")).toBeInTheDocument();
    expect(screen.getByText("Engineering")).toBeInTheDocument();

    // Switch to Extracted Text tab
    fireEvent.click(screen.getByRole("button", { name: "Extracted Text" }));
    expect(await screen.findByText("Extracted OpsPilot architecture text.")).toBeInTheDocument();

    // Switch to PDF Preview tab
    fireEvent.click(screen.getByRole("button", { name: "PDF Preview" }));
    await waitFor(() => {
      expect(apiClient.fetchDocumentBlob).toHaveBeenCalledWith({
        token: "jwt-1",
        workspaceId: "ws-1",
        documentId: "doc-1",
        disposition: "inline",
      });
    });
    expect(await screen.findByTitle("PDF preview of architecture.pdf")).toBeInTheDocument();
  });
});
