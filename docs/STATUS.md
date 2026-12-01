# Status

The claims pilot is built: all six phases of `docs/PLAN.md` are done. The harness (`docs/HARNESS.md`) is being built from `docs/PLAN_HARNESS.md`: Phases 1 and 2 of 6 are done.

After pulling this, run `npm run seed`: the database has new tables and columns.

## What's built

- `backend/`: FastAPI and SQLite. The database is `backend/undercover.db`, created from `data/` on first start; `data/evals/` and `data/security/` are never read. Operations for the queue, a claim in full, a policy with its plan's limits, a customer's claim history (no contact details), the handlers, the agent's instructions (`backend/instructions.md`) and the policy wording. The claim workflow: starting a claim, recording the agent's steps, recording a decision, paying and signing off. A payout over the limit in `data/company.json` ($1,000) waits for a handler's sign-off, and the payment operation refuses it until then. Every operation has an `operation_id`, a one-line docstring and only required inputs, which a test checks.
- Runs (harness Phase 1): every claim is started inside a run, which has a cap (`max_claims`), a to-do list and, once finished, a summary. Starting a claim takes the run and a thread id, starts only a waiting claim, and refuses a claim new to the run once the run is at its cap. `fail_claim` records a failure as a step and puts a claim in progress back in the queue, or leaves it for a handler (`left_for_handler`) on its second try; a decided claim keeps its decision. Starting a run first puts back any claim an earlier run left in progress. One run at a time is assumed.
- Documents by section (harness Phase 2, `backend/documents.py`): `list_documents` gives the policy wording and the claims manual with their versions and contents, `read_section` returns one numbered section, and `search_documents` returns up to three sections that best match some words, ranked by how many of the words they hold and then how often, with the matching paragraphs.
- `agent/`: the UnderCover Agent, LangChain's `create_agent` on OpenRouter with `openai/gpt-6-luna` at low reasoning effort, or `MODEL_NAME`. `run(claim_id, run_id, thread_id)` fetches the instructions and the policy wording from the API as its system prompt, starts the claim, and records every message, tool call and tool result as a step. The command line starts one run for the claims it works. Its five tools each make one API call: `get_claim`, `get_policy`, `get_claim_history`, `record_decision` and `pay_claim`. The backend's refusals go back to the model as text. It never imports the backend.
- `dashboard/`: React, Vite and TypeScript with react-router, in the UnderCover brand, light and dark.
  - The queue: a count for each status and every claim with where it stands.
  - A claim: the story, the items, the documents, the agent's decision with its reason, section, sign-off and payment, the agent's activity step by step, the policy with its limits and the claim history. A claim waiting for sign-off has a sign-off panel: the handler picks their name (there's no sign-in) and signs off, which pays the claim.
  - The instructions: the agent's instructions and the policy wording, read only.
  - The queue and the claim page poll the backend every two seconds.
- `e2e/`: Playwright tests of the queue, a claim, the agent's steps, sign-off, the instructions page and the brand's backgrounds. They stand in for the agent through the API, in one run that a setup project starts before the tests, and run on their own backend (port 8001), database (`e2e/undercover-e2e.db`, rebuilt each run) and dashboard (port 5174), so they never touch the dev database.

## How to run it

- `npm run dev` starts the backend on port 8000 and the dashboard on http://localhost:5173.
- With the backend running, `uv run -m agent CLM-1001` runs the agent on one claim, and `uv run -m agent` works through every waiting claim in turn. Open a claim's page to watch the agent work.
- `npm run seed` (or `uv run -m backend.seed`) rebuilds the database from `data/`, to start the pilot over.
- `npm run check` runs every check: ruff, pyright, pytest, ESLint, Prettier, tsc, vitest and Playwright.

## Not built yet

As the spec says: the claims manual, sign-in, real payments and messages to customers. Handlers can sign off but not change the agent's decision. The agent hasn't been scored against `data/evals/`.
