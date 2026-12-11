import { useState } from "react";
import { SlidersHorizontal } from "lucide-react";

import { StatusBadge } from "../../components/StatusBadge";
import { searchRetrieval } from "../../services/apiClient";

export function RetrievalInspectorPage({ token, workspaceId }) {
  const [query, setQuery] = useState("");
  const [mode, setMode] = useState("hybrid_rerank");
  const [fileType, setFileType] = useState("");
  const [result, setResult] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  async function handleInspect(e) {
    e.preventDefault();
    if (!query.trim()) return;
    setLoading(true);
    setError("");
    try {
      const data = await searchRetrieval({ token, workspaceId, query, mode, fileType, topK: 8 });
      setResult(data);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Inspection failed.");
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="space-y-5">
      <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs">
        <h2 className="flex items-center gap-2 text-sm font-semibold text-slate-900">
          <SlidersHorizontal className="h-4 w-4 text-emerald-600" />
          Retrieval Inspector
        </h2>
        <form onSubmit={handleInspect} className="mt-3 flex flex-wrap gap-2">
          <input
            type="text"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Enter test query to inspect ranking & scores..."
            className="min-w-[220px] flex-1 rounded-lg border border-slate-200 px-3 py-2 text-sm focus:border-emerald-500 focus:outline-none"
          />
          <select
            value={mode}
            onChange={(e) => setMode(e.target.value)}
            className="rounded-lg border border-slate-200 px-3 py-2 text-xs"
          >
            <option value="hybrid_rerank">Hybrid + Rerank</option>
            <option value="hybrid">Hybrid RRF</option>
            <option value="vector">Vector Baseline</option>
          </select>
          <select
            value={fileType}
            onChange={(e) => setFileType(e.target.value)}
            className="rounded-lg border border-slate-200 px-3 py-2 text-xs"
          >
            <option value="">All Formats</option>
            <option value="pdf">PDF</option>
            <option value="docx">DOCX</option>
            <option value="txt">TXT</option>
          </select>
          <button
            type="submit"
            disabled={loading}
            className="rounded-lg bg-slate-900 px-4 py-2 text-xs font-medium text-white hover:bg-slate-800"
          >
            {loading ? "Inspecting..." : "Inspect Chunks"}
          </button>
        </form>
        {error && <p className="mt-2 text-xs text-rose-600">{error}</p>}
      </section>

      {result && (
        <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs">
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-100 pb-3 text-xs">
            <span className="font-medium text-slate-700">
              Mode: <code>{result.mode}</code> • Latency: {result.latency_ms} ms
            </span>
            {result.trace_id && <StatusBadge tone="neutral">Trace {result.trace_id.slice(0, 8)}</StatusBadge>}
          </div>

          <div className="mt-4 space-y-3">
            {result.results.length === 0 ? (
              <p className="text-xs text-slate-500">No chunks matched this query.</p>
            ) : (
              result.results.map((item) => (
                <div key={item.chunk_id} className="rounded-lg border border-slate-200 bg-slate-50 p-3.5 text-xs">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="font-semibold text-slate-900">
                      #{item.final_rank} (Baseline #{item.baseline_rank}) — {item.filename} (p. {item.page_number})
                    </span>
                    <div className="flex flex-wrap gap-1.5">
                      <StatusBadge tone="neutral">Vector {item.vector_score}</StatusBadge>
                      <StatusBadge tone="neutral">Keyword {item.keyword_score}</StatusBadge>
                      <StatusBadge tone="healthy">Final {item.rerank_score}</StatusBadge>
                    </div>
                  </div>
                  <p className="mt-1 text-[11px] font-medium text-emerald-700">
                    Why selected: {item.selection_reason}
                  </p>
                  <p className="mt-2 text-slate-700">{item.content}</p>
                </div>
              ))
            )}
          </div>
        </section>
      )}
    </div>
  );
}
