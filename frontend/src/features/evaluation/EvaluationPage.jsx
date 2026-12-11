import { useCallback, useEffect, useState } from "react";
import { Activity, Play } from "lucide-react";

import { StatusBadge } from "../../components/StatusBadge";
import {
  createEvalDataset,
  listEvalDatasets,
  listEvalRuns,
  runEvalBenchmark,
} from "../../services/apiClient";

export function EvaluationPage({ token, workspaceId, userRole }) {
  const [datasets, setDatasets] = useState([]);
  const [runs, setRuns] = useState([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const canRun = userRole === "Admin" || userRole === "Manager";

  const refresh = useCallback(async () => {
    try {
      const [ds, r] = await Promise.all([
        listEvalDatasets({ token, workspaceId }),
        listEvalRuns({ token, workspaceId }),
      ]);
      setDatasets(ds);
      setRuns(r);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load evaluation data.");
    }
  }, [token, workspaceId]);

  useEffect(() => {
    refresh();
  }, [refresh]);

  async function handleSeedAndRun() {
    setBusy(true);
    setError("");
    try {
      let targetId = datasets[0]?.id;
      if (!targetId) {
        const created = await createEvalDataset({
          token,
          workspaceId,
          payload: {
            name: "OpsPilot Sample Benchmark",
            version: "v1.0",
            cases: [
              {
                question: "What unanswerable secret does the company hide on Mars?",
                expected_sources: [],
                expected_points: [],
                is_unanswerable: true,
              },
            ],
          },
        });
        targetId = created.id;
      }
      await runEvalBenchmark({ token, workspaceId, datasetId: targetId, retrievalMode: "vector" });
      await runEvalBenchmark({
        token,
        workspaceId,
        datasetId: targetId,
        retrievalMode: "hybrid_rerank",
      });
      await refresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Evaluation run failed.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="space-y-6">
      <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="flex items-center gap-2 text-sm font-semibold text-slate-900">
              <Activity className="h-4 w-4 text-emerald-600" />
              Evaluation &amp; Baseline vs. Hybrid/Rerank Metrics
            </h2>
            <p className="mt-1 text-xs text-slate-500">
              Measures real hit rate, precision@K, recall@K, citation correctness, and refusal accuracy.
            </p>
          </div>
          {canRun && (
            <button
              type="button"
              disabled={busy}
              onClick={handleSeedAndRun}
              className="inline-flex items-center gap-1.5 rounded-lg bg-slate-900 px-3.5 py-2 text-xs font-medium text-white hover:bg-slate-800"
            >
              <Play className="h-3.5 w-3.5" />
              {busy ? "Running..." : "Compare Vector vs Hybrid"}
            </button>
          )}
        </div>
        {error && <p className="mt-2 text-xs text-rose-600">{error}</p>}

        <div className="mt-4 overflow-x-auto">
          {runs.length === 0 ? (
            <p className="text-xs text-slate-500">No evaluation runs recorded yet.</p>
          ) : (
            <table className="w-full text-left text-xs">
              <thead className="border-b border-slate-200 text-slate-500">
                <tr>
                  <th className="py-2 pr-3 font-medium">Mode</th>
                  <th className="py-2 px-3 font-medium">Hit Rate</th>
                  <th className="py-2 px-3 font-medium">Precision@K</th>
                  <th className="py-2 px-3 font-medium">Citation Acc</th>
                  <th className="py-2 px-3 font-medium">Refusal Acc</th>
                  <th className="py-2 pl-3 font-medium">Avg Latency</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {runs.map((run) => (
                  <tr key={run.id}>
                    <td className="py-2.5 pr-3 font-medium">
                      <StatusBadge tone={run.retrieval_mode === "hybrid_rerank" ? "healthy" : "neutral"}>
                        {run.retrieval_mode}
                      </StatusBadge>
                    </td>
                    <td className="py-2.5 px-3">{(run.hit_rate * 100).toFixed(1)}%</td>
                    <td className="py-2.5 px-3">{(run.precision_at_k * 100).toFixed(1)}%</td>
                    <td className="py-2.5 px-3">{(run.citation_correctness * 100).toFixed(1)}%</td>
                    <td className="py-2.5 px-3">{(run.refusal_accuracy * 100).toFixed(1)}%</td>
                    <td className="py-2.5 pl-3">{run.avg_latency_ms} ms</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>
      </section>

      <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs">
        <h3 className="text-xs font-semibold uppercase tracking-wide text-slate-700">
          OpsPilot Modular Architecture Flow
        </h3>
        <div className="mt-3 grid gap-3 text-xs sm:grid-cols-4">
          {[
            { step: "1. Ingestion", desc: "Validate, SHA-256 dedupe, PyMuPDF/DOCX extract, chunk" },
            { step: "2. Vector Store", desc: "PostgreSQL + pgvector HNSW scoped by workspace_id" },
            { step: "3. Retrieval & RAG", desc: "Hybrid RRF + Rerank, untrusted prompt, [C#] citations" },
            { step: "4. Tools & Audit", desc: "Allowlisted tools, read-only SQL, human approval gate" },
          ].map((box) => (
            <div key={box.step} className="rounded-lg border border-slate-200 bg-slate-50 p-3">
              <p className="font-semibold text-slate-900">{box.step}</p>
              <p className="mt-1 text-slate-600">{box.desc}</p>
            </div>
          ))}
        </div>
      </section>
    </div>
  );
}
