import { expect, test } from "@playwright/test";
import { startClaim } from "./agent";

// Stands in for the agent through the API, since tests never call a model.
test("a claim that fails twice is left for a handler", async ({
  page,
  request,
}) => {
  const error = "TimeoutError: The model took too long to reply.";
  await page.goto("/claims/CLM-1005");
  for (const label of [
    "Fails, back in the queue",
    "Fails twice, left for a handler",
  ]) {
    await startClaim(request, "CLM-1005");
    const response = await request.post("/api/claims/CLM-1005/failure", {
      data: { thread_id: "e2e-thread", error },
    });
    expect(response.ok()).toBe(true);
    await expect(page.getByText(label)).toBeVisible();
  }
  await expect(page.getByText(error)).toHaveCount(2);
  await expect(
    page.locator(".id-line").getByText("Left for a handler"),
  ).toBeVisible();
  await expect(
    page.getByText(
      "The agent couldn't decide this claim after two tries, so it's left for a handler.",
    ),
  ).toBeVisible();

  await page.getByRole("link", { name: "Back to the queue" }).click();
  await expect(page.getByRole("row", { name: /CLM-1005/ })).toContainText(
    "Left for a handler",
  );
});
