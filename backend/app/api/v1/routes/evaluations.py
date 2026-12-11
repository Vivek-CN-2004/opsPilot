"""Evaluation dataset and benchmark run endpoints."""

import uuid

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.api.deps import WorkspaceContext, require_workspace_role
from app.db.session import get_db
from app.schemas.evaluation import (
    EvaluationDatasetCreateRequest,
    EvaluationDatasetResponse,
    EvaluationRunCreateRequest,
    EvaluationRunResponse,
)
from app.services.evaluation.eval_service import (
    create_eval_dataset,
    list_eval_datasets,
    list_eval_runs,
    run_evaluation,
)

router = APIRouter(prefix="/evaluations", tags=["evaluations"])


@router.get("/datasets", response_model=list[EvaluationDatasetResponse])
def get_datasets(
    ctx: WorkspaceContext = Depends(require_workspace_role("Admin", "Manager", "Member")),
    db: Session = Depends(get_db),
) -> list[EvaluationDatasetResponse]:
    return list_eval_datasets(db, workspace_id=ctx.workspace_id)


@router.post("/datasets", response_model=EvaluationDatasetResponse, status_code=status.HTTP_201_CREATED)
def create_dataset(
    payload: EvaluationDatasetCreateRequest,
    ctx: WorkspaceContext = Depends(require_workspace_role("Admin", "Manager")),
    db: Session = Depends(get_db),
) -> EvaluationDatasetResponse:
    return create_eval_dataset(db, workspace_id=ctx.workspace_id, payload=payload)


@router.post("/runs", response_model=EvaluationRunResponse, status_code=status.HTTP_201_CREATED)
def execute_eval_run(
    payload: EvaluationRunCreateRequest,
    ctx: WorkspaceContext = Depends(require_workspace_role("Admin", "Manager")),
    db: Session = Depends(get_db),
) -> EvaluationRunResponse:
    return run_evaluation(
        db,
        workspace_id=ctx.workspace_id,
        user=ctx.user,
        dataset_id=payload.dataset_id,
        retrieval_mode=payload.retrieval_mode,
        top_k=payload.top_k,
        min_score=payload.min_score,
    )


@router.get("/runs", response_model=list[EvaluationRunResponse])
def get_eval_runs(
    dataset_id: uuid.UUID | None = Query(default=None),
    ctx: WorkspaceContext = Depends(require_workspace_role("Admin", "Manager", "Member")),
    db: Session = Depends(get_db),
) -> list[EvaluationRunResponse]:
    return list_eval_runs(db, workspace_id=ctx.workspace_id, dataset_id=dataset_id)
