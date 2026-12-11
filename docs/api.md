# OpsPilot API Reference (`/api/v1`)

Interactive OpenAPI/Swagger documentation is served at `GET /docs`.

| Domain | Endpoints | Auth & RBAC |
| :--- | :--- | :--- |
| **Health & System** | `GET /health`, `GET /health/db`, `GET /api/v1/system/info` | Public |
| **Auth** | `POST /api/v1/auth/register`, `/login`, `/refresh`, `/logout`, `GET /me` | Public / Bearer JWT |
| **Workspaces & Admin** | `GET/POST /api/v1/workspaces`, `POST /workspaces/{id}/members`, `GET /admin/audit-logs` | JWT + Admin/Manager |
| **Documents** | `POST /documents/upload`, `GET /documents`, `GET /documents/{id}`, `GET /documents/{id}/extracted-text`, `GET /documents/{id}/file`, `POST /documents/{id}/retry`, `POST /documents/{id}/reindex`, `DELETE /documents/{id}` | Workspace Member+ (`reindex`/`delete`: Manager+) |
| **NLP Lab** | `GET /nlp/concepts`, `POST /nlp/analyze`, `POST /nlp/similarity` | Bearer JWT |
| **Retrieval & Traces** | `POST /retrieval/search`, `GET /retrieval/traces/{trace_id}` | Workspace Member+ |
| **LangChain RAG Chat** | `GET/POST /conversations`, `GET/DELETE /conversations/{id}`, `POST /chat/query` (`stream=true` SSE), `POST /messages/{id}/feedback` | Workspace Member+ |
| **LangGraph, Tools & SQL** | `GET /tools`, `POST /tools/run`, `POST /workflows/agent-run`, `POST /sql/generate`, `POST /sql/execute`, `GET /workflows`, `GET /approvals`, `POST /approvals/{id}/decision` | Member+ (`approvals`: Manager+) |
| **Evaluations & Obs** | `GET/POST /evaluations/datasets`, `GET/POST /evaluations/runs`, `GET /observability/metrics` | Member+ (`datasets`/`runs` write: Manager+) |
