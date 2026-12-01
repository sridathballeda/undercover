import { defineConfig } from "@playwright/test";

// The end-to-end tests run on their own backend, database and dashboard,
// rebuilt from data/ on every run, so they never touch the dev database.
export default defineConfig({
  testDir: "e2e",
  outputDir: "e2e/test-results",
  reporter: "list",
  use: { baseURL: "http://localhost:5174" },
  // The tests share one run, started once before they begin, because starting
  // a run puts back claims left in progress by tests running in parallel.
  projects: [
    { name: "setup", testMatch: "run.setup.ts" },
    { name: "e2e", dependencies: ["setup"] },
  ],
  webServer: [
    {
      command:
        "uv run -m backend.seed && uv run -m uvicorn backend.main:app --port 8001",
      env: { UNDERCOVER_DB: "e2e/undercover-e2e.db" },
      url: "http://127.0.0.1:8001/api/health",
      reuseExistingServer: false,
    },
    {
      command: "npx vite dashboard --port 5174 --strictPort",
      env: { BACKEND_URL: "http://127.0.0.1:8001" },
      url: "http://localhost:5174",
      reuseExistingServer: false,
    },
  ],
});
