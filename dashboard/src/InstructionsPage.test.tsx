import { cleanup, screen } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { renderAt, stubApi } from "./testing";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

it("shows the agent's instructions and the policy wording, read only", async () => {
  stubApi({
    "GET /api/instructions": {
      text: "# The UnderCover Agent\n\nRead the claim with `get_claim` first.",
    },
    "GET /api/policy-wording": {
      version: "2026.1",
      text: "# Policy Wording\n\n| Benefit | Economy |\n|---|---|\n| Deductible | $100 |",
    },
  });
  renderAt("/instructions");
  expect(
    await screen.findByRole("heading", { name: "The UnderCover Agent" }),
  ).toBeDefined();
  expect(screen.getByText("get_claim").tagName).toBe("CODE");
  expect(await screen.findByRole("cell", { name: "$100" })).toBeDefined();
  expect(screen.getByText("2026.1")).toBeDefined();
  expect(screen.queryByRole("textbox")).toBeNull();
});

it("says when the instructions can't be loaded", async () => {
  vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new Error("offline")));
  renderAt("/instructions");
  expect(await screen.findByRole("alert")).toBeDefined();
});
