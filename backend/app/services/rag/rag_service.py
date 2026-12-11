"""End-to-end RAG chat service: conversations, retrieval, generation, citations, SSE, and feedback."""

import json
import time
import uuid
from collections.abc import Iterator

from fastapi import status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.exceptions import OpsPilotError
from app.core.logging import request_id_ctx
from app.models.chat import Conversation, Message, MessageCitation, UserFeedback
from app.models.user import User
from app.schemas.chat import (
    ChatQueryResponse,
    CitationOut,
    ConversationDetailResponse,
    ConversationSummary,
    FeedbackResponse,
    MessageOut,
)
from app.services.llm.providers import LLMProvider, get_llm_provider
from app.services.rag.citation_mapper import extract_verified_citations
from app.services.rag.context_builder import (
    SYSTEM_PROMPT,
    build_langchain_rag_chain,
    build_langchain_rag_stream_chain,
    build_rag_prompt,
)
from app.services.retrieval.vector_search import search_workspace_chunks

INSUFFICIENT_EVIDENCE_MSG = (
    "I do not have sufficient evidence in the uploaded workspace documents to answer this question."
)


def _message_to_out(msg: Message) -> MessageOut:
    return MessageOut(
        id=msg.id,
        role=msg.role,
        content=msg.content,
        model_name=msg.model_name,
        latency_ms=msg.latency_ms,
        token_usage=msg.token_usage,
        trace_id=msg.trace_id,
        insufficient_evidence=msg.insufficient_evidence,
        created_at=msg.created_at,
        citations=[
            CitationOut(
                citation_index=c.citation_index,
                chunk_id=c.chunk_id,
                filename=c.filename,
                page_number=c.page_number,
                section_title=c.section_title,
                similarity_score=c.similarity_score,
                excerpt=c.excerpt,
            )
            for c in sorted(msg.citations, key=lambda item: item.citation_index)
        ],
    )


def list_conversations(
    db: Session, *, workspace_id: uuid.UUID, user_id: uuid.UUID
) -> list[ConversationSummary]:
    stmt = (
        select(Conversation)
        .where(Conversation.workspace_id == workspace_id, Conversation.user_id == user_id)
        .order_by(Conversation.created_at.desc())
    )
    return [ConversationSummary.model_validate(c) for c in db.scalars(stmt).all()]


def create_conversation(
    db: Session, *, workspace_id: uuid.UUID, user_id: uuid.UUID, title: str
) -> ConversationSummary:
    conv = Conversation(workspace_id=workspace_id, user_id=user_id, title=title.strip()[:200])
    db.add(conv)
    db.commit()
    db.refresh(conv)
    return ConversationSummary.model_validate(conv)


def get_conversation_detail(
    db: Session, *, workspace_id: uuid.UUID, user_id: uuid.UUID, conversation_id: uuid.UUID
) -> ConversationDetailResponse:
    conv = db.scalar(
        select(Conversation).where(
            Conversation.id == conversation_id,
            Conversation.workspace_id == workspace_id,
            Conversation.user_id == user_id,
        )
    )
    if not conv:
        raise OpsPilotError(
            message="Conversation not found in this workspace.",
            code="conversation_not_found",
            status_code=status.HTTP_404_NOT_FOUND,
        )
    return ConversationDetailResponse(
        id=conv.id,
        workspace_id=conv.workspace_id,
        title=conv.title,
        created_at=conv.created_at,
        messages=[_message_to_out(m) for m in conv.messages],
    )


def delete_conversation(
    db: Session, *, workspace_id: uuid.UUID, user_id: uuid.UUID, conversation_id: uuid.UUID
) -> None:
    conv = db.scalar(
        select(Conversation).where(
            Conversation.id == conversation_id,
            Conversation.workspace_id == workspace_id,
            Conversation.user_id == user_id,
        )
    )
    if not conv:
        raise OpsPilotError(
            message="Conversation not found in this workspace.",
            code="conversation_not_found",
            status_code=status.HTTP_404_NOT_FOUND,
        )
    db.delete(conv)
    db.commit()


def _resolve_conversation(
    db: Session,
    *,
    workspace_id: uuid.UUID,
    user_id: uuid.UUID,
    conversation_id: uuid.UUID | None,
    query: str,
) -> Conversation:
    if conversation_id:
        conv = db.scalar(
            select(Conversation).where(
                Conversation.id == conversation_id,
                Conversation.workspace_id == workspace_id,
                Conversation.user_id == user_id,
            )
        )
        if not conv:
            raise OpsPilotError(
                message="Conversation not found in this workspace.",
                code="conversation_not_found",
                status_code=status.HTTP_404_NOT_FOUND,
            )
        return conv

    conv = Conversation(workspace_id=workspace_id, user_id=user_id, title=query.strip()[:80])
    db.add(conv)
    db.flush()
    return conv


def execute_rag_query(
    db: Session,
    *,
    workspace_id: uuid.UUID,
    user: User,
    query: str,
    conversation_id: uuid.UUID | None = None,
    top_k: int = 5,
    min_score: float = 0.15,
    file_type: str | None = None,
    llm_provider: LLMProvider | None = None,
) -> ChatQueryResponse:
    """Run workspace-filtered retrieval + grounded generation + verified citation storage."""
    start = time.perf_counter()
    trace_id = request_id_ctx.get()
    if trace_id == "-":
        trace_id = str(uuid.uuid4())

    conv = _resolve_conversation(
        db,
        workspace_id=workspace_id,
        user_id=user.id,
        conversation_id=conversation_id,
        query=query,
    )
    user_msg = Message(conversation_id=conv.id, role="user", content=query, trace_id=trace_id)
    db.add(user_msg)
    db.flush()

    chunks = search_workspace_chunks(
        db,
        workspace_id=workspace_id,
        query=query,
        top_k=top_k,
        min_score=min_score,
        file_type=file_type,
    )

    if not chunks:
        latency_ms = int((time.perf_counter() - start) * 1000)
        assistant_msg = Message(
            conversation_id=conv.id,
            role="assistant",
            content=INSUFFICIENT_EVIDENCE_MSG,
            model_name="grounded-guard",
            latency_ms=latency_ms,
            token_usage=0,
            trace_id=trace_id,
            insufficient_evidence=True,
        )
        db.add(assistant_msg)
        db.commit()
        db.refresh(assistant_msg)
        return ChatQueryResponse(
            conversation_id=conv.id,
            message=_message_to_out(assistant_msg),
        )

    provider = llm_provider or get_llm_provider()
    user_prompt, chunk_map = build_rag_prompt(query, chunks)
    rag_chain = build_langchain_rag_chain(provider)
    llm_res = rag_chain.invoke({"system_prompt": SYSTEM_PROMPT, "user_prompt": user_prompt})

    cleaned_answer, verified_citations = extract_verified_citations(llm_res.text, chunk_map)
    insufficient = "do not have sufficient evidence" in cleaned_answer.lower() or not verified_citations

    latency_ms = int((time.perf_counter() - start) * 1000)
    assistant_msg = Message(
        conversation_id=conv.id,
        role="assistant",
        content=cleaned_answer,
        model_name=llm_res.model_name,
        latency_ms=latency_ms,
        token_usage=llm_res.token_usage,
        trace_id=trace_id,
        insufficient_evidence=insufficient,
    )
    db.add(assistant_msg)
    db.flush()

    for vc in verified_citations:
        db.add(
            MessageCitation(
                message_id=assistant_msg.id,
                chunk_id=vc.chunk.chunk_id,
                citation_index=vc.citation_index,
                filename=vc.chunk.filename,
                page_number=vc.chunk.page_number,
                section_title=vc.chunk.section_title,
                similarity_score=vc.chunk.similarity_score,
                excerpt=vc.chunk.content[:300],
            )
        )

    db.commit()
    db.refresh(assistant_msg)
    return ChatQueryResponse(
        conversation_id=conv.id,
        message=_message_to_out(assistant_msg),
    )


def stream_rag_sse(response: ChatQueryResponse) -> Iterator[str]:
    """Emit SSE events (token, citations, done) for a precomputed RAG response."""
    words = response.message.content.split(" ")
    for idx, word in enumerate(words):
        delta = word if idx == len(words) - 1 else word + " "
        yield f"data: {json.dumps({'type': 'token', 'delta': delta})}\n\n"

    citations_payload = [c.model_dump(mode="json") for c in response.message.citations]
    yield f"data: {json.dumps({'type': 'citations', 'citations': citations_payload})}\n\n"
    yield (
        f"data: {json.dumps({'type': 'done', 'conversation_id': str(response.conversation_id), 'message_id': str(response.message.id), 'insufficient_evidence': response.message.insufficient_evidence})}\n\n"
    )


def stream_rag_query_live(
    db: Session,
    *,
    workspace_id: uuid.UUID,
    user: User,
    query: str,
    conversation_id: uuid.UUID | None = None,
    top_k: int = 5,
    min_score: float = 0.15,
    file_type: str | None = None,
    llm_provider: LLMProvider | None = None,
) -> Iterator[str]:
    """Retrieve context and stream live LLM tokens over SSE, persisting citations on completion."""
    start = time.perf_counter()
    trace_id = request_id_ctx.get()
    if trace_id == "-":
        trace_id = str(uuid.uuid4())

    conv = _resolve_conversation(
        db,
        workspace_id=workspace_id,
        user_id=user.id,
        conversation_id=conversation_id,
        query=query,
    )
    db.add(Message(conversation_id=conv.id, role="user", content=query, trace_id=trace_id))
    db.flush()

    chunks = search_workspace_chunks(
        db,
        workspace_id=workspace_id,
        query=query,
        top_k=top_k,
        min_score=min_score,
        file_type=file_type,
    )

    if not chunks:
        latency_ms = int((time.perf_counter() - start) * 1000)
        assistant_msg = Message(
            conversation_id=conv.id,
            role="assistant",
            content=INSUFFICIENT_EVIDENCE_MSG,
            model_name="grounded-guard",
            latency_ms=latency_ms,
            token_usage=0,
            trace_id=trace_id,
            insufficient_evidence=True,
        )
        db.add(assistant_msg)
        db.commit()
        db.refresh(assistant_msg)
        yield from stream_rag_sse(
            ChatQueryResponse(conversation_id=conv.id, message=_message_to_out(assistant_msg))
        )
        return

    provider = llm_provider or get_llm_provider()
    user_prompt, chunk_map = build_rag_prompt(query, chunks)
    rag_stream_chain = build_langchain_rag_stream_chain(provider)

    collected: list[str] = []
    for delta in rag_stream_chain.stream({"system_prompt": SYSTEM_PROMPT, "user_prompt": user_prompt}):
        collected.append(delta)
        yield f"data: {json.dumps({'type': 'token', 'delta': delta})}\n\n"

    raw_text = "".join(collected).strip() or INSUFFICIENT_EVIDENCE_MSG
    cleaned_answer, verified_citations = extract_verified_citations(raw_text, chunk_map)
    insufficient = "do not have sufficient evidence" in cleaned_answer.lower() or not verified_citations
    latency_ms = int((time.perf_counter() - start) * 1000)

    assistant_msg = Message(
        conversation_id=conv.id,
        role="assistant",
        content=cleaned_answer,
        model_name=provider.model_name,
        latency_ms=latency_ms,
        token_usage=len(raw_text.split()),
        trace_id=trace_id,
        insufficient_evidence=insufficient,
    )
    db.add(assistant_msg)
    db.flush()

    for vc in verified_citations:
        db.add(
            MessageCitation(
                message_id=assistant_msg.id,
                chunk_id=vc.chunk.chunk_id,
                citation_index=vc.citation_index,
                filename=vc.chunk.filename,
                page_number=vc.chunk.page_number,
                section_title=vc.chunk.section_title,
                similarity_score=vc.chunk.similarity_score,
                excerpt=vc.chunk.content[:300],
            )
        )
    db.commit()
    db.refresh(assistant_msg)

    msg_out = _message_to_out(assistant_msg)
    citations_payload = [c.model_dump(mode="json") for c in msg_out.citations]
    yield f"data: {json.dumps({'type': 'citations', 'citations': citations_payload})}\n\n"
    yield (
        f"data: {json.dumps({'type': 'done', 'conversation_id': str(conv.id), 'message_id': str(assistant_msg.id), 'model_name': provider.model_name, 'insufficient_evidence': insufficient})}\n\n"
    )


def record_message_feedback(
    db: Session,
    *,
    workspace_id: uuid.UUID,
    user_id: uuid.UUID,
    message_id: uuid.UUID,
    rating: str,
    comment: str | None,
) -> FeedbackResponse:
    msg = db.scalar(
        select(Message)
        .join(Conversation, Message.conversation_id == Conversation.id)
        .where(Message.id == message_id, Conversation.workspace_id == workspace_id)
    )
    if not msg:
        raise OpsPilotError(
            message="Message not found in this workspace.",
            code="message_not_found",
            status_code=status.HTTP_404_NOT_FOUND,
        )

    fb = UserFeedback(
        message_id=msg.id,
        user_id=user_id,
        rating=rating,
        comment=comment,
    )
    db.add(fb)
    db.commit()
    db.refresh(fb)
    return FeedbackResponse.model_validate(fb)
