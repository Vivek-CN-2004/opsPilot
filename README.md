# OpsPilot — Enterprise AI Intelligence & Automation Platform

OpsPilot is a portfolio-ready, multi-tenant enterprise AI chatbot, semantic RAG workspace, read-only SQL assistant, and human-approved workflow platform built with **FastAPI**, **LangChain**, **LangGraph**, **Google Gemini**, **PostgreSQL + pgvector**, and **React + Tailwind CSS**.

## Implemented Features (Phases 0–10 + LangChain / LangGraph / Gemini)
- **Identity, RBAC & Multi-Tenancy:** Argon2 password hashing, JWT access/refresh tokens, `Admin`/`Manager`/`Member` roles enforced in backend dependencies, workspace isolation (`X-Workspace-ID`), and `audit_events`.
- **Secure Document Ingestion & Preview:** PDF (`PyMuPDF`), DOCX (`python-docx`), and TXT extraction; magic-byte/MIME/size validation; SHA-256 deduplication; retryable states (`uploaded`, `processing`, `indexed`, `failed`); search/filter/sort/pagination; extracted text inspection; and workspace-gated in-app PDF preview.
- **LangChain Text Splitting & Vector Indexing:** `RecursiveCharacterTextSplitter` (`langchain-text-splitters`) + configurable `EmbeddingProvider` (`local_hash`, `ollama`, `sentence_transformers`) stored in `pgvector` HNSW cosine indexes.
- **LangChain + Gemini Streaming AI Chatbot:** `ChatPromptTemplate` + `RunnableLambda` / `RunnableGenerator` LCEL pipelines wired to **Google Gemini** (`ChatGoogleGenerativeAI` via `GEMINI_API_KEY` / `HOSTED_LLM_API_KEY`, defaulting to `LLM_PROVIDER=auto`), Ollama, or grounded fallback; live SSE token streaming; verified `[C#]` citations; prompt-injection defense; and safe refusal on unanswerable queries.
- **LangGraph Stateful Agent & Human Approval Gate:** Multi-step **LangGraph** (`StateGraph`) workflow (`retrieve_context -> synthesize_report -> create_approval_gate / complete_workflow`) at `POST /api/v1/workflows/agent-run`, plus allowlisted tools and read-only `SELECT` SQL validator over allowlisted `biz_*` tables.
- **Observability, Hardening & Evaluation:** Structured JSON logs with `X-Request-ID`, security headers, sliding-window rate limiting (`429`), workspace metrics (`/observability/metrics`), and versioned RAG evaluation benchmarks (`vector` vs. `hybrid_rerank`).

## Local Setup (Windows PowerShell)

1. **Configure Environment:**
   ```powershell
   Copy-Item .env.example .env
   ```
   Fill in:
   - `DATABASE_URL`: PostgreSQL / Supabase Session Pooler URI (`postgresql+psycopg://USER:PASSWORD@HOST:5432/postgres?sslmode=require&connect_timeout=3`) with `CREATE EXTENSION IF NOT EXISTS vector;`
   - `GEMINI_API_KEY`: Your Google Gemini API key (used automatically with `LLM_PROVIDER=auto` and `HOSTED_LLM_MODEL=gemini-2.5-flash`)
   - `JWT_SECRET_KEY`: A strong 32+ character random string

2. **Backend:**
   ```powershell
   cd backend
   python -m venv .venv
   .\.venv\Scripts\python.exe -m pip install -e ".[dev]"
   .\.venv\Scripts\python.exe -m alembic upgrade head
   .\.venv\Scripts\python.exe -m pytest
   .\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000
   ```

3. **Frontend:**
   ```powershell
   cd frontend
   npm install
   npm test
   npm run build
   npm run dev
   ```

4. **Docker Compose (Alternative):**
   ```powershell
   docker compose -f infra/docker-compose.yml up --build
   ```

## Documentation
- See [architecture.md](docs/architecture.md), [api.md](docs/api.md), [evaluation.md](docs/evaluation.md), [demo_script.md](docs/demo_script.md), and [verification_and_tech_stack.md](docs/verification_and_tech_stack.md).
