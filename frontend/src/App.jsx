import { useCallback, useEffect, useState } from "react";

import { AppShell } from "./app/AppShell";
import { AuthCard } from "./features/auth/AuthCard";
import { ChatPage } from "./features/chat/ChatPage";
import { FoundationStatusPage } from "./features/dashboard/FoundationStatusPage";
import { DocumentLibraryPage } from "./features/documents/DocumentLibraryPage";
import { EvaluationPage } from "./features/evaluation/EvaluationPage";
import { KnowledgeWorkspacePage } from "./features/knowledge/KnowledgeWorkspacePage";
import { NlpLabPage } from "./features/nlp_lab/NlpLabPage";
import { RetrievalInspectorPage } from "./features/retrieval/RetrievalInspectorPage";
import { SettingsAdminPage } from "./features/settings/SettingsAdminPage";
import { SqlAssistantPage } from "./features/sql_assistant/SqlAssistantPage";
import { WorkflowCenterPage } from "./features/workflows/WorkflowCenterPage";
import { fetchCurrentUser, fetchSystemSnapshot } from "./services/apiClient";

export function App() {
  const [activeView, setActiveView] = useState("dashboard");
  const [snapshot, setSnapshot] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const [token, setToken] = useState(() => localStorage.getItem("opspilot_token") || "");
  const [user, setUser] = useState(null);
  const [activeWorkspaceId, setActiveWorkspaceId] = useState("");

  const loadSnapshot = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const data = await fetchSystemSnapshot();
      setSnapshot(data);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to connect to backend API.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadSnapshot();
  }, [loadSnapshot]);

  useEffect(() => {
    if (!token) {
      setUser(null);
      setActiveWorkspaceId("");
      return;
    }
    fetchCurrentUser(token)
      .then((me) => {
        setUser(me);
        if (me.workspaces?.length) {
          setActiveWorkspaceId((prev) =>
            me.workspaces.some((w) => w.workspace_id === prev) ? prev : me.workspaces[0].workspace_id
          );
        }
      })
      .catch(() => {
        localStorage.removeItem("opspilot_token");
        setToken("");
      });
  }, [token]);

  function handleAuthenticated(accessToken) {
    localStorage.setItem("opspilot_token", accessToken);
    setToken(accessToken);
  }

  function handleLogout() {
    localStorage.removeItem("opspilot_token");
    setToken("");
    setUser(null);
    setActiveWorkspaceId("");
  }

  const activeWorkspace = user?.workspaces?.find((w) => w.workspace_id === activeWorkspaceId);
  const userRole = activeWorkspace?.role || "Member";

  function renderMainContent() {
    if (activeView === "dashboard") {
      return (
        <FoundationStatusPage
          snapshot={snapshot}
          loading={loading}
          error={error}
          onRetry={loadSnapshot}
          onNavigate={setActiveView}
        />
      );
    }

    if (!token || !activeWorkspaceId) {
      return <AuthCard onAuthenticated={handleAuthenticated} />;
    }

    switch (activeView) {
      case "documents":
        return (
          <DocumentLibraryPage
            token={token}
            workspaceId={activeWorkspaceId}
            userRole={userRole}
          />
        );
      case "knowledge":
        return <KnowledgeWorkspacePage token={token} workspaceId={activeWorkspaceId} />;
      case "chat":
        return (
          <ChatPage
            token={token}
            workspaceId={activeWorkspaceId}
            llmProvider={snapshot?.systemInfo?.llm_provider}
          />
        );
      case "retrieval":
        return <RetrievalInspectorPage token={token} workspaceId={activeWorkspaceId} />;
      case "sql":
        return <SqlAssistantPage token={token} workspaceId={activeWorkspaceId} />;
      case "workflows":
        return (
          <WorkflowCenterPage
            token={token}
            workspaceId={activeWorkspaceId}
            userRole={userRole}
          />
        );
      case "evaluations":
        return (
          <EvaluationPage
            token={token}
            workspaceId={activeWorkspaceId}
            userRole={userRole}
          />
        );
      case "nlp":
        return <NlpLabPage token={token} />;
      case "settings":
        return (
          <SettingsAdminPage
            token={token}
            workspaceId={activeWorkspaceId}
            user={user}
            userRole={userRole}
          />
        );
      default:
        return null;
    }
  }

  return (
    <AppShell
      activeView={activeView}
      onSelectView={setActiveView}
      user={user}
      activeWorkspaceId={activeWorkspaceId}
      onSelectWorkspace={setActiveWorkspaceId}
      onLogout={handleLogout}
      environment={snapshot?.systemInfo?.environment}
      onRefresh={loadSnapshot}
      refreshing={loading}
    >
      {renderMainContent()}
    </AppShell>
  );
}

export default App;
