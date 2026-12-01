import { expect, type APIRequestContext } from "@playwright/test";

/** The id of the run the tests share, which the setup project starts. */
export async function sharedRun(request: APIRequestContext): Promise<string> {
  const run = (await (await request.get("/api/runs/latest")).json()) as {
    run_id: string;
  };
  return run.run_id;
}

/** Start a claim in the run the tests share, standing in for the agent. */
export async function startClaim(
  request: APIRequestContext,
  claimId: string,
  threadId = "e2e-thread",
) {
  const response = await request.post(`/api/claims/${claimId}/start`, {
    data: { run_id: await sharedRun(request), thread_id: threadId },
  });
  expect(response.ok()).toBe(true);
}
