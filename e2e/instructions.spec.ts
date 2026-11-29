import { expect, test } from "@playwright/test";

test("the instructions page shows what the agent works from, read only", async ({
  page,
}) => {
  await page.goto("/");
  await page.getByRole("link", { name: "Instructions" }).click();
  await expect(
    page.getByRole("heading", { name: "The UnderCover Agent" }),
  ).toBeVisible();
  await expect(
    page.getByRole("heading", {
      name: "UnderCover Travel Insurance: Policy Wording",
    }),
  ).toBeVisible();
  await expect(page.getByRole("textbox")).toHaveCount(0);
  await expect(page.getByRole("button")).toHaveCount(0);
});
