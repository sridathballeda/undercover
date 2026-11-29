import { expect, test } from "@playwright/test";

test("the queue shows every claim and opens one in full", async ({ page }) => {
  await page.goto("/");
  await expect(
    page.getByRole("heading", { name: "Claims queue" }),
  ).toBeVisible();
  await expect(page.getByRole("row")).toHaveCount(26);
  await expect(page.getByRole("row", { name: /CLM-1001/ })).toContainText(
    "Waiting",
  );

  await page.getByRole("link", { name: "CLM-1001" }).click();
  await expect(page).toHaveURL(/\/claims\/CLM-1001$/);
  await expect(
    page.getByRole("heading", {
      name: "Flight home canceled by the airline, rebooked the next morning",
    }),
  ).toBeVisible();
  await expect(page.getByText(/^My flight home from Rome/)).toBeVisible();
  await expect(page.getByText("Airport hotel, one night")).toBeVisible();
  await expect(
    page.getByRole("heading", { name: /Meridian Air cancellation notice/ }),
  ).toBeVisible();
  await expect(page.getByText("UnderCover Premium")).toBeVisible();
  await expect(
    page.getByText("Checked bag arrived 30 hours late in Lisbon"),
  ).toBeVisible();
});
