"""LangGraph multi-step stateful workflow: retrieve -> synthesize -> human approval gate."""

import uuid
from typing import TypedDict

from langgraph.graph import END, START, StateGraph
from sqlalchemy.orm import Session

from app.models.tools import ApprovalRequest, ToolRun
from app.models.user import User
from app.services.audit_service import record_audit_event
from app.services.llm.providers import LLMProvider, get_llm_provider
from app.services.rag.citation_mapper import extract_verified_citations
from app.services.rag.context_builder import (
    SYSTEM_PROMPT,
    build_langchain_rag_chain,
    build_rag_prompt,
)
from app.services.retrieval.hybrid_rerank import run_inspected_retrieval
from app.services.retrieval.vector_search import RetrievedChunk


class ReportAgentState(TypedDict):
    """Typed state passed across LangGraph workflow nodes."""

    workspace_id: str
    user_id: str
    query: str
    report_title: str
    publish_external: bool
    retrieved_chunks: list[RetrievedChunk]
    draft_answer: str
    model_name: str
    citations: list[dict[str, object]]
    steps_executed: list[str]
    status: str
    tool_run_id: str | None
    approval_id: str | None


def run_langgraph_report_workflow(
    db: Session,
    *,
    workspace_id: uuid.UUID,
    user: User,
    query: str,
    report_title: str,
    publish_external: bool,
    llm_provider: LLMProvider | None = None,
) -> dict[str, object]:
    """Execute a stateful LangGraph agent workflow with conditional human approval gating."""
    provider = llm_provider or get_llm_provider()
    rag_chain = build_langchain_rag_chain(provider)

    def retrieve_node(state: ReportAgentState) -> dict[str, object]:
        _tid, inspected, _ms = run_inspected_retrieval(
            db,
            workspace_id=workspace_id,
            user_id=user.id,
            query=state["query"],
            mode="hybrid_rerank",
            top_k=4,
            min_score=0.1,
            record_trace=False,
        )
        return {
            "retrieved_chunks": [item.chunk for item in inspected],
            "steps_executed": [*state["steps_executed"], "retrieve_context"],
        }

    def synthesize_node(state: ReportAgentState) -> dict[str, object]:
        chunks = state["retrieved_chunks"]
        if not chunks:
            return {
                "draft_answer": (
                    "Insufficient evidence in workspace documents to compile this report."
                ),
                "model_name": "grounded-guard",
                "citations": [],
                "steps_executed": [*state["steps_executed"], "synthesize_report"],
            }

        user_prompt, chunk_map = build_rag_prompt(state["query"], chunks)
        llm_res = rag_chain.invoke({"system_prompt": SYSTEM_PROMPT, "user_prompt": user_prompt})
        cleaned, verified = extract_verified_citations(llm_res.text, chunk_map)
        return {
            "draft_answer": cleaned,
            "model_name": llm_res.model_name,
            "citations": [
                {
                    "citation_index": v.citation_index,
                    "filename": v.chunk.filename,
                    "page_number": v.chunk.page_number,
                }
                for v in verified
            ],
            "steps_executed": [*state["steps_executed"], "synthesize_report"],
        }

    def route_after_synthesis(state: ReportAgentState) -> str:
        return "create_approval_gate" if state["publish_external"] else "complete_workflow"

    def approval_gate_node(state: ReportAgentState) -> dict[str, object]:
        tool_run = ToolRun(
            workspace_id=workspace_id,
            user_id=user.id,
            tool_name="generate_report",
            status="awaiting_approval",
            input_payload={
                "title": state["report_title"],
                "publish_external": True,
                "query": state["query"],
            },
            output_payload={
                "draft_answer": state["draft_answer"],
                "citations": state["citations"],
                "model_name": state["model_name"],
            },
            duration_ms=0,
        )
        db.add(tool_run)
        db.flush()

        approval = ApprovalRequest(
            tool_run_id=tool_run.id,
            workspace_id=workspace_id,
            requested_by=user.id,
            status="pending",
            action_summary=f"LangGraph Report: {state['report_title']}",
        )
        db.add(approval)
        record_audit_event(
            db,
            event_type="langgraph_approval_requested",
            resource_type="approval_request",
            resource_id=str(approval.id),
            actor_user_id=user.id,
            workspace_id=workspace_id,
            metadata={"report_title": state["report_title"]},
        )
        db.commit()
        return {
            "status": "awaiting_approval",
            "tool_run_id": str(tool_run.id),
            "approval_id": str(approval.id),
            "steps_executed": [*state["steps_executed"], "create_approval_gate"],
        }

    def complete_node(state: ReportAgentState) -> dict[str, object]:
        tool_run = ToolRun(
            workspace_id=workspace_id,
            user_id=user.id,
            tool_name="langgraph_rag_report",
            status="completed",
            input_payload={"title": state["report_title"], "query": state["query"]},
            output_payload={
                "summary": state["draft_answer"],
                "citations": state["citations"],
                "model_name": state["model_name"],
            },
            duration_ms=0,
        )
        db.add(tool_run)
        db.flush()
        record_audit_event(
            db,
            event_type="langgraph_workflow_completed",
            resource_type="tool_run",
            resource_id=str(tool_run.id),
            actor_user_id=user.id,
            workspace_id=workspace_id,
            metadata={"report_title": state["report_title"]},
        )
        db.commit()
        return {
            "status": "completed",
            "tool_run_id": str(tool_run.id),
            "approval_id": None,
            "steps_executed": [*state["steps_executed"], "complete_workflow"],
        }

    builder = StateGraph(ReportAgentState)
    builder.add_node("retrieve_context", retrieve_node)
    builder.add_node("synthesize_report", synthesize_node)
    builder.add_node("create_approval_gate", approval_gate_node)
    builder.add_node("complete_workflow", complete_node)

    builder.add_edge(START, "retrieve_context")
    builder.add_edge("retrieve_context", "synthesize_report")
    builder.add_conditional_edges("synthesize_report", route_after_synthesis)
    builder.add_edge("create_approval_gate", END)
    builder.add_edge("complete_workflow", END)

    graph = builder.compile()
    final_state = graph.invoke(
        {
            "workspace_id": str(workspace_id),
            "user_id": str(user.id),
            "query": query,
            "report_title": report_title,
            "publish_external": publish_external,
            "retrieved_chunks": [],
            "draft_answer": "",
            "model_name": provider.model_name,
            "citations": [],
            "steps_executed": [],
            "status": "running",
            "tool_run_id": None,
            "approval_id": None,
        }
    )

    return {
        "status": final_state["status"],
        "report_title": report_title,
        "model_name": final_state["model_name"],
        "draft_answer": final_state["draft_answer"],
        "citations": final_state["citations"],
        "steps_executed": final_state["steps_executed"],
        "tool_run_id": final_state["tool_run_id"],
        "approval_id": final_state["approval_id"],
    }
