import { cleanup, screen, within } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { claim, claimRoutes, renderAt, stubApi } from "./testing";
import type { Step } from "./types";

afterEach(() => {
  cleanup();
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

function step(
  step_id: number,
  kind: Step["kind"],
  label: string,
  detail: string,
): Step {
  return {
    step_id,
    thread_id: "thread-1",
    kind,
    label,
    detail,
    created_at: "2026-11-29T08:00:20+00:00",
  };
}

const started = [
  step(1, "message", "Starts", "Thread thread-1"),
  step(2, "tool_call", "Reads claim CLM-1001", '{"claim_id": "CLM-1001"}'),
];

const later = [
  ...started,
  step(3, "tool_result", "The claim", "not JSON"),
  step(
    4,
    "tool_result",
    "Refused",
    "Refused: The payout waits for a handler's sign-off.",
  ),
];

function activity() {
  const heading = screen.getByRole("heading", { name: "Agent activity" });
  return within(heading.closest("section") ?? document.body);
}

it("shows each step as the agent works, without a reload", async () => {
  vi.useFakeTimers({ shouldAdvanceTime: true });
  let steps = started;
  stubApi({
    ...claimRoutes({ ...claim, status: "in_progress" }),
    "GET /api/claims/CLM-1001/steps": () => steps,
  });
  renderAt("/claims/CLM-1001");

  expect(await screen.findByText("Reads claim CLM-1001")).toBeDefined();
  expect(
    activity().getByText("The agent is working on this claim."),
  ).toBeDefined();
  expect(activity().getByText("Thread thread-1")).toBeDefined();
  expect(activity().getByText(/"claim_id": "CLM-1001"/).tagName).toBe("PRE");
  expect(activity().queryByText("Refused")).toBeNull();

  steps = later;
  await vi.advanceTimersByTimeAsync(2000);
  expect(await activity().findByText("Refused")).toBeDefined();
  expect(
    activity().getByText("The payout waits for a handler's sign-off."),
  ).toBeDefined();
  expect(activity().getByText("not JSON")).toBeDefined();
});

it("says when the agent hasn't started", async () => {
  stubApi(claimRoutes(claim));
  renderAt("/claims/CLM-1001");
  expect(
    await screen.findByText("The agent hasn't started on this claim."),
  ).toBeDefined();
  expect(screen.queryByText("The agent is working on this claim.")).toBeNull();
});

it("updates the queue as claims change", async () => {
  vi.useFakeTimers({ shouldAdvanceTime: true });
  let status = "waiting";
  stubApi({
    "GET /api/claims": () => [
      {
        claim_id: "CLM-1001",
        customer_name: "Maya Patel",
        claim_type: "trip_delay",
        summary: "Flight home canceled",
        amount_claimed: 420,
        submitted_on: "2026-06-24",
        status,
        decision: null,
        payout: null,
      },
    ],
  });
  renderAt("/");
  expect((await screen.findByTestId("count-waiting")).textContent).toBe("1");
  status = "in_progress";
  await vi.advanceTimersByTimeAsync(2000);
  await vi.waitFor(() => {
    expect(screen.getByTestId("count-in_progress").textContent).toBe("1");
  });
});

it("shows a failure and a claim left for a handler", async () => {
  stubApi({
    ...claimRoutes({ ...claim, status: "left_for_handler", tries: 2 }),
    "GET /api/claims/CLM-1001/steps": [
      step(1, "message", "Starts", "Try 2 in run run-1"),
      step(
        2,
        "failure",
        "Fails twice, left for a handler",
        "TimeoutError: The model took too long to reply.",
      ),
    ],
  });
  renderAt("/claims/CLM-1001");
  const failure = await screen.findByText("Fails twice, left for a handler");
  expect(failure.closest("li")?.className).toBe("step failure");
  expect(
    activity().getByText("TimeoutError: The model took too long to reply."),
  ).toBeDefined();
  expect(
    screen
      .getByText(
        "The agent couldn't decide this claim after two tries, so it's left for a handler.",
      )
      .closest("section")?.className,
  ).toBe("panel decision filled left_for_handler");
  expect(screen.getAllByText("Left for a handler").length).toBeGreaterThan(0);
});
