import { expect, test as setup } from "@playwright/test";

setup("start the run the tests share", async ({ request }) => {
  const response = await request.post("/api/runs", {
    data: { max_claims: 25 },
  });
  expect(response.ok()).toBe(true);
});
