# OpsPilot Evaluation Methodology

## Versioned Evaluation Suite
Evaluation datasets are stored in `evaluation_datasets` and `evaluation_cases`, supporting:
- **Answerable cases** with `expected_sources` (filenames) and `expected_points` (expected factual phrases).
- **Unanswerable cases** (`is_unanswerable = true`) verifying safe refusal without fabricated citations.

## Tracked Metrics
- **Retrieval:** `hit_rate`, `precision_at_k`, `recall_at_k`
- **Generation:** `faithfulness_score` (expected-point coverage), `citation_correctness`, `refusal_accuracy`
- **Operations:** `avg_latency_ms`

## Comparing Baseline vs. Hybrid + Rerank
1. Run `POST /api/v1/evaluations/runs` with `retrieval_mode: "vector"`.
2. Run `POST /api/v1/evaluations/runs` with `retrieval_mode: "hybrid_rerank"`.
3. Inspect side-by-side results in the **Evaluations** UI tab or `GET /api/v1/evaluations/runs`.
*(Note: When running with `LLM_PROVIDER=mock` and `EMBEDDING_PROVIDER=local_hash`, offline metrics validate pipeline behavior deterministically; configure `ollama_live`/`gemini` + `sentence_transformers` for production semantic benchmarks.)*
