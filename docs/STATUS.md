# Status

The claims pilot is built: all six phases of `docs/PLAN.md` are done. The harness (`docs/HARNESS.md`) is being built from `docs/PLAN_HARNESS.md`: Phases 1 to 4 of 6 are done.

After pulling this, run `npm run seed`: the database has new tables and columns.

## What's built

- `backend/`: FastAPI and SQLite. The database is `backend/undercover.db`, created from `data/` on first start; `data/evals/` and `data/security/` are never read. Operations for the queue, a claim in full, a policy with its plan's limits, a customer's claim history (no contact details), the handlers, and the agent's instructions for running the queue and for working a claim (`backend/instructions/`). The claim workflow: starting a claim, recording the agent's steps, recording a decision, paying and signing off. A payout over the limit in `data/company.json` ($1,000) waits for a handler's sign-off, and the payment operation refuses it until then. Every operation has an `operation_id`, a one-line docstring and only required inputs, which a test checks.
- Runs (harness Phase 1): every claim is started inside a run, which has a cap (`max_claims`), a to-do list and, once finished, a summary. Starting a claim takes the run and a thread id, starts only a waiting claim, and refuses a claim new to the run once the run is at its cap. `fail_claim` records a failure as a step and puts a claim in progress back in the queue, or leaves it for a handler (`left_for_handler`) on its second try; a decided claim keeps its decision. Starting a run first puts back any claim an earlier run left in progress. One run at a time is assumed.
- Documents by section (harness Phase 2, `backend/documents.py`): `list_documents` gives the policy wording and the claims manual with their versions and contents, `read_section` returns one numbered section, and `search_documents` returns up to three sections that best match some words, ranked by how many of the words they hold and then how often, with the matching paragraphs.
- `agent/` (harness Phase 3): the claim agent, LangChain's `create_agent` on OpenRouter with `deepseek/deepseek-v4.1-flash` at low reasoning effort, or `MODEL_NAME`, with a 2-minute timeout per model call. Its system prompt is the claim instructions followed by the contents of the policy wording and the claims manual; it looks up their text with `search_documents` and `read_section`. Its other tools are `get_claim`, `get_policy`, `get_claim_history`, `record_decision` and `pay_claim`, and the backend's refusals go back to the model as text. `ModelRetryMiddleware` and `ToolRetryMiddleware` retry a failed call twice with backoff, and `ModelCallLimitMiddleware` stops a claim agent after 25 model calls. `work_claim(run_id, claim_id)` (in `agent/claim_agent.py`) starts the claim, runs a new claim agent on it, posts every step to the claim, and returns one line built from the backend's record; a claim that fails, or whose agent stops without a decision, goes to `fail_claim`. `run_claim(claim_id)` works one named claim in a run of its own. `agent/api.py` holds the backend client, the model and the retries. It never imports the backend.
- The queue agent (harness Phase 4, `agent/queue_agent.py`): `run_queue(max_claims)` starts a run and a queue agent with three tools: `list_waiting_claims`, `write_todos` (the whole to-do list, stored on the run) and `work_claim`, which hands a claim to a new claim agent and returns its one line. `FinishCheck`, an `after_model` middleware, sends the agent back to work, up to three times, if it tries to finish while waiting claims are still within the run's cap. Its last reply is stored as the run's summary.
- `dashboard/`: React, Vite and TypeScript with react-router, in the UnderCover brand, light and dark.
  - The queue: a count for each status and every claim with where it stands.
  - A claim: the story, the items, the documents, the agent's decision with its reason, section, sign-off and payment, the agent's activity step by step, the policy with its limits and the claim history. A claim waiting for sign-off has a sign-off panel: the handler picks their name (there's no sign-in) and signs off, which pays the claim.
  - The instructions: the instructions for running the queue and for working a claim, and the contents of the two documents the agent looks up, read only.
  - The queue and the claim page poll the backend every two seconds.
- `e2e/`: Playwright tests of the queue, a claim, the agent's steps, sign-off, the instructions page and the brand's backgrounds. They stand in for the agent through the API, in one run that a setup project starts before the tests, and run on their own backend (port 8001), database (`e2e/undercover-e2e.db`, rebuilt each run) and dashboard (port 5174), so they never touch the dev database.

## How to run it

- `npm run dev` starts the backend on port 8000 and the dashboard on http://localhost:5173.
- With the backend running, `uv run -m agent` works every waiting claim, `uv run -m agent --max 5` caps the run at five claims and leaves the rest waiting, and `uv run -m agent CLM-1001` works one claim in a run of its own. Each prints a line per claim as it goes, then the summary. Open a claim's page to watch the agent work. For a trial with the real model, reseed first and cap the run at five claims.
- `npm run seed` (or `uv run -m backend.seed`) rebuilds the database from `data/`, to start the pilot over.
- `npm run check` runs every check: ruff, pyright, pytest, ESLint, Prettier, tsc, vitest and Playwright.

## Not built yet

As the spec says: the claims manual, sign-in, real payments and messages to customers. Handlers can sign off but not change the agent's decision. The agent hasn't been scored against `data/evals/`.
