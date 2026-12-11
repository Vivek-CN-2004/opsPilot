"""Pydantic schemas for allowlisted tools, read-only SQL Assistant, workflows, and approvals."""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class ToolDefinitionOut(BaseModel):
    name: str
    description: str
    allowed_roles: list[str]
    requires_approval_option: bool


class ToolRunRequest(BaseModel):
    tool_name: str = Field(min_length=1, max_length=80)
    arguments: dict[str, object] = Field(default_factory=dict)


class ToolRunOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    workspace_id: UUID
    user_id: UUID
    tool_name: str
    status: str
    input_payload: dict[str, object]
    output_payload: dict[str, object]
    duration_ms: int
    created_at: datetime


class ApprovalRequestOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    tool_run_id: UUID
    workspace_id: UUID
    requested_by: UUID
    reviewed_by: UUID | None
    status: str
    action_summary: str
    decision_reason: str | None
    created_at: datetime
    reviewed_at: datetime | None


class ToolExecutionResponse(BaseModel):
    tool_run: ToolRunOut
    approval_request: ApprovalRequestOut | None = None


class ApprovalDecisionRequest(BaseModel):
    decision: str = Field(pattern=r"^(approve|reject)$")
    reason: str | None = Field(default=None, max_length=500)


class SqlGenerateRequest(BaseModel):
    question: str = Field(min_length=2, max_length=1000)


class SqlGenerateResponse(BaseModel):
    question: str
    validated_sql: str
    validation_status: str
    explanation: str


class SqlExecuteRequest(BaseModel):
    sql: str = Field(min_length=6, max_length=2000)


class SqlExecuteResponse(BaseModel):
    validated_sql: str
    columns: list[str]
    rows: list[dict[str, object]]
    row_count: int
    duration_ms: int


class LangGraphAgentRequest(BaseModel):
    query: str = Field(min_length=2, max_length=1000)
    report_title: str = Field(min_length=2, max_length=120)
    publish_external: bool = Field(default=False)


class LangGraphAgentResponse(BaseModel):
    status: str
    report_title: str
    model_name: str
    draft_answer: str
    citations: list[dict[str, object]]
    steps_executed: list[str]
    tool_run_id: str | None = None
    approval_id: str | None = None
