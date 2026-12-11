"""Workspace observability metrics endpoint."""

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import WorkspaceContext, require_workspace_role
from app.db.session import get_db
from app.models.chat import Conversation, Message, UserFeedback
from app.models.chunk import DocumentChunk
from app.models.document import Document
from app.models.tools import ApprovalRequest, ToolRun

router = APIRouter(prefix="/observability", tags=["observability"])


class WorkspaceMetricsResponse(BaseModel):
    documents_total: int
    documents_indexed: int
    chunks_total: int
    conversations_total: int
    assistant_messages_total: int
    avg_rag_latency_ms: float
    total_tokens_used: int
    helpful_feedback: int
    incorrect_feedback: int
    tool_runs_total: int
    pending_approvals: int


@router.get("/metrics", response_model=WorkspaceMetricsResponse)
def get_workspace_metrics(
    ctx: WorkspaceContext = Depends(require_workspace_role("Admin", "Manager", "Member")),
    db: Session = Depends(get_db),
) -> WorkspaceMetricsResponse:
    ws_id = ctx.workspace_id
    docs_total = int(
        db.scalar(
            select(func.count(Document.id)).where(
                Document.workspace_id == ws_id, Document.status != "deleted"
            )
        )
        or 0
    )
    docs_indexed = int(
        db.scalar(
            select(func.count(Document.id)).where(
                Document.workspace_id == ws_id, Document.status == "indexed"
            )
        )
        or 0
    )
    chunks_total = int(
        db.scalar(select(func.count(DocumentChunk.id)).where(DocumentChunk.workspace_id == ws_id))
        or 0
    )
    convs_total = int(
        db.scalar(select(func.count(Conversation.id)).where(Conversation.workspace_id == ws_id))
        or 0
    )

    msg_stats = db.execute(
        select(
            func.count(Message.id),
            func.coalesce(func.avg(Message.latency_ms), 0.0),
            func.coalesce(func.sum(Message.token_usage), 0),
        )
        .join(Conversation, Message.conversation_id == Conversation.id)
        .where(Conversation.workspace_id == ws_id, Message.role == "assistant")
    ).one()

    helpful = int(
        db.scalar(
            select(func.count(UserFeedback.id))
            .join(Message, UserFeedback.message_id == Message.id)
            .join(Conversation, Message.conversation_id == Conversation.id)
            .where(Conversation.workspace_id == ws_id, UserFeedback.rating == "helpful")
        )
        or 0
    )
    incorrect = int(
        db.scalar(
            select(func.count(UserFeedback.id))
            .join(Message, UserFeedback.message_id == Message.id)
            .join(Conversation, Message.conversation_id == Conversation.id)
            .where(Conversation.workspace_id == ws_id, UserFeedback.rating == "incorrect")
        )
        or 0
    )
    tool_runs_total = int(
        db.scalar(select(func.count(ToolRun.id)).where(ToolRun.workspace_id == ws_id)) or 0
    )
    pending_approvals = int(
        db.scalar(
            select(func.count(ApprovalRequest.id)).where(
                ApprovalRequest.workspace_id == ws_id, ApprovalRequest.status == "pending"
            )
        )
        or 0
    )

    return WorkspaceMetricsResponse(
        documents_total=docs_total,
        documents_indexed=docs_indexed,
        chunks_total=chunks_total,
        conversations_total=convs_total,
        assistant_messages_total=int(msg_stats[0]),
        avg_rag_latency_ms=round(float(msg_stats[1]), 2),
        total_tokens_used=int(msg_stats[2]),
        helpful_feedback=helpful,
        incorrect_feedback=incorrect,
        tool_runs_total=tool_runs_total,
        pending_approvals=pending_approvals,
    )
