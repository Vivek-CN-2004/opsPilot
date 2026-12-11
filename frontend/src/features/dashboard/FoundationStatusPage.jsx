import { Bot, Cpu, Database, FileText, GitBranch, Server, ShieldAlert } from "lucide-react";

import { KpiCard } from "../../components/KpiCard";
import { StatusBadge } from "../../components/StatusBadge";

const MILESTONE_CHECKLIST = [
  { phase: "Phase 0", label: "Architecture, ER diagram, threat model & API plan", status: "done" },
  { phase: "Phase 1", label: "FastAPI, React + Tailwind, health probes & DB setup", status: "done" },
  { phase: "Phase 2", label: "JWT authentication, RBAC & workspace isolation", status: "done" },
  { phase: "Phase 3", label: "Secure PDF/DOCX/TXT upload, hashing & extraction", status: "done" },
  { phase: "Phase 4–6", label: "NLP lab, LangChain chunking/RAG & Gemini citations", status: "done" },
  { phase: "Phase 7–10", label: "Hybrid search, SQL assistant, LangGraph & hardening", status: "done" },
];

export function FoundationStatusPage({ snapshot, loading, error, onRetry, onNavigate }) {
  if (loading && !snapshot) {
    return (
      <div className="space-y-4" role="status" aria-label="Loading system health">
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          {[1, 2, 3, 4].map((item) => (
            <div key={item} className="h-28 animate-pulse rounded-xl border border-slate-200 bg-white p-5" />
          ))}
        </div>
      </div>
    );
  }

  if (error) {
    return (
      <div className="rounded-xl border border-rose-200 bg-rose-50 p-6 text-rose-900">
        <div className="flex items-start gap-3">
          <ShieldAlert className="mt-0.5 h-5 w-5 shrink-0 text-rose-600" aria-hidden="true" />
          <div>
            <h2 className="text-sm font-semibold">Backend API Unreachable</h2>
            <p className="mt-1 text-sm text-rose-700">{error}</p>
            <p className="mt-2 text-xs text-rose-600">
              Start FastAPI from <code className="rounded bg-rose-100 px-1 py-0.5">backend/</code> with{" "}
              <code className="rounded bg-rose-100 px-1 py-0.5">uvicorn app.main:app --reload</code>.
            </p>
            <button
              type="button"
              onClick={onRetry}
              className="mt-4 rounded-lg bg-rose-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-rose-700"
            >
              Retry Connection
            </button>
          </div>
        </div>
      </div>
    );
  }

  const { health, dbHealth, systemInfo } = snapshot;
  const dbConnected = Boolean(dbHealth?.connected);
  const pgvectorReady = Boolean(dbHealth?.pgvector_installed);

  return (
    <div className="space-y-6">
      {!dbConnected && (
        <div className="rounded-xl border border-amber-200 bg-amber-50 p-4 text-amber-900">
          <p className="text-sm font-semibold">PostgreSQL / Supabase Not Connected Yet</p>
          <p className="mt-1 text-xs text-amber-800">
            {dbHealth?.detail || "Database readiness returned 503."} Configure{" "}
            <code className="rounded bg-amber-100 px-1 py-0.5">DATABASE_URL</code> in{" "}
            <code className="rounded bg-amber-100 px-1 py-0.5">.env</code> with your Supabase PostgreSQL
            connection string (or local Postgres) and enable the{" "}
            <code className="rounded bg-amber-100 px-1 py-0.5">vector</code> extension.
          </p>
        </div>
      )}

      <section className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <KpiCard
          title="FastAPI Liveness"
          value={health?.status === "ok" ? "Online" : "Unknown"}
          subtitle={`Version ${health?.version || "-"} (${health?.environment || "-"})`}
          icon={Server}
          badge={
            <StatusBadge tone={health?.status === "ok" ? "healthy" : "warning"}>
              {health?.status === "ok" ? "200 OK" : "Check"}
            </StatusBadge>
          }
        />

        <KpiCard
          title="PostgreSQL Database"
          value={dbConnected ? "Connected" : "Pending"}
          subtitle={dbConnected ? `Latency: ${dbHealth?.latency_ms ?? "-"} ms` : "Awaiting DB URL"}
          icon={Database}
          badge={
            <StatusBadge tone={dbConnected ? "healthy" : "warning"}>
              {dbConnected ? "Ready" : "503 Unavailable"}
            </StatusBadge>
          }
        />

        <KpiCard
          title="pgvector Extension"
          value={pgvectorReady ? "Enabled" : "Not Active"}
          subtitle={`Model dim: ${systemInfo?.embedding_dim ?? "-"}`}
          icon={Database}
          badge={
            <StatusBadge tone={pgvectorReady ? "healthy" : "neutral"}>
              {pgvectorReady ? "Vector Ready" : "Pending SQL"}
            </StatusBadge>
          }
        />

        <KpiCard
          title="AI Configuration"
          value={systemInfo?.llm_provider || "-"}
          subtitle={systemInfo?.embedding_model || "-"}
          icon={Cpu}
          badge={<StatusBadge tone="neutral">{systemInfo?.embedding_provider || "-"}</StatusBadge>}
        />
      </section>

      {onNavigate && (
        <section className="flex flex-wrap items-center gap-3 rounded-xl border border-emerald-200/80 bg-emerald-50/50 p-4">
          <span className="text-xs font-semibold text-slate-800">Quick Launch:</span>
          <button
            type="button"
            onClick={() => onNavigate("chat")}
            className="inline-flex items-center gap-1.5 rounded-lg bg-slate-900 px-3.5 py-2 text-xs font-medium text-white hover:bg-slate-800"
          >
            <Bot className="h-3.5 w-3.5" />
            Open AI Chatbot
          </button>
          <button
            type="button"
            onClick={() => onNavigate("documents")}
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3.5 py-2 text-xs font-medium text-slate-800 hover:bg-slate-50"
          >
            <FileText className="h-3.5 w-3.5" />
            Upload Documents
          </button>
          <button
            type="button"
            onClick={() => onNavigate("workflows")}
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3.5 py-2 text-xs font-medium text-slate-800 hover:bg-slate-50"
          >
            <GitBranch className="h-3.5 w-3.5" />
            Run LangGraph Agent
          </button>
        </section>
      )}

      <section className="grid gap-6 lg:grid-cols-2">
        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs">
          <h2 className="text-sm font-semibold text-slate-900">Phased Roadmap Status</h2>
          <p className="mt-1 text-xs text-slate-500">
            OpsPilot is built milestone-by-milestone with verification gates at every phase.
          </p>
          <ul className="mt-4 space-y-2.5">
            {MILESTONE_CHECKLIST.map((item) => (
              <li
                key={item.phase}
                className="flex items-center justify-between gap-3 rounded-lg border border-slate-100 bg-slate-50 px-3 py-2"
              >
                <div>
                  <span className="text-xs font-semibold text-slate-700">{item.phase}: </span>
                  <span className="text-xs text-slate-600">{item.label}</span>
                </div>
                <StatusBadge
                  tone={
                    item.status === "done"
                      ? "healthy"
                      : item.status === "active"
                        ? "warning"
                        : "neutral"
                  }
                >
                  {item.status === "done" ? "Done" : item.status === "active" ? "In Progress" : "Planned"}
                </StatusBadge>
              </li>
            ))}
          </ul>
        </div>

        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs">
          <h2 className="text-sm font-semibold text-slate-900">Runtime API Endpoints</h2>
          <p className="mt-1 text-xs text-slate-500">
            Active Phase 1 probes verified between the React frontend and FastAPI backend.
          </p>
          <div className="mt-4 space-y-3 text-xs">
            <div className="flex items-center justify-between rounded-lg border border-slate-100 bg-slate-50 px-3 py-2.5">
              <code className="font-medium text-slate-800">GET /health</code>
              <StatusBadge tone="healthy">Liveness</StatusBadge>
            </div>
            <div className="flex items-center justify-between rounded-lg border border-slate-100 bg-slate-50 px-3 py-2.5">
              <code className="font-medium text-slate-800">GET /health/db</code>
              <StatusBadge tone={dbConnected ? "healthy" : "warning"}>
                {dbConnected ? "DB + pgvector OK" : "503 Pending DB"}
              </StatusBadge>
            </div>
            <div className="flex items-center justify-between rounded-lg border border-slate-100 bg-slate-50 px-3 py-2.5">
              <code className="font-medium text-slate-800">GET /api/v1/system/info</code>
              <StatusBadge tone="neutral">Safe Metadata</StatusBadge>
            </div>
          </div>
        </div>
      </section>
    </div>
  );
}
