import { expect, test } from "@playwright/test";

test("the instructions page shows what the agents work from, read only", async ({
  page,
}) => {
  await page.goto("/");
  await page.getByRole("link", { name: "Instructions" }).click();
  for (const name of [
    "The UnderCover Agent: running the queue",
    "The UnderCover Agent: working a claim",
    "UnderCover Travel Insurance: Policy Wording, version 2026.1",
    "UnderCover Claims Handling Manual, version 2026.2",
  ]) {
    await expect(page.getByRole("heading", { name })).toBeVisible();
  }
  await expect(
    page.getByText("Meals without receipts", { exact: true }),
  ).toBeVisible();
  await expect(page.getByRole("textbox")).toHaveCount(0);
  await expect(page.getByRole("button")).toHaveCount(0);
});
