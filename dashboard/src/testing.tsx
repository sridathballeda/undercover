import { render } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { vi } from "vitest";
import { App } from "./App";
import type { Claim, ClaimSummary, Policy, PreviousClaim } from "./types";

/** Replies by method and path. A function gives the reply at the time of the call. */
type Routes = Record<string, unknown>;

/** Stub fetch with replies keyed like "GET /api/claims". */
export function stubApi(routes: Routes) {
  const fetchMock = vi.fn((path: string, init?: RequestInit) => {
    const key = `${init?.method ?? "GET"} ${path}`;
    if (!(key in routes)) {
      const missing = JSON.stringify({ detail: `No stub for ${key}` });
      return Promise.resolve(new Response(missing, { status: 404 }));
    }
    const reply = routes[key];
    const body =
      typeof reply === "function" ? (reply as () => unknown)() : reply;
    if (body instanceof Response) return Promise.resolve(body);
    return Promise.resolve(new Response(JSON.stringify(body)));
  });
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}

export function renderAt(path: string) {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <App />
    </MemoryRouter>,
  );
}

export const summary: ClaimSummary = {
  claim_id: "CLM-1001",
  customer_name: "Maya Patel",
  claim_type: "trip_delay",
  summary: "Flight home canceled by the airline, rebooked the next morning",
  amount_claimed: 420,
  submitted_on: "2026-06-24",
  status: "waiting",
  decision: null,
  payout: null,
};

export const claim: Claim = {
  claim_id: "CLM-1001",
  policy_id: "POL-2001",
  customer_id: "CUS-3001",
  customer_name: "Maya Patel",
  claim_type: "trip_delay",
  submitted_on: "2026-06-24",
  incident_date: "2026-06-18",
  incident_location: "Rome, Italy",
  summary: "Flight home canceled by the airline, rebooked the next morning",
  story: "My flight home from Rome on June 18 was canceled by Meridian Air.",
  items: [
    {
      description: "Airport hotel, one night",
      category: "accommodation",
      amount: 245,
    },
    { description: "Dinner and breakfast", category: "meals", amount: 175 },
  ],
  amount_claimed: 420,
  documents: [
    {
      name: "Meridian Air cancellation notice",
      type: "carrier_report",
      content: "Flight MA 611 Rome FCO to Newark EWR was canceled.",
    },
  ],
  status: "waiting",
  run_id: null,
  thread_id: null,
  tries: 0,
  decision: null,
  sign_off: null,
  payment: null,
};

export const approved: Claim = {
  ...claim,
  status: "decided",
  run_id: "run-1",
  thread_id: "thread-1",
  tries: 1,
  decision: {
    decision: "approve",
    payout: 420,
    reason:
      "The flight was canceled for a crew problem. The costs are covered.",
    policy_section: "Section 3, Trip Delay",
    decided_at: "2026-11-29T08:00:29+00:00",
  },
  payment: { amount: 420, paid_at: "2026-11-29T08:00:31+00:00" },
};

export const policy: Policy = {
  policy_id: "POL-2001",
  customer_id: "CUS-3001",
  plan: "premium",
  add_ons: ["electronics_plus"],
  purchased_on: "2026-04-22",
  sold_through: "Meridian Air checkout",
  trip: {
    destination: "Rome, Italy",
    departs_on: "2026-06-10",
    returns_on: "2026-06-18",
    trip_cost: 3100,
  },
  travelers: ["Maya Patel"],
  status: "active",
  plan_limits: {
    plan: "premium",
    name: "UnderCover Premium",
    trip_cancellation_max: 5000,
    trip_delay_waiting_hours: 6,
    trip_delay_max: 800,
    baggage_delay_waiting_hours: 12,
    baggage_delay_max: 300,
    baggage_max: 1500,
    per_item_limit: 300,
    passport_max: 250,
    emergency_medical_max: 100000,
    deductible: 50,
  },
};

export const history: PreviousClaim[] = [
  {
    claim_id: "CLM-0412",
    filed_on: "2024-08-19",
    incident_date: "2024-08-09",
    claim_type: "baggage_delay",
    summary: "Checked bag arrived 30 hours late in Lisbon",
    outcome: "approved",
    amount_paid: 140,
  },
];

/** The replies a claim page needs, for one version of the claim. */
export function claimRoutes(current: Claim | (() => Claim)): Routes {
  return {
    "GET /api/claims/CLM-1001": current,
    "GET /api/policies/POL-2001": policy,
    "GET /api/customers/CUS-3001/claims": history,
    "GET /api/claims/CLM-1001/steps": [],
  };
}
