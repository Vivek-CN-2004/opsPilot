"""RAG chat, conversation history, SSE streaming, and user feedback routes."""

import uuid

from fastapi import APIRouter, Depends, status
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.api.deps import WorkspaceContext, require_workspace_role
from app.core.rate_limit import enforce_rate_limit
from app.db.session import get_db
from app.schemas.chat import (
    ChatQueryRequest,
    ChatQueryResponse,
    ConversationCreateRequest,
    ConversationDetailResponse,
    ConversationSummary,
    FeedbackCreateRequest,
    FeedbackResponse,
)
from app.services.rag.rag_service import (
    create_conversation,
    delete_conversation,
    execute_rag_query,
    get_conversation_detail,
    list_conversations,
    record_message_feedback,
    stream_rag_query_live,
)

router = APIRouter(tags=["rag-chat"])


@router.get("/conversations", response_model=list[ConversationSummary])
def get_conversations(
    ctx: WorkspaceContext = Depends(require_workspace_role("Admin", "Manager", "Member")),
    db: Session = Depends(get_db),
) -> list[ConversationSummary]:
    """List conversations belonging to the current user in the active workspace."""
    return list_conversations(db, workspace_id=ctx.workspace_id, user_id=ctx.user.id)


@router.post("/conversations", response_model=ConversationSummary, status_code=status.HTTP_201_CREATED)
def start_conversation(
    payload: ConversationCreateRequest,
    ctx: WorkspaceContext = Depends(require_workspace_role("Admin", "Manager", "Member")),
    db: Session = Depends(get_db),
) -> ConversationSummary:
    """Create a new workspace-scoped conversation."""
    return create_conversation(
        db, workspace_id=ctx.workspace_id, user_id=ctx.user.id, title=payload.title
    )


@router.get("/conversations/{conversation_id}", response_model=ConversationDetailResponse)
def read_conversation(
    conversation_id: uuid.UUID,
    ctx: WorkspaceContext = Depends(require_workspace_role("Admin", "Manager", "Member")),
    db: Session = Depends(get_db),
) -> ConversationDetailResponse:
    """Fetch conversation history and verified citations."""
    return get_conversation_detail(
        db,
        workspace_id=ctx.workspace_id,
        user_id=ctx.user.id,
        conversation_id=conversation_id,
    )


@router.delete("/conversations/{conversation_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_conversation(
    conversation_id: uuid.UUID,
    ctx: WorkspaceContext = Depends(require_workspace_role("Admin", "Manager", "Member")),
    db: Session = Depends(get_db),
) -> None:
    """Delete a conversation and its messages."""
    delete_conversation(
        db,
        workspace_id=ctx.workspace_id,
        user_id=ctx.user.id,
        conversation_id=conversation_id,
    )


@router.post("/chat/query", response_model=ChatQueryResponse, dependencies=[Depends(enforce_rate_limit)])
def chat_query(
    payload: ChatQueryRequest,
    ctx: WorkspaceContext = Depends(require_workspace_role("Admin", "Manager", "Member")),
    db: Session = Depends(get_db),
):
    """Execute grounded RAG query (returns JSON or SSE stream when stream=true)."""
    if payload.stream:
        return StreamingResponse(
            stream_rag_query_live(
                db,
                workspace_id=ctx.workspace_id,
                user=ctx.user,
                query=payload.query,
                conversation_id=payload.conversation_id,
                top_k=payload.top_k,
                min_score=payload.min_score,
                file_type=payload.file_type,
            ),
            media_type="text/event-stream",
        )
    return execute_rag_query(
        db,
        workspace_id=ctx.workspace_id,
        user=ctx.user,
        query=payload.query,
        conversation_id=payload.conversation_id,
        top_k=payload.top_k,
        min_score=payload.min_score,
        file_type=payload.file_type,
    )


@router.post("/messages/{message_id}/feedback", response_model=FeedbackResponse)
def submit_feedback(
    message_id: uuid.UUID,
    payload: FeedbackCreateRequest,
    ctx: WorkspaceContext = Depends(require_workspace_role("Admin", "Manager", "Member")),
    db: Session = Depends(get_db),
) -> FeedbackResponse:
    """Record helpful/incorrect feedback on an assistant message."""
    return record_message_feedback(
        db,
        workspace_id=ctx.workspace_id,
        user_id=ctx.user.id,
        message_id=message_id,
        rating=payload.rating,
        comment=payload.comment,
    )
