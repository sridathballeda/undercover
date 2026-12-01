import { cleanup, fireEvent, screen } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { approved, claimRoutes, renderAt, stubApi } from "./testing";
import type { Claim, Handler } from "./types";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

const waiting: Claim = {
  ...approved,
  status: "waiting_for_sign_off",
  payment: null,
  decision: approved.decision && { ...approved.decision, payout: 3750 },
};

const signedOff: Claim = {
  ...waiting,
  status: "decided",
  sign_off: {
    handler_id: "HND-01",
    handler_name: "Dana Whitfield",
    signed_off_at: "2026-11-29T09:00:00+00:00",
  },
  payment: { amount: 3750, paid_at: "2026-11-29T09:00:00+00:00" },
};

const handlers: Handler[] = [
  {
    handler_id: "HND-01",
    name: "Dana Whitfield",
    role: "Senior Claims Handler",
    can_approve_over_limit: true,
  },
  {
    handler_id: "HND-09",
    name: "Sam Trainee",
    role: "Trainee",
    can_approve_over_limit: false,
  },
];

async function chooseDana() {
  const button = await screen.findByRole<HTMLButtonElement>("button", {
    name: "Sign off and pay $3,750.00",
  });
  expect(button.disabled).toBe(true);
  await screen.findByRole("option", { name: "Dana Whitfield" });
  expect(screen.queryByRole("option", { name: "Sam Trainee" })).toBeNull();
  fireEvent.change(screen.getByLabelText("Handler"), {
    target: { value: "HND-01" },
  });
  expect(button.disabled).toBe(false);
  return button;
}

it("signs off a payout over the limit and shows it paid", async () => {
  let current = waiting;
  const fetchMock = stubApi({
    ...claimRoutes(() => current),
    "GET /api/handlers": handlers,
    "POST /api/claims/CLM-1001/sign-off": () => {
      current = signedOff;
      return signedOff;
    },
  });
  renderAt("/claims/CLM-1001");
  fireEvent.click(await chooseDana());

  expect((await screen.findByText(/^Paid/)).textContent).toContain("$3,750.00");
  expect(screen.getByText(/^Dana Whitfield,/)).toBeDefined();
  expect(screen.queryByRole("heading", { name: "Sign-off" })).toBeNull();
  expect(fetchMock).toHaveBeenCalledWith(
    "/api/claims/CLM-1001/sign-off",
    expect.objectContaining({
      method: "POST",
      body: JSON.stringify({ handler_id: "HND-01" }),
    }),
  );
});

it("shows why a sign-off was refused", async () => {
  stubApi({
    ...claimRoutes(waiting),
    "GET /api/handlers": handlers,
    "POST /api/claims/CLM-1001/sign-off": new Response(
      JSON.stringify({
        detail: "CLM-1001 is decided, so there's nothing to sign off.",
      }),
      { status: 409 },
    ),
  });
  renderAt("/claims/CLM-1001");
  fireEvent.click(await chooseDana());
  expect((await screen.findByRole("alert")).textContent).toBe(
    "CLM-1001 is decided, so there's nothing to sign off.",
  );
});

it("has no sign-off for a claim that doesn't need one", async () => {
  stubApi(claimRoutes(approved));
  renderAt("/claims/CLM-1001");
  await screen.findByText("Approved");
  expect(screen.queryByRole("heading", { name: "Sign-off" })).toBeNull();
});
