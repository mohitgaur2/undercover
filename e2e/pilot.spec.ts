import { expect, test, type APIRequestContext } from "@playwright/test";

const API = "http://127.0.0.1:8001/api";

async function decide(
  request: APIRequestContext,
  claimId: string,
  payout: number,
) {
  await request.post(`${API}/claims/${claimId}/start`);
  const response = await request.post(`${API}/claims/${claimId}/decision`, {
    data: {
      decision: "approve",
      payout,
      reasons: "The wording covers it.",
      policy_section: "Section 3, Trip Delay",
    },
  });
  expect(response.ok()).toBe(true);
}

test("the queue shows every claim with a count for each state", async ({
  page,
}) => {
  await page.goto("/");
  await expect(
    page.getByRole("heading", { name: "Claims queue" }),
  ).toBeVisible();
  await expect(page.getByRole("row")).toHaveCount(26);
  const counts = page.getByLabel("Claims by state");
  await expect(counts.getByText("25")).toBeVisible();
  await page.getByRole("link", { name: "CLM-1001" }).click();
  await expect(
    page.getByRole("heading", { name: "CLM-1001 Maya Patel" }),
  ).toBeVisible();
  await expect(page.getByText("UnderCover Premium")).toBeVisible();
});

test("the agent's steps and decision appear while the page is open", async ({
  page,
  request,
}) => {
  await page.goto("/#/claims/CLM-1004");
  await expect(
    page.getByText("The agent hasn't started on this claim."),
  ).toBeVisible();
  await request.post(`${API}/claims/CLM-1004/start`);
  await request.post(`${API}/claims/CLM-1004/steps`, {
    data: { kind: "tool_call", text: 'get_claim {"claim_id": "CLM-1004"}' },
  });
  await expect(page.locator(".badge")).toHaveText("In progress");
  await expect(
    page.getByText('get_claim {"claim_id": "CLM-1004"}'),
  ).toBeVisible();
  await request.post(`${API}/claims/CLM-1004/decision`, {
    data: {
      decision: "decline",
      payout: 0,
      reasons: "The delay was shorter than the waiting period.",
      policy_section: "Section 4, Baggage Delay",
    },
  });
  await expect(page.getByText("Declined")).toBeVisible();
  await expect(
    page.getByText("The delay was shorter than the waiting period."),
  ).toBeVisible();
  await expect(page.locator(".badge")).toHaveText("Decided");
});

test("a payout over the limit is blocked until a handler signs off", async ({
  page,
  request,
}) => {
  await decide(request, "CLM-1003", 1250);
  const refused = await request.post(`${API}/claims/CLM-1003/payment`, {
    data: { amount: 1250 },
  });
  expect(refused.status()).toBe(409);

  await page.goto("/#/claims/CLM-1003");
  await expect(page.getByText(/waits until a handler signs off/)).toBeVisible();
  await page.getByLabel("Handler").selectOption("HND-02");
  await page.getByRole("button", { name: "Sign off and pay" }).click();
  await expect(page.getByText(/signed off by Marcus Oyelaran/)).toBeVisible();
  await expect(page.locator(".badge")).toHaveText("Decided");

  const claim: unknown = await (
    await request.get(`${API}/claims/CLM-1003`)
  ).json();
  expect(claim).toMatchObject({
    status: "decided",
    payment: { amount: 1250, signed_off_by: "Marcus Oyelaran" },
  });
});

test("the agent's instructions are shown read only", async ({ page }) => {
  await page.goto("/");
  await page.getByRole("link", { name: "Agent instructions" }).click();
  await expect(
    page.getByRole("heading", { name: "Agent instructions" }),
  ).toBeVisible();
  await expect(page.getByText(/You are the UnderCover Agent/)).toBeVisible();
  await expect(page.getByRole("textbox")).toHaveCount(0);
});
