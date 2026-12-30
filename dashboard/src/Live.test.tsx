import {
  act,
  cleanup,
  fireEvent,
  render,
  screen,
} from "@testing-library/react";
import { StrictMode } from "react";
import { afterEach, expect, it, vi } from "vitest";
import { App } from "./App";
import type { Claim, Handler } from "./api";
import { POLL_MS } from "./poll";
import { CLAIM, HISTORY, POLICY, stubApi, summary } from "./testing";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  vi.useRealTimers();
  window.location.hash = "";
});

const STEPS: Claim["steps"] = [
  {
    step_id: 1,
    kind: "tool_call",
    text: 'get_claim {"claim_id": "CLM-1001"}',
    created_at: "2026-12-30T10:00:00+00:00",
  },
  {
    step_id: 2,
    kind: "tool_result",
    text: 'get_claim: {"claim_id": "CLM-1001"}',
    created_at: "2026-12-30T10:00:01+00:00",
  },
  {
    step_id: 3,
    kind: "reply",
    text: "CLM-1001 is approved.",
    created_at: "2026-12-30T10:00:02+00:00",
  },
  {
    step_id: 4,
    kind: "error",
    text: "The run stopped without a decision.",
    created_at: "2026-12-30T10:00:03+00:00",
  },
];

const OVER_LIMIT: Claim = {
  ...CLAIM,
  claim_id: "CLM-1003",
  status: "awaiting_signoff",
  decision: {
    decision: "approve",
    payout: 1250,
    reasons: "Covered.",
    policy_section: "Section 7",
  },
};

const HANDLERS: Handler[] = [
  {
    handler_id: "HND-01",
    name: "Dana Whitfield",
    role: "Senior Claims Handler",
    can_approve_over_limit: true,
  },
  {
    handler_id: "HND-02",
    name: "Marcus Oyelaran",
    role: "Claims Handler",
    can_approve_over_limit: true,
  },
];

function stubClaim(claim: Claim, extra: Record<string, unknown> = {}) {
  return stubApi({
    [`GET /api/claims/${claim.claim_id}`]: claim,
    "GET /api/policies/POL-2001": POLICY,
    "GET /api/customers/CUS-3001/history": HISTORY,
    ...extra,
  });
}

it("shows the agent's steps in order", async () => {
  window.location.hash = "#/claims/CLM-1001";
  stubClaim({ ...CLAIM, status: "decided", steps: STEPS });
  render(<App />);
  const items = await screen.findAllByRole("listitem");
  const steps = items.filter((li) => li.classList.contains("step"));
  expect(
    steps.map((li) => li.querySelector(".step-kind")?.textContent),
  ).toEqual(["Tool call", "Result", "Reply", "Stopped"]);
  expect(screen.getByText('get_claim {"claim_id": "CLM-1001"}')).toBeDefined();
  expect(screen.getByText('{"claim_id": "CLM-1001"}')).toBeDefined();
  expect(screen.getByText("The run stopped without a decision.")).toBeDefined();
});

it("says when the agent hasn't started", async () => {
  window.location.hash = "#/claims/CLM-1001";
  stubClaim({ ...CLAIM, status: "decided" });
  render(<App />);
  expect(
    await screen.findByText("The agent hasn't started on this claim."),
  ).toBeDefined();
});

it("polls a claim while it is in progress and stops once it is decided", async () => {
  vi.useFakeTimers({ shouldAdvanceTime: true });
  window.location.hash = "#/claims/CLM-1001";
  const replies: Claim[] = [
    { ...CLAIM, status: "in_progress", steps: STEPS.slice(0, 1) },
    { ...CLAIM, status: "in_progress", steps: STEPS.slice(0, 3) },
    { ...CLAIM, status: "decided", steps: STEPS.slice(0, 3) },
  ];
  let calls = 0;
  const fetch = stubClaim(CLAIM, {
    "GET /api/claims/CLM-1001": () => replies[Math.min(calls++, 2)],
  });
  render(<App />);
  expect(await screen.findByText("In progress")).toBeDefined();
  await act(() => vi.advanceTimersByTimeAsync(POLL_MS));
  expect(await screen.findByText("CLM-1001 is approved.")).toBeDefined();
  await act(() => vi.advanceTimersByTimeAsync(POLL_MS));
  expect(await screen.findByText("Decided")).toBeDefined();
  await act(() => vi.advanceTimersByTimeAsync(POLL_MS * 3));
  const claimFetches = fetch.mock.calls.filter(
    ([url]) => url === "/api/claims/CLM-1001",
  );
  expect(claimFetches).toHaveLength(3);
});

it("polls the queue while claims are unsettled", async () => {
  vi.useFakeTimers({ shouldAdvanceTime: true });
  let calls = 0;
  stubApi({
    "GET /api/claims": () =>
      calls++ === 0
        ? [summary({ ...CLAIM, status: "in_progress" })]
        : [summary({ ...CLAIM, status: "decided" })],
  });
  render(<App />);
  expect(
    await screen.findByText("In progress", { selector: ".badge" }),
  ).toBeDefined();
  await act(() => vi.advanceTimersByTimeAsync(POLL_MS));
  expect(
    await screen.findByText("Decided", { selector: ".badge" }),
  ).toBeDefined();
});

it("signs off a payout over the limit", async () => {
  window.location.hash = "#/claims/CLM-1003";
  const signedOff: Claim = {
    ...OVER_LIMIT,
    status: "decided",
    payment: {
      amount: 1250,
      paid_at: "2026-12-30T10:00:00+00:00",
      signed_off_by: "Marcus Oyelaran",
    },
  };
  const fetch = stubClaim(OVER_LIMIT, {
    "GET /api/handlers": HANDLERS,
    "POST /api/claims/CLM-1003/sign-off": signedOff,
  });
  render(<App />);
  expect(
    await screen.findByText(/waits until a handler signs off/),
  ).toBeDefined();
  expect(
    await screen.findByRole("option", { name: /Marcus Oyelaran/ }),
  ).toBeDefined();
  fireEvent.change(screen.getByLabelText("Handler"), {
    target: { value: "HND-02" },
  });
  fireEvent.click(screen.getByRole("button", { name: "Sign off and pay" }));
  expect(
    await screen.findByText(/signed off by Marcus Oyelaran/),
  ).toBeDefined();
  expect(screen.queryByText(/waits until a handler signs off/)).toBeNull();
  const post = fetch.mock.calls.find(([, init]) => init?.method === "POST");
  expect(post?.[1]?.body).toBe('{"handler_id":"HND-02"}');
});

it("keeps the handler chosen when the handlers load again", async () => {
  window.location.hash = "#/claims/CLM-1003";
  let resolveSecond: ((value: Response) => void) | undefined;
  const fetch = stubClaim(OVER_LIMIT, {
    "GET /api/handlers": HANDLERS,
    "POST /api/claims/CLM-1003/sign-off": OVER_LIMIT,
  });
  const stubbed = fetch.getMockImplementation();
  let handlerCalls = 0;
  fetch.mockImplementation((url: string, init?: RequestInit) => {
    if (url === "/api/handlers" && ++handlerCalls === 2) {
      return new Promise<Response>((resolve) => {
        resolveSecond = resolve;
      });
    }
    return stubbed ? stubbed(url, init) : Promise.reject(new Error("no stub"));
  });
  render(
    <StrictMode>
      <App />
    </StrictMode>,
  );
  await screen.findByRole("option", { name: /Marcus Oyelaran/ });
  fireEvent.change(screen.getByLabelText("Handler"), {
    target: { value: "HND-02" },
  });
  await act(async () => {
    resolveSecond?.(new Response(JSON.stringify(HANDLERS)));
    await Promise.resolve();
  });
  fireEvent.click(screen.getByRole("button", { name: "Sign off and pay" }));
  await screen.findByRole("button", { name: "Sign off and pay" });
  const post = fetch.mock.calls.find(([, init]) => init?.method === "POST");
  expect(post?.[1]?.body).toBe('{"handler_id":"HND-02"}');
});

it("shows a refused sign-off", async () => {
  window.location.hash = "#/claims/CLM-1003";
  stubClaim(OVER_LIMIT, { "GET /api/handlers": HANDLERS });
  render(<App />);
  await screen.findByRole("option", { name: /Dana Whitfield/ });
  fireEvent.click(screen.getByRole("button", { name: "Sign off and pay" }));
  expect(await screen.findByText(/No route POST/)).toBeDefined();
});

it("says when the handlers can't load", async () => {
  window.location.hash = "#/claims/CLM-1003";
  stubClaim(OVER_LIMIT);
  render(<App />);
  expect(await screen.findByText(/No route GET \/api\/handlers/)).toBeDefined();
});

it("shows the agent's instructions read only", async () => {
  window.location.hash = "#/instructions";
  stubApi({
    "GET /api/agent/instructions": {
      instructions: "# UnderCover Agent\n\nDecide claims.",
    },
  });
  render(<App />);
  expect(await screen.findByText(/Decide claims\./)).toBeDefined();
  expect(screen.queryByRole("textbox")).toBeNull();
  expect(screen.queryByRole("button")).toBeNull();
});

it("says when the instructions can't load", async () => {
  window.location.hash = "#/instructions";
  stubApi({});
  render(<App />);
  expect(await screen.findByText(/Can't load the instructions/)).toBeDefined();
});
