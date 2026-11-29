import { cleanup, screen } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { renderAt } from "./testing";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

it("says when a page doesn't exist", () => {
  renderAt("/nowhere");
  expect(screen.getByText("There's no page here.")).toBeDefined();
});

it("says when the backend can't be reached", async () => {
  vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new Error("offline")));
  renderAt("/");
  expect((await screen.findByRole("alert")).textContent).toContain(
    "The backend can't be reached.",
  );
});
