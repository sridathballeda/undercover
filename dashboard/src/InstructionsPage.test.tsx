import { cleanup, screen } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { renderAt, stubApi } from "./testing";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

it("shows both sets of instructions and the documents' contents, read only", async () => {
  stubApi({
    "GET /api/instructions": {
      queue:
        "# Running the queue\n\nList the claims with `list_waiting_claims`.",
      claim:
        "# Working a claim\n\n| Step | Tool |\n|---|---|\n| Read | `get_claim` |",
    },
    "GET /api/documents": [
      {
        document_id: "claims_manual",
        title: "UnderCover Claims Handling Manual",
        version: "2026.2",
        sections: [
          { number: "1", title: "Purpose and scope" },
          { number: "9", title: "Repeat claims" },
        ],
      },
    ],
  });
  renderAt("/instructions");
  expect(
    await screen.findByRole("heading", { name: "Running the queue" }),
  ).toBeDefined();
  expect(
    screen.getByRole("heading", { name: "Working a claim" }),
  ).toBeDefined();
  expect(screen.getByText("list_waiting_claims").tagName).toBe("CODE");
  expect(screen.getByRole("cell", { name: "Read" })).toBeDefined();
  expect(
    await screen.findByRole("heading", {
      name: "UnderCover Claims Handling Manual, version 2026.2",
    }),
  ).toBeDefined();
  const repeat = screen.getByText("Repeat claims");
  expect(repeat.getAttribute("value")).toBe("9");
  expect(screen.queryByRole("textbox")).toBeNull();
  expect(screen.queryByRole("button")).toBeNull();
});

it("says when the instructions can't be loaded", async () => {
  vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new Error("offline")));
  renderAt("/instructions");
  expect(await screen.findByRole("alert")).toBeDefined();
});
