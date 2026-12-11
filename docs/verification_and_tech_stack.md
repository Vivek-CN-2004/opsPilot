# OpsPilot — Implementation Verification & Technology Stack

This document records the complete OpsPilot platform implementation (Phases 0–10 + LangChain, LangGraph & Gemini integration) and observed verification results.

---

## 1. Implemented Architecture & Modules

- **Phase 0–1 (Foundation):** Modular monolith (`backend/`, `frontend/`, `infra/`), Pydantic Settings, structured JSON logs with `X-Request-ID`, SQLAlchemy 2.x + Alembic, `/health` & `/health/db`, React + Tailwind shell.
- **Phase 2 (Identity & RBAC):** Argon2 password hashing (`pwdlib`), JWT access/refresh tokens (`pyjwt`), workspace isolation (`X-Workspace-ID`), `Admin`/`Manager`/`Member` RBAC, and `audit_events`.
- **Phase 3 (Document Pipeline & UI):** Secure `PDF`/`DOCX`/`TXT` upload, magic-byte/MIME/size validation, SHA-256 deduplication, `pymupdf` & `python-docx` extraction, search/filter/sort/pagination, details panel, extracted text tab, and workspace-gated PDF preview.
- **Phase 4 (NLP Foundations Lab):** Normalization, tokenization, stopwords, stemming, lemmatization, POS tagging, pattern NER, Bag of Words, TF-IDF cosine similarity (`/api/v1/nlp/*`).
- **Phase 5 (LangChain Chunking, Embeddings & pgvector):** `RecursiveCharacterTextSplitter` (`langchain-text-splitters`), `EmbeddingProvider` (`local_hash`, `ollama`, `sentence_transformers`), `DocumentChunk` with `pgvector` `Vector(384)` + HNSW cosine index.
- **Phase 6 (LangChain RAG Chatbot & Gemini):** `ChatGoogleGenerativeAI` (`langchain-google-genai`, reading `GEMINI_API_KEY`/`HOSTED_LLM_API_KEY`), `ChatPromptTemplate` LCEL chain (`langchain-core`), live SSE token streaming, verified `[C#]` citations, prompt-injection defense, and unanswerable refusal.
- **Phase 7 (Hybrid Search, Reranking & Evaluation):** Hybrid RRF + reranking, `RetrievalTrace`, and versioned evaluation benchmarks (`vector` vs. `hybrid_rerank`).
- **Phase 8 (Tools, Read-Only SQL & LangGraph Agent):** Typed allowlisted tool registry, read-only `SELECT` SQL validator scoped to `workspace_id`, and stateful **LangGraph** (`StateGraph`) report agent with conditional human approval gating (`approval_requests`).
- **Phase 9–10 (Full UI & Hardening):** All 10 responsive screens, sliding-window rate limiting (`429`), security headers, workspace observability metrics (`/api/v1/observability/metrics`), and portfolio documentation (`docs/`).

---

## 2. Technologies & Versions Observed

| Layer | Technology | Observed Version |
| :--- | :--- | :--- |
| **Backend Runtime** | Python | `3.13.14` (`backend/.venv`) |
| **API & Validation** | FastAPI + Uvicorn + Pydantic | `fastapi 0.165.0`, `uvicorn 0.55.0`, `pydantic 2.14.4` |
| **Database & Vector** | SQLAlchemy + Alembic + psycopg + pgvector | `sqlalchemy 2.1.9`, `alembic 1.20.1`, `psycopg 3.3.9`, `pgvector 0.5.1` |
| **LLM & Agent Stack** | LangChain + LangGraph + Gemini | `langchain-core 1.9.4`, `langchain-text-splitters 1.2.0`, `langchain-google-genai 4.6.0`, `langgraph 1.3.2` |
| **Auth & Security** | PyJWT + pwdlib (Argon2) | `pyjwt 2.15.1`, `pwdlib 0.4.2`, `argon2-cffi 25.1.0` |
| **Document Parsing** | PyMuPDF + python-docx | `pymupdf 2.2`, `python-docx 1.2.0` |
| **Frontend** | React + Vite + Tailwind CSS + Vitest | `react ^19.0.0`, `vite 7.3.8`, `tailwindcss ^4.0.0`, `vitest 3.2.7` |
