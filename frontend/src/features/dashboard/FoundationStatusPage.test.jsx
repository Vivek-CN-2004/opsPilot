import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { FoundationStatusPage } from "./FoundationStatusPage";

const HEALTHY_SNAPSHOT = {
  health: { status: "ok", service: "OpsPilot", version: "0.1.0", environment: "development" },
  dbHealth: {
    status: "ok",
    connected: true,
    pgvector_installed: true,
    latency_ms: 4.2,
    detail: "Database connection healthy.",
  },
  systemInfo: {
    app_name: "OpsPilot",
    version: "0.1.0",
    environment: "development",
    api_prefix: "/api/v1",
    llm_provider: "ollama",
    embedding_provider: "sentence_transformers",
    embedding_model: "all-MiniLM-L6-v2",
    embedding_dim: 384,
  },
};

describe("FoundationStatusPage", () => {
  it("renders loading skeleton while waiting for health data", () => {
    render(<FoundationStatusPage snapshot={null} loading={true} error="" onRetry={vi.fn()} />);
    expect(screen.getByRole("status", { name: /loading system health/i })).toBeInTheDocument();
  });

  it("renders healthy API, database, and pgvector statuses", () => {
    render(
      <FoundationStatusPage
        snapshot={HEALTHY_SNAPSHOT}
        loading={false}
        error=""
        onRetry={vi.fn()}
      />
    );
    expect(screen.getByText("Online")).toBeInTheDocument();
    expect(screen.getByText("Connected")).toBeInTheDocument();
    expect(screen.getByText("Enabled")).toBeInTheDocument();
    expect(screen.getByText("ollama")).toBeInTheDocument();
  });

  it("displays database setup warning when PostgreSQL is not connected", () => {
    const dbDownSnapshot = {
      ...HEALTHY_SNAPSHOT,
      dbHealth: {
        status: "unhealthy",
        connected: false,
        pgvector_installed: false,
        latency_ms: null,
        detail: "Database unavailable.",
      },
    };
    render(
      <FoundationStatusPage
        snapshot={dbDownSnapshot}
        loading={false}
        error=""
        onRetry={vi.fn()}
      />
    );
    expect(screen.getByText(/PostgreSQL \/ Supabase Not Connected Yet/i)).toBeInTheDocument();
    expect(screen.getByText("503 Unavailable")).toBeInTheDocument();
  });

  it("renders error banner and triggers retry callback when backend fails", () => {
    const onRetry = vi.fn();
    render(
      <FoundationStatusPage
        snapshot={null}
        loading={false}
        error="Failed to fetch"
        onRetry={onRetry}
      />
    );
    expect(screen.getByText(/Backend API Unreachable/i)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: /Retry Connection/i }));
    expect(onRetry).toHaveBeenCalledTimes(1);
  });
});
