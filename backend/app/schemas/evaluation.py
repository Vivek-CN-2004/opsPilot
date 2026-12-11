"""Pydantic schemas for evaluation datasets, cases, and runs."""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class EvaluationCaseCreate(BaseModel):
    question: str = Field(min_length=1, max_length=2000)
    expected_sources: list[str] = Field(default_factory=list)
    expected_points: list[str] = Field(default_factory=list)
    is_unanswerable: bool = Field(default=False)


class EvaluationDatasetCreateRequest(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    version: str = Field(default="v1.0", min_length=1, max_length=40)
    cases: list[EvaluationCaseCreate] = Field(min_length=1)


class EvaluationCaseOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    question: str
    expected_sources: list[str]
    expected_points: list[str]
    is_unanswerable: bool


class EvaluationDatasetResponse(BaseModel):
    id: UUID
    workspace_id: UUID
    name: str
    version: str
    created_at: datetime
    cases: list[EvaluationCaseOut] = []


class EvaluationRunCreateRequest(BaseModel):
    dataset_id: UUID
    retrieval_mode: str = Field(default="vector", pattern=r"^(vector|hybrid|hybrid_rerank)$")
    top_k: int = Field(default=3, ge=1, le=10)
    min_score: float = Field(default=0.15, ge=-1.0, le=10.0)


class EvaluationResultOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    case_id: UUID
    passed: bool
    retrieval_score: float
    answer_score: float
    citation_correct: bool
    latency_ms: int
    actual_answer: str


class EvaluationRunResponse(BaseModel):
    id: UUID
    dataset_id: UUID
    retrieval_mode: str
    hit_rate: float
    precision_at_k: float
    recall_at_k: float
    faithfulness_score: float
    citation_correctness: float
    refusal_accuracy: float
    avg_latency_ms: int
    created_at: datetime
    results: list[EvaluationResultOut] = []
