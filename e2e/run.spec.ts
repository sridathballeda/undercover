import { expect, test } from "@playwright/test";
import { sharedRun } from "./agent";

// Stands in for the agent through the API, since tests never call a model.
test("the queue page shows the run's to-do list as it is ticked off", async ({
  page,
  request,
}) => {
  const runId = await sharedRun(request);
  await page.goto("/");
  const panel = page.getByRole("region", { name: "The agent's latest run" });
  await expect(
    panel.getByText("The agent is working through the queue."),
  ).toBeVisible();

  for (const [status, label] of [
    ["to_do", "To do"],
    ["in_progress", "In progress"],
    ["done", "Done"],
  ]) {
    const response = await request.put(`/api/runs/${runId}/todos`, {
      data: { todos: [{ content: "CLM-1004: passport stolen", status }] },
    });
    expect(response.ok()).toBe(true);
    const item = panel.getByRole("listitem");
    await expect(item).toHaveText(`${label}CLM-1004: passport stolen`);
  }
});
