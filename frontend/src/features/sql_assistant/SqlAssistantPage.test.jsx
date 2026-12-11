import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { SqlAssistantPage } from "./SqlAssistantPage";
import * as apiClient from "../../services/apiClient";

vi.mock("../../services/apiClient", () => ({
  generateSql: vi.fn(),
  executeSql: vi.fn(),
}));

describe("SqlAssistantPage", () => {
  it("generates validated SQL and renders tabular results", async () => {
    apiClient.generateSql.mockResolvedValue({
      question: "Show customer revenue by tier",
      validated_sql: "SELECT tier, SUM(annual_contract_value) AS total_acv FROM biz_customers GROUP BY tier LIMIT 25",
      validation_status: "safe_readonly",
      explanation: "Aggregates ACV by tier.",
    });
    apiClient.executeSql.mockResolvedValue({
      validated_sql: "SELECT tier...",
      columns: ["tier", "total_acv"],
      rows: [{ tier: "Enterprise", total_acv: 257000 }],
      row_count: 1,
      duration_ms: 4,
    });

    render(<SqlAssistantPage token="t1" workspaceId="ws1" />);
    fireEvent.click(screen.getByRole("button", { name: /Generate Safe SQL/i }));
    expect(await screen.findByText("safe_readonly")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /Execute Read-Only Query/i }));
    expect(await screen.findByText("Enterprise")).toBeInTheDocument();
  });
});
