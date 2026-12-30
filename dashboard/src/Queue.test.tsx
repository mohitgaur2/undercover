import { cleanup, render, screen, within } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { App } from "./App";
import { CLAIM, stubApi, summary } from "./testing";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  window.location.hash = "";
});

const CLAIMS = [
  summary(CLAIM),
  summary({ ...CLAIM, claim_id: "CLM-1002", customer_name: "Leo Grant" }),
  summary({
    ...CLAIM,
    claim_id: "CLM-1003",
    status: "awaiting_signoff",
    decision: {
      decision: "approve",
      payout: 1250,
      reasons: "",
      policy_section: "",
    },
  }),
];

it("shows the queue with a count for each state", async () => {
  stubApi({ "GET /api/claims": CLAIMS });
  render(<App />);
  expect(await screen.findByText("Claims queue")).toBeDefined();
  const counts = screen.getByLabelText("Claims by state");
  expect(within(counts).getByText("Waiting").previousSibling?.textContent).toBe(
    "2",
  );
  expect(
    within(counts).getByText("Waiting for sign-off").previousSibling
      ?.textContent,
  ).toBe("1");
  expect(screen.getAllByRole("row")).toHaveLength(4);
  expect(screen.getByText("Leo Grant")).toBeDefined();
  expect(screen.getAllByText("Trip delay")).toHaveLength(3);
  expect(screen.getAllByText("$420.00")).toHaveLength(3);
  expect(screen.getByText("$1,250.00")).toBeDefined();
  expect(
    screen.getByRole("link", { name: "CLM-1001" }).getAttribute("href"),
  ).toBe("#/claims/CLM-1001");
});

it("says when the queue can't load", async () => {
  stubApi({});
  render(<App />);
  expect(await screen.findByText(/Can't load the queue/)).toBeDefined();
});
