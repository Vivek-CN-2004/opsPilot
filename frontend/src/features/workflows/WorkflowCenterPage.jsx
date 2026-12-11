import { useCallback, useEffect, useState } from "react";
import { Check, GitBranch, ShieldAlert, X } from "lucide-react";

import { KpiCard } from "../../components/KpiCard";
import { StatusBadge } from "../../components/StatusBadge";
import {
  decideApproval,
  listApprovals,
  listWorkflows,
  runAllowlistedTool,
  runLangGraphAgent,
} from "../../services/apiClient";

export function WorkflowCenterPage({ token, workspaceId, userRole }) {
  const [workflows, setWorkflows] = useState([]);
  const [approvals, setApprovals] = useState([]);
  const [reportTitle, setReportTitle] = useState("Q4 Operations Summary");
  const [agentQuery, setAgentQuery] = useState("Summarize operational policies and targets");
  const [agentTrace, setAgentTrace] = useState(null);
  const [publishExternal, setPublishExternal] = useState(true);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const isReviewer = userRole === "Admin" || userRole === "Manager";

  const refresh = useCallback(async () => {
    try {
      const wf = await listWorkflows({ token, workspaceId });
      setWorkflows(wf);
      if (isReviewer) {
        const app = await listApprovals({ token, workspaceId });
        setApprovals(app);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load workflows.");
    }
  }, [token, workspaceId, isReviewer]);

  useEffect(() => {
    refresh();
  }, [refresh]);

  async function handleRunTool(toolName, args = {}) {
    setBusy(true);
    setError("");
    try {
      await runAllowlistedTool({ token, workspaceId, toolName, argumentsObj: args });
      await refresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Tool execution failed.");
    } finally {
      setBusy(false);
    }
  }

  async function handleRunLangGraph() {
    setBusy(true);
    setError("");
    try {
      const res = await runLangGraphAgent({
        token,
        workspaceId,
        query: agentQuery,
        reportTitle,
        publishExternal,
      });
      setAgentTrace(res);
      await refresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : "LangGraph agent workflow failed.");
    } finally {
      setBusy(false);
    }
  }

  async function handleDecision(approvalId, decision) {
    setBusy(true);
    try {
      await decideApproval({ token, workspaceId, approvalId, decision });
      await refresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Approval update failed.");
    } finally {
      setBusy(false);
    }
  }

  const pendingApprovals = approvals.filter((a) => a.status === "pending");

  return (
    <div className="space-y-6">
      <section className="grid gap-4 sm:grid-cols-3">
        <KpiCard
          title="Workflow Runs"
          value={workflows.length}
          subtitle="Allowlisted tool & SQL executions"
          icon={GitBranch}
          badge={<StatusBadge tone="neutral">Audited</StatusBadge>}
        />
        <KpiCard
          title="Completed Runs"
          value={workflows.filter((w) => w.status === "completed").length}
          subtitle="Verified output schemas"
          icon={Check}
          badge={<StatusBadge tone="healthy">Safe</StatusBadge>}
        />
        <KpiCard
          title="Human Review Queue"
          value={isReviewer ? pendingApprovals.length : "Admin/Mgr"}
          subtitle="Consequential action gate"
          icon={ShieldAlert}
          badge={
            <StatusBadge tone={pendingApprovals.length > 0 ? "warning" : "neutral"}>
              {pendingApprovals.length > 0 ? "Action Needed" : "Clear"}
            </StatusBadge>
          }
        />
      </section>

      <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs">
        <h2 className="text-sm font-semibold text-slate-900">Launch Safe Workflow / Tool</h2>
        <div className="mt-3 flex flex-wrap items-center gap-3">
          <button
            type="button"
            disabled={busy}
            onClick={() => handleRunTool("calculate_revenue_summaries")}
            className="rounded-lg border border-slate-200 bg-slate-50 px-3 py-2 text-xs font-medium text-slate-800 hover:bg-slate-100"
          >
            Calculate Revenue Summary
          </button>
          <input
            type="text"
            value={reportTitle}
            onChange={(e) => setReportTitle(e.target.value)}
            className="rounded-lg border border-slate-200 px-3 py-1.5 text-xs"
            placeholder="Report title"
          />
          <label className="flex items-center gap-1.5 text-xs text-slate-700">
            <input
              type="checkbox"
              checked={publishExternal}
              onChange={(e) => setPublishExternal(e.target.checked)}
            />
            Publish externally (requires approval)
          </label>
          <button
            type="button"
            disabled={busy}
            onClick={() =>
              handleRunTool("generate_report", {
                title: reportTitle,
                publish_external: publishExternal,
              })
            }
            className="rounded-lg bg-slate-900 px-3.5 py-2 text-xs font-medium text-white hover:bg-slate-800"
          >
            Run Report Workflow
          </button>
        </div>

        <div className="mt-4 border-t border-slate-100 pt-4">
          <p className="text-xs font-semibold text-slate-700">LangGraph Stateful RAG Agent</p>
          <div className="mt-2 flex flex-wrap gap-2">
            <input
              type="text"
              value={agentQuery}
              onChange={(e) => setAgentQuery(e.target.value)}
              className="min-w-[220px] flex-1 rounded-lg border border-slate-200 px-3 py-1.5 text-xs"
              placeholder="Topic for LangGraph report synthesis..."
            />
            <button
              type="button"
              disabled={busy}
              onClick={handleRunLangGraph}
              className="rounded-lg bg-emerald-700 px-3.5 py-2 text-xs font-medium text-white hover:bg-emerald-800"
            >
              Run LangGraph Agent
            </button>
          </div>
          {agentTrace && (
            <div className="mt-3 rounded-lg border border-emerald-200 bg-emerald-50/50 p-3 text-xs">
              <p className="font-semibold text-emerald-900">
                LangGraph Nodes: {agentTrace.steps_executed.join(" → ")} ({agentTrace.status})
              </p>
              <p className="mt-1 whitespace-pre-wrap text-slate-700">{agentTrace.draft_answer}</p>
            </div>
          )}
        </div>
        {error && <p className="mt-2 text-xs text-rose-600">{error}</p>}
      </section>

      <section className="grid gap-5 lg:grid-cols-2">
        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs">
          <h3 className="text-xs font-semibold uppercase tracking-wide text-slate-700">
            Active Workflow Queue &amp; History
          </h3>
          <div className="mt-3 space-y-2.5">
            {workflows.length === 0 ? (
              <p className="text-xs text-slate-500">No workflow runs recorded yet.</p>
            ) : (
              workflows.map((wf) => (
                <div key={wf.id} className="rounded-lg border border-slate-100 bg-slate-50 p-3 text-xs">
                  <div className="flex items-center justify-between">
                    <span className="font-semibold text-slate-900">{wf.tool_name}</span>
                    <StatusBadge
                      tone={
                        wf.status === "completed"
                          ? "healthy"
                          : wf.status === "awaiting_approval"
                            ? "warning"
                            : "danger"
                      }
                    >
                      {wf.status}
                    </StatusBadge>
                  </div>
                  <p className="mt-1 text-slate-600">
                    {wf.output_payload?.summary || JSON.stringify(wf.input_payload)}
                  </p>
                </div>
              ))
            )}
          </div>
        </div>

        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs">
          <h3 className="text-xs font-semibold uppercase tracking-wide text-slate-700">
            Human Review Required
          </h3>
          {!isReviewer ? (
            <p className="mt-3 text-xs text-slate-500">
              Only Workspace Admins and Managers can review consequential approvals.
            </p>
          ) : approvals.length === 0 ? (
            <p className="mt-3 text-xs text-slate-500">No approval requests in queue.</p>
          ) : (
            <div className="mt-3 space-y-2.5">
              {approvals.map((app) => (
                <div key={app.id} className="rounded-lg border border-slate-200 bg-slate-50 p-3 text-xs">
                  <div className="flex items-center justify-between">
                    <span className="font-semibold text-slate-900">{app.action_summary}</span>
                    <StatusBadge
                      tone={
                        app.status === "approved"
                          ? "healthy"
                          : app.status === "pending"
                            ? "warning"
                            : "danger"
                      }
                    >
                      {app.status}
                    </StatusBadge>
                  </div>
                  {app.status === "pending" && (
                    <div className="mt-2.5 flex gap-2">
                      <button
                        type="button"
                        onClick={() => handleDecision(app.id, "approve")}
                        className="inline-flex items-center gap-1 rounded bg-emerald-700 px-2.5 py-1 text-white hover:bg-emerald-800"
                      >
                        <Check className="h-3.5 w-3.5" />
                        Approve
                      </button>
                      <button
                        type="button"
                        onClick={() => handleDecision(app.id, "reject")}
                        className="inline-flex items-center gap-1 rounded bg-rose-600 px-2.5 py-1 text-white hover:bg-rose-700"
                      >
                        <X className="h-3.5 w-3.5" />
                        Reject
                      </button>
                    </div>
                  )}
                </div>
              ))}
            </div>
          )}
        </div>
      </section>
    </div>
  );
}
