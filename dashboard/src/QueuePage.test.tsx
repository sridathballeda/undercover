import { cleanup, screen, within } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { STATUSES, STATUS_LABELS } from "./format";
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
  { ...summary, claim_id: "CLM-1005", status: "left_for_handler" },
];

it("shows the queue with where each claim stands", async () => {
  stubApi({ "GET /api/claims": queue, "GET /api/runs/latest": null });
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
  expect(screen.getByTestId("count-left_for_handler").textContent).toBe("1");
  for (const status of STATUSES) {
    const tile = screen.getByTestId(`count-${status}`).parentElement;
    expect(tile?.className).toBe(`panel filled count ${status}`);
    expect(tile?.textContent).toContain(STATUS_LABELS[status]);
  }

  const rows = screen.getAllByRole("row").slice(1);
  expect(rows).toHaveLength(5);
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
  expect(within(rows[4]).getByText("Left for a handler")).toBeDefined();
});

it("shows a message while the queue loads", () => {
  vi.stubGlobal(
    "fetch",
    vi.fn(() => new Promise(() => undefined)),
  );
  renderAt("/");
  expect(screen.getByText("Loading the queue")).toBeDefined();
});
