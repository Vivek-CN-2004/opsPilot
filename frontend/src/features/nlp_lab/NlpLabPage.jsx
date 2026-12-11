import { useState } from "react";
import { FlaskConical } from "lucide-react";

import { analyzeNlp } from "../../services/apiClient";

export function NlpLabPage({ token }) {
  const [text, setText] = useState("OpsPilot saved $500 on 2026-12-09 by running better RAG models.");
  const [result, setResult] = useState(null);
  const [error, setError] = useState("");

  async function handleAnalyze(e) {
    e.preventDefault();
    setError("");
    try {
      const data = await analyzeNlp({ token, text });
      setResult(data);
    } catch (err) {
      setError(err instanceof Error ? err.message : "NLP analysis failed.");
    }
  }

  return (
    <div className="space-y-5">
      <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs">
        <h2 className="flex items-center gap-2 text-sm font-semibold text-slate-900">
          <FlaskConical className="h-4 w-4 text-emerald-600" />
          NLP Foundations Lab
        </h2>
        <form onSubmit={handleAnalyze} className="mt-3 flex flex-wrap gap-2">
          <input
            type="text"
            value={text}
            onChange={(e) => setText(e.target.value)}
            className="min-w-[220px] flex-1 rounded-lg border border-slate-200 px-3 py-2 text-sm"
          />
          <button
            type="submit"
            className="rounded-lg bg-slate-900 px-4 py-2 text-xs font-medium text-white hover:bg-slate-800"
          >
            Analyze Text
          </button>
        </form>
        {error && <p className="mt-2 text-xs text-rose-600">{error}</p>}

        {result && (
          <div className="mt-4 grid gap-3 text-xs sm:grid-cols-2">
            <div className="rounded-lg bg-slate-50 p-3">
              <p className="font-semibold text-slate-700">Tokens (Without Stopwords)</p>
              <p className="mt-1 text-slate-600">{result.without_stopwords.join(", ")}</p>
            </div>
            <div className="rounded-lg bg-slate-50 p-3">
              <p className="font-semibold text-slate-700">Lemmatized vs. Stemmed</p>
              <p className="mt-1 text-slate-600">Lemma: {result.lemmatized.join(", ")}</p>
              <p className="mt-0.5 text-slate-500">Stem: {result.stemmed.join(", ")}</p>
            </div>
            <div className="rounded-lg bg-slate-50 p-3 sm:col-span-2">
              <p className="font-semibold text-slate-700">Named Entities (NER)</p>
              <p className="mt-1 text-slate-600">
                {result.entities.length
                  ? result.entities.map((e) => `${e.text} (${e.label})`).join(" • ")
                  : "None detected"}
              </p>
            </div>
          </div>
        )}
      </section>
    </div>
  );
}
