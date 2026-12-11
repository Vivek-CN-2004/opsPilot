"""Versioned RAG and retrieval evaluation runner comparing baseline vs. improved modes."""

import time
import uuid

from fastapi import status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.exceptions import OpsPilotError
from app.models.evaluation import (
    EvaluationCase,
    EvaluationDataset,
    EvaluationResult,
    EvaluationRun,
)
from app.models.user import User
from app.schemas.evaluation import (
    EvaluationCaseOut,
    EvaluationDatasetCreateRequest,
    EvaluationDatasetResponse,
    EvaluationResultOut,
    EvaluationRunResponse,
)
from app.services.llm.providers import get_llm_provider
from app.services.rag.citation_mapper import extract_verified_citations
from app.services.rag.context_builder import SYSTEM_PROMPT, build_rag_prompt
from app.services.retrieval.hybrid_rerank import run_inspected_retrieval


def create_eval_dataset(
    db: Session, *, workspace_id: uuid.UUID, payload: EvaluationDatasetCreateRequest
) -> EvaluationDatasetResponse:
    dataset = EvaluationDataset(
        workspace_id=workspace_id,
        name=payload.name.strip(),
        version=payload.version.strip(),
    )
    db.add(dataset)
    db.flush()

    for case_in in payload.cases:
        db.add(
            EvaluationCase(
                dataset_id=dataset.id,
                question=case_in.question,
                expected_sources=case_in.expected_sources,
                expected_points=case_in.expected_points,
                is_unanswerable=case_in.is_unanswerable,
            )
        )
    db.commit()
    db.refresh(dataset)
    return _dataset_to_out(dataset)


def list_eval_datasets(db: Session, *, workspace_id: uuid.UUID) -> list[EvaluationDatasetResponse]:
    stmt = (
        select(EvaluationDataset)
        .where(EvaluationDataset.workspace_id == workspace_id)
        .order_by(EvaluationDataset.created_at.desc())
    )
    return [_dataset_to_out(ds) for ds in db.scalars(stmt).all()]


def _dataset_to_out(ds: EvaluationDataset) -> EvaluationDatasetResponse:
    return EvaluationDatasetResponse(
        id=ds.id,
        workspace_id=ds.workspace_id,
        name=ds.name,
        version=ds.version,
        created_at=ds.created_at,
        cases=[EvaluationCaseOut.model_validate(c) for c in ds.cases],
    )


def run_evaluation(
    db: Session,
    *,
    workspace_id: uuid.UUID,
    user: User,
    dataset_id: uuid.UUID,
    retrieval_mode: str = "vector",
    top_k: int = 3,
    min_score: float = 0.15,
) -> EvaluationRunResponse:
    """Execute evaluation dataset against configured retrieval mode and compute real metrics."""
    dataset = db.scalar(
        select(EvaluationDataset).where(
            EvaluationDataset.id == dataset_id,
            EvaluationDataset.workspace_id == workspace_id,
        )
    )
    if not dataset or not dataset.cases:
        raise OpsPilotError(
            message="Evaluation dataset not found or empty.",
            code="dataset_not_found",
            status_code=status.HTTP_404_NOT_FOUND,
        )

    provider = get_llm_provider()
    answerable_hits = 0
    answerable_total = 0
    precision_sum = 0.0
    recall_sum = 0.0
    faithfulness_sum = 0.0
    citation_ok_count = 0
    unanswerable_total = 0
    unanswerable_refused = 0
    total_latency_ms = 0

    case_results: list[EvaluationResult] = []
    for case in dataset.cases:
        start = time.perf_counter()
        _tid, inspected, _ret_ms = run_inspected_retrieval(
            db,
            workspace_id=workspace_id,
            user_id=user.id,
            query=case.question,
            mode=retrieval_mode,
            top_k=top_k,
            min_score=min_score,
            record_trace=False,
        )
        chunks = [item.chunk for item in inspected]
        retrieved_files = [c.filename for c in chunks]

        if case.is_unanswerable:
            unanswerable_total += 1
            if not chunks:
                actual_answer = "Insufficient evidence in workspace documents."
                refused = True
            else:
                user_prompt, chunk_map = build_rag_prompt(case.question, chunks)
                llm_res = provider.generate(system_prompt=SYSTEM_PROMPT, user_prompt=user_prompt)
                actual_answer, verified = extract_verified_citations(llm_res.text, chunk_map)
                refused = "sufficient evidence" in actual_answer.lower() or not verified

            if refused:
                unanswerable_refused += 1
            latency_ms = int((time.perf_counter() - start) * 1000)
            total_latency_ms += latency_ms
            case_results.append(
                EvaluationResult(
                    case_id=case.id,
                    passed=refused,
                    retrieval_score=1.0 if refused else 0.0,
                    answer_score=1.0 if refused else 0.0,
                    citation_correct=refused,
                    latency_ms=latency_ms,
                    actual_answer=actual_answer,
                )
            )
            continue

        answerable_total += 1
        expected_set = set(case.expected_sources)
        matched_sources = {f for f in retrieved_files if f in expected_set}
        hit = bool(matched_sources)
        if hit:
            answerable_hits += 1
        prec = len([f for f in retrieved_files if f in expected_set]) / max(1, len(retrieved_files))
        rec = len(matched_sources) / max(1, len(expected_set))
        precision_sum += prec
        recall_sum += rec

        if not chunks:
            actual_answer = "Insufficient evidence."
            citation_ok = False
            point_cov = 0.0
        else:
            user_prompt, chunk_map = build_rag_prompt(case.question, chunks)
            llm_res = provider.generate(system_prompt=SYSTEM_PROMPT, user_prompt=user_prompt)
            actual_answer, verified = extract_verified_citations(llm_res.text, chunk_map)
            cited_files = {v.chunk.filename for v in verified}
            citation_ok = bool(cited_files & expected_set) if expected_set else bool(verified)
            if case.expected_points:
                lowered = actual_answer.lower()
                covered = sum(1 for pt in case.expected_points if pt.lower() in lowered)
                point_cov = covered / len(case.expected_points)
            else:
                point_cov = 1.0 if verified else 0.0

        if citation_ok:
            citation_ok_count += 1
        faithfulness_sum += point_cov
        passed = hit and citation_ok and point_cov >= 0.5
        latency_ms = int((time.perf_counter() - start) * 1000)
        total_latency_ms += latency_ms

        case_results.append(
            EvaluationResult(
                case_id=case.id,
                passed=passed,
                retrieval_score=round(rec, 4),
                answer_score=round(point_cov, 4),
                citation_correct=citation_ok,
                latency_ms=latency_ms,
                actual_answer=actual_answer,
            )
        )

    n_cases = len(dataset.cases)
    run = EvaluationRun(
        dataset_id=dataset.id,
        retrieval_mode=retrieval_mode,
        hit_rate=round(answerable_hits / max(1, answerable_total), 4),
        precision_at_k=round(precision_sum / max(1, answerable_total), 4),
        recall_at_k=round(recall_sum / max(1, answerable_total), 4),
        faithfulness_score=round(faithfulness_sum / max(1, answerable_total), 4),
        citation_correctness=round(citation_ok_count / max(1, answerable_total), 4),
        refusal_accuracy=round(
            unanswerable_refused / max(1, unanswerable_total) if unanswerable_total else 1.0, 4
        ),
        avg_latency_ms=int(total_latency_ms / max(1, n_cases)),
    )
    db.add(run)
    db.flush()
    for res in case_results:
        res.run_id = run.id
        db.add(res)

    db.commit()
    db.refresh(run)
    return _run_to_out(run)


def list_eval_runs(
    db: Session, *, workspace_id: uuid.UUID, dataset_id: uuid.UUID | None = None
) -> list[EvaluationRunResponse]:
    stmt = (
        select(EvaluationRun)
        .join(EvaluationDataset, EvaluationRun.dataset_id == EvaluationDataset.id)
        .where(EvaluationDataset.workspace_id == workspace_id)
    )
    if dataset_id:
        stmt = stmt.where(EvaluationRun.dataset_id == dataset_id)
    stmt = stmt.order_by(EvaluationRun.created_at.desc())
    return [_run_to_out(r) for r in db.scalars(stmt).all()]


def _run_to_out(run: EvaluationRun) -> EvaluationRunResponse:
    return EvaluationRunResponse(
        id=run.id,
        dataset_id=run.dataset_id,
        retrieval_mode=run.retrieval_mode,
        hit_rate=run.hit_rate,
        precision_at_k=run.precision_at_k,
        recall_at_k=run.recall_at_k,
        faithfulness_score=run.faithfulness_score,
        citation_correctness=run.citation_correctness,
        refusal_accuracy=run.refusal_accuracy,
        avg_latency_ms=run.avg_latency_ms,
        created_at=run.created_at,
        results=[EvaluationResultOut.model_validate(r) for r in run.results],
    )
