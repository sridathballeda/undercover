import { expect, test } from "@playwright/test";

test("a payout over $1,000 is paid only after a handler signs off", async ({
  page,
  request,
}) => {
  const claim = "/api/claims/CLM-1003";
  await request.post(`${claim}/start`, { data: { thread_id: "e2e-thread" } });
  await request.post(`${claim}/decision`, {
    data: {
      decision: "approve",
      payout: 3750,
      reason: "The fall and the treatment are covered.",
      policy_section: "Section 7, Emergency Medical",
    },
  });

  await page.goto("/claims/CLM-1003");
  await expect(
    page.locator(".id-line").getByText("Waiting for sign-off"),
  ).toBeVisible();
  const payment = await request.post(`${claim}/payment`, {
    data: { amount: 3750 },
  });
  expect(payment.status()).toBe(409);

  await page.getByLabel("Handler").selectOption({ label: "Dana Whitfield" });
  await page
    .getByRole("button", { name: "Sign off and pay $3,750.00" })
    .click();
  await expect(page.locator(".id-line").getByText("Decided")).toBeVisible();
  await expect(page.getByText(/^Dana Whitfield,/)).toBeVisible();
  await expect(page.getByText(/^Paid \$3,750\.00/)).toBeVisible();
});
