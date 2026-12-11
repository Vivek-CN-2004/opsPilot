"""Routes for allowlisted tools, read-only SQL Assistant, workflows, and approvals."""

import uuid

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import WorkspaceContext, require_workspace_role
from app.db.session import get_db
from app.models.tools import ApprovalRequest, ToolRun
from app.schemas.tools import (
    ApprovalDecisionRequest,
    ApprovalRequestOut,
    LangGraphAgentRequest,
    LangGraphAgentResponse,
    SqlExecuteRequest,
    SqlExecuteResponse,
    SqlGenerateRequest,
    SqlGenerateResponse,
    ToolDefinitionOut,
    ToolExecutionResponse,
    ToolRunOut,
    ToolRunRequest,
)
from app.services.agents.workflow_graph import run_langgraph_report_workflow
from app.services.tools.registry import (
    decide_approval_request,
    list_allowlisted_tools,
    run_allowlisted_tool,
)
from app.services.tools.sql_assistant import (
    execute_readonly_sql,
    generate_readonly_sql,
)

router = APIRouter(tags=["tools-sql-workflows"])


@router.get("/tools", response_model=list[ToolDefinitionOut])
def get_tools(
    ctx: WorkspaceContext = Depends(require_workspace_role("Admin", "Manager", "Member")),
) -> list[ToolDefinitionOut]:
    return [ToolDefinitionOut(**item) for item in list_allowlisted_tools(ctx.role_name)]


@router.post("/tools/run", response_model=ToolExecutionResponse)
def invoke_tool(
    payload: ToolRunRequest,
    ctx: WorkspaceContext = Depends(require_workspace_role("Admin", "Manager", "Member")),
    db: Session = Depends(get_db),
) -> ToolExecutionResponse:
    tool_run, approval = run_allowlisted_tool(
        db,
        workspace_id=ctx.workspace_id,
        user=ctx.user,
        role_name=ctx.role_name,
        tool_name=payload.tool_name,
        raw_arguments=payload.arguments,
    )
    return ToolExecutionResponse(
        tool_run=ToolRunOut.model_validate(tool_run),
        approval_request=ApprovalRequestOut.model_validate(approval) if approval else None,
    )


@router.post("/sql/generate", response_model=SqlGenerateResponse)
def generate_sql(
    payload: SqlGenerateRequest,
    _ctx: WorkspaceContext = Depends(require_workspace_role("Admin", "Manager", "Member")),
) -> SqlGenerateResponse:
    validated_sql, explanation = generate_readonly_sql(payload.question)
    return SqlGenerateResponse(
        question=payload.question,
        validated_sql=validated_sql,
        validation_status="safe_readonly",
        explanation=explanation,
    )


@router.post("/sql/execute", response_model=SqlExecuteResponse)
def execute_sql(
    payload: SqlExecuteRequest,
    ctx: WorkspaceContext = Depends(require_workspace_role("Admin", "Manager", "Member")),
    db: Session = Depends(get_db),
) -> SqlExecuteResponse:
    result = execute_readonly_sql(
        db,
        workspace_id=ctx.workspace_id,
        user=ctx.user,
        raw_sql=payload.sql,
    )
    return SqlExecuteResponse(**result)


@router.get("/workflows", response_model=list[ToolRunOut])
def list_workflows(
    ctx: WorkspaceContext = Depends(require_workspace_role("Admin", "Manager", "Member")),
    db: Session = Depends(get_db),
) -> list[ToolRunOut]:
    stmt = (
        select(ToolRun)
        .where(ToolRun.workspace_id == ctx.workspace_id)
        .order_by(ToolRun.created_at.desc())
        .limit(50)
    )
    return [ToolRunOut.model_validate(r) for r in db.scalars(stmt).all()]


@router.post("/workflows/agent-run", response_model=LangGraphAgentResponse)
def execute_langgraph_agent(
    payload: LangGraphAgentRequest,
    ctx: WorkspaceContext = Depends(require_workspace_role("Admin", "Manager", "Member")),
    db: Session = Depends(get_db),
) -> LangGraphAgentResponse:
    """Execute multi-step LangGraph RAG + report approval workflow."""
    result = run_langgraph_report_workflow(
        db,
        workspace_id=ctx.workspace_id,
        user=ctx.user,
        query=payload.query,
        report_title=payload.report_title,
        publish_external=payload.publish_external,
    )
    return LangGraphAgentResponse(**result)


@router.get("/approvals", response_model=list[ApprovalRequestOut])
def list_approvals(
    ctx: WorkspaceContext = Depends(require_workspace_role("Admin", "Manager")),
    db: Session = Depends(get_db),
) -> list[ApprovalRequestOut]:
    stmt = (
        select(ApprovalRequest)
        .where(ApprovalRequest.workspace_id == ctx.workspace_id)
        .order_by(ApprovalRequest.created_at.desc())
        .limit(50)
    )
    return [ApprovalRequestOut.model_validate(a) for a in db.scalars(stmt).all()]


@router.post("/approvals/{approval_id}/decision", response_model=ToolExecutionResponse)
def approve_or_reject(
    approval_id: uuid.UUID,
    payload: ApprovalDecisionRequest,
    ctx: WorkspaceContext = Depends(require_workspace_role("Admin", "Manager")),
    db: Session = Depends(get_db),
) -> ToolExecutionResponse:
    approval, tool_run = decide_approval_request(
        db,
        workspace_id=ctx.workspace_id,
        approval_id=approval_id,
        reviewer=ctx.user,
        decision=payload.decision,
        reason=payload.reason,
    )
    return ToolExecutionResponse(
        tool_run=ToolRunOut.model_validate(tool_run),
        approval_request=ApprovalRequestOut.model_validate(approval),
    )
