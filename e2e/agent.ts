import { expect, type APIRequestContext } from "@playwright/test";

/** Start a claim in the run the tests share, standing in for the agent. */
export async function startClaim(
  request: APIRequestContext,
  claimId: string,
  threadId = "e2e-thread",
) {
  const run = (await (await request.get("/api/runs/latest")).json()) as {
    run_id: string;
  };
  const response = await request.post(`/api/claims/${claimId}/start`, {
    data: { run_id: run.run_id, thread_id: threadId },
  });
  expect(response.ok()).toBe(true);
}
