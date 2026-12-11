import { useState } from "react";
import {
  Activity,
  Bot,
  Database,
  FileText,
  FlaskConical,
  GitBranch,
  LayoutDashboard,
  LogOut,
  Menu,
  Search,
  Settings,
  ShieldCheck,
  SlidersHorizontal,
  X,
} from "lucide-react";

const NAV_ITEMS = [
  { id: "dashboard", label: "Overview", icon: LayoutDashboard, enabled: true },
  { id: "documents", label: "Documents", icon: FileText, enabled: true },
  { id: "knowledge", label: "Knowledge RAG", icon: Search, enabled: true },
  { id: "chat", label: "AI Chat", icon: Bot, enabled: true },
  { id: "retrieval", label: "Retrieval Inspector", icon: SlidersHorizontal, enabled: true },
  { id: "sql", label: "SQL Assistant", icon: Database, enabled: true },
  { id: "workflows", label: "Workflows", icon: GitBranch, enabled: true },
  { id: "evaluations", label: "Evaluations", icon: Activity, enabled: true },
  { id: "nlp", label: "NLP Lab", icon: FlaskConical, enabled: true },
  { id: "settings", label: "Settings & Admin", icon: Settings, enabled: true },
];

export function AppShell({
  activeView,
  onSelectView,
  user,
  activeWorkspaceId,
  onSelectWorkspace,
  onLogout,
  environment,
  onRefresh,
  refreshing,
  children,
}) {
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);

  const sidebarContent = (
    <div className="flex h-full flex-col bg-slate-900 text-slate-100">
      <div className="flex items-center justify-between border-b border-slate-800 px-5 py-4">
        <div className="flex items-center gap-2.5">
          <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-emerald-500/15 text-emerald-400 ring-1 ring-emerald-500/30">
            <ShieldCheck className="h-4 w-4" aria-hidden="true" />
          </div>
          <div>
            <span className="block text-sm font-semibold tracking-tight text-white">OpsPilot</span>
            <span className="block text-[11px] text-slate-400">Enterprise AI Platform</span>
          </div>
        </div>
        <button
          type="button"
          onClick={() => setMobileMenuOpen(false)}
          className="rounded-md p-1 text-slate-400 hover:bg-slate-800 hover:text-white lg:hidden"
          aria-label="Close navigation menu"
        >
          <X className="h-5 w-5" />
        </button>
      </div>

      <div className="border-b border-slate-800 px-4 py-3">
        <p className="text-[11px] font-medium uppercase tracking-wider text-slate-400">Workspace</p>
        {user?.workspaces?.length ? (
          <select
            aria-label="Active workspace"
            value={activeWorkspaceId || ""}
            onChange={(e) => onSelectWorkspace(e.target.value)}
            className="mt-1.5 w-full rounded-lg border border-slate-700 bg-slate-800 px-2.5 py-1.5 text-xs text-slate-100"
          >
            {user.workspaces.map((ws) => (
              <option key={ws.workspace_id} value={ws.workspace_id}>
                {ws.workspace_name} ({ws.role})
              </option>
            ))}
          </select>
        ) : (
          <div className="mt-1.5 rounded-lg border border-slate-700/80 bg-slate-800/70 px-3 py-2 text-xs text-slate-300">
            Sign in to select workspace
          </div>
        )}
      </div>

      <nav className="flex-1 space-y-1 overflow-y-auto px-3 py-4" aria-label="Primary navigation">
        {NAV_ITEMS.map((item) => {
          const Icon = item.icon;
          const isActive = activeView === item.id;
          return (
            <button
              key={item.id}
              type="button"
              disabled={!item.enabled}
              onClick={() => {
                if (item.enabled) {
                  onSelectView(item.id);
                  setMobileMenuOpen(false);
                }
              }}
              className={`flex w-full items-center justify-between rounded-lg px-3 py-2 text-left text-sm transition ${
                isActive
                  ? "bg-emerald-500/15 font-medium text-emerald-300 ring-1 ring-emerald-500/30"
                  : item.enabled
                    ? "text-slate-300 hover:bg-slate-800 hover:text-white"
                    : "cursor-not-allowed text-slate-500"
              }`}
            >
              <span className="flex items-center gap-2.5">
                <Icon className="h-4 w-4 shrink-0" aria-hidden="true" />
                <span>{item.label}</span>
              </span>
              {!item.enabled && (
                <span className="rounded bg-slate-800 px-1.5 py-0.5 text-[10px] text-slate-400">
                  {item.phase}
                </span>
              )}
            </button>
          );
        })}
      </nav>

      <div className="border-t border-slate-800 p-4 text-xs text-slate-400">
        {user ? (
          <div className="flex items-center justify-between gap-2">
            <div className="min-w-0">
              <p className="truncate font-medium text-slate-200">{user.full_name}</p>
              <p className="truncate text-[11px] text-slate-500">{user.email}</p>
            </div>
            <button
              type="button"
              onClick={onLogout}
              title="Sign Out"
              aria-label="Sign Out"
              className="rounded-md p-1.5 text-slate-400 hover:bg-slate-800 hover:text-white"
            >
              <LogOut className="h-4 w-4" />
            </button>
          </div>
        ) : (
          <p className="text-[11px] text-slate-500">Environment: {environment || "local"}</p>
        )}
      </div>
    </div>
  );

  return (
    <div className="flex min-h-screen bg-slate-50">
      <aside className="hidden w-64 shrink-0 lg:block">{sidebarContent}</aside>

      {mobileMenuOpen && (
        <div className="fixed inset-0 z-40 flex lg:hidden">
          <div
            className="fixed inset-0 bg-slate-900/60"
            onClick={() => setMobileMenuOpen(false)}
            aria-hidden="true"
          />
          <aside className="relative z-50 w-64">{sidebarContent}</aside>
        </div>
      )}

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="flex items-center justify-between border-b border-slate-200 bg-white px-4 py-3 sm:px-6">
          <div className="flex items-center gap-3">
            <button
              type="button"
              onClick={() => setMobileMenuOpen(true)}
              className="rounded-lg border border-slate-200 p-1.5 text-slate-600 hover:bg-slate-100 lg:hidden"
              aria-label="Open navigation menu"
            >
              <Menu className="h-5 w-5" />
            </button>
            <div>
              <h1 className="text-base font-semibold text-slate-900 sm:text-lg">
                {NAV_ITEMS.find((n) => n.id === activeView)?.label || "OpsPilot"}
              </h1>
              <p className="text-xs text-slate-500">
                Enterprise AI Intelligence &amp; Automation Workspace
              </p>
            </div>
          </div>

          {activeView === "dashboard" && (
            <button
              type="button"
              onClick={onRefresh}
              disabled={refreshing}
              className="rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 shadow-xs transition hover:bg-slate-50 disabled:cursor-not-allowed disabled:opacity-60"
            >
              {refreshing ? "Checking..." : "Refresh Health"}
            </button>
          )}
        </header>

        <main className="mx-auto w-full max-w-6xl flex-1 p-4 sm:p-6">{children}</main>
      </div>
    </div>
  );
}
