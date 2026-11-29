import { expect, test } from "@playwright/test";

// Stands in for the agent through the API, since tests never call a model.
test("the claim page follows the agent step by step", async ({
  page,
  request,
}) => {
  const claim = "/api/claims/CLM-1002";
  const thread = { thread_id: "e2e-thread" };
  await page.goto("/claims/CLM-1002");
  await expect(
    page.getByText("The agent hasn't started on this claim."),
  ).toBeVisible();

  expect((await request.post(`${claim}/start`, { data: thread })).ok()).toBe(
    true,
  );
  await expect(page.locator(".id-line").getByText("In progress")).toBeVisible();
  await expect(
    page.getByText("The agent is working on this claim."),
  ).toBeVisible();

  for (const label of ["Reads claim CLM-1002", "Reads policy POL-2002"]) {
    await request.post(`${claim}/steps`, {
      data: { ...thread, kind: "tool_call", label, detail: "{}" },
    });
    await expect(page.getByText(label)).toBeVisible();
  }

  await request.post(`${claim}/decision`, {
    data: {
      decision: "refer",
      payout: 0,
      reason: "The airline's report on the lost suitcase is missing.",
      policy_section: "Section 5, Baggage and Personal Effects",
    },
  });
  await expect(page.getByText("Referred")).toBeVisible();
  await expect(
    page.getByText("The airline's report on the lost suitcase is missing."),
  ).toBeVisible();
  await expect(
    page.getByText("Section 5, Baggage and Personal Effects"),
  ).toBeVisible();
  await expect(page.locator(".id-line").getByText("Decided")).toBeVisible();
});
