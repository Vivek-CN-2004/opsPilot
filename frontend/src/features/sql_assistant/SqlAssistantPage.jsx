import { useState } from "react";
import { Database, Play } from "lucide-react";

import { StatusBadge } from "../../components/StatusBadge";
import { executeSql, generateSql } from "../../services/apiClient";

export function SqlAssistantPage({ token, workspaceId }) {
  const [question, setQuestion] = useState("Show customer revenue by tier");
  const [generated, setGenerated] = useState(null);
  const [sqlText, setSqlText] = useState("");
  const [result, setResult] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  async function handleGenerate(e) {
    e.preventDefault();
    setLoading(true);
    setError("");
    try {
      const data = await generateSql({ token, workspaceId, question });
      setGenerated(data);
      setSqlText(data.validated_sql);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to generate SQL.");
    } finally {
      setLoading(false);
    }
  }

  async function handleExecute() {
    if (!sqlText.trim()) return;
    setLoading(true);
    setError("");
    try {
      const data = await executeSql({ token, workspaceId, sql: sqlText });
      setResult(data);
    } catch (err) {
      setError(err instanceof Error ? err.message : "SQL execution failed.");
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="space-y-5">
      <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs">
        <div className="flex items-center justify-between">
          <h2 className="flex items-center gap-2 text-sm font-semibold text-slate-900">
            <Database className="h-4 w-4 text-emerald-600" />
            Read-Only SQL Assistant
          </h2>
          <StatusBadge tone="healthy">Allowlisted: biz_customers, biz_invoices</StatusBadge>
        </div>

        <form onSubmit={handleGenerate} className="mt-3 flex flex-wrap gap-2">
          <input
            type="text"
            value={question}
            onChange={(e) => setQuestion(e.target.value)}
            placeholder="Ask a question about customers, ACV revenue, or invoices..."
            className="min-w-[220px] flex-1 rounded-lg border border-slate-200 px-3 py-2 text-sm focus:border-emerald-500 focus:outline-none"
          />
          <button
            type="submit"
            disabled={loading}
            className="rounded-lg bg-slate-900 px-4 py-2 text-xs font-medium text-white hover:bg-slate-800"
          >
            Generate Safe SQL
          </button>
        </form>

        {generated && (
          <div className="mt-4 space-y-2 rounded-lg border border-slate-200 bg-slate-50 p-3">
            <div className="flex items-center justify-between text-xs">
              <span className="font-medium text-slate-700">{generated.explanation}</span>
              <StatusBadge tone="healthy">{generated.validation_status}</StatusBadge>
            </div>
            <textarea
              rows={3}
              value={sqlText}
              onChange={(e) => setSqlText(e.target.value)}
              className="w-full rounded-lg border border-slate-200 bg-white p-2.5 font-mono text-xs text-slate-800"
            />
            <button
              type="button"
              onClick={handleExecute}
              disabled={loading}
              className="inline-flex items-center gap-1.5 rounded-lg bg-emerald-700 px-3 py-1.5 text-xs font-medium text-white hover:bg-emerald-800"
            >
              <Play className="h-3.5 w-3.5" />
              Execute Read-Only Query
            </button>
          </div>
        )}

        {error && (
          <div className="mt-3 rounded-lg border border-rose-200 bg-rose-50 px-3 py-2 text-xs text-rose-700">
            {error}
          </div>
        )}
      </section>

      {result && (
        <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs">
          <div className="flex items-center justify-between text-xs">
            <span className="font-semibold text-slate-900">
              Query Results ({result.row_count} rows)
            </span>
            <span className="text-slate-500">{result.duration_ms} ms</span>
          </div>
          <div className="mt-3 overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-slate-200 text-slate-500">
                <tr>
                  {result.columns.map((col) => (
                    <th key={col} className="py-2 pr-4 font-medium">
                      {col}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {result.rows.map((row, idx) => (
                  <tr key={idx}>
                    {result.columns.map((col) => (
                      <td key={col} className="py-2 pr-4 text-slate-800">
                        {String(row[col] ?? "")}
                      </td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}
    </div>
  );
}
