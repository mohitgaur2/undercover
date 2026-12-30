import { vi } from "vitest";
import type { Claim, ClaimHistory, ClaimSummary, Policy } from "./api";

export const CLAIM: Claim = {
  claim_id: "CLM-1001",
  policy_id: "POL-2001",
  customer_id: "CUS-3001",
  customer_name: "Maya Patel",
  claim_type: "trip_delay",
  submitted_on: "2026-06-24",
  incident_date: "2026-06-18",
  incident_location: "Rome, Italy",
  summary: "Flight home canceled by the airline",
  story: "My flight home from Rome was canceled.",
  items: [
    { description: "Airport hotel", category: "accommodation", amount: 245 },
    { description: "Dinner and breakfast", category: "meals", amount: 95 },
    { description: "Taxis", category: "transport", amount: 80 },
  ],
  amount_claimed: 420,
  documents: [
    { name: "Hotel receipt", type: "receipt", content: "Total paid: $245.00." },
  ],
  status: "waiting",
  decision: null,
  payment: null,
  steps: [],
};

export const POLICY: Policy = {
  policy_id: "POL-2001",
  plan: "premium",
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
  plan_details: { name: "UnderCover Premium", deductible: 50 },
  add_on_details: [],
};

export const HISTORY: ClaimHistory = {
  customer_since: "2023-04-11",
  previous_claims: [
    {
      claim_id: "CLM-0412",
      filed_on: "2024-08-19",
      claim_type: "baggage_delay",
      summary: "Checked bag arrived 30 hours late",
      outcome: "approved",
      amount_paid: 140,
    },
  ],
};

export function summary(claim: Claim): ClaimSummary {
  return {
    claim_id: claim.claim_id,
    customer_name: claim.customer_name,
    claim_type: claim.claim_type,
    submitted_on: claim.submitted_on,
    amount_claimed: claim.amount_claimed,
    status: claim.status,
    decision: claim.decision?.decision ?? null,
    payout: claim.decision?.payout ?? null,
  };
}

type Route = (init?: RequestInit) => unknown;

export function stubApi(routes: Partial<Record<string, unknown>>) {
  const fetch = vi.fn((url: string, init?: RequestInit) => {
    const key = `${init?.method ?? "GET"} ${url}`;
    const route = routes[key];
    if (route === undefined) {
      return Promise.resolve(
        new Response(JSON.stringify({ detail: `No route ${key}` }), {
          status: 404,
        }),
      );
    }
    const body: unknown =
      route instanceof Function ? (route as Route)(init) : route;
    return Promise.resolve(new Response(JSON.stringify(body)));
  });
  vi.stubGlobal("fetch", fetch);
  return fetch;
}
