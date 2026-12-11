"""Typed allowlisted tool registry and human-in-the-loop approval workflow."""

import time
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime

from fastapi import status
from pydantic import BaseModel, Field, ValidationError
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.exceptions import OpsPilotError
from app.models.tools import ApprovalRequest, BizCustomer, BizInvoice, ToolRun
from app.models.user import User
from app.services.audit_service import record_audit_event
from app.services.retrieval.vector_search import search_workspace_chunks
from app.services.tools.sql_assistant import seed_business_sample_data


class SearchDocsInput(BaseModel):
    query: str = Field(min_length=1, max_length=500)
    top_k: int = Field(default=3, ge=1, le=10)


class CustomerLookupInput(BaseModel):
    tier: str | None = Field(default=None, max_length=40)


class RevenueSummaryInput(BaseModel):
    region: str | None = Field(default=None, max_length=40)


class InvoiceMetadataInput(BaseModel):
    status: str | None = Field(default=None, pattern=r"^(paid|pending)$")


class GenerateReportInput(BaseModel):
    title: str = Field(min_length=2, max_length=120)
    publish_external: bool = Field(default=False)


@dataclass(frozen=True)
class ToolDefinition:
    name: str
    description: str
    allowed_roles: tuple[str, ...]
    input_model: type[BaseModel]
    requires_approval_check: bool = False


ALLOWLISTED_TOOLS: dict[str, ToolDefinition] = {
    "search_documents": ToolDefinition(
        name="search_documents",
        description="Search indexed workspace documents semantically.",
        allowed_roles=("Admin", "Manager", "Member"),
        input_model=SearchDocsInput,
    ),
    "retrieve_customer_details": ToolDefinition(
        name="retrieve_customer_details",
        description="Retrieve workspace customer accounts with optional tier filter.",
        allowed_roles=("Admin", "Manager", "Member"),
        input_model=CustomerLookupInput,
    ),
    "calculate_revenue_summaries": ToolDefinition(
        name="calculate_revenue_summaries",
        description="Calculate total ACV and customer counts for the workspace.",
        allowed_roles=("Admin", "Manager", "Member"),
        input_model=RevenueSummaryInput,
    ),
    "retrieve_invoice_metadata": ToolDefinition(
        name="retrieve_invoice_metadata",
        description="Retrieve workspace invoice metadata filtered by payment status.",
        allowed_roles=("Admin", "Manager", "Member"),
        input_model=InvoiceMetadataInput,
    ),
    "generate_report": ToolDefinition(
        name="generate_report",
        description="Compile executive summary report (publishing externally requires human approval).",
        allowed_roles=("Admin", "Manager", "Member"),
        input_model=GenerateReportInput,
        requires_approval_check=True,
    ),
}


def list_allowlisted_tools(role_name: str) -> list[dict[str, object]]:
    return [
        {
            "name": t.name,
            "description": t.description,
            "allowed_roles": list(t.allowed_roles),
            "requires_approval_option": t.requires_approval_check,
        }
        for t in ALLOWLISTED_TOOLS.values()
        if role_name in t.allowed_roles
    ]


def _execute_tool_impl(
    db: Session, *, workspace_id: uuid.UUID, tool_name: str, args: BaseModel
) -> dict[str, object]:
    seed_business_sample_data(db, workspace_id)
    if tool_name == "search_documents":
        assert isinstance(args, SearchDocsInput)
        hits = search_workspace_chunks(
            db, workspace_id=workspace_id, query=args.query, top_k=args.top_k
        )
        return {
            "count": len(hits),
            "matches": [
                {"filename": h.filename, "page": h.page_number, "score": h.similarity_score}
                for h in hits
            ],
        }

    if tool_name == "retrieve_customer_details":
        assert isinstance(args, CustomerLookupInput)
        stmt = select(BizCustomer).where(BizCustomer.workspace_id == workspace_id)
        if args.tier:
            stmt = stmt.where(BizCustomer.tier == args.tier)
        customers = list(db.scalars(stmt).all())
        return {
            "customers": [
                {
                    "name": c.name,
                    "tier": c.tier,
                    "region": c.region,
                    "annual_contract_value": c.annual_contract_value,
                }
                for c in customers
            ]
        }

    if tool_name == "calculate_revenue_summaries":
        assert isinstance(args, RevenueSummaryInput)
        stmt = select(
            func.count(BizCustomer.id),
            func.coalesce(func.sum(BizCustomer.annual_contract_value), 0.0),
        ).where(BizCustomer.workspace_id == workspace_id)
        if args.region:
            stmt = stmt.where(BizCustomer.region == args.region)
        count, total_acv = db.execute(stmt).one()
        return {"customer_count": int(count), "total_acv": float(total_acv)}

    if tool_name == "retrieve_invoice_metadata":
        assert isinstance(args, InvoiceMetadataInput)
        stmt = select(BizInvoice).where(BizInvoice.workspace_id == workspace_id)
        if args.status:
            stmt = stmt.where(BizInvoice.status == args.status)
        invoices = list(db.scalars(stmt).all())
        return {
            "invoices": [
                {
                    "invoice_number": inv.invoice_number,
                    "amount": inv.amount,
                    "status": inv.status,
                    "issued_date": inv.issued_date,
                }
                for inv in invoices
            ]
        }

    if tool_name == "generate_report":
        assert isinstance(args, GenerateReportInput)
        count, total_acv = db.execute(
            select(
                func.count(BizCustomer.id),
                func.coalesce(func.sum(BizCustomer.annual_contract_value), 0.0),
            ).where(BizCustomer.workspace_id == workspace_id)
        ).one()
        return {
            "title": args.title,
            "published_externally": args.publish_external,
            "summary": f"Report '{args.title}' covers {int(count)} accounts totaling ${float(total_acv):,.2f} ACV.",
        }

    raise OpsPilotError(
        message="Tool execution handler not found.",
        code="tool_not_found",
        status_code=status.HTTP_404_NOT_FOUND,
    )


def run_allowlisted_tool(
    db: Session,
    *,
    workspace_id: uuid.UUID,
    user: User,
    role_name: str,
    tool_name: str,
    raw_arguments: dict[str, object],
) -> tuple[ToolRun, ApprovalRequest | None]:
    """Authorize, validate inputs, gate consequential actions, execute safely, and audit."""
    tool_def = ALLOWLISTED_TOOLS.get(tool_name)
    if not tool_def:
        raise OpsPilotError(
            message=f"Tool '{tool_name}' is not in the allowlisted registry.",
            code="tool_not_allowlisted",
            status_code=status.HTTP_400_BAD_REQUEST,
        )

    if role_name not in tool_def.allowed_roles:
        raise OpsPilotError(
            message=f"Role '{role_name}' cannot execute tool '{tool_name}'.",
            code="insufficient_role",
            status_code=status.HTTP_403_FORBIDDEN,
        )

    try:
        validated_args = tool_def.input_model.model_validate(raw_arguments)
    except ValidationError as exc:
        raise OpsPilotError(
            message=f"Invalid tool arguments: {exc.errors()[0]['msg']}",
            code="invalid_tool_arguments",
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        ) from exc

    requires_approval = (
        tool_name == "generate_report"
        and isinstance(validated_args, GenerateReportInput)
        and validated_args.publish_external
    )

    if requires_approval:
        tool_run = ToolRun(
            workspace_id=workspace_id,
            user_id=user.id,
            tool_name=tool_name,
            status="awaiting_approval",
            input_payload=validated_args.model_dump(mode="json"),
            output_payload={},
            duration_ms=0,
        )
        db.add(tool_run)
        db.flush()

        approval = ApprovalRequest(
            tool_run_id=tool_run.id,
            workspace_id=workspace_id,
            requested_by=user.id,
            status="pending",
            action_summary=f"Publish external report '{validated_args.title}'",
        )
        db.add(approval)
        record_audit_event(
            db,
            event_type="approval_requested",
            resource_type="approval_request",
            resource_id=str(approval.id),
            actor_user_id=user.id,
            workspace_id=workspace_id,
            metadata={"tool_name": tool_name},
        )
        db.commit()
        db.refresh(tool_run)
        db.refresh(approval)
        return tool_run, approval

    start = time.perf_counter()
    output = _execute_tool_impl(db, workspace_id=workspace_id, tool_name=tool_name, args=validated_args)
    duration_ms = int((time.perf_counter() - start) * 1000)

    tool_run = ToolRun(
        workspace_id=workspace_id,
        user_id=user.id,
        tool_name=tool_name,
        status="completed",
        input_payload=validated_args.model_dump(mode="json"),
        output_payload=output,
        duration_ms=duration_ms,
    )
    db.add(tool_run)
    db.flush()
    record_audit_event(
        db,
        event_type="tool_executed",
        resource_type="tool_run",
        resource_id=str(tool_run.id),
        actor_user_id=user.id,
        workspace_id=workspace_id,
        metadata={"tool_name": tool_name},
    )
    db.commit()
    db.refresh(tool_run)
    return tool_run, None


def decide_approval_request(
    db: Session,
    *,
    workspace_id: uuid.UUID,
    approval_id: uuid.UUID,
    reviewer: User,
    decision: str,
    reason: str | None,
) -> tuple[ApprovalRequest, ToolRun]:
    """Approve or reject a pending consequential tool request (Admin/Manager only)."""
    approval = db.scalar(
        select(ApprovalRequest).where(
            ApprovalRequest.id == approval_id,
            ApprovalRequest.workspace_id == workspace_id,
        )
    )
    if not approval:
        raise OpsPilotError(
            message="Approval request not found in this workspace.",
            code="approval_not_found",
            status_code=status.HTTP_404_NOT_FOUND,
        )
    if approval.status != "pending":
        raise OpsPilotError(
            message="Approval request has already been decided.",
            code="approval_already_decided",
            status_code=status.HTTP_409_CONFLICT,
        )

    tool_run = db.scalar(select(ToolRun).where(ToolRun.id == approval.tool_run_id))
    assert tool_run is not None

    approval.reviewed_by = reviewer.id
    approval.decision_reason = reason
    approval.reviewed_at = datetime.now(UTC)

    if decision == "reject":
        approval.status = "rejected"
        tool_run.status = "rejected"
    else:
        approval.status = "approved"
        tool_def = ALLOWLISTED_TOOLS[tool_run.tool_name]
        validated_args = tool_def.input_model.model_validate(tool_run.input_payload)
        start = time.perf_counter()
        output = _execute_tool_impl(
            db, workspace_id=workspace_id, tool_name=tool_run.tool_name, args=validated_args
        )
        tool_run.duration_ms = int((time.perf_counter() - start) * 1000)
        tool_run.output_payload = output
        tool_run.status = "completed"

    record_audit_event(
        db,
        event_type=f"approval_{approval.status}",
        resource_type="approval_request",
        resource_id=str(approval.id),
        actor_user_id=reviewer.id,
        workspace_id=workspace_id,
        metadata={"tool_run_id": str(tool_run.id), "decision": approval.status},
    )
    db.commit()
    db.refresh(approval)
    db.refresh(tool_run)
    return approval, tool_run
