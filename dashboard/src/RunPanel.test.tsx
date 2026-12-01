import { cleanup, screen, within } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { renderAt, stubApi, summary } from "./testing";
import type { Run } from "./types";

afterEach(() => {
  cleanup();
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

const working: Run = {
  run_id: "run-1",
  max_claims: 5,
  started_at: "2026-12-01T02:30:00+00:00",
  finished_at: null,
  summary: null,
  todos: [
    { content: "CLM-1001: flight home canceled", status: "done" },
    {
      content: "CLM-1008: trip canceled after a tornado",
      status: "in_progress",
    },
    { content: "CLM-1011: suitcase lost", status: "to_do" },
    { content: "CLM-1018: bag snatched", status: "left_for_handler" },
  ],
  waiting_within_cap: [],
};

function panel() {
  return within(screen.getByRole("region", { name: "The agent's latest run" }));
}

it("shows the run's to-do list as it goes, then its summary", async () => {
  vi.useFakeTimers({ shouldAdvanceTime: true });
  let run = working;
  stubApi({ "GET /api/claims": [summary], "GET /api/runs/latest": () => run });
  renderAt("/");
  expect(
    await screen.findByText("The agent is working through the queue."),
  ).toBeDefined();
  expect(panel().getByText(/up to/).textContent).toContain("5 claims");
  const items = within(panel().getByRole("list", { name: "To-do list" }))
    .getAllByRole("listitem")
    .map((item) => item.textContent);
  expect(items).toEqual([
    "DoneCLM-1001: flight home canceled",
    "In progressCLM-1008: trip canceled after a tornado",
    "To doCLM-1011: suitcase lost",
    "Left for a handlerCLM-1018: bag snatched",
  ]);
  expect(panel().getByText("Left for a handler").className).toBe(
    "badge left_for_handler",
  );
  expect(panel().getByText("1 of 4 done, 1 left for a handler")).toBeDefined();
  expect(
    Array.from(panel().getByTestId("bar").children, (part) => part.className),
  ).toEqual([
    "segment done",
    "segment in_progress",
    "segment to_do",
    "segment left_for_handler",
  ]);

  run = {
    ...working,
    finished_at: "2026-12-01T02:33:00+00:00",
    todos: working.todos.map((todo) => ({ ...todo, status: "done" })),
    summary: "Worked **4** claims.",
  };
  await vi.advanceTimersByTimeAsync(2000);
  expect(await panel().findByText("4")).toBeDefined();
  expect(panel().getByText("4").tagName).toBe("STRONG");
  expect(panel().getByText("4 of 4 done")).toBeDefined();
  expect(panel().getAllByText("Done")).toHaveLength(4);
  expect(panel().getByText(/Finished/)).toBeDefined();
  expect(
    panel().queryByText("The agent is working through the queue."),
  ).toBeNull();
});

it("shows a run of one claim with no to-do list", async () => {
  stubApi({
    "GET /api/claims": [summary],
    "GET /api/runs/latest": {
      ...working,
      max_claims: 1,
      todos: [],
      finished_at: "2026-12-01T02:33:00+00:00",
      summary: "CLM-1001: approved, $420.00, paid.",
    },
  });
  renderAt("/");
  expect(
    await screen.findByText("CLM-1001: approved, $420.00, paid."),
  ).toBeDefined();
  expect(panel().getByText(/up to/).textContent).toContain("1 claim.");
  expect(panel().queryByRole("list")).toBeNull();
});

it("says when the agent hasn't run yet", async () => {
  stubApi({ "GET /api/claims": [summary], "GET /api/runs/latest": null });
  renderAt("/");
  expect(await screen.findByText("The agent hasn't run yet.")).toBeDefined();
});
