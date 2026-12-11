import { useState } from "react";
import { BookOpen, FileText, Search, Sparkles } from "lucide-react";

import { StatusBadge } from "../../components/StatusBadge";
import { runChatQuery, searchRetrieval } from "../../services/apiClient";

export function KnowledgeWorkspacePage({ token, workspaceId }) {
  const [query, setQuery] = useState("");
  const [mode, setMode] = useState("hybrid_rerank");
  const [fileType, setFileType] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [retrieval, setRetrieval] = useState(null);
  const [answerMsg, setAnswerMsg] = useState(null);

  async function handleSearch(e) {
    e.preventDefault();
    if (!query.trim()) return;
    setLoading(true);
    setError("");
    try {
      const [retRes, chatRes] = await Promise.all([
        searchRetrieval({ token, workspaceId, query, mode, fileType, topK: 5 }),
        runChatQuery({ token, workspaceId, query, fileType }),
      ]);
      setRetrieval(retRes);
      setAnswerMsg(chatRes.message);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Knowledge search failed.");
    } finally {
      setLoading(false);
    }
  }

  const uniqueSources = Array.from(
    new Map((retrieval?.results || []).map((r) => [r.document_id, r])).values()
  );

  return (
    <div className="space-y-6">
      <section className="rounded-2xl border border-emerald-200/80 bg-gradient-to-br from-emerald-50/70 to-teal-50/40 p-5 shadow-xs">
        <h2 className="text-sm font-semibold text-slate-900">AI Knowledge RAG Workspace</h2>
        <p className="mt-0.5 text-xs text-slate-600">
          Ask grounded questions over your workspace documents and inspect retrieved evidence.
        </p>
        <form onSubmit={handleSearch} className="mt-3 flex flex-wrap items-center gap-2">
          <div className="relative min-w-[220px] flex-1">
            <Search className="pointer-events-none absolute top-2.5 left-3 h-4 w-4 text-slate-400" />
            <input
              type="text"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Ask anything to your internal knowledge base..."
              className="w-full rounded-xl border border-slate-200 bg-white py-2 pr-3 pl-9 text-sm shadow-xs focus:border-emerald-500 focus:outline-none"
            />
          </div>
          <select
            aria-label="Retrieval mode"
            value={mode}
            onChange={(e) => setMode(e.target.value)}
            className="rounded-xl border border-slate-200 bg-white px-3 py-2 text-xs text-slate-700"
          >
            <option value="hybrid_rerank">Hybrid + Rerank</option>
            <option value="hybrid">Hybrid RRF</option>
            <option value="vector">Vector Baseline</option>
          </select>
          <select
            aria-label="Filter file type"
            value={fileType}
            onChange={(e) => setFileType(e.target.value)}
            className="rounded-xl border border-slate-200 bg-white px-3 py-2 text-xs text-slate-700"
          >
            <option value="">All Formats</option>
            <option value="pdf">PDF</option>
            <option value="docx">DOCX</option>
            <option value="txt">TXT</option>
          </select>
          <button
            type="submit"
            disabled={loading}
            className="rounded-xl bg-emerald-700 px-4 py-2 text-xs font-medium text-white hover:bg-emerald-800 disabled:opacity-60"
          >
            {loading ? "Searching..." : "Search & Answer"}
          </button>
        </form>
      </section>

      {error && (
        <div className="rounded-lg border border-rose-200 bg-rose-50 px-4 py-2.5 text-xs text-rose-700">
          {error}
        </div>
      )}

      <section className="grid gap-5 lg:grid-cols-2">
        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs">
          <div className="flex items-center justify-between">
            <h3 className="text-xs font-semibold uppercase tracking-wide text-slate-700">
              Source Documents
            </h3>
            <StatusBadge tone="neutral">{uniqueSources.length} matched</StatusBadge>
          </div>
          <div className="mt-3 space-y-2">
            {uniqueSources.length === 0 ? (
              <p className="text-xs text-slate-500">Run a query to list matched documents.</p>
            ) : (
              uniqueSources.map((src) => (
                <div
                  key={src.document_id}
                  className="flex items-center justify-between rounded-lg border border-slate-100 bg-slate-50 px-3 py-2 text-xs"
                >
                  <span className="flex items-center gap-2 font-medium text-slate-800">
                    <FileText className="h-4 w-4 text-emerald-600" />
                    {src.filename}
                  </span>
                  <span className="uppercase text-slate-500">{src.file_type}</span>
                </div>
              ))
            )}
          </div>
        </div>

        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs">
          <div className="flex items-center justify-between">
            <h3 className="flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wide text-slate-700">
              <Sparkles className="h-4 w-4 text-emerald-600" />
              AI-Generated Answer
            </h3>
            {answerMsg && (
              <StatusBadge tone={answerMsg.insufficient_evidence ? "warning" : "healthy"}>
                {answerMsg.insufficient_evidence ? "Insufficient Evidence" : "Grounded"}
              </StatusBadge>
            )}
          </div>
          <div className="mt-3 whitespace-pre-wrap text-sm leading-relaxed text-slate-800">
            {answerMsg ? (
              answerMsg.content
            ) : (
              <span className="text-xs text-slate-500">
                Your grounded answer with inline citations will appear here.
              </span>
            )}
          </div>
        </div>

        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs">
          <h3 className="text-xs font-semibold uppercase tracking-wide text-slate-700">
            Document Chunks
          </h3>
          <div className="mt-3 space-y-2.5">
            {!retrieval?.results?.length ? (
              <p className="text-xs text-slate-500">Retrieved chunks and scores will appear here.</p>
            ) : (
              retrieval.results.map((chunk, i) => (
                <div key={chunk.chunk_id} className="rounded-lg border border-slate-100 bg-slate-50 p-3 text-xs">
                  <div className="flex items-center justify-between text-[11px] font-medium text-slate-600">
                    <span>
                      Chunk {i + 1}: {chunk.filename} (p. {chunk.page_number})
                    </span>
                    <StatusBadge tone="healthy">Score {chunk.similarity_score}</StatusBadge>
                  </div>
                  <p className="mt-1.5 text-slate-700">{chunk.content}</p>
                </div>
              ))
            )}
          </div>
        </div>

        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs">
          <h3 className="flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wide text-slate-700">
            <BookOpen className="h-4 w-4 text-emerald-600" />
            Verified References
          </h3>
          <div className="mt-3 space-y-2.5">
            {!answerMsg?.citations?.length ? (
              <p className="text-xs text-slate-500">No verified citations for this response.</p>
            ) : (
              answerMsg.citations.map((cit) => (
                <div key={cit.chunk_id} className="rounded-lg border border-emerald-100 bg-emerald-50/50 p-3 text-xs">
                  <div className="font-semibold text-emerald-900">
                    [C{cit.citation_index}] {cit.filename} — Page {cit.page_number}
                  </div>
                  <p className="mt-1 text-slate-700">{cit.excerpt}</p>
                </div>
              ))
            )}
          </div>
        </div>
      </section>
    </div>
  );
}
