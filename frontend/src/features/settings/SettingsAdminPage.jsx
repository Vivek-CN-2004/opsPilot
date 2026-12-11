import { useCallback, useEffect, useState } from "react";
import { Settings } from "lucide-react";

import { StatusBadge } from "../../components/StatusBadge";
import { addWorkspaceMember, listAuditLogs } from "../../services/apiClient";

export function SettingsAdminPage({ token, workspaceId, user, userRole }) {
  const [auditLogs, setAuditLogs] = useState([]);
  const [email, setEmail] = useState("");
  const [roleName, setRoleName] = useState("Member");
  const [notice, setNotice] = useState("");
  const [error, setError] = useState("");
  const isAdminOrManager = userRole === "Admin" || userRole === "Manager";

  const refreshLogs = useCallback(async () => {
    if (!isAdminOrManager) return;
    try {
      const logs = await listAuditLogs({ token, workspaceId });
      setAuditLogs(logs);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load audit logs.");
    }
  }, [token, workspaceId, isAdminOrManager]);

  useEffect(() => {
    refreshLogs();
  }, [refreshLogs]);

  async function handleAddMember(e) {
    e.preventDefault();
    setNotice("");
    setError("");
    try {
      const res = await addWorkspaceMember({ token, workspaceId, email, roleName });
      setNotice(`Assigned ${res.user_email} as ${res.role_name}.`);
      setEmail("");
      await refreshLogs();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to assign role.");
    }
  }

  return (
    <div className="space-y-6">
      <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs">
        <h2 className="flex items-center gap-2 text-sm font-semibold text-slate-900">
          <Settings className="h-4 w-4 text-emerald-600" />
          Profile &amp; Workspace Role
        </h2>
        <div className="mt-3 grid gap-3 text-xs sm:grid-cols-3">
          <div className="rounded-lg bg-slate-50 p-3">
            <span className="text-slate-500">User</span>
            <p className="mt-1 font-medium text-slate-900">{user?.full_name}</p>
          </div>
          <div className="rounded-lg bg-slate-50 p-3">
            <span className="text-slate-500">Email</span>
            <p className="mt-1 font-medium text-slate-900">{user?.email}</p>
          </div>
          <div className="rounded-lg bg-slate-50 p-3">
            <span className="text-slate-500">Active Role</span>
            <div className="mt-1">
              <StatusBadge tone="healthy">{userRole}</StatusBadge>
            </div>
          </div>
        </div>
      </section>

      {isAdminOrManager && (
        <>
          <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs">
            <h3 className="text-xs font-semibold uppercase tracking-wide text-slate-700">
              Assign Workspace Member Role
            </h3>
            <form onSubmit={handleAddMember} className="mt-3 flex flex-wrap gap-2">
              <input
                type="email"
                required
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="colleague@company.com"
                className="min-w-[200px] flex-1 rounded-lg border border-slate-200 px-3 py-1.5 text-xs"
              />
              <select
                value={roleName}
                onChange={(e) => setRoleName(e.target.value)}
                className="rounded-lg border border-slate-200 px-3 py-1.5 text-xs"
              >
                <option value="Member">Member</option>
                <option value="Manager">Manager</option>
                <option value="Admin">Admin</option>
              </select>
              <button
                type="submit"
                className="rounded-lg bg-slate-900 px-3.5 py-1.5 text-xs font-medium text-white hover:bg-slate-800"
              >
                Save Role
              </button>
            </form>
            {notice && <p className="mt-2 text-xs text-emerald-700">{notice}</p>}
            {error && <p className="mt-2 text-xs text-rose-600">{error}</p>}
          </section>

          <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs">
            <h3 className="text-xs font-semibold uppercase tracking-wide text-slate-700">
              Workspace Audit Log
            </h3>
            <div className="mt-3 space-y-2 text-xs">
              {auditLogs.map((ev) => (
                <div
                  key={ev.id}
                  className="flex flex-wrap items-center justify-between rounded-lg border border-slate-100 bg-slate-50 px-3 py-2"
                >
                  <span className="font-medium text-slate-800">
                    {ev.event_type} ({ev.resource_type})
                  </span>
                  <span className="text-slate-500">
                    {new Date(ev.created_at).toLocaleString()}
                  </span>
                </div>
              ))}
            </div>
          </section>
        </>
      )}
    </div>
  );
}
