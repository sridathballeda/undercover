import { cleanup, screen, within } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { renderAt, stubApi, summary } from "./testing";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

const queue = [
  summary,
  {
    ...summary,
    claim_id: "CLM-1002",
    claim_type: "baggage",
    status: "decided",
    decision: "approve",
    payout: 1250,
  },
  {
    ...summary,
    claim_id: "CLM-1003",
    status: "decided",
    decision: "decline",
    payout: 0,
  },
  { ...summary, claim_id: "CLM-1004", status: "waiting_for_sign_off" },
];

it("shows the queue with where each claim stands", async () => {
  stubApi({ "GET /api/claims": queue });
  renderAt("/");
  expect(
    await screen.findByRole("heading", { name: "Claims queue" }),
  ).toBeDefined();
  expect(screen.getByTestId("count-waiting").textContent).toBe("1");
  expect(screen.getByTestId("count-in_progress").textContent).toBe("0");
  expect(screen.getByTestId("count-waiting_for_sign_off").textContent).toBe(
    "1",
  );
  expect(screen.getByTestId("count-decided").textContent).toBe("2");

  const rows = screen.getAllByRole("row").slice(1);
  expect(rows).toHaveLength(4);
  const first = within(rows[0]);
  expect(
    first.getByRole("link", { name: "CLM-1001" }).getAttribute("href"),
  ).toBe("/claims/CLM-1001");
  expect(first.getByText("Maya Patel")).toBeDefined();
  expect(first.getByText("Trip delay")).toBeDefined();
  expect(first.getByText("$420.00")).toBeDefined();
  expect(first.getByText("Jun 24, 2026")).toBeDefined();
  expect(first.getByText("Waiting")).toBeDefined();
  expect(rows[1].textContent).toContain("Approved $1,250.00");
  expect(rows[2].textContent).toContain("Declined");
  expect(within(rows[3]).getByText("Waiting for sign-off")).toBeDefined();
});

it("shows a message while the queue loads", () => {
  vi.stubGlobal(
    "fetch",
    vi.fn(() => new Promise(() => undefined)),
  );
  renderAt("/");
  expect(screen.getByText("Loading the queue")).toBeDefined();
});
