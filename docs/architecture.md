# OpsPilot Architecture & Threat Model

## System Overview
OpsPilot is built as a **layered modular monolith** combining FastAPI, **LangChain**, **LangGraph**, **Google Gemini**, PostgreSQL + `pgvector`, and a 10-screen React + Tailwind CSS SPA.

```mermaid
flowchart TB
    Browser["React + Tailwind SPA"] -->|REST + SSE| API["FastAPI Gateway (JWT, RBAC, Rate Limit)"]
    API --> Docs["Document Ingestion (PyMuPDF, python-docx, SHA-256)"]
    Docs --> Split["LangChain RecursiveCharacterTextSplitter + Embeddings"]
    API --> Ret["Hybrid Retrieval Service (pgvector Cosine + RRF + Reranker)"]
    API --> RAG["LangChain LCEL RAG Chain + Verified Citation Mapper"]
    API --> Agent["LangGraph StateGraph Agent (Retrieve -> Synthesize -> Approval Gate)"]
    API --> Tools["Allowlisted Tools & Read-Only SQL Validator"]
    Docs --> Storage["Workspace-Isolated File Storage"]
    Split --> PG[("PostgreSQL + pgvector")]
    Ret --> PG
    Tools --> PG
    RAG --> LLM["HostedGeminiLLMProvider (ChatGoogleGenerativeAI) / Ollama / Fallback"]
    Agent --> RAG
```

## Security & Threat Mitigations
- **Cross-Tenant Isolation:** Every query and file stream enforces `X-Workspace-ID` membership verified against `workspace_memberships`.
- **Prompt Injection Defense:** Retrieved chunks are wrapped in `<document_chunk>` data fences inside LangChain `ChatPromptTemplate`, and `[C#]` citations are deterministically validated against the retrieved set.
- **Upload Validation:** Extension, MIME type, byte size, filename sanitization, and magic-byte signatures (`%PDF-`, `PK\x03\x04`, UTF-8) block spoofed payloads.
- **SQL Safety:** NL-to-SQL allows only single `SELECT` queries over `biz_customers` and `biz_invoices` rewritten as workspace-scoped subqueries, blocks DDL/DML/comments/stacked statements, and caps `LIMIT <= 100`.
- **Human Approval Gate:** External report publishing in both allowlisted tools and the **LangGraph** workflow pauses in `approval_requests` until reviewed by a `Manager` or `Admin`.
