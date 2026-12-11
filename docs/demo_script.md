# OpsPilot Portfolio Demo Script & Verified Resume Bullets

## 5-Minute Live Demo Flow
1. **System Health (`Overview`):** Show `/health` (`200 OK`), `/health/db` (`pgvector` enabled), and active provider config.
2. **Auth & Document Ingestion (`Documents`):** Register/login, upload a PDF and TXT file, inspect the **Document Details** panel, **Extracted Text** tab, and in-app **PDF Preview**.
3. **Grounded Q&A & Refusal (`Knowledge RAG` & `AI Chat`):** Ask a question answered by the uploaded PDF (verify `[C1]` citation) and an out-of-scope question (verify safe insufficient-evidence refusal).
4. **Retrieval Inspector (`Retrieval Inspector`):** Compare `vector` vs. `hybrid_rerank` on an exact code/ID query and show rank changes + selection reasoning.
5. **Read-Only SQL & Human Approval (`SQL Assistant` & `Workflows`):** Generate and run a read-only query, trigger `generate_report` with external publish approval, and approve it as `Admin`.

## Resume Bullets (Strictly Verified Capabilities)
- Built **OpsPilot**, a multi-tenant enterprise AI knowledge & workflow platform in **Python (FastAPI, SQLAlchemy 2.x, Alembic)**, **PostgreSQL + pgvector**, and **React + Tailwind CSS** with Argon2/JWT authentication and workspace-scoped RBAC.
- Engineered an idempotent **PDF/DOCX/TXT ingestion pipeline** (`PyMuPDF`, `python-docx`, SHA-256 deduplication, magic-byte validation) and **hybrid RRF + reranking retrieval** with verifiable `[C#]` source citations and unanswerable-query refusal.
- Implemented a **read-only NL-to-SQL Assistant** (AST/keyword validator, allowlisted tables, `LIMIT` caps), an allowlisted tool registry with **human-in-the-loop approval gates**, and a versioned RAG evaluation harness verified by automated `pytest` and `Vitest` suites.
