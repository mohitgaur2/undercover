import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { App } from "./App";
import type { Claim } from "./api";
import { CLAIM, HISTORY, POLICY, stubApi } from "./testing";

beforeEach(() => {
  window.location.hash = "#/claims/CLM-1001";
});

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  window.location.hash = "";
});

function show(claim: Claim) {
  stubApi({
    "GET /api/claims/CLM-1001": claim,
    "GET /api/policies/POL-2001": POLICY,
    "GET /api/customers/CUS-3001/history": HISTORY,
  });
  render(<App />);
}

it("shows a claim in full", async () => {
  show(CLAIM);
  expect(
    await screen.findByText("My flight home from Rome was canceled."),
  ).toBeDefined();
  expect(screen.getByRole("heading", { level: 1 }).textContent).toBe(
    "CLM-1001 Maya Patel",
  );
  expect(screen.getByText("Airport hotel")).toBeDefined();
  expect(screen.getByText("$420.00")).toBeDefined();
  expect(screen.getByText("Hotel receipt")).toBeDefined();
  expect(await screen.findByText("UnderCover Premium")).toBeDefined();
  expect(screen.getByText("None")).toBeDefined();
  expect(
    await screen.findByText(/Checked bag arrived 30 hours late/),
  ).toBeDefined();
  expect(
    screen.getByText("The agent hasn't decided this claim yet."),
  ).toBeDefined();
  expect(screen.getAllByText("Waiting")).toHaveLength(1);
});

it("shows the agent's decision and the payment", async () => {
  show({
    ...CLAIM,
    status: "decided",
    decision: {
      decision: "approve",
      payout: 420,
      reasons: "The delay was covered.",
      policy_section: "Section 3, Trip Delay",
    },
    payment: {
      amount: 420,
      paid_at: "2026-12-30T10:00:00+00:00",
      signed_off_by: "Dana Whitfield",
    },
  });
  expect(await screen.findByText("Approved")).toBeDefined();
  expect(screen.getByText("The delay was covered.")).toBeDefined();
  expect(screen.getByText("Section 3, Trip Delay")).toBeDefined();
  expect(screen.getByText(/signed off by Dana Whitfield/)).toBeDefined();
});

it("shows an approval that isn't paid yet", async () => {
  show({
    ...CLAIM,
    status: "decided",
    decision: {
      decision: "approve",
      payout: 420,
      reasons: "Covered.",
      policy_section: "Section 3",
    },
  });
  expect(await screen.findByText("Not paid yet.")).toBeDefined();
});

it("shows a decline without a payout", async () => {
  show({
    ...CLAIM,
    status: "decided",
    decision: {
      decision: "decline",
      payout: 0,
      reasons: "Not covered.",
      policy_section: "Section 9",
    },
  });
  expect(await screen.findByText("Declined")).toBeDefined();
  expect(screen.queryByText("$0.00")).toBeNull();
});

it("shows a customer with no earlier claims", async () => {
  stubApi({
    "GET /api/claims/CLM-1001": CLAIM,
    "GET /api/policies/POL-2001": {
      ...POLICY,
      add_on_details: [{ add_on: "x", name: "Electronics Plus", effect: "" }],
    },
    "GET /api/customers/CUS-3001/history": { ...HISTORY, previous_claims: [] },
  });
  render(<App />);
  expect(await screen.findByText("No earlier claims.")).toBeDefined();
  expect(screen.getByText("Electronics Plus")).toBeDefined();
});

it("says when a claim can't load", async () => {
  window.location.hash = "#/claims/CLM-9999";
  stubApi({});
  render(<App />);
  expect(await screen.findByText(/Can't load CLM-9999/)).toBeDefined();
});

it("follows the hash to another page", async () => {
  show(CLAIM);
  await screen.findByText("Airport hotel");
  stubApi({ "GET /api/claims": [] });
  window.location.hash = "#/";
  window.dispatchEvent(new HashChangeEvent("hashchange"));
  expect(await screen.findByText("Claims queue")).toBeDefined();
});
