import { cleanup, screen, within } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import type { Claim } from "./types";
import {
  approved,
  claim,
  claimRoutes,
  policy,
  renderAt,
  stubApi,
} from "./testing";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

function panel(name: string) {
  const heading = screen.getByRole("heading", { name });
  return within(heading.closest("section") ?? document.body);
}

/** The classes on the decision panel, which give it its decision's color. */
function decisionColor() {
  const heading = screen.getByRole("heading", { name: "The agent's decision" });
  return heading.closest("section")?.className;
}

it("shows a claim in full", async () => {
  stubApi(claimRoutes(claim));
  renderAt("/claims/CLM-1001");
  expect(
    await screen.findByRole("heading", {
      name: "Flight home canceled by the airline, rebooked the next morning",
    }),
  ).toBeDefined();
  expect(screen.getByText("CLM-1001")).toBeDefined();
  expect(screen.getByText("Waiting")).toBeDefined();
  expect(panel("The customer's story").getByText(claim.story)).toBeDefined();
  expect(
    panel("Items claimed").getByText("Airport hotel, one night"),
  ).toBeDefined();
  expect(panel("Items claimed").getByText("$245.00")).toBeDefined();
  expect(
    panel("Documents").getByText(/Meridian Air cancellation notice/),
  ).toBeDefined();
  expect(
    panel("The agent's decision").getByText(
      "The agent hasn't decided this claim yet.",
    ),
  ).toBeDefined();
  expect(decisionColor()).toBe("panel decision");

  const policyPanel = await screen.findByRole("heading", {
    name: "The policy",
  });
  const policyBox = within(policyPanel.closest("section") ?? document.body);
  expect(policyBox.getByText("UnderCover Premium")).toBeDefined();
  expect(policyBox.getByText("Electronics Plus")).toBeDefined();
  expect(policyBox.getByText("$800.00")).toBeDefined();

  await screen.findByRole("heading", { name: "Claim history" });
  expect(
    panel("Claim history").getByText(
      "Checked bag arrived 30 hours late in Lisbon",
    ),
  ).toBeDefined();
});

it("shows the agent's decision and the payment", async () => {
  stubApi(claimRoutes(approved));
  renderAt("/claims/CLM-1001");
  await screen.findByText("Approved");
  const decision = panel("The agent's decision");
  expect(decision.getAllByText("$420.00")).toHaveLength(2);
  expect(decision.getByText(approved.decision?.reason ?? "")).toBeDefined();
  expect(decision.getByText("Section 3, Trip Delay")).toBeDefined();
  expect(decision.getByText(/^Paid/).textContent).toContain("$420.00");
  expect(decisionColor()).toBe("panel decision filled approve");
});

it("shows a payout waiting for sign-off, and one signed off", async () => {
  const waiting: Claim = {
    ...approved,
    status: "waiting_for_sign_off",
    payment: null,
  };
  stubApi(claimRoutes(waiting));
  renderAt("/claims/CLM-1001");
  expect(
    await screen.findByText(
      "The payout is over the limit and waits for a handler's sign-off.",
    ),
  ).toBeDefined();
  cleanup();

  stubApi(
    claimRoutes({
      ...approved,
      sign_off: {
        handler_id: "HND-01",
        handler_name: "Dana Whitfield",
        signed_off_at: "2026-11-29T09:00:00+00:00",
      },
    }),
  );
  renderAt("/claims/CLM-1001");
  expect((await screen.findByText(/^Dana Whitfield/)).textContent).toContain(
    "Dana Whitfield,",
  );
});

it("shows a declined claim with no payment and a customer with no history", async () => {
  stubApi({
    ...claimRoutes({
      ...approved,
      payment: null,
      decision: {
        decision: "decline",
        payout: 0,
        reason: "Not covered.",
        policy_section: "Section 9",
        decided_at: "2026-11-29T08:00:29+00:00",
      },
    }),
    "GET /api/policies/POL-2001": { ...policy, add_ons: [] },
    "GET /api/customers/CUS-3001/claims": [],
  });
  renderAt("/claims/CLM-1001");
  expect(await screen.findByText("Declined")).toBeDefined();
  expect(decisionColor()).toBe("panel decision filled decline");
  expect(screen.queryByText(/^Paid/)).toBeNull();
  expect(await screen.findByText("No earlier claims.")).toBeDefined();
  expect(await screen.findByText("None")).toBeDefined();
});

it("shows an approval that hasn't been paid yet", async () => {
  stubApi(claimRoutes({ ...approved, payment: null }));
  renderAt("/claims/CLM-1001");
  expect(await screen.findByText("Not paid yet.")).toBeDefined();
});
