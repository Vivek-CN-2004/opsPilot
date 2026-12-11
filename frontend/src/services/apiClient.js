const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL || "").replace(/\/$/, "");

function authHeaders(token, workspaceId) {
  const headers = {};
  if (token) headers.Authorization = `Bearer ${token}`;
  if (workspaceId) headers["X-Workspace-ID"] = workspaceId;
  return headers;
}

async function requestJson(path, { method = "GET", body, headers = {}, acceptStatus = [], timeoutMs = 8000 } = {}) {
  const controller = new AbortController();
  const timeoutId = setTimeout(() => controller.abort(), timeoutMs);

  try {
    const isFormData = body instanceof FormData;
    const response = await fetch(`${API_BASE_URL}${path}`, {
      method,
      headers: {
        Accept: "application/json",
        ...(isFormData || !body ? {} : { "Content-Type": "application/json" }),
        ...headers,
      },
      body: isFormData ? body : body ? JSON.stringify(body) : undefined,
      signal: controller.signal,
    });

    if (response.status === 204) {
      return { status: 204, ok: true, data: null };
    }

    const data = await response.json().catch(() => null);
    if (!response.ok && !acceptStatus.includes(response.status)) {
      const detail = data?.error?.message || data?.detail || `HTTP ${response.status}`;
      throw new Error(detail);
    }
    return { status: response.status, ok: response.ok, data };
  } finally {
    clearTimeout(timeoutId);
  }
}

export async function fetchSystemSnapshot() {
  const [healthRes, infoRes] = await Promise.all([
    requestJson("/health"),
    requestJson("/api/v1/system/info"),
  ]);

  let dbHealth;
  try {
    const dbRes = await requestJson("/health/db", { acceptStatus: [503], timeoutMs: 5000 });
    dbHealth = dbRes.data;
  } catch {
    dbHealth = {
      status: "unhealthy",
      connected: false,
      pgvector_installed: false,
      latency_ms: null,
      detail: "Database health check timed out. Check DATABASE_URL and database status.",
    };
  }

  return {
    health: healthRes.data,
    dbHealth,
    systemInfo: infoRes.data,
  };
}

export async function registerUser({ email, fullName, password }) {
  const res = await requestJson("/api/v1/auth/register", {
    method: "POST",
    body: { email, full_name: fullName, password },
  });
  return res.data;
}

export async function loginUser({ email, password }) {
  const res = await requestJson("/api/v1/auth/login", {
    method: "POST",
    body: { email, password },
  });
  return res.data;
}

export async function fetchCurrentUser(token) {
  const res = await requestJson("/api/v1/auth/me", {
    headers: authHeaders(token),
  });
  return res.data;
}

export async function listDocuments({
  token,
  workspaceId,
  search = "",
  status = "",
  fileType = "",
  sortBy = "created_at",
  sortOrder = "desc",
  page = 1,
  pageSize = 8,
}) {
  const params = new URLSearchParams({
    sort_by: sortBy,
    sort_order: sortOrder,
    page: String(page),
    page_size: String(pageSize),
  });
  if (search.trim()) params.set("search", search.trim());
  if (status) params.set("status", status);
  if (fileType) params.set("file_type", fileType);

  const res = await requestJson(`/api/v1/documents?${params.toString()}`, {
    headers: authHeaders(token, workspaceId),
  });
  return res.data;
}

export async function uploadDocument({ token, workspaceId, file }) {
  const formData = new FormData();
  formData.append("file", file);
  const res = await requestJson("/api/v1/documents/upload", {
    method: "POST",
    headers: authHeaders(token, workspaceId),
    body: formData,
    timeoutMs: 30000,
  });
  return res.data;
}

export async function fetchExtractedText({ token, workspaceId, documentId }) {
  const res = await requestJson(`/api/v1/documents/${documentId}/extracted-text`, {
    headers: authHeaders(token, workspaceId),
  });
  return res.data;
}

export async function fetchDocumentBlob({ token, workspaceId, documentId, disposition = "inline" }) {
  const response = await fetch(
    `${API_BASE_URL}/api/v1/documents/${documentId}/file?disposition=${disposition}`,
    { headers: authHeaders(token, workspaceId) }
  );
  if (!response.ok) {
    const err = await response.json().catch(() => null);
    throw new Error(err?.error?.message || `Failed to load document (${response.status})`);
  }
  return response.blob();
}

export async function retryDocument({ token, workspaceId, documentId }) {
  const res = await requestJson(`/api/v1/documents/${documentId}/retry`, {
    method: "POST",
    headers: authHeaders(token, workspaceId),
  });
  return res.data;
}

export async function deleteDocument({ token, workspaceId, documentId }) {
  await requestJson(`/api/v1/documents/${documentId}`, {
    method: "DELETE",
    headers: authHeaders(token, workspaceId),
  });
}

export async function searchRetrieval({ token, workspaceId, query, mode = "hybrid_rerank", fileType = "", topK = 5 }) {
  const res = await requestJson("/api/v1/retrieval/search", {
    method: "POST",
    headers: authHeaders(token, workspaceId),
    body: { query, mode, top_k: topK, file_type: fileType || null },
  });
  return res.data;
}

export async function listConversations({ token, workspaceId }) {
  const res = await requestJson("/api/v1/conversations", { headers: authHeaders(token, workspaceId) });
  return res.data;
}

export async function getConversationDetail({ token, workspaceId, conversationId }) {
  const res = await requestJson(`/api/v1/conversations/${conversationId}`, {
    headers: authHeaders(token, workspaceId),
  });
  return res.data;
}

export async function deleteConversation({ token, workspaceId, conversationId }) {
  await requestJson(`/api/v1/conversations/${conversationId}`, {
    method: "DELETE",
    headers: authHeaders(token, workspaceId),
  });
}

export async function runChatQuery({ token, workspaceId, query, conversationId = null, fileType = "" }) {
  const res = await requestJson("/api/v1/chat/query", {
    method: "POST",
    headers: authHeaders(token, workspaceId),
    body: {
      query,
      conversation_id: conversationId,
      file_type: fileType || null,
      stream: false,
    },
    timeoutMs: 30000,
  });
  return res.data;
}

export async function streamChatQuery({
  token,
  workspaceId,
  query,
  conversationId = null,
  fileType = "",
  onToken,
  onCitations,
  onDone,
}) {
  const response = await fetch(`${API_BASE_URL}/api/v1/chat/query`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      Accept: "text/event-stream",
      ...authHeaders(token, workspaceId),
    },
    body: JSON.stringify({
      query,
      conversation_id: conversationId,
      file_type: fileType || null,
      stream: true,
    }),
  });

  if (!response.ok || !response.body) {
    const err = await response.json().catch(() => null);
    throw new Error(err?.error?.message || `Chat stream failed (${response.status})`);
  }

  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";

  while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    const parts = buffer.split("\n\n");
    buffer = parts.pop() || "";

    for (const part of parts) {
      const line = part
        .split("\n")
        .find((l) => l.startsWith("data: "));
      if (!line) continue;
      const evt = JSON.parse(line.slice(6));
      if (evt.type === "token" && onToken) onToken(evt.delta || "");
      if (evt.type === "citations" && onCitations) onCitations(evt.citations || []);
      if (evt.type === "done" && onDone) onDone(evt);
    }
  }
}

export async function submitMessageFeedback({ token, workspaceId, messageId, rating, comment = "" }) {
  const res = await requestJson(`/api/v1/messages/${messageId}/feedback`, {
    method: "POST",
    headers: authHeaders(token, workspaceId),
    body: { rating, comment: comment || null },
  });
  return res.data;
}

export async function generateSql({ token, workspaceId, question }) {
  const res = await requestJson("/api/v1/sql/generate", {
    method: "POST",
    headers: authHeaders(token, workspaceId),
    body: { question },
  });
  return res.data;
}

export async function executeSql({ token, workspaceId, sql }) {
  const res = await requestJson("/api/v1/sql/execute", {
    method: "POST",
    headers: authHeaders(token, workspaceId),
    body: { sql },
  });
  return res.data;
}

export async function listWorkflows({ token, workspaceId }) {
  const res = await requestJson("/api/v1/workflows", { headers: authHeaders(token, workspaceId) });
  return res.data;
}

export async function runAllowlistedTool({ token, workspaceId, toolName, argumentsObj = {} }) {
  const res = await requestJson("/api/v1/tools/run", {
    method: "POST",
    headers: authHeaders(token, workspaceId),
    body: { tool_name: toolName, arguments: argumentsObj },
  });
  return res.data;
}

export async function runLangGraphAgent({ token, workspaceId, query, reportTitle, publishExternal }) {
  const res = await requestJson("/api/v1/workflows/agent-run", {
    method: "POST",
    headers: authHeaders(token, workspaceId),
    body: {
      query,
      report_title: reportTitle,
      publish_external: publishExternal,
    },
    timeoutMs: 30000,
  });
  return res.data;
}

export async function listApprovals({ token, workspaceId }) {
  const res = await requestJson("/api/v1/approvals", { headers: authHeaders(token, workspaceId) });
  return res.data;
}

export async function decideApproval({ token, workspaceId, approvalId, decision, reason = "" }) {
  const res = await requestJson(`/api/v1/approvals/${approvalId}/decision`, {
    method: "POST",
    headers: authHeaders(token, workspaceId),
    body: { decision, reason: reason || null },
  });
  return res.data;
}

export async function listEvalDatasets({ token, workspaceId }) {
  const res = await requestJson("/api/v1/evaluations/datasets", {
    headers: authHeaders(token, workspaceId),
  });
  return res.data;
}

export async function createEvalDataset({ token, workspaceId, payload }) {
  const res = await requestJson("/api/v1/evaluations/datasets", {
    method: "POST",
    headers: authHeaders(token, workspaceId),
    body: payload,
  });
  return res.data;
}

export async function runEvalBenchmark({ token, workspaceId, datasetId, retrievalMode }) {
  const res = await requestJson("/api/v1/evaluations/runs", {
    method: "POST",
    headers: authHeaders(token, workspaceId),
    body: { dataset_id: datasetId, retrieval_mode: retrievalMode, top_k: 3, min_score: 0.15 },
    timeoutMs: 30000,
  });
  return res.data;
}

export async function listEvalRuns({ token, workspaceId }) {
  const res = await requestJson("/api/v1/evaluations/runs", {
    headers: authHeaders(token, workspaceId),
  });
  return res.data;
}

export async function analyzeNlp({ token, text }) {
  const res = await requestJson("/api/v1/nlp/analyze", {
    method: "POST",
    headers: authHeaders(token),
    body: { text },
  });
  return res.data;
}

export async function listAuditLogs({ token, workspaceId }) {
  const res = await requestJson("/api/v1/admin/audit-logs", {
    headers: authHeaders(token, workspaceId),
  });
  return res.data;
}

export async function addWorkspaceMember({ token, workspaceId, email, roleName }) {
  const res = await requestJson(`/api/v1/workspaces/${workspaceId}/members`, {
    method: "POST",
    headers: authHeaders(token, workspaceId),
    body: { email, role_name: roleName },
  });
  return res.data;
}
