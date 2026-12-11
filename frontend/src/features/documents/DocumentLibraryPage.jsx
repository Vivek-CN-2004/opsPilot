import { useCallback, useEffect, useState } from "react";
import {
  ChevronLeft,
  ChevronRight,
  Download,
  Eye,
  FileText,
  RefreshCw,
  Search,
  Trash2,
  UploadCloud,
  X,
} from "lucide-react";

import { StatusBadge } from "../../components/StatusBadge";
import {
  deleteDocument,
  fetchDocumentBlob,
  fetchExtractedText,
  listDocuments,
  retryDocument,
  uploadDocument,
} from "../../services/apiClient";

const STATUS_META = {
  uploaded: { label: "Uploaded", tone: "neutral" },
  queued: { label: "Queued", tone: "neutral" },
  processing: { label: "Processing", tone: "warning" },
  indexed: { label: "Indexed", tone: "healthy" },
  failed: { label: "Failed", tone: "danger" },
};

function formatBytes(bytes) {
  if (!bytes && bytes !== 0) return "-";
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}

export function DocumentLibraryPage({ token, workspaceId, userRole }) {
  const [data, setData] = useState({ items: [], total: 0, page: 1, page_size: 8 });
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [uploading, setUploading] = useState(false);
  const [uploadNotice, setUploadNotice] = useState("");
  const [dragActive, setDragActive] = useState(false);

  const [search, setSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [fileTypeFilter, setFileTypeFilter] = useState("");
  const [sortBy, setSortBy] = useState("created_at");
  const [sortOrder, setSortOrder] = useState("desc");
  const [page, setPage] = useState(1);

  const [selectedDoc, setSelectedDoc] = useState(null);
  const [detailTab, setDetailTab] = useState("details");
  const [extracted, setExtracted] = useState(null);
  const [extractedLoading, setExtractedLoading] = useState(false);
  const [pdfPreviewUrl, setPdfPreviewUrl] = useState("");
  const [previewLoading, setPreviewLoading] = useState(false);
  const [previewError, setPreviewError] = useState("");

  const loadDocuments = useCallback(async () => {
    if (!token || !workspaceId) return;
    setLoading(true);
    setError("");
    try {
      const res = await listDocuments({
        token,
        workspaceId,
        search,
        status: statusFilter,
        fileType: fileTypeFilter,
        sortBy,
        sortOrder,
        page,
        pageSize: 8,
      });
      setData(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load documents.");
    } finally {
      setLoading(false);
    }
  }, [token, workspaceId, search, statusFilter, fileTypeFilter, sortBy, sortOrder, page]);

  useEffect(() => {
    loadDocuments();
  }, [loadDocuments]);

  useEffect(() => {
    return () => {
      if (pdfPreviewUrl) URL.revokeObjectURL(pdfPreviewUrl);
    };
  }, [pdfPreviewUrl]);

  async function handleFiles(fileList) {
    const file = fileList?.[0];
    if (!file) return;
    setUploading(true);
    setUploadNotice("");
    setError("");
    try {
      const created = await uploadDocument({ token, workspaceId, file });
      setUploadNotice(
        created.deduplicated
          ? `"${created.filename}" already exists in this workspace (deduplicated).`
          : `"${created.filename}" uploaded and ${created.status}.`
      );
      setPage(1);
      await loadDocuments();
      setSelectedDoc(created);
      setDetailTab("details");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Upload failed.");
    } finally {
      setUploading(false);
    }
  }

  async function openDocument(doc, initialTab = "details") {
    if (pdfPreviewUrl) {
      URL.revokeObjectURL(pdfPreviewUrl);
      setPdfPreviewUrl("");
    }
    setSelectedDoc(doc);
    setDetailTab(initialTab);
    setExtracted(null);
    setPreviewError("");

    if (initialTab === "extracted") {
      await loadExtractedText(doc.id);
    } else if (initialTab === "preview" && doc.file_type === "pdf") {
      await loadPdfPreview(doc.id);
    }
  }

  async function loadExtractedText(docId) {
    setExtractedLoading(true);
    try {
      const res = await fetchExtractedText({ token, workspaceId, documentId: docId });
      setExtracted(res);
    } catch (err) {
      setPreviewError(err instanceof Error ? err.message : "Failed to load extracted text.");
    } finally {
      setExtractedLoading(false);
    }
  }

  async function loadPdfPreview(docId) {
    setPreviewLoading(true);
    setPreviewError("");
    try {
      const blob = await fetchDocumentBlob({
        token,
        workspaceId,
        documentId: docId,
        disposition: "inline",
      });
      const url = URL.createObjectURL(blob);
      setPdfPreviewUrl((prev) => {
        if (prev) URL.revokeObjectURL(prev);
        return url;
      });
    } catch (err) {
      setPreviewError(err instanceof Error ? err.message : "Failed to preview PDF.");
    } finally {
      setPreviewLoading(false);
    }
  }

  async function handleDownload(doc) {
    try {
      const blob = await fetchDocumentBlob({
        token,
        workspaceId,
        documentId: doc.id,
        disposition: "attachment",
      });
      const url = URL.createObjectURL(blob);
      const link = document.createElement("a");
      link.href = url;
      link.download = doc.filename;
      document.body.appendChild(link);
      link.click();
      link.remove();
      URL.revokeObjectURL(url);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Download failed.");
    }
  }

  async function handleRetry(docId) {
    try {
      const updated = await retryDocument({ token, workspaceId, documentId: docId });
      await loadDocuments();
      if (selectedDoc?.id === docId) setSelectedDoc(updated);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Retry failed.");
    }
  }

  async function handleDelete(docId) {
    try {
      await deleteDocument({ token, workspaceId, documentId: docId });
      if (selectedDoc?.id === docId) setSelectedDoc(null);
      await loadDocuments();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Delete failed.");
    }
  }

  const totalPages = Math.max(1, Math.ceil(data.total / data.page_size));

  return (
    <div className="space-y-6">
      <section
        onDragOver={(e) => {
          e.preventDefault();
          setDragActive(true);
        }}
        onDragLeave={() => setDragActive(false)}
        onDrop={(e) => {
          e.preventDefault();
          setDragActive(false);
          handleFiles(e.dataTransfer.files);
        }}
        className={`rounded-xl border-2 border-dashed p-6 text-center transition ${
          dragActive
            ? "border-emerald-500 bg-emerald-50/70"
            : "border-slate-300 bg-white hover:border-slate-400"
        }`}
      >
        <UploadCloud className="mx-auto h-8 w-8 text-slate-400" aria-hidden="true" />
        <p className="mt-2 text-sm font-medium text-slate-800">
          Drag &amp; drop PDF, DOCX, or TXT files here
        </p>
        <p className="mt-1 text-xs text-slate-500">
          Validated by extension, MIME type, size limit, and file signature
        </p>
        <label className="mt-3 inline-flex cursor-pointer items-center gap-2 rounded-lg bg-slate-900 px-4 py-2 text-xs font-medium text-white hover:bg-slate-800">
          <span>{uploading ? "Uploading & Extracting..." : "Select File"}</span>
          <input
            type="file"
            accept=".pdf,.docx,.txt"
            disabled={uploading}
            onChange={(e) => handleFiles(e.target.files)}
            className="hidden"
          />
        </label>
      </section>

      {uploadNotice && (
        <div className="rounded-lg border border-emerald-200 bg-emerald-50 px-4 py-2.5 text-xs text-emerald-800">
          {uploadNotice}
        </div>
      )}
      {error && (
        <div className="rounded-lg border border-rose-200 bg-rose-50 px-4 py-2.5 text-xs text-rose-700">
          {error}
        </div>
      )}

      <section className="rounded-xl border border-slate-200 bg-white p-4 shadow-xs">
        <div className="flex flex-wrap items-center gap-3">
          <div className="relative min-w-[200px] flex-1">
            <Search className="pointer-events-none absolute top-2.5 left-3 h-4 w-4 text-slate-400" />
            <input
              type="text"
              value={search}
              onChange={(e) => {
                setSearch(e.target.value);
                setPage(1);
              }}
              placeholder="Search documents by filename or title..."
              className="w-full rounded-lg border border-slate-200 py-1.5 pr-3 pl-9 text-sm focus:border-emerald-500 focus:outline-none"
            />
          </div>

          <select
            aria-label="Filter by status"
            value={statusFilter}
            onChange={(e) => {
              setStatusFilter(e.target.value);
              setPage(1);
            }}
            className="rounded-lg border border-slate-200 px-3 py-1.5 text-xs text-slate-700"
          >
            <option value="">All Statuses</option>
            <option value="uploaded">Uploaded</option>
            <option value="processing">Processing</option>
            <option value="indexed">Indexed</option>
            <option value="failed">Failed</option>
          </select>

          <select
            aria-label="Filter by file type"
            value={fileTypeFilter}
            onChange={(e) => {
              setFileTypeFilter(e.target.value);
              setPage(1);
            }}
            className="rounded-lg border border-slate-200 px-3 py-1.5 text-xs text-slate-700"
          >
            <option value="">All Types</option>
            <option value="pdf">PDF</option>
            <option value="docx">DOCX</option>
            <option value="txt">TXT</option>
          </select>

          <select
            aria-label="Sort documents"
            value={`${sortBy}:${sortOrder}`}
            onChange={(e) => {
              const [col, ord] = e.target.value.split(":");
              setSortBy(col);
              setSortOrder(ord);
              setPage(1);
            }}
            className="rounded-lg border border-slate-200 px-3 py-1.5 text-xs text-slate-700"
          >
            <option value="created_at:desc">Newest First</option>
            <option value="created_at:asc">Oldest First</option>
            <option value="filename:asc">Filename (A–Z)</option>
            <option value="size_bytes:desc">Largest First</option>
          </select>
        </div>

        <div className="mt-4 overflow-x-auto">
          {loading ? (
            <div className="py-8 text-center text-xs text-slate-500">Loading documents...</div>
          ) : data.items.length === 0 ? (
            <div className="py-8 text-center text-xs text-slate-500">
              No documents match the current workspace filters.
            </div>
          ) : (
            <table className="w-full text-left text-xs">
              <thead className="border-b border-slate-200 text-slate-500">
                <tr>
                  <th className="py-2.5 pr-3 font-medium">Document</th>
                  <th className="py-2.5 px-3 font-medium">Type</th>
                  <th className="py-2.5 px-3 font-medium">Size</th>
                  <th className="py-2.5 px-3 font-medium">Status</th>
                  <th className="py-2.5 px-3 font-medium">Uploaded</th>
                  <th className="py-2.5 pl-3 text-right font-medium">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {data.items.map((doc) => {
                  const statusInfo = STATUS_META[doc.status] || {
                    label: doc.status,
                    tone: "neutral",
                  };
                  return (
                    <tr key={doc.id} className="hover:bg-slate-50">
                      <td className="py-3 pr-3">
                        <button
                          type="button"
                          onClick={() => openDocument(doc, "details")}
                          className="flex items-center gap-2 font-medium text-slate-900 hover:text-emerald-700"
                        >
                          <FileText className="h-4 w-4 text-slate-400" aria-hidden="true" />
                          <span>{doc.filename}</span>
                        </button>
                      </td>
                      <td className="py-3 px-3 uppercase text-slate-600">{doc.file_type}</td>
                      <td className="py-3 px-3 text-slate-600">{formatBytes(doc.size_bytes)}</td>
                      <td className="py-3 px-3">
                        <StatusBadge tone={statusInfo.tone}>{statusInfo.label}</StatusBadge>
                      </td>
                      <td className="py-3 px-3 text-slate-500">
                        {new Date(doc.created_at).toLocaleDateString()}
                      </td>
                      <td className="py-3 pl-3">
                        <div className="flex items-center justify-end gap-1.5">
                          <button
                            type="button"
                            onClick={() =>
                              openDocument(doc, doc.file_type === "pdf" ? "preview" : "extracted")
                            }
                            className="rounded border border-slate-200 p-1 text-slate-600 hover:bg-slate-100"
                            title="Preview / Inspect"
                            aria-label={`Inspect ${doc.filename}`}
                          >
                            <Eye className="h-3.5 w-3.5" />
                          </button>
                          <button
                            type="button"
                            onClick={() => handleDownload(doc)}
                            className="rounded border border-slate-200 p-1 text-slate-600 hover:bg-slate-100"
                            title="Download"
                            aria-label={`Download ${doc.filename}`}
                          >
                            <Download className="h-3.5 w-3.5" />
                          </button>
                          {doc.status === "failed" && (
                            <button
                              type="button"
                              onClick={() => handleRetry(doc.id)}
                              className="rounded border border-amber-200 p-1 text-amber-700 hover:bg-amber-50"
                              title="Retry ingestion"
                              aria-label={`Retry ${doc.filename}`}
                            >
                              <RefreshCw className="h-3.5 w-3.5" />
                            </button>
                          )}
                          {(userRole === "Admin" || userRole === "Manager") && (
                            <button
                              type="button"
                              onClick={() => handleDelete(doc.id)}
                              className="rounded border border-rose-200 p-1 text-rose-600 hover:bg-rose-50"
                              title="Delete"
                              aria-label={`Delete ${doc.filename}`}
                            >
                              <Trash2 className="h-3.5 w-3.5" />
                            </button>
                          )}
                        </div>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          )}
        </div>

        <div className="mt-4 flex items-center justify-between border-t border-slate-100 pt-3 text-xs text-slate-500">
          <span>
            Showing page {data.page} of {totalPages} ({data.total} total)
          </span>
          <div className="flex items-center gap-2">
            <button
              type="button"
              disabled={page <= 1}
              onClick={() => setPage((p) => Math.max(1, p - 1))}
              className="inline-flex items-center gap-1 rounded border border-slate-200 px-2.5 py-1 hover:bg-slate-50 disabled:opacity-50"
            >
              <ChevronLeft className="h-3.5 w-3.5" />
              Previous
            </button>
            <button
              type="button"
              disabled={page >= totalPages}
              onClick={() => setPage((p) => p + 1)}
              className="inline-flex items-center gap-1 rounded border border-slate-200 px-2.5 py-1 hover:bg-slate-50 disabled:opacity-50"
            >
              Next
              <ChevronRight className="h-3.5 w-3.5" />
            </button>
          </div>
        </div>
      </section>

      {selectedDoc && (
        <section
          aria-label="Document details panel"
          className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs"
        >
          <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-200 pb-3">
            <div>
              <h2 className="text-sm font-semibold text-slate-900">{selectedDoc.filename}</h2>
              <p className="text-xs text-slate-500">
                Workspace: {selectedDoc.workspace_name} • Owner: {selectedDoc.owner_name}
              </p>
            </div>
            <button
              type="button"
              onClick={() => setSelectedDoc(null)}
              className="rounded-md p-1 text-slate-400 hover:bg-slate-100 hover:text-slate-700"
              aria-label="Close details panel"
            >
              <X className="h-4 w-4" />
            </button>
          </div>

          <div className="mt-3 flex flex-wrap gap-2 border-b border-slate-100 pb-3">
            <button
              type="button"
              onClick={() => setDetailTab("details")}
              className={`rounded-lg px-3 py-1.5 text-xs font-medium ${
                detailTab === "details"
                  ? "bg-slate-900 text-white"
                  : "bg-slate-100 text-slate-700 hover:bg-slate-200"
              }`}
            >
              Details
            </button>
            <button
              type="button"
              onClick={() => {
                setDetailTab("extracted");
                if (!extracted) loadExtractedText(selectedDoc.id);
              }}
              className={`rounded-lg px-3 py-1.5 text-xs font-medium ${
                detailTab === "extracted"
                  ? "bg-slate-900 text-white"
                  : "bg-slate-100 text-slate-700 hover:bg-slate-200"
              }`}
            >
              Extracted Text
            </button>
            {selectedDoc.file_type === "pdf" && (
              <button
                type="button"
                onClick={() => {
                  setDetailTab("preview");
                  if (!pdfPreviewUrl) loadPdfPreview(selectedDoc.id);
                }}
                className={`rounded-lg px-3 py-1.5 text-xs font-medium ${
                  detailTab === "preview"
                    ? "bg-slate-900 text-white"
                    : "bg-slate-100 text-slate-700 hover:bg-slate-200"
                }`}
              >
                PDF Preview
              </button>
            )}
          </div>

          {detailTab === "details" && (
            <dl className="mt-4 grid gap-3 text-xs sm:grid-cols-2 lg:grid-cols-3">
              <div className="rounded-lg bg-slate-50 p-3">
                <dt className="text-slate-500">Filename</dt>
                <dd className="mt-1 font-medium text-slate-900">{selectedDoc.filename}</dd>
              </div>
              <div className="rounded-lg bg-slate-50 p-3">
                <dt className="text-slate-500">File Type</dt>
                <dd className="mt-1 font-medium uppercase text-slate-900">
                  {selectedDoc.file_type}
                </dd>
              </div>
              <div className="rounded-lg bg-slate-50 p-3">
                <dt className="text-slate-500">File Size</dt>
                <dd className="mt-1 font-medium text-slate-900">
                  {formatBytes(selectedDoc.size_bytes)}
                </dd>
              </div>
              <div className="rounded-lg bg-slate-50 p-3">
                <dt className="text-slate-500">Upload Date</dt>
                <dd className="mt-1 font-medium text-slate-900">
                  {new Date(selectedDoc.created_at).toLocaleString()}
                </dd>
              </div>
              <div className="rounded-lg bg-slate-50 p-3">
                <dt className="text-slate-500">Owner</dt>
                <dd className="mt-1 font-medium text-slate-900">
                  {selectedDoc.owner_name} ({selectedDoc.owner_email})
                </dd>
              </div>
              <div className="rounded-lg bg-slate-50 p-3">
                <dt className="text-slate-500">Workspace</dt>
                <dd className="mt-1 font-medium text-slate-900">{selectedDoc.workspace_name}</dd>
              </div>
            </dl>
          )}

          {detailTab === "extracted" && (
            <div className="mt-4 space-y-3">
              {extractedLoading ? (
                <p className="text-xs text-slate-500">Loading extracted text...</p>
              ) : extracted?.pages?.length ? (
                extracted.pages.map((p) => (
                  <div key={p.page} className="rounded-lg border border-slate-200 bg-slate-50 p-3">
                    <p className="text-[11px] font-semibold uppercase tracking-wide text-slate-500">
                      {p.section || `Page ${p.page}`}
                    </p>
                    <pre className="mt-1.5 whitespace-pre-wrap text-xs text-slate-800">
                      {p.text || "(No extractable text on this page)"}
                    </pre>
                  </div>
                ))
              ) : (
                <p className="text-xs text-slate-500">No extracted text available.</p>
              )}
            </div>
          )}

          {detailTab === "preview" && (
            <div className="mt-4">
              {previewLoading ? (
                <p className="text-xs text-slate-500">Loading secure PDF preview...</p>
              ) : previewError ? (
                <p className="text-xs text-rose-600">{previewError}</p>
              ) : pdfPreviewUrl ? (
                <iframe
                  title={`PDF preview of ${selectedDoc.filename}`}
                  src={pdfPreviewUrl}
                  className="h-[520px] w-full rounded-lg border border-slate-200"
                />
              ) : null}
            </div>
          )}
        </section>
      )}
    </div>
  );
}
